"""Geração e configuração das senhas de saída (T13).

Duas senhas independentes podem ser aplicadas ao PDF gerado: a de **abertura**
(``user``), que protege a leitura, e a de **dono** (``owner``), que protege as
permissões. O módulo é a única fonte dos valores: ele resolve listas de senhas
e padrões vindos de um YAML (``--password-config``), gera valores aleatórios
com ``secrets`` e valida o resultado. Os valores nunca são registrados em
logs, auditoria nem mensagens de erro: apenas rótulos e comprimentos.

O YAML tem quatro seções (todas opcionais)::

    defaults:
      length: 16              # 8..128
      alphabet: "[a-z0-9]"    # opcional; suporta classes entre colchetes
      owner: true             # gerar senha de dono por padrão
      user_length: 20         # opcionais: override por tipo
      owner_length: 20
      user_alphabet: "..."
      owner_alphabet: "..."
    passwords:                # listas literais, uma por PDF, em ordem
      user: [senha-um, senha-dois]
      owner: [...]
    patterns:                 # modelos: {seq} {year} {month} {day} {doc} {random[x]}
      user: ["{year}-{seq:03d}-{random}"]
      owner: ["dono-{seq:03d}-{random[lower]}"]
    columns:                  # nomes de colunas do CSV (--password-from-csv)
      user: senha_abertura
      owner: senha_dono
"""

from __future__ import annotations

import csv
import io
import re
import secrets
import string
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from pdfstamp.errors import PasswordConfigError
from pdfstamp.security import resolve_safe_path

DEFAULT_ALPHABET = string.ascii_letters + string.digits
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128
DEFAULT_PASSWORD_LENGTH = 16
DEFAULT_RANDOM_CHARS = 8

_SETTINGS_SECTIONS = frozenset({"defaults", "passwords", "patterns", "columns"})
_POOL_KEYS = frozenset({"user", "owner"})
_DEFAULTS_KEYS = frozenset(
    {
        "length",
        "alphabet",
        "owner",
        "random_chars",
        "user_length",
        "owner_length",
        "user_alphabet",
        "owner_alphabet",
    }
)
_COLUMNS_KEYS = frozenset({"user", "owner"})
_TYPES = ("user", "owner")
_TYPE_LABELS = {"user": "abertura", "owner": "dono"}
_CLASS = re.compile(r"\[([^\]]*)\]")
_TOKEN = re.compile(r"\{(?P<token>[A-Za-z_][A-Za-z0-9_]*(?:\[[^\[\]]*\])?(?::[^{}]*)?)\}")

#: Rótulos usados nas mensagens de esgotamento de pool ("a lista ... acabou").
_EXHAUSTION_LABELS = {"user": "lista de senhas", "owner": "lista de dono acabou"}


def random_string(length: int, alphabet: str) -> str:
    """Gera uma string criptograficamente aleatória do comprimento dado."""
    if not alphabet:
        raise PasswordConfigError("O alfabeto de senhas está vazio.")
    if length < 0:
        raise PasswordConfigError("O comprimento de senha é negativo.")
    return "".join(secrets.choice(alphabet) for _ in range(length))


def validate_password(value: str, label: str = "abertura") -> str:
    """Valida uma senha e devolve o valor normalizado.

    O valor nunca aparece na mensagem de erro; apenas o rótulo
    (``abertura``/``dono``) e o problema.
    """
    if not value or not value.strip():
        raise PasswordConfigError(f"A senha de {label} está vazia.")
    if len(value) < MIN_PASSWORD_LENGTH:
        raise PasswordConfigError(
            f"A senha de {label} tem tamanho menor que {MIN_PASSWORD_LENGTH}."
        )
    if len(value) > MAX_PASSWORD_LENGTH:
        raise PasswordConfigError(
            f"A senha de {label} tem tamanho maior que {MAX_PASSWORD_LENGTH}."
        )
    return value


@dataclass(frozen=True)
class PasswordContext:
    """Valores interpoláveis em padrões: sequência e nome do documento."""

    seq: int = 1
    doc: str = ""


@dataclass(frozen=True)
class PasswordAssignment:
    """As duas senhas de um PDF de saída; ``owner`` vazio quando desativado."""

    user: str
    owner: str = ""


_TEMPLATE_VARS = frozenset({"seq", "doc", "year", "month", "day"})


def expand_template(
    template: str,
    context: PasswordContext,
    *,
    random_chars: int = DEFAULT_RANDOM_CHARS,
) -> str:
    """Interpola ``{seq}``/``{year}``/``{month}``/``{day}``/``{doc}``/``{random[x]}``.

    Especificações de formato estilo Python são aceitas (``{seq:03d}``).
    ``{random}`` aceita subconjuntos entre colchetes: ``digits``, ``lower`` e
    ``upper``. As marcas de data usam a data local de hoje.
    """

    def replace(match: re.Match[str]) -> str:
        token = match.group("token")
        head, _, spec = token.partition(":")
        name, _, subset = head.partition("[")
        if subset:
            return _expand_subset(token, name, subset, spec, random_chars)
        if name == "random":
            if spec:
                raise PasswordConfigError(f"Especificação inválida ':{spec}' no padrão de senha.")
            return random_string(random_chars, DEFAULT_ALPHABET)
        value = _template_value(name, context)
        if spec:
            try:
                return format(value, spec)
            except (ValueError, TypeError) as exc:
                raise PasswordConfigError(
                    f"Especificação inválida ':{spec}' no padrão de senha."
                ) from exc
        return str(value)

    return _TOKEN.sub(replace, template)


def _expand_subset(
    token: str,
    name: str,
    subset: str,
    spec: str,
    random_chars: int,
) -> str:
    """Trata ``{random[digits]}`` e rejeita colchetes em outras variáveis."""
    if spec or not subset.endswith("]"):
        raise PasswordConfigError(f"Especificação inválida '{{{token}}}' no padrão de senha.")
    if name != "random":
        raise PasswordConfigError(
            f"Variável desconhecida no padrão de senha: '{name}'. "
            f"Variáveis válidas: {', '.join(sorted(_TEMPLATE_VARS | {'random'}))}."
        )
    return random_string(random_chars, _random_alphabet(subset[:-1]))


def _template_value(name: str, context: PasswordContext) -> Any:
    if name == "seq":
        return context.seq
    if name == "doc":
        return context.doc
    if name in {"year", "month", "day"}:
        return getattr(date.today(), name)
    known = ", ".join(sorted(_TEMPLATE_VARS | {"random"}))
    raise PasswordConfigError(
        f"Variável desconhecida no padrão de senha: '{name}'. Variáveis válidas: {known}."
    )


def _random_alphabet(kind: str) -> str:
    match kind:
        case "digits":
            return string.digits
        case "lower":
            return string.ascii_lowercase
        case "upper":
            return string.ascii_uppercase
        case _:
            raise PasswordConfigError(
                f"Subconjunto inválido em '{{random[{kind}]}}': use digits, lower ou upper."
            )


def _expand_alphabet(declared: str) -> str:
    """Expande classes ``[a-z0-9]`` e caracteres soltos em um alfabeto plano."""
    expanded: list[str] = []
    for chunk in _CLASS.findall(declared):
        i = 0
        while i < len(chunk):
            if i + 2 < len(chunk) and chunk[i + 1] == "-" and chunk[i + 2] != "]":
                start, end = ord(chunk[i]), ord(chunk[i + 2])
                if start > end:
                    raise PasswordConfigError("Intervalo invertido no alfabeto de senhas.")
                expanded.extend(chr(code) for code in range(start, end + 1))
                i += 3
            else:
                expanded.append(chunk[i])
                i += 1
    expanded.extend(_CLASS.sub("", declared))
    alphabet = "".join(dict.fromkeys(expanded))
    if len(alphabet) < 2:
        raise PasswordConfigError(
            "O alfabeto de senhas precisa de pelo menos dois caracteres distintos."
        )
    return alphabet


class _Pool:
    """Lista indexada de senhas/padrões com cursor e esgotamento explícito."""

    def __init__(self, kind: str, items: Sequence[str]) -> None:
        self.kind = kind
        self.items: tuple[str, ...] = tuple(items)
        self._index = 0

    def __bool__(self) -> bool:
        return bool(self.items)

    def peek(self) -> str | None:
        """Próximo item sem consumir; ``None`` quando a lista acabou."""
        if self._index >= len(self.items):
            return None
        return self.items[self._index]

    def advance(self) -> None:
        self._index += 1

    def exhausted(self) -> PasswordConfigError:
        if self.kind == "owner":
            return PasswordConfigError("A lista de dono acabou para a senha de dono.")
        return PasswordConfigError(
            f"A {_EXHAUSTION_LABELS[self.kind]} acabou para a senha de {_TYPE_LABELS[self.kind]}."
        )


class PasswordGenerator:
    """Resolve senhas de abertura/dono a partir do YAML normalizado.

    Precedência por tipo: pool literal (``passwords``), padrão (``patterns``)
    e, por fim, geração aleatória com ``secrets`` usando os ``defaults``.
    pools são consumidos em ordem; uma posição inválida é pulada (e consumida)
    na atribuição, com o erro apontando o item.
    """

    def __init__(self, settings: Mapping[str, Any] | None = None) -> None:
        defaults = dict((settings or {}).get("defaults", {}))
        self.defaults = defaults
        self.columns = dict((settings or {}).get("columns", {}))
        self._random_chars = int(defaults.get("random_chars", DEFAULT_RANDOM_CHARS))
        self._default_owner = bool(defaults.get("owner", True))
        # ``defaults.user``/``defaults.owner`` também são o booleano de ativação
        # (True quando --protect vem sem YAML), então um bool nunca vira pool.
        self.pools = {
            kind: _Pool(
                kind,
                items if isinstance(items := defaults.get(key, ()), (list, tuple)) else (),
            )
            for kind, key in (("user", "user"), ("owner", "owner_pool"))
        }
        self.patterns = {kind: _Pool(kind, defaults.get(f"{kind}_patterns", ())) for kind in _TYPES}

    @classmethod
    def from_settings(cls, settings: Mapping[str, Any]) -> PasswordGenerator:
        return cls(settings)

    @classmethod
    def from_yaml(cls, path: Path) -> PasswordGenerator:
        return cls(load_password_settings(path))

    @property
    def generates_owner_by_default(self) -> bool:
        return self._default_owner

    def assign(
        self,
        context: PasswordContext,
        *,
        user: str | None = None,
        owner: str | None = None,
        include_owner: bool | None = None,
    ) -> PasswordAssignment:
        """Resolve as duas senhas de um documento.

        Valores explícitos (flags/CSV) têm precedência sobre pools/padrões.
        ``include_owner`` controla se a senha de dono é gerada quando não foi
        fornecida; quando omitido, vale ``defaults.owner``.
        """
        user_password = self._resolve("user", context, user)
        owner_password = ""
        if owner == "":
            # "" explícito (--no-owner-password) vence pools e defaults
            return PasswordAssignment(user=user_password, owner="")  # noqa: B105 - supressão, não senha embutida
        if owner:
            owner_password = validate_password(owner, _TYPE_LABELS["owner"])
        else:
            wanted = include_owner if include_owner is not None else self._default_owner
            if wanted or self.pools["owner"]:
                # uma lista de dono em ``passwords.owner`` força a atribuição
                # mesmo com ``defaults.owner`` desativado
                owner_password = self._resolve("owner", context, None)
        return PasswordAssignment(user=user_password, owner=owner_password)

    def assign_csv_row(self, row: Mapping[str, str], seq: int) -> PasswordAssignment:
        """Resolve as senhas de uma linha do CSV de destinatários.

        As colunas vêm de ``columns`` no YAML. Uma coluna configurada e
        ausente da linha é erro; sem coluna configurada, o valor é resolvido
        pelos pools/padrões/aleatório.
        """
        context = PasswordContext(seq=seq, doc=row.get("file", ""))
        user = self._from_row(row, "user")
        owner_column = self.columns.get("owner")
        if owner_column and owner_column in row:
            return self.assign(context, user=user, owner=self._from_row(row, "owner"))
        return self.assign(context, user=user)

    def _from_row(self, row: Mapping[str, str], kind: str) -> str | None:
        column = self.columns.get(kind)
        if not column:
            return None
        value = (row.get(column) or "").strip()
        if not value:
            raise PasswordConfigError(
                f"A linha do CSV não tem valor para a coluna '{column}' "
                f"(senha de {_TYPE_LABELS[kind]})."
            )
        return validate_password(value, _TYPE_LABELS[kind])

    def _resolve(self, kind: str, context: PasswordContext, explicit: str | None) -> str:
        label = _TYPE_LABELS[kind]
        if explicit:
            return validate_password(explicit, label)
        pool = self.pools[kind]
        if pool:
            item = pool.peek()
            if item is None:
                raise pool.exhausted()
            # posição inválida é consumida antes de validar: a próxima
            # atribuição segue para o item seguinte (D16)
            pool.advance()
            return validate_password(item, label)
        pattern_pool = self.patterns[kind]
        if pattern_pool:
            item = pattern_pool.peek()
            if item is None:
                raise pool_exhausted_for(pattern_pool, kind)
            password = validate_password(
                expand_template(item, context, random_chars=self.length_for(kind)),
                label,
            )
            pattern_pool.advance()
            return password
        return random_string(self.length_for(kind), self.alphabet_for(kind))

    def length_for(self, kind: str) -> int:
        value = self.defaults.get(f"{kind}_length")
        if value is None:
            value = self.defaults.get("length", DEFAULT_PASSWORD_LENGTH)
        return int(value)

    def alphabet_for(self, kind: str) -> str:
        value = self.defaults.get(f"{kind}_alphabet")
        if not value:
            value = self.defaults.get("alphabet", DEFAULT_ALPHABET)
        return str(value)


def pool_exhausted_for(pool: _Pool, kind: str) -> PasswordConfigError:
    """Erro de esgotamento para um pool de padrões (mesma semântica de ``_Pool``)."""
    return pool.exhausted()


def _empty_defaults(kind: str) -> dict[str, Any]:
    return {"length": 0, "alphabet": "", "patterns": [], kind: []}


def _defaults_section(defaults: Mapping[str, Any]) -> dict[str, Any]:
    unknown = set(defaults) - _DEFAULTS_KEYS
    if unknown:
        raise PasswordConfigError(
            f"Opções desconhecidas em 'defaults': {', '.join(sorted(map(str, unknown)))}."
        )
    normalized: dict[str, Any] = {
        "length": DEFAULT_PASSWORD_LENGTH,
        "alphabet": DEFAULT_ALPHABET,
        "owner": True,
        "random_chars": DEFAULT_RANDOM_CHARS,
        "user_length": None,
        "owner_length": None,
        "user_alphabet": None,
        "owner_alphabet": None,
        "user_patterns": [],
        "owner_patterns": [],
        # espelhos das listas literais de ``passwords`` (a chave
        # ``owner`` continua sendo o booleano de ativação)
        "user": [],
        "owner_pool": [],
    }
    if "length" in defaults:
        normalized["length"] = _validate_length(defaults["length"], "length")
    if "alphabet" in defaults:
        normalized["alphabet"] = _validate_alphabet(defaults["alphabet"])
    if "owner" in defaults:
        owner = defaults["owner"]
        if not isinstance(owner, bool):
            raise PasswordConfigError("A opção 'defaults.owner' deve ser um valor booleano.")
        normalized["owner"] = owner
    if "random_chars" in defaults:
        normalized["random_chars"] = _validate_length(defaults["random_chars"], "random_chars")
    for kind in _TYPES:
        length_key = f"{kind}_length"
        alphabet_key = f"{kind}_alphabet"
        if length_key in defaults:
            normalized[length_key] = _validate_length(defaults[length_key], length_key)
        if alphabet_key in defaults:
            normalized[alphabet_key] = _validate_alphabet(defaults[alphabet_key])
    return normalized


def _validate_length(value: Any, option: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise PasswordConfigError(f"A opção 'defaults.{option}' deve ser um inteiro.")
    if not MIN_PASSWORD_LENGTH <= value <= MAX_PASSWORD_LENGTH:
        raise PasswordConfigError(
            f"A opção 'defaults.{option}' deve estar entre "
            f"{MIN_PASSWORD_LENGTH} e {MAX_PASSWORD_LENGTH}."
        )
    return int(value)


def _validate_alphabet(value: Any) -> str:
    if not isinstance(value, str):
        raise PasswordConfigError("O alfabeto de senhas deve ser uma string.")
    return _expand_alphabet(value)


def _pool_section(raw: Mapping[str, Any], section: str) -> dict[str, list[str]]:
    """Valida ``passwords``/``patterns`` e devolve as listas planas."""
    source = raw.get(section)
    if source is None:
        return {}
    if not isinstance(source, Mapping):
        raise PasswordConfigError(
            f"A seção '{section}' deve ser um mapeamento com subconjuntos "
            "com chaves: 'user' e 'owner'."
        )
    unknown = set(source) - _POOL_KEYS
    if unknown:
        raise PasswordConfigError(
            f"Seção '{section}' só aceita subconjunto de senhas 'user' e "
            f"'owner'; encontrado: {', '.join(sorted(map(str, unknown)))}."
        )
    flat: dict[str, list[str]] = {}
    for kind in _TYPES:
        if kind not in source:
            continue
        items = source[kind]
        if not isinstance(items, (list, tuple)):
            raise PasswordConfigError(
                f"A lista '{section}.{kind}' deve ser um dos subconjuntos com "
                "chaves 'user' ou 'owner' com uma lista de strings."
            )
        if not items:
            raise PasswordConfigError(f"A lista '{section}.{kind}' está vazia.")
        normalized = [str(item) for item in items]
        if section == "patterns":
            # Valida a estrutura do padrão; o comprimento é checado na atribuição.
            for item in normalized:
                expand_template(item, PasswordContext(seq=1, doc="v.pdf"), random_chars=8)
        # Itens literais inválidos não são rejeitados aqui: a validação de
        # tamanho/conteúdo acontece na atribuição, sem consumir a posição.
        key = kind if section == "passwords" else f"{kind}_patterns"
        flat[key] = normalized
    return flat


def _columns_section(columns_raw: Mapping[str, Any]) -> dict[str, str]:
    unknown = set(columns_raw) - _COLUMNS_KEYS
    if unknown:
        raise PasswordConfigError(
            f"Opções desconhecidas em 'columns': {', '.join(sorted(map(str, unknown)))}."
        )
    columns: dict[str, str] = {}
    for kind in _TYPES:
        if kind not in columns_raw:
            continue
        value = columns_raw[kind]
        if not isinstance(value, str) or not value.strip():
            raise PasswordConfigError(
                f"A coluna 'columns.{kind}' deve ser um nome de coluna não vazio."
            )
        name = value.strip()
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", name):
            raise PasswordConfigError(
                f"A coluna 'columns.{kind}' deve ser um nome de coluna "
                f"simples; encontrado: '{name}'."
            )
        columns[kind] = name
    return columns


def load_password_settings(
    source: Path | str | Mapping[str, Any] | None,
    *,
    base_dir: Path | None = None,
    required_columns: Sequence[str] = (),
) -> dict[str, Any]:
    """Carrega e valida a configuração de senhas.

    Aceita um caminho (com containment de ``file:`` D10), um texto YAML, um
    mapeamento já interpretado (testes) ou ``None`` (tudo padrão). Devolve o
    dicionário plano esperado por :class:`PasswordGenerator`, com as
    sub-seções ``defaults`` e ``columns``.
    """
    if source is None:
        data: Mapping[str, Any] = {}
    elif isinstance(source, Mapping):
        data = source
    else:
        data = _load_yaml(source, base_dir)

    unknown = set(data) - _SETTINGS_SECTIONS
    if unknown:
        raise PasswordConfigError(
            "Seções desconhecidas no arquivo de senhas: "
            f"{', '.join(sorted(map(str, unknown)))}. Use apenas 'defaults', "
            "'passwords', 'patterns' e 'columns'."
        )

    defaults = _defaults_section(_mapping_section(data.get("defaults"), "defaults"))
    pools = _pool_section(data, "passwords")
    # ``passwords.owner`` é lista e não pode sobrescrever o booleano
    # ``defaults.owner``: vai para ``owner_pool``; ``passwords.user``
    # permanece espelhado em ``defaults.user``
    defaults["owner_pool"] = pools.pop("owner", [])
    default_owner = defaults["owner"]
    defaults.update(pools)
    # restaurado depois do update: a lista ``passwords.user`` também entra em
    # ``defaults`` mas o booleano ``owner`` continua intocado (D16)
    defaults["owner"] = default_owner
    defaults.update(_pool_section(data, "patterns"))
    columns = _columns_section(_mapping_section(data.get("columns"), "columns"))

    missing = set(required_columns) - set(columns)
    if missing:
        raise PasswordConfigError(
            "O arquivo de configuração de senhas precisa definir as colunas "
            f"{', '.join(sorted(missing))} para o lote."
        )
    return {"defaults": defaults, "columns": columns}


def _load_yaml(source: Path | str, base_dir: Path | None) -> Mapping[str, Any]:
    text: str
    if isinstance(source, Path):
        text = _read_password_file(source, base_dir)
    else:
        text = source
    try:
        loaded = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise PasswordConfigError(
            f"O arquivo de configuração de senhas é YAML inválido: {exc}"
        ) from exc
    if loaded is None:
        return {}
    if not isinstance(loaded, Mapping):
        raise PasswordConfigError(
            "O arquivo de configuração de senhas deve ser um mapeamento YAML."
        )
    return loaded


def _mapping_section(value: Any, section: str) -> Mapping[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise PasswordConfigError(
            f"A seção '{section}' do arquivo de senhas deve ser um mapeamento."
        )
    return value


def _read_password_file(path: Path, base_dir: Path | None) -> str:
    if path.is_absolute():
        resolved = path.resolve()
        if not resolved.is_file():
            raise PasswordConfigError("O arquivo de senhas não foi encontrado.")
    else:
        resolved = resolve_safe_path(str(path), base_dir if base_dir is not None else Path.cwd())
        if not resolved.is_file():
            raise PasswordConfigError("O arquivo de senhas não foi encontrado.")
    return resolved.read_text(encoding="utf-8")


def iter_csv_password_rows(
    path: Path, *, base_dir: Path | None = None
) -> Iterator[tuple[int, dict[str, str]]]:
    """Itera ``(linha, {coluna: valor})`` de um CSV de senhas (BOM tolerado).

    A primeira linha deve ser um cabeçalho com ``file``; linhas com arquivo
    vazio são ignoradas.
    """
    if path.is_absolute():
        resolved = path.resolve()
        if not resolved.is_file():
            raise PasswordConfigError("O CSV de senhas não foi encontrado.")
    else:
        resolved = resolve_safe_path(str(path), base_dir if base_dir is not None else Path.cwd())
        if not resolved.is_file():
            raise PasswordConfigError("O CSV de senhas não foi encontrado.")
    with resolved.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or "file" not in reader.fieldnames:
            raise PasswordConfigError(
                "O CSV de senhas precisa de um cabeçalho com a coluna 'file'."
            )
        for line, row in enumerate(reader, 2):
            if not (row.get("file") or "").strip():
                continue
            yield line, {(key or ""): (value or "").strip() for key, value in row.items() if key}


# ---------------------------------------------------------------------------
# Relatório e lista de senhas (canal único de entrega dos valores — D16)
# ---------------------------------------------------------------------------

USER_PASSWORD_KEY = "user_password"  # noqa: B105,S105 - nome de coluna, não senha
OWNER_PASSWORD_KEY = "owner_password"  # noqa: B105,S105 - nome de coluna, não senha

#: mesmo escape anti CSV-injection do manifesto de lote (D10)
_LIST_UNSAFE_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_safe(value: str) -> str:
    prefixed = value.startswith(_LIST_UNSAFE_PREFIXES)
    return ("'" + value) if prefixed else value


@dataclass(frozen=True)
class PasswordListRow:
    """Uma linha da lista de senhas: documento e as senhas geradas."""

    doc_id: str
    output_name: str
    user_password: str
    owner_password: str = ""


def render_password_list(rows: Sequence[PasswordListRow]) -> str:
    """CSV da lista de senhas (abertura e administradora), com BOM p/ Excel."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["file", "doc_id", USER_PASSWORD_KEY, OWNER_PASSWORD_KEY])
    for row in rows:
        writer.writerow(
            [
                _csv_safe(row.output_name),
                _csv_safe(row.doc_id),
                _csv_safe(row.user_password),
                _csv_safe(row.owner_password),
            ]
        )
    return buffer.getvalue()


def render_password_report(rows: Sequence[PasswordListRow]) -> str:
    """Tabela legível para o terminal: documento, senha de abertura e admin."""
    lines = [
        "",
        "Senhas geradas (canal único de entrega; salve-as agora):",
        f"  {'documento':<48} {'senha de abertura':<24} senha de admin",
    ]
    for row in rows:
        lines.append(f"  {row.output_name:<48} {row.user_password:<24} {row.owner_password or '-'}")
    lines.append("")
    lines.append(
        "  A senha de administradora permite reabrir o PDF sem a de abertura e "
        "trocar as senhas\n  com --protect-password/--owner-password (ver T12/T13)."
    )
    return "\n".join(lines)
