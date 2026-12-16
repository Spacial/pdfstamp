import math

import pytest

from pdfstamp.core.models import (
    ANCHORS,
    MAX_REPETITIONS,
    AnchoredPosition,
    FixedPosition,
    ImageStampSpec,
    PageSelection,
    RandomPosition,
    TextStampSpec,
    parse_anchor,
)
from pdfstamp.errors import UsageError


def test_page_selection_specific_pages_rejects_empty_tuple():
    with pytest.raises(UsageError):
        PageSelection.specific_pages(())


def test_page_selection_specific_pages_rejects_page_below_one():
    with pytest.raises(UsageError):
        PageSelection.specific_pages((0,))


def test_text_stamp_spec_rejects_empty_text():
    with pytest.raises(UsageError):
        TextStampSpec(text="")


def test_text_stamp_spec_rejects_non_positive_font_size():
    with pytest.raises(UsageError):
        TextStampSpec(text="a", font_size=0)


@pytest.mark.parametrize("opacity", [-0.1, 1.1])
def test_text_stamp_spec_rejects_opacity_outside_unit_range(opacity):
    with pytest.raises(UsageError):
        TextStampSpec(text="a", opacity=opacity)


def test_text_stamp_spec_rejects_color_channel_outside_unit_range():
    with pytest.raises(UsageError):
        TextStampSpec(text="a", color=(1.5, 0.0, 0.0))


def test_text_stamp_spec_rejects_color_with_wrong_channel_count():
    with pytest.raises(UsageError):
        TextStampSpec(text="a", color=(0.0, 0.0))


def test_text_stamp_spec_accepts_valid_boundary_values():
    spec = TextStampSpec(text="a", opacity=0.0, color=(0.0, 1.0, 0.0), font_size=1.0)

    assert spec.opacity == 0.0
    assert spec.color == (0.0, 1.0, 0.0)


def test_image_stamp_spec_rejects_non_positive_width():
    with pytest.raises(UsageError):
        ImageStampSpec(width=0)


def test_image_stamp_spec_rejects_non_positive_height():
    with pytest.raises(UsageError):
        ImageStampSpec(height=-1.0)


@pytest.mark.parametrize("opacity", [-0.1, 1.1])
def test_image_stamp_spec_rejects_opacity_outside_unit_range(opacity):
    with pytest.raises(UsageError):
        ImageStampSpec(opacity=opacity)


def test_image_stamp_spec_accepts_valid_boundary_values():
    spec = ImageStampSpec(width=1.0, height=1.0, opacity=1.0)

    assert spec.width == 1.0
    assert spec.height == 1.0


@pytest.mark.parametrize("spec_type", [TextStampSpec, ImageStampSpec])
@pytest.mark.parametrize("repetitions", [0, -1, MAX_REPETITIONS + 1])
def test_stamp_specs_reject_repetitions_outside_allowed_range(spec_type, repetitions):
    extra = {"text": "a"} if spec_type is TextStampSpec else {}

    with pytest.raises(UsageError, match="repetições"):
        spec_type(**extra, position=RandomPosition(), repetitions=repetitions)


@pytest.mark.parametrize("spec_type", [TextStampSpec, ImageStampSpec])
def test_stamp_specs_reject_repetitions_with_fixed_position(spec_type):
    extra = {"text": "a"} if spec_type is TextStampSpec else {}

    with pytest.raises(UsageError, match="aleatória"):
        spec_type(**extra, position=FixedPosition(x=10, y=10), repetitions=2)


@pytest.mark.parametrize("spec_type", [TextStampSpec, ImageStampSpec])
def test_stamp_specs_accept_maximum_repetitions_with_random_position(spec_type):
    extra = {"text": "a"} if spec_type is TextStampSpec else {}

    spec = spec_type(**extra, position=RandomPosition(), repetitions=MAX_REPETITIONS)

    assert spec.repetitions == MAX_REPETITIONS


@pytest.mark.parametrize("anchor", ANCHORS)
def test_anchored_position_accepts_every_known_anchor(anchor):
    assert AnchoredPosition(anchor=anchor).anchor == anchor


def test_anchored_position_rejects_unknown_anchor():
    with pytest.raises(UsageError, match="Âncora inválida"):
        AnchoredPosition(anchor="top")


def test_anchored_position_rejects_negative_margin():
    with pytest.raises(UsageError, match="margem"):
        AnchoredPosition(anchor="center", margin=-1)


def test_parse_anchor_returns_valid_anchor():
    assert parse_anchor("bottom-left") == "bottom-left"


def test_parse_anchor_rejects_unknown_anchor():
    with pytest.raises(UsageError):
        parse_anchor("meio")


def test_stamp_specs_reject_repetitions_with_anchored_position():
    with pytest.raises(UsageError, match="aleatória"):
        TextStampSpec(text="a", position=AnchoredPosition(anchor="center"), repetitions=2)


def test_text_stamp_spec_accepts_background_color():
    spec = TextStampSpec(text="a", background_color=(0.0, 0.0, 0.0))

    assert spec.background_color == (0.0, 0.0, 0.0)


@pytest.mark.parametrize("background", [(1.1, 0.0, 0.0), (0.0, 0.0), (-0.1, 0.0, 0.0)])
def test_text_stamp_spec_rejects_invalid_background_color(background):
    with pytest.raises(UsageError, match="fundo"):
        TextStampSpec(text="a", background_color=background)


def test_text_stamp_spec_rejects_unknown_font():
    with pytest.raises(UsageError, match="Fonte não suportada"):
        TextStampSpec(text="a", font_name="Comic-Sans")


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
@pytest.mark.parametrize(
    "factory",
    [
        lambda v: FixedPosition(x=v, y=1),
        lambda v: RandomPosition(margin=v),
        lambda v: AnchoredPosition(anchor="center", margin=v),
        lambda v: TextStampSpec(text="a", font_size=v),
        lambda v: TextStampSpec(text="a", rotation_degrees=v),
        lambda v: ImageStampSpec(width=v),
        lambda v: ImageStampSpec(rotation_degrees=v),
    ],
)
def test_specs_reject_non_finite_numbers(factory, value):
    with pytest.raises(UsageError, match="finito"):
        factory(value)


@pytest.mark.parametrize("text", ["Łukasz", "张伟", "emoji 🙂"])
def test_text_stamp_spec_rejects_characters_outside_standard_font_charset(text):
    with pytest.raises(UsageError, match="Windows-1252"):
        TextStampSpec(text=text)


@pytest.mark.parametrize("text", ["José Ñandú", "Façade — 10 €", "Ærø ß"])
def test_text_stamp_spec_accepts_windows_1252_text(text):
    assert TextStampSpec(text=text).text == text


def test_text_stamp_spec_skips_charset_check_for_symbolic_fonts():
    assert TextStampSpec(text="αβγ", font_name="Symbol").text == "αβγ"
