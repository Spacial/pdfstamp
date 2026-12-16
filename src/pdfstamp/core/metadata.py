"""Parsing e aplicação de metadados customizados de rastreabilidade."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from pypdf import PdfWriter

from pdfstamp.core.presets import CLASSIFICATION_METADATA_KEY
from pdfstamp.core.templating import ensure_known_placeholders, render_template
from pdfstamp.errors import UsageError

_KEY_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,99}$")
_MAX_VALUE_LENGTH = 1000
_CONTROL_CHARACTERS_PATTERN = re.compile(r"[\x00-\x1f\x7f]")
_KEY_VALUE_SEPARATOR = "="
# Chaves escritas pelo próprio pdfstamp (--trace, --classification): aceitá-las
# via --metadata permitiria forjar um rastro de auditoria.
GENERATED_KEY_PREFIX = "PdfStamp"


def parse_metadata_pairs(pairs: Sequence[str]) -> dict[str, str]:
    """Converte pares `"Chave=Valor"` (vindos da CLI) num dict validado.

    Chaves devem começar com uma letra e conter só letras, dígitos, `_` ou
    `-` (até 100 caracteres); valores não podem exceder 1000 caracteres nem
    conter caracteres de controle. Rejeita chaves repetidas.
    """
    metadata: dict[str, str] = {}
    for pair in pairs:
        key, value = _parse_single_pair(pair)
        if key in metadata:
            raise UsageError(f"Metadado repetido: '{key}'.")
        metadata[key] = value
    return metadata


def _parse_single_pair(pair: str) -> tuple[str, str]:
    if _KEY_VALUE_SEPARATOR not in pair:
        raise UsageError(f"Metadado inválido: '{pair}'. Use o formato 'Chave=Valor'.")
    key, _, value = pair.partition(_KEY_VALUE_SEPARATOR)
    if not _KEY_PATTERN.match(key):
        raise UsageError(
            f"Chave de metadado inválida: '{key}'. Use apenas letras, dígitos, "
            f"'_' ou '-', começando com uma letra (máx. 100 caracteres)."
        )
    if key.startswith(GENERATED_KEY_PREFIX) or key == CLASSIFICATION_METADATA_KEY:
        raise UsageError(
            f"O metadado '{key}' é gerado pelo pdfstamp (--trace/--classification) "
            "e não pode ser informado com --metadata."
        )
    if len(value) > _MAX_VALUE_LENGTH:
        raise UsageError(f"Valor do metadado '{key}' excede {_MAX_VALUE_LENGTH} caracteres.")
    if _CONTROL_CHARACTERS_PATTERN.search(value):
        raise UsageError(f"Valor do metadado '{key}' contém caracteres de controle não permitidos.")
    return key, value


def ensure_metadata_templates_are_known(
    metadata: Mapping[str, str], variables: Mapping[str, str]
) -> None:
    """Falha cedo se algum valor de metadado usa variável indisponível.

    Metadados valem para o documento inteiro, então só enxergam variáveis de
    documento — `{page}` não faz sentido aqui e é rejeitado.
    """
    for key, value in metadata.items():
        ensure_known_placeholders(value, variables.keys(), f"metadado '{key}'")


def render_metadata(metadata: Mapping[str, str], variables: Mapping[str, str]) -> dict[str, str]:
    """Substitui `{variaveis}` nos valores de `metadata`."""
    return {key: render_template(value, variables) for key, value in metadata.items()}


def apply_metadata(writer: PdfWriter, metadata: Mapping[str, str]) -> None:
    """Aplica `metadata` ao `writer`, mesclando com os metadados existentes."""
    if not metadata:
        return
    writer.add_metadata({f"/{key}": value for key, value in metadata.items()})
