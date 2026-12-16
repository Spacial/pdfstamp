import io

import pytest
from PIL import Image
from pypdf import PdfReader

import pdfstamp.core.image_stamp as image_stamp_module
from pdfstamp.core.geometry import OverlayTarget
from pdfstamp.core.image_stamp import (
    DEFAULT_MAX_DIMENSION_POINTS,
    ValidatedImage,
    detect_and_validate_image,
    measure_image,
    render_image_overlay,
    resolve_target_size,
)
from pdfstamp.core.models import ImageStampSpec
from pdfstamp.errors import InvalidImageError, UnsafeSvgError


def test_detect_and_validate_image_identifies_png(make_png):
    assert detect_and_validate_image(make_png()) == "raster"


def test_detect_and_validate_image_identifies_jpeg(make_jpeg):
    assert detect_and_validate_image(make_jpeg()) == "raster"


def test_detect_and_validate_image_identifies_svg(make_svg):
    assert detect_and_validate_image(make_svg()) == "svg"


def test_detect_and_validate_image_rejects_malicious_svg(make_malicious_svg):
    with pytest.raises(UnsafeSvgError):
        detect_and_validate_image(make_malicious_svg())


def test_detect_and_validate_image_rejects_unsupported_format(tmp_path):
    bogus = tmp_path / "not-an-image.bin"
    bogus.write_bytes(b"\x00\x01\x02\x03not a real image")

    with pytest.raises(InvalidImageError):
        detect_and_validate_image(bogus)


def test_detect_and_validate_image_rejects_truncated_png(tmp_path, make_png):
    valid_png = make_png()
    truncated = tmp_path / "truncated.png"
    truncated.write_bytes(valid_png.read_bytes()[:20])

    with pytest.raises(InvalidImageError):
        detect_and_validate_image(truncated)


def test_detect_and_validate_image_rejects_directory_path(tmp_path):
    directory = tmp_path / "a_directory"
    directory.mkdir()

    with pytest.raises(InvalidImageError):
        detect_and_validate_image(directory)


def test_detect_and_validate_image_rejects_image_exceeding_pixel_limit(monkeypatch, make_png):
    png_path = make_png(size=(80, 40))
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100)

    with pytest.raises(InvalidImageError):
        detect_and_validate_image(png_path)


def test_detect_and_validate_image_rejects_malformed_svg_xml(tmp_path):
    malformed = tmp_path / "malformed.svg"
    malformed.write_text('<svg xmlns="http://www.w3.org/2000/svg"><rect></svg>', encoding="utf-8")

    with pytest.raises(InvalidImageError):
        detect_and_validate_image(malformed)


def test_resolve_target_size_uses_natural_size_when_under_cap():
    assert resolve_target_size(ImageStampSpec(), (80.0, 40.0)) == (80.0, 40.0)


def test_resolve_target_size_caps_oversized_image_preserving_aspect_ratio():
    width, height = resolve_target_size(ImageStampSpec(), (3000.0, 1500.0))

    assert width == DEFAULT_MAX_DIMENSION_POINTS
    assert height == pytest.approx(DEFAULT_MAX_DIMENSION_POINTS / 2)


def test_resolve_target_size_explicit_width_preserves_aspect_ratio():
    width, height = resolve_target_size(ImageStampSpec(width=200.0), (100.0, 50.0))

    assert width == 200.0
    assert height == 100.0


def test_resolve_target_size_explicit_height_preserves_aspect_ratio():
    width, height = resolve_target_size(ImageStampSpec(height=25.0), (100.0, 50.0))

    assert width == 50.0
    assert height == 25.0


def test_resolve_target_size_both_dimensions_explicit_can_distort():
    assert resolve_target_size(ImageStampSpec(width=10.0, height=500.0), (100.0, 50.0)) == (
        10.0,
        500.0,
    )


def test_resolve_target_size_rejects_zero_natural_dimension():
    with pytest.raises(InvalidImageError):
        resolve_target_size(ImageStampSpec(), (0.0, 50.0))


def test_render_image_overlay_produces_single_page_matching_target_size(make_png):
    png_path = make_png()

    overlay_bytes = render_image_overlay(
        ValidatedImage(png_path, "raster"),
        ImageStampSpec(),
        OverlayTarget(page_size=(612.0, 792.0), positions=[(100.0, 100.0)]),
    )

    reader = PdfReader(io.BytesIO(overlay_bytes))
    assert len(reader.pages) == 1
    page = reader.pages[0]
    assert float(page.mediabox.width) == 612.0
    assert float(page.mediabox.height) == 792.0


def test_render_image_overlay_embeds_an_xobject_image_for_raster(make_jpeg):
    jpeg_path = make_jpeg()

    overlay_bytes = render_image_overlay(
        ValidatedImage(jpeg_path, "raster"),
        ImageStampSpec(),
        OverlayTarget(page_size=(612.0, 792.0), positions=[(300.0, 400.0)]),
    )

    reader = PdfReader(io.BytesIO(overlay_bytes))
    resources = reader.pages[0]["/Resources"]
    xobjects = resources["/XObject"]
    assert len(xobjects) == 1


def test_render_image_overlay_works_for_svg(make_svg):
    svg_path = make_svg()

    overlay_bytes = render_image_overlay(
        ValidatedImage(svg_path, "svg"),
        ImageStampSpec(),
        OverlayTarget(page_size=(612.0, 792.0), positions=[(300.0, 400.0)]),
    )

    reader = PdfReader(io.BytesIO(overlay_bytes))
    assert len(reader.pages) == 1


def test_render_image_overlay_applies_rotation_without_error(make_png):
    png_path = make_png()
    spec = ImageStampSpec(rotation_degrees=30.0)

    overlay_bytes = render_image_overlay(
        ValidatedImage(png_path, "raster"),
        spec,
        OverlayTarget(page_size=(612.0, 792.0), positions=[(300.0, 400.0)]),
    )

    reader = PdfReader(io.BytesIO(overlay_bytes))
    assert len(reader.pages) == 1


def test_render_image_overlay_raises_when_svg2rlg_fails_to_parse(monkeypatch, make_svg):
    svg_path = make_svg()

    def _raise(_path: str) -> None:
        raise ValueError("svg parsing exploded")

    monkeypatch.setattr(image_stamp_module, "svg2rlg", _raise)

    with pytest.raises(InvalidImageError):
        render_image_overlay(
            ValidatedImage(svg_path, "svg"),
            ImageStampSpec(),
            OverlayTarget(page_size=(612.0, 792.0), positions=[(100.0, 100.0)]),
        )


def test_render_image_overlay_raises_when_svg2rlg_returns_none(monkeypatch, make_svg):
    svg_path = make_svg()
    monkeypatch.setattr(image_stamp_module, "svg2rlg", lambda _path: None)

    with pytest.raises(InvalidImageError):
        render_image_overlay(
            ValidatedImage(svg_path, "svg"),
            ImageStampSpec(),
            OverlayTarget(page_size=(612.0, 792.0), positions=[(100.0, 100.0)]),
        )


def test_render_image_overlay_respects_explicit_width_and_height(make_png):
    png_path = make_png(size=(80, 40))
    spec = ImageStampSpec(width=200.0, height=100.0)

    overlay_bytes = render_image_overlay(
        ValidatedImage(png_path, "raster"),
        spec,
        OverlayTarget(page_size=(612.0, 792.0), positions=[(300.0, 400.0)]),
    )

    reader = PdfReader(io.BytesIO(overlay_bytes))
    assert len(reader.pages) == 1


@pytest.mark.parametrize("kind_factory", ["make_png", "make_svg"])
def test_render_image_overlay_draws_once_per_position_sharing_one_resource(request, kind_factory):
    image_path = request.getfixturevalue(kind_factory)()
    kind = "raster" if kind_factory == "make_png" else "svg"

    overlay_bytes = render_image_overlay(
        ValidatedImage(image_path, kind),
        ImageStampSpec(),
        OverlayTarget(
            page_size=(612.0, 792.0), positions=[(100.0, 100.0), (300.0, 300.0), (500.0, 500.0)]
        ),
    )

    page = PdfReader(io.BytesIO(overlay_bytes)).pages[0]
    content = page.get_contents().get_data()
    assert content.count(b" cm") >= 3
    if kind == "raster":
        assert len(page["/Resources"]["/XObject"]) == 1
        assert content.count(b" Do") == 3


def test_measure_image_returns_target_size_for_raster(make_png):
    png_path = make_png(size=(80, 40))

    assert measure_image(ValidatedImage(png_path, "raster"), ImageStampSpec(width=40)) == (40, 20)


def test_measure_image_returns_target_size_for_svg(make_svg):
    svg_path = make_svg(width=80, height=40)

    assert measure_image(
        ValidatedImage(svg_path, "svg"), ImageStampSpec(height=20)
    ) == pytest.approx((40, 20))
