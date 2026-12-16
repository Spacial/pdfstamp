from pypdf import PdfReader

from pdfstamp.cli import main
from pdfstamp.errors import EXIT_EXECUTION_ERROR, EXIT_SUCCESS


def test_cli_image_command_stamps_pdf_and_prints_output_path(
    make_pdf, make_png, tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)
    png_path = make_png()

    exit_code = main(
        [
            "image",
            "--input",
            str(input_pdf.name),
            "--output",
            "output.pdf",
            "--image",
            str(png_path.name),
            "--x",
            "100",
            "--y",
            "100",
        ]
    )

    assert exit_code == EXIT_SUCCESS
    output_path = tmp_path / "output.pdf"
    assert output_path.exists()
    reader = PdfReader(str(output_path))
    assert "/XObject" in reader.pages[0]["/Resources"]
    assert str(output_path) in capsys.readouterr().out


def test_cli_image_command_works_with_svg(make_pdf, make_svg, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)
    svg_path = make_svg()

    exit_code = main(
        [
            "image",
            "--input",
            str(input_pdf.name),
            "--output",
            "output.pdf",
            "--image",
            str(svg_path.name),
        ]
    )

    assert exit_code == EXIT_SUCCESS
    assert (tmp_path / "output.pdf").exists()


def test_cli_image_command_rejects_malicious_svg(
    make_pdf, make_malicious_svg, tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)
    evil_svg = make_malicious_svg()

    exit_code = main(
        [
            "image",
            "--input",
            str(input_pdf.name),
            "--output",
            "output.pdf",
            "--image",
            str(evil_svg.name),
        ]
    )

    assert exit_code == EXIT_EXECUTION_ERROR
    assert not (tmp_path / "output.pdf").exists()
    assert "Erro" in capsys.readouterr().err


def test_cli_image_command_returns_execution_error_for_missing_image_file(
    make_pdf, tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)

    exit_code = main(
        [
            "image",
            "--input",
            str(input_pdf.name),
            "--output",
            "output.pdf",
            "--image",
            "missing.png",
        ]
    )

    assert exit_code == EXIT_EXECUTION_ERROR
    assert "Erro" in capsys.readouterr().err


def test_cli_image_command_supports_explicit_width_and_height(
    make_pdf, make_png, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)
    png_path = make_png()

    exit_code = main(
        [
            "image",
            "--input",
            str(input_pdf.name),
            "--output",
            "output.pdf",
            "--image",
            str(png_path.name),
            "--width",
            "200",
            "--height",
            "100",
            "--opacity",
            "0.3",
            "--rotation",
            "15",
        ]
    )

    assert exit_code == EXIT_SUCCESS
