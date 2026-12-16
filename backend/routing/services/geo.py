"""Small geometry helpers. Coordinates are (lng, lat) pairs, like GeoJSON."""
from __future__ import annotations

import bisect
import math

EARTH_RADIUS_MI = 3958.8
KM_PER_MI = 1.609344


def haversine_mi(a: tuple[float, float], b: tuple[float, float]) -> float:
    lng1, lat1 = map(math.radians, a)
    lng2, lat2 = map(math.radians, b)
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_MI * math.asin(math.sqrt(h))


def interpolate(xs: list[float], ys: list[float], x: float) -> float:
    """Linear interpolation of y at x; xs must be ascending."""
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    i = bisect.bisect_right(xs, x)
    x0, x1 = xs[i - 1], xs[i]
    if x1 == x0:
        return ys[i]
    t = (x - x0) / (x1 - x0)
    return ys[i - 1] + (ys[i] - ys[i - 1]) * t


def point_at_mile(coords: list[tuple[float, float]], miles: list[float], mile: float) -> tuple[float, float]:
    lng = interpolate(miles, [c[0] for c in coords], mile)
    lat = interpolate(miles, [c[1] for c in coords], mile)
    return (lng, lat)


def simplify(coords: list[tuple[float, float]], tolerance_deg: float) -> list[tuple[float, float]]:
    return [coords[i] for i in simplify_indices(coords, tolerance_deg)]


def simplify_indices(coords: list[tuple[float, float]], tolerance_deg: float) -> list[int]:
    """Ramer-Douglas-Peucker, iterative so long routes do not hit recursion limits.

    Returns the indices of the vertices to keep, so callers can carry other
    per-vertex data (mileage, ETA) along with the simplified line.
    """
    n = len(coords)
    if n < 3:
        return list(range(n))
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    tol2 = tolerance_deg * tolerance_deg
    while stack:
        start, end = stack.pop()
        ax, ay = coords[start]
        bx, by = coords[end]
        dx, dy = bx - ax, by - ay
        seg2 = dx * dx + dy * dy
        best_i, best_d = -1, tol2
        for i in range(start + 1, end):
            px, py = coords[i]
            if seg2 == 0:
                d = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg2))
                d = (px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2
            if d > best_d:
                best_i, best_d = i, d
        if best_i != -1:
            keep[best_i] = True
            stack.append((start, best_i))
            stack.append((best_i, end))
    return [i for i, k in enumerate(keep) if k]


def offset_point(
    a: tuple[float, float], b: tuple[float, float], frac_along: float, frac_side: float
) -> tuple[float, float]:
    """Point frac_along the way from a to b, pushed sideways by frac_side of |ab|.

    Works in a local equirectangular frame, which is plenty for picking a via
    point that nudges the router onto a different corridor.
    """
    lat0 = math.radians((a[1] + b[1]) / 2)
    kx = math.cos(lat0)
    ax, ay = a[0] * kx, a[1]
    bx, by = b[0] * kx, b[1]
    mx, my = ax + (bx - ax) * frac_along, ay + (by - ay) * frac_along
    nx, ny = -(by - ay), (bx - ax)  # perpendicular, same length as ab
    px, py = mx + nx * frac_side, my + ny * frac_side
    return (px / kx, py)


class PointIndex:
    """Grid hash for 'is this point near any of those points' checks."""

    def __init__(self, points: list[tuple[float, float]], cell_deg: float):
        self.cell = cell_deg
        self.buckets: dict[tuple[int, int], list[tuple[float, float]]] = {}
        for p in points:
            self.buckets.setdefault(self._key(p), []).append(p)

    def _key(self, p: tuple[float, float]) -> tuple[int, int]:
        return (int(math.floor(p[0] / self.cell)), int(math.floor(p[1] / self.cell)))

    def near(self, p: tuple[float, float], radius_mi: float) -> bool:
        kx, ky = self._key(p)
        # A degree of longitude shrinks with latitude, so widen the search in x.
        cell_mi_x = self.cell * 69.17 * max(0.05, math.cos(math.radians(p[1])))
        cell_mi_y = self.cell * 69.0
        rx = int(math.ceil(radius_mi / cell_mi_x))
        ry = int(math.ceil(radius_mi / cell_mi_y))
        for dx in range(-rx, rx + 1):
            for dy in range(-ry, ry + 1):
                for q in self.buckets.get((kx + dx, ky + dy), ()):
                    if haversine_mi(p, q) <= radius_mi:
                        return True
        return False
