"""Split a parcel along surveyed dividing lines: boundary and lines form a planar graph; its faces are the pieces."""
import math

from app.spatial.geometry import BOUNDARY, INSIDE, Point, Ring, locate, ring_area, segments_intersect

SNAP_M = 0.10  # a surveyed line may stop this short of the boundary and still count as reaching it
NODE_M = 1e-4  # points closer than 0.1 mm are one node
MIN_PIECE_M2 = 0.01  # faces smaller than this are rounding crumbs, not parcels


class SplitError(ValueError):
    """The lines do not divide the parcel; the message says why, in words an officer can act on."""


def segment_intersections(a: Point, b: Point, c: Point, d: Point) -> list[tuple[float, float, Point]]:
    """Where segments ab and cd meet, as (position along ab, position along cd, point); two when they overlap."""
    rx, ry, sx, sy = b[0] - a[0], b[1] - a[1], d[0] - c[0], d[1] - c[1]
    rr, ss = rx * rx + ry * ry, sx * sx + sy * sy
    if rr == 0 or ss == 0:
        return []
    qx, qy = c[0] - a[0], c[1] - a[1]
    denom = rx * sy - ry * sx
    tol_t, tol_u = NODE_M / math.sqrt(rr), NODE_M / math.sqrt(ss)
    if abs(denom) <= 1e-12 * math.sqrt(rr * ss):  # parallel
        if abs(qx * ry - qy * rx) / math.sqrt(rr) > NODE_M:
            return []  # parallel but apart
        t0 = (qx * rx + qy * ry) / rr  # collinear: where c and d fall along ab
        t1 = t0 + (sx * rx + sy * ry) / rr
        lo, hi = max(0.0, min(t0, t1)), min(1.0, max(t0, t1))
        if lo > hi + tol_t:
            return []
        out = []
        for t in sorted({lo, hi}):
            p = (a[0] + t * rx, a[1] + t * ry)
            out.append((t, ((p[0] - c[0]) * sx + (p[1] - c[1]) * sy) / ss, p))
        return out
    t = (qx * sy - qy * sx) / denom
    u = (qx * ry - qy * rx) / denom
    if -tol_t <= t <= 1 + tol_t and -tol_u <= u <= 1 + tol_u:
        t, u = min(max(t, 0.0), 1.0), min(max(u, 0.0), 1.0)
        return [(t, u, (a[0] + t * rx, a[1] + t * ry))]
    return []


class _Nodes:
    """Points merged within NODE_M, found through a grid of NODE_M cells."""

    def __init__(self):
        self.points: list[Point] = []
        self._grid: dict[tuple[int, int], list[int]] = {}

    def add(self, p: Point) -> int:
        gx, gy = math.floor(p[0] / NODE_M), math.floor(p[1] / NODE_M)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for i in self._grid.get((gx + dx, gy + dy), ()):
                    q = self.points[i]
                    if math.hypot(p[0] - q[0], p[1] - q[1]) <= NODE_M:
                        return i
        self.points.append(p)
        self._grid.setdefault((gx, gy), []).append(len(self.points) - 1)
        return len(self.points) - 1


def _open_ccw(ring: Ring) -> list[Point]:
    """Corners without the repeated closing point, counter-clockwise."""
    pts = [p for i, p in enumerate(ring) if i == 0 or p != ring[i - 1]]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts.pop()
    if len(pts) < 3:
        raise SplitError("The parcel boundary has fewer than three corners.")
    signed = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))
    return pts if signed > 0 else pts[::-1]


def _prepare_line(line: list[Point], number: int) -> list[Point]:
    """A dividing line without repeated points, checked for self-crossing, both ends extended by SNAP_M."""
    pts = [p for i, p in enumerate(line) if i == 0 or math.dist(p, line[i - 1]) > NODE_M]
    if len(pts) < 2:
        raise SplitError(f"Dividing line {number} needs at least two different points.")
    segs = list(zip(pts, pts[1:]))
    for i in range(len(segs)):
        for j in range(i + 2, len(segs)):
            if segments_intersect(*segs[i], *segs[j]):
                raise SplitError(f"Dividing line {number} crosses itself.")

    def extend(p: Point, q: Point) -> Point:  # move p away from q by SNAP_M
        d = math.hypot(p[0] - q[0], p[1] - q[1])
        return (p[0] + (p[0] - q[0]) / d * SNAP_M, p[1] + (p[1] - q[1]) / d * SNAP_M)

    return [extend(pts[0], pts[1])] + pts + [extend(pts[-1], pts[-2])]


def split_polygon(ring: Ring, lines: list[list[Point]]) -> list[Ring]:
    """The pieces a parcel is cut into by the dividing lines, largest first, each a closed counter-clockwise ring."""
    if not lines:
        raise SplitError("Enter at least one dividing line.")
    outline = _open_ccw(ring)
    parcel = [outline + outline[:1]]
    prepared = [_prepare_line(line, n) for n, line in enumerate(lines, start=1)]

    # 1. every segment of the boundary and of the lines, cut wherever another segment meets it
    segments: list[tuple[Point, Point, bool]] = [(a, b, True) for a, b in zip(outline, outline[1:] + outline[:1])]
    segments += [(a, b, False) for line in prepared for a, b in zip(line, line[1:])]
    cuts = [[0.0, 1.0] for _ in segments]
    for i in range(len(segments)):
        a, b, _ = segments[i]
        for j in range(i + 1, len(segments)):
            c, d, _ = segments[j]
            if max(a[0], b[0]) < min(c[0], d[0]) - NODE_M or max(c[0], d[0]) < min(a[0], b[0]) - NODE_M \
                    or max(a[1], b[1]) < min(c[1], d[1]) - NODE_M or max(c[1], d[1]) < min(a[1], b[1]) - NODE_M:
                continue  # boxes apart
            for t, u, _ in segment_intersections(a, b, c, d):
                cuts[i].append(t)
                cuts[j].append(u)

    # 2. the planar graph: nodes merged within NODE_M; line pieces kept only where they run inside the parcel
    nodes = _Nodes()
    edges: set[tuple[int, int]] = set()
    for (a, b, on_boundary), ts in zip(segments, cuts):
        ts = sorted(set(ts))
        for t0, t1 in zip(ts, ts[1:]):
            p = (a[0] + t0 * (b[0] - a[0]), a[1] + t0 * (b[1] - a[1]))
            q = (a[0] + t1 * (b[0] - a[0]), a[1] + t1 * (b[1] - a[1]))
            if not on_boundary and locate(((p[0] + q[0]) / 2, (p[1] + q[1]) / 2), parcel) != INSIDE:
                continue  # outside the parcel, or running along its boundary (the boundary edge is already there)
            u, v = nodes.add(p), nodes.add(q)
            if u != v:
                edges.add((min(u, v), max(u, v)))

    # 3. dead ends (a line that stops inside the parcel) bound no area: drop them until none are left
    inside_before = sum(1 for u, v in edges if locate(_mid(nodes, u, v), parcel) == INSIDE)
    edges = _without_dead_ends(edges)
    dangling = inside_before - sum(1 for u, v in edges if locate(_mid(nodes, u, v), parcel) == INSIDE)

    # 4. faces: walk each directed edge keeping the face on the left; counter-clockwise loops are the pieces
    pieces = _faces(nodes.points, edges)
    if len(pieces) < 2:
        if dangling:
            raise SplitError("The dividing line stops before it reaches the parcel boundary on both sides.")
        raise SplitError("The dividing line does not cut across the parcel.")
    whole = ring_area(parcel[0])
    total = sum(ring_area(p) for p in pieces)
    if abs(total - whole) > max(0.01, whole * 1e-6):
        raise SplitError("The dividing lines enclose an area inside the parcel without reaching its boundary.")
    return sorted(pieces, key=ring_area, reverse=True)


def _mid(nodes: _Nodes, u: int, v: int) -> Point:
    p, q = nodes.points[u], nodes.points[v]
    return (p[0] + q[0]) / 2, (p[1] + q[1]) / 2


def _without_dead_ends(edges: set[tuple[int, int]]) -> set[tuple[int, int]]:
    edges = set(edges)
    while True:
        degree: dict[int, int] = {}
        for u, v in edges:
            degree[u] = degree.get(u, 0) + 1
            degree[v] = degree.get(v, 0) + 1
        dead = {e for e in edges if degree[e[0]] == 1 or degree[e[1]] == 1}
        if not dead:
            return edges
        edges -= dead


def _faces(points: list[Point], edges: set[tuple[int, int]]) -> list[Ring]:
    """Closed counter-clockwise rings of the bounded faces of the graph."""
    around: dict[int, list[int]] = {}
    for u, v in edges:
        around.setdefault(u, []).append(v)
        around.setdefault(v, []).append(u)
    for u, ns in around.items():  # neighbours in counter-clockwise order
        ns.sort(key=lambda w: math.atan2(points[w][1] - points[u][1], points[w][0] - points[u][0]))
    position = {(u, w): k for u, ns in around.items() for k, w in enumerate(ns)}
    seen: set[tuple[int, int]] = set()
    rings = []
    for start in [(u, v) for u, v in edges] + [(v, u) for u, v in edges]:
        if start in seen:
            continue
        loop, (u, v) = [], start
        while (u, v) not in seen:
            seen.add((u, v))
            loop.append(u)
            ns = around[v]
            u, v = v, ns[(position[(v, u)] - 1) % len(ns)]  # the next edge clockwise from the way back
        ring = [points[i] for i in loop] + [points[loop[0]]]
        signed = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:])) / 2
        if signed > MIN_PIECE_M2:  # the outer face goes clockwise and is skipped
            rings.append(ring)
    return rings
