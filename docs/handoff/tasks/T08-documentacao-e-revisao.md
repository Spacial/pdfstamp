# T08 — README and final critical review

- **Status**: done
- **Depends on**: T07
- **Decisions**: all
- **Features**: 1–5

## Goal
Complete user documentation of the new features, plus a rigorous independent
review (ideally done by another agent) against `docs/agents.md`.

## Acceptance criteria
- [x] README with sections: variables, `--count`, `--trace`/`--doc-id`,
      `--classification`, `batch` (with CSV and YAML examples), `background`/`anchor`.
- [x] Complete example reproducing the `old/` use case (repeated name + email,
      TLP:RED label, manifest).
- [x] Critical review recorded in the Log below; every finding fixed or
      justified.
- [x] Full verification green.

## Log
- 2026-09-24 — Claude Opus 5.5 — README complete (variables, --count, --background,
  anchors, --doc-id/--trace, --classification, batch with CSV/YAML examples from the
  old/ use case). Visual review of the batch found random text clipped at the edges → D12.
  Independent critical review (read-only subagent) in 4 rounds:
  1st → 16 findings (T09); 2nd → 14 confirmed + 7 new (T10); 3rd → N1–N7 confirmed
  + 3 new (T11); 4th → M1–M3 confirmed, no medium/high findings left; the only
  low finding (M4) was fixed. Final state: 651 tests, 99% coverage,
  ruff/mypy/bandit/pip-audit clean.

## Known pending items (out of scope, low priority)
- TTF fonts for text outside Windows-1252 (today rejected with a clear error).
- `pdfstamp/__main__.py` without coverage and 3 lines of `cli.py` (pre-existing).
- The batch re-parses the input PDF per copy; the SHA-256 is already computed only once.
