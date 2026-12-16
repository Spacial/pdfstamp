import pytest
from pypdf import PdfReader
from reportlab.pdfbase.pdfmetrics import stringWidth

import pdfstamp.core.pdf_processor as processor_module
from pdfstamp.cli import main
from pdfstamp.errors import EXIT_SUCCESS, EXIT_USAGE_ERROR


def _run_text(tmp_path, monkeypatch, make_pdf, *extra_args, page_count=1, output="output.pdf"):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=page_count)
    return main(
        ["text", "--input", input_pdf.name, "--output", output, "--text", "MARCA", *extra_args]
    )


def test_cli_count_stamps_text_n_times_on_every_page(make_pdf, tmp_path, monkeypatch):
    exit_code = _run_text(
        tmp_path,
        monkeypatch,
        make_pdf,
        "--random",
        "--count",
        "5",
        "--font-size",
        "8",
        page_count=2,
    )

    assert exit_code == EXIT_SUCCESS
    for page in PdfReader(str(tmp_path / "output.pdf")).pages:
        assert page.extract_text().count("MARCA") == 5


def test_cli_count_merges_a_single_overlay_per_page(make_pdf, tmp_path, monkeypatch):
    calls = []
    original = processor_module.render_text_overlay
    monkeypatch.setattr(
        processor_module,
        "render_text_overlay",
        lambda *args: calls.append(args) or original(*args),
    )

    exit_code = _run_text(tmp_path, monkeypatch, make_pdf, "--random", "--count", "6", page_count=3)

    assert exit_code == EXIT_SUCCESS
    assert len(calls) == 3
    assert all(len(call[1].positions) == 6 for call in calls)


def test_cli_count_with_seed_is_reproducible(make_pdf, tmp_path, monkeypatch):
    args = ("--random", "--seed", "11", "--count", "4")

    _run_text(tmp_path, monkeypatch, make_pdf, *args, output="a.pdf")
    _run_text(tmp_path, monkeypatch, make_pdf, *args, output="b.pdf")

    first = PdfReader(str(tmp_path / "a.pdf")).pages[0].get_contents().get_data()
    second = PdfReader(str(tmp_path / "b.pdf")).pages[0].get_contents().get_data()
    assert first == second


def test_cli_count_repetitions_land_on_distinct_positions_even_with_seed(
    make_pdf, tmp_path, monkeypatch
):
    positions = []
    original = processor_module.render_text_overlay
    monkeypatch.setattr(
        processor_module,
        "render_text_overlay",
        lambda *args: positions.extend(args[1].positions) or original(*args),
    )

    _run_text(tmp_path, monkeypatch, make_pdf, "--random", "--seed", "3", "--count", "4")

    assert len(set(positions)) == 4


def test_cli_count_above_one_requires_random(make_pdf, tmp_path, monkeypatch, capsys):
    exit_code = _run_text(tmp_path, monkeypatch, make_pdf, "--count", "2")

    assert exit_code == EXIT_USAGE_ERROR
    assert "--random" in capsys.readouterr().err
    assert not (tmp_path / "output.pdf").exists()


@pytest.mark.parametrize("count", ["0", "101", "-3"])
def test_cli_count_outside_range_is_rejected(make_pdf, tmp_path, monkeypatch, count):
    exit_code = _run_text(tmp_path, monkeypatch, make_pdf, "--random", "--count", count)

    assert exit_code == EXIT_USAGE_ERROR


def test_cli_image_count_draws_image_n_times(make_pdf, make_png, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)
    png_path = make_png()

    exit_code = main(
        ["image", "--input", input_pdf.name, "--output", "output.pdf", "--image", png_path.name]
        + ["--random", "--count", "3"]
    )

    assert exit_code == EXIT_SUCCESS
    page = PdfReader(str(tmp_path / "output.pdf")).pages[0]
    assert page.get_contents().get_data().count(b" Do") == 3


@pytest.mark.parametrize("seed", ["1", "2", "3"])
def test_cli_random_long_text_never_crosses_the_page_margin(make_pdf, tmp_path, monkeypatch, seed):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)
    long_text = "Ana Souza <ana@example.com> · f0fa82d237ec42dca8527295af99ee93"
    font_size, margin = 9.0, 36.0

    exit_code = main(
        ["text", "--input", input_pdf.name, "--output", "output.pdf", "--text", long_text]
        + ["--random", "--seed", seed, "--count", "20", "--font-size", str(font_size)]
    )

    assert exit_code == EXIT_SUCCESS
    text_width = stringWidth(long_text, "Helvetica", font_size)
    left_edges = []

    def visitor(text, cm, tm, _font_dict, _font_size):
        if text.startswith("Ana Souza"):
            left_edges.append(cm[0] * tm[4] + cm[4])

    PdfReader(str(tmp_path / "output.pdf")).pages[0].extract_text(visitor_text=visitor)
    assert len(left_edges) == 20
    for left in left_edges:
        assert left >= margin - 0.01
        assert left + text_width <= 612.0 - margin + 0.01


def test_cli_random_text_wider_than_page_is_rejected(make_pdf, tmp_path, monkeypatch, capsys):
    exit_code = _run_text(
        tmp_path, monkeypatch, make_pdf, "--random", "--font-size", "200", output="output.pdf"
    )

    assert exit_code == EXIT_USAGE_ERROR
    assert "não cabe" in capsys.readouterr().err
