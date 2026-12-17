import csv
import os
import stat
import sys

import pytest
from pypdf import PdfReader

from pdfstamp.cli import main
from pdfstamp.errors import EXIT_EXECUTION_ERROR, EXIT_SUCCESS, EXIT_USAGE_ERROR

_CONFIG = (
    "stamps:\n"
    "  - type: text\n"
    '    text: "{gerente} <{e_mail}>"\n'
    "    font_size: 8\n"
    "    count: 3\n"
    "    position: {mode: random}\n"
)


@pytest.fixture
def batch_workspace(make_pdf, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    make_pdf("aula.pdf", page_count=2)
    (tmp_path / "estampas.yaml").write_text(_CONFIG, encoding="utf-8")
    (tmp_path / "lista.csv").write_text(
        "AREA;GERENTE;E-mail\nSeguranca;Ana Souza;ana@x.com\nTI;José Ñandú;jose@x.com\n",
        encoding="utf-8",
    )
    return tmp_path


def _run_batch(*extra_args):
    return main(
        [
            "batch",
            "--input",
            "aula.pdf",
            "--recipients",
            "lista.csv",
            "--config",
            "estampas.yaml",
            "--output-dir",
            "saida",
            *extra_args,
        ]
    )


def _pdfs(directory):
    return sorted(path.name for path in directory.glob("*.pdf")) if directory.exists() else []


def test_batch_generates_personalized_copies_and_prints_their_paths(batch_workspace, capsys):
    exit_code = _run_batch("--filename", "{row}_{gerente}.pdf")

    assert exit_code == EXIT_SUCCESS
    output_dir = batch_workspace / "saida"
    assert _pdfs(output_dir) == ["1_Ana_Souza.pdf", "2_Jose_Nandu.pdf"]
    printed = capsys.readouterr().out.splitlines()
    assert printed == [str(output_dir / "1_Ana_Souza.pdf"), str(output_dir / "2_Jose_Nandu.pdf")]
    reader = PdfReader(str(output_dir / "2_Jose_Nandu.pdf"))
    for page in reader.pages:
        assert page.extract_text().count("José Ñandú <jose@x.com>") == 3


def test_batch_traces_every_copy_with_distinct_doc_ids(batch_workspace):
    _run_batch()

    rows = list(csv.DictReader((batch_workspace / "saida" / "manifest.csv").open(encoding="utf-8")))
    doc_ids = [row["doc_id"] for row in rows]
    assert len(set(doc_ids)) == 2
    for row in rows:
        reader = PdfReader(str(batch_workspace / "saida" / row["output_file"]))
        assert reader.metadata["/PdfStampDocID"] == row["doc_id"]
        assert row["gerente"] in reader.pages[0].extract_text()


def test_batch_applies_classification_metadata_and_variables(batch_workspace):
    exit_code = _run_batch(
        "--classification",
        "tlp-red",
        "--metadata",
        "Destinatario={e_mail}",
        "--var",
        "turma=2026A",
        "--metadata",
        "Turma={turma}",
    )

    assert exit_code == EXIT_SUCCESS
    reader = PdfReader(str(batch_workspace / "saida" / f"1_{_first_doc_id(batch_workspace)}"))
    assert reader.metadata["/Classification"] == "TLP:RED"
    assert reader.metadata["/Destinatario"] == "ana@x.com"
    assert reader.metadata["/Turma"] == "2026A"
    assert "TLP:RED" in reader.pages[1].extract_text()


def _first_doc_id(workspace):
    rows = csv.DictReader((workspace / "saida" / "manifest.csv").open(encoding="utf-8"))
    return next(rows)["doc_id"] + ".pdf"


@pytest.mark.skipif(sys.platform not in ("linux", "darwin"), reason="permissões POSIX")
def test_batch_creates_private_directory_and_files(batch_workspace):
    _run_batch()

    output_dir = batch_workspace / "saida"
    assert stat.S_IMODE(os.stat(output_dir).st_mode) == 0o700
    for path in output_dir.iterdir():
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


@pytest.mark.parametrize("delimiter", ["semicolon", "auto"])
def test_batch_accepts_explicit_and_detected_delimiter(batch_workspace, delimiter):
    assert _run_batch("--delimiter", delimiter) == EXIT_SUCCESS


def test_batch_with_wrong_explicit_delimiter_fails_on_unknown_variable(batch_workspace):
    exit_code = _run_batch("--delimiter", "comma")

    assert exit_code == EXIT_USAGE_ERROR
    assert _pdfs(batch_workspace / "saida") == []


@pytest.mark.parametrize(
    "csv_text",
    [
        "AREA;GERENTE;E-mail\nSeg;Ana;a@x.com\nTI;Bruno\n",
        "AREA;GERENTE;E-mail\nSeg;Ana;a@x.com\nTI;Br\x01uno;b@x.com\n",
        "AREA;GERENTE;DOC_ID\nSeg;Ana;a\n",
        "AREA;GERENTE;E-mail\n",
    ],
)
def test_batch_rejects_invalid_csv_without_writing_any_pdf(batch_workspace, csv_text):
    (batch_workspace / "lista.csv").write_text(csv_text, encoding="utf-8")

    exit_code = _run_batch()

    assert exit_code == EXIT_USAGE_ERROR
    assert _pdfs(batch_workspace / "saida") == []


def test_batch_rejects_row_that_empties_the_text_before_writing(batch_workspace):
    (batch_workspace / "estampas.yaml").write_text(
        'stamps:\n  - type: text\n    text: "{gerente}"\n', encoding="utf-8"
    )
    (batch_workspace / "lista.csv").write_text(
        "AREA;GERENTE;E-mail\nSeg;Ana;a@x.com\nTI;;b@x.com\n", encoding="utf-8"
    )

    exit_code = _run_batch()

    assert exit_code == EXIT_USAGE_ERROR
    assert _pdfs(batch_workspace / "saida") == []


@pytest.mark.parametrize("filename", ["../{row}.pdf", "{row}.txt", "copia.pdf", "{cpf}_{row}.pdf"])
def test_batch_rejects_unsafe_or_ambiguous_filenames(batch_workspace, filename):
    exit_code = _run_batch("--filename", filename)

    assert exit_code == EXIT_USAGE_ERROR
    assert _pdfs(batch_workspace / "saida") == []


def test_batch_rejects_output_dir_outside_working_directory(batch_workspace):
    exit_code = main(
        ["batch", "--input", "aula.pdf", "--recipients", "lista.csv", "--config", "estampas.yaml"]
        + ["--output-dir", "../fora"]
    )

    assert exit_code == EXIT_EXECUTION_ERROR
    assert not (batch_workspace.parent / "fora").exists()


def test_batch_rejects_manifest_outside_working_directory(batch_workspace):
    exit_code = _run_batch("--manifest", "../manifesto.csv")

    assert exit_code == EXIT_EXECUTION_ERROR


def test_batch_reports_missing_recipients_file(batch_workspace, capsys):
    exit_code = main(
        ["batch", "--input", "aula.pdf", "--recipients", "nao_existe.csv"]
        + ["--config", "estampas.yaml", "--output-dir", "saida"]
    )

    assert exit_code == EXIT_EXECUTION_ERROR
    assert "CSV de destinatários não encontrado" in capsys.readouterr().err


def test_batch_rejects_var_redefining_csv_column(batch_workspace):
    exit_code = _run_batch("--var", "gerente=Outro")

    assert exit_code == EXIT_USAGE_ERROR


def test_batch_does_not_log_recipient_data_even_in_debug(batch_workspace, capsys):
    exit_code = main(
        ["--log-level", "debug", "batch", "--input", "aula.pdf", "--recipients", "lista.csv"]
        + ["--config", "estampas.yaml", "--output-dir", "saida"]
    )

    assert exit_code == EXIT_SUCCESS
    stderr = capsys.readouterr().err
    assert "Ana Souza" not in stderr
    assert "ana@x.com" not in stderr


def test_batch_reports_output_dir_that_is_a_file_without_absolute_path(batch_workspace, capsys):
    (batch_workspace / "saida").write_text("arquivo", encoding="utf-8")

    exit_code = _run_batch()

    # caminho que aponta para um arquivo é erro de uso, não de execução
    assert exit_code == EXIT_USAGE_ERROR
    err = capsys.readouterr().err
    assert "Não é um diretório: saida" in err
    assert str(batch_workspace) not in err


def test_batch_refuses_manifest_over_recipients_csv(batch_workspace):
    original = (batch_workspace / "lista.csv").read_text(encoding="utf-8")

    exit_code = _run_batch("--manifest", "lista.csv")

    assert exit_code == EXIT_USAGE_ERROR
    assert (batch_workspace / "lista.csv").read_text(encoding="utf-8") == original


def test_batch_refuses_output_named_like_input_in_other_case(batch_workspace):
    original = (batch_workspace / "aula.pdf").read_bytes()

    exit_code = _run_batch("--output-dir", ".", "--filename", "AULA.pdf")

    assert exit_code == EXIT_USAGE_ERROR
    assert (batch_workspace / "aula.pdf").read_bytes() == original


def test_batch_publishes_nothing_when_anchor_does_not_fit_for_one_row(batch_workspace):
    (batch_workspace / "estampas.yaml").write_text(
        'stamps:\n  - type: text\n    text: "{gerente}"\n'
        "    position: {mode: anchor, anchor: top-right}\n",
        encoding="utf-8",
    )
    (batch_workspace / "lista.csv").write_text(
        "AREA;GERENTE;E-mail\nSeg;Ana;a@x.com\nTI;" + "W" * 200 + ";b@x.com\n", encoding="utf-8"
    )

    exit_code = _run_batch()

    assert exit_code == EXIT_USAGE_ERROR
    assert not (batch_workspace / "saida").exists()


def test_batch_rejects_recipient_outside_font_charset(batch_workspace, capsys):
    (batch_workspace / "lista.csv").write_text(
        "AREA;GERENTE;E-mail\nSeg;Łukasz Wałęsa;l@x.com\n", encoding="utf-8"
    )

    exit_code = _run_batch()

    assert exit_code == EXIT_USAGE_ERROR
    assert "Windows-1252" in capsys.readouterr().err
