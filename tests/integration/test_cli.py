import logging
import os

import pytest
from pypdf import PdfReader

import pdfstamp.cli as cli_module
from pdfstamp.cli import main
from pdfstamp.errors import EXIT_EXECUTION_ERROR, EXIT_INTERRUPTED, EXIT_SUCCESS, EXIT_USAGE_ERROR


def test_cli_text_command_stamps_pdf_and_prints_output_path(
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
            "CLI_TESTE",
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
    assert "CLI_TESTE" in reader.pages[0].extract_text()
    assert str(output_path) in capsys.readouterr().out


def test_cli_returns_usage_error_for_invalid_pages(make_pdf, tmp_path, monkeypatch, capsys):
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
            "--pages",
            "not-valid",
        ]
    )

    assert exit_code == EXIT_USAGE_ERROR
    assert "Erro" in capsys.readouterr().err


def test_cli_returns_execution_error_for_missing_input_file(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)

    exit_code = main(["text", "--input", "missing.pdf", "--output", "output.pdf", "--text", "X"])

    assert exit_code == EXIT_EXECUTION_ERROR
    assert "Erro" in capsys.readouterr().err


def test_cli_rejects_output_path_escaping_current_directory(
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
            "../escape.pdf",
            "--text",
            "X",
        ]
    )

    assert exit_code == EXIT_EXECUTION_ERROR
    assert not (tmp_path.parent / "escape.pdf").exists()


def test_cli_argparse_error_for_missing_required_flag_exits_2(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    with pytest.raises(SystemExit) as exc_info:
        main(["text", "--input", "in.pdf"])

    assert exc_info.value.code == 2


def test_cli_random_position_with_seed_is_reproducible(make_pdf, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)

    main(
        [
            "text",
            "--input",
            str(input_pdf.name),
            "--output",
            "out_a.pdf",
            "--text",
            "SEED_TEST",
            "--random",
            "--seed",
            "123",
        ]
    )
    main(
        [
            "text",
            "--input",
            str(input_pdf.name),
            "--output",
            "out_b.pdf",
            "--text",
            "SEED_TEST",
            "--random",
            "--seed",
            "123",
        ]
    )

    assert (tmp_path / "out_a.pdf").read_bytes() == (tmp_path / "out_b.pdf").read_bytes()


def test_cli_log_level_flag_takes_precedence_over_env(make_pdf, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PDFSTAMP_LOG_LEVEL", "critical")
    input_pdf = make_pdf(page_count=1)

    exit_code = main(
        [
            "--log-level",
            "debug",
            "text",
            "--input",
            str(input_pdf.name),
            "--output",
            "output.pdf",
            "--text",
            "X",
        ]
    )

    assert exit_code == EXIT_SUCCESS
    assert logging.getLogger("pdfstamp").level == logging.DEBUG


def test_cli_returns_usage_error_for_malformed_color(make_pdf, tmp_path, monkeypatch, capsys):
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
            "--color",
            "not,a,color",
        ]
    )

    assert exit_code == EXIT_USAGE_ERROR
    assert "Cor inválida" in capsys.readouterr().err


def test_cli_returns_usage_error_for_color_with_wrong_channel_count(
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
            "--color",
            "0.1,0.2",
        ]
    )

    assert exit_code == EXIT_USAGE_ERROR


def test_cli_translates_keyboard_interrupt_to_exit_code_130(make_pdf, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)

    def _raise_keyboard_interrupt(_args):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli_module, "_run_text_command", _raise_keyboard_interrupt)

    exit_code = main(
        ["text", "--input", str(input_pdf.name), "--output", "output.pdf", "--text", "X"]
    )

    assert exit_code == EXIT_INTERRUPTED


def test_cli_translates_unexpected_exception_to_exit_code_1(
    make_pdf, tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)

    def _raise_runtime_error(_args):
        raise RuntimeError("falha inesperada simulada")

    monkeypatch.setattr(cli_module, "_run_text_command", _raise_runtime_error)

    # anexa um handler ao logger do módulo para capturar os registros que saem
    # por cli.logger, não pelo logger raiz: configure_logging() só configura o
    # logger "pdfstamp" e a propagação para a raiz está desligada
    records: list[logging.LogRecord] = []

    class _Collector(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record)

    module_logger = logging.getLogger("pdfstamp.cli")
    handler = _Collector()
    previous_level = module_logger.level
    module_logger.addHandler(handler)
    module_logger.setLevel(logging.DEBUG)
    try:
        exit_code = main(
            ["text", "--input", str(input_pdf.name), "--output", "output.pdf", "--text", "X"]
        )
    finally:
        module_logger.removeHandler(handler)
        module_logger.setLevel(previous_level)

    assert exit_code == EXIT_EXECUTION_ERROR
    captured = capsys.readouterr()
    assert "Erro inesperado" in captured.err
    # a exceção inesperada é registrada com exc_info (o traceback vai para o
    # arquivo de log), e nunca despejada nua pelo excepthook do Python: o único
    # bloco "Traceback ..." em stderr é o do registro de log capturado pela
    # suíte, exatamente uma vez; a pilha termina tratada dentro do logging
    assert any(record.exc_info is not None for record in records)
    assert captured.err.count("Traceback (most recent call last)") == 1
    assert "RuntimeError: falha inesperada simulada" in captured.err


@pytest.mark.skipif(os.geteuid() == 0, reason="não é possível testar aviso de root sem ser root")
def test_cli_does_not_warn_about_root_for_normal_user(make_pdf, tmp_path, monkeypatch, caplog):
    monkeypatch.chdir(tmp_path)
    input_pdf = make_pdf(page_count=1)

    with caplog.at_level("WARNING"):
        main(["text", "--input", str(input_pdf.name), "--output", "output.pdf", "--text", "X"])

    assert not any("root" in record.message for record in caplog.records)
