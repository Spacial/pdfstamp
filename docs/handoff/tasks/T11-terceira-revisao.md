# T11 — Fixes from the third review round

- **Status**: done
- **Depends on**: T10
- **Decisions**: D10, D13
- **Feature**: 1 (batch)

## Goal
The third round confirmed N1–N7, R01 and R13 as fixed (including visually,
/Rotate 0/90/180/270/-90/450 with a displaced CropBox). What remained:

## Findings
- [x] M1 (medium, regression of T10) A destination that is a **directory** named after
      the PDF (`saida/Ana.pdf/notes.txt`) is moved into the backup and deleted on
      success. → reject it in the plan (`UsageError`) and only back up regular files.
- [x] M2 (low) Delimiter detection falls back to `,` with one inconsistent line, or with
      a sample cut in the middle of a line → misleading messages. → discard the partial
      line; choose by the mode of the field count (majority).
- [x] M3 (low, docs) The docstring of `write_private_file_atomically` promises not to
      follow symlinks, but the CLI resolves the link beforehand (behavior identical to
      the previous one, 0o600 guaranteed). → fix the text.

- [x] M4 (low, regression of M2, found in the 4th round) Loose commas in the values beat
      the header of a `;` CSV. → require the header to agree with the majority.

## Log
- 2026-09-24 — Claude Opus 5.5 — M1: `_ensure_outputs_are_not_directories` in the plan +
  backup only of `is_file()`. M2: `_complete_sample_lines` discards the cut line;
  `_majority_field_count` uses the mode (requires a majority) instead of total
  consistency. M3: docstring and the D13 addendum fixed. 650 tests; batch/security 100%.
- 2026-09-24 — Claude Opus 5.5 — Reviewer's 4th round: M1–M3 confirmed and "no finding of
  medium or high severity in the entire cycle"; M4 fixed with a test. 651 tests.
