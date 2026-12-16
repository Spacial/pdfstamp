import io

import pytest
from pypdf import PdfReader
from reportlab.pdfbase.pdfmetrics import getAscentDescent, stringWidth

from pdfstamp.core.geometry import OverlayTarget
from pdfstamp.core.models import TextStampSpec
from pdfstamp.core.text_stamp import baseline_origin, measure_text_box, render_text_overlay


def test_render_text_overlay_produces_single_page_matching_target_size():
    spec = TextStampSpec(text="CONFIDENCIAL")

    overlay_bytes = render_text_overlay(
        spec, OverlayTarget(page_size=(612.0, 792.0), positions=[(100.0, 100.0)])
    )

    reader = PdfReader(io.BytesIO(overlay_bytes))
    assert len(reader.pages) == 1
    page = reader.pages[0]
    assert float(page.mediabox.width) == 612.0
    assert float(page.mediabox.height) == 792.0


def test_render_text_overlay_embeds_the_stamped_text():
    spec = TextStampSpec(text="MARCA_UNICA_TESTE")

    overlay_bytes = render_text_overlay(
        spec, OverlayTarget(page_size=(612.0, 792.0), positions=[(100.0, 100.0)])
    )

    reader = PdfReader(io.BytesIO(overlay_bytes))
    extracted = reader.pages[0].extract_text()
    assert "MARCA_UNICA_TESTE" in extracted


def test_render_text_overlay_applies_rotation_without_error():
    spec = TextStampSpec(text="ROTACIONADO", rotation_degrees=45.0)

    overlay_bytes = render_text_overlay(
        spec, OverlayTarget(page_size=(612.0, 792.0), positions=[(300.0, 400.0)])
    )

    reader = PdfReader(io.BytesIO(overlay_bytes))
    assert "ROTACIONADO" in reader.pages[0].extract_text()


def test_render_text_overlay_draws_text_once_per_position():
    spec = TextStampSpec(text="REPETIDO")

    overlay_bytes = render_text_overlay(
        spec,
        OverlayTarget(
            page_size=(612.0, 792.0), positions=[(100.0, 100.0), (300.0, 400.0), (500.0, 700.0)]
        ),
    )

    extracted = PdfReader(io.BytesIO(overlay_bytes)).pages[0].extract_text()
    assert extracted.count("REPETIDO") == 3


def test_measure_text_box_matches_font_metrics_without_background():
    spec = TextStampSpec(text="ABC", font_name="Helvetica", font_size=10)

    width, height = measure_text_box(spec)

    assert width == pytest.approx(stringWidth("ABC", "Helvetica", 10))
    ascent, descent = getAscentDescent("Helvetica", 10)
    assert height == pytest.approx(ascent - descent)


def test_measure_text_box_grows_with_background_padding():
    plain = measure_text_box(TextStampSpec(text="ABC", font_size=10))
    padded = measure_text_box(TextStampSpec(text="ABC", font_size=10, background_color=(0, 0, 0)))

    assert padded[0] > plain[0]
    assert padded[1] > plain[1]


def test_baseline_origin_moves_center_down_to_the_baseline():
    spec = TextStampSpec(text="ABC", font_name="Helvetica", font_size=10)
    ascent, descent = getAscentDescent("Helvetica", 10)

    origin = baseline_origin(spec, (100.0, 200.0))

    assert origin == pytest.approx((100.0, 200.0 - (ascent + descent) / 2))


def test_render_text_overlay_draws_background_before_text():
    spec = TextStampSpec(text="FUNDO", background_color=(0.0, 0.0, 0.0), color=(1.0, 0.0, 0.0))

    overlay_bytes = render_text_overlay(
        spec, OverlayTarget(page_size=(612.0, 792.0), positions=[(300.0, 400.0)])
    )

    content = PdfReader(io.BytesIO(overlay_bytes)).pages[0].get_contents().get_data()
    assert b" re" in content
    assert content.index(b" re") < content.index(b"(FUNDO) Tj")


def test_render_text_overlay_draws_no_rectangle_without_background():
    spec = TextStampSpec(text="SEM_FUNDO")

    overlay_bytes = render_text_overlay(
        spec, OverlayTarget(page_size=(612.0, 792.0), positions=[(300.0, 400.0)])
    )

    content = PdfReader(io.BytesIO(overlay_bytes)).pages[0].get_contents().get_data()
    assert b" re" not in content


def test_baseline_origin_rotates_the_center_offset_with_the_text():
    spec = TextStampSpec(text="ABC", font_name="Helvetica", font_size=10, rotation_degrees=90)
    ascent, descent = getAscentDescent("Helvetica", 10)

    origin = baseline_origin(spec, (100.0, 200.0))

    assert origin == pytest.approx((100.0 + (ascent + descent) / 2, 200.0))
