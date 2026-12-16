from pypdf import PdfReader

from pdfstamp.cli import main
from pdfstamp.errors import EXIT_SUCCESS, EXIT_USAGE_ERROR


def test_cli_text_command_applies_metadata(make_pdf, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)

    exit_code = main(
        [
            "text",
            "--input",
            str(input_pdf.name),
            "--output",
            "output.pdf",
            "--text",
            "X",
            "--metadata",
            "AuditID=abc123",
            "--metadata",
            "StampedBy=spacial",
        ]
    )

    assert exit_code == EXIT_SUCCESS
    reader = PdfReader(str(tmp_path / "output.pdf"))
    assert reader.metadata["/AuditID"] == "abc123"
    assert reader.metadata["/StampedBy"] == "spacial"


def test_cli_image_command_applies_metadata(make_pdf, make_png, tmp_path, monkeypatch):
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
            "--metadata",
            "AuditID=xyz789",
        ]
    )

    assert exit_code == EXIT_SUCCESS
    reader = PdfReader(str(tmp_path / "output.pdf"))
    assert reader.metadata["/AuditID"] == "xyz789"


def test_cli_combine_command_applies_metadata(make_pdf, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)
    config_path = tmp_path / "stamps.yaml"
    config_path.write_text('stamps:\n  - type: text\n    text: "X"\n', encoding="utf-8")

    exit_code = main(
        [
            "combine",
            "--input",
            str(input_pdf.name),
            "--output",
            "output.pdf",
            "--config",
            str(config_path.name),
            "--metadata",
            "AuditID=combine1",
        ]
    )

    assert exit_code == EXIT_SUCCESS
    reader = PdfReader(str(tmp_path / "output.pdf"))
    assert reader.metadata["/AuditID"] == "combine1"


def test_cli_text_command_without_metadata_flag_leaves_metadata_untouched(
    make_pdf, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)

    exit_code = main(
        ["text", "--input", str(input_pdf.name), "--output", "output.pdf", "--text", "X"]
    )

    assert exit_code == EXIT_SUCCESS
    reader = PdfReader(str(tmp_path / "output.pdf"))
    assert "/AuditID" not in reader.metadata


def test_cli_text_command_returns_usage_error_for_invalid_metadata_key(
    make_pdf, tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)

    exit_code = main(
        [
            "text",
            "--input",
            str(input_pdf.name),
            "--output",
            "output.pdf",
            "--text",
            "X",
            "--metadata",
            "invalid key=value",
        ]
    )

    assert exit_code == EXIT_USAGE_ERROR
    assert "Erro" in capsys.readouterr().err
    assert not (tmp_path / "output.pdf").exists()


def test_cli_text_command_returns_usage_error_for_duplicate_metadata_key(
    make_pdf, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)

    exit_code = main(
        [
            "text",
            "--input",
            str(input_pdf.name),
            "--output",
            "output.pdf",
            "--text",
            "X",
            "--metadata",
            "A=1",
            "--metadata",
            "A=2",
        ]
    )

    assert exit_code == EXIT_USAGE_ERROR
