# Mandatory guide for agents

Guide for **any** AI agent (Claude, Codex, Gemini, Copilot, OpenCode, etc.)
or person working in this repository. Read it before making any changes.
This file used to be the root `CLAUDE.md`; it was moved to `docs/` to
centralize the documentation. The generic entry point is
[`AGENTS.md`](../AGENTS.md) in the repo root.

## Overview

Python CLI for Linux and macOS. Package name: `pdfstamp`.

- Python **>= 3.11**
- Supported platforms: **Linux and macOS**. Windows **may** be supported — but it is not a priority.
- Entry point: `pdfstamp` → `pdfstamp.cli:main`

## Goal

I want you to build software for stamping PDFs. It must be perfect, every feature at AAA quality, in every aspect of the application. The application takes a PDF file and generates textual marks on the pages. There must be an option to mark one page or all pages. There must be an option to pass an image file (png, jpg, or svg) and stamp it on one or more pages. There must be an option for a fixed x,y location on the page or a random one (chosen each time it stamps). There must be an option to combine image and text elements, fixed and random per page. There must be an option to include specific metadata for traceability.

Create sub-agents and have sub-agents take care of each part individually, so the application is totally perfect. You must repeat (/loop) over each item and have a sub-agent verifying it to make sure the quality stays AAA. Each separate sub-agent must be a very fierce critic; if the application does not turn out to be AAA quality, it must keep going until it gets there.

Iterate (in /loop) until you reach a result considered totally perfect. Fan out to subagents and execute using UltraCode.

## Structure

```
src/pdfstamp/
  __init__.py
  __main__.py        # allows `python -m pdfstamp`
  cli.py             # argument parsing and orchestration; NO business rules
  logging_config.py  # single logging configuration
  security.py        # input validation, paths, permissions
  core/              # pure business rules, no terminal I/O
                     # (stamps, metadata, protection, passwords, batch,
                     #  open_js — open-action JavaScript beacon, D17)
tests/
  unit/
  integration/
pyproject.toml
```

Rule: `pdfstamp.py` only translates arguments into calls to `core/` and converts exceptions into exit codes. Logic lives in `core/`, which must be testable without subprocesses.

## Commands

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

pytest                          # all tests
pytest --cov=pdfstamp --cov-fail-under=85
ruff check . && ruff format --check .
mypy src
bandit -r src -q                # static security analysis
pip-audit                       # dependency vulnerabilities
```

Before considering a task completed, **all** of the commands above must pass.

## Logging

Levels exposed to the user: `debug`, `info`, `warning`, `critical` (the stdlib `error` level remains available internally).

- Flag: `--log-level {debug,info,warning,critical}` — default `warning`.
- Environment variable: `PDFSTAMP_LOG_LEVEL` (the flag takes precedence).
- Optional flag `--log-file PATH` also writes to a file, created with `0o600` permissions.
- Logs go to **stderr**; **stdout** is reserved for the program's output (to allow pipes).
- Configure logging **once**, in `logging_config.configure_logging()`, called only from `cli.main()`.
- In each module: `logger = logging.getLogger(__name__)`. Never use `print()` for diagnostics.
- Use lazy formatting: `logger.info("Processando %s", nome)`, not f-strings.
- **Never** log secrets, tokens, passwords, authorization headers, or sensitive content, not even at `debug`. Use `security.mask_secret()` when you need to reference one.
- The open-action beacon domain (`--open-js`, D17) is collection data: it never goes to stdout or to the manifest (only the `open_js` boolean); it appears only in an INFO log.

## Security (mandatory)

1. **Process execution**: `subprocess.run([...], shell=False, check=True, timeout=...)`, always with an argument list. `shell=True`, `os.system`, and `os.popen` are forbidden.
2. **Dynamic code**: `eval`, `exec`, `pickle` with external data, and `yaml.load` are forbidden (use `yaml.safe_load`).
3. **Paths**: every user-supplied path goes through `security.resolve_safe_path()`, which resolves symlinks and prevents escaping the base directory (path traversal).
4. **Created files**: restrictive permissions (`0o600` for files, `0o700` for directories). Temporary files only via `tempfile` (`mkstemp`/`TemporaryDirectory`), never predictable names in `/tmp`.
5. **Secrets**: read from environment variables or the system keychain; never hardcoded, never in command-line arguments (they show up in `ps`), never committed. For interactive input, use `getpass.getpass()`. The protected-PDF password (`--password`, D15) accepts `env:`/`file:` prefixes for exactly this reason; the value never appears in logs, stderr, the audit log, or metadata. Protected output (`--protect`, D16) encrypts with AES-256; generated passwords appear only in the stdout report, and the full list (`--password-list`) is the only persistent delivery channel — the audit log and the manifest record only the `protected` boolean.
6. **Privileges**: the CLI must not require root. If `os.geteuid() == 0` without a need, emit a `warning`.
7. **Input**: validate type, size, and format at the boundary (argparse + validators). Reject rather than "fix". The open-action beacon domain (`--open-js`, D17) goes through a strict validator that rejects any character capable of escaping the PDF literal string; an injection attempt is exit 2 without writing a file. The JS that gets written is always the program's fixed template — external content never becomes code.
8. **Network** (if any): verified TLS (never `verify=False`), explicit timeouts.
9. **Errors**: user-facing messages without stack traces or internal details; stack traces only at `debug`.
10. **Dependencies**: minimal, version-pinned in a lock file; `pip-audit` must pass.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | success |
| 1 | expected runtime error (handled) |
| 2 | incorrect usage / invalid argument |
| 130 | interrupted by the user (Ctrl+C) |

## Clean code

- Small functions with a single responsibility; if you need "and" to describe one, split it.
- Names that reveal intent; no obscure abbreviations or magic numbers (use constants).
- Type hints on all public code; `mypy` with no errors.
- At most ~3 parameters per function; beyond that, use a `dataclass`.
- No hidden side effects; I/O at the edges, pure logic in the core.
- Specific exceptions (hierarchy in `pdfstamp.errors`); never `except Exception: pass`.
- No commented-out code and no `TODO` without an associated issue.
- Docstrings explain the **why**, not the obvious.
- Prefer composition over inheritance; inject dependencies (makes testing easier).
- DRY with common sense: duplication is better than the wrong abstraction.

## Tests

- Framework: `pytest` (+ `pytest-cov`). Minimum coverage: **85%**; `security.py` and `logging_config.py` modules: **100%**.
- Every bug fix comes with a test that failed before.
- AAA structure (Arrange, Act, Assert); one behavior per test; the name describes the behavior (`test_rejects_path_outside_base_dir`).
- Use `tmp_path`, `monkeypatch`, and `caplog`; never touch real user files or real network.
- Mandatory coverage: each log level, flag > env precedence, permissions of created files, path traversal (including via symlink), secret masking, exit codes.
- Platform-specific tests: `@pytest.mark.skipif(sys.platform not in ("linux", "darwin"), ...)`.
- CI runs on `ubuntu-latest` and `macos-latest`.

## When working in this repository, the agent must

- Run tests and linters after every change and report the actual result.
- Not add dependencies without justifying them in the PR.
- Not weaken security rules or lower coverage in order to "make it pass".
- Ask before changing the CLI's public interface (flags, exit codes).
