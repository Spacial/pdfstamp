import random

import pytest

from pdfstamp.core.geometry import (
    Placement,
    resolve_anchor,
    resolve_position,
    resolve_positions,
    rotated_bounds,
)
from pdfstamp.core.models import AnchoredPosition, FixedPosition, RandomPosition
from pdfstamp.errors import UsageError

PAGE_WIDTH = 612.0
PAGE_HEIGHT = 792.0


def test_resolve_position_fixed_returns_same_point():
    position = FixedPosition(x=100.0, y=200.0)

    assert resolve_position(position, PAGE_WIDTH, PAGE_HEIGHT) == (100.0, 200.0)


def test_resolve_position_fixed_rejects_point_outside_page():
    position = FixedPosition(x=PAGE_WIDTH + 1, y=100.0)

    with pytest.raises(UsageError):
        resolve_position(position, PAGE_WIDTH, PAGE_HEIGHT)


def test_resolve_position_fixed_rejects_negative_coordinates():
    position = FixedPosition(x=-1.0, y=100.0)

    with pytest.raises(UsageError):
        resolve_position(position, PAGE_WIDTH, PAGE_HEIGHT)


def test_resolve_position_fixed_accepts_page_boundary_points():
    position = FixedPosition(x=0.0, y=PAGE_HEIGHT)

    assert resolve_position(position, PAGE_WIDTH, PAGE_HEIGHT) == (0.0, PAGE_HEIGHT)


def test_resolve_position_random_stays_within_margin():
    position = RandomPosition(margin=36.0)
    rng = random.Random(0)

    x, y = resolve_position(position, PAGE_WIDTH, PAGE_HEIGHT, rng)

    assert 36.0 <= x <= PAGE_WIDTH - 36.0
    assert 36.0 <= y <= PAGE_HEIGHT - 36.0


def test_resolve_position_random_is_deterministic_with_same_seed():
    first = resolve_position(RandomPosition(seed=42), PAGE_WIDTH, PAGE_HEIGHT)
    second = resolve_position(RandomPosition(seed=42), PAGE_WIDTH, PAGE_HEIGHT)

    assert first == second


def test_resolve_position_random_varies_across_successive_calls_with_shared_rng():
    position = RandomPosition(margin=36.0)
    rng = random.Random(1)

    first = resolve_position(position, PAGE_WIDTH, PAGE_HEIGHT, rng)
    second = resolve_position(position, PAGE_WIDTH, PAGE_HEIGHT, rng)

    assert first != second


def test_resolve_position_random_rejects_margin_too_large_for_page():
    position = RandomPosition(margin=1000.0)

    with pytest.raises(UsageError):
        resolve_position(position, PAGE_WIDTH, PAGE_HEIGHT)


def test_resolve_position_random_rejects_negative_margin():
    position = RandomPosition(margin=-1.0)

    with pytest.raises(UsageError):
        resolve_position(position, PAGE_WIDTH, PAGE_HEIGHT)


@pytest.mark.parametrize(
    "anchor,expected_center",
    [
        ("top-left", (10 + 50, PAGE_HEIGHT - 10 - 10)),
        ("top-center", (PAGE_WIDTH / 2, PAGE_HEIGHT - 10 - 10)),
        ("top-right", (PAGE_WIDTH - 10 - 50, PAGE_HEIGHT - 10 - 10)),
        ("center-left", (10 + 50, PAGE_HEIGHT / 2)),
        ("center", (PAGE_WIDTH / 2, PAGE_HEIGHT / 2)),
        ("center-right", (PAGE_WIDTH - 10 - 50, PAGE_HEIGHT / 2)),
        ("bottom-left", (10 + 50, 10 + 10)),
        ("bottom-center", (PAGE_WIDTH / 2, 10 + 10)),
        ("bottom-right", (PAGE_WIDTH - 10 - 50, 10 + 10)),
    ],
)
def test_resolve_anchor_places_box_inside_margin(anchor, expected_center):
    position = AnchoredPosition(anchor=anchor, margin=10)

    center = resolve_anchor(position, (PAGE_WIDTH, PAGE_HEIGHT), box_size=(100, 20))

    assert center == pytest.approx(expected_center)


@pytest.mark.parametrize("box_size", [(PAGE_WIDTH, 10), (10, PAGE_HEIGHT - 10)])
def test_resolve_anchor_rejects_box_that_does_not_fit_with_margin(box_size):
    position = AnchoredPosition(anchor="center", margin=10)

    with pytest.raises(UsageError, match="não cabe"):
        resolve_anchor(position, (PAGE_WIDTH, PAGE_HEIGHT), box_size)


def test_resolve_positions_returns_single_center_for_anchor():
    placement = Placement(
        position=AnchoredPosition(anchor="center"),
        page_size=(PAGE_WIDTH, PAGE_HEIGHT),
        box_size=(10, 10),
    )

    assert resolve_positions(placement) == [(PAGE_WIDTH / 2, PAGE_HEIGHT / 2)]


def test_resolve_positions_repeats_fixed_position_as_requested():
    placement = Placement(
        position=FixedPosition(x=5, y=6), page_size=(PAGE_WIDTH, PAGE_HEIGHT), box_size=(1, 1)
    )

    assert resolve_positions(placement) == [(5, 6)]


def test_resolve_positions_shares_seeded_generator_across_repetitions():
    placement = Placement(
        position=RandomPosition(seed=1),
        page_size=(PAGE_WIDTH, PAGE_HEIGHT),
        box_size=(1, 1),
        repetitions=3,
    )

    first = resolve_positions(placement)
    second = resolve_positions(placement)

    assert first == second
    assert len(set(first)) == 3


def test_resolve_positions_uses_injected_rng():
    placement = Placement(
        position=RandomPosition(), page_size=(PAGE_WIDTH, PAGE_HEIGHT), box_size=(1, 1)
    )

    first = resolve_positions(placement, random.Random(4))
    second = resolve_positions(placement, random.Random(4))

    assert first == second


@pytest.mark.parametrize(
    "degrees,expected",
    [(0, (100, 20)), (90, (20, 100)), (180, (100, 20)), (45, (120 / 2**0.5, 120 / 2**0.5))],
)
def test_rotated_bounds_returns_axis_aligned_box(degrees, expected):
    assert rotated_bounds((100, 20), degrees) == pytest.approx(expected)


@pytest.mark.parametrize("seed", range(25))
def test_resolve_positions_keeps_random_box_fully_inside_margin(seed):
    box_width, box_height, margin = 400.0, 30.0, 36.0
    placement = Placement(
        position=RandomPosition(margin=margin, seed=seed),
        page_size=(PAGE_WIDTH, PAGE_HEIGHT),
        box_size=(box_width, box_height),
        repetitions=4,
    )

    for center_x, center_y in resolve_positions(placement):
        assert margin <= center_x - box_width / 2
        assert center_x + box_width / 2 <= PAGE_WIDTH - margin
        assert margin <= center_y - box_height / 2
        assert center_y + box_height / 2 <= PAGE_HEIGHT - margin


def test_resolve_positions_rejects_random_box_wider_than_page():
    placement = Placement(
        position=RandomPosition(margin=36), page_size=(PAGE_WIDTH, PAGE_HEIGHT), box_size=(600, 10)
    )

    with pytest.raises(UsageError, match="não cabe"):
        resolve_positions(placement)


def test_resolve_positions_rejects_random_margin_too_large_for_page():
    placement = Placement(
        position=RandomPosition(margin=400), page_size=(PAGE_WIDTH, PAGE_HEIGHT), box_size=(1, 1)
    )

    with pytest.raises(UsageError, match="Margem"):
        resolve_positions(placement)
