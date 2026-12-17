# T09 — Fixes from the critical review

- **Status**: done
- **Depends on**: T08
- **Decisions**: D10, D12, D13 (new)
- **Features**: 1–5 (robustness)

## Goal
Fix the 16 findings from the independent critical review done in T08 (all
reproduced by the reviewer). Each fixed item gets a test that failed before.

## Findings (most to least severe)
- [x] R01 (high) The batch overwrites the input PDF when the name differs only
      in case (APFS/NTFS). Also `text --input Doc.pdf --output doc.pdf`.
- [x] R02 (high) Generated names differing only in case pass the duplicate
      check; the 2nd copy overwrites the 1st and the manifest ends up wrong.
- [x] R03 (high) Text outside Latin-1/cp1252 (`Łukasz`, `张伟`) silently becomes "■".
- [x] R04 (medium-high) "Full validation before writing" does not cover errors
      that only surface in `run_job` (anchor that doesn't fit, metadata collision,
      invalid PDF): partial PDFs and old truncated manifest. → write to a temporary
      directory and publish everything only at the end (D13).
- [x] R05 (medium) The manifest can overwrite the CSV, the YAML, images, or the log.
- [x] R06 (medium) Duplicate-column check is O(n²) (DoS); no column limit.
- [x] R07 (medium) NaN/inf in numbers (margin, font size, rotation…) → "Erro inesperado".
- [x] R08 (medium) `--output-dir` pointing at a file → "Erro inesperado" with an absolute path.
- [x] R09 (medium) Anchors/TLP ignore the MediaBox/CropBox origin and `/Rotate`.
- [x] R10 (low) Intermediate directories of `--output-dir` created with 0o755.
- [x] R11 (low) The manifest's `output_file` is not neutralized; slug accepts a leading `-`.
- [x] R12 (low) Simple mode allows forging `PdfStamp*`/`Classification` via `--metadata`.
- [x] R13 (low) Delimiter detection ignores quotes.
- [x] R14 (low) The input's SHA-256 is recomputed per copy in the batch.
- [x] R15 (low) Functions with > 3 parameters (`_plan_copy`, `_align`, `render_image_overlay`).
- [x] R16 (low) Missing tests for the items above.

## Log
- 2026-09-24 — Claude Opus 5.5 — All 16 findings fixed, each with a test:
  R01/R02/R05 `security.path_identity_key` (casefold) on input/outputs/manifest/
  protected files (`BatchJob.protected_paths`: CSV, YAML, log; images come from
  the stamps) and `StampJob` refuses output == input. R03 `TextStampSpec` requires
  cp1252-encodable text (except Symbol/ZapfDingbats). R04 batch all-or-nothing (D13):
  `mkdtemp` staging inside `--output-dir`, publish with `os.replace`, rollback if the
  manifest fails, manifest via `security.write_private_text_atomically`
  (replaced `open_private_text_file`). R06 `Counter` + `MAX_RECIPIENT_COLUMNS=256`.
  R07 `math.isfinite` in the models. R08 `ExecutionError` with only the name. R09
  `_prepare_page`: `transfer_rotation_to_content` + CropBox origin via
  `merge_transformed_page`. R10 each new component 0o700. R11 slug strips `-`/`_`
  from the ends and all manifest cells are neutralized. R12 `PdfStamp*`/`Classification`
  keys reserved in `parse_metadata_pairs`. R13
  `csv.Sniffer` on the header. R14 `StampJob.source_sha256` precomputed once.
  R15 `OverlayTarget`, `ValidatedImage`, `_RowInput`, `_align(lengths)`.
  Visible change: in `batch`, stdout only lists the paths at the end. 620 tests,
  99.56% coverage; ruff/mypy/bandit/pip-audit clean.
