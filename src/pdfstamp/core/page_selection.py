"""Resolução e parsing de seleções de páginas."""

from __future__ import annotations

from pdfstamp.core.models import PageSelection
from pdfstamp.errors import PageSelectionError, UsageError

_ALL_KEYWORD = "all"
_RANGE_SEPARATOR = "-"
_LIST_SEPARATOR = ","


def parse_page_selection(raw: str) -> PageSelection:
    """Converte texto vindo da CLI em `PageSelection`.

    Aceita `"all"`, uma lista de números separados por vírgula (`"1,3,5"`)
    ou intervalos (`"1-3,7"`). Números são 1-indexados.
    """
    normalized = raw.strip().lower()
    if normalized == _ALL_KEYWORD:
        return PageSelection.all_pages()

    page_numbers: list[int] = []
    for chunk in normalized.split(_LIST_SEPARATOR):
        chunk = chunk.strip()
        if not chunk:
            raise UsageError(f"Seleção de páginas inválida: '{raw}'.")
        if _RANGE_SEPARATOR in chunk:
            start_text, _, end_text = chunk.partition(_RANGE_SEPARATOR)
            page_numbers.extend(_parse_range(start_text, end_text, raw))
        else:
            page_numbers.append(_parse_single_page(chunk, raw))

    return PageSelection.specific_pages(tuple(dict.fromkeys(page_numbers)))


def _parse_single_page(chunk: str, original: str) -> int:
    try:
        return int(chunk)
    except ValueError as exc:
        raise UsageError(f"Seleção de páginas inválida: '{original}'.") from exc


def _parse_range(start_text: str, end_text: str, original: str) -> list[int]:
    start = _parse_single_page(start_text, original)
    end = _parse_single_page(end_text, original)
    if start > end:
        raise UsageError(f"Intervalo de páginas inválido: '{original}'.")
    return list(range(start, end + 1))


def resolve_pages(selection: PageSelection, total_pages: int) -> list[int]:
    """Resolve uma `PageSelection` em índices de página 0-indexados válidos."""
    if total_pages <= 0:
        raise PageSelectionError("O documento não possui páginas.")

    page_numbers = selection.page_numbers
    if page_numbers is None:
        return list(range(total_pages))

    resolved: set[int] = set()
    for page_number in page_numbers:
        if page_number > total_pages:
            raise PageSelectionError(
                f"Página {page_number} fora do intervalo do documento (1-{total_pages})."
            )
        resolved.add(page_number - 1)
    return sorted(resolved)
