import csv
import hashlib
import itertools
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pypdf import PdfReader

import pdfstamp.core.batch as batch_module
from pdfstamp.core.batch import (
    MAX_RECIPIENT_COLUMNS,
    MAX_RECIPIENT_ROWS,
    MAX_RECIPIENTS_FILE_SIZE_BYTES,
    BatchJob,
    RecipientTable,
    detect_delimiter,
    load_recipients,
    neutralize_formula,
    normalize_column_name,
    parse_recipients,
    plan_batch,
    render_filename,
    run_batch,
    slugify,
    validate_filename_template,
)
from pdfstamp.core.job import JobEnvironment
from pdfstamp.core.models import (
    FixedPosition,
    ImageStampSpec,
    ResolvedImageStamp,
    ResolvedTextStamp,
    TextStampSpec,
)
from pdfstamp.core.presets import Classification
from pdfstamp.errors import ExecutionError, UsageError

_MOMENT = datetime(2026, 5, 6, 7, 8, 9, tzinfo=UTC)


def _environment():
    counter = itertools.count(1)
    return JobEnvironment(clock=lambda: _MOMENT, new_doc_id=lambda: f"id{next(counter)}")


def _text(text):
    return ResolvedTextStamp(spec=TextStampSpec(text=text, position=FixedPosition(x=100, y=100)))


def _table(*rows, columns=("nome", "email")):
    return RecipientTable(
        columns=columns, rows=tuple(dict(zip(columns, r, strict=True)) for r in rows)
    )


def _job(make_pdf, tmp_path, **overrides):
    fields = {
        "input_path": make_pdf(page_count=2),
        "recipients": _table(("Ana", "ana@x.com"), ("Bruno", "bruno@x.com")),
        "stamps": (_text("{nome} <{email}> {doc_id}"),),
        "output_dir": tmp_path / "saida",
    }
    fields.update(overrides)
    return BatchJob(**fields)


# --- normalize_column_name / detect_delimiter -------------------------------


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("GERENTE", "gerente"),
        ("E-mail", "e_mail"),
        (" Nome Completo ", "nome_completo"),
        ("Área", "area"),
        ("__x__", "x"),
        ("a--b  c", "a_b_c"),
    ],
)
def test_normalize_column_name_produces_variable_names(raw, expected):
    assert normalize_column_name(raw) == expected


@pytest.mark.parametrize("raw", ["", "---", "日本"])
def test_normalize_column_name_rejects_names_that_normalize_to_nothing(raw):
    with pytest.raises(UsageError, match="Cabeçalho de CSV inválido"):
        normalize_column_name(raw)


@pytest.mark.parametrize("raw", ["1coluna", "Doc ID", "PAGE"])
def test_normalize_column_name_rejects_invalid_or_reserved_results(raw):
    with pytest.raises(UsageError, match="Cabeçalho de CSV"):
        normalize_column_name(raw)


@pytest.mark.parametrize(
    "header,expected",
    [
        ("a,b,c", ","),
        ("a;b;c", ";"),
        ("a\tb\tc", "\t"),
        ("a", ","),
        ("a,b;c", ","),
        ('"x, y";z', ";"),
        ("A;B;C, D", ";"),
        ("E-mail;Nome, Sobrenome;Cargo\nana@x;Souza, Ana;Gerente\n", ";"),
        ("a,b\n1,2,3\n", ","),
        ("a;b,c\nx;y\n", ";"),
    ],
)
def test_detect_delimiter_picks_widest_consistent_candidate(header, expected):
    assert detect_delimiter(header) == expected


# --- parse_recipients ---------------------------------------------------------


@pytest.mark.parametrize(
    "text,delimiter",
    [
        ("Nome,E-mail\nAna,ana@x.com\n", "auto"),
        ("Nome;E-mail\nAna;ana@x.com\n", "auto"),
        ("Nome\tE-mail\nAna\tana@x.com\n", "auto"),
        ("Nome;E-mail\r\nAna;ana@x.com\r\n", "semicolon"),
        ("﻿Nome,E-mail\nAna,ana@x.com", "comma"),
        ("Nome\tE-mail\nAna\tana@x.com\n", "tab"),
    ],
)
def test_parse_recipients_reads_supported_formats(text, delimiter):
    table = parse_recipients(text, delimiter)

    assert table.columns == ("nome", "e_mail")
    assert table.rows == ({"nome": "Ana", "e_mail": "ana@x.com"},)


def test_parse_recipients_strips_values_skips_blank_lines_and_keeps_quoted_delimiters():
    text = 'nome,obs\n  Ana  ,"a, b"\n\nBruno,\n'

    table = parse_recipients(text)

    assert table.rows == ({"nome": "Ana", "obs": "a, b"}, {"nome": "Bruno", "obs": ""})


def test_parse_recipients_rejects_empty_file():
    with pytest.raises(UsageError, match="vazio"):
        parse_recipients("\n\n")


def test_parse_recipients_rejects_header_without_data():
    with pytest.raises(UsageError, match="nenhuma linha de dados"):
        parse_recipients("nome,email\n")


def test_parse_recipients_rejects_duplicate_columns_after_normalization():
    with pytest.raises(UsageError, match="repetidas"):
        parse_recipients("E-mail,e mail\na,b\n")


@pytest.mark.parametrize("row", ["Ana", "Ana,a@x.com,extra"])
def test_parse_recipients_rejects_rows_with_wrong_field_count(row):
    with pytest.raises(UsageError, match="Linha de dados 1"):
        parse_recipients(f"nome,email\n{row}\n")


def test_parse_recipients_rejects_control_characters_with_row_number():
    with pytest.raises(UsageError, match="Linha de dados 2.*controle"):
        parse_recipients("nome\nAna\nBr\x07uno\n")


def test_parse_recipients_rejects_field_over_maximum_length():
    with pytest.raises(UsageError, match="excede"):
        parse_recipients("nome\n" + "x" * 1001 + "\n")


def test_parse_recipients_rejects_malformed_quoting():
    with pytest.raises(UsageError, match="malformado"):
        parse_recipients('nome,email\n"Ana,a@x.com\n')


def test_parse_recipients_rejects_too_many_rows():
    text = "nome\n" + "a\n" * (MAX_RECIPIENT_ROWS + 1)

    with pytest.raises(UsageError, match="máximo"):
        parse_recipients(text)


# --- load_recipients ----------------------------------------------------------


def test_load_recipients_reads_utf8_file(tmp_path):
    path = tmp_path / "lista.csv"
    path.write_text("Nome\nJosé\n", encoding="utf-8")

    assert load_recipients(path).rows == ({"nome": "José"},)


def test_load_recipients_rejects_non_utf8_file(tmp_path):
    path = tmp_path / "lista.csv"
    path.write_bytes("Nome\nJosé\n".encode("latin-1"))

    with pytest.raises(UsageError, match="UTF-8"):
        load_recipients(path)


def test_load_recipients_rejects_oversized_file(tmp_path):
    path = tmp_path / "lista.csv"
    with path.open("wb") as handle:
        handle.truncate(MAX_RECIPIENTS_FILE_SIZE_BYTES + 1)

    with pytest.raises(UsageError, match="tamanho máximo"):
        load_recipients(path)


def test_load_recipients_raises_execution_error_for_missing_file(tmp_path):
    with pytest.raises(ExecutionError):
        load_recipients(tmp_path / "nao_existe.csv")


def test_load_recipients_raises_execution_error_when_read_fails(tmp_path, monkeypatch):
    path = tmp_path / "lista.csv"
    path.write_text("nome\na\n", encoding="utf-8")

    def failing_read_text(*_args, **_kwargs):
        raise PermissionError("negado")

    monkeypatch.setattr(type(path), "read_text", failing_read_text)

    with pytest.raises(ExecutionError):
        load_recipients(path)


# --- nomes de arquivo e manifesto ---------------------------------------------


@pytest.mark.parametrize(
    "value,expected",
    [
        ("Ana Souza", "Ana_Souza"),
        ("José Ñandú", "Jose_Nandu"),
        ("../../etc/passwd", "etc_passwd"),
        ("a\\b", "a_b"),
        ("ana@x.com", "ana_x_com"),
        ("...", ""),
        ("-rf", "rf"),
        ("--x--", "x"),
    ],
)
def test_slugify_keeps_only_safe_characters(value, expected):
    assert slugify(value) == expected


def test_validate_filename_template_accepts_known_variables():
    validate_filename_template("{row}_{nome}.PDF", ["row", "nome"])


@pytest.mark.parametrize("template", ["sub/{row}.pdf", "sub\\{row}.pdf"])
def test_validate_filename_template_rejects_path_separators(template):
    with pytest.raises(UsageError, match="não pode conter"):
        validate_filename_template(template, ["row"])


def test_validate_filename_template_requires_pdf_extension():
    with pytest.raises(UsageError, match=".pdf"):
        validate_filename_template("{row}.txt", ["row"])


def test_validate_filename_template_rejects_unknown_variable():
    with pytest.raises(UsageError, match="desconhecida"):
        validate_filename_template("{cpf}.pdf", ["row"])


def test_render_filename_slugifies_every_value():
    assert render_filename("{row}_{nome}.pdf", {"row": "1", "nome": "../Ana"}) == "1_Ana.pdf"


def test_render_filename_rejects_hidden_file_from_empty_value():
    with pytest.raises(UsageError, match="começar com '.'"):
        render_filename("{nome}.pdf", {"nome": ""})


def test_render_filename_rejects_overlong_name():
    with pytest.raises(UsageError, match="exceder"):
        render_filename("{nome}.pdf", {"nome": "a" * 300})


@pytest.mark.parametrize("value", ["=1+1", "+1", "-1", "@SUM(A1)", "\tx", "\rx"])
def test_neutralize_formula_prefixes_dangerous_cells(value):
    assert neutralize_formula(value) == "'" + value


def test_neutralize_formula_keeps_safe_cells():
    assert neutralize_formula("ana@x.com") == "ana@x.com"


# --- plan_batch -----------------------------------------------------------------


def test_plan_batch_plans_one_traced_copy_per_recipient(make_pdf, tmp_path):
    job = _job(make_pdf, tmp_path, classification=Classification.TLP_RED)

    planned = plan_batch(job, _environment())

    assert [copy.doc_id for copy in planned] == ["id1", "id2"]
    assert [copy.job.output_path.name for copy in planned] == ["1_id1.pdf", "2_id2.pdf"]
    assert all(copy.job.trace for copy in planned)
    assert planned[1].job.variables == {"nome": "Bruno", "email": "bruno@x.com"}
    assert planned[1].job.row_number == 2
    assert planned[0].job.classification is Classification.TLP_RED


def test_plan_batch_writes_nothing(make_pdf, tmp_path):
    plan_batch(_job(make_pdf, tmp_path), _environment())

    assert not (tmp_path / "saida").exists()


def test_plan_batch_uses_default_environment(make_pdf, tmp_path):
    planned = plan_batch(_job(make_pdf, tmp_path))

    assert len({copy.doc_id for copy in planned}) == 2


def test_plan_batch_rejects_unknown_variable_in_text(make_pdf, tmp_path):
    job = _job(make_pdf, tmp_path, stamps=(_text("{cpf}"),))

    with pytest.raises(UsageError, match=r"\{cpf\}"):
        plan_batch(job, _environment())


def test_plan_batch_rejects_page_variable_in_metadata(make_pdf, tmp_path):
    job = _job(make_pdf, tmp_path, metadata={"Pagina": "{page}"})

    with pytest.raises(UsageError, match=r"\{page\}"):
        plan_batch(job, _environment())


def test_plan_batch_accepts_all_builtin_variables(make_pdf, tmp_path):
    text = "{row} {doc_id} {date} {datetime} {page} {page_count} {lote}"
    job = _job(
        make_pdf,
        tmp_path,
        stamps=(_text(text),),
        variables={"lote": "L1"},
        metadata={"M": "{row}-{doc_id}-{date}-{lote}-{email}"},
        filename_template="{lote}_{row}_{doc_id}_{email}.pdf",
    )

    planned = plan_batch(job, _environment())

    assert planned[0].job.output_path.name == "L1_1_id1_ana_x_com.pdf"


def test_plan_batch_rejects_text_that_renders_empty_for_some_row(make_pdf, tmp_path):
    job = _job(
        make_pdf,
        tmp_path,
        recipients=_table(("Ana", "a@x.com"), ("", "b@x.com")),
        stamps=(_text("{nome}"),),
    )

    with pytest.raises(UsageError, match="Linha de dados 2"):
        plan_batch(job, _environment())


def test_plan_batch_rejects_var_that_redefines_a_column(make_pdf, tmp_path):
    job = _job(make_pdf, tmp_path, variables={"email": "fixo@x.com"})

    with pytest.raises(UsageError, match="redefine"):
        plan_batch(job, _environment())


def test_plan_batch_rejects_column_that_clashes_with_manifest(make_pdf, tmp_path):
    recipients = _table(("a.pdf",), columns=("output_file",))
    job = _job(make_pdf, tmp_path, recipients=recipients, stamps=(_text("X"),))

    with pytest.raises(UsageError, match="manifesto"):
        plan_batch(job, _environment())


def test_plan_batch_rejects_duplicate_filenames(make_pdf, tmp_path):
    job = _job(
        make_pdf,
        tmp_path,
        recipients=_table(("Ana", "a@x.com"), ("Ana", "b@x.com")),
        filename_template="{nome}.pdf",
    )

    with pytest.raises(UsageError, match="repetido.*Ana.pdf"):
        plan_batch(job, _environment())


def test_plan_batch_rejects_duplicate_doc_ids(make_pdf, tmp_path):
    environment = JobEnvironment(clock=lambda: _MOMENT, new_doc_id=lambda: "sempre-igual")
    job = _job(make_pdf, tmp_path, filename_template="{row}.pdf")

    with pytest.raises(ExecutionError, match="doc_id repetido"):
        plan_batch(job, environment)


def test_plan_batch_rejects_output_that_overwrites_input(make_pdf, tmp_path):
    job = _job(
        make_pdf,
        tmp_path,
        output_dir=tmp_path,
        recipients=_table(("input", "a@x.com")),
        filename_template="{nome}.pdf",
    )

    with pytest.raises(UsageError, match="entrada"):
        plan_batch(job, _environment())


def test_plan_batch_rejects_manifest_that_overwrites_input(make_pdf, tmp_path):
    input_pdf = make_pdf(page_count=1)
    job = _job(make_pdf, tmp_path, input_path=input_pdf, manifest_path=input_pdf)

    with pytest.raises(UsageError, match="manifesto não pode"):
        plan_batch(job, _environment())


def test_batch_job_uses_default_manifest_inside_output_dir(make_pdf, tmp_path):
    job = _job(make_pdf, tmp_path)

    assert job.effective_manifest_path == tmp_path / "saida" / "manifest.csv"


# --- run_batch ------------------------------------------------------------------


def _read_manifest(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_run_batch_generates_one_personalized_pdf_per_recipient(make_pdf, tmp_path):
    job = _job(make_pdf, tmp_path, metadata={"Destinatario": "{email}"})

    results = run_batch(job, _environment())

    assert [result.doc_id for result in results] == ["id1", "id2"]
    reader = PdfReader(str(tmp_path / "saida" / "2_id2.pdf"))
    assert "Bruno <bruno@x.com> id2" in reader.pages[1].extract_text()
    assert reader.metadata["/Destinatario"] == "bruno@x.com"
    assert reader.metadata["/PdfStampDocID"] == "id2"


def test_run_batch_writes_manifest_linking_doc_ids_to_recipients(make_pdf, tmp_path):
    job = _job(make_pdf, tmp_path, recipients=_table(("=cmd()", "a@x.com"), ("Bruno", "b@x.com")))

    run_batch(job, _environment())

    rows = _read_manifest(tmp_path / "saida" / "manifest.csv")
    source_sha = hashlib.sha256(job.input_path.read_bytes()).hexdigest()
    output = tmp_path / "saida" / "1_id1.pdf"
    assert rows[0] == {
        "row": "1",
        "doc_id": "id1",
        "output_file": "1_id1.pdf",
        "output_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
        "source_sha256": source_sha,
        "created_at": "2026-05-06T07:08:09Z",
        "protected": "false",
        "open_js": "false",
        "nome": "'=cmd()",
        "email": "a@x.com",
    }
    assert rows[1]["doc_id"] == "id2"


def test_run_batch_writes_manifest_to_custom_path(make_pdf, tmp_path):
    job = _job(make_pdf, tmp_path, manifest_path=tmp_path / "auditoria.csv")

    run_batch(job, _environment())

    assert len(_read_manifest(tmp_path / "auditoria.csv")) == 2
    assert not (tmp_path / "saida" / "manifest.csv").exists()


def test_run_batch_calls_on_copy_after_each_copy(make_pdf, tmp_path):
    seen = []

    run_batch(_job(make_pdf, tmp_path), _environment(), on_copy=seen.append)

    assert [result.output_path.name for result in seen] == ["1_id1.pdf", "2_id2.pdf"]


def test_run_batch_writes_nothing_when_validation_fails(make_pdf, tmp_path):
    job = _job(make_pdf, tmp_path, stamps=(_text("{desconhecida}"),))

    with pytest.raises(UsageError):
        run_batch(job, _environment())

    assert not (tmp_path / "saida").exists()


def test_plan_batch_rejects_manifest_in_missing_directory(make_pdf, tmp_path):
    job = _job(make_pdf, tmp_path, manifest_path=tmp_path / "nao_existe" / "m.csv")

    with pytest.raises(UsageError, match="manifesto não existe"):
        plan_batch(job, _environment())


def test_plan_batch_rejects_output_differing_from_input_only_in_case(make_pdf, tmp_path):
    input_pdf = make_pdf("Doc.pdf", page_count=1)
    job = _job(
        make_pdf,
        tmp_path,
        input_path=input_pdf,
        output_dir=tmp_path,
        recipients=_table(("doc", "a@x.com")),
        filename_template="{nome}.pdf",
    )

    with pytest.raises(UsageError, match="entrada"):
        plan_batch(job, _environment())


def test_plan_batch_rejects_filenames_differing_only_in_case(make_pdf, tmp_path):
    job = _job(
        make_pdf,
        tmp_path,
        recipients=_table(("Ana", "a@x.com"), ("ANA", "b@x.com")),
        filename_template="{nome}.pdf",
    )

    with pytest.raises(UsageError, match="repetido"):
        plan_batch(job, _environment())


@pytest.mark.parametrize("protected_name", ["lista.csv", "estampas.yaml"])
def test_plan_batch_rejects_manifest_over_protected_file(make_pdf, tmp_path, protected_name):
    protected = tmp_path / protected_name
    protected.write_text("original", encoding="utf-8")
    job = _job(make_pdf, tmp_path, manifest_path=protected, protected_paths=frozenset({protected}))

    with pytest.raises(UsageError, match="manifesto não pode"):
        plan_batch(job, _environment())


def test_plan_batch_rejects_output_over_stamp_image(make_pdf, make_png, tmp_path):
    image = make_png("Logo.pdf")
    job = _job(
        make_pdf,
        tmp_path,
        output_dir=tmp_path,
        stamps=(ResolvedImageStamp(spec=ImageStampSpec(), image_path=image), _text("{nome}")),
        recipients=_table(("logo", "a@x.com")),
        filename_template="{nome}.pdf",
    )

    with pytest.raises(UsageError, match="sobrescreveriam"):
        plan_batch(job, _environment())


def test_plan_batch_rejects_text_outside_standard_font_charset(make_pdf, tmp_path):
    job = _job(make_pdf, tmp_path, recipients=_table(("Łukasz", "l@x.com")))

    with pytest.raises(UsageError, match="Linha de dados 1.*Windows-1252"):
        plan_batch(job, _environment())


def test_plan_batch_hashes_input_once_for_all_copies(make_pdf, tmp_path, monkeypatch):
    calls = []
    original = batch_module.sha256_file
    monkeypatch.setattr(
        batch_module, "sha256_file", lambda path: calls.append(path) or original(path)
    )

    planned = plan_batch(_job(make_pdf, tmp_path), _environment())

    assert len(calls) == 1
    assert {copy.job.source_sha256 for copy in planned} == {original(planned[0].job.input_path)}


def test_parse_recipients_rejects_too_many_columns():
    header = ",".join(f"c{index}" for index in range(MAX_RECIPIENT_COLUMNS + 1))

    with pytest.raises(UsageError, match="colunas"):
        parse_recipients(header + "\n" + "," * MAX_RECIPIENT_COLUMNS + "\n")


def test_parse_recipients_handles_many_columns_quickly():
    header = ",".join(f"c{index}" for index in range(MAX_RECIPIENT_COLUMNS))
    row = ",".join("v" for _ in range(MAX_RECIPIENT_COLUMNS))

    started = time.perf_counter()
    table = parse_recipients(f"{header}\n{row}\n")

    assert len(table.columns) == MAX_RECIPIENT_COLUMNS
    assert time.perf_counter() - started < 1.0


def test_parse_recipients_detects_delimiter_despite_quoted_comma_in_header():
    table = parse_recipients('"Nome, completo";Email\n"Ana Souza";a@x.com\n')

    assert table.columns == ("nome_completo", "email")


def test_run_batch_publishes_nothing_when_a_copy_fails(make_pdf, tmp_path, monkeypatch):
    original_run_job = batch_module.run_job
    calls = []

    def failing_second_run(job, environment=None):
        calls.append(job)
        if len(calls) == 2:
            raise UsageError("âncora não cabe")
        return original_run_job(job, environment)

    monkeypatch.setattr(batch_module, "run_job", failing_second_run)

    with pytest.raises(UsageError, match="âncora"):
        run_batch(_job(make_pdf, tmp_path), _environment())

    assert not (tmp_path / "saida").exists()


def test_run_batch_keeps_previous_manifest_and_dir_when_a_copy_fails(
    make_pdf, tmp_path, monkeypatch
):
    output_dir = tmp_path / "saida"
    output_dir.mkdir()
    (output_dir / "manifest.csv").write_text("manifesto anterior", encoding="utf-8")

    def always_fail(job, environment=None):
        raise ExecutionError("PDF ilegível")

    monkeypatch.setattr(batch_module, "run_job", always_fail)

    with pytest.raises(ExecutionError):
        run_batch(_job(make_pdf, tmp_path), _environment())

    assert [path.name for path in output_dir.iterdir()] == ["manifest.csv"]
    assert (output_dir / "manifest.csv").read_text(encoding="utf-8") == "manifesto anterior"


def test_run_batch_rolls_back_published_copies_when_manifest_fails(make_pdf, tmp_path, monkeypatch):
    def failing_write(_path, _content):
        raise OSError("disco cheio")

    monkeypatch.setattr(batch_module, "write_private_text_atomically", failing_write)

    with pytest.raises(ExecutionError, match="publicar"):
        run_batch(_job(make_pdf, tmp_path), _environment())

    assert _pdfs_in(tmp_path / "saida") == []


def test_run_batch_reports_output_dir_that_is_a_file(make_pdf, tmp_path):
    (tmp_path / "saida").write_text("arquivo", encoding="utf-8")

    # o caminho do usuário apontar para um arquivo é erro de uso (exit 2),
    # não falha de execução
    with pytest.raises(UsageError, match="Não é um diretório: saida"):
        run_batch(_job(make_pdf, tmp_path), _environment())


def test_run_batch_neutralizes_every_manifest_cell(make_pdf, tmp_path):
    job = _job(
        make_pdf,
        tmp_path,
        recipients=_table(("-rf", "a@x.com")),
        filename_template="{nome}.pdf",
    )

    run_batch(job, _environment())

    [row] = _read_manifest(tmp_path / "saida" / "manifest.csv")
    assert row["output_file"] == "rf.pdf"
    assert row["nome"] == "'-rf"


def _pdfs_in(directory):
    return sorted(path.name for path in directory.rglob("*.pdf")) if directory.exists() else []


def test_run_batch_leaves_output_dir_when_cleanup_cannot_empty_it(make_pdf, tmp_path, monkeypatch):
    def always_fail(job, environment=None):
        raise ExecutionError("PDF ilegível")

    monkeypatch.setattr(batch_module, "run_job", always_fail)
    monkeypatch.setattr(batch_module.shutil, "rmtree", lambda *_args, **_kwargs: None)

    with pytest.raises(ExecutionError):
        run_batch(_job(make_pdf, tmp_path), _environment())

    assert (tmp_path / "saida").is_dir()


def test_parse_recipients_reads_excel_semicolon_csv_with_unquoted_commas():
    table = parse_recipients("E-mail;Nome, Sobrenome;Cargo\nana@x;Souza, Ana;Gerente\n")

    assert table.columns == ("e_mail", "nome_sobrenome", "cargo")
    assert table.rows[0]["nome_sobrenome"] == "Souza, Ana"


def test_run_batch_restores_preexisting_outputs_when_manifest_fails(
    make_pdf, tmp_path, monkeypatch
):
    output_dir = tmp_path / "saida"
    output_dir.mkdir()
    (output_dir / "Ana.pdf").write_bytes(b"CONTEUDO ANTIGO")

    def failing_write(_path, _content):
        raise OSError("sem permissão")

    monkeypatch.setattr(batch_module, "write_private_text_atomically", failing_write)
    job = _job(make_pdf, tmp_path, filename_template="{nome}.pdf")

    with pytest.raises(ExecutionError, match="publicar"):
        run_batch(job, _environment())

    assert sorted(path.name for path in output_dir.iterdir()) == ["Ana.pdf"]
    assert (output_dir / "Ana.pdf").read_bytes() == b"CONTEUDO ANTIGO"


def test_run_batch_overwrites_preexisting_outputs_on_success(make_pdf, tmp_path):
    output_dir = tmp_path / "saida"
    output_dir.mkdir()
    (output_dir / "Ana.pdf").write_bytes(b"CONTEUDO ANTIGO")

    run_batch(_job(make_pdf, tmp_path, filename_template="{nome}.pdf"), _environment())

    assert (output_dir / "Ana.pdf").read_bytes().startswith(b"%PDF")
    assert sorted(path.name for path in output_dir.iterdir()) == [
        "Ana.pdf",
        "Bruno.pdf",
        "manifest.csv",
    ]


def test_run_batch_rolls_back_on_keyboard_interrupt_during_publication(
    make_pdf, tmp_path, monkeypatch
):
    original_replace = os.replace
    publications = []

    def interrupting_replace(source, destination):
        if Path(destination).parent == tmp_path / "saida":
            publications.append(destination)
            if len(publications) == 2:
                raise KeyboardInterrupt
        original_replace(source, destination)

    monkeypatch.setattr(batch_module.os, "replace", interrupting_replace)

    with pytest.raises(KeyboardInterrupt):
        run_batch(_job(make_pdf, tmp_path), _environment())

    assert len(publications) == 2
    assert not (tmp_path / "saida").exists()


def test_run_batch_logs_when_a_backup_cannot_be_restored(make_pdf, tmp_path, monkeypatch, caplog):
    output_dir = tmp_path / "saida"
    output_dir.mkdir()
    (output_dir / "Ana.pdf").write_bytes(b"ANTIGO")
    original_replace = os.replace

    def replace_failing_on_restore(source, destination):
        if Path(source).parent.name == "anteriores":
            raise OSError("falha ao restaurar")
        original_replace(source, destination)

    def failing_write(_path, _content):
        raise OSError("sem espaço")

    monkeypatch.setattr(batch_module.os, "replace", replace_failing_on_restore)
    monkeypatch.setattr(batch_module, "write_private_text_atomically", failing_write)

    with pytest.raises(ExecutionError):
        run_batch(_job(make_pdf, tmp_path, filename_template="{nome}.pdf"), _environment())

    assert "restaurar" in caplog.text


def test_run_batch_removes_every_directory_it_created_on_failure(make_pdf, tmp_path, monkeypatch):
    def always_fail(job, environment=None):
        raise ExecutionError("PDF ilegível")

    monkeypatch.setattr(batch_module, "run_job", always_fail)
    job = _job(make_pdf, tmp_path, output_dir=tmp_path / "q1" / "q2" / "q3")

    with pytest.raises(ExecutionError):
        run_batch(job, _environment())

    assert not (tmp_path / "q1").exists()


def test_run_batch_reports_staging_directory_that_cannot_be_created(
    make_pdf, tmp_path, monkeypatch
):
    def failing_mkdtemp(**_kwargs):
        raise PermissionError("negado")

    monkeypatch.setattr(batch_module.tempfile, "mkdtemp", failing_mkdtemp)

    with pytest.raises(ExecutionError, match="temporários em: saida"):
        run_batch(_job(make_pdf, tmp_path), _environment())


@pytest.mark.skipif(sys.platform not in ("linux", "darwin"), reason="permissões POSIX")
@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root ignora permissões")
@pytest.mark.parametrize("read_only", ["manifesto", "saida"])
def test_plan_batch_rejects_read_only_destination_before_generating(make_pdf, tmp_path, read_only):
    manifest_dir = tmp_path / "manifesto"
    output_dir = tmp_path / "saida"
    manifest_dir.mkdir()
    output_dir.mkdir()
    (tmp_path / read_only).chmod(0o500)
    job = _job(make_pdf, tmp_path, output_dir=output_dir, manifest_path=manifest_dir / "m.csv")

    try:
        with pytest.raises(ExecutionError, match="Sem permissão de escrita"):
            plan_batch(job, _environment())
    finally:
        (tmp_path / read_only).chmod(0o700)


@pytest.mark.skipif(sys.platform not in ("linux", "darwin"), reason="permissões POSIX")
@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root ignora permissões")
def test_plan_batch_rejects_read_only_output_dir_holding_default_manifest(make_pdf, tmp_path):
    output_dir = tmp_path / "saida"
    output_dir.mkdir()
    output_dir.chmod(0o500)

    try:
        with pytest.raises(ExecutionError, match="diretório de saída"):
            plan_batch(_job(make_pdf, tmp_path), _environment())
    finally:
        output_dir.chmod(0o700)


def test_plan_batch_refuses_to_replace_a_directory_named_like_an_output(make_pdf, tmp_path):
    folder = tmp_path / "saida" / "Ana.pdf"
    folder.mkdir(parents=True)
    (folder / "notas.txt").write_text("precioso", encoding="utf-8")
    job = _job(make_pdf, tmp_path, filename_template="{nome}.pdf")

    with pytest.raises(UsageError, match="não é um arquivo.*Ana.pdf"):
        run_batch(job, _environment())

    assert (folder / "notas.txt").read_text(encoding="utf-8") == "precioso"


def test_detect_delimiter_survives_one_row_with_extra_fields():
    assert detect_delimiter("nome;email\nAna;a@x\nBia;b@x;extra\n") == ";"


def test_parse_recipients_reports_row_with_extra_fields_for_semicolon_csv():
    with pytest.raises(UsageError, match="Linha de dados 2 do CSV tem 3 campo"):
        parse_recipients("nome;email\nAna;a@x\nBia;b@x;extra\n")


def test_detect_delimiter_ignores_line_cut_by_sample_limit():
    columns = ";".join(f"c{index}" for index in range(5))
    row = ";".join("v" * 900 for _ in range(5))
    sample = "\n".join([columns, *[row] * 30])

    assert detect_delimiter(sample) == ";"


def test_detect_delimiter_without_majority_falls_back_to_comma():
    assert detect_delimiter("a;b\nc;d;e\nf\ng;h;i;j\n") == ","


def test_detect_delimiter_requires_header_to_agree_with_majority():
    sample = "Nome;Cargo\nSouza, Ana;Gerente, TI\nLima, Bia;Analista, RH\n"

    assert detect_delimiter(sample) == ";"
    assert parse_recipients(sample).rows[0] == {"nome": "Souza, Ana", "cargo": "Gerente, TI"}
