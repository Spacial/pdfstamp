"""Testes do baliza JavaScript de abertura (T14): validador + injeção /OpenAction."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, NameObject

from pdfstamp.core.open_js import (
    DOC_ID_TOKEN,
    attach_open_js,
    build_beacon_js,
    embed_open_js_in_file,
    normalize_beacon_domain,
    render_beacon_domain,
)
from pdfstamp.errors import ExecutionError


def _pdf_bytes() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


# --------------------------------------------------------------------------- #
# normalize_beacon_domain
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("coletor.example.com", "coletor.example.com"),
        ("Coletor.Example.COM", "coletor.example.com"),
        ("doc-{doc_id}.coletor.example.com", "doc-{doc_id}.coletor.example.com"),
        ("{doc_id}.example.com", "{doc_id}.example.com"),
        ("1234.example.com", "1234.example.com"),
        ("xn--pple-43d.example.com", "xn--pple-43d.example.com"),
    ],
)
def test_normaliza_dominios_validos(raw: str, expected: str) -> None:
    assert normalize_beacon_domain(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "no-trailing-dot.example.com.",
        "-leading.dominio.com",
        "trailing-.dominio.com",
        "under_score.dominio.com",
        "espaço d.dominio.com",
        "dominio.com/path",
        "dominio.com:8080",
        "https://dominio.com",
        "dominio.com\n",
        "a)b.c",
    ],
)
def test_rejeita_dominios_invalidos(raw: str) -> None:
    with pytest.raises(ValueError):
        normalize_beacon_domain(raw)


@pytest.mark.parametrize(
    "raw",
    [
        "'); app.launchURL('http://evil.com', true); (('",
        "dominio.com/'); alert(1); (('",
        "a\\'); alert(1); (('b",
        "a`b.dominio.com",
        'dominio.com"',
        "x'y.dominio.com",
    ],
)
def test_rejeita_tentativas_de_injeccao(raw: str) -> None:
    with pytest.raises(ValueError):
        normalize_beacon_domain(raw)


@pytest.mark.parametrize(
    "raw", ["{doc_id}", "{doc_id}{doc_id}.com", "{doc_id}x.com", "x{doc_id}.com", "{ DOC_ID }.com"]
)
def test_marcador_doc_id_precisa_ser_rotulo_inteiro(raw: str) -> None:
    with pytest.raises(ValueError):
        normalize_beacon_domain(raw)


def test_marcaador_repetido_e_recusado() -> None:
    with pytest.raises(ValueError):
        normalize_beacon_domain("{doc_id}.{doc_id}.com")


def test_rejeita_sem_tld_e_ip_completo() -> None:
    with pytest.raises(ValueError):
        normalize_beacon_domain("localhost")
    with pytest.raises(ValueError):
        normalize_beacon_domain("1.2.3")


@pytest.mark.parametrize("raw", ["192.0.2.1", "93.184.216.34"])
def test_ip_e_permitido(raw: str) -> None:
    assert normalize_beacon_domain(raw) == raw


# --------------------------------------------------------------------------- #
# render_beacon_domain / build_beacon_js
# --------------------------------------------------------------------------- #


def test_render_expande_doc_id_como_subdominio() -> None:
    assert (
        render_beacon_domain("doc-{doc_id}.coletor.example.com", "a3f9c2b1e4d60785")
        == "doc-a3f9c2b1e4d60785.coletor.example.com"
    )


def test_render_sem_marcador_usa_dominio_fixo() -> None:
    assert render_beacon_domain("coletor.example.com", "abc") == "coletor.example.com"


def test_js_contem_o_dominio_e_forca_resolucao() -> None:
    js = build_beacon_js("doc-abc.coletor.example.com")
    assert "https://doc-abc.coletor.example.com/" in js
    assert "app.openDataObject" in js
    assert "try{" in js and "catch" in js
    assert "\\" not in js and "'" not in js


# --------------------------------------------------------------------------- #
# attach_open_js
# --------------------------------------------------------------------------- #


def _reader_of(content: bytes) -> PdfReader:
    return PdfReader(io.BytesIO(content))


def test_attach_cria_openaction_com_acao_javascript() -> None:
    reader = _reader_of(_pdf_bytes())
    count = attach_open_js(reader, build_beacon_js("open.example.com"))
    assert count == 1
    action = reader.trailer["/Root"][NameObject("/OpenAction")]
    assert isinstance(action, DictionaryObject)
    assert action["/S"] == "/JavaScript"
    assert "open.example.com" in action["/JS"]


def test_attach_anexa_a_openaction_existente_sem_apagar() -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    existing = DictionaryObject()
    existing[NameObject("/S")] = NameObject("/GoTo")
    root = writer._root_object
    root[NameObject("/OpenAction")] = ArrayObject([existing])
    buffer = io.BytesIO()
    writer.write(buffer)

    reader = _reader_of(buffer.getvalue())
    count = attach_open_js(reader, build_beacon_js("novo.example.com"))
    assert count == 2
    actions = reader.trailer["/Root"][NameObject("/OpenAction")]
    assert isinstance(actions, ArrayObject)
    assert str(actions[0]["/S"]) == "/GoTo"
    assert actions[1]["/S"] == "/JavaScript"


def test_attach_e_idempotente() -> None:
    reader = _reader_of(_pdf_bytes())
    attach_open_js(reader, build_beacon_js("unico.example.com"))
    assert attach_open_js(reader, build_beacon_js("outro.example.com")) == 1
    action = reader.trailer["/Root"][NameObject("/OpenAction")]
    assert "outro.example.com" in action["/JS"]
    assert "unico.example.com" not in action["/JS"]


def test_js_sobrevive_a_gravura_e_leitura() -> None:
    reader = _reader_of(_pdf_bytes())
    attach_open_js(reader, build_beacon_js("persiste.example.com"))
    buffer = io.BytesIO()
    writer = PdfWriter(clone_from=reader)
    writer.write(buffer)

    reread = _reader_of(buffer.getvalue())
    action = reread.trailer["/Root"][NameObject("/OpenAction")]
    assert "persiste.example.com" in action["/JS"]


# --------------------------------------------------------------------------- #
# embed_open_js_in_file
# --------------------------------------------------------------------------- #


def test_embed_reescreve_o_arquivo(tmp_path: Path) -> None:
    path = tmp_path / "doc.pdf"
    path.write_bytes(_pdf_bytes())
    embed_open_js_in_file(path, "doc-abc.coletor.example.com", doc_id="abc")

    reader = PdfReader(str(path))
    action = reader.trailer["/Root"][NameObject("/OpenAction")]
    assert "doc-abc.coletor.example.com" in action["/JS"]


def test_embed_rejeita_dominio_grande_demais(tmp_path: Path) -> None:
    path = tmp_path / "doc.pdf"
    path.write_bytes(_pdf_bytes())
    original = path.read_bytes()
    giant = ("x" * 63 + ".") * 3 + "y" * 62 + ".com"
    assert len(giant) > 253
    with pytest.raises(ValueError, match="253"):
        embed_open_js_in_file(path, giant, doc_id=None)
    # o arquivo original permanece íntegro
    assert path.read_bytes() == original


def test_embed_marcador_sem_doc_id_aborta(tmp_path: Path) -> None:
    path = tmp_path / "doc.pdf"
    path.write_bytes(_pdf_bytes())
    original = path.read_bytes()
    with pytest.raises(ExecutionError):
        embed_open_js_in_file(path, "doc-{doc_id}.coletor.example.com", doc_id=None)
    assert path.read_bytes() == original


def test_embed_em_pdf_inexistente_vira_erro_de_execucao(tmp_path: Path) -> None:
    with pytest.raises(ExecutionError):
        embed_open_js_in_file(tmp_path / "ausente.pdf", "a.com", doc_id=None)


def test_marcador_tem_o_formato_previsto() -> None:
    assert DOC_ID_TOKEN == "{doc_id}"
