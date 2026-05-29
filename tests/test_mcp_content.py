"""Behavior tests for the content MCP helpers."""

from __future__ import annotations

import json

from cert_pepper.db.connection import get_session
from cert_pepper.ingestion.loader import ingest_acronyms
from cert_pepper.models.content import ParsedAcronym


async def test_lookup_acronym_uses_exam_code_when_acronym_overlaps(db) -> None:
    from cert_pepper.mcp.content import lookup_acronym
    from tests.conftest import seed_certification

    async with get_session() as session:
        security_id = await seed_certification(
            session,
            code="SY0-701-ALT",
            name="Security+ Alternate",
        )
        secot_id = await seed_certification(
            session,
            code="SOT-001",
            name="SecOT+",
        )
        await ingest_acronyms(
            session,
            [
                ParsedAcronym(
                    acronym="IOC",
                    full_term="Indicator of Compromise",
                    category="Security Operations",
                )
            ],
            cert_id=security_id,
        )
        await ingest_acronyms(
            session,
            [
                ParsedAcronym(
                    acronym="IOC",
                    full_term="Input/Output Controller",
                    category="Operational Technology",
                )
            ],
            cert_id=secot_id,
        )
        await session.commit()

    result = json.loads(await lookup_acronym("ioc", exam_code="SOT-001"))

    assert result == {
        "acronym": "IOC",
        "full_term": "Input/Output Controller",
        "category": "Operational Technology",
    }


async def test_lookup_acronym_without_exam_code_reports_ambiguous_overlap(db) -> None:
    from cert_pepper.mcp.content import lookup_acronym
    from tests.conftest import seed_certification

    async with get_session() as session:
        security_id = await seed_certification(
            session,
            code="SY0-701-ALT",
            name="Security+ Alternate",
        )
        secot_id = await seed_certification(
            session,
            code="SOT-001",
            name="SecOT+",
        )
        await ingest_acronyms(
            session,
            [
                ParsedAcronym(
                    acronym="IOC",
                    full_term="Indicator of Compromise",
                    category="Security Operations",
                )
            ],
            cert_id=security_id,
        )
        await ingest_acronyms(
            session,
            [
                ParsedAcronym(
                    acronym="IOC",
                    full_term="Input/Output Controller",
                    category="Operational Technology",
                )
            ],
            cert_id=secot_id,
        )
        await session.commit()

    result = json.loads(await lookup_acronym("ioc"))

    assert result == {
        "error": "Acronym 'IOC' matches multiple exams. Pass exam_code to disambiguate.",
        "matches": [
            {"exam_code": "SOT-001", "exam_name": "SecOT+"},
            {"exam_code": "SY0-701-ALT", "exam_name": "Security+ Alternate"},
        ],
    }
