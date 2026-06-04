"""SQLAlchemy async engine and session factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from cert_pepper.config import get_settings

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = create_async_engine(
            settings.db_url,
            echo=False,
            connect_args={"check_same_thread": False},
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            get_engine(),
            expire_on_commit=False,
            class_=AsyncSession,
        )
    return _session_factory


@asynccontextmanager
async def get_session() -> AsyncIterator[AsyncSession]:
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def _strip_sql_comments(sql: str) -> str:
    """Remove single-line SQL comments (-- ...) to avoid semicolon-in-comment bugs."""
    lines = []
    for line in sql.split("\n"):
        # Remove inline and full-line comments
        comment_idx = line.find("--")
        if comment_idx >= 0:
            line = line[:comment_idx]
        lines.append(line)
    return "\n".join(lines)


async def init_db() -> None:
    """Create all tables from schema.sql."""
    schema_path = Path(__file__).parent / "schema.sql"
    schema_sql = schema_path.read_text()

    # Strip comments before splitting on ; to avoid semicolons inside comments
    schema_sql = _strip_sql_comments(schema_sql)

    engine = get_engine()
    async with engine.begin() as conn:
        # Execute each statement separately
        statements = [s.strip() for s in schema_sql.split(";") if s.strip()]
        for stmt in statements:
            if not stmt:
                continue
            try:
                await conn.execute(text(stmt))
            except Exception as e:
                # Skip if already exists
                if "already exists" not in str(e).lower():
                    raise

    # Run migrations for existing DBs (idempotent — swallows duplicate column errors)
    await _run_migrations()

    # Seed the default certification and user
    await _seed_defaults()


async def _run_migrations() -> list[str]:
    """Add new columns to existing tables. Idempotent: swallows duplicate column errors.

    Returns names of migrations actually applied (empty if already up-to-date).
    """
    migrations = [
        (
            "add certification_id to flashcards",
            "ALTER TABLE flashcards ADD COLUMN certification_id INTEGER REFERENCES certifications(id)",  # noqa: E501
        ),
        (
            "add certification_id to acronyms",
            "ALTER TABLE acronyms ADD COLUMN certification_id INTEGER REFERENCES certifications(id)",  # noqa: E501
        ),
        (
            "add certification_id to study_sessions",
            "ALTER TABLE study_sessions ADD COLUMN certification_id INTEGER REFERENCES certifications(id)",  # noqa: E501
        ),
        (
            "add new_only to study_sessions",
            "ALTER TABLE study_sessions ADD COLUMN new_only INTEGER NOT NULL DEFAULT 0",
        ),
        (
            "add certification_id to predicted_scores",
            "ALTER TABLE predicted_scores ADD COLUMN certification_id INTEGER REFERENCES certifications(id)",  # noqa: E501
        ),
        (
            "add passing_score to certifications",
            "ALTER TABLE certifications ADD COLUMN passing_score INTEGER NOT NULL DEFAULT 750",
        ),
        (
            "add max_score to certifications",
            "ALTER TABLE certifications ADD COLUMN max_score INTEGER NOT NULL DEFAULT 900",
        ),
    ]
    applied: list[str] = []
    engine = get_engine()
    async with engine.begin() as conn:
        for name, stmt in migrations:
            try:
                await conn.execute(text(stmt))
                applied.append(name)
            except Exception as e:
                if "duplicate column name" not in str(e).lower():
                    raise
        if not await _acronym_uniqueness_is_cert_scoped(conn):
            await _rebuild_acronyms_with_cert_scoped_uniqueness(conn)
            applied.append("scope acronyms unique by certification")
    return applied


async def _acronym_uniqueness_is_cert_scoped(conn: AsyncConnection) -> bool:
    """Return whether acronyms has a unique index scoped by cert and acronym."""
    result = await conn.execute(text("PRAGMA index_list(acronyms)"))
    for row in result.fetchall():
        is_unique = bool(row[2])
        if not is_unique:
            continue
        index_name = str(row[1]).replace('"', '""')
        index_info = await conn.execute(text(f'PRAGMA index_info("{index_name}")'))
        columns = {str(info_row[2]) for info_row in index_info.fetchall()}
        if columns == {"certification_id", "acronym"}:
            return True
    return False


async def _rebuild_acronyms_with_cert_scoped_uniqueness(conn: AsyncConnection) -> None:
    """Rebuild legacy acronyms tables that still enforce global acronym uniqueness."""
    result = await conn.execute(text("PRAGMA table_info(acronyms)"))
    existing_columns = {str(row[1]) for row in result.fetchall()}
    cert_select = "certification_id" if "certification_id" in existing_columns else "NULL"
    created_select = "created_at" if "created_at" in existing_columns else "CURRENT_TIMESTAMP"

    await conn.execute(text("DROP TABLE IF EXISTS acronyms_new"))
    await conn.execute(
        text("""
            CREATE TABLE acronyms_new (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                acronym          TEXT NOT NULL,
                full_term        TEXT NOT NULL,
                category         TEXT NOT NULL DEFAULT '',
                certification_id INTEGER REFERENCES certifications(id),
                created_at       DATETIME DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(certification_id, acronym)
            )
        """)
    )
    await conn.execute(
        text(f"""
            INSERT INTO acronyms_new
                (id, acronym, full_term, category, certification_id, created_at)
            SELECT
                id,
                acronym,
                full_term,
                COALESCE(category, ''),
                {cert_select},
                {created_select}
            FROM acronyms
        """)
    )
    await conn.execute(text("DROP TABLE acronyms"))
    await conn.execute(text("ALTER TABLE acronyms_new RENAME TO acronyms"))


async def _seed_defaults() -> None:
    """Insert default certification, domains, and user if not present."""
    async with get_session() as session:
        # Check if already seeded
        result = await session.execute(text("SELECT COUNT(*) FROM certifications"))
        count = result.scalar()
        if count and count > 0:
            return

        # Insert certification
        await session.execute(
            text(
                "INSERT OR IGNORE INTO certifications"
                " (code, name, vendor, passing_score, max_score)"
                " VALUES ('SY0-701', 'CompTIA Security+', 'CompTIA', 750, 900)"
            )
        )

        # Get cert id
        result = await session.execute(
            text("SELECT id FROM certifications WHERE code='SY0-701'")
        )
        cert_id = result.scalar()

        # Insert domains
        domains = [
            (1, "General Security Concepts", 12.0),
            (2, "Threats, Vulnerabilities, and Mitigations", 22.0),
            (3, "Security Architecture", 18.0),
            (4, "Security Operations", 28.0),
            (5, "Program Management and Oversight", 20.0),
        ]
        for number, name, weight in domains:
            await session.execute(
                text(
                    "INSERT OR IGNORE INTO domains (certification_id, number, name, weight_pct) "
                    "VALUES (:cert_id, :number, :name, :weight)"
                ),
                {"cert_id": cert_id, "number": number, "name": name, "weight": weight},
            )

        # Insert default user
        await session.execute(
            text("INSERT OR IGNORE INTO users (username) VALUES ('default')")
        )
