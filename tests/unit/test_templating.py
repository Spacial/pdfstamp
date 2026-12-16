import pytest

from pdfstamp.core.templating import (
    MAX_VARIABLE_VALUE_LENGTH,
    RESERVED_VARIABLES,
    ensure_known_placeholders,
    find_placeholders,
    parse_variable_pairs,
    render_template,
    validate_variable_name,
    validate_variable_value,
)
from pdfstamp.errors import UsageError


def test_render_template_substitutes_single_variable():
    assert render_template("Olá {nome}", {"nome": "Ana"}) == "Olá Ana"


def test_render_template_substitutes_repeated_and_multiple_variables():
    result = render_template("{a}-{b}-{a}", {"a": "1", "b": "2"})

    assert result == "1-2-1"


def test_render_template_returns_plain_text_unchanged():
    assert render_template("CONFIDENCIAL", {}) == "CONFIDENCIAL"


def test_render_template_returns_empty_string_for_empty_template():
    assert render_template("", {}) == ""


def test_render_template_turns_doubled_braces_into_literal_braces():
    assert render_template("{{literal}} {x}", {"x": "v"}) == "{literal} v"


def test_render_template_does_not_reinterpret_substituted_values():
    result = render_template("{a}", {"a": "{b}", "b": "INJETADO"})

    assert result == "{b}"


def test_render_template_accepts_underscore_and_digits_in_names():
    assert render_template("{_x1}", {"_x1": "ok"}) == "ok"


def test_render_template_rejects_unknown_variable():
    with pytest.raises(UsageError, match="desconhecida"):
        render_template("{nome}", {})


@pytest.mark.parametrize(
    "template",
    [
        "{",
        "}",
        "abc { def",
        "abc } def",
        "{}",
        "{0}",
        "{a.b}",
        "{a!r}",
        "{a:>10}",
        "{a b}",
        "{a{b}",
        "{" + "x" * 65 + "}",
    ],
)
def test_find_placeholders_rejects_malformed_templates(template):
    with pytest.raises(UsageError, match="Template inválido"):
        find_placeholders(template)


def test_find_placeholders_lists_each_name_once():
    assert find_placeholders("{a} {b} {a} {{c}}") == frozenset({"a", "b"})


def test_ensure_known_placeholders_accepts_known_names():
    ensure_known_placeholders("{a} {b}", ["a", "b", "c"], "texto")


def test_ensure_known_placeholders_names_every_unknown_variable_in_message():
    with pytest.raises(UsageError, match=r"\{x\}, \{y\}"):
        ensure_known_placeholders("{y} {a} {x}", ["a"], "texto")


def test_parse_variable_pairs_returns_empty_dict_for_no_pairs():
    assert parse_variable_pairs([]) == {}


def test_parse_variable_pairs_parses_pairs_and_keeps_equals_in_value():
    result = parse_variable_pairs(["nome=Ana", "expr=a=b", "vazio="])

    assert result == {"nome": "Ana", "expr": "a=b", "vazio": ""}


def test_parse_variable_pairs_rejects_pair_without_separator():
    with pytest.raises(UsageError, match="nome=valor"):
        parse_variable_pairs(["sem_separador"])


def test_parse_variable_pairs_rejects_repeated_name():
    with pytest.raises(UsageError, match="repetida"):
        parse_variable_pairs(["a=1", "a=2"])


@pytest.mark.parametrize("name", ["", "1abc", "com-hifen", "com espaço", "ç", "x" * 65])
def test_validate_variable_name_rejects_invalid_names(name):
    with pytest.raises(UsageError, match="inválido"):
        validate_variable_name(name)


@pytest.mark.parametrize("name", sorted(RESERVED_VARIABLES))
def test_validate_variable_name_rejects_reserved_names(name):
    with pytest.raises(UsageError, match="reservada"):
        validate_variable_name(name)


def test_validate_variable_value_rejects_value_over_maximum_length():
    with pytest.raises(UsageError, match="excede"):
        validate_variable_value("a", "x" * (MAX_VARIABLE_VALUE_LENGTH + 1))


def test_validate_variable_value_accepts_value_at_maximum_length():
    value = "x" * MAX_VARIABLE_VALUE_LENGTH

    assert validate_variable_value("a", value) == value


@pytest.mark.parametrize("value", ["a\nb", "a\x00b", "a\x1bb", "a\x7fb"])
def test_validate_variable_value_rejects_control_characters(value):
    with pytest.raises(UsageError, match="controle"):
        validate_variable_value("a", value)
