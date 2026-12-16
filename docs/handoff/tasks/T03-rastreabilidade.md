# T03 — `doc_id`, `--trace` e `StampJob`

- **Estado**: concluída
- **Depende de**: T02
- **Decisões**: D03, D05
- **Funcionalidade**: #4

## Objetivo
Cada PDF gerado pode receber um ID único (visível via `{doc_id}` e gravado nos
metadados com `--trace`), permitindo descobrir de qual cópia um vazamento saiu.

## Contexto
O protótipo usava `doc_id="0xdeadbeef"` fixo. Aqui o ID é gerado por cópia.
A composição de variáveis embutidas + metadados de rastreio é regra de negócio,
portanto vive no `core/` (`job.py`), não no `cli.py`.

## Contrato (interface)
```python
# core/job.py
@dataclass(frozen=True)
class JobEnvironment:            # injetável em testes
    clock: Callable[[], datetime] = <agora, com fuso local>
    new_doc_id: Callable[[], str] = <uuid4().hex>
    rng: random.Random | None = None

@dataclass(frozen=True)
class StampJob:
    input_path: Path
    output_path: Path
    stamps: tuple[ResolvedStamp, ...]
    metadata: Mapping[str, str] = {}
    variables: Mapping[str, str] = {}
    doc_id: str | None = None      # None → gerado
    trace: bool = False

@dataclass(frozen=True)
class JobResult:
    output_path: Path
    doc_id: str
    stamped_count: int
    source_sha256: str
    created_at: datetime

def run_job(job: StampJob, environment: JobEnvironment | None = None) -> JobResult
def validate_doc_id(raw: str) -> str
def sha256_file(path: Path) -> str
```
CLI (`text`, `image`, `combine`): `--doc-id ID`, `--trace`. Todos passam a usar `run_job`.

## Arquivos
- Criar: `src/pdfstamp/core/job.py`, `tests/unit/test_job.py`,
  `tests/integration/test_cli_trace.py`.
- Alterar: `cli.py`.

## Critérios de aceite
- [x] `{doc_id}`, `{date}`, `{datetime}` disponíveis no texto e nos metadados.
- [x] `--trace` grava `/PdfStampDocID`, `/PdfStampCreatedAt`,
      `/PdfStampSourceSHA256`, `/PdfStampVersion`.
- [x] Sem `--trace`, nenhum desses metadados é gravado.
- [x] `--doc-id` inválido → exit 2; `--doc-id` válido é usado literalmente.
- [x] Duas execuções sem `--doc-id` geram IDs diferentes.
- [x] `--metadata PdfStampDocID=x --trace` → exit 2 (colisão).
- [x] `--var doc_id=x` → exit 2 (reservado).
- [x] `core/job.py` com 100% de cobertura.

## Testes obrigatórios
- `test_job.py` com `JobEnvironment` determinístico (relógio e ID fixos).
- `test_cli_trace.py`: metadados presentes/ausentes, `{doc_id}` no texto.

## Fora de escopo
- Manifesto (T07).

## Log
- 2026-09-24 — Claude Opus 5.5 — core/job.py (100%): StampJob, JobEnvironment (relógio/ID/rng injetáveis), run_job, validate_doc_id, sha256_file. CLI text/image/combine agora passam por run_job; --doc-id e --trace adicionados. source_sha256 só é calculado com trace. 301 testes verdes.
