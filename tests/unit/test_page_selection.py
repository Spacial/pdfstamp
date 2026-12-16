import pytest

from pdfstamp.core.models import PageSelection
from pdfstamp.core.page_selection import parse_page_selection, resolve_pages
from pdfstamp.errors import PageSelectionError, UsageError


def test_parse_page_selection_all_keyword_is_case_insensitive():
    assert parse_page_selection("ALL").is_all is True


def test_parse_page_selection_single_number():
    assert parse_page_selection("3").page_numbers == (3,)


def test_parse_page_selection_comma_separated_list():
    assert parse_page_selection("1,3,5").page_numbers == (1, 3, 5)


def test_parse_page_selection_range_expands_inclusive():
    assert parse_page_selection("1-3").page_numbers == (1, 2, 3)


def test_parse_page_selection_mixes_ranges_and_single_numbers():
    assert parse_page_selection("1-3,7").page_numbers == (1, 2, 3, 7)


def test_parse_page_selection_deduplicates_preserving_first_occurrence():
    assert parse_page_selection("1,2,1,3-4").page_numbers == (1, 2, 3, 4)


@pytest.mark.parametrize("raw", ["", "abc", "1,,2", "1-", "-3", "0", "3-1"])
def test_parse_page_selection_rejects_invalid_input(raw):
    with pytest.raises(UsageError):
        parse_page_selection(raw)


def test_resolve_pages_all_returns_every_zero_indexed_page():
    selection = PageSelection.all_pages()

    assert resolve_pages(selection, total_pages=3) == [0, 1, 2]


def test_resolve_pages_specific_converts_to_zero_indexed():
    selection = PageSelection.specific_pages((1, 3))

    assert resolve_pages(selection, total_pages=3) == [0, 2]


def test_resolve_pages_rejects_page_number_beyond_total():
    selection = PageSelection.specific_pages((5,))

    with pytest.raises(PageSelectionError):
        resolve_pages(selection, total_pages=3)


def test_resolve_pages_rejects_document_with_no_pages():
    with pytest.raises(PageSelectionError):
        resolve_pages(PageSelection.all_pages(), total_pages=0)
