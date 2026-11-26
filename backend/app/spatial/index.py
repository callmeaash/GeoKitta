"""Candidate parcels for a search box, through the PostGIS GiST index on boundary_utm (UTM metres)."""
from sqlalchemy import Connection, text
from sqlalchemy.orm import Session

from app.spatial.geometry import Box, Polygon, boxes_touch
from app.spatial.projection import polygons_from_geojson

# status = 'active' matches the partial index ix_parcels_boundary_utm, so PostgreSQL searches it.
_SEARCH_SQL = text("""
SELECT DISTINCT p.id, ST_XMin(p.boundary_utm), ST_YMin(p.boundary_utm), ST_XMax(p.boundary_utm),
       ST_YMax(p.boundary_utm)
FROM unnest(CAST(:x0 AS float8[]), CAST(:y0 AS float8[]), CAST(:x1 AS float8[]), CAST(:y1 AS float8[]))
     AS e(x0, y0, x1, y1)
JOIN parcels p ON p.status = 'active' AND p.boundary_utm && ST_MakeEnvelope(e.x0, e.y0, e.x1, e.y1, 32645)
""")


def load_polygons(db: Session | Connection, ids) -> dict[int, Polygon]:
    """Parcel boundaries in UTM metres, by id."""
    ids = list(ids)
    if not ids:
        return {}
    rows = db.execute(text("SELECT id, ST_AsGeoJSON(boundary) FROM parcels WHERE id = ANY(:ids)"),
                      {"ids": ids}).all()
    return dict(zip((r[0] for r in rows), polygons_from_geojson([r[1] for r in rows])))


class SpatialIndex:
    """Active parcels whose bounding box touches a search box; `stats` describes the last search."""

    def __init__(self, db: Session | Connection):
        self.db = db
        self.stats: dict = {}

    def candidates(self, box: Box) -> dict[int, Box]:
        """Parcels whose bounding box touches the search box, with that box in UTM metres."""
        return self.candidates_many([box])

    def candidates_many(self, boxes: list[Box]) -> dict[int, Box]:
        """Parcels whose bounding box touches any of the search boxes, in one query."""
        if not boxes:
            self.stats = {"cells": 0, "rows_read": 0, "candidates": 0}
            return {}
        params = {k: [b[i] for b in boxes] for i, k in enumerate(("x0", "y0", "x1", "y1"))}
        found = {}
        for pid, *b in self.db.execute(_SEARCH_SQL, params):
            b = tuple(b)
            if any(boxes_touch(b, box) for box in boxes):  # && compares float4 boxes; keep the exact touches
                found[pid] = b
        self.stats = {"cells": len(boxes), "rows_read": len(found), "candidates": len(found)}
        return found

    def polygons(self, ids) -> dict[int, Polygon]:
        return load_polygons(self.db, ids)
