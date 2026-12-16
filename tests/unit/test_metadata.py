import pytest
from pypdf import PdfReader, PdfWriter

from pdfstamp.core.metadata import apply_metadata, parse_metadata_pairs
from pdfstamp.errors import UsageError


def test_parse_metadata_pairs_returns_empty_dict_for_no_pairs():
    assert parse_metadata_pairs([]) == {}


def test_parse_metadata_pairs_parses_single_pair():
    assert parse_metadata_pairs(["AuditID=abc123"]) == {"AuditID": "abc123"}


def test_parse_metadata_pairs_parses_multiple_pairs():
    result = parse_metadata_pairs(["AuditID=abc123", "StampedBy=spacial"])

    assert result == {"AuditID": "abc123", "StampedBy": "spacial"}


def test_parse_metadata_pairs_value_can_contain_equals_sign():
    assert parse_metadata_pairs(["Formula=a=b"]) == {"Formula": "a=b"}


def test_parse_metadata_pairs_allows_empty_value():
    assert parse_metadata_pairs(["Note="]) == {"Note": ""}


def test_parse_metadata_pairs_rejects_pair_without_separator():
    with pytest.raises(UsageError):
        parse_metadata_pairs(["NoSeparator"])


def test_parse_metadata_pairs_rejects_duplicate_key():
    with pytest.raises(UsageError):
        parse_metadata_pairs(["A=1", "A=2"])


@pytest.mark.parametrize(
    "key",
    ["", "1StartsWithDigit", "has space", "has/slash", "has.dot", "-startsWithDash"],
)
def test_parse_metadata_pairs_rejects_invalid_key_format(key):
    with pytest.raises(UsageError):
        parse_metadata_pairs([f"{key}=value"])


def test_parse_metadata_pairs_rejects_key_over_max_length():
    long_key = "A" * 101
    with pytest.raises(UsageError):
        parse_metadata_pairs([f"{long_key}=value"])


def test_parse_metadata_pairs_accepts_key_at_max_length():
    key = "A" * 100
    assert parse_metadata_pairs([f"{key}=value"]) == {key: "value"}


def test_parse_metadata_pairs_rejects_value_over_max_length():
    long_value = "x" * 1001
    with pytest.raises(UsageError):
        parse_metadata_pairs([f"Key={long_value}"])


def test_parse_metadata_pairs_rejects_control_characters_in_value():
    with pytest.raises(UsageError):
        parse_metadata_pairs(["Key=has\x00null"])


def test_parse_metadata_pairs_rejects_newline_in_value():
    with pytest.raises(UsageError):
        parse_metadata_pairs(["Key=line1\nline2"])


def test_apply_metadata_does_nothing_for_empty_dict(make_pdf):
    reader = PdfReader(str(make_pdf(page_count=1)))
    writer = PdfWriter(clone_from=reader)
    original_metadata = dict(writer.metadata or {})

    apply_metadata(writer, {})

    assert dict(writer.metadata or {}) == original_metadata


def test_apply_metadata_merges_custom_fields_without_dropping_existing(make_pdf):
    reader = PdfReader(str(make_pdf(page_count=1)))
    writer = PdfWriter(clone_from=reader)

    apply_metadata(writer, {"AuditID": "abc123"})

    metadata = dict(writer.metadata or {})
    assert metadata["/AuditID"] == "abc123"
    assert "/Producer" in metadata


def test_apply_metadata_overrides_standard_field(make_pdf):
    reader = PdfReader(str(make_pdf(page_count=1)))
    writer = PdfWriter(clone_from=reader)

    apply_metadata(writer, {"Author": "spacial"})

    assert writer.metadata["/Author"] == "spacial"


@pytest.mark.parametrize("key", ["PdfStampDocID", "PdfStampQualquer", "Classification"])
def test_parse_metadata_pairs_rejects_keys_generated_by_pdfstamp(key):
    with pytest.raises(UsageError, match="gerado pelo pdfstamp"):
        parse_metadata_pairs([f"{key}=forjado"])
