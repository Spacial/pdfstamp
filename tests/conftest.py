import logging
from collections.abc import Callable
from pathlib import Path

import pytest
from PIL import Image
from reportlab.pdfgen import canvas

PageSize = tuple[float, float]


@pytest.fixture(autouse=True)
def _reset_pdfstamp_logger_state():
    """Evita que `configure_logging` (chamado por testes de CLI) vaze estado
    de logging (handlers, nível, propagate) entre testes de módulos diferentes.
    """
    logger = logging.getLogger("pdfstamp")
    original_handlers = list(logger.handlers)
    original_level = logger.level
    original_propagate = logger.propagate
    yield
    logger.handlers.clear()
    for handler in original_handlers:
        logger.addHandler(handler)
    logger.setLevel(original_level)
    logger.propagate = original_propagate


def _make_pdf(path: Path, page_count: int, page_size: PageSize) -> Path:
    pdf_canvas = canvas.Canvas(str(path), pagesize=page_size)
    for page_index in range(page_count):
        pdf_canvas.drawString(50, 50, f"Página de teste {page_index + 1}")
        pdf_canvas.showPage()
    pdf_canvas.save()
    return path


@pytest.fixture
def make_pdf(tmp_path: Path) -> Callable[..., Path]:
    """Fábrica de PDFs simples para uso em testes.

    Uso: `make_pdf("nome.pdf", page_count=3, page_size=(612, 792))`.
    """

    def factory(
        filename: str = "input.pdf", page_count: int = 1, page_size: PageSize = (612.0, 792.0)
    ) -> Path:
        return _make_pdf(tmp_path / filename, page_count, page_size)

    return factory


@pytest.fixture
def make_png(tmp_path: Path) -> Callable[..., Path]:
    """Fábrica de imagens PNG simples para uso em testes."""

    def factory(filename: str = "stamp.png", size: tuple[int, int] = (80, 40)) -> Path:
        path = tmp_path / filename
        Image.new("RGBA", size, color=(200, 30, 30, 255)).save(path, format="PNG")
        return path

    return factory


@pytest.fixture
def make_jpeg(tmp_path: Path) -> Callable[..., Path]:
    """Fábrica de imagens JPEG simples para uso em testes."""

    def factory(filename: str = "stamp.jpg", size: tuple[int, int] = (80, 40)) -> Path:
        path = tmp_path / filename
        Image.new("RGB", size, color=(30, 120, 200)).save(path, format="JPEG")
        return path

    return factory


_VALID_SVG_TEMPLATE = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">'
    '<rect width="100%" height="100%" fill="#3366cc"/>'
    "</svg>"
)

_MALICIOUS_SVG_XXE = (
    '<?xml version="1.0"?>\n'
    '<!DOCTYPE svg [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>\n'
    '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10">'
    "<text>&xxe;</text></svg>"
)


@pytest.fixture
def make_svg(tmp_path: Path) -> Callable[..., Path]:
    """Fábrica de imagens SVG simples para uso em testes."""

    def factory(filename: str = "stamp.svg", width: int = 80, height: int = 40) -> Path:
        path = tmp_path / filename
        path.write_text(_VALID_SVG_TEMPLATE.format(width=width, height=height), encoding="utf-8")
        return path

    return factory


@pytest.fixture
def make_malicious_svg(tmp_path: Path) -> Callable[..., Path]:
    """Fábrica de um SVG com payload XXE, para testar a blindagem de segurança."""

    def factory(filename: str = "evil.svg") -> Path:
        path = tmp_path / filename
        path.write_text(_MALICIOUS_SVG_XXE, encoding="utf-8")
        return path

    return factory
