"""Discovery and resolution for optional CertPepper content packs."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from typing import Any, cast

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
    return list(cast(Any, eps).get(ENTRY_POINT_GROUP, []))


def _dist_name(entry_point: Any) -> str | None:
    dist = getattr(entry_point, "dist", None)
    name = getattr(dist, "name", None)
    return str(name) if name else None


def discover_content_packs(entry_points: Iterable[Any] | None = None) -> dict[str, ContentPack]:
    """Return installed content packs keyed by entry point name."""
    entry_points_by_name: dict[str, list[Any]] = {}
    for entry_point in entry_points if entry_points is not None else _entry_points():
        entry_points_by_name.setdefault(str(entry_point.name), []).append(entry_point)

    for name, named_entry_points in sorted(entry_points_by_name.items()):
        if len(named_entry_points) > 1:
            distributions = sorted(
                _dist_name(entry_point) or "unknown" for entry_point in named_entry_points
            )
            raise ContentPackError(
                f"Duplicate content pack entry point '{name}' found in distributions "
                f"{', '.join(distributions)}."
            )

    discovered: dict[str, ContentPack] = {}
    for name, named_entry_points in sorted(entry_points_by_name.items()):
        entry_point = named_entry_points[0]
        distribution = _dist_name(entry_point)
        getter = entry_point.load()
        root = Path(getter()).expanduser().resolve()
        discovered[name] = ContentPack(
            name=name,
            root=root,
            distribution=distribution,
        )
    return discovered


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
