# T01 — Fundação: `StampOptions` e exclusão de `old/`

- **Estado**: concluída
- **Depende de**: —
- **Decisões**: D01, D11
- **Funcionalidade**: base para 2, 3, 4

## Objetivo
Preparar o núcleo para receber variáveis e opções novas sem violar a regra de
~3 parâmetros, e deixar `ruff check .` verde com `old/` presente.

## Contexto
`ruff check .` falha hoje porque varre `old/pdf_meta_stamp.py` (código legado
que nem compila). `stamp_multi` tem 5 parâmetros.

## Contrato (interface)
```python
# core/pdf_processor.py
@dataclass(frozen=True)
class StampOptions:
    rng: random.Random | None = None
    metadata: Mapping[str, str] = field(default_factory=dict)
    variables: Mapping[str, str] = field(default_factory=dict)

def stamp_multi(input_path, output_path, stamps, options: StampOptions | None = None) -> int
```
`stamp_text` e `stamp_image` mantêm a assinatura pública atual.

## Arquivos
- Alterar: `pyproject.toml` (`[tool.ruff] extend-exclude = ["old"]`), `.gitignore` (`old/`),
  `src/pdfstamp/core/pdf_processor.py`, `src/pdfstamp/cli.py`,
  `tests/integration/test_pdf_processor_multi.py`.

## Critérios de aceite
- [x] `ruff check .` passa com `old/` presente.
- [x] `old/` não aparece em `git status`.
- [x] `stamp_multi` aceita `StampOptions`; comportamento idêntico ao anterior.
- [x] Todos os 210 testes pré-existentes continuam passando.

## Testes obrigatórios
- `test_pdf_processor_multi.py::test_stamp_multi_applies_metadata_from_options`

## Fora de escopo
- Usar `variables` (T02).

## Log
- 2026-09-24 — Claude Opus 5.5 — StampOptions criado; stamp_text/stamp_image mantêm assinatura; old/ fora do git e do ruff (ruff também formata blocos de código em .md — esperado). 210 testes verdes.
