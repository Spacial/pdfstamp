# T03 — Traceability: audit-skip decision recorded in output PDF

- **Status**: done
- **Depends on**: T01
- **Decisions**: D06, D13
- **Feature**: #10 traceability

## Goal
When the user chooses to skip the audit, **the decision must be recorded in the
output PDF**: every stamped PDF carries a doc_id and, when the audit is
skipped, an audit-status metadata field.

> This sheet replaces the earlier "interactive terminal prompt" version,
> written on 2026-09-24 without checking the already-recorded decision. That
> version conflicted with D06 (the CLI is non-interactive) and was superseded
> the same day, before implementation.

## Context
Today the audit writes to `~/.pdfstamp/audit.log`, but when `--no-audit` skips
it, nothing survives in the output document: someone who receives the file has
no way to know whether that operation was audited. This breaks the
traceability promise — the trace must live with the document, not only in a
log file the operator controls.

**Decision D13**: don't prompt for input in the terminal — the CLI stays
non-interactive (D06). The user who wants to skip does so explicitly with
`--no-audit`, and that choice is recorded inside the PDF itself.

## Contract (interface)
In `src/pdfstamp/core/audit.py`:
```python
def record(output_path: Path, operation: str, params: dict,
           audit_status: str = "recorded") -> None
```
- In addition to the existing `PdfStampDocID`, write
  - `/PdfStampAudit` — `"recorded"` or `"skipped"`;
  - `/PdfStampAuditTime` — UTC ISO-8601.
- Never raise; on error, log a warning and continue (non-critical operation).
- `params` must never contain passwords or tokens (D05).

CLI:
- `stamp-text`, `stamp-image`, `batch`: default is `--audit` (status
  `"recorded"`); `--no-audit` writes status `"skipped"` — **the metadata
  recording always happens**, what changes is the value.
- Both flags appear in `--help` with a warning that the audit records metadata
  inside the document.

Manifest is not affected: it already has a `recorded` column per document.

## Files
- Modify: `src/pdfstamp/core/audit.py`, `src/pdfstamp/cli.py`,
  `src/pdfstamp/core/batch.py` (propagate `audit_status`),
  `tests/unit/test_audit.py`.

## Acceptance criteria
- [x] With the audit on, the output PDF has `/PdfStampAudit = "recorded"`.
- [x] With `--no-audit`, it has `/PdfStampAudit = "skipped"` — the document
  itself indicates it was not audited.
- [x] `record()` never raises when the PDF is not writable (logged warning).
- [x] `/PdfStampAuditTime` present in both cases.
- [x] Unit tests cover the two recorded statuses.
- [x] CI green.

## Required tests
- `tests/unit/test_audit.py::test_record_writes_status_recorded`
- `tests/unit/test_audit.py::test_record_writes_status_skipped`
- `tests/unit/test_audit.py::test_record_does_not_raise_on_unwritable_pdf`

## Out of scope
- Any interactive prompt (deliberately rejected by D13; see D06).
- Appending to a `history` field in a viewer that doesn't support it (use
  separate metadata fields instead).

## Log
- 2026-09-24 — Claude Opus 5.5 — Created the first version of this sheet
  requiring a terminal prompt. The same agent realized it clashed with D06
  without checking DECISIONS.md first; the sheet was rewritten and the mistake
  recorded in `docs/handoff/PILOT.md`. Decision D13 added.
- 2026-09-24 — Claude Opus 5.5 — Implemented: `record()` now writes
  `/PdfStampAudit` and `/PdfStampAuditTime`; the CLI defaults to `--audit` and
  `--no-audit` records `"skipped"`. 264 tests green.
