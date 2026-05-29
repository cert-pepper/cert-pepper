"""CLI tests for content pack selection."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

from typer.testing import CliRunner

from cert_pepper.cli.main import app
from cert_pepper.content_packs import ContentPack, ContentPackError

runner = CliRunner()
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def plain_output(output: str) -> str:
    return ANSI_RE.sub("", output)


class AsyncSessionContext:
    def __init__(self, session: object) -> None:
        self.session = session

    async def __aenter__(self) -> object:
        return self.session

    async def __aexit__(self, *args: Any) -> None:
        return None


INGESTION_COUNTS = {"questions": 1, "flashcards": 2, "acronyms": 3}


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


def test_content_list_reports_discovery_errors() -> None:
    with patch(
        "cert_pepper.cli.main.discover_content_packs",
        side_effect=ContentPackError("boom"),
    ):
        result = runner.invoke(app, ["content", "list"])

    assert result.exit_code != 0
    assert "boom" in result.output


def test_ingest_rejects_content_and_content_root(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        ["ingest", "--content", "demo", "--content-root", str(tmp_path), "--dry-run"],
    )

    assert result.exit_code != 0
    output = plain_output(result.output)
    assert "Use either --content" in output
    assert "or --content-root" in output


def test_upgrade_skip_ingest_rejects_content_and_content_root(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        ["upgrade", "--skip-ingest", "--content", "demo", "--content-root", str(tmp_path)],
    )

    assert result.exit_code != 0
    output = plain_output(result.output)
    assert "Use either --content" in output
    assert "or --content-root" in output


def test_upgrade_skip_ingest_rejects_content() -> None:
    result = runner.invoke(app, ["upgrade", "--skip-ingest", "--content", "demo"])

    assert result.exit_code != 0
    output = plain_output(result.output)
    assert "--content" in output
    assert "cannot be" in output
    assert "used with --skip-ingest" in output


def test_upgrade_skip_ingest_rejects_content_root(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        ["upgrade", "--skip-ingest", "--content-root", str(tmp_path)],
    )

    assert result.exit_code != 0
    output = plain_output(result.output)
    assert "--content-root" in output
    assert "cannot" in output
    assert "be used with --skip-ingest" in output


def test_upgrade_invalid_content_does_not_run_migrations() -> None:
    init_db = AsyncMock()

    with (
        patch(
            "cert_pepper.content_packs.resolve_content_pack",
            side_effect=ContentPackError("missing content"),
        ),
        patch("cert_pepper.db.connection.init_db", init_db),
    ):
        result = runner.invoke(app, ["upgrade", "--content", "missing"])

    assert result.exit_code != 0
    assert "missing content" in result.output
    init_db.assert_not_awaited()


def test_ingest_content_uses_resolved_pack_root(tmp_path: Path) -> None:
    pack = ContentPack(name="demo", root=tmp_path, distribution="demo-dist")
    session = object()
    run_ingestion = AsyncMock(return_value=INGESTION_COUNTS)

    with (
        patch("cert_pepper.content_packs.resolve_content_pack", return_value=pack),
        patch(
            "cert_pepper.db.connection.get_session",
            return_value=AsyncSessionContext(session),
        ),
        patch("cert_pepper.ingestion.loader.run_ingestion", run_ingestion),
    ):
        result = runner.invoke(app, ["ingest", "--content", "demo", "--dry-run"])

    assert result.exit_code == 0
    run_ingestion.assert_awaited_once()
    await_args = run_ingestion.await_args
    assert await_args is not None
    args, kwargs = await_args
    assert args[0] is session
    assert args[1].content_root == tmp_path
    assert kwargs == {"dry_run": True}


def test_upgrade_content_uses_resolved_pack_root(tmp_path: Path) -> None:
    pack = ContentPack(name="demo", root=tmp_path, distribution="demo-dist")
    session = object()
    init_db = AsyncMock()
    run_ingestion = AsyncMock(return_value=INGESTION_COUNTS)

    with (
        patch("cert_pepper.content_packs.resolve_content_pack", return_value=pack),
        patch("cert_pepper.db.connection.init_db", init_db),
        patch(
            "cert_pepper.db.connection.get_session",
            return_value=AsyncSessionContext(session),
        ),
        patch("cert_pepper.ingestion.loader.run_ingestion", run_ingestion),
    ):
        result = runner.invoke(app, ["upgrade", "--content", "demo"])

    assert result.exit_code == 0
    init_db.assert_awaited_once()
    run_ingestion.assert_awaited_once()
    await_args = run_ingestion.await_args
    assert await_args is not None
    args, kwargs = await_args
    assert args[0] is session
    assert args[1].content_root == tmp_path
    assert kwargs == {}
