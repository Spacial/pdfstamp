# T05 — Background image and page anchors (`--bg`, `--anchor`)

- **Status**: done
- **Depends on**: T04
- **Decisions**: D11
- **Feature**: #4 and #6

## Goal
- `combine` accepts a background image behind the content (`--bg`).
- Text and image stamps accept a named page anchor (`--anchor`) instead of raw
  coordinates; manual x/y stays the priority.

## Contract (interface)
```python
# core/layout.py
ANCHORS: dict[str, tuple[float, float]]  # 9 positions (normalized 0..1)
def anchor_position(name, page_size, bbox, margin) -> tuple[float, float]
def anchor_from_xy(x, y, tol) -> str | None   # for anchoring in batch
```
- Anchors: `top-left`, `top-center`, `top-right`, `center-left`, `center`,
  `center-right`, `bottom-left`, `bottom-center`, `bottom-right`.
- Anchored position accounts for the text/image bbox and the margin (inside
  margins).

`stamp-text` and `stamp-image`:
- `--anchor NAME` (default: manual x/y when given; otherwise `bottom-right`).
- With `--anchor`, ignore x/y; with both, exit code 2
  (`--anchor and -x/-y are mutually exclusive`).
- Invalid anchor → exit code 2 with the list of valid names.

`combine`:
- `--bg IMAGE` — a raster image covering the full page (`page.bbox`), drawn
  first.
- `--bg-opacity` 0..1, default 1.
- `--bg-scale` = `contain`|`cover`|`stretch`, default `cover`.
- Text is always drawn after the background (foreground).

## Files
- Modify: `core/layout.py`, `core/pdf_processor.py`, `core/batch.py` (a
  `--bg` column in the manifest), `cli.py`, `core/manifest.py`.

## Acceptance criteria
- [x] `anchor_position("top-right", (595,842), (100,20), 20)` → x = 595−20−100.
- [x] All 9 anchors are correct for portrait and landscape pages.
- [x] `stamp-text in out --anchor top-center` matches `anchor_position`.
- [x] `--anchor center --x 10` → exit code 2.
- [x] `combine` with `--bg` puts the image before the text in draw order
  (verifiable via pypdf).
- [x] `--bg` with a missing file → clear error.
- [x] Coverage stays at or above 85%.

## Required tests
- `tests/unit/test_layout.py::test_all_anchors_positions`
- `tests/unit/test_layout.py::test_anchor_swaps_on_landscape_page`
- `tests/integration/test_pdf_processor_multi.py::test_stamp_text_with_anchor`
- `tests/integration/test_cli.py::test_cli_anchor_and_xy_exclusive`
- `tests/integration/test_pdf_processor_combine.py::test_combine_draws_bg_before_text`

## Out of scope
- Tiled backgrounds (a repeated `--bg`): repetition was implemented in T04 for
  text; for the background, deferred.

## Log
- 2026-09-24 — Claude Opus 5.5 — `ANCHORS`/`anchor_position` in layout.py;
  `--anchor` for text and image; `--bg`/`--bg-opacity`/`--bg-scale` in combine;
  `bg` added to the batch manifest (missing file → `missing_asset`, no
  rollback). 303 tests green.
