"""Spatial index against the real database: agreement with a check of every parcel, and index updates."""
import random

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app.db import engine
from app.spatial.geometry import box_of, boxes_touch
from app.spatial.index import SpatialIndex, load_polygons
from app.spatial.projection import line_from_geojson
from app.spatial.queries import identify, in_box, near_line
from app.validation import to_ewkt


@pytest.fixture(scope="module")
def conn():
    try:
        connection = engine.connect()
    except OperationalError:
        pytest.skip("database not reachable")
    if not connection.execute(text("SELECT EXISTS (SELECT 1 FROM parcels WHERE status = 'active')")).scalar():
        connection.close()
        pytest.skip("no parcels; run python -m pipeline")
    yield connection
    connection.close()


class EveryParcel:
    """Reference answer for the tests: the index's interface, answered by checking every parcel's box."""

    def __init__(self, polygons):
        self._polygons = polygons
        self._boxes = [(pid, box_of(p[0])) for pid, p in polygons.items()]
        self.stats = {}

    def candidates(self, box):
        return self.candidates_many([box])

    def candidates_many(self, boxes):
        return {pid: b for pid, b in self._boxes if any(boxes_touch(b, box) for box in boxes)}

    def polygons(self, ids):
        return {pid: self._polygons[pid] for pid in ids}


@pytest.fixture(scope="module")
def brute(conn):
    ids = conn.execute(text("SELECT id FROM parcels WHERE status = 'active'")).scalars().all()
    return EveryParcel(load_polygons(conn, ids))


@pytest.fixture(scope="module")
def sample_points(brute):
    rng = random.Random(42)
    ids = rng.sample(sorted(brute._polygons), 60)
    points = []
    for pid in ids:  # a vertex nudged inwards, plus a random spot near the parcel
        ring = brute._polygons[pid][0]
        cx = sum(p[0] for p in ring[:-1]) / (len(ring) - 1)
        cy = sum(p[1] for p in ring[:-1]) / (len(ring) - 1)
        points.append((ring[0][0] * 0.9 + cx * 0.1, ring[0][1] * 0.9 + cy * 0.1))
        points.append((cx + rng.uniform(-30, 30), cy + rng.uniform(-30, 30)))
    return points


def test_identify_matches_brute_force(conn, brute, sample_points):
    index = SpatialIndex(conn)
    for p in sample_points:
        assert identify(index, p) == identify(brute, p), p
        assert index.stats["candidates"] < 50  # a click looks at a handful of parcels, not the table


def test_candidates_and_selection_match_brute_force(conn, brute, sample_points):
    index = SpatialIndex(conn)
    rng = random.Random(3)
    boxes = [(x - s, y - s * 0.6, x + s, y + s * 0.6)
             for (x, y), s in zip(sample_points[:20], [rng.uniform(5, 400) for _ in range(20)])]
    for box in boxes:
        assert set(index.candidates(box)) == set(brute.candidates(box))  # same parcels; boxes differ by ~1e-9 m
        assert in_box(index, box) == in_box(brute, box)


def test_near_line_matches_brute_force(conn, brute):
    rows = conn.execute(text("SELECT ST_AsGeoJSON(geom) FROM features WHERE feature_type IN ('road', 'river') "
                             "ORDER BY id LIMIT 6")).scalars().all()
    index = SpatialIndex(conn)
    for gj in rows:
        line = line_from_geojson(gj)
        assert near_line(index, line, 15) == near_line(brute, line, 15)


def test_insert_update_delete_change_query_results(conn):
    """The GiST index follows every parcel change in the same transaction, with no extra step."""
    pid = conn.execute(text("SELECT id FROM parcels WHERE status = 'active' ORDER BY id LIMIT 1")).scalar()
    polygon = load_polygons(conn, [pid])[pid]
    ring = polygon[0]
    inner = ((ring[0][0] * 9 + sum(p[0] for p in ring[:-1]) / (len(ring) - 1)) / 10,
             (ring[0][1] * 9 + sum(p[1] for p in ring[:-1]) / (len(ring) - 1)) / 10)
    tx = conn.begin_nested() if conn.in_transaction() else conn.begin()
    try:
        index = SpatialIndex(conn)
        assert pid in index.candidates((*inner, *inner))

        shift = 2000.0  # update: the parcel moves 2 km east
        moved = [[(x + shift, y) for x, y in r] for r in polygon]
        conn.execute(text("UPDATE parcels SET boundary = ST_GeomFromEWKT(:g) WHERE id = :p"),
                     {"g": to_ewkt(moved), "p": pid})
        assert pid not in index.candidates((*inner, *inner))
        assert pid in index.candidates((inner[0] + shift, inner[1], inner[0] + shift, inner[1]))

        conn.execute(text("UPDATE parcels SET status = 'retired' WHERE id = :p"), {"p": pid})  # retired: not found
        assert pid not in index.candidates((inner[0] + shift, inner[1], inner[0] + shift, inner[1]))
    finally:
        tx.rollback()
    assert pid in SpatialIndex(conn).candidates((*inner, *inner))  # rollback restored the parcel


def test_lookups_use_the_gist_index(conn):
    plan = conn.execute(text("""EXPLAIN SELECT id FROM parcels WHERE status = 'active'
        AND boundary_utm && ST_MakeEnvelope(333000, 3065000, 333100, 3065100, 32645)""")).scalars()
    assert "ix_parcels_boundary_utm" in " ".join(plan)
