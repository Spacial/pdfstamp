# Work handoff

This directory allows work to be interrupted and picked back up by **any**
AI agent or person, without relying on conversation history. All required
state lives here and in git.

## Current cycle goal

Bring the useful ideas from the prototypes in `old/` (`cria_marca.sh`,
`pdf_meta_stamp.py`) into `pdfstamp`, re-implemented with the quality required
by [`docs/agents.md`](agents.md):

| # | Feature | Tasks |
|---|---|---|
| 1 | CSV batch: one PDF per recipient | T07 |
| 2 | Variables in stamp text (`{nome}`, `{email}`…) | T02 |
| 3 | Multiple occurrences per page (`--count`) | T04 |
| 4 | Unique `doc_id` per copy + tracking metadata | T03 |
| 5 | TLP classification presets (RED/AMBER/GREEN/CLEAR) | T05, T06 |

## Status board

Possible states: `pendente` · `em andamento` · `concluída` · `bloqueada`.

> **Note:** The original Portuguese state names were `pendente` (pending),
> `em andamento` (in progress), `concluída` (done), `bloqueada` (blocked).
> They are kept as literal tokens in backticks so that history remains readable.

In addition to the numbered tasks, there is the task sheet
[HANDOFF-EXCEPTIONS.md](HANDOFF-EXCEPTIONS.md) — exception-handling analysis,
completed on 2026-12-17 (P1/P2 items closed or decided; the decision to keep
`PageSelectionError(UsageError)` is documented there).

| Task | Title | Depends on | Status | Commit |
|---|---|---|---|---|
| [T01](tasks/T01-fundacao.md) | Foundation: `StampOptions`, removal of `old/` | — | done | `git log --grep '\[T01\]'` |
| [T02](tasks/T02-templates.md) | Template engine and `--var` | T01 | done | `git log --grep '\[T02\]'` |
| [T03](tasks/T03-rastreabilidade.md) | `doc_id`, `--trace` and `StampJob` | T02 | done | `git log --grep '\[T03\]'` |
| [T04](tasks/T04-repeticoes.md) | Repetitions per page (`--count`) | T01 | done | `git log --grep '\[T04\]'` |
| [T05](tasks/T05-fundo-e-ancoras.md) | Text background and anchored position | T04 | done | `git log --grep '\[T05\]'` |
| [T06](tasks/T06-classificacao-tlp.md) | TLP classification presets | T03, T05 | done | `git log --grep '\[T06\]'` |
| [T07](tasks/T07-lote-csv.md) | `batch` command (CSV + manifest) | T03, T06 | done | `git log --grep '\[T07\]'` |
| [T08](tasks/T08-documentacao-e-revisao.md) | README and final critical review | T07 | done | `git log --grep '\[T08\]'` |
| [T09](tasks/T09-correcoes-revisao.md) | Critical review fixes (R01–R16) | T08 | done | `git log --grep '\[T09\]'` |
| [T10](tasks/T10-segunda-revisao.md) | Second review round fixes (N1–N7) | T09 | done | `git log --grep '\[T10\]'` |
| [T11](tasks/T11-terceira-revisao.md) | Third review round fixes (M1–M3) | T10 | done | `git log --grep '\[T11\]'` |
| [T12](tasks/T12-pdfs-protegidos.md) | Password-protected PDFs (`--password`) | T01 | done | `git log --grep '\[T12\]'` |
| [T13](tasks/T13-saida-protegida.md) | Password-protected output (user/owner) + random passwords | T12 | done | `git log --grep '\[T13\]'` |
| [T14](tasks/T14-js-abertura.md) | JavaScript on open with DNS resolution (`--open-js`) | T13 | done | `git log --grep '\[T14\]'` |

> When changing a status, edit **this table** and the task sheet's "Log"
> section in the same commit. To find a task's commit: `git log --grep '\[T0X\]'`.

## Protocol

1. **Pick up a task**: choose the first `pending` whose dependencies are
   `done`. Change it to `in progress` and record who/when in the task sheet's Log.
2. **Before coding**: read the entire task sheet, the decisions referenced in
   [DECISIONS.md](DECISIONS.md), and the files listed under "Files".
3. **During**: follow TDD (failing test → implementation → refactoring). One
   commit per task (or more, if large), message starting with `[T0X]`.
4. **Interrupted mid-task?** Before stopping, write in the task sheet's Log:
   what was done, what remains, and any pitfalls discovered. Commit even if
   partial (tests must continue to pass; if they don't, mark `blocked` and
   explain why).
5. **Finish**: all acceptance criteria checked, full verification passing
   (below), status `done` on the board.
6. **Changed a decision?** Register a new entry in `DECISIONS.md` — never
   silently rewrite an old decision.

## Definition of done (applies to every task)

- [ ] Task sheet acceptance criteria met, each with an automated test.
- [ ] `pytest --cov=pdfstamp --cov-fail-under=85` passes; `security.py` and
      `logging_config.py` remain at 100%; new `core/` modules at 100%.
- [ ] `ruff check . && ruff format --check .`, `mypy src`, `bandit -r src -q`,
      `pip-audit` all clean.
- [ ] No security rule from [`docs/agents.md`](agents.md) weakened.
- [ ] `cli.py` remains free of business logic (parsing, orchestration, and exit codes only).
- [ ] Functions with at most ~3 parameters (beyond that, use a `dataclass`).
- [ ] README updated if the public interface changed.

## Quick code map

```
src/pdfstamp/cli.py              argparse → core calls → exit codes
src/pdfstamp/core/models.py      immutable specs (text, image, position, pages)
src/pdfstamp/core/config.py      YAML (already loaded) → validated specs
src/pdfstamp/core/pdf_processor.py  reads PDF, applies stamps, writes (StampOptions)
src/pdfstamp/core/geometry.py    fixed / random / anchored → coordinates
src/pdfstamp/core/text_stamp.py  text overlay (reportlab)
src/pdfstamp/core/image_stamp.py image overlay + anti-XXE validation
src/pdfstamp/core/metadata.py    --metadata KEY=VALUE
src/pdfstamp/core/templating.py  (T02) safe {variable}, no str.format
src/pdfstamp/core/job.py         (T03) StampJob/run_job: embedded variables and tracking
src/pdfstamp/core/presets.py     (T06) TLP classification
src/pdfstamp/core/batch.py       (T07) recipient CSV, file names, manifest
```
