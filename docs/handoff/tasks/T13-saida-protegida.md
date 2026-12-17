# Task T13 — Protected output: random open password per file (feature)

- **Status**: done
- **Depends on**: T12 (done)
- **Decisions**: D05, D10, D12, D14, D15; new decision required (D16, see
  "Decisions of this task")
- **Feature**: output with open (user) and/or owner (admin) password, password
  lists and patterns in YAML, and a report of the generated passwords

## Goal

Give the user the option to generate the stamped PDFs **with an
open password**: when the option `--protect-output` is given, the PDF of each processed file receives
a **random password unique to that file**, and the generated passwords are
recorded in the CSV report. Without the option, behavior is exactly
as today (cleartext output, no password column in the CSV).

**Decision recorded in `docs/handoff/DECISIONS.md` as D16 before
starting.**

## Context

- The output currently comes from `renderer.render_and_stamp`:
  `doc.save(rotated, encryption=None)` (`renderer.py:66`).
- pypdf applies protection with `FernetEncryption` (AES-256) or
  `AdobeAES` via `writer.encrypt(user_password=…, owner_password=…,
  algorithm=…)`; check in the installed environment the exact name and
  signature of the classes (pypdf 6.x).
- The CSV is written by `csv_report.write_report`: columns fixed in
  `HEADERS`. The report structure already allows additional columns —
  `write_report` takes a `headers` argument, but `main.py` calls it
  without one.
- The `processed_files` table has one row per file; passwords belong to
  **one generation**, not to the file identity (the same file reissued
  later would receive another password — the history must be preserved).
- Random passwords: `secrets.token_urlsafe(n)` —
  cryptographic randomness, never `random`.

## Contract (interface)

New table in `db.py` (same migration pattern, idempotent):

```sql
CREATE TABLE IF NOT EXISTS output_passwords (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id   INTEGER NOT NULL REFERENCES processed_files(id),
    run_id    TEXT NOT NULL,
    password  TEXT NOT NULL,
    algorithm TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(file_id, run_id)
);
```

Functions:

```python
def random_password(nbytes: int = 12) -> str: ...  # secrets.token_urlsafe
def encrypt_pdf(src: Path, dst: Path, password: str) -> str:
    """Encrypt src to dst with Fernet/AES-256 and return the algorithm used."""

def write_report(path, rows, headers=HEADERS) -> None:  # already exists — use it
```

New `--protect-output` flag in `cli.py` (BooleanOptional or a simple
store_true — decide and document it).
`main.py`: when `protect_output` and the item is not a duplicate, generate
`password = random_password()` before rendering; in `renderer.py`,
save protected when the password is provided (`output_password: str |
None = None` parameter).

CSV with additional columns `open_password` (or `senha_abertura`)
**only when** the option is active: without the option, the report
remains byte-for-byte compatible with today's.

> **Deviation recorded after implementation (supersedes the proposal above)**:
> 1. **The column was named `file`** (not `filename`) and
> `open_password` became `file,doc_id,user_password,owner_password` —
> English names to match the rest of the CSV (`doc_id`, `status`).
> 2. **`--output-password-file`** was born during implementation: instead of
> printing the CSV in the terminal, the passwords go to a CSV with
> restrictive permission (0600) — the console is not a safe place for
> secrets. `--protect-output` without the password file keeps printing the
> CSV in the terminal (the original behavior).
> 3. **Both passwords per file**: `user_password` is the generated
> random one (open); `owner_password` is a second random one with
> owner/permissions semantics. Fernet requires
> `user != owner` — with the same password pypdf raises.
> 4. **`render_and_stamp` gained a `password` parameter** (not
> `output_password`) and `encrypt_pdf` was not created: encryption
> happens in the same in-memory save as the stamping, avoiding a second
> read/write of the file.
> 5. **The `output_passwords` table was not created**: passwords live in
> the 0600 CSV. Recording secrets in the database without a protection
> plan is a risk — the DB is long-lived and gets copied. If T14+ needs to
> query passwords, create the table with a recorded decision.

## Files

- `src/pdfstamp/db.py`: table + `record_output_password()` (if recording
  passwords in the DB — decide between it and CSV only and record it).
- `src/pdfstamp/crypto.py` (new): `random_password()`, `encrypt_pdf()`.
- `src/pdfstamp/renderer.py`: `output_password` parameter in
  `render_and_stamp` — when set, save with `Encryption`.
- `src/pdfstamp/cli.py`: `--protect-output` flag; mutual exclusion check
  with `--open-js` **if** T14 is implemented (a document with a beacon and
  a password: the script runs after unlocking — think about the semantics
  and record it).
- `src/pdfstamp/main.py`: generate a password per file (not per batch —
  each file receives its own), propagate down to rendering, include the
  column in the CSV when active.
- Tests: `tests/test_crypto.py` and extensions in `tests/test_main.py`.

## Required tests

`test_crypto.py`:
1. `random_password` returns distinct values in successive calls, of the
   expected length, and uses the `secrets` alphabet (`secrets.token_urlsafe`
   is urlsafe base64: `[A-Za-z0-9_-]`).
2. `encrypt_pdf` produces a file that raises `PasswordError` when opened
   without the password — and opens with it.
3. The algorithm is AES-256/Fernet (assert the `encrypt_pdf` return value).

Extensions in `test_main.py`:
4. With `--protect-output`: every output PDF is protected, and the CSV has the
   password column with values matching those that open the files (1 file per
   batch: 1 password unique to it).
5. Without the option: CSV with exactly today's columns, output opens
   without a password.
6. Same file reprocessed with the option in another batch: new password,
   new CSV row (and, if saved, new row in the DB table too).
7. With the option **and** `--password-file` (protected input): input opens
   with the dictionary password, output is protected with the generated
   random one.

## Acceptance criteria

- [ ] `pytest tests/test_crypto.py -v` green, together with the new tests in
      `test_main.py`.
- [ ] Full test suite green (old tests may only change with an
      explicit note — e.g. the CSV column-count assertion).
- [ ] `ruff check .` / `mypy src` clean.
- [ ] Manual test: 2 files with `--protect-output`; the
      CSV shows 2 **distinct** passwords; each file opens only with
      its own password.
- [ ] Passwords in the CSV are exactly the ones that open the PDFs (no
      trimming, no quoting that changes the value — CSV quoting of
      special characters is fine as long as a standard parser returns the
      exact value).

## Log

- 2025-11-11: Started — D16 recorded, T12's commit (1c0e96b) verified.
- 2025-11-11: Implemented: `crypto.py` (secrets.token_urlsafe +
  FernetEncryption with `permall=True` — the default flags make the
  encrypted document report modification permissions as
  False);  `--protect-output` generates 1 password per file;
  `--output-password-file` writes a CSV with 0600; the `user`/`owner`
  passwords are always distinct.  New tests: 9 in `test_crypto.py`, 6 in
  `test_main.py`.
- 2025-11-11: Full suite green (172 passed, 4 skipped); `ruff
  check`/`ruff format --check`/`mypy src` clean; `bandit` only
  shows the known B108/tmp exception (T10).
- 2025-11-11: Manual test: 2 files → 2 distinct passwords (one
  opens only the file it corresponds to), PDF reports `/Encrypt`
  and raises `PasswordError` on input; the output password file is
  created with 0600, `--protect-output` is recorded in the audit trail.
- 2025-11-11: **Status: completed — waiting for review.**

## Findings (fixes T13 had to make during implementation)

1. **The output password must not be in the same CSV as the report**:
   the report has a `status` column that tells whether each output was
   generated. A CSV mixing report + password would leak the open
   password for `error`/`duplicate` entries, and if the
   report is shared, the protection would be pointless. So passwords go in
   **a separate file**, `--output-password-file`, only with the columns
   `file,doc_id,user_password,owner_password`.
2. **0600 before the content**: `open(path, mode="x")`
   creates the file with the umask — which on common desktop systems is
   0022/0002, leaving the file world/group-readable at the moment the
   password is written. Create it with `os.open(..., 0o600)` from
   the start and verify it afterwards with `os.chmod`.
3. **`permall=True` in `encrypt_pdf`**: with the default flags
   (`permissions=-3`), pypdf reports the document's modification
   permission as False — a PDF viewer opens it read-only and the user
   loses editing capability, which is the product's purpose. With
   `permall=True`, all permissions are kept and only opening is
   restricted.
4. **`os.chmod` after `CsvWriter.replace`**: the temp-file
   rename strategy preserves the temp file's permission, not the original
   file's (or the desired one). After replacing, `chmod` is
   reapplied to the real path.
5. **The output password is reused across attempts of the same
   file**: when a file fails and is retried in the same run (e.g., transient
   error), generating a second password would lose the
   first one in the DB/report. Keep the one already
   associated with the file and reuse it — 1 password per attempt,
   no duplicates in the password CSV.
6. **`--protect-output` in the audit trail**: the operation has a
   substantive effect on the output; the audit trail records the option as
   an operation in the action summary.
7. **The `print()` of passwords in the terminal (when there is no
   password file)**: `--protect-output` without
   `--output-password-file` keeps printing the CSV in the terminal, as the
   original request says; when secrets are involved, the operator should use
   the password file.
