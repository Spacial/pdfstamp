# T07 — `batch` command (CSV + manifest)

- **Status**: done
- **Depends on**: T03, T06
- **Decisions**: D03, D05, D10
- **Feature**: #1

## Goal
From one PDF and a CSV list of recipients, generate one personalized,
traceable copy per recipient, plus a manifest linking each `doc_id` to its
recipient.

## Context
Replaces the `pdf_meta_stamp.py` → `cria_marca.sh` → `inkscape` → `pdftk`
flow. No subprocesses; everything in Python.

## Contract (interface)
```python
# core/batch.py
@dataclass(frozen=True)
class RecipientTable:
    columns: tuple[str, ...]              # nomes normalizados
    rows: tuple[Mapping[str, str], ...]

def normalize_column_name(raw: str) -> str
def parse_recipients(text: str, delimiter: Delimiter) -> RecipientTable
def render_filename(template: str, variables: Mapping[str, str]) -> str
@dataclass(frozen=True)
class BatchJob: ...        # input, table, stamps, output_dir, filename, manifest,
                           # metadata, variables, classification
def plan_batch(job: BatchJob) -> list[PlannedCopy]   # validates everything, writes nothing
def run_batch(job: BatchJob, environment: JobEnvironment | None = None) -> list[JobResult]
```
CLI: see D10.

## Files
- Create: `core/batch.py`, `tests/unit/test_batch.py`, `tests/integration/test_cli_batch.py`.
- Modify: `cli.py`, `security.py` (if a 0o700/0o600 creation helper is needed — keep it at 100%).

## Acceptance criteria
- [x] N rows → N PDFs, each with the text and metadata of its row.
- [x] Distinct `doc_id` per PDF; manifest with one row per PDF and a correct SHA-256.
- [x] Delimiters `,` `;` and tab detected in `auto` mode; UTF-8 BOM tolerated.
- [x] Header `E-mail` → variable `e_mail`; collision/reserved name → exit 2.
- [x] Rows with extra/missing fields, control characters, fields > 1000 chars,
      files > 10 MiB, > 10,000 rows → exit 2, **no** PDF written.
- [x] Unknown variable in any template → exit 2, no PDF written.
- [x] Filenames containing `/`, missing `.pdf`, duplicates, or anything escaping
  `--output-dir` → exit 2.
- [x] Values like `../../etc` in the CSV cannot escape the directory (slug).
- [x] A `=HYPERLINK(...)` cell is written as `'=HYPERLINK(...)` in the manifest.
- [x] Directory created with `0o700`; PDFs and manifest with `0o600`.
- [x] stdout lists one path per line; logs only on stderr.
- [x] `core/batch.py` at 100% coverage.

## Out of scope
- Parallelism; `--continue-on-error`.

## Log
- 2026-09-24 — Claude Opus 5.5 — core/batch.py (100%): parse/load_recipients, normalize_column_name, detect_delimiter, slugify (no '.'), render_filename, neutralize_formula, plan_batch (validates everything without writing, including empty per-row text), run_batch (incremental 0o600 manifest via O_NOFOLLOW, on_copy callback). security.py gained ensure_private_directory and open_private_text_file (100%). StampJob.row_number exposes {row}. pdf_processor.validate_templates made public. Smoke test with the old/ case OK. 520 tests; bandit and pip-audit clean.
