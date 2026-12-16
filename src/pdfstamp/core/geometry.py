"""Resolução de coordenadas de estampagem: posição fixa, aleatória ou ancorada."""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass

from pdfstamp.core.models import (
    AnchoredPosition,
    FixedPosition,
    PointPosition,
    Position,
    RandomPosition,
)
from pdfstamp.errors import UsageError

Size = tuple[float, float]
Point = tuple[float, float]

_HORIZONTAL_START = "left"
_HORIZONTAL_END = "right"
_VERTICAL_START = "bottom"
_VERTICAL_END = "top"
_ANCHOR_SEPARATOR = "-"


@dataclass(frozen=True)
class Placement:
    """Tudo o que é preciso para posicionar as cópias de uma estampa numa página.

    `box_size` é a caixa que a estampa ocupa na página (já considerando a
    rotação, ver `rotated_bounds`); posições ancoradas e aleatórias a usam para
    manter a estampa inteira dentro da margem.
    """

    position: Position
    page_size: Size
    box_size: Size
    repetitions: int = 1


@dataclass(frozen=True)
class OverlayTarget:
    """Página de overlay a renderizar: tamanho e pontos onde desenhar a estampa."""

    page_size: Size
    positions: Sequence[Point]


def resolve_positions(placement: Placement, rng: random.Random | None = None) -> list[Point]:
    """Resolve uma posição por repetição.

    Para âncoras e posições aleatórias, o ponto devolvido é o **centro** da
    caixa da estampa (D12); para posições fixas, é o ponto informado pelo
    usuário. Sem `rng` injetado, um único gerador semeado por `position.seed` é
    compartilhado entre as repetições — senão, com semente fixa, todas as cópias
    cairiam no mesmo ponto.
    """
    position = placement.position
    if isinstance(position, AnchoredPosition):
        return [resolve_anchor(position, placement.page_size, placement.box_size)]
    if isinstance(position, FixedPosition):
        page_width, page_height = placement.page_size
        return [_resolve_fixed(position, page_width, page_height)] * placement.repetitions

    # Posicionamento visual, não criptográfico.
    generator = rng if rng is not None else random.Random(position.seed)  # noqa: S311 # nosec B311
    return [
        _random_box_center(position, placement, generator) for _ in range(placement.repetitions)
    ]


def rotated_bounds(box_size: Size, rotation_degrees: float) -> Size:
    """Largura e altura da caixa alinhada aos eixos que contém `box_size` rotacionada."""
    width, height = box_size
    radians = math.radians(rotation_degrees)
    cosine, sine = abs(math.cos(radians)), abs(math.sin(radians))
    return (width * cosine + height * sine, width * sine + height * cosine)


def resolve_position(
    position: PointPosition,
    page_width: float,
    page_height: float,
    rng: random.Random | None = None,
) -> Point:
    """Resolve `position` em coordenadas (x, y) dentro dos limites da página.

    Para `FixedPosition`, valida que o ponto está dentro da página e o
    retorna sem alterações. Para `RandomPosition`, sorteia um ponto dentro
    da margem configurada, usando `rng` (injetado para testes determinísticos)
    ou uma nova instância semeada por `position.seed`.
    """
    if isinstance(position, FixedPosition):
        return _resolve_fixed(position, page_width, page_height)
    return _resolve_random(position, page_width, page_height, rng)


def resolve_anchor(position: AnchoredPosition, page_size: Size, box_size: Size) -> Point:
    """Devolve o centro de uma caixa `box_size` encostada na âncora, dentro da margem."""
    page_width, page_height = page_size
    box_width, box_height = box_size
    margin = position.margin
    if box_width + 2 * margin > page_width or box_height + 2 * margin > page_height:
        raise UsageError(
            f"A estampa ({box_width:.0f}x{box_height:.0f} pontos) com margem {margin} não cabe "
            f"na página ({page_width:.0f}x{page_height:.0f} pontos)."
        )

    vertical, horizontal = _split_anchor(position.anchor)
    center_x = _align(horizontal, (page_width, box_width), margin)
    center_y = _align(vertical, (page_height, box_height), margin)
    return (center_x, center_y)


def _split_anchor(anchor: str) -> tuple[str, str]:
    if anchor == "center":
        return ("center", "center")
    vertical, _, horizontal = anchor.partition(_ANCHOR_SEPARATOR)
    return (vertical, horizontal)


def _align(side: str, lengths: tuple[float, float], margin: float) -> float:
    """Centro da caixa num eixo; `lengths` é (comprimento da página, da caixa)."""
    page_length, box_length = lengths
    if side in (_HORIZONTAL_START, _VERTICAL_START):
        return margin + box_length / 2
    if side in (_HORIZONTAL_END, _VERTICAL_END):
        return page_length - margin - box_length / 2
    return page_length / 2


def _resolve_fixed(position: FixedPosition, page_width: float, page_height: float) -> Point:
    if not (0.0 <= position.x <= page_width) or not (0.0 <= position.y <= page_height):
        raise UsageError(
            f"Posição fixa ({position.x}, {position.y}) está fora da página "
            f"({page_width}x{page_height} pontos)."
        )
    return (position.x, position.y)


def _random_box_center(
    position: RandomPosition, placement: Placement, generator: random.Random
) -> Point:
    page_width, page_height = placement.page_size
    _validate_random_margin(position.margin, page_width, page_height)
    box_width, box_height = placement.box_size
    margin = position.margin
    if box_width + 2 * margin > page_width or box_height + 2 * margin > page_height:
        raise UsageError(
            f"A estampa ({box_width:.0f}x{box_height:.0f} pontos) com margem {margin} não cabe "
            f"na página ({page_width:.0f}x{page_height:.0f} pontos); reduza a fonte, o tamanho "
            "ou a margem."
        )
    x = generator.uniform(margin + box_width / 2, page_width - margin - box_width / 2)
    y = generator.uniform(margin + box_height / 2, page_height - margin - box_height / 2)
    return (x, y)


def _validate_random_margin(margin: float, page_width: float, page_height: float) -> None:
    if margin < 0 or margin * 2 >= min(page_width, page_height):
        raise UsageError(
            f"Margem {margin} é grande demais para a página ({page_width}x{page_height} pontos)."
        )


def _resolve_random(
    position: RandomPosition,
    page_width: float,
    page_height: float,
    rng: random.Random | None,
) -> Point:
    margin = position.margin
    _validate_random_margin(margin, page_width, page_height)

    # Posicionamento visual, não criptográfico.
    generator = rng if rng is not None else random.Random(position.seed)  # noqa: S311 # nosec B311
    x = generator.uniform(margin, page_width - margin)
    y = generator.uniform(margin, page_height - margin)
    return (x, y)
