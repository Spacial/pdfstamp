# T06 — TLP classification presets

- **Status**: done
- **Depends on**: T03, T05
- **Decisions**: D09
- **Feature**: #5

## Goal
`--classification tlp-red` applies the standardized `TLP:RED` label on every
page and writes `/Classification` in the metadata.

## Contract (interface)
```python
# core/presets.py
class Classification(StrEnum): TLP_RED = "tlp-red"; ...
CLASSIFICATION_CHOICES: tuple[str, ...]
def classification_stamp(level: Classification) -> ResolvedTextStamp
def classification_metadata(level: Classification) -> dict[str, str]
```
- `StampJob.classification: Classification | None = None`; `run_job` adds the
  stamp (last, on top of the others) and the metadata field.
- CLI: `--classification` in `text`, `image`, `combine` (and `batch` in T07).

## Files
- Create: `core/presets.py`, `tests/unit/test_presets.py`,
  `tests/integration/test_cli_classification.py`.
- Modify: `core/job.py`, `cli.py`.

## Acceptance criteria
- [x] Each level generates the text and colors from D09.
- [x] Label present on every page, in the top-right corner.
- [x] `/Classification` written; collision with `--metadata Classification=…` → exit 2.
- [x] Value outside the list → exit 2 (argparse).
- [x] `core/presets.py` at 100% coverage.

## Log
- 2026-09-24 — Claude Opus 5.5 — core/presets.py (100%): Classification (StrEnum), classification_stamp/metadata/label. StampJob.classification; run_job adds the label last and /Classification (collision with --metadata → exit 2). --classification in text/image/combine. Test pitfall: reportlab escapes ':' and '_' in the content stream — compare via extract_text. 412 tests green.
