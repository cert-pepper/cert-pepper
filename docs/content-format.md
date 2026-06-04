# Content Format Reference

This document describes the markdown format CertPepper uses for exam content. All three content types (questions, flashcards, acronyms) are plain text files that the ingestion parsers read.

---

## Directory Structure

```
your-exam/
├── exam.yaml
├── practice-questions/
│   ├── domain1-practice.md
│   ├── domain2-practice.md
│   └── domainN-practice.md
├── flashcards/
│   └── key-concepts.md     (any filename works)
└── acronyms.md
```

Set `CONTENT_ROOT=/path/to/your-exam` in `.env`.

---

## Exam Configuration

**File:** `exam.yaml` (must be in CONTENT_ROOT).

The exam file creates or updates the certification and its domain records before
questions are imported. Domain numbers in `domainN-practice.md` must match the
numbers listed here.

```yaml
code: "EXAM-001"
name: "Example Certification"
vendor: "Example Vendor"
passing_score: 700
max_score: 900
domains:
  - number: 1
    name: "Domain One"
    weight_pct: 20.0
  - number: 2
    name: "Domain Two"
    weight_pct: 80.0
```

---

## Practice Questions

**File naming:** `domainN-practice.md` where `N` is the domain number (1–9). The domain number is extracted from the filename.

**Format:** One question per block, separated by `---`. Each block:

```markdown
**Q1.** Question stem here?

A) Option A
B) Option B
C) Option C
D) Option D

<details><summary>Answer</summary>

**B) Option B**

Explanation text goes here. Can be multiple paragraphs.

The explanation is stored in the DB and shown after incorrect answers.

</details>

---
```

Rules:
- Question header must be `**QN.**` (bold, with period) where N is any integer.
- Options must be `A)`, `B)`, `C)`, `D)` at the start of the line.
- The answer block must use `<details><summary>Answer</summary>`.
- The correct answer line inside details must be `**X) Option text**` (bold).
- Separator `---` must be on its own line between questions.

---

## Flashcards

**File naming:** Any `.md` file under `flashcards/`.

**Format:**

```markdown
## Category Name

**Term** → Definition text | Memory tip (optional)

**Another Term** → Another definition

## Another Category

**Term in new category** → Its definition | Optional tip
```

Rules:
- `## Section` lines set the category for subsequent cards.
- Each card line: `**Term** → Back` or `**Term** → Back | Tip`.
- The `|` separator splits the back text from an optional memory tip.
- Lines not matching this format are ignored.

---

## Acronyms

**File:** `acronyms.md` (must be in CONTENT_ROOT).

**Format:**

```markdown
## Category Name

| Acronym | Full Term |
|---------|-----------|
| AAA | Authentication, Authorization, and Accounting |
| AES | Advanced Encryption Standard |

## Another Category

| Acronym | Full Term |
|---------|-----------|
| PKI | Public Key Infrastructure |
```

Rules:
- `## Section` lines set the category for the acronyms below them.
- Table rows must have exactly two columns: acronym and full term.
- Header rows (`| Acronym | Full Term |`) and separator rows (`|---|---|`) are skipped automatically.

---

## Domain Configuration

The domain numbers in filenames map to domain records created from `exam.yaml`.
If a question file uses a domain number that is not listed in `exam.yaml`, those
questions are skipped during live ingestion.

---

## Validation

Test your content before importing:

```bash
uv run cert-pepper ingest --content-root /path/to/your-exam --dry-run
```

This parses all files and reports counts without writing to the DB. If counts look wrong, check the file format against the rules above.

---

## Packaging As A Content Pack

A content pack is a Python package that ships one content root and exposes it
through the `cert_pepper.content_packs` entry point group.
Packaged distributions must include the `content/` directory as package data
or equivalent build backend configuration.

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
