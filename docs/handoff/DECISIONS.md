# Design decisions (lightweight ADR)

Each decision has a stable identifier (`D01`, `D02`…). Task sheets reference
these IDs. To change a decision, add a new entry that supersedes it
("Supersedes D0X") — do not edit the old text.

## D01 — Stamp options grouped into `StampOptions`

`stamp_multi` already had 5 parameters and was about to gain more (variables).
Per the "at most ~3 parameters" rule, the optional options became an immutable
dataclass:

```python
@dataclass(frozen=True)
class StampOptions:
    rng: random.Random | None = None
    metadata: Mapping[str, str] = {}  # valores podem conter {variaveis}
    variables: Mapping[str, str] = {}  # variáveis de documento
```

`stamp_multi(input_path, output_path, stamps, options=None)`. The
`stamp_text`/`stamp_image` shortcuts keep their existing signature
(backward compatibility).

## D02 — Custom template syntax, never `str.format`

`str.format`/`format_map` allow attribute access (`{0.__class__}`) and format
specifiers — an unnecessary attack surface with data coming from a CSV. The
engine (`core/templating.py`) accepts only:

- `{nome}` where `nome` matches `[A-Za-z_][A-Za-z0-9_]{0,63}`;
- `{{` and `}}` as literal braces;
- any other occurrence of `{`/`}` is an error (`UsageError`).

An unknown variable is an **error** (reject rather than fix), detected
**before** any file is written.

Consequence (accepted breaking change): stamp text with a literal `{` must now
be written as `{{`.

## D03 — Built-in and reserved variables

| Variable | Scope | Value |
|---|---|---|
| `page` | page | page number (1-indexed) |
| `page_count` | page | total pages in the document |
| `doc_id` | document | unique ID of the copy (D05) |
| `date` | document | local date `YYYY-MM-DD` of the run |
| `datetime` | document | local ISO 8601 date/time, second precision |
| `row` | document (`batch` only) | CSV data row number (1-indexed) |

Page variables exist only in stamp **text**; metadata only sees document
variables. Built-in names are reserved: `--var` or a CSV column using these
names → `UsageError`.

## D04 — Text is rendered per page

The stamp text is a template resolved page by page (because of `{page}`), via
`dataclasses.replace(spec, text=rendered)`. Text that becomes empty after
substitution is an error.

## D05 — `doc_id` and tracking metadata

- Default `doc_id`: `uuid.uuid4().hex` (32 hex characters). Can be supplied
  with `--doc-id`, validated by `[A-Za-z0-9][A-Za-z0-9._-]{0,63}`.
- `--trace` writes into the PDF:
  - `/PdfStampDocID` — the `doc_id`;
  - `/PdfStampCreatedAt` — UTC ISO 8601 with `Z` suffix;
  - `/PdfStampSourceSHA256` — SHA-256 of the input PDF;
  - `/PdfStampVersion` — pdfstamp version.
- In `batch`, tracking is **always** on (that is the purpose of the batch).
- Collision between a `--metadata` key and a generated key → `UsageError`.
- The clock and ID generator are injectable (`JobEnvironment`) for
  deterministic tests.

## D06 — Repetitions require random positioning

`count > 1` with a fixed or anchored position would stack identical copies at
the same point — that is a usage error. Limit: `1 ≤ count ≤ 100`. All
repetitions on a page are drawn into **a single overlay** (one `merge_page`
per page per stamp) so merge cost is not multiplied.

## D07 — Anchored position

New type `AnchoredPosition(anchor, margin)` with 9 anchors (`top-left`,
`top-center`, `top-right`, `center-left`, `center`, `center-right`,
`bottom-left`, `bottom-center`, `bottom-right`). The anchor positions the
**unrotated box** of the stamp within the margin. Exposed in YAML
(`position: {mode: anchor, anchor: top-right, margin: 18}`); there is no CLI
flag for it in this iteration (avoids bloating the interface).

## D08 — Optional background on text stamps

`TextStampSpec.background_color: RGB | None`. A rectangle behind the text with
fill proportional to the font and the same opacity as the text. CLI:
`--background r,g,b`; YAML: `background: [r, g, b]`.

## D09 — TLP 2.0 classification

`--classification {tlp-red,tlp-amber-strict,tlp-amber,tlp-green,tlp-clear}`
available in `text`, `image`, `combine` and `batch`. Effects:

1. Adds a `TLP:<LEVEL>` label to **all** pages, anchored at `top-right`,
   Helvetica-Bold 12 pt, opacity 1.0, colored text on a black background
   (FIRST TLP 2.0 standard colors: RED `#FF2B2B`, AMBER `#FFC000`,
   GREEN `#33FF00`, CLEAR `#FFFFFF`).
2. Writes the metadata `/Classification` = `TLP:<LEVEL>`.

## D10 — `batch` command

```
pdfstamp batch --input doc.pdf --recipients lista.csv --config estampas.yaml \
  --output-dir saida [--filename "{row}_{doc_id}.pdf"] [--manifest caminho.csv] \
  [--delimiter auto|comma|semicolon|tab] [--metadata K=V] [--var K=V] [--classification ...]
```

- UTF-8 CSV (BOM tolerated), with a required header; delimiter detected by
  counting in the header among `,` `;` `\t` when `auto`.
- Headers are normalized into variable names: NFKD → ASCII, lowercase,
  characters outside `[a-z0-9_]` become `_`, no leading/trailing `_`
  (`E-mail` → `e_mail`, `GERENTE` → `gerente`). Collision after normalizing,
  or a reserved name → error.
- Limits: file ≤ 10 MiB, ≤ 10,000 rows, field ≤ 1000 characters, no control
  characters; a row with a field count different from the header's → error.
- **Full validation before writing**: all rows, templates and file names are
  validated before the first PDF is written.
- File name: template without `/` or `\`, must end in `.pdf`; each substituted
  value is "slugified" (`[A-Za-z0-9_-]`; each run of other characters,
  including `.`, becomes one `_`; leading/trailing `_` is removed); result
  resolved with `resolve_safe_path` inside `--output-dir`; duplicate names → error.
- `--output-dir` created with `0o700` if missing; PDFs and manifest are `0o600`.
- Manifest CSV (default `<output-dir>/manifest.csv`), written incrementally:
  `row, doc_id, output_file, output_sha256, source_sha256, created_at` + recipient
  columns. Cells starting with `= + - @ \t \r` get a `'` prefix (protection
  against CSV/formula injection).
- stdout: one generated PDF path per line (for pipes).

## D11 — The `old/` directory

`old/` contains legacy prototypes and possibly sensitive data. It stays out of
git (`.gitignore`) and out of ruff (`extend-exclude`). It is not a source of truth.

## D12 — Random positioning keeps the whole stamp inside the margin

Discovered during the visual review of T08: `mode: random` only picked the
reference point, so long texts (common in batches, e.g. name + email +
`doc_id`) came out clipped at the edges. Now the draw is done for the **center
of the box** of the stamp, already accounting for rotation
(`geometry.rotated_bounds`), within `[margin + half box, page − margin − half
box]`. For text, the center is converted back to the baseline with
`text_stamp.baseline_origin` (which also accounts for rotation).

Consequences: the same `seed` produces different positions than in previous
versions; a stamp larger than the page minus the margins is now a
`UsageError` (previously it was drawn clipped). Fixed positioning does not
change: it remains the reference point supplied by the user.

## D13 — Transactional batch: nothing is published if any copy fails

Supersedes the "manifest written incrementally" part of D10. Some errors only
appear when stamping (an anchor that doesn't fit on a specific page, an
unreadable input PDF). Therefore `run_batch` generates all copies in a private
temporary directory (`mkdtemp` inside `--output-dir`) and only at the end moves
the PDFs to the destination and writes the manifest atomically (temporary file
+ `os.replace`). On any failure, the temporary directory is deleted, no new PDF
appears, and a pre-existing manifest stays intact. Consequence: paths are
printed to stdout only after the whole batch succeeds.

Path comparisons to avoid overwriting (input, CSV, YAML, images, log, manifest,
duplicates) are case-insensitive (`casefold`), because APFS and NTFS are
case-insensitive by default — it is preferable to reject a legitimate case on
case-sensitive systems than to destroy a file.

## D15 — PDF password: resolution at the edge, decryption on read, zero echo
**Date:** 2026-12-17.
**Status:** accepted.
**Context:** T12. The input PDF may be encrypted (AES-256). The password is a
secret: it must not appear in logs, error messages, audit output, or `--dry-run`.
The task sheet predicted `core/document.py`/`open_pdf`, which don't exist; the
single opening point is `core/pdf_processor.py` (`_read_pdf`/`_open_pdf_bytes`,
used by `stamp_text`/`stamp_image` and, via `open`, by `core/job.py` and
`core/batch.py`).
**Decisions:**
1. Resolved at the edge (CLI/SDK), never read from a configuration file.
2. `resolve_document_password(value, environ)` in `security.py`: `env:<NAME>`
   (name must be a valid identifier; empty/missing value is an error),
   `file:<path>` (first line; path contained in the CWD via `resolve_safe_path`,
   D10 criterion; an escaping symlink is blocked) and literal (reserved prefixes;
   no intentional escape — a password that starts with them must go through
   `file:`). No error echoes the value.
3. `--password` on the applying subcommands (`text`, `image`, `combine`, `batch`);
   in batch it applies to all PDFs.
4. Decryption in `core/pdf_processor.py`: `StampOptions.password`
   (`options=` parameter) → `pypdf.decrypt` on read; pikepdf falls into the
   `PdfReadError`/`pdferrors` path while preserving the distinction: no password
   and the file requires one → `PasswordRequiredError`; wrong password → same
   class with its own message. A password error is `UsageError` (exit 2); a
   missing file remains `ExecutionError` (exit 4).
5. Output is always saved without encryption (the writer does not re-encrypt);
   per-document passwords in batch are out of scope (T12 task sheet).
**Consequence:** `PasswordRequiredError(UsageError)`; the required test verifies
that the sentinel password never appears in stderr/audit/`--dry-run`.

## D14 — Pages with `/Rotate`: rotate the overlay, not the page

Supersedes T09's initial approach (`transfer_rotation_to_content`), which
rewrote page content and boxes but left `/Annots` (links, form fields,
comments) at the old coordinates. Now the page is not modified: the overlay is
drawn at the **visible** size (width/height swapped at 90°/270°) and merged
with the transformation that maps visible space to the page's user space
(rotation by `/Rotate` degrees + translation by the CropBox origin). The
original `/Rotate` is preserved.

### Addition to D13 (T10)

Publication stores any pre-existing destination file in `staging/anteriores/`
before replacing it, and restores it on rollback; the rollback runs for any
exception (including `KeyboardInterrupt`); directories created by the batch are
removed (if empty) on failure; write permission on the output directory and the
manifest's directory is checked in the plan. Output PDFs (also in the simple
commands) are written via a temporary file + `os.replace`, which prevents
truncating an input that is a hardlink of the output. Symlinks in `--output`
are resolved beforehand (by `resolve_safe_path`), so the link's **target** is
replaced — same behavior as before T10, with 0o600 guaranteed. A copy
destination that exists and is not a regular file (e.g. a folder named like the
PDF) is refused in the plan (T11).

## D16 — Protected output: AES-256 encryption on write, passwords only on the delivery channel

Implements T13 (encrypted output with a user and/or owner password, YAML
lists/patterns, batch, password rotation combined with `--password`).

1. **Encryption on write**: `_write_pdf` applies
   `writer.encrypt(..., algorithm="AES-256")` when `protect=True`; the generated
   admin password guarantees the document stays administrable
   (`--no-owner-password` gives that up). `cryptography>=44,<47` becomes a
   declared dependency (pypdf's AES-256 requires it; it was already installed as
   a dependency of `pdfly`/`keyring`).
2. **`core/passwords.py` module**: drawing (`secrets`), literal pools with a
   `{password}` placeholder extracted from the YAML (`--password-config`),
   per-document patterns with `{seq}`/`{doc}`, `defaults` (length, alphabets,
   `separate_by`) and `columns:` for batch. An invalid literal list item
   **consumes the position** before failing (validating only after extraction is
   the list's contract).
3. **Password delivery (no-leak rule)**: the value never appears in logs, stderr
   or audit output (only the boolean `protected`). The stdout report lists
   **only passwords drawn by the generator** — those supplied by the user via
   flag/env are not repeated. The `--password-list` CSV is the **single channel
   for full delivery** (all real passwords, including those given via flag),
   written with 0o600, BOM and the same anti-CSV-injection escaping as the
   manifest (D10). It is the only deliberate password persistence, which is why
   it is never echoed or logged.
4. **Values via flags** accept the reserved `env:`/`file:` prefixes from D15
   (`--protect-password`, `--owner-password`); `PasswordConfigError` → exit 2.
5. **Batch**: `--protect` applies to all copies; per-row passwords come from a
   pool/pattern/CSV column (`--password-from-csv <col>` or `columns:` in the
   YAML); the list is published atomically together with the manifest; the
   manifest gains the fixed column `protected`.

**Consequence:** `StampOptions` gains `protect`/`user_password`/`owner_password`;
`JobResult` gains `protected` and `password_report`; password configuration
errors (`PasswordConfigError`) are `UsageError` → exit 2. Required tests:
sentinel password absent from stderr/audit/manifest; PDF reopens with each
password; a wrong password does not open it.

## D17 — JavaScript on open (`/OpenAction`) with DNS resolution

Implements T14. The finalized PDF (after stamping and encryption) gains an open
action that runs JS in the viewer and tries to resolve a domain supplied via a
flag — open telemetry where HTTP is not available.

1. **Vehicle**: `/OpenAction` as an action dictionary `/S /JavaScript` with the
   literal string built from a fixed template
   (`try{app.openDataObject("https://<dom>/");}catch(e){}`). PDF viewers' JS DOM
   has no fetch/XHR; opening the connection already forces DNS resolution.
   `try/catch` guarantees that viewers without JS open the document normally.
   Naming `/OpenAction` directly with `/JavaScript` (a doc JS dictionary) is
   ignored by real viewers — hence the action.
2. **Domain validation** (`normalize_beacon_domain`): RFC 1123 labels +
   alphabetic TLD, ≤253/63 chars, no spaces, URL punctuation, brackets, foreign
   braces or string escapes; literal IPs are tolerated; violation → `UsageError`
   exit 2 **before** writing any file. The error never echoes the received value.
3. **`{doc_id}` marker**: exactly once, as a whole label or suffix
   (`doc-{doc_id}.example.com`); expanded per copy in batch; the expanded domain
   is revalidated before building the JS (a malicious doc_id cannot inject).
4. **Coexistence with an existing `/OpenAction`**: an Array is preserved and the
   action is appended; a pre-existing `/S /JavaScript` that is **ours** is
   replaced (idempotent re-run); from anyone else the file is refused (exit 1) —
   never overwrite third-party JS.
5. **Write order**: the injection runs after `stamp_multi` (which may encrypt),
   reopening the 0o600 output and re-writing it atomically. In batch, an
   injection failure on one copy does not take down the batch (manifest
   `open_js=false`); `--open-js-strict` trades tolerance for abort (exit 1).
6. **Secrecy**: the domain is collection data — it never goes to stdout; it
   appears only in INFO logs (default WARNING). The manifest gains the fixed
   column `open_js` (boolean, never the domain).

**Consequence:** `StampJob`/`BatchJob` gain `open_js_domain`/`open_js_strict`;
`JobResult` and the manifest gain `open_js`; new flag `--open-js` on all four
operations and `--open-js-strict`. Required tests: JS present in the output
reading bytes from disk; injection attempts rejected without writing; per-copy
subdomain by doc_id in batch; a PDF with `--protect`+`--open-js` reopens with a
password and keeps the action.
