"""Main Typer application entry point."""

from pathlib import Path

import typer

from cert_pepper.config import Settings, get_settings
from cert_pepper.content_packs import (
    ContentPackError,
    discover_content_packs,
    resolve_content_pack,
    resolve_selected_content_root,
)

app = typer.Typer(
    name="cert-pepper",
    help="AI-powered adaptive certification prep that learns what you don't know.",
    rich_markup_mode="rich",
    no_args_is_help=True,
)

# Sub-command groups
db_app = typer.Typer(help="Database management commands.")
app.add_typer(db_app, name="db")

goal_app = typer.Typer(help="Set and view your exam study goal.")
app.add_typer(goal_app, name="goal")

content_app = typer.Typer(help="Discover and inspect optional exam content packs.")
app.add_typer(content_app, name="content")


def _selected_settings(content: str | None, content_root: str | None) -> Settings:
    base = get_settings()
    selected_root = resolve_selected_content_root(
        content=content,
        content_root=Path(content_root) if content_root else None,
        configured_content_root=base.content_root,
    )
    return base.model_copy(update={"content_root": selected_root})


def _content_pack_error(exc: ContentPackError) -> typer.BadParameter:
    return typer.BadParameter(str(exc))


def _reject_conflicting_content_options(content: str | None, content_root: str | None) -> None:
    if content and content_root:
        raise _content_pack_error(
            ContentPackError("Use either --content or --content-root, not both.")
        )


def _validate_upgrade_content_options(
    *,
    skip_ingest: bool,
    content: str | None,
    content_root: str | None,
) -> None:
    _reject_conflicting_content_options(content, content_root)
    if skip_ingest and content:
        raise _content_pack_error(ContentPackError("--content cannot be used with --skip-ingest."))
    if skip_ingest and content_root:
        raise _content_pack_error(
            ContentPackError("--content-root cannot be used with --skip-ingest.")
        )


def _print_content_packs() -> None:
    from rich.console import Console
    from rich.table import Table

    console = Console()
    try:
        packs = discover_content_packs()
    except ContentPackError as exc:
        raise _content_pack_error(exc) from exc

    table = Table(title="Installed Content Packs", show_header=True)
    table.add_column("Name", style="cyan")
    table.add_column("Distribution", style="green")
    table.add_column("Root")

    for pack in packs.values():
        table.add_row(pack.name, pack.distribution or "-", str(pack.root))

    console.print(table)


@content_app.command("list")
def content_list() -> None:
    """List installed content packs."""
    _print_content_packs()


@content_app.command("installed")
def content_installed() -> None:
    """Alias for content list."""
    _print_content_packs()


@content_app.command("path")
def content_path(
    name: str = typer.Argument(..., help="Installed content pack name."),
) -> None:
    """Print the root path for an installed content pack."""
    from rich.console import Console

    try:
        pack = resolve_content_pack(name)
    except ContentPackError as exc:
        raise _content_pack_error(exc) from exc

    Console().print(str(pack.root))


@db_app.command("init")
def db_init(
    reset: bool = typer.Option(False, "--reset", help="Drop and recreate the database."),
) -> None:
    """Initialize the database schema and seed default data."""
    import asyncio

    from rich.console import Console

    from cert_pepper.config import get_settings
    from cert_pepper.db.connection import init_db

    console = Console()
    settings = get_settings()

    if reset:
        db_path = settings.db_path
        if db_path.exists():
            db_path.unlink()
            console.print(f"[yellow]Removed existing database: {db_path}[/yellow]")

    console.print("[cyan]Initializing database...[/cyan]")
    asyncio.run(init_db())
    console.print(f"[green]✓ Database ready at {settings.db_path}[/green]")


@app.command("ingest")
def ingest(
    dry_run: bool = typer.Option(False, "--dry-run", help="Parse only, don't write to DB."),
    content: str | None = typer.Option(
        None, "--content", help="Installed content pack name, e.g. security-plus."
    ),
    content_root: str | None = typer.Option(
        None, "--content-root", help="Path to local exam content root."
    ),
) -> None:
    """Parse markdown study content and load into database."""
    import asyncio

    from rich.console import Console
    from rich.table import Table

    from cert_pepper.db.connection import get_session
    from cert_pepper.ingestion.loader import run_ingestion

    console = Console()
    try:
        settings = _selected_settings(content, content_root)
    except ContentPackError as exc:
        raise _content_pack_error(exc) from exc

    console.print(f"[cyan]Ingesting content from: {settings.content_root}[/cyan]")
    if dry_run:
        console.print("[yellow]DRY RUN — nothing will be written to the database[/yellow]")

    async def _run() -> dict[str, int]:
        async with get_session() as session:
            return await run_ingestion(session, settings, dry_run=dry_run)

    counts = asyncio.run(_run())

    table = Table(title="Ingestion Results", show_header=True)
    table.add_column("Content Type", style="cyan")
    table.add_column("Count", justify="right", style="green")
    table.add_row("Questions", str(counts["questions"]))
    table.add_row("Flashcards", str(counts["flashcards"]))
    table.add_row("Acronyms", str(counts["acronyms"]))
    console.print(table)

    if dry_run:
        console.print("[yellow]Dry run complete. No data written.[/yellow]")
    else:
        console.print("[green]✓ Ingestion complete.[/green]")


@app.command("study")
def study(
    domain: int | None = typer.Option(
        None, "--domain", "-d", help="Domain number (1-5). Default: adaptive."
    ),
    count: int = typer.Option(25, "--count", "-n", help="Number of questions per session."),
    no_ai: bool = typer.Option(False, "--no-ai", help="Skip AI explanations (offline mode)."),
    exam: str | None = typer.Option(
        None, "--exam", "-e",
        help="Exam code (e.g. SY0-701). Auto-detects when only one exam is present."
    ),
    new_questions: bool = typer.Option(
        False, "--new-questions", help="Study only unseen questions."
    ),
) -> None:
    """Start an adaptive study session."""
    import asyncio

    from cert_pepper.cli.study import run_study_session

    asyncio.run(
        run_study_session(
            domain=domain,
            count=count,
            use_ai=not no_ai,
            exam_code=exam,
            new_only=new_questions,
        )
    )


@app.command("quiz")
def quiz(
    domain: int = typer.Argument(..., help="Domain number to quiz (1-5)."),
    count: int = typer.Option(5, "--count", "-n", help="Number of questions."),
    exam: str | None = typer.Option(
        None, "--exam", "-e", help="Exam code. Auto-detects when only one exam is present."
    ),
) -> None:
    """Quick quiz on a specific domain."""
    import asyncio

    from cert_pepper.cli.study import run_study_session
    asyncio.run(run_study_session(domain=domain, count=count, use_ai=False, exam_code=exam))


@app.command("exam")
def exam_cmd(
    questions: int = typer.Option(90, "--questions", "-n", help="Number of questions."),
    time_limit: int = typer.Option(90, "--time", "-t", help="Time limit in minutes."),
    exam: str | None = typer.Option(
        None, "--exam", "-e", help="Exam code. Auto-detects when only one exam is present."
    ),
) -> None:
    """Run a timed mock exam (90 questions, 90 minutes)."""
    import asyncio

    from cert_pepper.cli.exam import run_exam
    asyncio.run(run_exam(total_questions=questions, time_limit_minutes=time_limit, exam_code=exam))


@app.command("progress")
def progress(
    exam: str | None = typer.Option(
        None, "--exam", "-e", help="Exam code. Auto-detects when only one exam is present."
    ),
) -> None:
    """Show progress dashboard: accuracy, predicted score, weak areas."""
    import asyncio

    from cert_pepper.cli.progress import show_dashboard
    asyncio.run(show_dashboard(exam_code=exam))


@app.command("upgrade")
def upgrade(
    skip_ingest: bool = typer.Option(False, "--skip-ingest", help="Skip content re-ingestion."),
    content: str | None = typer.Option(
        None, "--content", help="Installed content pack name, e.g. security-plus."
    ),
    content_root: str | None = typer.Option(
        None, "--content-root", help="Path to local exam content root."
    ),
) -> None:
    """Apply DB migrations and refresh study content. Safe to run on existing databases."""
    import asyncio

    from rich.console import Console
    from rich.table import Table

    from cert_pepper.db.connection import get_session, init_db
    from cert_pepper.ingestion.loader import run_ingestion

    console = Console()
    _validate_upgrade_content_options(
        skip_ingest=skip_ingest,
        content=content,
        content_root=content_root,
    )
    settings: Settings | None = None
    if not skip_ingest:
        try:
            settings = _selected_settings(content, content_root)
        except ContentPackError as exc:
            raise _content_pack_error(exc) from exc

    console.print("[cyan]Applying database migrations...[/cyan]")
    asyncio.run(init_db())
    console.print("[green]✓ Schema up to date[/green]")

    if settings is not None:
        console.print(f"[cyan]Re-ingesting content from: {settings.content_root}[/cyan]")

        async def _run() -> dict[str, int]:
            async with get_session() as session:
                return await run_ingestion(session, settings)

        counts = asyncio.run(_run())
        table = Table(title="Content Updated", show_header=True)
        table.add_column("Type", style="cyan")
        table.add_column("Count", justify="right", style="green")
        table.add_row("Questions", str(counts["questions"]))
        table.add_row("Flashcards", str(counts["flashcards"]))
        table.add_row("Acronyms", str(counts["acronyms"]))
        console.print(table)

    console.print("[bold green]✓ Upgrade complete. Study progress preserved.[/bold green]")


@goal_app.command("set")
def goal_set(
    exam_date: str = typer.Option(..., "--exam-date", help="Exam date (YYYY-MM-DD)."),
    hours: int = typer.Option(40, "--hours", help="Target study hours."),
    exam: str | None = typer.Option(
        None, "--exam", "-e", help="Exam code. Auto-detects when only one exam is present."
    ),
) -> None:
    """Set your exam date and study hour target."""
    import asyncio

    from cert_pepper.cli.goal import _goal_set

    asyncio.run(_goal_set(exam_date, hours, exam))


@goal_app.command("show")
def goal_show(
    exam: str | None = typer.Option(
        None, "--exam", "-e", help="Exam code. Auto-detects when only one exam is present."
    ),
) -> None:
    """Show schedule pace summary and study calendar."""
    import asyncio

    from cert_pepper.cli.goal import _goal_show

    asyncio.run(_goal_show(exam))


@app.command("flashcards")
def flashcards(
    exam: str | None = typer.Option(
        None, "--exam", "-e",
        help="Exam code (e.g. CY0-001). Auto-detects when only one exam is present."
    ),
    domain: int | None = typer.Option(
        None, "--domain", "-d", help="Filter to domain number."
    ),
    category: str | None = typer.Option(
        None, "--category", "-c", help="Filter to category name (e.g. 'AI Attacks')."
    ),
    count: int | None = typer.Option(
        None, "--count", "-n", help="Max number of cards to show."
    ),
    show_answer: bool = typer.Option(
        False, "--show-answer", "-a", help="Show answer immediately; press Enter to advance."
    ),
) -> None:
    """Review flashcards — flip to reveal answer, or show both sides at once."""
    import asyncio

    from cert_pepper.cli.flashcards import run_flashcard_session

    asyncio.run(
        run_flashcard_session(
            exam_code=exam, domain=domain, category=category, count=count,
            show_answer=show_answer,
        )
    )


@app.command("pregenerate")
def pregenerate(
    domain: int | None = typer.Option(
        None, "--domain", "-d", help="Only pregenerate for this domain."
    ),
) -> None:
    """Batch pre-generate AI explanations for all questions."""
    import asyncio

    from cert_pepper.cli.pregenerate import run_pregenerate
    asyncio.run(run_pregenerate(domain_filter=domain))


if __name__ == "__main__":
    app()
