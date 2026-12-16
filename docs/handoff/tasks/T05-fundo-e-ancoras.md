# T05 — Fundo de texto e posição ancorada

- **Estado**: concluída
- **Depende de**: T04
- **Decisões**: D07, D08
- **Funcionalidade**: pré-requisito de #5

## Objetivo
Permitir rótulos legíveis (texto sobre retângulo colorido) posicionados em cantos
da página independentemente do tamanho dela — necessário para o rótulo TLP.

## Contrato (interface)
```python
Anchor = Literal[
    "top-left",
    "top-center",
    "top-right",
    "center-left",
    "center",
    "center-right",
    "bottom-left",
    "bottom-center",
    "bottom-right",
]


@dataclass(frozen=True)
class AnchoredPosition:
    anchor: Anchor
    margin: float = 36.0


Position = FixedPosition | RandomPosition | AnchoredPosition
```
- `geometry.resolve_anchor(position, page_size, box_size) -> (centro_x, centro_y)`;
  erro se a caixa + margem não couber.
- `TextStampSpec.background_color: RGB | None = None`.
- `text_stamp.measure_text_box(spec, text) -> (largura, altura)` (inclui padding do fundo).
- CLI `text`: `--background r,g,b`. YAML: `background: [r,g,b]`,
  `position: {mode: anchor, anchor: top-right, margin: 18}`.

## Arquivos
- Alterar: `core/models.py`, `core/geometry.py`, `core/text_stamp.py`,
  `core/image_stamp.py`, `core/pdf_processor.py`, `core/config.py`, `cli.py`.

## Critérios de aceite
- [x] Cada uma das 9 âncoras posiciona a caixa dentro da margem (teste parametrizado).
- [x] Âncora com caixa maior que a página → `UsageError`.
- [x] Fundo é desenhado atrás do texto (operador `re` no overlay antes do texto).
- [x] `anchor` inválido no YAML → exit 2.
- [x] Posições fixas/aleatórias continuam idênticas.

## Fora de escopo
- Flags de CLI para âncora.

## Log
- 2026-09-24 — Claude Opus 5.5 — AnchoredPosition (9 âncoras, parse_anchor), geometry.Placement/resolve_positions/resolve_anchor, text_stamp.measure_text_box/baseline_origin, fundo (background_color, --background, YAML background), image_stamp.measure_image. Âncora devolve o CENTRO da caixa; para texto o processor converte para linha de base. Bug pré-existente corrigido: fonte inválida agora é UsageError (exit 2), antes 'Erro inesperado' (exit 1). 390 testes verdes.
