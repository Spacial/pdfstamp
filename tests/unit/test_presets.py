import pytest

from pdfstamp.core.models import AnchoredPosition
from pdfstamp.core.presets import (
    CLASSIFICATION_CHOICES,
    CLASSIFICATION_METADATA_KEY,
    Classification,
    classification_label,
    classification_metadata,
    classification_stamp,
)

_EXPECTED = {
    Classification.TLP_RED: ("TLP:RED", (255, 43, 43)),
    Classification.TLP_AMBER_STRICT: ("TLP:AMBER+STRICT", (255, 192, 0)),
    Classification.TLP_AMBER: ("TLP:AMBER", (255, 192, 0)),
    Classification.TLP_GREEN: ("TLP:GREEN", (51, 255, 0)),
    Classification.TLP_CLEAR: ("TLP:CLEAR", (255, 255, 255)),
}


def test_classification_choices_list_every_level_in_cli_form():
    assert CLASSIFICATION_CHOICES == (
        "tlp-red",
        "tlp-amber-strict",
        "tlp-amber",
        "tlp-green",
        "tlp-clear",
    )


@pytest.mark.parametrize("level", list(Classification))
def test_classification_stamp_uses_official_label_and_color(level):
    expected_text, expected_rgb = _EXPECTED[level]

    spec = classification_stamp(level).spec

    assert spec.text == expected_text
    assert spec.color == pytest.approx(tuple(channel / 255 for channel in expected_rgb))


@pytest.mark.parametrize("level", list(Classification))
def test_classification_stamp_is_black_label_on_every_page_top_right(level):
    spec = classification_stamp(level).spec

    assert spec.background_color == (0.0, 0.0, 0.0)
    assert spec.pages.is_all
    assert isinstance(spec.position, AnchoredPosition)
    assert spec.position.anchor == "top-right"
    assert spec.font_name == "Helvetica-Bold"
    assert spec.opacity == 1.0


@pytest.mark.parametrize("level", list(Classification))
def test_classification_metadata_records_label(level):
    assert classification_metadata(level) == {
        CLASSIFICATION_METADATA_KEY: classification_label(level)
    }
