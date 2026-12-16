from pypdf import PdfReader

from pdfstamp.cli import main
from pdfstamp.errors import EXIT_SUCCESS, EXIT_USAGE_ERROR


def _run_text(tmp_path, monkeypatch, make_pdf, *extra_args):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)
    return main(["text", "--input", input_pdf.name, "--output", "output.pdf", *extra_args])


def _output(tmp_path):
    return PdfReader(str(tmp_path / "output.pdf"))


def test_cli_trace_writes_trace_metadata(make_pdf, tmp_path, monkeypatch):
    exit_code = _run_text(tmp_path, monkeypatch, make_pdf, "--text", "X", "--trace")

    assert exit_code == EXIT_SUCCESS
    metadata = _output(tmp_path).metadata
    assert len(metadata["/PdfStampDocID"]) == 32
    assert metadata["/PdfStampCreatedAt"].endswith("Z")
    assert len(metadata["/PdfStampSourceSHA256"]) == 64
    assert metadata["/PdfStampVersion"]


def test_cli_without_trace_writes_no_trace_metadata(make_pdf, tmp_path, monkeypatch):
    exit_code = _run_text(tmp_path, monkeypatch, make_pdf, "--text", "X")

    assert exit_code == EXIT_SUCCESS
    metadata = _output(tmp_path).metadata or {}
    assert "/PdfStampDocID" not in metadata


def test_cli_doc_id_is_used_in_text_and_trace_metadata(make_pdf, tmp_path, monkeypatch):
    exit_code = _run_text(
        tmp_path, monkeypatch, make_pdf, "--text", "ID {doc_id}", "--doc-id", "COPIA-42", "--trace"
    )

    assert exit_code == EXIT_SUCCESS
    reader = _output(tmp_path)
    assert "ID COPIA-42" in reader.pages[0].extract_text()
    assert reader.metadata["/PdfStampDocID"] == "COPIA-42"


def test_cli_rejects_invalid_doc_id(make_pdf, tmp_path, monkeypatch):
    exit_code = _run_text(tmp_path, monkeypatch, make_pdf, "--text", "X", "--doc-id", "../x")

    assert exit_code == EXIT_USAGE_ERROR
    assert not (tmp_path / "output.pdf").exists()


def test_cli_rejects_metadata_colliding_with_trace(make_pdf, tmp_path, monkeypatch):
    exit_code = _run_text(
        tmp_path, monkeypatch, make_pdf, "--text", "X", "--trace", "--metadata", "PdfStampDocID=x"
    )

    assert exit_code == EXIT_USAGE_ERROR
    assert not (tmp_path / "output.pdf").exists()


def test_cli_rejects_var_with_reserved_doc_id_name(make_pdf, tmp_path, monkeypatch):
    exit_code = _run_text(tmp_path, monkeypatch, make_pdf, "--text", "X", "--var", "doc_id=x")

    assert exit_code == EXIT_USAGE_ERROR


def test_cli_image_and_combine_accept_trace(make_pdf, make_png, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)
    png_path = make_png()
    (tmp_path / "stamps.yaml").write_text(
        'stamps:\n  - type: text\n    text: "{doc_id}"\n', encoding="utf-8"
    )

    image_exit = main(
        ["image", "--input", input_pdf.name, "--output", "img.pdf", "--image", png_path.name]
        + ["--trace", "--doc-id", "IMG1"]
    )
    combine_exit = main(
        ["combine", "--input", input_pdf.name, "--output", "comb.pdf", "--config", "stamps.yaml"]
        + ["--trace", "--doc-id", "COMB1"]
    )

    assert (image_exit, combine_exit) == (EXIT_SUCCESS, EXIT_SUCCESS)
    assert PdfReader(str(tmp_path / "img.pdf")).metadata["/PdfStampDocID"] == "IMG1"
    combined = PdfReader(str(tmp_path / "comb.pdf"))
    assert combined.metadata["/PdfStampDocID"] == "COMB1"
    assert "COMB1" in combined.pages[0].extract_text()
