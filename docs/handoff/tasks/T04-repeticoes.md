# T04 — Repetições por página (`--count`)

- **Estado**: concluída
- **Depende de**: T01
- **Decisões**: D06
- **Funcionalidade**: #3

## Objetivo
`--count N --random` estampa N cópias do texto/imagem em posições aleatórias
independentes em cada página, dificultando a remoção da marca.

## Contexto
O protótipo usava 6 posições fixas para o nome e 6 para o email. Aqui é um
parâmetro genérico e as posições variam por página e por cópia.

## Contrato (interface)
- `TextStampSpec.repetitions: int = 1`, `ImageStampSpec.repetitions: int = 1`.
  Validação: `1 ≤ repetitions ≤ MAX_REPETITIONS (100)`; `> 1` exige `RandomPosition`.
- `render_text_overlay(spec, page_width, page_height, positions)` e
  `render_image_overlay(image_path, kind, spec, page_width, page_height, positions)`
  desenham todas as posições num overlay (o último parâmetro virou sequência).
- CLI: `--count N` em `text` e `image`. YAML: `count: N`.

## Arquivos
- Alterar: `core/models.py`, `core/text_stamp.py`, `core/image_stamp.py`,
  `core/pdf_processor.py`, `core/config.py`, `cli.py` e testes correspondentes.

## Critérios de aceite
- [x] `--count 5 --random` → texto aparece 5 vezes por página.
- [x] `--count 2` sem `--random` → exit 2 com mensagem clara.
- [x] `--count 0` e `--count 101` → exit 2.
- [x] Um único `merge_page` por página por estampa.
- [x] Com `--seed`, resultado reprodutível.

## Testes obrigatórios
- Unit: validação de `repetitions` nos specs e no YAML.
- Integração: contagem de ocorrências via `extract_text`.

## Fora de escopo
- Distribuição em grade/anti-sobreposição.

## Log
- 2026-09-24 — Claude Opus 5.5 — repetitions nos specs (1-100, >1 exige RandomPosition), --count e YAML count. Renderizadores recebem positions; imagem carregada uma vez (raster vira 1 XObject reutilizado). Armadilha: com seed e sem rng injetado, um gerador por página é compartilhado entre as repetições (senão todas cairiam no mesmo ponto). Dívida conhecida: render_image_overlay tem 6 parâmetros (pré-existente). 330 testes verdes.
