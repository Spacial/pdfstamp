# T07 — Comando `batch` (CSV + manifesto)

- **Estado**: concluída
- **Depende de**: T03, T06
- **Decisões**: D03, D05, D10
- **Funcionalidade**: #1

## Objetivo
Gerar, a partir de um PDF e de uma lista CSV de destinatários, uma cópia
personalizada e rastreável por destinatário, mais um manifesto que liga cada
`doc_id` ao destinatário.

## Contexto
Substitui o fluxo `pdf_meta_stamp.py` → `cria_marca.sh` → `inkscape` → `pdftk`.
Sem subprocessos; tudo em Python.

## Contrato (interface)
```python
# core/batch.py
@dataclass(frozen=True)
class RecipientTable:
    columns: tuple[str, ...]              # nomes normalizados
    rows: tuple[Mapping[str, str], ...]

def normalize_column_name(raw: str) -> str
def parse_recipients(text: str, delimiter: Delimiter) -> RecipientTable
def render_filename(template: str, variables: Mapping[str, str]) -> str
@dataclass(frozen=True)
class BatchJob: ...        # input, table, stamps, output_dir, filename, manifest,
                           # metadata, variables, classification
def plan_batch(job: BatchJob) -> list[PlannedCopy]   # valida tudo, não grava nada
def run_batch(job: BatchJob, environment: JobEnvironment | None = None) -> list[JobResult]
```
CLI: ver D10.

## Arquivos
- Criar: `core/batch.py`, `tests/unit/test_batch.py`, `tests/integration/test_cli_batch.py`.
- Alterar: `cli.py`, `security.py` (se precisar de helper de criação 0o700/0o600 — manter 100%).

## Critérios de aceite
- [x] N linhas → N PDFs, cada um com texto e metadados da sua linha.
- [x] `doc_id` distinto por PDF; manifesto com uma linha por PDF e SHA-256 correto.
- [x] Delimitador `,` `;` e tab detectados em `auto`; BOM UTF-8 tolerado.
- [x] Cabeçalho `E-mail` → variável `e_mail`; colisão/reservado → exit 2.
- [x] Linha com campos a mais/a menos, caractere de controle, campo > 1000,
      arquivo > 10 MiB, > 10 000 linhas → exit 2, **nenhum** PDF gravado.
- [x] Variável desconhecida em qualquer template → exit 2, nenhum PDF gravado.
- [x] Nome de arquivo com `/`, sem `.pdf`, duplicado ou que escape `--output-dir` → exit 2.
- [x] Valores como `../../etc` no CSV não escapam do diretório (slug).
- [x] Célula `=HYPERLINK(...)` sai como `'=HYPERLINK(...)` no manifesto.
- [x] Diretório criado com `0o700`; PDFs e manifesto com `0o600`.
- [x] stdout lista um caminho por linha; logs só em stderr.
- [x] `core/batch.py` com 100% de cobertura.

## Fora de escopo
- Paralelismo; `--continue-on-error`.

## Log
- 2026-09-24 — Claude Opus 5.5 — core/batch.py (100%): parse/load_recipients, normalize_column_name, detect_delimiter, slugify (sem '.'), render_filename, neutralize_formula, plan_batch (valida tudo sem gravar, inclusive texto vazio por linha), run_batch (manifesto incremental 0o600 via O_NOFOLLOW, callback on_copy). security.py ganhou ensure_private_directory e open_private_text_file (100%). StampJob.row_number expõe {row}. pdf_processor.validate_templates ficou público. Smoke test com o caso do old/ OK. 520 testes; bandit e pip-audit limpos.
