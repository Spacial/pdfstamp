import pytest
from pypdf import PdfReader

from pdfstamp.cli import main
from pdfstamp.errors import EXIT_SUCCESS, EXIT_USAGE_ERROR

PAGE_WIDTH = 612.0
PAGE_HEIGHT = 792.0


def _label_origins(page, label):
    origins = []

    def visitor(text, cm, tm, _font_dict, _font_size):
        if label in text:
            origins.append((cm[0] * tm[4] + cm[4], cm[3] * tm[5] + cm[5]))

    page.extract_text(visitor_text=visitor)
    return origins


def _run_text(tmp_path, monkeypatch, make_pdf, *extra_args, page_count=1):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=page_count)
    return main(
        ["text", "--input", input_pdf.name, "--output", "output.pdf", "--text", "CORPO"]
        + list(extra_args)
    )


def test_cli_classification_labels_every_page_top_right(make_pdf, tmp_path, monkeypatch):
    exit_code = _run_text(
        tmp_path, monkeypatch, make_pdf, "--classification", "tlp-red", page_count=3
    )

    assert exit_code == EXIT_SUCCESS
    for page in PdfReader(str(tmp_path / "output.pdf")).pages:
        [(x, y)] = _label_origins(page, "TLP:RED")
        assert x > PAGE_WIDTH * 0.75
        assert y > PAGE_HEIGHT * 0.9


def test_cli_classification_records_metadata(make_pdf, tmp_path, monkeypatch):
    exit_code = _run_text(tmp_path, monkeypatch, make_pdf, "--classification", "tlp-amber-strict")

    assert exit_code == EXIT_SUCCESS
    reader = PdfReader(str(tmp_path / "output.pdf"))
    assert reader.metadata["/Classification"] == "TLP:AMBER+STRICT"


def test_cli_classification_is_drawn_after_other_stamps(make_pdf, tmp_path, monkeypatch):
    _run_text(tmp_path, monkeypatch, make_pdf, "--classification", "tlp-green")

    text = PdfReader(str(tmp_path / "output.pdf")).pages[0].extract_text()
    assert text.index("CORPO") < text.index("TLP:GREEN")


def test_cli_classification_rejects_unknown_level(make_pdf, tmp_path, monkeypatch):
    with pytest.raises(SystemExit) as exc_info:
        _run_text(tmp_path, monkeypatch, make_pdf, "--classification", "secreto")

    assert exc_info.value.code == EXIT_USAGE_ERROR


def test_cli_classification_rejects_colliding_metadata(make_pdf, tmp_path, monkeypatch):
    exit_code = _run_text(
        tmp_path,
        monkeypatch,
        make_pdf,
        "--classification",
        "tlp-red",
        "--metadata",
        "Classification=PUBLICO",
    )

    assert exit_code == EXIT_USAGE_ERROR
    assert not (tmp_path / "output.pdf").exists()


def test_cli_classification_works_with_image_and_combine(make_pdf, make_png, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)
    png_path = make_png()
    (tmp_path / "stamps.yaml").write_text('stamps:\n  - type: text\n    text: "Y"\n', "utf-8")

    image_exit = main(
        ["image", "--input", input_pdf.name, "--output", "img.pdf", "--image", png_path.name]
        + ["--classification", "tlp-clear"]
    )
    combine_exit = main(
        ["combine", "--input", input_pdf.name, "--output", "comb.pdf", "--config", "stamps.yaml"]
        + ["--classification", "tlp-amber"]
    )

    assert (image_exit, combine_exit) == (EXIT_SUCCESS, EXIT_SUCCESS)
    assert "TLP:CLEAR" in PdfReader(str(tmp_path / "img.pdf")).pages[0].extract_text()
    assert "TLP:AMBER" in PdfReader(str(tmp_path / "comb.pdf")).pages[0].extract_text()
