# T06 — Presets de classificação TLP

- **Estado**: concluída
- **Depende de**: T03, T05
- **Decisões**: D09
- **Funcionalidade**: #5

## Objetivo
`--classification tlp-red` aplica o rótulo `TLP:RED` padronizado em todas as
páginas e grava `/Classification` nos metadados.

## Contrato (interface)
```python
# core/presets.py
class Classification(StrEnum): TLP_RED = "tlp-red"; ...
CLASSIFICATION_CHOICES: tuple[str, ...]
def classification_stamp(level: Classification) -> ResolvedTextStamp
def classification_metadata(level: Classification) -> dict[str, str]
```
- `StampJob.classification: Classification | None = None`; `run_job` acrescenta a
  estampa (por último, por cima das demais) e o metadado.
- CLI: `--classification` em `text`, `image`, `combine` (e `batch` em T07).

## Arquivos
- Criar: `core/presets.py`, `tests/unit/test_presets.py`,
  `tests/integration/test_cli_classification.py`.
- Alterar: `core/job.py`, `cli.py`.

## Critérios de aceite
- [x] Cada nível gera o texto e as cores do D09.
- [x] Rótulo presente em todas as páginas, no canto superior direito.
- [x] `/Classification` gravado; colisão com `--metadata Classification=…` → exit 2.
- [x] Valor fora da lista → exit 2 (argparse).
- [x] `core/presets.py` com 100% de cobertura.

## Log
- 2026-09-24 — Claude Opus 5.5 — core/presets.py (100%): Classification (StrEnum), classification_stamp/metadata/label. StampJob.classification; run_job acrescenta o rótulo por último e /Classification (colisão com --metadata → exit 2). --classification em text/image/combine. Armadilha de teste: reportlab escapa ':' e '_' no content stream — compare via extract_text. 412 testes verdes.
