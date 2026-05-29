# CertPepper Content Packs Design

## Goal

Move bundled exam examples out of the CertPepper core repository so cloning or
installing `cert-pepper` does not force users to download full question banks.
Security+, SecAI+, and SecOT+ become separately installable content packs while
the core project keeps parsers, ingestion, study logic, MCP servers, and a small
test fixture.

## Current State

The core repo currently stores exam content under `examples/`:

- `examples/security-plus`
- `examples/secai-plus`
- `examples/alabama-permit`

The configured default content root is `./examples/security-plus`. Users ingest
content by setting `CONTENT_ROOT` or relying on that default, then running
`cert-pepper ingest`.

This makes the core repository grow with every example bank. Heavy banks such as
SecOT+ are too large to keep in the default clone.

## Recommended Architecture

Split content from core through Python package entry points.

Core package:

- Keeps `cert_pepper/`, tests, docs, DB schema, CLI, MCP servers, and parsers.
- Keeps only a minimal fixture exam for tests and documentation examples.
- Discovers installed content packs with the
  `cert_pepper.content_packs` entry point group.
- Adds CLI support for listing and ingesting installed packs.

Content pack packages:

- `cert-pepper-content-security-plus`
- `cert-pepper-content-secai-plus`
- `cert-pepper-content-secot-plus`
- Optional later pack: `cert-pepper-content-alabama-permit`

Each content pack exposes a function returning its content root:

```toml
[project.entry-points."cert_pepper.content_packs"]
security-plus = "cert_pepper_content_security_plus:get_content_root"
```

The package data uses the existing content format:

```text
cert_pepper_content_security_plus/
  __init__.py
  content/
    exam.yaml
    acronyms.md
    flashcards/key-concepts.md
    practice-questions/domain1-practice.md
```

## CLI Design

Add content-pack commands:

```bash
cert-pepper content list
cert-pepper content path security-plus
cert-pepper content installed
```

Update ingestion:

```bash
cert-pepper ingest --content security-plus
cert-pepper upgrade --content security-plus
```

Behavior:

- `--content` resolves an installed pack by entry point name.
- Explicit `--content-root` or existing `CONTENT_ROOT` remains supported for
  local authored content.
- If neither `--content` nor `CONTENT_ROOT` is provided, `cert-pepper ingest`
  should print a clear message explaining how to install or select a content
  pack.
- If both `--content` and `--content-root` are provided, the CLI returns a
  validation error.

The existing parser and loader APIs should continue to accept a filesystem path.
Pack discovery only resolves a pack name to that path.

## Repository Layout After Migration

Core repo:

```text
cert-pepper/
  cert_pepper/
  tests/
  tests/fixtures/minimal-exam/
  docs/
  README.md
```

Content repos:

```text
cert-pepper-content-security-plus/
cert-pepper-content-secai-plus/
cert-pepper-content-secot-plus/
```

During local development, content packs can live as sibling repos and be
installed editable:

```bash
uv pip install -e ../cert-pepper-content-security-plus
```

## SecOT+ Heavy Bank

The SecOT+ heavy bank should be created as the first new content pack rather
than committed under `examples/secot-plus` in core.

Pack contents:

- `SOT-001` exam config
- Six domain files with 100 questions each
- Full flashcard file
- SecOT+ acronym list

The current DB-generated SecOT+ content can be exported into this pack, then
validated with the existing ingestion parsers.

## Security+ In 10 Days Walkthrough

Update `docs/security-plus-in-10-days.md` so it no longer assumes bundled
Security+ content.

New setup should say:

```bash
uv sync
uv pip install git+https://github.com/cert-pepper/cert-pepper-content-security-plus
uv run cert-pepper db init
uv run cert-pepper ingest --content security-plus
```

For editable local development:

```bash
uv pip install -e ../cert-pepper-content-security-plus
uv run cert-pepper ingest --content security-plus
```

The walkthrough should mention `CONTENT_ROOT` only as an advanced option for
custom authored content.

## README And Docs Updates

Update `README.md`:

- Quick Start installs or selects a content pack before ingesting.
- "Adding Your Own Exam" becomes "Using Content Packs and Custom Content".
- Repository layout no longer claims full examples are bundled.
- MCP question bank generation remains DB-backed and separate from content pack
  authoring.

Update `docs/content-format.md`:

- Keep the markdown format.
- Add a short "Packaging as a Content Pack" section with the entry point
  contract.

## Testing

Add tests for:

- Entry point discovery with a fake content pack.
- `--content` resolution to a filesystem root.
- Conflict handling for `--content` plus `--content-root`.
- Ingestion from a pack root using a small fixture exam.
- README/walkthrough commands where practical through smoke-level CLI tests.

Heavy content packs should have their own parser validation tests in their pack
repositories. Core tests should not depend on the large packs.

## Migration Steps

1. Add content-pack discovery module in core.
2. Add `cert-pepper content` CLI commands.
3. Add `--content` and `--content-root` options to ingest and upgrade.
4. Move core tests to use `tests/fixtures/minimal-exam`.
5. Remove heavy example assumptions from core defaults and docs.
6. Create separate content pack projects for Security+, SecAI+, and SecOT+.
7. Export current Security+, SecAI+, and SecOT+ content into those packs.
8. Validate each pack with the existing parsers.
9. Update Security+ in 10 Days and README.

## Non-Goals

- Do not make Git submodules the primary distribution mechanism.
- Do not require users to clone all content packs.
- Do not change the existing markdown content format.
- Do not make MCP-generated DB banks automatically write content pack files.
- Do not bundle heavy question banks in the core Python wheel.

## Open Decision

The Alabama permit example is currently present but was not named in the user
request. The recommended path is to treat it the same way as other non-fixture
examples: move it to an optional content pack later, or remove it from core if
it is not intended as a maintained CertPepper exam pack.
