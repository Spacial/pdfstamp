# Handoff — Exception-handling analysis (pdfstamp)

Date: 2026-12-16 · Branch: `main` · Last commit: `5118223` ("Implementa pdfstamp e configura licença GPL-3.0 e CI Python")
**All changes below are in the working tree, not yet committed.**

## Context

We reviewed every Python file under `src/pdfstamp/` looking for
exception-handling problems. The full analysis was delivered (8 findings +
priority table). We started fixing **Priority 1**; the rest is pending.

Verification state at the end of the session: **651 tests passing, coverage
99.34%, `ruff check`/`ruff format --check`/`mypy src`/`bandit -r src` all clean.**

Full verification command:

```bash
source .venv/bin/activate && \
python -m pytest --cov=pdfstamp --cov-fail-under=85 -q && \
ruff check . && ruff format --check . && mypy src && bandit -r src -q
```

## What has already been changed (working tree, tested and green)

1. **`src/pdfstamp/security.py`** — `ensure_private_directory` raises
   `UsageError` (exit 2) instead of the builtin `NotADirectoryError` (OSError →
   it was treated as an execution failure / fell into the "unexpected error"
   fallback) when the path points to a file. The `UsageError` import was added.
2. **`src/pdfstamp/cli.py`** — `main()` wraps `configure_logging()` in
   `try/except OSError`, returning `EXIT_EXECUTION_ERROR` with a friendly
   message (it used to be a raw traceback when using an invalid `--log-file`;
   "Finding 8"). `EXIT_EXECUTION_ERROR` was added to the `pdfstamp.errors` import.
3. **`src/pdfstamp/core/batch.py`** — a comment in `_prepare_output_dir`
   documenting that `UsageError`/`PathTraversalError` from
   `ensure_private_directory` must pass through without becoming an
   `ExecutionError` (only `OSError` is mapped).
4. **Tests updated for the new contract (exit 2)**:
   - `tests/unit/test_security.py::test_ensure_private_directory_rejects_path_that_is_a_file` → `pytest.raises(UsageError, match="arquivo")`
   - `tests/unit/test_batch.py::test_run_batch_reports_output_dir_that_is_a_file` → `UsageError, match="Não é um diretório: saida"`
   - `tests/integration/test_cli_batch.py::test_batch_reports_output_dir_that_is_a_file_without_absolute_path` → `EXIT_USAGE_ERROR` + message `"Não é um diretório: saida"`

## Update from the 2026-12-17 session

- The previous section's working tree was **committed**: `d77c039`
  ("Reclassifica caminho que não é diretório como erro de uso") — items 1–4 above.
- The "UnicodeEncodeError on output paths" item (P1) is **done and committed**:
  `e94a7eb` ("Tolera falha de encoding ao imprimir no console"). Approach:
  `_print_to_console()` in `cli.py` catches `UnicodeEncodeError` (keeps exit 0,
  logs a warning) + a last line of defense in `main()`. Note: the root cause
  (surrogate encode in `open()`/os.rename) was already `OSError` → exit 1 via
  `ExecutionError`; what was slipping through was the `print`/console.
- Test fix: `test_cli_translates_unexpected_exception_to_exit_code_1`
  had been failing since `d77c039` (a wrong assertion about "Traceback" in
  stderr); fixed in `e94a7eb`.
- Verification at the end of this session: **651 tests, coverage 98.99%, ruff/mypy/bandit clean.**
- The local branch is `master` (not `main` as stated above); it is 2 commits
  ahead of `origin/master`. Push has not been done yet.
- All P1/P2 items in the list below were **closed in this session**:
  reclassifications/audits completed, obsolete items verified in the code, and
  two design decisions documented (duplicate doc_id stays `ExecutionError`;
  `PageSelectionError(UsageError)` is not inverted — see just below).

**Decision: why `PageSelectionError` still inherits from `UsageError`**
The GitHub history (PR #1 "fix: classify CLI errors by cause and preserve
partial batch results", 2026-12-08, closed as `fix-cli`) shows the inheritance
was deliberate: an invalid page selection is an *argument* error → exit 2, so
scripts can distinguish "wrong parameter" from "failure while processing"
(exit 1). There is an integration test locking that contract in
`tests/integration/test_cli_classification.py`. Inverting it to
`ExecutionError`, as the original item in this task sheet suggested, would be a
public-contract break with no real bug.

## Pending items (resume tomorrow)

### Priority 1 (remaining)
- [x] **`cli.py` `_load_config_file`**: ✅ verified — there is no `SystemExit`
      under `src/`; the loader (`_load_yaml_config`) uses `UsageError`/
      `ExecutionError`.
- [x] **`security.py` umask block**: ✅ verified — no `RuntimeError` or
      `PermissionError` in the module; the flow's only `raise` is the
      `UsageError` already fixed in `d77c039`.
- [x] **`UnicodeEncodeError` on output paths**: ✅ done in `e94a7eb` (see
      "Update from the 2026-12-17 session" above).
- [x] **`_run_batch_command` (cli.py)**: ✅ audited — no `OSError` escapes
      unmapped: the CLI's `_handle` functions catch `PdfStampError` (the type's
      exit code) and `Exception` (exit 1) per document/print.

### Priority 2
- [x] **`core/image_stamp.py:212`**: ✅ decided to keep — the `except Exception`
      wraps only the import and serves to set `svglib = None` (deliberate
      degradation when the extra dependency breaks at import).
- [x] **`cli.py` `exc_info=True`**: ✅ kept — already reasonable (a style
      decision recorded in the session: the traceback goes to the log destination).
- [x] **`errors.py` `exit_code` in the MRO**: ✅ verified — `PdfStampError`
      defines `exit_code = EXIT_EXECUTION_ERROR`; subclasses override it. The
      classification tests already lock the values.
- [x] **`core/batch.py` duplicate doc_id**: ✅ decided to keep `ExecutionError`
      — the duplicate comes from the doc_id *generator function* (`Environment`),
      not from the CSV; in normal use it is an environment failure, not a user
      error.
- [x] **`core/batch.py` `except Exception` when building the plan**: ✅ decided
      to keep — the function builds the manifest message and re-raises with the
      type's exit code; catching only `UsageError` would leave `InvalidPdfError`
      etc. without the context message.
- [x] **`core/job.py:102–107` useless `finally`**: ✅ verified — no longer
      present in the file.
- [x] **`core/page_selection.py` `PageSelectionError`**: ✅ not inverted —
      see the "Decision: why `PageSelectionError` still inherits from
      `UsageError`" section above. Inverting it to `ExecutionError`, as the
      HANDOFF suggested, would break a deliberate public contract.

### Process
- [x] Decide with the user whether the in-progress changes should be committed
      — ✅ committed (`d77c039` + `e94a7eb`).
- [x] docs/agents.md requires: 100% coverage on `security.py`, messages without
      absolute paths, local exceptions ≠ builtins, exit codes 0/1/2/130.
      ✅ verified on 2026-12-17: `security.py` 100% (84/84 statements);
      no builtin raises in business flow (only `PdfStampError` subclasses);
      error messages audited with no absolute paths; exit codes 0/1/2/130
      locked by tests. Task sheet 100% closed.

## Environment notes
- Venv in `.venv/` (source .venv/bin/activate). Files use LF.
- Be careful with edits: re-read the region before editing (several edits failed
  due to stale content in the session).
- `UnicodeDecodeError` is a subclass of `ValueError`, not `OSError` — the order
  of `except` clauses in `load_recipients` matters (a comment was already added
  in the code).

## Original priority table (summary)

| # | Finding | Location | Priority |
|---|---------|----------|----------|
| 1 | Builtin in business flow (NotADirectoryError✅, umask PermissionError/RuntimeError, SystemExit(2)) | security.py, cli.py | P1 |
| 2 | UnicodeEncodeError unmapped on output paths | security.py/templates | P1 |
| 3 | Missing OSError→ExecutionError in `_run_batch_command` | cli.py | P1 |
| 4 | Broad `except Exception` on svglib | image_stamp.py:212 | P2 |
| 5 | `exc_info=True` universally on unexpected exceptions | cli.py:501 | P2 |
| 6 | `exit_code` on the concrete root + MRO inheritance | errors.py | P2 |
| 7 | Classification nits (duplicate doc_id, BLE001, useless finally, page_selection) | batch.py, job.py, page_selection.py | P2 |
| 8 | OSError before `main()`'s try in configure_logging | cli.py/logging_config.py | P1 ✅ |
