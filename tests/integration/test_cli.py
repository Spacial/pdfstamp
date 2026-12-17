import logging
import os

import pytest
from pypdf import PasswordType, PdfReader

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


# ─── T12: PDFs protegidos por senha ──────────────────────────────────────────


_TEST_USER_PASSWORD = "s3nh4-f0rte"


def _encrypt_pdf(make_pdf, tmp_path, *, user_password=_TEST_USER_PASSWORD):
    """Cria um PDF de uma página protegido por senha de usuário."""
    from pypdf import PdfWriter

    source = make_pdf(page_count=1)
    writer = PdfWriter()
    writer.append(str(source))
    writer.encrypt(user_password=user_password)
    protected = tmp_path / "protegido.pdf"
    with protected.open("wb") as fh:
        writer.write(fh)
    return protected, user_password


def _run_protected_text(make_pdf, tmp_path, monkeypatch, capsys, *extra):
    monkeypatch.chdir(tmp_path)
    protected, _ = _encrypt_pdf(make_pdf, tmp_path)
    exit_code = main(
        [
            "text",
            "--input",
            protected.name,
            "--output",
            "output.pdf",
            "--text",
            "CARIMBO",
            "--x",
            "100",
            "--y",
            "100",
            *extra,
        ]
    )
    return exit_code, capsys.readouterr()


def test_cli_text_on_protected_pdf_without_password_exits_2(
    make_pdf, tmp_path, monkeypatch, capsys
):
    exit_code, captured = _run_protected_text(make_pdf, tmp_path, monkeypatch, capsys)

    assert exit_code == EXIT_USAGE_ERROR
    assert "protegido por senha" in captured.err
    assert "Use --password" in captured.err
    assert not (tmp_path / "output.pdf").exists()


def test_cli_text_on_protected_pdf_wrong_password_exits_2(make_pdf, tmp_path, monkeypatch, capsys):
    exit_code, captured = _run_protected_text(
        make_pdf, tmp_path, monkeypatch, capsys, "--password", "senha-errada"
    )

    # mensagem própria de senha incorreta, sem ecoar a senha (D15)
    assert exit_code == EXIT_USAGE_ERROR
    assert "não abre o PDF" in captured.err
    assert "senha-errada" not in captured.err
    assert not (tmp_path / "output.pdf").exists()


def test_cli_password_never_appears_in_output(make_pdf, tmp_path, monkeypatch, capsys):
    sentinel = "SENHA-JAMAIS-ECHOADA-9911"
    _, captured = _run_protected_text(
        make_pdf, tmp_path, monkeypatch, capsys, "--password", sentinel
    )

    assert sentinel not in captured.err
    assert sentinel not in captured.out


def test_cli_text_on_protected_pdf_with_password_succeeds(make_pdf, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    protected, password = _encrypt_pdf(make_pdf, tmp_path)

    exit_code = main(
        [
            "text",
            "--input",
            protected.name,
            "--output",
            "output.pdf",
            "--text",
            "CARIMBO",
            "--x",
            "100",
            "--y",
            "100",
            "--password",
            password,
        ]
    )

    assert exit_code == EXIT_SUCCESS
    reader = PdfReader(str(tmp_path / "output.pdf"))
    assert not reader.is_encrypted  # saída re-salva sem criptografia
    assert "CARIMBO" in reader.pages[0].extract_text()


def test_cli_password_env_scheme_resolves_without_leaking(make_pdf, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    protected, password = _encrypt_pdf(make_pdf, tmp_path)
    monkeypatch.setenv("PDFSTAMP_TEST_PW", password)

    exit_code = main(
        [
            "text",
            "--input",
            protected.name,
            "--output",
            "output.pdf",
            "--text",
            "CARIMBO",
            "--x",
            "100",
            "--y",
            "100",
            "--password",
            "env:PDFSTAMP_TEST_PW",
        ]
    )

    assert exit_code == EXIT_SUCCESS
    captured = capsys.readouterr()
    assert password not in captured.out
    assert password not in captured.err
    assert PdfReader(str(tmp_path / "output.pdf")).pages[0].extract_text()


def test_cli_text_on_missing_file_is_execution_error_not_password(make_pdf, tmp_path, capsys):
    # regressão obrigatória (D15): arquivo inexistente ≠ "protegido por senha"
    exit_code = main(
        [
            "text",
            "--input",
            "nao-existe.pdf",
            "--output",
            "output.pdf",
            "--text",
            "X",
            "--password",
            "qualquer",
        ]
    )

    assert exit_code == EXIT_EXECUTION_ERROR
    assert "protegido por senha" not in capsys.readouterr().err


# ─── T13: saída protegida por senha ──────────────────────────────────────────


def _protect_text(make_pdf, tmp_path, monkeypatch, *extra):
    monkeypatch.chdir(tmp_path)
    source = make_pdf(page_count=1)
    exit_code = main(
        [
            "text",
            "--input",
            source.name,
            "--output",
            "output.pdf",
            "--text",
            "CARIMBO",
            "--x",
            "100",
            "--y",
            "100",
            *extra,
        ]
    )
    return exit_code


def test_cli_protect_generates_passwords_and_opens_with_them(
    make_pdf, tmp_path, monkeypatch, capsys
):
    monkeypatch.chdir(tmp_path)
    source = make_pdf(page_count=1)

    exit_code = main(
        [
            "text",
            "--input",
            source.name,
            "--output",
            "output.pdf",
            "--text",
            "CARIMBO",
            "--x",
            "100",
            "--y",
            "100",
            "--protect",
        ]
    )
    captured = capsys.readouterr()
    assert exit_code == EXIT_SUCCESS

    # o relatório traz as duas senhas geradas
    assert "senha de abertura" in captured.out
    user = _report_value(captured.out, "user")
    owner = _report_value(captured.out, "owner")
    assert user and owner and user != owner

    reader = PdfReader(str(tmp_path / "output.pdf"))
    assert reader.is_encrypted
    assert reader.decrypt(user) != 0
    assert reader.pages[0].extract_text() is not None


def _report_value(output: str, kind: str) -> str:
    """Lê a coluna de senha da tabela impressa no stdout (colunas fixas).

    As colunas são de largura fixa; a de abertura pode vir vazia (senha dada
    em flag, não sorteada), então é preciso localizar a coluna de admin pela
    posição, não por ``split()``.
    """
    for line in output.splitlines():
        if line.startswith("  ") and "documento" not in line and line.strip():
            user = line[50:74].strip()
            owner = line[74:].strip()
            if kind == "user":
                return user
            return owner if owner not in ("", "-") else ""
    return ""


def test_cli_protect_explicit_passwords_from_env(make_pdf, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PDFSTAMP_TEST_USER", "senha-de-teste")
    source = make_pdf(page_count=1)

    exit_code = main(
        [
            "text",
            "--input",
            source.name,
            "--output",
            "output.pdf",
            "--text",
            "X",
            "--x",
            "100",
            "--y",
            "100",
            "--protect-password",
            "env:PDFSTAMP_TEST_USER",
        ]
    )
    captured = capsys.readouterr()
    assert exit_code == EXIT_SUCCESS
    # D15/D16: o valor nunca aparece no stdout nem no stderr
    assert "senha-de-teste" not in captured.out
    assert "senha-de-teste" not in captured.err

    reader = PdfReader(str(tmp_path / "output.pdf"))
    assert reader.is_encrypted
    assert reader.decrypt("senha-de-teste") == PasswordType.USER_PASSWORD
    # D16: a tabela não ecoa a senha da flag; o CSV de entrega é o canal completo
    assert not _report_value(captured.out, "user")
    # o dono vem gerado (a flag só deu a de abertura): troca de senha via T12
    generated_owner = _report_value(captured.out, "owner")
    assert generated_owner
    assert reader.decrypt(generated_owner) == PasswordType.OWNER_PASSWORD


def test_cli_no_owner_password_leaves_owner_empty(make_pdf, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    source = make_pdf(page_count=1)

    exit_code = main(
        [
            "text",
            "--input",
            source.name,
            "--output",
            "output.pdf",
            "--text",
            "X",
            "--x",
            "100",
            "--y",
            "100",
            "--protect",
            "--no-owner-password",
        ]
    )
    captured = capsys.readouterr()
    assert exit_code == EXIT_SUCCESS

    user = _report_value(captured.out, "user")
    owner = _report_value(captured.out, "owner")
    assert user and not owner

    reader = PdfReader(str(tmp_path / "output.pdf"))
    assert reader.is_encrypted
    # sem senha de dono: abrir com a de usuário já dá acesso pleno
    assert reader.decrypt(user) == PasswordType.OWNER_PASSWORD


def test_cli_protect_uses_yaml_config_pools(make_pdf, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "senhas.yaml").write_text(
        "passwords:\n"
        "  user:\n"
        "    - senha-fixa-um\n"
        "    - senha-fixa-dois\n"
        "defaults:\n"
        "  owner: false\n",
        encoding="utf-8",
    )
    source = make_pdf(page_count=1)

    exit_code = main(
        [
            "text",
            "--input",
            source.name,
            "--output",
            "output.pdf",
            "--text",
            "X",
            "--x",
            "100",
            "--y",
            "100",
            "--protect",
            "--password-config",
            "senhas.yaml",
        ]
    )
    captured = capsys.readouterr()
    assert exit_code == EXIT_SUCCESS
    assert "senha-fixa-um" in captured.out

    reader = PdfReader(str(tmp_path / "output.pdf"))
    assert reader.decrypt("senha-fixa-um") != 0


def test_cli_protect_config_pool_is_per_invocation(make_pdf, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "senhas.yaml").write_text(
        "passwords:\n  user:\n    - unica-senha-fixa\n", encoding="utf-8"
    )
    source = make_pdf(page_count=1)

    exit_code = main(
        [
            "text",
            "--input",
            source.name,
            "--output",
            "output.pdf",
            "--text",
            "X",
            "--x",
            "100",
            "--y",
            "100",
            "--protect",
            "--password-config",
            "senhas.yaml",
            "--owner-password",
            "senha-de-dono",
        ]
    )
    assert exit_code == EXIT_SUCCESS

    exit_code = main(
        [
            "text",
            "--input",
            source.name,
            "--output",
            "output2.pdf",
            "--text",
            "X",
            "--x",
            "100",
            "--y",
            "100",
            "--protect",
            "--password-config",
            "senhas.yaml",
        ]
    )
    captured = capsys.readouterr()
    assert exit_code == EXIT_SUCCESS
    # o gerador é por execução do comando: cada chamada usa o primeiro item do pool
    assert "unica-senha-fixa" in captured.out
    reader = PdfReader(str(tmp_path / "output2.pdf"))
    assert reader.decrypt("unica-senha-fixa") != PasswordType.NOT_DECRYPTED


def test_cli_password_list_file_written(make_pdf, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    source = make_pdf(page_count=1)

    exit_code = main(
        [
            "text",
            "--input",
            source.name,
            "--output",
            "output.pdf",
            "--text",
            "X",
            "--x",
            "100",
            "--y",
            "100",
            "--protect",
            "--password-list",
            "senhas.csv",
        ]
    )
    assert exit_code == EXIT_SUCCESS
    # o caminho do arquivo pode aparecer; os valores, só no conteúdo
    assert "senhas.csv" in capsys.readouterr().out

    csv_text = (tmp_path / "senhas.csv").read_text(encoding="utf-8-sig")
    lines = [line for line in csv_text.splitlines() if line]
    assert lines[0].startswith("file,doc_id,user_password,owner_password")
    user = lines[1].split(",")[2]
    owner = lines[1].split(",")[3]

    reader = PdfReader(str(tmp_path / "output.pdf"))
    assert reader.decrypt(user) != 0
    assert reader.decrypt(owner) != 0


def test_cli_open_js_embeds_open_action(make_pdf, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    source = make_pdf(page_count=1)

    exit_code = main(
        [
            "text",
            "--input",
            source.name,
            "--output",
            "output.pdf",
            "--text",
            "X",
            "--x",
            "100",
            "--y",
            "100",
            "--open-js",
            "coletor.example.com",
        ]
    )
    assert exit_code == EXIT_SUCCESS
    # o domínio é dado de coleção: não vai para o stdout
    assert "coletor.example.com" not in capsys.readouterr().out

    reader = PdfReader(str(tmp_path / "output.pdf"))
    action = reader.trailer["/Root"]["/OpenAction"].get_object()
    assert action["/S"] == "/JavaScript"
    assert 'app.openDataObject("https://coletor.example.com/")' in action["/JS"]


def test_cli_open_js_with_doc_id_subdomain(make_pdf, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    source = make_pdf(page_count=1)

    exit_code = main(
        [
            "text",
            "--input",
            source.name,
            "--output",
            "output.pdf",
            "--text",
            "X",
            "--x",
            "100",
            "--y",
            "100",
            "--doc-id",
            "abc123",
            "--open-js",
            "doc-{doc_id}.coletor.example.com",
        ]
    )
    assert exit_code == EXIT_SUCCESS

    reader = PdfReader(str(tmp_path / "output.pdf"))
    action = reader.trailer["/Root"]["/OpenAction"].get_object()
    assert 'app.openDataObject("https://doc-abc123.coletor.example.com/")' in action["/JS"]


def test_cli_open_js_rejects_injection_with_usage_error(make_pdf, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    source = make_pdf(page_count=1)

    exit_code = main(
        [
            "text",
            "--input",
            source.name,
            "--output",
            "output.pdf",
            "--text",
            "X",
            "--x",
            "100",
            "--y",
            "100",
            "--open-js",
            'a.com/");app.alert("pwn',
        ]
    )
    assert exit_code == EXIT_USAGE_ERROR
    captured = capsys.readouterr()
    assert "open-js" in captured.err
    # a mensagem de erro não ecoa o valor recebido
    assert "app.alert" not in captured.err
    assert not (tmp_path / "output.pdf").exists()


def test_cli_open_js_requires_a_domain(make_pdf, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    source = make_pdf(page_count=1)

    exit_code = main(
        [
            "text",
            "--input",
            source.name,
            "--output",
            "output.pdf",
            "--text",
            "X",
            "--x",
            "100",
            "--y",
            "100",
            "--open-js",
            "",
        ]
    )
    assert exit_code == EXIT_USAGE_ERROR
