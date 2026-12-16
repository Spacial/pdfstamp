"""Modelos de dados imutáveis usados pelo núcleo do pdfstamp."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, cast, get_args

from reportlab.pdfbase.pdfmetrics import standardFonts

from pdfstamp.errors import UsageError

_MIN_OPACITY = 0.0
_MAX_OPACITY = 1.0
_MIN_COLOR_CHANNEL = 0.0
_MAX_COLOR_CHANNEL = 1.0
_DEFAULT_MARGIN_POINTS = 36.0
_DEFAULT_COLOR = (0.5, 0.5, 0.5)
MAX_REPETITIONS = 100
# As 14 fontes padrão do PDF usam WinAnsiEncoding (≈ cp1252), exceto estas duas.
_SYMBOLIC_FONTS = frozenset({"Symbol", "ZapfDingbats"})
_STANDARD_TEXT_ENCODING = "cp1252"


@dataclass(frozen=True)
class PageSelection:
    """Seleção de páginas de um documento: todas, ou uma lista 1-indexada."""

    page_numbers: tuple[int, ...] | None

    @classmethod
    def all_pages(cls) -> PageSelection:
        return cls(page_numbers=None)

    @classmethod
    def specific_pages(cls, page_numbers: tuple[int, ...]) -> PageSelection:
        if not page_numbers:
            raise UsageError("A lista de páginas não pode ser vazia.")
        if any(n < 1 for n in page_numbers):
            raise UsageError("Números de página devem ser >= 1.")
        return cls(page_numbers=page_numbers)

    @property
    def is_all(self) -> bool:
        return self.page_numbers is None


@dataclass(frozen=True)
class FixedPosition:
    """Posição fixa, em pontos PDF, a partir do canto inferior esquerdo."""

    x: float
    y: float

    def __post_init__(self) -> None:
        _validate_finite("A posição fixa", self.x, self.y)


@dataclass(frozen=True)
class RandomPosition:
    """Posição sorteada a cada estampa, dentro da margem da página.

    `seed` é opcional e existe para tornar o comportamento reproduzível em
    testes; em uso normal, deixe `None` para aleatoriedade real.
    """

    margin: float = _DEFAULT_MARGIN_POINTS
    seed: int | None = None

    def __post_init__(self) -> None:
        _validate_finite("A margem", self.margin)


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
ANCHORS: tuple[str, ...] = get_args(Anchor)


def parse_anchor(raw: str) -> Anchor:
    """Valida um nome de âncora vindo de fora (YAML) e o devolve tipado."""
    if raw not in ANCHORS:
        raise UsageError(f"Âncora inválida: {raw!r}. Use uma de: {', '.join(ANCHORS)}.")
    return cast(Anchor, raw)


@dataclass(frozen=True)
class AnchoredPosition:
    """Posição relativa a uma borda ou ao centro da página (D07).

    A caixa *não rotacionada* da estampa é encostada na âncora, respeitando
    `margin`; por isso a posição final depende do tamanho da página e da
    estampa, e é resolvida só na hora de estampar.
    """

    anchor: Anchor
    margin: float = _DEFAULT_MARGIN_POINTS

    def __post_init__(self) -> None:
        parse_anchor(self.anchor)
        _validate_finite("A margem da âncora", self.margin)
        if self.margin < 0:
            raise UsageError("A margem da âncora não pode ser negativa.")


PointPosition = FixedPosition | RandomPosition
Position = FixedPosition | RandomPosition | AnchoredPosition
RGB = tuple[float, float, float]


@dataclass(frozen=True)
class TextStampSpec:
    """Especificação completa de uma estampa de texto."""

    text: str
    pages: PageSelection = field(default_factory=PageSelection.all_pages)
    position: Position = field(default_factory=lambda: FixedPosition(x=36.0, y=36.0))
    font_name: str = "Helvetica"
    font_size: float = 24.0
    color: RGB = _DEFAULT_COLOR
    opacity: float = 0.5
    rotation_degrees: float = 0.0
    repetitions: int = 1
    background_color: RGB | None = None

    def __post_init__(self) -> None:
        _validate_repetitions(self.repetitions, self.position)
        if not self.text:
            raise UsageError("O texto da estampa não pode ser vazio.")
        if self.font_name not in standardFonts:
            raise UsageError(
                f"Fonte não suportada: '{self.font_name}'. Use uma de: {', '.join(standardFonts)}."
            )
        _validate_encodable(self.text, self.font_name)
        _validate_finite("O tamanho da fonte e a rotação", self.font_size, self.rotation_degrees)
        if self.font_size <= 0:
            raise UsageError("O tamanho da fonte deve ser positivo.")
        _validate_opacity(self.opacity)
        _validate_rgb(self.color, "A cor")
        if self.background_color is not None:
            _validate_rgb(self.background_color, "A cor de fundo")


@dataclass(frozen=True)
class ImageStampSpec:
    """Especificação completa de uma estampa de imagem (PNG, JPG ou SVG).

    O caminho do arquivo de imagem não faz parte desta especificação: ele é
    tratado como entrada externa (assim como o PDF de entrada) e validado
    separadamente via `security.resolve_safe_path` na camada de CLI.
    """

    pages: PageSelection = field(default_factory=PageSelection.all_pages)
    position: Position = field(default_factory=lambda: FixedPosition(x=36.0, y=36.0))
    width: float | None = None
    height: float | None = None
    opacity: float = 1.0
    rotation_degrees: float = 0.0
    repetitions: int = 1

    def __post_init__(self) -> None:
        _validate_repetitions(self.repetitions, self.position)
        dimensions = [value for value in (self.width, self.height) if value is not None]
        _validate_finite("As dimensões e a rotação", *dimensions, self.rotation_degrees)
        if self.width is not None and self.width <= 0:
            raise UsageError("A largura da imagem deve ser positiva.")
        if self.height is not None and self.height <= 0:
            raise UsageError("A altura da imagem deve ser positiva.")
        _validate_opacity(self.opacity)


def _validate_repetitions(repetitions: int, position: Position) -> None:
    """Repetir num ponto fixo só empilharia cópias idênticas (D06)."""
    if not 1 <= repetitions <= MAX_REPETITIONS:
        raise UsageError(f"O número de repetições deve estar entre 1 e {MAX_REPETITIONS}.")
    if repetitions > 1 and not isinstance(position, RandomPosition):
        raise UsageError("Repetições (count > 1) exigem posição aleatória (--random).")


def _validate_finite(description: str, *values: float) -> None:
    if not all(math.isfinite(value) for value in values):
        raise UsageError(f"{description} deve(m) ser número(s) finito(s).")


def _validate_encodable(text: str, font_name: str) -> None:
    """Rejeita caracteres que a fonte padrão desenharia como "■".

    Sem isso, um nome como "Łukasz" sairia ilegível na marca d'água sem
    nenhum aviso — justamente a informação que identifica o destinatário.
    """
    if font_name in _SYMBOLIC_FONTS:
        return
    try:
        text.encode(_STANDARD_TEXT_ENCODING)
    except UnicodeEncodeError as exc:
        character = text[exc.start]
        raise UsageError(
            f"O caractere {character!r} não pode ser desenhado com a fonte '{font_name}': "
            "as fontes padrão do PDF cobrem apenas o conjunto Windows-1252 (Latin-1)."
        ) from exc


def _validate_rgb(color: RGB, description: str) -> None:
    if len(color) != 3 or any(
        not _MIN_COLOR_CHANNEL <= channel <= _MAX_COLOR_CHANNEL for channel in color
    ):
        raise UsageError(f"{description} deve ter 3 canais RGB entre 0.0 e 1.0.")


def _validate_opacity(opacity: float) -> None:
    if not _MIN_OPACITY <= opacity <= _MAX_OPACITY:
        raise UsageError("A opacidade deve estar entre 0.0 e 1.0.")


@dataclass(frozen=True)
class ResolvedTextStamp:
    """Uma estampa de texto já pronta para ser aplicada por `stamp_multi`."""

    spec: TextStampSpec


@dataclass(frozen=True)
class ResolvedImageStamp:
    """Uma estampa de imagem já pronta para ser aplicada por `stamp_multi`.

    Ao contrário de `ImageStampSpec` isolado, aqui `image_path` já foi
    validado por `security.resolve_safe_path` — este tipo só existe depois
    dessa validação ter acontecido na camada de CLI.
    """

    spec: ImageStampSpec
    image_path: Path


ResolvedStamp = ResolvedTextStamp | ResolvedImageStamp
