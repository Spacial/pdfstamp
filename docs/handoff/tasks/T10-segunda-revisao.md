# T10 — Fixes from the second review round

- **Status**: done
- **Depends on**: T09
- **Decisions**: D13, D14 (new)
- **Feature**: 1–5 (robustness)

## Goal
The reviewer's second round confirmed 14/16 of T09's fixes and found 2 partial
ones (R01, R13) plus regressions introduced by T09 itself. Fix them all, with a
test.

## Findings
- [x] N1 (medium-high, regression of R09) `transfer_rotation_to_content` does not move
      `/Annots`: links/forms end up misplaced on pages with `/Rotate`. → do not modify
      the page; apply the rotation to the overlay (D14).
- [x] N2 (medium-high, regression of R13) `csv.Sniffer` on the header only prefers `,`:
      `E-mail;Nome, Sobrenome;Cargo` (pt-BR Excel) is read with the wrong delimiter.
      → pick the delimiter yielding the largest consistent field count in the first
      lines.
- [x] N3 (medium, regression of D13) Rollback deletes a pre-existing PDF overwritten by
      `os.replace`; an output directory without write permission only fails at the end.
      → back up the destinations in staging and restore them; check writability in the
      plan.
- [x] N4 (low-medium, remainder of R01) An input/output hardlink in simple mode truncates
      the input. → `os.path.samefile` + writing via a temporary file and `os.replace`.
- [x] N5 (low-medium, remainder of R01) NFC vs NFD (APFS) pass the comparison.
      → normalize Unicode in `path_identity_key`.
- [x] N6 (low) A failing batch leaves the intermediate directories it created.
- [x] N7 (low) Ctrl+C during publishing leaves a partial publication.
      → roll back with `except BaseException`.

## Log
- 2026-09-24 — Claude Opus 5.5 — N1: `_page_frame` rotates/translates the overlay
  (`merge_transformed_page`) without touching the page; tested for 90/180/270 with the
  link preserved and checked visually in Quick Look (`sips` ignores /Rotate — do not use
  it to check rotation). N2: `detect_delimiter` picks the candidate with the largest
  consistent field count in the first 20 lines (no Sniffer). N3/N6/N7: `_publish` with a
  backup in `staging/anteriores`, rollback on BaseException, `_staging_directory`
  (contextmanager), `ensure_private_directory` returns the directories it created,
  writability check in the plan. N4/N5: `refers_to_same_file` (NFD+casefold identity or
  `samefile`) and `_write_pdf` via `write_private_file_atomically`. 645 tests, 99%
  coverage, batch/security 100%.
