# T04 — Text repetition (`--repeat`, `--repeat-gap`)

- **Status**: done
- **Depends on**: T01
- **Decisions**: D11
- **Feature**: #5

## Goal
Let a text stamp repeat horizontally or vertically, with a configurable gap
between repetitions.

## Contract (interface)
```python
# core/layout.py
def repeat_positions(anchor: str, page_size: tuple[float, float],
                     bbox: tuple[float, float], margin: float,
                     count: int, gap: float,
                     rotation: float = 0) -> list[tuple[float, float]]
```
- `count=1` returns the single anchor position (backward compatible).
- `top-center`/`bottom-center` → horizontal, left-to-right, starting from the
  left margin; `left`/`right` → vertical, top-to-bottom.
- Other anchors (4 corners, `center`) → horizontal.
- `gap > 0`; gap ≤ 0 or count ≤ 0 → `ValueError`.
- Does not truncate: keeps every repetition that fits fully within the margins;
  the first one always fits.

CLI for `stamp-text` and `batch`:
- `--repeat N` (default 1; 1..1000)
- `--repeat-gap PTS` (default 12; >0)
- Invalid → exit code 2.
- In batch, applied identically to every copy.
- `combine` does not accept these flags.

## Files
- Modify: `core/layout.py`, `core/pdf_processor.py`, `cli.py`,
  `core/batch.py` (propagate `repeat`/`repeat_gap` in `BatchRequest`).

## Acceptance criteria
- [x] `repeat_positions("top-center", ..., count=3, gap=10)` returns 3 ascending
  x values with a gap of exactly 10pt.
- [x] `top-left` repeats horizontally; `left` repeats vertically.
- [x] `count=1` equals current behavior (zero regression across the suite).
- [x] Rotated repetition: rotation applies to every repetition.
- [x] Invalid values → exit code 2, nothing written.
- [x] `stamp-text --repeat 3` produces 3 identical draw operations.
- [x] Coverage stays at or above 85%.

## Required tests
- `tests/unit/test_layout.py::test_repeat_horizontal_top_center`
- `tests/unit/test_layout.py::test_repeat_vertical_left`
- `tests/unit/test_layout.py::test_repeat_count_1_matches_anchor`
- `tests/unit/test_layout.py::test_repeat_rejects_bad_gap`
- `tests/integration/test_pdf_processor_multi.py::test_stamp_text_repeat_3`
- `tests/integration/test_cli.py::test_cli_repeat_invalid_gap`

## Out of scope
- A `grid` mode (T05).

## Log
- 2026-09-24 — Claude Opus 5.5 — `repeat_positions()` in layout.py; CLI flags
  `--repeat`/`--repeat-gap` for text and batch; batch propagates them.
  278 tests green.
