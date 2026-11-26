"""Polygon splitting by dividing lines: worked cases, awkward cases, and random cases against Shapely's split."""
import math
import random

import pytest
from shapely.geometry import LineString, MultiLineString
from shapely.geometry import Polygon as ShapelyPolygon
from shapely.ops import split as shapely_split

from app.spatial.geometry import ring_area
from app.spatial.split import SplitError, segment_intersections, split_polygon

X, Y = 333_400.0, 3_064_600.0  # a spot in Kathmandu, UTM 45N metres


def square(size=10.0):
    return [(X, Y), (X + size, Y), (X + size, Y + size), (X, Y + size), (X, Y)]


def areas(pieces):
    return sorted(round(ring_area(p), 6) for p in pieces)


def test_segment_intersections_cross_touch_and_overlap():
    assert segment_intersections((0, 0), (2, 2), (0, 2), (2, 0))[0][2] == pytest.approx((1, 1))
    assert segment_intersections((0, 0), (1, 0), (0, 1), (1, 1)) == []  # parallel, apart
    overlap = segment_intersections((0, 0), (4, 0), (1, 0), (6, 0))  # collinear, overlapping from 1 to 4
    assert [p for _, _, p in overlap] == [pytest.approx((1, 0)), pytest.approx((4, 0))]


def test_straight_cut():
    pieces = split_polygon(square(), [[(X + 4, Y - 5), (X + 4, Y + 15)]])
    assert areas(pieces) == [40.0, 60.0]
    assert all(p[0] == p[-1] for p in pieces)  # closed rings


def test_zigzag_cut_keeps_every_bend_on_both_sides():
    line = [(X + 3, Y - 1), (X + 3, Y + 3), (X + 6, Y + 5), (X + 4, Y + 8), (X + 5, Y + 11)]
    pieces = split_polygon(square(), [line])
    assert len(pieces) == 2 and sum(areas(pieces)) == pytest.approx(100)
    for bend in line[1:4]:  # each bend is a corner of both new parcels
        assert all(any(math.dist(bend, q) < 1e-6 for q in p) for p in pieces)


def test_cut_through_two_corners():
    pieces = split_polygon(square(), [[(X - 1, Y - 1), (X + 11, Y + 11)]])
    assert areas(pieces) == [50.0, 50.0]


def test_line_along_an_edge_or_outside_does_not_split():
    with pytest.raises(SplitError, match="does not cut across"):
        split_polygon(square(), [[(X - 2, Y), (X + 12, Y)]])
    with pytest.raises(SplitError, match="does not cut across"):
        split_polygon(square(), [[(X + 20, Y), (X + 20, Y + 10)]])


def test_line_that_stops_short_is_refused_but_a_few_centimetres_are_snapped():
    with pytest.raises(SplitError, match="stops before"):
        split_polygon(square(), [[(X + 5, Y - 1), (X + 5, Y + 8)]])  # 2 m short of the far side
    pieces = split_polygon(square(), [[(X + 5, Y + 0.05), (X + 5, Y + 9.96)]])  # survey ends 4-5 cm inside
    assert areas(pieces) == [50.0, 50.0]


def test_line_that_crosses_itself_is_refused():
    with pytest.raises(SplitError, match="crosses itself"):
        split_polygon(square(), [[(X + 2, Y - 1), (X + 8, Y + 11), (X + 8, Y - 1), (X + 2, Y + 11)]])


def test_l_shaped_parcel_cut_into_two_three_and_four():
    ell = [(X, Y), (X + 10, Y), (X + 10, Y + 4), (X + 4, Y + 4), (X + 4, Y + 10), (X, Y + 10), (X, Y)]
    assert ring_area(ell) == 64
    assert areas(split_polygon(ell, [[(X + 2, Y - 1), (X + 2, Y + 11)]])) == [20.0, 44.0]
    # one straight line through both arms leaves the parcel at the inner corner and comes back: three pieces
    assert areas(split_polygon(ell, [[(X + 2, Y + 11), (X + 11, Y + 2)]])) == [0.5, 0.5, 63.0]
    pieces = split_polygon(ell, [[(X - 1, Y + 2), (X + 11, Y + 2)], [(X + 2, Y - 1), (X + 2, Y + 11)]])
    assert areas(pieces) == [4.0, 16.0, 16.0, 28.0]
    # a bent line that leaves through the inner corner and re-enters the tall arm also makes three pieces
    pieces = split_polygon(ell, [[(X + 7, Y - 1), (X + 7, Y + 6), (X + 2, Y + 6), (X + 2, Y + 11)]])
    assert areas(pieces) == [8.0, 12.0, 44.0]


def test_two_crossing_lines_make_four_pieces():
    pieces = split_polygon(square(), [[(X + 5, Y - 1), (X + 5, Y + 11)], [(X - 1, Y + 5), (X + 11, Y + 5)]])
    assert areas(pieces) == [25.0, 25.0, 25.0, 25.0]


def test_clockwise_parcels_and_open_rings_are_accepted():
    ring = square()[::-1]
    assert areas(split_polygon(ring, [[(X + 4, Y - 5), (X + 4, Y + 15)]])) == [40.0, 60.0]
    assert areas(split_polygon(square()[:-1], [[(X + 4, Y - 5), (X + 4, Y + 15)]])) == [40.0, 60.0]


def _random_polygon(rng):
    """A star-shaped polygon (convex or not) around (X, Y), 8-14 corners, 10-40 m across."""
    n = rng.randint(5, 14)
    angles = sorted(rng.uniform(0, 2 * math.pi) for _ in range(n))
    ring = [(X + rng.uniform(5, 20) * math.cos(a), Y + rng.uniform(5, 20) * math.sin(a)) for a in angles]
    return ring + ring[:1]


def _random_line(rng):
    """A line from well outside to well outside the polygon, with 0-3 bends near the middle."""
    a = rng.uniform(0, 2 * math.pi)
    start, end = (X + 40 * math.cos(a), Y + 40 * math.sin(a)), (X - 40 * math.cos(a), Y - 40 * math.sin(a))
    bends = [(X + rng.uniform(-6, 6), Y + rng.uniform(-6, 6)) for _ in range(rng.randint(0, 3))]
    bends.sort(key=lambda p: math.dist(p, start))
    return [start] + bends + [end]


def test_random_cases_match_shapely():
    rng = random.Random(7)
    checked = 0
    for _ in range(300):
        ring = _random_polygon(rng)
        lines = [_random_line(rng) for _ in range(rng.randint(1, 2))]
        shape = ShapelyPolygon(ring)
        cutter = MultiLineString([LineString(line) for line in lines])
        if not shape.is_valid or any(not LineString(line).is_simple for line in lines):
            continue
        expected = sorted(round(g.area, 4) for g in shapely_split(shape, cutter).geoms if g.area > 0.01)
        if len(expected) < 2:
            with pytest.raises(SplitError):
                split_polygon(ring, lines)
            continue
        pieces = split_polygon(ring, lines)
        assert [round(a, 4) for a in areas(pieces)] == pytest.approx(expected, abs=1e-3), (ring, lines)
        checked += 1
    assert checked > 200
