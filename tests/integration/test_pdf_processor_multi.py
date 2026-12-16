import pytest
from pypdf import PdfReader

from pdfstamp.core.models import (
    FixedPosition,
    ImageStampSpec,
    PageSelection,
    ResolvedImageStamp,
    ResolvedTextStamp,
    TextStampSpec,
)
from pdfstamp.core.pdf_processor import StampOptions, stamp_multi
from pdfstamp.errors import UsageError


def test_stamp_multi_rejects_empty_stamp_list(make_pdf, tmp_path):
    input_pdf = make_pdf(page_count=1)
    output_pdf = tmp_path / "output.pdf"

    with pytest.raises(UsageError):
        stamp_multi(input_pdf, output_pdf, [])


def test_stamp_multi_combines_text_and_image_on_same_document(make_pdf, make_png, tmp_path):
    input_pdf = make_pdf(page_count=3)
    png_path = make_png()
    output_pdf = tmp_path / "output.pdf"

    text_stamp = ResolvedTextStamp(
        spec=TextStampSpec(text="TODAS_PAGINAS", position=FixedPosition(x=100, y=100))
    )
    image_stamp = ResolvedImageStamp(
        spec=ImageStampSpec(
            pages=PageSelection.specific_pages((1, 3)), position=FixedPosition(x=300, y=300)
        ),
        image_path=png_path,
    )

    total = stamp_multi(input_pdf, output_pdf, [text_stamp, image_stamp])

    assert total == 3 + 2
    reader = PdfReader(str(output_pdf))
    assert len(reader.pages) == 3
    for index, page in enumerate(reader.pages):
        assert "TODAS_PAGINAS" in page.extract_text()
        has_image = "/XObject" in page.get("/Resources", {})
        assert has_image == (index in (0, 2))


def test_stamp_multi_applies_stamps_in_order_on_the_same_page(make_pdf, tmp_path):
    input_pdf = make_pdf(page_count=1)
    output_pdf = tmp_path / "output.pdf"

    first = ResolvedTextStamp(
        spec=TextStampSpec(text="PRIMEIRO", position=FixedPosition(x=50, y=50))
    )
    second = ResolvedTextStamp(
        spec=TextStampSpec(text="SEGUNDO", position=FixedPosition(x=50, y=100))
    )

    stamp_multi(input_pdf, output_pdf, [first, second])

    reader = PdfReader(str(output_pdf))
    text = reader.pages[0].extract_text()
    assert "PRIMEIRO" in text
    assert "SEGUNDO" in text


def test_stamp_multi_applies_metadata_from_options(make_pdf, tmp_path):
    input_pdf = make_pdf(page_count=1)
    output_pdf = tmp_path / "output.pdf"
    stamp = ResolvedTextStamp(spec=TextStampSpec(text="X", position=FixedPosition(x=50, y=50)))

    stamp_multi(input_pdf, output_pdf, [stamp], StampOptions(metadata={"AuditID": "abc123"}))

    reader = PdfReader(str(output_pdf))
    assert reader.metadata["/AuditID"] == "abc123"


def test_stamp_multi_preserves_original_metadata_when_none_provided(make_pdf, tmp_path):
    input_pdf = make_pdf(page_count=1)
    output_pdf = tmp_path / "output.pdf"
    stamp = ResolvedTextStamp(spec=TextStampSpec(text="X", position=FixedPosition(x=50, y=50)))

    original_reader = PdfReader(str(input_pdf))
    original_author = original_reader.metadata["/Author"]

    stamp_multi(input_pdf, output_pdf, [stamp])

    reader = PdfReader(str(output_pdf))
    assert reader.metadata["/Author"] == original_author
