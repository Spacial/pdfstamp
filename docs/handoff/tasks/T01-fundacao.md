# T01 — Foundation: `StampOptions` and removing `old/`

- **Status**: done
- **Depends on**: —
- **Decisions**: D01, D11
- **Feature**: base for 2, 3, 4

## Goal
Prepare the core to accept new variables and options without violating the
~3-parameter rule, and get `ruff check .` green while `old/` is still present.

## Context
`ruff check .` fails today because it scans `old/pdf_meta_stamp.py` (legacy code
that does not even compile). `stamp_multi` has 5 parameters.

## Contract (interface)
```python
# core/pdf_processor.py
@dataclass(frozen=True)
class StampOptions:
    rng: random.Random | None = None
    metadata: Mapping[str, str] = field(default_factory=dict)
    variables: Mapping[str, str] = field(default_factory=dict)

def stamp_multi(input_path, output_path, stamps, options: StampOptions | None = None) -> int
```
`stamp_text` and `stamp_image` keep their current public signature.

## Files
- Modify: `pyproject.toml` (`[tool.ruff] extend-exclude = ["old"]`), `.gitignore` (`old/`),
  `src/pdfstamp/core/pdf_processor.py`, `src/pdfstamp/cli.py`,
  `tests/integration/test_pdf_processor_multi.py`.

## Acceptance criteria
- [x] `ruff check .` passes with `old/` present.
- [x] `old/` does not show up in `git status`.
- [x] `stamp_multi` accepts `StampOptions`; behavior identical to before.
- [x] All 210 pre-existing tests keep passing.

## Required tests
- `test_pdf_processor_multi.py::test_stamp_multi_applies_metadata_from_options`

## Out of scope
- Using `variables` (T02).

## Log
- 2026-09-24 — Claude Opus 5.5 — StampOptions created; stamp_text/stamp_image keep their signature; old/ excluded from git and ruff (ruff also formats code blocks in .md — expected). 210 tests green.
