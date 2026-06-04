# Content Packs Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move all shipped exam examples out of the CertPepper core clone and into separately installable content-pack packages, while updating core CLI/docs to discover and ingest those packs.

**Architecture:** Core CertPepper discovers content packs via the `cert_pepper.content_packs` Python entry point group. Content packs are regular Python packages that expose a `get_content_root()` function and ship the existing `exam.yaml`, `practice-questions/`, `flashcards/`, and `acronyms.md` files as package data. Core keeps only a tiny fixture exam for tests.

**Tech Stack:** Python 3.12, Typer, Pydantic Settings, `importlib.metadata`, SQLite content export for SecOT+, existing markdown parsers and ingestion loader, pytest.

---

## File Map

Core repo files:

- Create `cert_pepper/content_packs.py`: entry point discovery, pack resolution, and content-root selection helpers.
- Modify `cert_pepper/config.py`: make `CONTENT_ROOT` optional and provide a clear error when ingestion is attempted without a selected root.
- Modify `cert_pepper/cli/main.py`: add `cert-pepper content` commands and `--content` support for `ingest` and `upgrade`.
- Create `tests/test_content_packs.py`: unit tests for discovery and content-root resolution.
- Create `tests/test_content_pack_cli.py`: CLI tests for content listing/path and option validation.
- Create `tests/fixtures/minimal-exam/...`: small content fixture used by core tests.
- Modify `tests/test_ingestion.py`: point real-content parser tests at the small fixture instead of removed examples.
- Modify `.env.example`, `README.md`, `docs/content-format.md`, and `docs/security-plus-in-10-days.md`: document content packs.
- Delete or stop relying on `examples/security-plus`, `examples/secai-plus`, and `examples/alabama-permit` in the core repo after packs are created.
- Modify `docs/superpowers/specs/2026-05-29-content-packs-design.md`: resolve the Alabama permit open decision as an optional content pack.

Sibling content-pack repos/directories:

- Create `../cert-pepper-content-security-plus`
- Create `../cert-pepper-content-secai-plus`
- Create `../cert-pepper-content-alabama-permit`
- Create `../cert-pepper-content-secot-plus`

Each pack:

- Create `pyproject.toml`
- Create `README.md`
- Create `src/<package_name>/__init__.py`
- Create `src/<package_name>/content/...`
- Create `tests/test_pack_content.py`

---

### Task 1: Resolve Spec Scope For Alabama Permit

**Files:**
- Modify: `docs/superpowers/specs/2026-05-29-content-packs-design.md`

- [ ] **Step 1: Update the open decision**

Replace the final section:

```markdown
## Open Decision

The Alabama permit example is currently present but was not named in the user
request. The recommended path is to treat it the same way as other non-fixture
examples: move it to an optional content pack later, or remove it from core if
it is not intended as a maintained CertPepper exam pack.
```

with:

```markdown
## Alabama Permit Example

The Alabama permit example is included in the conversion because the user
confirmed that all examples should become optional content packs. It should
move to `cert-pepper-content-alabama-permit` and should not remain in the
core repo except as historical git history.
```

- [ ] **Step 2: Run doc sanity check**

Run:

```bash
rg "Open Decision|TBD|TODO" docs/superpowers/specs/2026-05-29-content-packs-design.md
```

Expected: no output.

- [ ] **Step 3: Commit**

```bash
git add docs/superpowers/specs/2026-05-29-content-packs-design.md
git commit -m "Resolve content pack migration scope"
```

---

### Task 2: Add Content Pack Discovery Tests

**Files:**
- Create: `tests/test_content_packs.py`
- Later implementation target: `cert_pepper/content_packs.py`

- [ ] **Step 1: Write failing discovery and resolution tests**

Create `tests/test_content_packs.py`:

```python
"""Tests for optional CertPepper content pack discovery."""

from __future__ import annotations

from pathlib import Path

import pytest


class FakeEntryPoint:
    def __init__(self, name: str, root: Path, dist_name: str = "fake-dist") -> None:
        self.name = name
        self._root = root
        self.dist = type("Dist", (), {"name": dist_name})()

    def load(self):
        root = self._root

        def get_content_root() -> Path:
            return root

        return get_content_root


def test_discover_content_packs_loads_entry_point_roots(tmp_path: Path) -> None:
    from cert_pepper.content_packs import discover_content_packs

    root = tmp_path / "content"
    root.mkdir()

    packs = discover_content_packs([FakeEntryPoint("demo", root)])

    assert list(packs) == ["demo"]
    assert packs["demo"].name == "demo"
    assert packs["demo"].root == root.resolve()
    assert packs["demo"].distribution == "fake-dist"


def test_resolve_content_pack_returns_root(tmp_path: Path) -> None:
    from cert_pepper.content_packs import resolve_content_pack

    root = tmp_path / "content"
    root.mkdir()

    pack = resolve_content_pack("demo", [FakeEntryPoint("demo", root)])

    assert pack.root == root.resolve()


def test_resolve_content_pack_lists_available_names_on_error(tmp_path: Path) -> None:
    from cert_pepper.content_packs import ContentPackNotFoundError, resolve_content_pack

    root = tmp_path / "content"
    root.mkdir()

    with pytest.raises(ContentPackNotFoundError, match="demo"):
        resolve_content_pack("missing", [FakeEntryPoint("demo", root)])


def test_resolve_selected_content_root_rejects_content_and_root(tmp_path: Path) -> None:
    from cert_pepper.content_packs import ContentRootSelectionError, resolve_selected_content_root

    with pytest.raises(ContentRootSelectionError, match="--content.*--content-root"):
        resolve_selected_content_root(
            content="demo",
            content_root=tmp_path,
            configured_content_root=None,
            entry_points=[],
        )


def test_resolve_selected_content_root_prefers_content_pack(tmp_path: Path) -> None:
    from cert_pepper.content_packs import resolve_selected_content_root

    root = tmp_path / "pack"
    root.mkdir()

    selected = resolve_selected_content_root(
        content="demo",
        content_root=None,
        configured_content_root=None,
        entry_points=[FakeEntryPoint("demo", root)],
    )

    assert selected == root.resolve()


def test_resolve_selected_content_root_uses_explicit_root(tmp_path: Path) -> None:
    from cert_pepper.content_packs import resolve_selected_content_root

    selected = resolve_selected_content_root(
        content=None,
        content_root=tmp_path,
        configured_content_root=None,
        entry_points=[],
    )

    assert selected == tmp_path.resolve()


def test_resolve_selected_content_root_requires_selection() -> None:
    from cert_pepper.content_packs import ContentRootSelectionError, resolve_selected_content_root

    with pytest.raises(ContentRootSelectionError, match="No content pack or content root selected"):
        resolve_selected_content_root(
            content=None,
            content_root=None,
            configured_content_root=None,
            entry_points=[],
        )
```

- [ ] **Step 2: Run tests and verify failure**

Run:

```bash
uv run pytest tests/test_content_packs.py -q
```

Expected: FAIL with `ModuleNotFoundError: No module named 'cert_pepper.content_packs'`.

---

### Task 3: Implement Content Pack Discovery

**Files:**
- Create: `cert_pepper/content_packs.py`
- Test: `tests/test_content_packs.py`

- [ ] **Step 1: Add implementation**

Create `cert_pepper/content_packs.py`:

```python
"""Discovery and resolution for optional CertPepper content packs."""

from __future__ import annotations

from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from typing import Any, Iterable

ENTRY_POINT_GROUP = "cert_pepper.content_packs"


@dataclass(frozen=True)
class ContentPack:
    name: str
    root: Path
    distribution: str | None = None


class ContentPackError(ValueError):
    """Base error for content pack resolution failures."""


class ContentPackNotFoundError(ContentPackError):
    """Raised when a named content pack is not installed."""


class ContentRootSelectionError(ContentPackError):
    """Raised when content root options are missing or conflicting."""


def _entry_points() -> list[Any]:
    eps = metadata.entry_points()
    if hasattr(eps, "select"):
        return list(eps.select(group=ENTRY_POINT_GROUP))
    return list(eps.get(ENTRY_POINT_GROUP, []))


def _dist_name(entry_point: Any) -> str | None:
    dist = getattr(entry_point, "dist", None)
    name = getattr(dist, "name", None)
    return str(name) if name else None


def discover_content_packs(entry_points: Iterable[Any] | None = None) -> dict[str, ContentPack]:
    """Return installed content packs keyed by entry point name."""
    discovered: dict[str, ContentPack] = {}
    for entry_point in entry_points if entry_points is not None else _entry_points():
        getter = entry_point.load()
        root = Path(getter()).expanduser().resolve()
        discovered[str(entry_point.name)] = ContentPack(
            name=str(entry_point.name),
            root=root,
            distribution=_dist_name(entry_point),
        )
    return dict(sorted(discovered.items()))


def resolve_content_pack(
    name: str,
    entry_points: Iterable[Any] | None = None,
) -> ContentPack:
    """Resolve one installed content pack by name."""
    packs = discover_content_packs(entry_points)
    try:
        return packs[name]
    except KeyError as exc:
        available = ", ".join(packs) or "none"
        raise ContentPackNotFoundError(
            f"Content pack '{name}' is not installed. Available content packs: {available}."
        ) from exc


def resolve_selected_content_root(
    *,
    content: str | None,
    content_root: str | Path | None,
    configured_content_root: str | Path | None,
    entry_points: Iterable[Any] | None = None,
) -> Path:
    """Resolve CLI/env content selection into a concrete filesystem root."""
    if content and content_root:
        raise ContentRootSelectionError("Use either --content or --content-root, not both.")

    if content:
        return resolve_content_pack(content, entry_points).root

    selected_root = content_root if content_root is not None else configured_content_root
    if selected_root is None:
        raise ContentRootSelectionError(
            "No content pack or content root selected. Install a content pack and run "
            "`cert-pepper ingest --content <name>`, or pass --content-root PATH."
        )

    return Path(selected_root).expanduser().resolve()
```

- [ ] **Step 2: Run discovery tests**

Run:

```bash
uv run pytest tests/test_content_packs.py -q
```

Expected: PASS.

- [ ] **Step 3: Commit**

```bash
git add cert_pepper/content_packs.py tests/test_content_packs.py
git commit -m "Add content pack discovery"
```

---

### Task 4: Make Content Root Optional In Settings

**Files:**
- Modify: `cert_pepper/config.py`
- Test: `tests/test_content_packs.py`

- [ ] **Step 1: Write failing settings tests**

Append to `tests/test_content_packs.py`:

```python
def test_settings_content_root_defaults_to_none(monkeypatch: pytest.MonkeyPatch) -> None:
    from cert_pepper.config import Settings

    monkeypatch.delenv("CONTENT_ROOT", raising=False)

    settings = Settings(_env_file=None)

    assert settings.content_root is None


def test_settings_requires_content_root_for_content_paths() -> None:
    from cert_pepper.config import Settings

    settings = Settings(content_root=None, _env_file=None)

    with pytest.raises(ValueError, match="CONTENT_ROOT is not configured"):
        _ = settings.questions_dir
```

- [ ] **Step 2: Run tests and verify failure**

Run:

```bash
uv run pytest tests/test_content_packs.py::test_settings_content_root_defaults_to_none tests/test_content_packs.py::test_settings_requires_content_root_for_content_paths -q
```

Expected: FAIL because `content_root` currently defaults to a path and path properties do not raise.

- [ ] **Step 3: Update settings**

Modify `cert_pepper/config.py`:

```python
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    anthropic_api_key: str = ""
    db_path: Path = Path("./cert_pepper.db")
    content_root: Path | None = None
    haiku_model: str = "claude-haiku-4-5-20251001"
    sonnet_model: str = "claude-sonnet-4-6"
    default_session_size: int = 10
    mastery_threshold: float = 0.85

    @property
    def db_url(self) -> str:
        return f"sqlite+aiosqlite:///{self.db_path}"

    def require_content_root(self) -> Path:
        if self.content_root is None:
            raise ValueError(
                "CONTENT_ROOT is not configured. Use --content, --content-root, "
                "or set CONTENT_ROOT in your environment."
            )
        return self.content_root

    @property
    def questions_dir(self) -> Path:
        return self.require_content_root() / "practice-questions"

    @property
    def flashcards_path(self) -> Path:
        return self.require_content_root() / "flashcards" / "key-concepts.md"

    @property
    def acronyms_path(self) -> Path:
        return self.require_content_root() / "acronyms.md"

    @property
    def domains_dir(self) -> Path:
        return self.require_content_root() / "domains"


def get_settings() -> Settings:
    return Settings()
```

- [ ] **Step 4: Run tests**

Run:

```bash
uv run pytest tests/test_content_packs.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add cert_pepper/config.py tests/test_content_packs.py
git commit -m "Make content root selection explicit"
```

---

### Task 5: Add CLI Content Pack Commands And Selection

**Files:**
- Modify: `cert_pepper/cli/main.py`
- Create: `tests/test_content_pack_cli.py`

- [ ] **Step 1: Write failing CLI tests**

Create `tests/test_content_pack_cli.py`:

```python
"""CLI tests for content pack selection."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from cert_pepper.cli.main import app
from cert_pepper.content_packs import ContentPack


runner = CliRunner()


def test_content_list_shows_installed_pack(tmp_path: Path) -> None:
    pack = ContentPack(name="demo", root=tmp_path, distribution="demo-dist")

    with patch("cert_pepper.cli.main.discover_content_packs", return_value={"demo": pack}):
        result = runner.invoke(app, ["content", "list"])

    assert result.exit_code == 0
    assert "demo" in result.output
    assert "demo-dist" in result.output


def test_content_path_prints_pack_root(tmp_path: Path) -> None:
    pack = ContentPack(name="demo", root=tmp_path, distribution="demo-dist")

    with patch("cert_pepper.cli.main.resolve_content_pack", return_value=pack):
        result = runner.invoke(app, ["content", "path", "demo"])

    assert result.exit_code == 0
    assert str(tmp_path) in result.output


def test_content_installed_alias_lists_packs(tmp_path: Path) -> None:
    pack = ContentPack(name="demo", root=tmp_path, distribution="demo-dist")

    with patch("cert_pepper.cli.main.discover_content_packs", return_value={"demo": pack}):
        result = runner.invoke(app, ["content", "installed"])

    assert result.exit_code == 0
    assert "demo" in result.output


def test_ingest_rejects_content_and_content_root(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        ["ingest", "--content", "demo", "--content-root", str(tmp_path), "--dry-run"],
    )

    assert result.exit_code != 0
    assert "Use either --content or --content-root" in result.output
```

- [ ] **Step 2: Run CLI tests and verify failure**

Run:

```bash
uv run pytest tests/test_content_pack_cli.py -q
```

Expected: FAIL because `content` commands and `--content` do not exist yet.

- [ ] **Step 3: Add content command group and ingestion selection**

Modify `cert_pepper/cli/main.py`:

```python
from pathlib import Path

import typer

from cert_pepper.content_packs import (
    ContentPackError,
    discover_content_packs,
    resolve_content_pack,
    resolve_selected_content_root,
)
```

Add a command group near the other groups:

```python
content_app = typer.Typer(help="Discover and inspect optional exam content packs.")
app.add_typer(content_app, name="content")
```

Add helper:

```python
def _selected_settings(
    *,
    content: str | None,
    content_root: str | None,
) -> "Settings":
    from cert_pepper.config import Settings, get_settings

    base = get_settings()
    selected_root = resolve_selected_content_root(
        content=content,
        content_root=Path(content_root) if content_root else None,
        configured_content_root=base.content_root,
    )
    return Settings(
        anthropic_api_key=base.anthropic_api_key,
        db_path=base.db_path,
        content_root=selected_root,
        haiku_model=base.haiku_model,
        sonnet_model=base.sonnet_model,
        default_session_size=base.default_session_size,
        mastery_threshold=base.mastery_threshold,
    )
```

Add content commands:

```python
@content_app.command("list")
def content_list() -> None:
    """List installed optional content packs."""
    from rich.console import Console
    from rich.table import Table

    console = Console()
    packs = discover_content_packs()
    table = Table(title="Installed Content Packs", show_header=True)
    table.add_column("Name", style="cyan")
    table.add_column("Distribution")
    table.add_column("Path")
    for pack in packs.values():
        table.add_row(pack.name, pack.distribution or "-", str(pack.root))
    console.print(table)
    if not packs:
        console.print("[yellow]No content packs installed.[/yellow]")


@content_app.command("installed")
def content_installed() -> None:
    """Alias for listing installed optional content packs."""
    content_list()


@content_app.command("path")
def content_path(name: str = typer.Argument(..., help="Content pack name.")) -> None:
    """Print the filesystem path for an installed content pack."""
    from rich.console import Console

    console = Console()
    try:
        pack = resolve_content_pack(name)
    except ContentPackError as exc:
        raise typer.BadParameter(str(exc)) from exc
    console.print(str(pack.root))
```

Update `ingest` signature:

```python
def ingest(
    dry_run: bool = typer.Option(False, "--dry-run", help="Parse only, don't write to DB."),
    content: str | None = typer.Option(
        None, "--content", help="Installed content pack name, e.g. security-plus."
    ),
    content_root: str | None = typer.Option(
        None, "--content-root", help="Path to local exam content root."
    ),
) -> None:
```

Inside `ingest`, replace current settings selection with:

```python
    try:
        settings = _selected_settings(content=content, content_root=content_root)
    except ContentPackError as exc:
        raise typer.BadParameter(str(exc)) from exc
```

Update `upgrade` similarly:

```python
def upgrade(
    skip_ingest: bool = typer.Option(False, "--skip-ingest", help="Skip content re-ingestion."),
    content: str | None = typer.Option(
        None, "--content", help="Installed content pack name, e.g. security-plus."
    ),
    content_root: str | None = typer.Option(
        None, "--content-root", help="Path to local exam content root."
    ),
) -> None:
```

and when ingesting:

```python
        try:
            settings = _selected_settings(content=content, content_root=content_root)
        except ContentPackError as exc:
            raise typer.BadParameter(str(exc)) from exc
```

- [ ] **Step 4: Run CLI tests**

Run:

```bash
uv run pytest tests/test_content_pack_cli.py tests/test_content_packs.py -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add cert_pepper/cli/main.py tests/test_content_pack_cli.py
git commit -m "Add content pack CLI support"
```

---

### Task 6: Add Minimal Core Fixture And Retarget Core Parser Tests

**Files:**
- Create: `tests/fixtures/minimal-exam/exam.yaml`
- Create: `tests/fixtures/minimal-exam/practice-questions/domain1-practice.md`
- Create: `tests/fixtures/minimal-exam/flashcards/key-concepts.md`
- Create: `tests/fixtures/minimal-exam/acronyms.md`
- Modify: `tests/test_ingestion.py`

- [ ] **Step 1: Add minimal fixture exam**

Create `tests/fixtures/minimal-exam/exam.yaml`:

```yaml
code: "MIN-001"
name: "Minimal Fixture Exam"
vendor: "CertPepper"
passing_score: 70
max_score: 100
domains:
  - number: 1
    name: "Fixture Domain"
    weight_pct: 100.0
```

Create `tests/fixtures/minimal-exam/practice-questions/domain1-practice.md`:

```markdown
# Domain 1 Practice Questions - Fixture Domain

---

**Q1.** Which option verifies that parser fixtures are working?

A) Ignore the fixture
B) Parse the fixture content
C) Delete the fixture
D) Skip all questions

<details><summary>Answer</summary>

**B) Parse the fixture content**

Parsing the fixture content proves that the markdown question parser still works
without depending on heavy bundled exam examples.

</details>
```

Create `tests/fixtures/minimal-exam/flashcards/key-concepts.md`:

```markdown
# Minimal Fixture Flashcards

## Fixture Domain

**Fixture card** -> This line intentionally uses ASCII arrow text and should be ignored.

**Parser card** → A valid flashcard line for parser tests. | Valid fixture
```

Create `tests/fixtures/minimal-exam/acronyms.md`:

```markdown
# Minimal Fixture Acronyms

## Fixture Terms

| Acronym | Full Term |
|---------|-----------|
| MIN | Minimal |
```

- [ ] **Step 2: Update real-content parser tests**

In `tests/test_ingestion.py`, replace `REPO_ROOT = Path(__file__).parent.parent.parent` with:

```python
REPO_ROOT = Path(__file__).parent / "fixtures" / "minimal-exam"
```

Replace real content expectations:

```python
assert len(q) >= 1
assert len(acronyms) >= 1
assert len(cards) >= 1
```

- [ ] **Step 3: Run ingestion tests**

Run:

```bash
uv run pytest tests/test_ingestion.py -q
```

Expected: PASS.

- [ ] **Step 4: Commit**

```bash
git add tests/fixtures/minimal-exam tests/test_ingestion.py
git commit -m "Use minimal fixture for core ingestion tests"
```

---

### Task 7: Update Core Docs For Content Packs

**Files:**
- Modify: `.env.example`
- Modify: `README.md`
- Modify: `docs/content-format.md`
- Modify: `docs/security-plus-in-10-days.md`

- [ ] **Step 1: Update `.env.example`**

Replace the content root comments with:

```dotenv
# Optional local content root for authored markdown content.
# Most users should install a content pack and run:
#   cert-pepper ingest --content security-plus
# CONTENT_ROOT=/path/to/your/content
```

- [ ] **Step 2: Update README quick start**

Change Quick Start ingestion commands to:

```bash
# Set up a database and install a content pack
uv run cert-pepper db init
uv pip install git+https://github.com/cert-pepper/cert-pepper-content-security-plus
uv run cert-pepper content list
uv run cert-pepper ingest --content security-plus
uv run cert-pepper study --exam SY0-701
```

Replace the "Adding Your Own Exam" section with:

```markdown
## Using Content Packs And Custom Content

CertPepper core does not bundle full exam banks. Install a content pack, then
ingest it:

```bash
uv pip install git+https://github.com/cert-pepper/cert-pepper-content-security-plus
uv run cert-pepper ingest --content security-plus
```

Installed packs can be inspected with:

```bash
uv run cert-pepper content list
uv run cert-pepper content path security-plus
cert-pepper content installed
```

For local authored content, create a directory in CertPepper's markdown format
and run:

```bash
uv run cert-pepper ingest --content-root /path/to/your/content
```
```

Update repository layout so `examples/` is replaced by:

```text
tests/fixtures/minimal-exam/ — tiny parser fixture, not a bundled bank
```

- [ ] **Step 3: Update content format docs**

Add this section near the end of `docs/content-format.md`:

```markdown
## Packaging As A Content Pack

A content pack is a Python package that ships one content root and exposes it
through the `cert_pepper.content_packs` entry point group.

```toml
[project.entry-points."cert_pepper.content_packs"]
security-plus = "cert_pepper_content_security_plus:get_content_root"
```

The function should return the package's content directory:

```python
from pathlib import Path

def get_content_root() -> Path:
    return Path(__file__).parent / "content"
```

Users ingest an installed pack with:

```bash
cert-pepper ingest --content security-plus
```
```

- [ ] **Step 4: Update Security+ in 10 Days setup**

In `docs/security-plus-in-10-days.md`, replace any setup that assumes
`examples/security-plus` with:

```bash
uv sync
uv pip install git+https://github.com/cert-pepper/cert-pepper-content-security-plus
uv run cert-pepper db init
uv run cert-pepper ingest --content security-plus
```

Mention `CONTENT_ROOT` only as an advanced local-authoring option.

- [ ] **Step 5: Run docs grep**

Run:

```bash
rg "examples/security-plus|bundled Security\\+|CONTENT_ROOT=./examples" README.md docs .env.example
```

Expected: no stale default-bundled-content references.

- [ ] **Step 6: Commit**

```bash
git add .env.example README.md docs/content-format.md docs/security-plus-in-10-days.md
git commit -m "Document optional content packs"
```

---

### Task 8: Create Content Pack Project Skeletons

**Files:**
- Create sibling directories:
  - `../cert-pepper-content-security-plus`
  - `../cert-pepper-content-secai-plus`
  - `../cert-pepper-content-alabama-permit`
  - `../cert-pepper-content-secot-plus`

- [ ] **Step 1: Create a shell helper to scaffold one pack**

Run from `/home/ubuntu/github/cert-pepper`:

```bash
for pack in security-plus secai-plus alabama-permit secot-plus; do
  mkdir -p "../cert-pepper-content-${pack}/src"
  mkdir -p "../cert-pepper-content-${pack}/tests"
done
```

- [ ] **Step 2: Add package metadata, entry points, and README files**

Run:

```bash
create_pack_files() {
  pack="$1"
  import_name="$2"
  entry_name="$3"
  title="$4"
  description="$5"
  repo="cert-pepper-content-${pack}"
  root="../${repo}"
  package_dir="${root}/src/${import_name}"
  mkdir -p "${package_dir}"

  cat > "${root}/pyproject.toml" <<EOF
[project]
name = "cert-pepper-content-${pack}"
version = "0.1.0"
description = "${description}"
readme = "README.md"
requires-python = ">=3.12"
license = { text = "MIT" }
dependencies = []

[project.entry-points."cert_pepper.content_packs"]
${entry_name} = "${import_name}:get_content_root"

[build-system]
requires = ["setuptools>=69", "wheel"]
build-backend = "setuptools.build_meta"

[tool.setuptools.packages.find]
where = ["src"]

[tool.setuptools.package-data]
${import_name} = ["content/**/*"]

[dependency-groups]
dev = [
    "pytest>=9.0.3",
]
EOF

  cat > "${package_dir}/__init__.py" <<'EOF'
"""CertPepper content pack."""

from pathlib import Path


def get_content_root() -> Path:
    """Return this package's CertPepper content root."""
    return Path(__file__).parent / "content"
EOF

  cat > "${root}/README.md" <<EOF
# ${title}

Optional CertPepper content pack.

## Use

\`\`\`bash
uv pip install git+https://github.com/cert-pepper/${repo}
uv run cert-pepper ingest --content ${entry_name}
\`\`\`
EOF
}

create_pack_files \
  "security-plus" \
  "cert_pepper_content_security_plus" \
  "security-plus" \
  "CompTIA Security+ CertPepper Content Pack" \
  "Optional CompTIA Security+ content pack for CertPepper."

create_pack_files \
  "secai-plus" \
  "cert_pepper_content_secai_plus" \
  "secai-plus" \
  "CompTIA SecAI+ CertPepper Content Pack" \
  "Optional CompTIA SecAI+ content pack for CertPepper."

create_pack_files \
  "alabama-permit" \
  "cert_pepper_content_alabama_permit" \
  "alabama-permit" \
  "Alabama Permit CertPepper Content Pack" \
  "Optional Alabama permit content pack for CertPepper."

create_pack_files \
  "secot-plus" \
  "cert_pepper_content_secot_plus" \
  "secot-plus" \
  "CompTIA SecOT+ CertPepper Content Pack" \
  "Optional CompTIA SecOT+ heavy content pack for CertPepper."
```

- [ ] **Step 3: Do not commit yet**

Pack content and validation tests are added in following tasks before each pack
gets its first commit.

---

### Task 9: Move Existing Example Content Into Packs

**Files:**
- Read from core:
  - `examples/security-plus`
  - `examples/secai-plus`
  - `examples/alabama-permit`
- Write to sibling packs under `src/<import_name>/content`

- [ ] **Step 1: Copy content into pack package data**

Run:

```bash
cp -R examples/security-plus "../cert-pepper-content-security-plus/src/cert_pepper_content_security_plus/content"
cp -R examples/secai-plus "../cert-pepper-content-secai-plus/src/cert_pepper_content_secai_plus/content"
cp -R examples/alabama-permit "../cert-pepper-content-alabama-permit/src/cert_pepper_content_alabama_permit/content"
```

- [ ] **Step 2: Add parser validation test to each copied pack**

Run:

```bash
create_pack_test() {
  pack="$1"
  import_name="$2"
  root="../cert-pepper-content-${pack}"
  cat > "${root}/tests/test_pack_content.py" <<EOF
from cert_pepper.ingestion.acronyms import parse_acronyms
from cert_pepper.ingestion.exam_yaml import parse_exam_yaml
from cert_pepper.ingestion.flashcards import parse_flashcards
from cert_pepper.ingestion.questions import parse_all_questions
from ${import_name} import get_content_root


def test_pack_content_parses() -> None:
    root = get_content_root()
    exam = parse_exam_yaml(root / "exam.yaml")
    questions = parse_all_questions(root / "practice-questions")
    flashcards = parse_flashcards(root / "flashcards" / "key-concepts.md")
    acronyms = parse_acronyms(root / "acronyms.md")

    assert exam.code
    assert questions
    assert flashcards
    assert acronyms
EOF
}

create_pack_test "security-plus" "cert_pepper_content_security_plus"
create_pack_test "secai-plus" "cert_pepper_content_secai_plus"
create_pack_test "alabama-permit" "cert_pepper_content_alabama_permit"
```

- [ ] **Step 3: Run validation for each copied pack**

Run:

```bash
for pack in security-plus secai-plus alabama-permit; do
  (cd "../cert-pepper-content-${pack}" && uv run --with-editable ../cert-pepper --with pytest pytest -q)
done
```

Expected: each pack reports PASS.

- [ ] **Step 4: Commit each copied pack**

Run in each sibling pack:

```bash
git init
git add .
git commit -m "Initial CertPepper content pack"
```

---

### Task 10: Export SecOT+ Heavy DB Bank Into Its Content Pack

**Files:**
- Read: `cert_pepper.db`
- Write: `../cert-pepper-content-secot-plus/src/cert_pepper_content_secot_plus/content/...`

- [ ] **Step 1: Export SecOT+ content from the verified DB**

Run:

```bash
uv run python - <<'PY'
from __future__ import annotations

import sqlite3
from collections import defaultdict
from pathlib import Path

db = Path("cert_pepper.db")
out = Path("../cert-pepper-content-secot-plus/src/cert_pepper_content_secot_plus/content")
out.mkdir(parents=True, exist_ok=True)
(out / "practice-questions").mkdir(exist_ok=True)
(out / "flashcards").mkdir(exist_ok=True)

conn = sqlite3.connect(db)
conn.row_factory = sqlite3.Row
cert = conn.execute(
    "SELECT * FROM certifications WHERE code='SOT-001'"
).fetchone()
if cert is None:
    raise SystemExit("SOT-001 not found in cert_pepper.db")

domains = conn.execute(
    "SELECT * FROM domains WHERE certification_id=? ORDER BY number",
    (cert["id"],),
).fetchall()

with (out / "exam.yaml").open("w", encoding="utf-8") as fh:
    fh.write(f'code: "{cert["code"]}"\n')
    fh.write(f'name: "{cert["name"]}"\n')
    fh.write(f'vendor: "{cert["vendor"]}"\n')
    fh.write(f'passing_score: {cert["passing_score"]}\n')
    fh.write(f'max_score: {cert["max_score"]}\n')
    fh.write("domains:\n")
    for domain in domains:
        fh.write(f'  - number: {domain["number"]}\n')
        fh.write(f'    name: "{domain["name"]}"\n')
        fh.write(f'    weight_pct: {domain["weight_pct"]:.1f}\n')

for domain in domains:
    rows = conn.execute(
        """
        SELECT * FROM questions
        WHERE domain_id=?
        ORDER BY number
        """,
        (domain["id"],),
    ).fetchall()
    path = out / "practice-questions" / f'domain{domain["number"]}-practice.md'
    with path.open("w", encoding="utf-8") as fh:
        fh.write(f'# Domain {domain["number"]} Practice Questions - {domain["name"]}\n\n')
        for i, q in enumerate(rows):
            if i:
                fh.write("---\n\n")
            fh.write(f'**Q{q["number"]}.** {q["stem"]}\n\n')
            fh.write(f'A) {q["option_a"]}\n')
            fh.write(f'B) {q["option_b"]}\n')
            fh.write(f'C) {q["option_c"]}\n')
            fh.write(f'D) {q["option_d"]}\n\n')
            fh.write("<details><summary>Answer</summary>\n\n")
            correct_text = q[f'option_{q["correct_answer"].lower()}']
            fh.write(f'**{q["correct_answer"]}) {correct_text}**\n\n')
            fh.write(f'{q["explanation"]}\n\n')
            fh.write("</details>\n\n")

flashcards = conn.execute(
    """
    SELECT category, front, back, tip FROM flashcards
    WHERE certification_id=?
    ORDER BY category, front
    """,
    (cert["id"],),
).fetchall()
cards_by_category: dict[str, list[sqlite3.Row]] = defaultdict(list)
for row in flashcards:
    cards_by_category[row["category"]].append(row)

with (out / "flashcards" / "key-concepts.md").open("w", encoding="utf-8") as fh:
    fh.write("# CompTIA SecOT+ Key Concepts Flashcards\n\n")
    for category in sorted(cards_by_category):
        fh.write(f"## {category}\n\n")
        for card in cards_by_category[category]:
            tip = f' | {card["tip"]}' if card["tip"] else ""
            fh.write(f'**{card["front"]}** → {card["back"]}{tip}\n\n')

acronyms = conn.execute(
    """
    SELECT acronym, full_term, category FROM acronyms
    WHERE certification_id=?
    ORDER BY category, acronym
    """,
    (cert["id"],),
).fetchall()
acro_by_category: dict[str, list[sqlite3.Row]] = defaultdict(list)
for row in acronyms:
    acro_by_category[row["category"]].append(row)

with (out / "acronyms.md").open("w", encoding="utf-8") as fh:
    fh.write("# CompTIA SecOT+ Acronyms\n\n")
    for category in sorted(acro_by_category):
        fh.write(f"## {category}\n\n")
        fh.write("| Acronym | Full Term |\n")
        fh.write("|---------|-----------|\n")
        for row in acro_by_category[category]:
            fh.write(f'| {row["acronym"]} | {row["full_term"]} |\n')
        fh.write("\n")

conn.close()
PY
```

- [ ] **Step 2: Add SecOT+ validation test**

Create `../cert-pepper-content-secot-plus/tests/test_pack_content.py`:

```python
from cert_pepper.ingestion.acronyms import parse_acronyms
from cert_pepper.ingestion.exam_yaml import parse_exam_yaml
from cert_pepper.ingestion.flashcards import parse_flashcards
from cert_pepper.ingestion.questions import parse_all_questions
from cert_pepper_content_secot_plus import get_content_root


def test_pack_content_parses() -> None:
    root = get_content_root()
    exam = parse_exam_yaml(root / "exam.yaml")
    questions = parse_all_questions(root / "practice-questions")
    flashcards = parse_flashcards(root / "flashcards" / "key-concepts.md")
    acronyms = parse_acronyms(root / "acronyms.md")

    assert exam.code == "SOT-001"
    assert len(exam.domains) == 6
    assert len(questions) == 600
    assert len(flashcards) >= 300
    assert len(acronyms) >= 50
```

- [ ] **Step 3: Run SecOT+ pack validation**

Run:

```bash
(cd ../cert-pepper-content-secot-plus && uv run --with-editable ../cert-pepper --with pytest pytest -q)
```

Expected: PASS.

- [ ] **Step 4: Commit SecOT+ pack**

```bash
cd ../cert-pepper-content-secot-plus
git init
git add .
git commit -m "Initial SecOT+ heavy content pack"
cd ../cert-pepper
```

---

### Task 11: Remove Heavy Examples From Core

**Files:**
- Delete: `examples/security-plus`
- Delete: `examples/secai-plus`
- Delete: `examples/alabama-permit`
- Modify references discovered by grep.

- [ ] **Step 1: Remove example directories from core**

Run:

```bash
git rm -r examples/security-plus examples/secai-plus examples/alabama-permit
```

- [ ] **Step 2: Search for stale example paths**

Run:

```bash
rg "examples/(security-plus|secai-plus|alabama-permit)|CONTENT_ROOT=./examples|bundled Security\\+" .
```

Expected: remaining references are historical design docs only. Product docs and active tests should not point to removed examples.

- [ ] **Step 3: Run core tests affected by removal**

Run:

```bash
uv run pytest tests/test_ingestion.py tests/test_content_packs.py tests/test_content_pack_cli.py -q
```

Expected: PASS.

- [ ] **Step 4: Commit**

```bash
git add -A examples README.md docs .env.example tests cert_pepper
git commit -m "Move bundled examples to optional content packs"
```

---

### Task 12: Validate Editable Content Pack Install Flow

**Files:**
- Core repo plus sibling content packs.

- [ ] **Step 1: Install content packs editable into the core environment**

Run:

```bash
uv pip install -e ../cert-pepper-content-security-plus
uv pip install -e ../cert-pepper-content-secai-plus
uv pip install -e ../cert-pepper-content-alabama-permit
uv pip install -e ../cert-pepper-content-secot-plus
```

- [ ] **Step 2: Verify content discovery**

Run:

```bash
uv run cert-pepper content list
```

Expected: output includes `security-plus`, `secai-plus`, `alabama-permit`, and `secot-plus`.

- [ ] **Step 3: Verify dry-run ingestion for each pack**

Run:

```bash
uv run cert-pepper ingest --content security-plus --dry-run
uv run cert-pepper ingest --content secai-plus --dry-run
uv run cert-pepper ingest --content alabama-permit --dry-run
uv run cert-pepper ingest --content secot-plus --dry-run
```

Expected: each command exits 0 and prints nonzero content counts.

- [ ] **Step 4: Run full core verification**

Run:

```bash
uv run ruff check cert_pepper/
uv run mypy cert_pepper/
uv run pytest --tb=short -q
```

Expected:

- Ruff: `All checks passed!`
- mypy: `Success: no issues found`
- pytest: all tests pass.

- [ ] **Step 5: Commit any missed core validation fixes**

If Task 12 requires small fixes, commit them:

```bash
git add cert_pepper tests README.md docs .env.example
git commit -m "Validate content pack install workflow"
```

---

### Task 13: Final Status And Handoff

**Files:**
- Core repo git status.
- Each sibling content-pack repo git status.

- [ ] **Step 1: Confirm core status**

Run:

```bash
git status --short --branch
git log --oneline --decorate --max-count=8
```

Expected: only pre-existing unrelated dirty files remain in core, or a clean tree if those were already handled separately.

- [ ] **Step 2: Confirm pack statuses**

Run:

```bash
for pack in security-plus secai-plus alabama-permit secot-plus; do
  echo "== ${pack} =="
  (cd "../cert-pepper-content-${pack}" && git status --short --branch && git log --oneline --max-count=3)
done
```

Expected: each pack repo is clean with an initial commit.

- [ ] **Step 3: Report outcome**

Report:

- Core commands added.
- Core examples removed.
- Content pack repo paths.
- Validation results.
- Any remaining uncommitted files that pre-existed the work.
