# T02 — Motor de templates e `--var`

- **Estado**: concluída
- **Depende de**: T01
- **Decisões**: D02, D03, D04
- **Funcionalidade**: #2

## Objetivo
Permitir `--text "Licenciado para {nome} <{email}> — pág. {page}/{page_count}"`
e `--metadata Destinatario={email}`, com substituição segura.

## Contexto
O protótipo antigo usava `sed "s/nome1/$nome/g"` direto num SVG: injeção de
`sed` e de XML. Aqui o texto vai para o reportlab como string (sem XML), e o
motor de template não usa `str.format` (D02).

## Contrato (interface)
```python
# core/templating.py
VARIABLE_NAME_PATTERN: re.Pattern[str]
PAGE_VARIABLES: frozenset[str]          # {"page", "page_count"}
RESERVED_VARIABLES: frozenset[str]      # D03

def find_placeholders(template: str) -> frozenset[str]        # UsageError se malformado
def render_template(template: str, variables: Mapping[str, str]) -> str
def ensure_known_placeholders(template: str, known: Iterable[str], context: str) -> None
def parse_variable_pairs(pairs: Sequence[str]) -> dict[str, str]  # --var CHAVE=VALOR
```
- `parse_variable_pairs`: chave casa `VARIABLE_NAME_PATTERN`; não pode ser
  reservada; sem repetição; valor ≤ 1000 caracteres, sem caracteres de controle.
- `stamp_multi` valida **antes** de processar: placeholders de cada texto ⊆
  `variables ∪ PAGE_VARIABLES`; placeholders de cada valor de metadado ⊆ `variables`.
- CLI: `--var CHAVE=VALOR` (repetível) em `text`, `image`, `combine`.

## Arquivos
- Criar: `src/pdfstamp/core/templating.py`, `tests/unit/test_templating.py`,
  `tests/integration/test_cli_templates.py`.
- Alterar: `core/pdf_processor.py`, `core/metadata.py` (renderizar valores), `cli.py`.

## Critérios de aceite
- [x] `{nome}` substituído; `{{`/`}}` viram chaves literais.
- [x] `{`, `}` soltos, `{}`, `{0}`, `{a.b}`, `{a!r}`, `{a:>10}` → `UsageError`.
- [x] Variável desconhecida → `UsageError` e **nenhum** arquivo de saída criado.
- [x] `{page}`/`{page_count}` corretos em cada página.
- [x] Valores de metadados aceitam variáveis de documento, rejeitam `{page}`.
- [x] `--var` com nome reservado, repetido ou inválido → exit 2.
- [x] Texto vazio após substituição → exit 2.
- [x] `core/templating.py` com 100% de cobertura.

## Testes obrigatórios
- `test_templating.py`: substituição, escapes, cada forma malformada, desconhecida,
  valores com `{` (não re-interpretados), parse de `--var`.
- `test_cli_templates.py`: texto com `--var`, `{page}` por página, erro sem saída.

## Fora de escopo
- Variáveis embutidas de documento (`doc_id`, `date`…) — T03.

## Log
- 2026-09-24 — Claude Opus 5.5 — core/templating.py (100%), --var em text/image/combine, {page}/{page_count} por página, metadados templáveis. Validação acontece em stamp_multi antes de ler/gravar. 266 testes verdes.
