# pdfstamp

CLI for stamping/marking PDF files with text and image marks.

## Status

Implemented features:

- text and image stamping (PNG, JPG or SVG) on a single page, on a list of
  pages, or on all pages;
- fixed position, random position (with several copies per page, `--count`) or
  anchored to a page corner;
- combining several stamps in one run (`combine` + YAML);
- variables in text and metadata (`{nome}`, `{page}`, `{doc_id}`…);
- traceability: custom metadata (`--metadata`), a unique ID per copy
  (`--doc-id`) and tracking metadata (`--trace`);
- TLP 2.0 classification labels (`--classification`);
- batch generation: one personalized, traceable copy per recipient from a
  CSV, with a manifest (`batch`).

## Installation (development)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

## Usage

```bash
pdfstamp text --input entrada.pdf --output saida.pdf --text "CONFIDENCIAL" --pages all
pdfstamp text --input entrada.pdf --output saida.pdf --text "RASCUNHO" --pages 1,3-5 --random --seed 42

pdfstamp image --input entrada.pdf --output saida.pdf --image logo.png --x 400 --y 700
pdfstamp image --input entrada.pdf --output saida.pdf --image marca.svg --pages all --random --opacity 0.6

pdfstamp combine --input entrada.pdf --output saida.pdf --config estampas.yaml

pdfstamp text --input entrada.pdf --output saida.pdf --text "X" \
  --metadata AuditID=abc123 --metadata StampedBy=spacial

pdfstamp text --input entrada.pdf --output saida.pdf \
  --text "Cópia de {nome} · pág. {page}/{page_count}" --var nome="Ana Souza" \
  --random --count 5 --classification tlp-amber --trace

pdfstamp batch --input aula.pdf --recipients alunos.csv --config estampas.yaml \
  --output-dir copias --classification tlp-red
```

By default, an image without explicit `--width`/`--height` uses its natural
size, capped at 150 points on the longest side (preserving aspect ratio), so a
high-resolution photo does not dominate the page.

Positions are measured from the bottom-left corner of the page's visible area
(CropBox), taking `/Rotate` into account: "top-right corner" means what the
reader sees. The page itself is not modified (rotation, links and forms stay
intact); only the stamp is rotated to follow it. The output file may never be
the input file itself.

The paths given to `--input`/`--output`/`--image`/`--config` are resolved
relative to the current directory and may not point outside it (path traversal
protection) — run the command from the folder where the files live.

See `pdfstamp text --help`, `pdfstamp image --help`, `pdfstamp combine
--help` and `pdfstamp batch --help` for all options.

### Combining several stamps (`combine`)

To apply several text and/or image stamps — each with its own page selection
and its own position type (fixed or random) — in a single run, describe them in
a YAML file:

```yaml
stamps:
  - type: text
    text: "CONFIDENCIAL"
    pages: all
    position: { mode: fixed, x: 300, y: 750 }
    opacity: 0.6
  - type: image
    image: logo.png # resolved relative to the current directory, like --image
    pages: "1,3"
    position: { mode: random, seed: 5 }
    width: 80
```

and run `pdfstamp combine --input entrada.pdf --output saida.pdf --config
estampas.yaml`. The file is always read with `yaml.safe_load` (never
`yaml.load`) and is limited to 1 MiB.

Keys accepted in each stamp:

| Key | Type | Stamps | Default |
|---|---|---|---|
| `type` | `text` or `image` | all | required |
| `text` | string (accepts `{variaveis}`) | text | required |
| `image` | path | image | required |
| `pages` | `"all"`, `"1,3"`, `"2-5"` | all | `all` |
| `position` | see below | all | `{mode: fixed, x: 36, y: 36}` |
| `count` | integer 1–100 (above 1 requires `mode: random`) | all | `1` |
| `opacity` | 0.0–1.0 | all | 0.5 (text), 1.0 (image) |
| `rotation` | degrees | all | `0` |
| `font_name`, `font_size` | one of the 14 PDF standard fonts, points | text | `Helvetica`, `24` |
| `color`, `background` | `[r, g, b]` between 0.0 and 1.0 | text | gray, no background |
| `width`, `height` | points | image | natural size (max 150) |

Positions:

```yaml
position: { mode: fixed, x: 300, y: 750 }            # fixed point, in points
position: { mode: random, margin: 36, seed: 7 }      # random; seed is optional
position: { mode: anchor, anchor: top-right, margin: 18 }
```

With a random position, the whole stamp (already rotated) stays inside the
margin; if it does not fit, the command fails with exit code 2 instead of
clipping it.

Anchors: `top-left`, `top-center`, `top-right`, `center-left`, `center`,
`center-right`, `bottom-left`, `bottom-center`, `bottom-right`. The stamp's
bounding box (unrotated) is flush against the anchor, respecting the margin,
regardless of the page size.

### Variables (`--var`)

Stamp texts and `--metadata` values are templates: `{nome}` is replaced by the
value of the variable `nome`. Available in `text`, `image`, `combine` and
`batch`.

```bash
pdfstamp text --input entrada.pdf --output saida.pdf \
  --text "Licenciado para {nome} <{email}>" \
  --var nome="Ana Souza" --var email=ana@example.com \
  --metadata Destinatario={email}
```

Built-in variables (these names are reserved):

| Variable | Value |
|---|---|
| `{page}`, `{page_count}` | current page and total (only in stamp text) |
| `{doc_id}` | unique ID of this copy |
| `{date}`, `{datetime}` | date (`YYYY-MM-DD`) and local date/time of the run |
| `{row}` | CSV row number (only in `batch`) |

Use `{{` and `}}` for literal braces.

The 14 PDF standard fonts cover the Windows-1252 character set (Portuguese
accents, `ç`, `ñ`, `€`…). Text containing characters outside it (`Ł`, `张`,
emoji) is rejected with exit code 2 instead of rendering as "■" — important
when the text identifies the recipient. An unknown variable, a stray brace, or
syntax like `{a.b}`/`{a:>10}` is an error (exit code 2), detected **before**
any file is written.

### Several copies per page (`--count`)

`--count N` (or `count: N` in YAML) stamps N copies at independently drawn
positions on each page, which makes the mark harder to remove. Requires
`--random`; the limit is 100.

```bash
pdfstamp text --input entrada.pdf --output saida.pdf --text "{nome}" --var nome=Ana \
  --random --count 6 --font-size 9 --opacity 0.2
```

### Text background (`--background`)

`--background r,g,b` (or `background: [r, g, b]` in YAML) draws a rectangle
behind the text, useful for labels that stay legible over any content.

### Copy ID and tracking (`--doc-id`, `--trace`)

Every run has a `doc_id` (random, or the value of `--doc-id`, using letters,
digits, `.`, `_` and `-`), available as `{doc_id}`. With `--trace`, the PDF
receives these metadata fields:

| Metadata | Content |
|---|---|
| `PdfStampDocID` | the `doc_id` |
| `PdfStampCreatedAt` | UTC date/time (`2026-01-31T12:00:00Z`) |
| `PdfStampSourceSHA256` | SHA-256 of the input PDF |
| `PdfStampVersion` | pdfstamp version |

Putting `{doc_id}` in the visible text as well lets you identify the copy even
if someone strips the metadata.

### TLP classification (`--classification`)

`--classification {tlp-red,tlp-amber-strict,tlp-amber,tlp-green,tlp-clear}`
applies the official TLP 2.0 label (colored text on a black background, FIRST
colors) to the top-right corner of all pages, on top of the other stamps, and
writes the `Classification` metadata field (e.g. `TLP:RED`). Available in
`text`, `image`, `combine` and `batch`.

### CSV batch (`batch`)

Generates one personalized, traceable copy per recipient. Example: the CSV
`alunos.csv` (UTF-8, with a header; the delimiter `,`, `;` or tab is detected
automatically, or set with `--delimiter`)

```csv
AREA;GERENTE;E-mail
Seguranca;Ana Souza;ana@example.com
TI;José Ñandú;jose@example.com
```

with the `estampas.yaml`

```yaml
stamps:
  - type: text
    text: "{gerente} <{e_mail}> · {doc_id}"
    font_size: 9
    opacity: 0.25
    count: 6
    position: { mode: random }
  - type: text
    text: "Página {page}/{page_count} · cópia {row}"
    font_size: 8
    position: { mode: anchor, anchor: bottom-center, margin: 18 }
```

and the command

```bash
pdfstamp batch --input aula.pdf --recipients alunos.csv --config estampas.yaml \
  --output-dir copias --filename "{row}_{gerente}.pdf" \
  --classification tlp-red --metadata Destinatario={e_mail}
```

produces `copias/1_Ana_Souza.pdf`, `copias/2_Jose_Nandu.pdf` and
`copias/manifest.csv`, and prints the path of each generated PDF to stdout (at
the end of the batch).

- **Columns become variables**: headers are normalized (accents removed,
  lowercased, other characters become `_`): `GERENTE` → `{gerente}`,
  `E-mail` → `{e_mail}`.
- **File names**: `--filename` (default `{row}_{doc_id}.pdf`) accepts columns,
  `--var`, `{row}` and `{doc_id}`; each value is reduced to `[A-Za-z0-9_-]`
  (`../../etc` → `etc`), and the result may not escape `--output-dir` or repeat
  itself.
- **Tracking is always on**: each copy has its own `doc_id` and the metadata
  from `--trace`.
- **Manifest** (`--manifest`, default `<output-dir>/manifest.csv`): one row per
  copy with `row`, `doc_id`, `output_file`, `output_sha256`, `source_sha256`,
  `created_at` and the recipient's columns. Cells starting with `=`, `+`, `-`
  or `@` get a leading `'` so they do not turn into formulas in a spreadsheet.
  Store it somewhere safe: it is what links a leaked `doc_id` to a recipient.
- **All or nothing**: the CSV, templates, texts that would end up empty on some
  row, and file names are all validated before stamping; copies are generated
  in a temporary directory and only published (together with the manifest) if
  every one of them succeeds. On any failure (including Ctrl+C), no new PDF
  appears, PDFs that already existed under the same name are restored, and a
  previous manifest stays intact. A destination without write permission is
  detected before starting.
- **Nothing is overwritten by accident**: no copy or manifest may land on the
  input PDF, the CSV, the YAML, the images, or the `--log-file` — not even
  differing only in letter case (macOS and Windows do not distinguish it).
- **Limits**: CSV up to 10 MiB, 10,000 rows, 256 columns and 1000 characters
  per field, with no control characters.
- **Permissions**: `--output-dir` is created with `0o700` if it does not exist;
  PDFs and the manifest are written with `0o600`.

### Traceability metadata (`--metadata`)

Available in `text`, `image` and `combine`. `--metadata KEY=VALUE` (repeatable)
merges custom fields into the output PDF's metadata without erasing the existing
ones — useful for recording who/when/why a document was stamped:

```bash
pdfstamp text --input entrada.pdf --output saida.pdf --text "APROVADO" \
  --metadata AuditID=REQ-2024-001 --metadata StampedBy=spacial
```

Keys accept letters, digits, `_` and `-` (starting with a letter, up to 100
characters); values are up to 1000 characters and may not contain control
characters. Repeated keys are rejected, as are the ones pdfstamp itself writes
(`PdfStamp*` and `Classification`), so an audit trail cannot be forged.

### Password-protected PDFs (`--password`)

Available in `text`, `image`, `combine` and `batch`. The input PDF is decrypted
in memory (the password is never written anywhere: not in logs, not in stderr,
not in the audit file).

```bash
# literal (visible in shell history: avoid in shared environments)
pdfstamp text --input protegido.pdf --output saida.pdf --text "X" --password "senha123"

# environment variable (recommended)
export PDF_PASSWORD='senha123'
pdfstamp text --input protegido.pdf --output saida.pdf --text "X" --password env:PDF_PASSWORD

# file (only the 1st line; path relative to the CWD, without leaving it)
pdfstamp text --input protegido.pdf --output saida.pdf --text "X" --password file:.se/senha.txt
```

- Reserved prefixes `env:` and `file:`: for a literal password that starts with
  one of them, use `file:` or `env:` anyway (the prefix has no escape).
- If the PDF requires a password and none is given, the message tells you to use
  `--password` and the exit code is `2` (usage error); a wrong password is also
  `2`. One password per run (in `batch`, it applies to every document in the
  batch).
- If the PDF requires only an owner password ("permissions"), pdfstamp opens it
  with an empty user password and removes the protection.

### Password-protected output (`--protect`)

The **output** PDF can be encrypted with AES-256 (`pypdf` +
`cryptography`): an opening (user) password and/or an admin (owner) password.
Combines with `--password` to open the document, change the password and write
it back protected.

```bash
# random opening password drawn by pdfstamp (default)
pdfstamp text --input doc.pdf --output saida.pdf --text "X" --protect

# opening with your own password + random admin; no admin password
pdfstamp text --input doc.pdf --output saida.pdf --text "X" \
  --protect --protect-password env:MINHA_SENHA --no-owner-password

# open a protected PDF and change the passwords (T12 + T13)
pdfstamp text --input protegido.pdf --output novo.pdf --text "X" \
  --password env:ANTIGA --protect
```

- Supplied passwords accept the same `env:`/`file:` prefixes as `--password`.
  Your own admin password may also come from `--owner-password`.
- Every run with `--protect` prints a table
  `document | opening password | admin password` to stdout containing **only
  the passwords drawn by pdfstamp** — the ones you supplied are not repeated.
  Audit logs and the manifest record only the boolean `protected`.
- Without an explicit admin password, pdfstamp generates one (the document stays
  administrable); use `--no-owner-password` to give that up.

### Password lists and patterns (`--password-config`)

A YAML file passed to `--password-config` defines literal lists and/or patterns
per document, with `defaults` (length, alphabets, `separate_by`):

```yaml
defaults:
  user: true
  owner: true
  length: 12
passwords:            # literal list: each PDF gets the next password
  user: [abc12345, def67890]
patterns:             # placeholders {seq}, {doc}, {password}
  owner: "ADM-{seq}-{password}"
```

- Empty patterns become a literal list; a literal list and a pattern for the
  same type are merged in the same order (valid passwords consume a position,
  invalid ones fail with exit 2 when consumed).
- In `batch`, `columns:` in the YAML or `--password-from-csv <col>` uses a CSV
  column as a list of per-row opening passwords.

```bash
pdfstamp batch --csv lista.csv --template tpl.pdf --output-dir saida/ \
  --protect --password-config senhas.yaml \
  --password-list saida/senhas.csv
```

- `--password-list <file>` writes a complete CSV (`file,doc_id,
  user_password,owner_password`) with **all** the real passwords — it is the
  delivery channel for another process to consume (it is never logged).
- In `batch`, `--protect` encrypts every PDF in the batch; the password table
  goes to stdout and the manifest gains a `protected` column.
- A password shorter than 8 characters, invalid YAML, or an exhausted list are
  usage errors (exit 2).

### JavaScript on open (`--open-js`)

`--open-js=DOMAIN` writes an open action into the finished PDF (after stamping
and encryption) that runs JavaScript in the viewer and tries to open a
connection to the domain — the observable effect is the **DNS resolution** (the
PDF viewers' JS DOM has no HTTP/fetch; opening the connection already resolves
the name). Useful as open-telemetry on closed networks.

```bash
# fixed domain
pdfstamp text --input doc.pdf --output out.pdf --text "CONFIDENCIAL" \
  --open-js=coletor.example.com

# one subdomain per copy ({doc_id} becomes the copy's unique ID)
pdfstamp batch --csv lista.csv --template tpl.pdf --output-dir saida/ \
  --open-js=doc-{doc_id}.coletor.example.com
```

- The domain is validated strictly (DNS labels, no spaces/URL punctuation/
  escapes); any attempt to inject code is rejected with exit 2 **without
  writing a file**. The expanded `{doc_id}` is revalidated before the JS is
  assembled.
- `{doc_id}` appears exactly once, as a whole label or a suffix
  (`doc-{doc_id}.exemplo.com`); in `batch` each copy resolves its own subdomain.
- `--open-js` runs after `--protect`: the PDF stays protected and the action
  survives re-encryption.
- In `batch`, an injection failure on one copy does not bring down the batch
  (the manifest records `open_js=false`); `--open-js-strict` aborts with exit 1
  in those cases.
- The domain **never** appears in stdout or in the manifest (only in INFO logs).
- Running JS on open depends on the viewer (Adobe Reader prompts; many block JS
  silently). It is a collection feature subject to that behavior — which is
  also why it is an attack vector to weigh: only use it where the document's
  policy allows.

## Development

```bash
pytest --cov=pdfstamp --cov-fail-under=85
ruff check . && ruff format --check .
mypy src
bandit -r src -q
pip-audit
```

See [docs/agents.md](docs/agents.md) for the repository's full conventions and
[AGENTS.md](AGENTS.md) / [docs/handoff/](docs/handoff/README.md) for the
handoff protocol between agents (tasks, design decisions and status).

## License

This project is distributed under the [GPL-3.0-only](LICENSE) license.
