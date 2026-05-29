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


class FailingLoadEntryPoint(FakeEntryPoint):
    def load(self):
        raise RuntimeError("load should not be called")


def test_discover_content_packs_loads_entry_point_roots(tmp_path: Path) -> None:
    from cert_pepper.content_packs import discover_content_packs

    root = tmp_path / "content"
    root.mkdir()

    packs = discover_content_packs([FakeEntryPoint("demo", root)])

    assert list(packs) == ["demo"]
    assert packs["demo"].name == "demo"
    assert packs["demo"].root == root.resolve()
    assert packs["demo"].distribution == "fake-dist"


def test_discover_content_packs_rejects_duplicate_entry_point_names(tmp_path: Path) -> None:
    from cert_pepper.content_packs import ContentPackError, discover_content_packs

    first_root = tmp_path / "first"
    second_root = tmp_path / "second"
    first_root.mkdir()
    second_root.mkdir()

    with pytest.raises(ContentPackError) as exc_info:
        discover_content_packs(
            [
                FailingLoadEntryPoint("demo", first_root, dist_name="first-dist"),
                FakeEntryPoint("demo", second_root, dist_name="second-dist"),
            ]
        )

    message = str(exc_info.value)
    assert "demo" in message
    assert "first-dist" in message
    assert "second-dist" in message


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

    with pytest.raises(ContentPackNotFoundError) as exc_info:
        resolve_content_pack("missing", [FakeEntryPoint("demo", root)])

    message = str(exc_info.value)
    assert "missing" in message
    assert "demo" in message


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
    configured_root = tmp_path / "configured"
    configured_root.mkdir()

    selected = resolve_selected_content_root(
        content="demo",
        content_root=None,
        configured_content_root=configured_root,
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


def test_resolve_selected_content_root_uses_configured_root(tmp_path: Path) -> None:
    from cert_pepper.content_packs import resolve_selected_content_root

    selected = resolve_selected_content_root(
        content=None,
        content_root=None,
        configured_content_root=tmp_path,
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
