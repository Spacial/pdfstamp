from pypdf import PdfReader

from pdfstamp.cli import main
from pdfstamp.errors import EXIT_SUCCESS, EXIT_USAGE_ERROR


def _run_text(tmp_path, monkeypatch, make_pdf, *extra_args, page_count=1):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=page_count)
    return main(["text", "--input", input_pdf.name, "--output", "output.pdf", *extra_args])


def test_cli_text_substitutes_user_variables(make_pdf, tmp_path, monkeypatch):
    exit_code = _run_text(
        tmp_path,
        monkeypatch,
        make_pdf,
        "--text",
        "Licenciado para {nome} <{email}>",
        "--var",
        "nome=Ana",
        "--var",
        "email=ana@example.com",
    )

    assert exit_code == EXIT_SUCCESS
    text = PdfReader(str(tmp_path / "output.pdf")).pages[0].extract_text()
    assert "Licenciado para Ana <ana@example.com>" in text


def test_cli_text_renders_page_variables_per_page(make_pdf, tmp_path, monkeypatch):
    exit_code = _run_text(
        tmp_path, monkeypatch, make_pdf, "--text", "PAG {page}/{page_count}", page_count=3
    )

    assert exit_code == EXIT_SUCCESS
    reader = PdfReader(str(tmp_path / "output.pdf"))
    for number, page in enumerate(reader.pages, start=1):
        assert f"PAG {number}/3" in page.extract_text()


def test_cli_text_keeps_literal_braces_when_doubled(make_pdf, tmp_path, monkeypatch):
    exit_code = _run_text(tmp_path, monkeypatch, make_pdf, "--text", "{{RASCUNHO}}")

    assert exit_code == EXIT_SUCCESS
    text = PdfReader(str(tmp_path / "output.pdf")).pages[0].extract_text()
    assert "{RASCUNHO}" in text


def test_cli_text_rejects_unknown_variable_without_writing_output(
    make_pdf, tmp_path, monkeypatch, capsys
):
    exit_code = _run_text(tmp_path, monkeypatch, make_pdf, "--text", "Olá {nome}")

    assert exit_code == EXIT_USAGE_ERROR
    assert not (tmp_path / "output.pdf").exists()
    assert "{nome}" in capsys.readouterr().err


def test_cli_text_rejects_text_that_renders_empty(make_pdf, tmp_path, monkeypatch):
    exit_code = _run_text(tmp_path, monkeypatch, make_pdf, "--text", "{nome}", "--var", "nome=")

    assert exit_code == EXIT_USAGE_ERROR
    assert not (tmp_path / "output.pdf").exists()


def test_cli_rejects_reserved_variable_name(make_pdf, tmp_path, monkeypatch):
    exit_code = _run_text(tmp_path, monkeypatch, make_pdf, "--text", "X", "--var", "page=9")

    assert exit_code == EXIT_USAGE_ERROR


def test_cli_rejects_repeated_variable(make_pdf, tmp_path, monkeypatch):
    exit_code = _run_text(
        tmp_path, monkeypatch, make_pdf, "--text", "X", "--var", "a=1", "--var", "a=2"
    )

    assert exit_code == EXIT_USAGE_ERROR


def test_cli_metadata_values_accept_document_variables(make_pdf, tmp_path, monkeypatch):
    exit_code = _run_text(
        tmp_path,
        monkeypatch,
        make_pdf,
        "--text",
        "X",
        "--var",
        "email=ana@example.com",
        "--metadata",
        "Recipient={email}",
    )

    assert exit_code == EXIT_SUCCESS
    reader = PdfReader(str(tmp_path / "output.pdf"))
    assert reader.metadata["/Recipient"] == "ana@example.com"


def test_cli_metadata_values_reject_page_variables(make_pdf, tmp_path, monkeypatch):
    exit_code = _run_text(
        tmp_path, monkeypatch, make_pdf, "--text", "X", "--metadata", "Pagina={page}"
    )

    assert exit_code == EXIT_USAGE_ERROR
    assert not (tmp_path / "output.pdf").exists()


def test_cli_image_accepts_variables_in_metadata(make_pdf, make_png, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)
    png_path = make_png()

    exit_code = main(
        [
            "image",
            "--input",
            input_pdf.name,
            "--output",
            "output.pdf",
            "--image",
            png_path.name,
            "--var",
            "lote=L7",
            "--metadata",
            "Lote={lote}",
        ]
    )

    assert exit_code == EXIT_SUCCESS
    assert PdfReader(str(tmp_path / "output.pdf")).metadata["/Lote"] == "L7"


def test_cli_combine_substitutes_variables_in_config_texts(make_pdf, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)
    (tmp_path / "stamps.yaml").write_text(
        'stamps:\n  - type: text\n    text: "Para {nome}"\n', encoding="utf-8"
    )

    exit_code = main(
        [
            "combine",
            "--input",
            input_pdf.name,
            "--output",
            "output.pdf",
            "--config",
            "stamps.yaml",
            "--var",
            "nome=Bruno",
        ]
    )

    assert exit_code == EXIT_SUCCESS
    text = PdfReader(str(tmp_path / "output.pdf")).pages[0].extract_text()
    assert "Para Bruno" in text
