"""Templates de texto com variáveis `{nome}`, seguros para dados externos.

Não usa `str.format`/`format_map` de propósito: eles permitem acesso a
atributos (`{0.__class__}`) e especificadores de formato, superfície de ataque
desnecessária quando os valores vêm de um CSV ou da linha de comando (ver
docs/handoff/DECISIONS.md, D02). A sintaxe aceita é mínima:

- `{nome}` — substituído pelo valor da variável `nome`;
- `{{` e `}}` — chaves literais;
- qualquer outra chave solta é erro.

Valores substituídos são inseridos literalmente e nunca reinterpretados como
template.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from pdfstamp.errors import UsageError

VARIABLE_NAME_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}")

PAGE_NUMBER_VARIABLE = "page"
PAGE_COUNT_VARIABLE = "page_count"
DOC_ID_VARIABLE = "doc_id"
DATE_VARIABLE = "date"
DATETIME_VARIABLE = "datetime"
ROW_VARIABLE = "row"

PAGE_VARIABLES = frozenset({PAGE_NUMBER_VARIABLE, PAGE_COUNT_VARIABLE})
RESERVED_VARIABLES = PAGE_VARIABLES | frozenset(
    {DOC_ID_VARIABLE, DATE_VARIABLE, DATETIME_VARIABLE, ROW_VARIABLE}
)

MAX_VARIABLE_VALUE_LENGTH = 1000
_CONTROL_CHARACTERS_PATTERN = re.compile(r"[\x00-\x1f\x7f]")
_KEY_VALUE_SEPARATOR = "="
_TOKEN_PATTERN = re.compile(r"\{\{|\}\}|\{([^{}]*)\}|[{}]")
_ESCAPED_OPEN = "{{"
_ESCAPED_CLOSE = "}}"


@dataclass(frozen=True)
class _Placeholder:
    name: str


_Token = str | _Placeholder


def find_placeholders(template: str) -> frozenset[str]:
    """Retorna os nomes de variáveis usados em `template`.

    Levanta `UsageError` se o template estiver malformado.
    """
    return frozenset(token.name for token in _tokenize(template) if isinstance(token, _Placeholder))


def render_template(template: str, variables: Mapping[str, str]) -> str:
    """Substitui cada `{nome}` de `template` pelo valor correspondente.

    Levanta `UsageError` para template malformado ou variável ausente.
    """
    parts: list[str] = []
    for token in _tokenize(template):
        if isinstance(token, _Placeholder):
            if token.name not in variables:
                raise UsageError(f"Variável desconhecida no template: '{{{token.name}}}'.")
            parts.append(variables[token.name])
        else:
            parts.append(token)
    return "".join(parts)


def ensure_known_placeholders(template: str, known: Iterable[str], context: str) -> None:
    """Falha cedo se `template` usa alguma variável fora de `known`.

    Existe para que erros de digitação em `{variaveis}` sejam detectados antes
    de qualquer arquivo ser gravado, e não no meio do processamento.
    """
    unknown = find_placeholders(template) - frozenset(known)
    if unknown:
        names = ", ".join(f"{{{name}}}" for name in sorted(unknown))
        raise UsageError(f"Variável(is) desconhecida(s) em {context}: {names}.")


def parse_variable_pairs(pairs: Sequence[str]) -> dict[str, str]:
    """Converte pares `"nome=valor"` (de `--var`) num dict validado.

    Nomes seguem `VARIABLE_NAME_PATTERN` e não podem ser reservados (são
    preenchidos pelo próprio pdfstamp). Valores têm até 1000 caracteres e não
    podem conter caracteres de controle.
    """
    variables: dict[str, str] = {}
    for pair in pairs:
        name, value = _parse_single_pair(pair)
        if name in variables:
            raise UsageError(f"Variável repetida: '{name}'.")
        variables[name] = value
    return variables


def validate_variable_name(name: str) -> str:
    """Garante que `name` é um nome de variável válido e não reservado."""
    if not VARIABLE_NAME_PATTERN.fullmatch(name):
        raise UsageError(
            f"Nome de variável inválido: '{name}'. Use letras, dígitos e '_', "
            "começando com letra ou '_' (máx. 64 caracteres)."
        )
    if name in RESERVED_VARIABLES:
        raise UsageError(f"A variável '{name}' é reservada e preenchida automaticamente.")
    return name


def validate_variable_value(name: str, value: str) -> str:
    """Garante que `value` respeita os limites de tamanho e de caracteres."""
    if len(value) > MAX_VARIABLE_VALUE_LENGTH:
        raise UsageError(
            f"Valor da variável '{name}' excede {MAX_VARIABLE_VALUE_LENGTH} caracteres."
        )
    if _CONTROL_CHARACTERS_PATTERN.search(value):
        raise UsageError(f"Valor da variável '{name}' contém caracteres de controle.")
    return value


def _parse_single_pair(pair: str) -> tuple[str, str]:
    if _KEY_VALUE_SEPARATOR not in pair:
        raise UsageError(f"Variável inválida: '{pair}'. Use o formato 'nome=valor'.")
    name, _, value = pair.partition(_KEY_VALUE_SEPARATOR)
    return validate_variable_name(name), validate_variable_value(name, value)


def _tokenize(template: str) -> list[_Token]:
    tokens: list[_Token] = []
    cursor = 0
    for match in _TOKEN_PATTERN.finditer(template):
        if match.start() > cursor:
            tokens.append(template[cursor : match.start()])
        tokens.append(_token_from_match(match, template))
        cursor = match.end()
    if cursor < len(template):
        tokens.append(template[cursor:])
    return tokens


def _token_from_match(match: re.Match[str], template: str) -> _Token:
    matched = match.group(0)
    if matched == _ESCAPED_OPEN:
        return "{"
    if matched == _ESCAPED_CLOSE:
        return "}"
    name = match.group(1)
    if name is None:
        raise UsageError(
            f"Template inválido: chave solta em '{template}'. Use '{{{{' ou '}}}}' para "
            "chaves literais."
        )
    if not VARIABLE_NAME_PATTERN.fullmatch(name):
        raise UsageError(f"Template inválido: '{{{name}}}' não é um nome de variável válido.")
    return _Placeholder(name=name)
