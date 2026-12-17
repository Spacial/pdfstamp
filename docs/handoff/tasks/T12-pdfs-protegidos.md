# T12 — Opening and re-writing password-protected PDFs

- **Status**: done
- **Depends on**: — (T01–T11 done)
- **Decisions**: D05, D12, D14; new decision required (see "Decisions to record")
- **Feature**: #1 (the current cycle's goal in the README: "Password-protected PDFs")

## Goal
Allow stamping PDFs opened with a user password — re-writing the output without
protection — and give the user a clear usage message (code 2) when the PDF
requires a password and none was supplied, instead of the generic "invalid PDF"
error.

## Context
`old/` opened protected PDFs with `pikepdf.PasswordError` → `open(fn,
password=senha)` and saved without encryption. The current PDFStamp opens with
`mode='rb'` and any failure becomes `InvalidPdfError` → code 1, without
indicating that the problem is a password and without any way to supply one.

Non-obvious points:

1. **The password never goes to the CLI or the log** (rule in docs/agents.md:
   secrets do not go to the log). The flag must accept `=` (literal), `file:`
   (file) and `env:` (environment variable), in the style of `curl
   --netrc-file`, to allow usage without exposing the password in shell history
   or in `ps`.
2. `pikepdf.open(password=...)` accepts either the user or the owner password;
   after `save()` **without** `encryption=`, the PDF comes out decrypted — a
   product decision already made in `old/` (the stamped copy is the deliverable,
   it does not need to stay protected).
3. The new error class must be a **subclass of `UsageError`** (code 2): a missing
   password is an argument error, analogous to `PageSelectionError` (D in the
   exceptions task sheet of 2026-12-16). A missing file is already an environment
   error (`ExecutionError`), unchanged.
4. In batch, a password only makes sense per whole run (the CSV is of recipients,
   not of passwords). PDFs with **different passwords** remain out of scope.
5. Opening happens on two paths: `reader=` (PDF opened by the caller — the
   password is the responsibility of whoever opened it) and `source=` (the core
   opens it; this is where the password applies). `core/batch.py` propagates
   `source` to `_plan` → `core.stamp`.

## Contract (interface)

```python
# core/document.py
def open_pdf(source: Path, *, password: str | None = None) -> pikepdf.Pdf
# password é repassado a pikepdf.open(password=...).

# errors.py
class PasswordRequiredError(UsageError):
    """PDF exige senha e nenhuma foi informada ou a senha informada é inválida."""

# core/document.py — em vez do InvalidPdfError genérico quando a causa for
# pikepdf.PasswordError:
#   senha ausente   -> PasswordRequiredError("PDF protegido por senha: use --password")
#   senha incorreta -> PasswordRequiredError("senha do PDF incorreta")
# Outras PasswordError/PdfError continuam -> InvalidPdfError.

# cli.py — flag nova em `apply` e `batch`:
#   --password  TEXT   senha do PDF de entrada; aceita literal,
#                      file:<caminho> (conteúdo do arquivo, sem newline final)
#                      ou env:<NOME>  (valor da variável de ambiente)
# A senha não é ecoada em nenhuma mensagem/log; valida-se apenas presença.

# core/batch.py
@dataclass(frozen=True)
class BatchOptions:
    ...
    password: str | None = None    # repassado a open_pdf em _plan
```

`render_stamps`, `stamp_pdf` and the like do **not** change signature: the one
who opens the PDF is `open_pdf`; the pure functions keep receiving
`reader`/`source`.

## Files
- Create: nothing mandatory (extension of the existing modules).
- Modify: `src/pdfstamp/errors.py`, `src/pdfstamp/core/document.py`,
  `src/pdfstamp/core/stamp.py` (threading `password` through the `source=` path),
  `src/pdfstamp/core/batch.py` (`BatchOptions.password`), `src/pdfstamp/cli.py`
  (`--password` flag + `file:`/`env:` resolution), `tests/`, `README.md`,
  `docs/agents.md` ("Usage" section of apply/batch), `docs/handoff/DECISIONS.md`,
  `docs/handoff/README.md`.

## Acceptance criteria
- [ ] PDF with a user password + `--password` (literal, `file:` and `env:`) is
      stamped successfully; the re-written output opens without a password.
- [ ] Protected PDF without `--password`: exit code **2**, the message advises
      using `--password`; no traceback.
- [ ] Wrong password: code 2, message "senha do PDF incorreta" (does not reveal
      the expected nor the supplied password).
- [ ] `--password` does not appear in the log or in messages (test with a
      sentinel string). Non-existent `file:` or empty `env:` → `UsageError`.
- [ ] `batch --password` works; a wrong password aborts the batch
      transactionally (D13) with code 2.
- [ ] Unprotected PDF with `--password` supplied: works normally (pikepdf ignores
      the password when not needed) — document it.
- [ ] Rotation (`/Rotate`) and per-recipient stamps remain intact in the
      re-written output (D14/D12).
- [ ] Full suite green with coverage ≥ 85%; 100% maintained in `security.py`.

## Required tests
- Fixture generation: create a protected PDF in a test with
  `pikepdf.Pdf.save(path, encryption=pikepdf.Encryption(owner="o", user="u", R=6))`
  (`tests/conftest.py`: new fixtures `protected_pdf`, `protected_pdf_owner_only`).
- `tests/unit/test_document.py::test_open_pdf_with_password_abre_pdf_protegido`
- `tests/unit/test_document.py::test_open_pdf_sem_senha_levanta_password_required`
- `tests/unit/test_document.py::test_open_pdf_senha_incorreta_levanta_password_required`
- `tests/unit/test_document.py::test_open_pdf_senha_owner_funciona`
- `tests/unit/test_stamp.py::test_stamp_pdf_source_com_senha_estampa`
- `tests/unit/test_batch.py::test_batch_opcao_password_repassada_ao_abrir`
- `tests/integration/test_cli.py::test_apply_com_password_file_e_env_estampa`
- `tests/integration/test_cli.py::test_apply_pdf_protegido_sem_password_codigo_2`
- `tests/integration/test_cli.py::test_password_nao_aparece_no_log`
- `tests/integration/test_cli_classification.py::test_pdf_protegido_e_classificado_como_erro_de_uso`

## Out of scope
- Distinct passwords per document in `batch` (one password per run).
- Owner password only (owner password without user password): pikepdf's behavior
  applies; if it opens, it stamps; not a dedicated case.
- Preserving/updating the encryption in the output (the stamped copy comes out
  open — as in `old/`).
- Encrypted corrupted PDFs (still `InvalidPdfError`).
- A per-recipient flag in the CSV.

## Decisions to record
On completion, open **D15 — Password-protected PDFs** in
`docs/handoff/DECISIONS.md` with: the `--password` flag and the `file:`/`env:`
syntax; output re-written without protection; `PasswordRequiredError(UsageError)`
→ code 2; password never in logs/messages; scope limited to one password per
run. Update the status board in `docs/handoff/README.md`.

## Log
- 2026-12-17 — opencode — sheet created from the README's "Password-protected
  PDFs" goal; not started yet. Trap: confirm in the installed pikepdf version
  that `open(password=)` accepts `str` (it also accepts `bytes`) and that
  `PasswordError` is raised both for a missing and a wrong password (the
  distinction between the two cases is made by the presence/absence of
  `--password`, not by the exception).
- 2026-12-17 — opencode (Qwen H200 TP2) — done. Implementation adapted to the
  real architecture (the sheet predicted `core/document.py`/`open_pdf`, which do
  not exist): the single opening point is `core/pdf_processor.py`.
  - `errors.py`: `PasswordRequiredError(UsageError)` → code 2 (D12 preserved: a
    non-existent file remains `ExecutionError`/4; an encrypted corrupted PDF
    remains `InvalidPdfError`/1).
  - `security.py`: `resolve_document_password(valor, environ)` with `env:<NAME>`,
    `file:<path>` (1st line; contained in the CWD via `resolve_safe_path`, D10
    criterion; an escaping symlink is blocked) and literal. No error echoes the
    password.
  - `core/pdf_processor.py`: `StampOptions.password`; `stamp_text`/`stamp_image`
    accept `options=`. Decryption with `pypdf.decrypt` (AES-256) on read
    (`_read_pdf`/`_open_pdf_bytes`), falling back to pikepdf on `PdfReadError`.
    Output always saved without protection. Messages: "O PDF de entrada está
    protegido por senha: … Use --password para informá-la." / "A senha informada
    não abre o PDF de entrada: …".
  - `cli.py`: `--password` in `text`, `image`, `combine` and `batch` (one password
    per run; per document in the CSV is out of scope, as in the sheet).
  - `pyproject.toml`: `pikepdf>=9,<11` (error path + future).
  - Tests: resolver unit tests (52, incl. symlink-escape and a non-echo
    sentinel), processor integration (AES-256 literal/env/file, missing/wrong
    password, owner-pw, encrypted corrupted → InvalidPdfError, output opens
    without a password) and CLI (sentinel never in stderr/audit/`--dry-run`; exit
    2; missing-file regression ≠ password). 678 tests; cov 98.69%;
    ruff/format/mypy/bandit/pip-audit clean. D15 recorded; status board updated.
