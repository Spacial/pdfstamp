import pytest

from pdfstamp.core.config import ImageStampConfig, TextStampConfig, parse_stamp_config
from pdfstamp.core.models import AnchoredPosition, FixedPosition, RandomPosition
from pdfstamp.errors import UsageError


def test_parse_stamp_config_builds_text_stamp_with_defaults():
    result = parse_stamp_config({"stamps": [{"type": "text", "text": "OLA"}]})

    assert len(result) == 1
    assert isinstance(result[0], TextStampConfig)
    assert result[0].spec.text == "OLA"
    assert result[0].spec.pages.is_all
    assert result[0].spec.position == FixedPosition(x=36.0, y=36.0)


def test_parse_stamp_config_builds_text_stamp_with_all_fields():
    raw = {
        "stamps": [
            {
                "type": "text",
                "text": "RASCUNHO",
                "pages": "1,3-4",
                "position": {"mode": "random", "margin": 20, "seed": 7},
                "font_name": "Courier",
                "font_size": 18,
                "color": [1.0, 0.0, 0.0],
                "opacity": 0.4,
                "rotation": 45,
            }
        ]
    }

    result = parse_stamp_config(raw)

    spec = result[0].spec
    assert spec.pages.page_numbers == (1, 3, 4)
    assert spec.position == RandomPosition(margin=20.0, seed=7)
    assert spec.font_name == "Courier"
    assert spec.font_size == 18.0
    assert spec.color == (1.0, 0.0, 0.0)
    assert spec.opacity == 0.4
    assert spec.rotation_degrees == 45.0


def test_parse_stamp_config_builds_image_stamp_with_defaults():
    result = parse_stamp_config({"stamps": [{"type": "image", "image": "logo.png"}]})

    assert len(result) == 1
    assert isinstance(result[0], ImageStampConfig)
    assert result[0].image_path == "logo.png"
    assert result[0].spec.opacity == 1.0


def test_parse_stamp_config_builds_image_stamp_with_explicit_fields():
    raw = {
        "stamps": [
            {
                "type": "image",
                "image": "assets/logo.svg",
                "pages": "2",
                "position": {"mode": "fixed", "x": 10, "y": 20},
                "width": 100,
                "height": 50,
                "opacity": 0.5,
                "rotation": 90,
            }
        ]
    }

    result = parse_stamp_config(raw)

    stamp = result[0]
    assert stamp.image_path == "assets/logo.svg"
    assert stamp.spec.position == FixedPosition(x=10.0, y=20.0)
    assert stamp.spec.width == 100.0
    assert stamp.spec.height == 50.0


def test_parse_stamp_config_supports_multiple_mixed_stamps():
    raw = {
        "stamps": [
            {"type": "text", "text": "A"},
            {"type": "image", "image": "b.png"},
        ]
    }

    result = parse_stamp_config(raw)

    assert isinstance(result[0], TextStampConfig)
    assert isinstance(result[1], ImageStampConfig)


@pytest.mark.parametrize(
    "raw",
    [
        [],
        None,
        "not a dict",
        {"stamps": "not a list"},
        {"stamps": []},
        {},
    ],
)
def test_parse_stamp_config_rejects_malformed_top_level_structure(raw):
    with pytest.raises(UsageError):
        parse_stamp_config(raw)


@pytest.mark.parametrize(
    "item",
    [
        "not a dict",
        {},
        {"type": "unknown"},
        {"type": "text"},
        {"type": "text", "text": ""},
        {"type": "text", "text": 123},
        {"type": "image"},
        {"type": "image", "image": ""},
        {"type": "image", "image": 123},
    ],
)
def test_parse_stamp_config_rejects_malformed_stamp_item(item):
    with pytest.raises(UsageError):
        parse_stamp_config({"stamps": [item]})


@pytest.mark.parametrize(
    "position",
    [
        "not a dict",
        {"mode": "diagonal"},
        {"mode": "fixed", "x": "not a number"},
        {"mode": "random", "margin": "not a number"},
        {"mode": "random", "seed": "not an int"},
        {"mode": "random", "seed": 1.5},
    ],
)
def test_parse_stamp_config_rejects_malformed_position(position):
    with pytest.raises(UsageError):
        parse_stamp_config({"stamps": [{"type": "text", "text": "A", "position": position}]})


@pytest.mark.parametrize(
    "color",
    [
        "not a list",
        [1.0, 0.0],
        [1.0, 0.0, "x"],
        [1.0, 0.0, True],
    ],
)
def test_parse_stamp_config_rejects_malformed_color(color):
    with pytest.raises(UsageError):
        parse_stamp_config({"stamps": [{"type": "text", "text": "A", "color": color}]})


def test_parse_stamp_config_rejects_boolean_disguised_as_number():
    with pytest.raises(UsageError):
        parse_stamp_config({"stamps": [{"type": "text", "text": "A", "opacity": True}]})


def test_parse_stamp_config_propagates_out_of_range_opacity_with_stamp_index():
    with pytest.raises(UsageError, match=r"stamps\[0\]"):
        parse_stamp_config({"stamps": [{"type": "text", "text": "A", "opacity": 2.0}]})


def test_parse_stamp_config_rejects_invalid_page_selection_string():
    with pytest.raises(UsageError):
        parse_stamp_config({"stamps": [{"type": "text", "text": "A", "pages": "abc"}]})


def test_parse_stamp_config_rejects_non_string_pages():
    with pytest.raises(UsageError):
        parse_stamp_config({"stamps": [{"type": "text", "text": "A", "pages": 123}]})


def test_parse_stamp_config_rejects_non_string_font_name():
    with pytest.raises(UsageError):
        parse_stamp_config({"stamps": [{"type": "text", "text": "A", "font_name": 42}]})


def test_parse_stamp_config_propagates_invalid_image_width_with_stamp_index():
    raw = {"stamps": [{"type": "image", "image": "logo.png", "width": -10}]}

    with pytest.raises(UsageError, match=r"stamps\[0\]"):
        parse_stamp_config(raw)


def test_parse_stamp_config_random_position_defaults_seed_to_none():
    raw = {"stamps": [{"type": "text", "text": "A", "position": {"mode": "random"}}]}

    result = parse_stamp_config(raw)

    assert result[0].spec.position == RandomPosition(seed=None)


@pytest.mark.parametrize(
    "stamp_type,extra", [("text", {"text": "A"}), ("image", {"image": "x.png"})]
)
def test_parse_stamp_config_reads_count_as_repetitions(stamp_type, extra):
    raw = {"stamps": [{"type": stamp_type, **extra, "position": {"mode": "random"}, "count": 4}]}

    result = parse_stamp_config(raw)

    assert result[0].spec.repetitions == 4


@pytest.mark.parametrize("count", ["3", 2.5, True, None])
def test_parse_stamp_config_rejects_non_integer_count(count):
    raw = {
        "stamps": [{"type": "text", "text": "A", "position": {"mode": "random"}, "count": count}]
    }

    with pytest.raises(UsageError, match="count"):
        parse_stamp_config(raw)


def test_parse_stamp_config_rejects_count_with_fixed_position():
    raw = {"stamps": [{"type": "text", "text": "A", "count": 2}]}

    with pytest.raises(UsageError, match=r"stamps\[0\]"):
        parse_stamp_config(raw)


def test_parse_stamp_config_reads_anchored_position():
    raw = {
        "stamps": [
            {
                "type": "text",
                "text": "A",
                "position": {"mode": "anchor", "anchor": "top-right", "margin": 18},
            }
        ]
    }

    result = parse_stamp_config(raw)

    assert result[0].spec.position == AnchoredPosition(anchor="top-right", margin=18.0)


@pytest.mark.parametrize("anchor", [None, "topo", 3])
def test_parse_stamp_config_rejects_invalid_anchor(anchor):
    raw = {
        "stamps": [{"type": "text", "text": "A", "position": {"mode": "anchor", "anchor": anchor}}]
    }

    with pytest.raises(UsageError):
        parse_stamp_config(raw)


def test_parse_stamp_config_reads_text_background():
    raw = {"stamps": [{"type": "text", "text": "A", "background": [0, 0, 0]}]}

    result = parse_stamp_config(raw)

    assert result[0].spec.background_color == (0.0, 0.0, 0.0)


@pytest.mark.parametrize("background", ["preto", [0, 0], [0, "a", 0]])
def test_parse_stamp_config_rejects_invalid_background(background):
    raw = {"stamps": [{"type": "text", "text": "A", "background": background}]}

    with pytest.raises(UsageError, match="background"):
        parse_stamp_config(raw)
