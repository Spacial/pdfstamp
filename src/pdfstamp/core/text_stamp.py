"""Renderização de uma estampa de texto em uma página overlay isolada.

Convenção de coordenadas: o ponto de referência de um texto é o **centro
horizontal da linha de base** (é assim que `drawCentredString` desenha). Para
posições ancoradas, que trabalham com o centro da caixa, use
`baseline_origin` para converter.
"""

from __future__ import annotations

import io
import math
from dataclasses import dataclass

from reportlab.pdfbase.pdfmetrics import getAscentDescent, stringWidth
from reportlab.pdfgen import canvas

from pdfstamp.core.geometry import OverlayTarget
from pdfstamp.core.models import TextStampSpec

_BACKGROUND_PADDING_RATIO = 0.25


@dataclass(frozen=True)
class _TextMetrics:
    width: float
    ascent: float
    descent: float  # negativo: distância abaixo da linha de base
    padding: float

    @property
    def box_width(self) -> float:
        return self.width + 2 * self.padding

    @property
    def box_height(self) -> float:
        return self.ascent - self.descent + 2 * self.padding

    @property
    def box_left(self) -> float:
        """Borda esquerda da caixa relativa ao ponto de referência."""
        return -self.box_width / 2

    @property
    def box_bottom(self) -> float:
        """Borda inferior da caixa relativa à linha de base."""
        return self.descent - self.padding


def measure_text_box(spec: TextStampSpec) -> tuple[float, float]:
    """Largura e altura da caixa não rotacionada do texto (inclui o fundo)."""
    metrics = _measure(spec)
    return (metrics.box_width, metrics.box_height)


def baseline_origin(spec: TextStampSpec, box_center: tuple[float, float]) -> tuple[float, float]:
    """Converte o centro da caixa do texto no ponto de referência de desenho.

    O texto gira em torno do ponto de referência, então o deslocamento entre
    a linha de base e o centro da caixa também gira com `rotation_degrees`.
    """
    metrics = _measure(spec)
    center_offset = (metrics.ascent + metrics.descent) / 2
    radians = math.radians(spec.rotation_degrees)
    center_x, center_y = box_center
    return (
        center_x + center_offset * math.sin(radians),
        center_y - center_offset * math.cos(radians),
    )


def render_text_overlay(spec: TextStampSpec, target: OverlayTarget) -> bytes:
    """Renderiza um PDF de uma página, do tamanho da página alvo, com o texto.

    O texto é desenhado uma vez em cada ponto de `target.positions`, todos no mesmo
    overlay, para que repetições custem um único merge por página. O overlay
    é destinado a ser mesclado sobre a página original via `pypdf`.
    """
    buffer = io.BytesIO()
    pdf_canvas = canvas.Canvas(buffer, pagesize=target.page_size)
    metrics = _measure(spec)
    for position in target.positions:
        _draw_text_at(pdf_canvas, spec, metrics, position)

    pdf_canvas.showPage()
    pdf_canvas.save()
    return buffer.getvalue()


def _measure(spec: TextStampSpec) -> _TextMetrics:
    ascent, descent = getAscentDescent(spec.font_name, spec.font_size)
    has_background = spec.background_color is not None
    return _TextMetrics(
        width=stringWidth(spec.text, spec.font_name, spec.font_size),
        ascent=ascent,
        descent=descent,
        padding=spec.font_size * _BACKGROUND_PADDING_RATIO if has_background else 0.0,
    )


def _draw_text_at(
    pdf_canvas: canvas.Canvas,
    spec: TextStampSpec,
    metrics: _TextMetrics,
    position: tuple[float, float],
) -> None:
    x, y = position
    pdf_canvas.saveState()
    pdf_canvas.translate(x, y)
    if spec.rotation_degrees:
        pdf_canvas.rotate(spec.rotation_degrees)
    if spec.background_color is not None:
        _draw_background(pdf_canvas, metrics, (*spec.background_color, spec.opacity))
    red, green, blue = spec.color
    pdf_canvas.setFillColorRGB(red, green, blue, alpha=spec.opacity)
    pdf_canvas.setFont(spec.font_name, spec.font_size)
    pdf_canvas.drawCentredString(0, 0, spec.text)
    pdf_canvas.restoreState()


def _draw_background(
    pdf_canvas: canvas.Canvas, metrics: _TextMetrics, rgba: tuple[float, float, float, float]
) -> None:
    red, green, blue, alpha = rgba
    pdf_canvas.setFillColorRGB(red, green, blue, alpha=alpha)
    pdf_canvas.rect(
        metrics.box_left,
        metrics.box_bottom,
        metrics.box_width,
        metrics.box_height,
        stroke=0,
        fill=1,
    )
