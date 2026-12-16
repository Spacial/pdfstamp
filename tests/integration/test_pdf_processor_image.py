import random
import stat

import pytest
from pypdf import PdfReader

from pdfstamp.core.models import FixedPosition, ImageStampSpec, PageSelection, RandomPosition
from pdfstamp.core.pdf_processor import stamp_image
from pdfstamp.errors import InvalidImageError, UnsafeSvgError


def test_stamp_image_stamps_single_selected_page(make_pdf, make_png, tmp_path):
    input_pdf = make_pdf(page_count=3)
    png_path = make_png()
    output_pdf = tmp_path / "output.pdf"
    spec = ImageStampSpec(
        pages=PageSelection.specific_pages((2,)), position=FixedPosition(x=100, y=100)
    )

    stamped_count = stamp_image(input_pdf, output_pdf, png_path, spec)

    assert stamped_count == 1
    reader = PdfReader(str(output_pdf))
    assert len(reader.pages) == 3
    assert "/XObject" not in reader.pages[0].get("/Resources", {})
    assert "/XObject" in reader.pages[1]["/Resources"]
    assert "/XObject" not in reader.pages[2].get("/Resources", {})


def test_stamp_image_stamps_all_pages_by_default(make_pdf, make_png, tmp_path):
    input_pdf = make_pdf(page_count=3)
    png_path = make_png()
    output_pdf = tmp_path / "output.pdf"
    spec = ImageStampSpec(position=FixedPosition(x=100, y=100))

    stamped_count = stamp_image(input_pdf, output_pdf, png_path, spec)

    assert stamped_count == 3
    reader = PdfReader(str(output_pdf))
    for page in reader.pages:
        assert "/XObject" in page["/Resources"]


def test_stamp_image_works_with_svg(make_pdf, make_svg, tmp_path):
    input_pdf = make_pdf(page_count=1)
    svg_path = make_svg()
    output_pdf = tmp_path / "output.pdf"
    spec = ImageStampSpec(position=FixedPosition(x=100, y=100))

    stamped_count = stamp_image(input_pdf, output_pdf, svg_path, spec)

    assert stamped_count == 1
    reader = PdfReader(str(output_pdf))
    assert len(reader.pages) == 1


def test_stamp_image_output_file_has_owner_only_permissions(make_pdf, make_png, tmp_path):
    input_pdf = make_pdf(page_count=1)
    png_path = make_png()
    output_pdf = tmp_path / "output.pdf"
    spec = ImageStampSpec(position=FixedPosition(x=100, y=100))

    stamp_image(input_pdf, output_pdf, png_path, spec)

    assert stat.S_IMODE(output_pdf.stat().st_mode) == 0o600


def test_stamp_image_random_position_is_deterministic_with_injected_rng(
    make_pdf, make_png, tmp_path
):
    input_pdf = make_pdf(page_count=2)
    png_path = make_png()
    spec = ImageStampSpec(position=RandomPosition(margin=20.0))

    output_a = tmp_path / "a.pdf"
    stamp_image(input_pdf, output_a, png_path, spec, rng=random.Random(7))
    output_b = tmp_path / "b.pdf"
    stamp_image(input_pdf, output_b, png_path, spec, rng=random.Random(7))

    assert output_a.read_bytes() == output_b.read_bytes()


def test_stamp_image_raises_for_malicious_svg(make_pdf, make_malicious_svg, tmp_path):
    input_pdf = make_pdf(page_count=1)
    evil_svg = make_malicious_svg()
    output_pdf = tmp_path / "output.pdf"
    spec = ImageStampSpec(position=FixedPosition(x=10, y=10))

    with pytest.raises(UnsafeSvgError):
        stamp_image(input_pdf, output_pdf, evil_svg, spec)
    assert not output_pdf.exists()


def test_stamp_image_raises_for_unsupported_image_format(make_pdf, tmp_path):
    input_pdf = make_pdf(page_count=1)
    bogus = tmp_path / "bogus.bin"
    bogus.write_bytes(b"not an image")
    output_pdf = tmp_path / "output.pdf"
    spec = ImageStampSpec(position=FixedPosition(x=10, y=10))

    with pytest.raises(InvalidImageError):
        stamp_image(input_pdf, output_pdf, bogus, spec)
