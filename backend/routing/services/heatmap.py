"""Weather risk grid along the trip corridor, for every hour 0..48.

The corridor is the band within BUFFER of any of the routes. It is covered by
a regular lat/lng grid whose spacing grows with trip length, so the grid
stays near CELL_BUDGET cells (one batched weather call) for any trip.

Each cell carries 49 hourly risk levels plus wind/rain/snow, so the map can
switch hours by changing a paint expression, without refetching or
re-uploading data. That is what keeps the slider smooth.
"""
from __future__ import annotations

import math
from datetime import datetime

from . import geo, providers, risk

CELL_BUDGET = 160
MIN_CELL_MI = 10.0
MIN_BUFFER_MI = 20.0
MAX_BUFFER_MI = 60.0


def _route_points(raws, step_mi: float) -> list[tuple[float, float]]:
    pts = []
    for r in raws:
        acc = step_mi
        prev = r.coords[0]
        for c in r.coords[1:]:
            acc += geo.haversine_mi(prev, c)
            prev = c
            if acc >= step_mi:
                pts.append(c)
                acc = 0.0
        pts.append(r.coords[-1])
    return pts


def build(raws, start: datetime, load_lb: float, hours: int) -> dict:
    a, b = raws[0].coords[0], raws[0].coords[-1]
    straight = geo.haversine_mi(a, b)
    buffer_mi = min(MAX_BUFFER_MI, max(MIN_BUFFER_MI, straight * 0.06))
    longest = max(r.distance_m for r in raws) / 1609.344
    # corridor area ~ length * width; pick a cell size that fills it with ~budget cells
    area = longest * 2 * buffer_mi * 1.8
    cell_mi = max(MIN_CELL_MI, math.sqrt(area / CELL_BUDGET))

    route_pts = _route_points(raws, cell_mi / 2)
    index = geo.PointIndex(route_pts, cell_deg=max(0.05, buffer_mi / 69.0))

    lats = [p[1] for p in route_pts]
    lngs = [p[0] for p in route_pts]
    lat_mid = math.radians((min(lats) + max(lats)) / 2)
    dlat = cell_mi / 69.0
    dlng = cell_mi / (69.0 * max(0.2, math.cos(lat_mid)))
    pad_lat = buffer_mi / 69.0
    pad_lng = buffer_mi / (69.0 * max(0.2, math.cos(lat_mid)))
    lat0 = math.floor((min(lats) - pad_lat) / dlat) * dlat
    lng0 = math.floor((min(lngs) - pad_lng) / dlng) * dlng

    cells = []
    lat = lat0
    while lat <= max(lats) + pad_lat:
        lng = lng0
        while lng <= max(lngs) + pad_lng:
            center = (lng + dlng / 2, lat + dlat / 2)
            if index.near(center, buffer_mi):
                cells.append((lng, lat, center))
            lng += dlng
        lat += dlat

    series = providers.hourly_forecast([c[2] for c in cells], start, hours)

    features = []
    for lng, lat, center in cells:
        s = series.get(providers.lookup_key(*center))
        if s is None:
            continue
        n = min(hours, len(s))
        levels, wind, rain, snow = [], [], [], []
        for i in range(n):
            w, _g, r, sn = s.at(i)
            levels.append(risk.classify(w, r, sn, load_lb).level)
            wind.append(round(w))
            rain.append(round(r, 2))
            snow.append(round(sn, 2))
        x0, y0, x1, y1 = (round(v, 4) for v in (lng, lat, lng + dlng, lat + dlat))
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]},
                "properties": {"lv": levels, "w": wind, "r": rain, "s": snow},
            }
        )

    return {
        "start": start.isoformat().replace("+00:00", "Z"),
        "hours": hours,
        "cell_mi": round(cell_mi, 1),
        "buffer_mi": round(buffer_mi, 1),
        "cells": {"type": "FeatureCollection", "features": features},
    }
