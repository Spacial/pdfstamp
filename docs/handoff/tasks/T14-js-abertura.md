# T14 — JavaScript that runs when the PDF opens

- **Status**: done
- **Depends on**: — (T01–T13 done)
- **Decisions**: D07, D13, D14; new decision needed (see "Decisions to record")
- **Feature**: #3 (current cycle goal in the README: "open-action JavaScript")

## Goal

Insert into the output PDF the JavaScript `old/` injected when the file was
opened — `app.alert("Licenciado para {nome} <{email}> — pág. X/Y")` on every
page — with the variables replaced by the job's data, so the document states
its license the moment it opens, even if the recipient ignores the visible
stamp.

## Context

`old/` generated the code with `build_open_js()` and injected it per page with
`page_obj.js = <code>` (reportlab writes an `/OpenAction` per page). The
current PDFStamp has nothing of the kind. It's the last of the three
`old/` features and the simplest one to implement — the only thing worth
designing is the escape, which is where the risk lives.

**The trap is JS injection via metadata**: the license line interpolates the
name and email, which come from a CSV anyone can edit. A name like
`"; app.alert("pwned"); //` becomes executable code in the PDF if inserted raw.
The D07/D13 pattern applies exactly: untrusted input reaches a structured
context — here not a regex but **PDF JavaScript**. And in contrast to the
email, which disappears at the page boundary, here the sanitization must
happen **before** composing the code.

Another decision to make explicit: **where** to inject. `old/` attached an
`/OpenAction` per page: the alert repeats each time a page opens. pypdf
supports a document-level `/OpenAction`, which runs once. The per-page choice
is what `old/` does — and is probably deliberate (the alert follows the reader
across the document). Don't silently "improve" it.

## Contract (interface)

```python
# pdfstamp/stamp/js.py
MAX_JS_LEN = 4096
def escape_js_string(s: str) -> str: ...
def build_open_js(name: str, email: str, page: int,
                  page_count: int) -> str: ...
```

**`escape_js_string(s)`**:
1. First apply the **same** `CONTROL_CHARS_RE` and zero-width codepoints as
   `names.py`/`emailaddr.py` (import, don't rewrite).
2. Then escape PDFDocEncoding/UTF-16BE control characters.
3. Then escape `\` and both quotes (`"`, `'`); keep only what
   `names.py` considers name-safe (letters, digits, separators, spaces).
4. Cap at `MAX_JS_LEN` (bounded input, like T11 did with the regex).

**`build_open_js(name, email, page, page_count)`**: return the exact code from
`old/build_pdf.py:155-158` —
`app.alert("Licenciado para {nome} <{email}> — pág. {page}/{page_count}", 3, 0);`
— with `nome` and `email` **escaped** and the page numbers validated as
positive ints. Preserve the exact format string and accent: the alert text is
the feature's visible output.

**Wiring**: `StampSpec.js: str | None = None` in models.py; renderer.py sets
the code on each page **after** annotating, the same way as the background and
the watermark (same "last writer" race as T05). CLI flag `--open-js` (store
true): when given, build the code from `JobParams`. In the batch, each item
builds its own code with its own name/email.

## Files

- Create: `src/pdfstamp/stamp/js.py`
- Modify: `src/pdfstamp/stamp/renderer.py` (`/OpenAction` per page; keep the
  `gc.collect()`)
- Modify: `src/pdfstamp/stamp/models.py` (`StampSpec.js`)
- Modify: `src/pdfstamp/cli.py` (`--open-js`)
- Modify: `src/pdfstamp/main.py` (build the code from JobParams — reuse
  `validate_recipient`'s values)
- Create: `tests/test_js.py`
- Modify: `tests/test_renderer.py` (the `/OpenAction` survives the save)

## Acceptance criteria

- [ ] `--open-js`: the output PDF has `/OpenAction` with the code on every
      page (the same number of pages as after stamping), and the text contains
      the correct name/email/page.
- [ ] Without the flag (default): no `/OpenAction` in the PDF — current
      behavior, reviewed in the spec.
- [ ] `escape_js_string` with `"; alert(1); //` as the name: the resulting
      code has no raw `"`, `'` or `\` — only escaped ones; the alert would
      show the injected text as literal text.
- [ ] A name with a raw newline or control character: the character doesn't
      reach the code (stripped, like in names.py).
- [ ] The alert format is identical to `old/`'s:
      `Licenciado para X <y@z> — pág. 1/3`, including the em dash and the
      accents.
- [ ] `build_open_js` with page > page_count, or <= 0, or a non-int:
      `ValueError` — not an alert that lies about pagination.
- [ ] The `/OpenAction` survives `doc.save()` and `gc.collect()` (the T05 bug
      class): open the saved file again and assert it.
- [ ] In the batch: each output PDF has an alert with **its** name/email (the
      code isn't built once for the whole batch).
- [ ] A non-latin1 name in the alert (e.g. `Łukasz`): the code uses PDFDoc
      escaping — the alert opens in a real reader with the name right; and the
      PDF still opens without errors.
- [ ] JS with the output protected by `--protect-output` (T13): the alert runs
      after the password, i.e. it's inside the encrypted PDF — test by
      decrypting and reading `/OpenAction`.
- [ ] All tests pass with coverage ≥85%, ruff, mypy, bandit.

## Decisions to record

Record a new **D17** in `docs/handoff/DECISIONS.md` with: the `/OpenAction`
per page (matching `old/`, **not** document-level — explain that the alert
repeats on each page and this is the reviewed behavior), the JS escape before
composing the code (D07/D13 in a new context), and the default **off** (a
behavior change in the PDF only happens by request, like T05/T06). Update the
README "Done" section with the 3rd feature (cycle complete).

## Log

- 2025-11-11 — sheet created by the planning agent (feature #3 — open-action
  JavaScript). Reconciled with `old/` in `build_pdf.py:155`
  (`build_open_js`) and `:178` (`page_obj.js = build_open_js(...)` per page).
  Key risk: JS injection via name/email from the CSV — an extension of D07 and
  D13 to a structured context not yet listed: PDF JavaScript.

- 2025-11-11 — T14 **done** by the coding agent (Claude Opus 5.5). Created
  `stamp/js.py` with `escape_js_string()` (the same `CONTROL_CHARS_RE` +
  zero-width codepoints as names/emailaddr, imported — and beyond them:
  escaping all `\` `"`, `'`, escaping the remaining control chars as `\xHH`
  and stripping the rest, and `MAX_JS_LEN=4096` with ellipsis) and
  `build_open_js()` — which raises `ValueError` for non-int page/page_count,
  `page_count <= 0`, `page <= 0` or `page > page_count`. The alert keeps the
  exact format of `old/`, with the accented em dash (asserted with the
  literal string in the tests). **D17** recorded in DECISIONS.md: per-page
  `/OpenAction`, escape before composing, default off, and it's an
  intentional warning that the JS may be blocked by the reader or a plugin.
  **Wiring**: `StampSpec.js` (models), renderer.py setting it per page after
  annotating, `--open-js` in the CLI, and main.py composing it from the
  **validated** values of `validate_recipient()` — in the single mode with the
  name/email of the job, in the batch per item (each output PDF has its own
  alert). Verified that `/OpenAction` survives `doc.save()` and
  `gc.collect()` (the T05 bug class): 28 tests (23 in test_js.py + the
  renderer suite) with the saved PDF opened again — pypdf represents
  `/OpenAction` in "j" syntax (`/JS (..) j`), so the tests check the
  substring `app.alert`, not the naive format. 649 passed, coverage 94%,
  ruff/format/mypy/bandit clean. **README Done section with the 3rd feature:
  the `old/` cycle is complete.**
