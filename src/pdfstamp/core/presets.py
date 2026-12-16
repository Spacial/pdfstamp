"""Presets de classificação da informação (Traffic Light Protocol 2.0).

O rótulo segue a recomendação do FIRST para TLP 2.0: texto colorido sobre
fundo preto, para ficar legível tanto em páginas claras quanto escuras (o
rótulo TLP:CLEAR é branco e sumiria sem o fundo). Ver
docs/handoff/DECISIONS.md, D09.
"""

from __future__ import annotations

from enum import StrEnum

from pdfstamp.core.models import (
    RGB,
    AnchoredPosition,
    PageSelection,
    ResolvedTextStamp,
    TextStampSpec,
)

CLASSIFICATION_METADATA_KEY = "Classification"

_LABEL_FONT_NAME = "Helvetica-Bold"
_LABEL_FONT_SIZE = 12.0
_LABEL_MARGIN_POINTS = 18.0
_LABEL_OPACITY = 1.0
_LABEL_BACKGROUND: RGB = (0.0, 0.0, 0.0)
_RGB_CHANNEL_MAX = 255


class Classification(StrEnum):
    """Níveis TLP 2.0, com os nomes aceitos por `--classification`."""

    TLP_RED = "tlp-red"
    TLP_AMBER_STRICT = "tlp-amber-strict"
    TLP_AMBER = "tlp-amber"
    TLP_GREEN = "tlp-green"
    TLP_CLEAR = "tlp-clear"


CLASSIFICATION_CHOICES: tuple[str, ...] = tuple(level.value for level in Classification)


def _rgb_from_bytes(red: int, green: int, blue: int) -> RGB:
    return (red / _RGB_CHANNEL_MAX, green / _RGB_CHANNEL_MAX, blue / _RGB_CHANNEL_MAX)


_LABELS: dict[Classification, tuple[str, RGB]] = {
    Classification.TLP_RED: ("TLP:RED", _rgb_from_bytes(0xFF, 0x2B, 0x2B)),
    Classification.TLP_AMBER_STRICT: ("TLP:AMBER+STRICT", _rgb_from_bytes(0xFF, 0xC0, 0x00)),
    Classification.TLP_AMBER: ("TLP:AMBER", _rgb_from_bytes(0xFF, 0xC0, 0x00)),
    Classification.TLP_GREEN: ("TLP:GREEN", _rgb_from_bytes(0x33, 0xFF, 0x00)),
    Classification.TLP_CLEAR: ("TLP:CLEAR", _rgb_from_bytes(0xFF, 0xFF, 0xFF)),
}


def classification_label(level: Classification) -> str:
    """Texto oficial do rótulo, ex.: `TLP:AMBER+STRICT`."""
    return _LABELS[level][0]


def classification_stamp(level: Classification) -> ResolvedTextStamp:
    """Rótulo padronizado no canto superior direito de todas as páginas."""
    label, color = _LABELS[level]
    spec = TextStampSpec(
        text=label,
        pages=PageSelection.all_pages(),
        position=AnchoredPosition(anchor="top-right", margin=_LABEL_MARGIN_POINTS),
        font_name=_LABEL_FONT_NAME,
        font_size=_LABEL_FONT_SIZE,
        color=color,
        opacity=_LABEL_OPACITY,
        background_color=_LABEL_BACKGROUND,
    )
    return ResolvedTextStamp(spec=spec)


def classification_metadata(level: Classification) -> dict[str, str]:
    """Metadado que registra a classificação no próprio PDF."""
    return {CLASSIFICATION_METADATA_KEY: classification_label(level)}
