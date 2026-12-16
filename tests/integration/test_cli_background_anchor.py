import os
import unicodedata

import pytest
from pypdf import PdfReader

from pdfstamp.cli import main
from pdfstamp.errors import EXIT_SUCCESS, EXIT_USAGE_ERROR

PAGE_WIDTH = 612.0
PAGE_HEIGHT = 792.0


def _text_origins(pdf_path, needle):
    """Coleta (x, y) da matriz de texto de cada ocorrência de `needle`."""
    origins = []

    def visitor(text, cm, tm, _font_dict, _font_size):
        if needle in text:
            combined_x = cm[0] * tm[4] + cm[2] * tm[5] + cm[4]
            combined_y = cm[1] * tm[4] + cm[3] * tm[5] + cm[5]
            origins.append((combined_x, combined_y))

    PdfReader(str(pdf_path)).pages[0].extract_text(visitor_text=visitor)
    return origins


def _write_config(tmp_path, anchor, margin=18):
    (tmp_path / "stamps.yaml").write_text(
        "stamps:\n"
        "  - type: text\n"
        "    text: ANCORA\n"
        "    font_size: 12\n"
        "    background: [0, 0, 0]\n"
        f"    position: {{mode: anchor, anchor: {anchor}, margin: {margin}}}\n",
        encoding="utf-8",
    )


def _run_combine(tmp_path, monkeypatch, make_pdf):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)
    return main(
        ["combine", "--input", input_pdf.name, "--output", "output.pdf", "--config", "stamps.yaml"]
    )


@pytest.mark.parametrize(
    "anchor,expect_right,expect_top",
    [("top-right", True, True), ("bottom-left", False, False), ("top-left", False, True)],
)
def test_combine_anchor_places_text_in_the_requested_corner(
    make_pdf, tmp_path, monkeypatch, anchor, expect_right, expect_top
):
    _write_config(tmp_path, anchor)

    exit_code = _run_combine(tmp_path, monkeypatch, make_pdf)

    assert exit_code == EXIT_SUCCESS
    [(x, y)] = _text_origins(tmp_path / "output.pdf", "ANCORA")
    assert (x > PAGE_WIDTH / 2) == expect_right
    assert (y > PAGE_HEIGHT / 2) == expect_top
    assert 18 <= x <= PAGE_WIDTH - 18
    assert 18 <= y <= PAGE_HEIGHT - 18


def test_combine_anchor_too_large_for_page_is_rejected(make_pdf, tmp_path, monkeypatch):
    _write_config(tmp_path, "center", margin=400)

    exit_code = _run_combine(tmp_path, monkeypatch, make_pdf)

    assert exit_code == EXIT_USAGE_ERROR
    assert not (tmp_path / "output.pdf").exists()


def test_combine_rejects_unknown_anchor(make_pdf, tmp_path, monkeypatch):
    _write_config(tmp_path, "meio")

    exit_code = _run_combine(tmp_path, monkeypatch, make_pdf)

    assert exit_code == EXIT_USAGE_ERROR


def test_combine_anchor_works_for_images(make_pdf, make_png, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)
    png_path = make_png(size=(40, 20))
    (tmp_path / "stamps.yaml").write_text(
        "stamps:\n"
        f"  - type: image\n    image: {png_path.name}\n"
        "    position: {mode: anchor, anchor: bottom-right, margin: 10}\n",
        encoding="utf-8",
    )

    exit_code = main(
        ["combine", "--input", input_pdf.name, "--output", "output.pdf", "--config", "stamps.yaml"]
    )

    assert exit_code == EXIT_SUCCESS
    content = PdfReader(str(tmp_path / "output.pdf")).pages[0].get_contents().get_data()
    assert f"1 0 0 1 {PAGE_WIDTH - 10 - 20:g} {10 + 10:g} cm".encode() in content


def test_cli_text_background_draws_rectangle(make_pdf, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)

    exit_code = main(
        ["text", "--input", input_pdf.name, "--output", "output.pdf", "--text", "COM_FUNDO"]
        + ["--background", "0,0,0", "--x", "300", "--y", "400"]
    )

    assert exit_code == EXIT_SUCCESS
    content = PdfReader(str(tmp_path / "output.pdf")).pages[0].get_contents().get_data()
    assert b" re\nf" in content


@pytest.mark.parametrize("background", ["preto", "0,0", "2,0,0"])
def test_cli_text_rejects_invalid_background(make_pdf, tmp_path, monkeypatch, background):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)

    exit_code = main(
        ["text", "--input", input_pdf.name, "--output", "output.pdf", "--text", "X"]
        + ["--background", background]
    )

    assert exit_code == EXIT_USAGE_ERROR


def test_cli_text_rejects_unknown_font_with_usage_error(make_pdf, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)

    exit_code = main(
        ["text", "--input", input_pdf.name, "--output", "output.pdf", "--text", "X"]
        + ["--font-name", "Comic-Sans"]
    )

    assert exit_code == EXIT_USAGE_ERROR
    assert "Fonte não suportada" in capsys.readouterr().err


def test_combine_rejects_nan_margin_with_usage_error(make_pdf, tmp_path, monkeypatch):
    _write_config(tmp_path, "center", margin=".nan")

    exit_code = _run_combine(tmp_path, monkeypatch, make_pdf)

    assert exit_code == EXIT_USAGE_ERROR


def test_cli_text_refuses_to_overwrite_input_even_with_different_case(
    make_pdf, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf("Doc.pdf", page_count=1)
    original = input_pdf.read_bytes()

    exit_code = main(["text", "--input", "Doc.pdf", "--output", "doc.pdf", "--text", "X"])

    assert exit_code == EXIT_USAGE_ERROR
    assert input_pdf.read_bytes() == original


@pytest.mark.skipif(not hasattr(os, "link"), reason="hardlinks")
def test_cli_text_refuses_output_hardlinked_to_input(make_pdf, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf("H.pdf", page_count=1)
    os.link(input_pdf, tmp_path / "hl.pdf")
    original = input_pdf.read_bytes()

    exit_code = main(["text", "--input", "H.pdf", "--output", "hl.pdf", "--text", "X"])

    assert exit_code == EXIT_USAGE_ERROR
    assert input_pdf.read_bytes() == original


def test_cli_text_refuses_output_that_is_input_in_other_unicode_form(
    make_pdf, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    composed = unicodedata.normalize("NFC", "Café.pdf")
    input_pdf = make_pdf(composed, page_count=1)
    original = input_pdf.read_bytes()

    exit_code = main(
        ["text", "--input", composed, "--output", unicodedata.normalize("NFD", composed)]
        + ["--text", "X"]
    )

    assert exit_code == EXIT_USAGE_ERROR
    assert input_pdf.read_bytes() == original
