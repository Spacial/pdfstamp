"""Validação e renderização de estampas de imagem (PNG, JPG ou SVG).

SVG é XML fornecido pelo usuário: antes de qualquer parsing, o documento é
validado com `defusedxml` (DTD, entidades e referências externas proibidas)
para evitar XXE e ataques de expansão de entidades ("billion laughs").
Raster (PNG/JPG) é validado com Pillow, cujo limite `MAX_IMAGE_PIXELS`
protege contra decompression bombs.
"""

from __future__ import annotations

import io
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import defusedxml.ElementTree as defused_ET
from defusedxml.common import DefusedXmlException
from PIL import Image, UnidentifiedImageError
from reportlab.graphics import renderPDF
from reportlab.graphics.shapes import Drawing
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
from svglib.svglib import svg2rlg

from pdfstamp.core.geometry import OverlayTarget
from pdfstamp.core.models import ImageStampSpec
from pdfstamp.errors import InvalidImageError, UnsafeSvgError

ImageKind = Literal["raster", "svg"]


@dataclass(frozen=True)
class ValidatedImage:
    """Uma imagem que já passou por `detect_and_validate_image`."""

    path: Path
    kind: ImageKind


DEFAULT_MAX_DIMENSION_POINTS = 150.0
_SVG_SNIFF_BYTE_COUNT = 2048
_SVG_SIGNATURE_PREFIXES = (b"<?xml", b"<svg")
_UTF8_BOM = b"\xef\xbb\xbf"


def detect_and_validate_image(image_path: Path) -> ImageKind:
    """Identifica o formato do arquivo pelo conteúdo e valida sua integridade.

    Para SVG, isto inclui a checagem de segurança contra XXE. Levanta
    `InvalidImageError`/`UnsafeSvgError` se a imagem não puder ser usada.
    """
    if _looks_like_svg(image_path):
        _validate_svg_is_safe(image_path)
        return "svg"
    _validate_raster(image_path)
    return "raster"


def measure_image(image: ValidatedImage, spec: ImageStampSpec) -> tuple[float, float]:
    """Tamanho final (em pontos) da caixa não rotacionada da imagem estampada."""
    if image.kind == "raster":
        return resolve_target_size(spec, _raster_natural_size(image.path))
    drawing = _load_svg_drawing(image.path)
    return resolve_target_size(spec, (float(drawing.width), float(drawing.height)))


def render_image_overlay(
    image: ValidatedImage, spec: ImageStampSpec, target: OverlayTarget
) -> bytes:
    """Renderiza um PDF de uma página, do tamanho da página alvo, com a imagem.

    A imagem é carregada uma vez e desenhada em cada ponto de `target.positions`,
    no mesmo overlay (repetições custam um único merge por página).
    """
    buffer = io.BytesIO()
    pdf_canvas = Canvas(buffer, pagesize=target.page_size)
    draw_image = (
        _prepare_raster(image.path, spec)
        if image.kind == "raster"
        else _prepare_svg(image.path, spec)
    )

    for x, y in target.positions:
        pdf_canvas.saveState()
        pdf_canvas.setFillAlpha(spec.opacity)
        pdf_canvas.translate(x, y)
        if spec.rotation_degrees:
            pdf_canvas.rotate(spec.rotation_degrees)
        draw_image(pdf_canvas)
        pdf_canvas.restoreState()

    pdf_canvas.showPage()
    pdf_canvas.save()
    return buffer.getvalue()


_DrawCentered = Callable[[Canvas], None]


def _raster_natural_size(image_path: Path) -> tuple[float, float]:
    with Image.open(image_path) as pil_image:
        return (float(pil_image.width), float(pil_image.height))


def _prepare_raster(image_path: Path, spec: ImageStampSpec) -> _DrawCentered:
    width, height = resolve_target_size(spec, _raster_natural_size(image_path))
    image_reader = ImageReader(str(image_path))

    def draw(pdf_canvas: Canvas) -> None:
        pdf_canvas.drawImage(
            image_reader,
            -width / 2,
            -height / 2,
            width=width,
            height=height,
            mask="auto",
            preserveAspectRatio=False,
        )

    return draw


def _prepare_svg(image_path: Path, spec: ImageStampSpec) -> _DrawCentered:
    drawing = _load_svg_drawing(image_path)
    natural_size = (float(drawing.width), float(drawing.height))
    width, height = resolve_target_size(spec, natural_size)
    scale_x = width / natural_size[0] if natural_size[0] else 1.0
    scale_y = height / natural_size[1] if natural_size[1] else 1.0

    def draw(pdf_canvas: Canvas) -> None:
        pdf_canvas.translate(-width / 2, -height / 2)
        pdf_canvas.scale(scale_x, scale_y)
        renderPDF.draw(drawing, pdf_canvas, 0, 0)

    return draw


def resolve_target_size(
    spec: ImageStampSpec, natural_size: tuple[float, float]
) -> tuple[float, float]:
    """Resolve o tamanho final (em pontos) da imagem estampada.

    Se nenhuma dimensão for informada, usa o tamanho natural, limitado a
    `DEFAULT_MAX_DIMENSION_POINTS` no maior lado (preservando proporção),
    para que uma imagem de alta resolução não domine a página por padrão.
    """
    natural_width, natural_height = natural_size
    if natural_width <= 0 or natural_height <= 0:
        raise InvalidImageError("A imagem possui dimensões inválidas.")

    if spec.width is not None and spec.height is not None:
        return (spec.width, spec.height)
    if spec.width is not None:
        scale = spec.width / natural_width
        return (spec.width, natural_height * scale)
    if spec.height is not None:
        scale = spec.height / natural_height
        return (natural_width * scale, spec.height)

    longest_side = max(natural_width, natural_height)
    if longest_side <= DEFAULT_MAX_DIMENSION_POINTS:
        return (natural_width, natural_height)
    scale = DEFAULT_MAX_DIMENSION_POINTS / longest_side
    return (natural_width * scale, natural_height * scale)


def _looks_like_svg(image_path: Path) -> bool:
    try:
        with image_path.open("rb") as handle:
            head = handle.read(_SVG_SNIFF_BYTE_COUNT)
    except OSError:
        return False
    stripped = head.lstrip(_UTF8_BOM).lstrip()
    return stripped.startswith(_SVG_SIGNATURE_PREFIXES)


def _validate_raster(image_path: Path) -> None:
    try:
        with Image.open(image_path) as pil_image:
            pil_image.verify()
    except UnidentifiedImageError as exc:
        raise InvalidImageError(
            f"Formato de imagem não suportado (use PNG, JPG ou SVG): {image_path.name}"
        ) from exc
    except Image.DecompressionBombError as exc:
        raise InvalidImageError(
            f"Imagem excede o limite seguro de pixels: {image_path.name}"
        ) from exc
    except OSError as exc:
        raise InvalidImageError(f"Não foi possível ler a imagem: {image_path.name}") from exc


def _validate_svg_is_safe(image_path: Path) -> None:
    try:
        defused_ET.parse(
            str(image_path), forbid_dtd=True, forbid_entities=True, forbid_external=True
        )
    except DefusedXmlException as exc:
        raise UnsafeSvgError(
            f"SVG contém construções não permitidas (DTD/entidades/referências externas): "
            f"{image_path.name}"
        ) from exc
    except defused_ET.ParseError as exc:
        raise InvalidImageError(f"SVG inválido: {image_path.name}") from exc


def _load_svg_drawing(image_path: Path) -> Drawing:
    try:
        drawing = svg2rlg(str(image_path))
    except Exception as exc:  # svglib pode levantar diversos erros de parsing de SVG
        raise InvalidImageError(f"Não foi possível processar o SVG: {image_path.name}") from exc
    if drawing is None:
        raise InvalidImageError(f"Não foi possível processar o SVG: {image_path.name}")
    return drawing
