"""Testes do gerador e da configuração de senhas de saída (T13)."""

from __future__ import annotations

import csv
import io
import string

import pytest

from pdfstamp.core.passwords import (
    DEFAULT_ALPHABET,
    OWNER_PASSWORD_KEY,
    USER_PASSWORD_KEY,
    PasswordConfigError,
    PasswordContext,
    PasswordGenerator,
    PasswordListRow,
    expand_template,
    load_password_settings,
    random_string,
    render_password_list,
    render_password_report,
    validate_password,
)

pytest.importorskip("pypdf")

CTX = PasswordContext(seq=1, doc="doc.pdf")


class TestRandomString:
    def test_comprimentos_e_alfabeto(self) -> None:
        valor = random_string(24, "ab")
        assert len(valor) == 24
        assert set(valor) <= {"a", "b"}

    def test_sao_distintas(self) -> None:
        amostra = {random_string(16, DEFAULT_ALPHABET) for _ in range(50)}
        assert len(amostra) == 50

    def test_alfabeto_vazio(self) -> None:
        with pytest.raises(PasswordConfigError, match="alfabeto"):
            random_string(8, "")


class TestValidatePassword:
    def test_ok(self) -> None:
        assert validate_password("senha-forte-1", "abertura") == "senha-forte-1"

    @pytest.mark.parametrize("valor", ["", "   "])
    def test_vazia(self, valor: str) -> None:
        with pytest.raises(PasswordConfigError, match="vazia"):
            validate_password(valor, "abertura")

    def test_curta(self) -> None:
        with pytest.raises(PasswordConfigError, match="menor que 8"):
            validate_password("abc", "dono")

    def test_longa(self) -> None:
        with pytest.raises(PasswordConfigError, match="maior que 128"):
            validate_password("x" * 129, "dono")


class TestExpandTemplate:
    def test_placeholders_padrao(self) -> None:
        resultado = expand_template("{year}-{month}-{day}-{seq}-{doc}", CTX, random_chars=0)
        assert "-1-" in resultado
        assert "doc.pdf" in resultado

    def test_random_simples(self) -> None:
        resultado = expand_template("x{random}y", CTX, random_chars=6)
        assert resultado.startswith("x") and resultado.endswith("y")
        assert len(resultado) == 8
        assert set(resultado[1:-1]) <= set(string.digits + string.ascii_letters)

    def test_random_com_subconjunto(self) -> None:
        resultado = expand_template("{random[digits]}{random[lower]}", CTX, random_chars=4)
        assert len(resultado) == 8
        assert set(resultado[:4]) <= set(string.digits)
        assert set(resultado[4:]) <= set(string.ascii_lowercase)

    def test_spec_de_formato(self) -> None:
        ctx = PasswordContext(seq=42, doc="a.pdf")
        assert expand_template("{seq:04d}", ctx, random_chars=0) == "0042"

    def test_spec_invalida(self) -> None:
        with pytest.raises(PasswordConfigError, match="Especificação inválida"):
            expand_template("{doc:03d}", CTX, random_chars=0)

    def test_variavel_desconhecida(self) -> None:
        with pytest.raises(PasswordConfigError, match="mes"):
            expand_template("{mes}", CTX, random_chars=0)

    def test_subconjunto_invalido(self) -> None:
        with pytest.raises(PasswordConfigError, match="Subconjunto inválido"):
            expand_template("{random[hex]}", CTX, random_chars=0)


class TestPasswordGenerator:
    def test_aleatorias_por_padrao(self) -> None:
        gerador = PasswordGenerator()
        primeira = gerador.assign(CTX)
        segunda = gerador.assign(CTX)
        assert len(primeira.user) == 16
        assert primeira.user != segunda.user
        assert primeira.owner != segunda.owner
        assert primeira.user != primeira.owner

    def test_comprimento_do_default(self) -> None:
        settings = load_password_settings({"defaults": {"length": 24}})
        gerador = PasswordGenerator(settings)
        assert len(gerador.assign(CTX).user) == 24

    def test_comprimento_por_tipo(self) -> None:
        settings = load_password_settings(
            {"defaults": {"length": 10, "user_length": 20, "owner_length": 12}}
        )
        gerador = PasswordGenerator(settings)
        atribuicao = gerador.assign(CTX)
        assert len(atribuicao.user) == 20
        assert len(atribuicao.owner) == 12

    def test_alfabeto_custom(self) -> None:
        settings = load_password_settings({"defaults": {"alphabet": "abc"}})
        atribuicao = PasswordGenerator(settings).assign(CTX)
        assert set(atribuicao.user) <= {"a", "b", "c"}

    def test_pool_em_ordem(self) -> None:
        settings = load_password_settings({"passwords": {"user": ["aaaa1234", "bbbb5678"]}})
        gerador = PasswordGenerator(settings)
        assert gerador.assign(CTX).user == "aaaa1234"
        assert gerador.assign(CTX).user == "bbbb5678"

    def test_pool_esgotada(self) -> None:
        settings = load_password_settings({"passwords": {"user": ["aaaa1234"]}})
        gerador = PasswordGenerator(settings)
        gerador.assign(CTX)
        with pytest.raises(PasswordConfigError, match="acabou"):
            gerador.assign(CTX)

    def test_pool_invalida_antes_de_avancar(self) -> None:
        settings = load_password_settings({"passwords": {"user": ["ab", "cccc1234"]}})
        gerador = PasswordGenerator(settings)
        with pytest.raises(PasswordConfigError, match="menor que 8"):
            gerador.assign(CTX)
        # posição inválida não consome a lista
        assert gerador.assign(CTX).user == "cccc1234"

    def test_pool_owner_esgotada(self) -> None:
        settings = load_password_settings({"passwords": {"owner": ["donobase1"]}})
        gerador = PasswordGenerator(settings)
        gerador.assign(CTX)
        with pytest.raises(PasswordConfigError, match="dono acabou"):
            gerador.assign(CTX)

    def test_padrao_por_tipo(self) -> None:
        settings = load_password_settings({"patterns": {"user": ["ab-{seq}-{random[lower]}"]}})
        gerador = PasswordGenerator(settings)
        ctx = PasswordContext(seq=7, doc="x.pdf")
        resultado = gerador.assign(ctx).user
        assert resultado.startswith("ab-7-")
        assert len(resultado) == 2 + len("-7-") + 16

    def test_padrao_curto_invalido(self) -> None:
        settings = load_password_settings({"patterns": {"user": ["{seq}"]}})
        gerador = PasswordGenerator(settings)
        with pytest.raises(PasswordConfigError, match="menor que 8"):
            gerador.assign(CTX)

    def test_owner_explicito(self) -> None:
        gerador = PasswordGenerator()
        atribuicao = gerador.assign(CTX, owner="dono-custom-9")
        assert atribuicao.owner == "dono-custom-9"

    def test_user_explicito(self) -> None:
        gerador = PasswordGenerator()
        atribuicao = gerador.assign(CTX, user="abertura-99")
        assert atribuicao.user == "abertura-99"

    def test_owner_aleatorio_quando_nada_definido(self) -> None:
        settings = load_password_settings({"patterns": {"user": ["user-{random}"]}})
        atribuicao = PasswordGenerator(settings).assign(CTX)
        assert len(atribuicao.owner) == 16

    def test_sem_owner(self) -> None:
        gerador = PasswordGenerator()
        atribuicao = gerador.assign(CTX, include_owner=False)
        assert atribuicao.owner == ""


class TestLoadPasswordSettings:
    def test_vazio(self) -> None:
        settings = load_password_settings(None)
        assert not settings["defaults"]["user"]
        assert settings["defaults"]["random_chars"] == 8

    def test_sections_desconhecidas(self) -> None:
        with pytest.raises(PasswordConfigError, match="desconhecidas"):
            load_password_settings({"senhas": {}})

    def test_defaults_invalidos(self) -> None:
        with pytest.raises(PasswordConfigError, match="entre 8 e 128"):
            load_password_settings({"defaults": {"length": 4}})
        with pytest.raises(PasswordConfigError, match="booleano"):
            load_password_settings({"defaults": {"owner": "yes"}})
        with pytest.raises(PasswordConfigError, match="alfabeto"):
            load_password_settings({"defaults": {"alphabet": "a"}})

    def test_passwords_fora_do_formato(self) -> None:
        with pytest.raises(PasswordConfigError, match="subconjuntos com chaves"):
            load_password_settings({"passwords": {"user": "abc"}})

    def test_keys_invalidas_no_pool(self) -> None:
        with pytest.raises(PasswordConfigError, match="subconjunto de senhas"):
            load_password_settings({"passwords": {"abertura": []}})

    def test_pool_vazia(self) -> None:
        with pytest.raises(PasswordConfigError, match="vazia"):
            load_password_settings({"passwords": {"user": []}})

    def test_columns_invalidas(self) -> None:
        with pytest.raises(PasswordConfigError, match="nome de coluna"):
            load_password_settings({"columns": {"user": "Senha Aberta"}})

    def test_tudo_junto(self) -> None:
        settings = load_password_settings(
            {
                "defaults": {"length": 12, "owner": False},
                "passwords": {"owner": ["dono-de-teste"]},
                "patterns": {"user": ["u-{seq}-{random}"]},
                "columns": {"user": "senha_abertura", "owner": "senha_dono"},
            }
        )
        assert settings["defaults"]["length"] == 12
        assert settings["defaults"]["owner"] is False
        assert settings["columns"]["user"] == "senha_abertura"
        gerador = PasswordGenerator(settings)
        atribuicao = gerador.assign(CTX)
        assert len(atribuicao.user) >= 12
        assert atribuicao.owner == "dono-de-teste"


class TestCsvAssign:
    def test_linha_do_csv(self) -> None:
        settings = load_password_settings({"columns": {"user": "abertura", "owner": "dono"}})
        gerador = PasswordGenerator(settings)
        atribuicao = gerador.assign_csv_row({"abertura": "ab12345678", "dono": "dn12345678"}, 3)
        assert (atribuicao.user, atribuicao.owner) == ("ab12345678", "dn12345678")

    def test_coluna_ausente(self) -> None:
        settings = load_password_settings({"columns": {"user": "abertura"}})
        gerador = PasswordGenerator(settings)
        with pytest.raises(PasswordConfigError, match="abertura"):
            gerador.assign_csv_row({"outra": "x"}, 2)

    def test_dono_vira_aleatorio(self) -> None:
        settings = load_password_settings({"columns": {"owner": "dono"}})
        gerador = PasswordGenerator(settings)
        atribuicao = gerador.assign_csv_row({"dono": "dn12345678"}, 1)
        assert atribuicao.user != "dn12345678"
        assert len(atribuicao.user) == 16


# --- relatório e lista de senhas --------------------------------------------


def test_render_password_report_empty_keeps_header_only():
    table = render_password_report([])
    assert "senha de abertura" in table  # cabeçalho sim
    assert "salve-as agora" in table


def test_render_password_report_table_shows_both_columns():
    rows = [
        PasswordListRow(
            doc_id="1",
            output_name="certificado-1.pdf",
            user_password="abrir-1",
            owner_password="admin-1",
        )
    ]
    table = render_password_report(rows)
    assert "abrir-1" in table
    assert "admin-1" in table
    assert "certificado-1.pdf" in table


def test_render_password_report_shows_placeholder_without_admin():
    table = render_password_report(
        [PasswordListRow(doc_id="1", output_name="a.pdf", user_password="u")]
    )
    assert "a.pdf" in table
    assert "-" in table


def test_render_password_list_escapes_csv_injection():
    rows = [
        PasswordListRow(doc_id="1", output_name="=cmd|calc", user_password="u", owner_password="o")
    ]
    csv_text = render_password_list(rows)
    assert "'=cmd|calc" in csv_text


def test_render_password_list_columns_and_rows():
    rows = [
        PasswordListRow(doc_id="1", output_name="a.pdf", user_password="u1", owner_password="o1"),
        PasswordListRow(doc_id="2", output_name="b.pdf", user_password="u2"),
    ]
    parsed = list(csv.DictReader(io.StringIO(render_password_list(rows))))
    assert [r["file"] for r in parsed] == ["a.pdf", "b.pdf"]
    assert [r["doc_id"] for r in parsed] == ["1", "2"]
    assert parsed[0][USER_PASSWORD_KEY] == "u1"
    assert parsed[0][OWNER_PASSWORD_KEY] == "o1"
    assert parsed[1][OWNER_PASSWORD_KEY] == ""
