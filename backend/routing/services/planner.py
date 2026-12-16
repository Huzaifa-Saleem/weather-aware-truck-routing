"""Builds the trip plan: three routes, weather at checkpoints timed to the
truck's ETA, risk per checkpoint and per mile, and the recommendation."""
from __future__ import annotations

import math
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from . import eta as eta_mod
from . import geo, heatmap, providers, risk

METERS_PER_MI = 1609.344
MAX_ROUTES = 3
# Via points used to find extra corridors when the router returns fewer than 3.
# (fraction along the straight line, sideways offset as a fraction of its length)
VIA_CANDIDATES = [(0.5, 0.18), (0.5, -0.18), (0.5, 0.32), (0.5, -0.32), (0.35, 0.25), (0.65, -0.25)]
MAX_OVERLAP = 0.75  # a new route must leave the existing ones for >25% of its length
MAX_DETOUR = 1.6  # and must not take 60% longer than the fastest route
FORECAST_LIMIT_H = 15 * 24
HEATMAP_HOURS = 49  # 0..48 inclusive


class PlanError(Exception):
    pass


@dataclass
class TripInput:
    origin: tuple[float, float]  # (lng, lat)
    destination: tuple[float, float]
    departure: datetime  # aware
    load_lb: float
    interval_mi: int
    origin_label: str = ""
    destination_label: str = ""


# --------------------------------------------------------------------------- routes

def _overlap(candidate: providers.RawRoute, existing: list[providers.RawRoute]) -> float:
    pts = [p for e in existing for p in e.coords[:: max(1, len(e.coords) // 1500)]]
    index = geo.PointIndex(pts, cell_deg=0.05)
    sample = candidate.coords[:: max(1, len(candidate.coords) // 300)]
    near = sum(1 for p in sample if index.near(p, radius_mi=1.5))
    return near / len(sample)


def find_routes(origin, dest) -> list[providers.RawRoute]:
    routes = providers.route(origin, dest, alternatives=MAX_ROUTES)[:MAX_ROUTES]
    if not routes:
        raise PlanError("No drivable route found between those places.")
    if len(routes) >= MAX_ROUTES:
        return routes
    fastest = min(r.duration_s for r in routes)

    def via_route(c):
        try:
            return providers.route(origin, dest, via=geo.offset_point(origin, dest, *c))[0]
        except providers.ProviderError:
            return None

    # Ask for every detour at once; keep them in priority order afterwards.
    with ThreadPoolExecutor(max_workers=len(VIA_CANDIDATES)) as pool:
        candidates = list(pool.map(via_route, VIA_CANDIDATES))
    for cand in candidates:
        if len(routes) >= MAX_ROUTES:
            break
        if cand is None or cand.duration_s > fastest * MAX_DETOUR:
            continue
        if _overlap(cand, routes) > MAX_OVERLAP:
            continue
        routes.append(cand)
    routes.sort(key=lambda r: r.duration_s)
    return routes


# --------------------------------------------------------------------------- checkpoints

def _checkpoint_miles(total: float, interval: int) -> list[float]:
    """0, interval, 2*interval, ... plus the destination.

    If the last regular mark lands within half a mile of the destination it is
    merged into it, so we never sample the same spot twice.
    """
    marks = [float(m) for m in range(0, int(math.ceil(total)), interval)]
    if len(marks) > 1 and total - marks[-1] < 0.5:
        marks.pop()
    marks.append(total)
    return marks


def build_route(raw: providers.RawRoute, trip: TripInput) -> dict:
    seg_mi = [m / METERS_PER_MI for m in raw.seg_meters]
    miles, elapsed, stops = eta_mod.timeline(seg_mi, raw.seg_seconds)
    total_mi = miles[-1]
    checkpoints = []
    for mile in _checkpoint_miles(total_mi, trip.interval_mi):
        lng, lat = geo.point_at_mile(raw.coords, miles, mile)
        el = geo.interpolate(miles, elapsed, mile)
        checkpoints.append({"mile": round(mile, 1), "lng": lng, "lat": lat, "elapsed_s": el})

    keep = geo.simplify_indices(raw.coords, 0.0008)
    track = [
        [round(raw.coords[i][0], 5), round(raw.coords[i][1], 5), round(elapsed[i] / 3600, 4)]
        for i in keep
    ]
    driving_s = sum(raw.seg_seconds) * eta_mod.TRUCK_TIME_FACTOR
    return {
        "summary": raw.summary,
        "distance_mi": round(total_mi, 1),
        "driving_s": round(driving_s),
        "total_s": round(elapsed[-1]),
        "track": track,  # [lng, lat, hours since departure]
        "checkpoints": checkpoints,
        "stops": [
            {
                "kind": s.kind,
                "mile": round(s.at_mile, 1),
                "elapsed_s": round(s.at_elapsed_s),
                "duration_s": s.duration_s,
                "lng": geo.point_at_mile(raw.coords, miles, s.at_mile)[0],
                "lat": geo.point_at_mile(raw.coords, miles, s.at_mile)[1],
            }
            for s in stops
        ],
    }


# --------------------------------------------------------------------------- weather + risk

def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def apply_weather(routes: list[dict], trip: TripInput, now: datetime) -> datetime:
    start = trip.departure.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    longest = max(r["total_s"] for r in routes)
    hours = max(HEATMAP_HOURS, math.ceil(longest / 3600) + 2)
    limit = now.astimezone(timezone.utc) + timedelta(hours=FORECAST_LIMIT_H)
    hours = max(1, min(hours, int((limit - start).total_seconds() // 3600)))

    pts = [(c["lng"], c["lat"]) for r in routes for c in r["checkpoints"]]
    series = providers.hourly_forecast(pts, start, hours)

    for r in routes:
        for c in r["checkpoints"]:
            when = trip.departure + timedelta(seconds=c["elapsed_s"])
            c["eta"] = _iso(when)
            idx = round((when - start).total_seconds() / 3600)
            s = series.get(providers.lookup_key(c["lng"], c["lat"]))
            if s is None or not 0 <= idx < len(s):
                c.update(level=None, level_name="No forecast", reasons=["outside forecast range"],
                         wind_mph=None, gust_mph=None, rain_in_hr=None, snow_in_hr=None)
                continue
            wind, gust, rain, snow = s.at(idx)
            res = risk.classify(wind, rain, snow, trip.load_lb)
            c.update(
                level=res.level,
                level_name=res.name,
                reasons=res.reasons,
                wind_mph=round(wind, 1),
                gust_mph=round(gust, 1),
                rain_in_hr=round(rain, 3),
                snow_in_hr=round(snow, 3),
                forecast_hour=_iso(start + timedelta(hours=idx)),
            )
        _score(r)
    return start


def _score(route: dict) -> None:
    """A stretch between two checkpoints takes the worse of its two ends.

    Using the worse end (not the average) is deliberate: a storm at either end
    of a 50-mile stretch could be anywhere in it, so we do not dilute it.
    """
    cps = route["checkpoints"]
    segments = []
    for a, b in zip(cps, cps[1:]):
        levels = [x["level"] for x in (a, b) if x["level"] is not None]
        segments.append((b["mile"] - a["mile"], max(levels) if levels else risk.LOW))
    sc = risk.score_segments(segments, route["total_s"])
    route["score"] = sc
    route["miles_by_level"] = [round(m, 1) for m in sc.miles_by_level]
    route["avg_risk"] = round(sc.avg_risk, 3)
    route["max_level"] = max((x["level"] for x in cps if x["level"] is not None), default=0)
    route["unknown_checkpoints"] = sum(1 for x in cps if x["level"] is None)


# --------------------------------------------------------------------------- recommendation

CRITERIA = [
    (0, "No Travel miles", lambda s: s.miles_by_level[risk.NO_TRAVEL], "mi"),
    (1, "Severe miles", lambda s: s.miles_by_level[risk.SEVERE], "mi"),
    (2, "High miles", lambda s: s.miles_by_level[risk.HIGH], "mi"),
    (3, "average risk", lambda s: s.avg_risk, ""),
    (4, "travel time", lambda s: s.duration_s / 3600, "h"),
]


def explain(best: dict, others: list[dict]) -> str:
    if not others:
        return "Only one route was found."
    runner = min(others, key=lambda r: r["score"].sort_key())
    bk, rk = best["score"].sort_key(), runner["score"].sort_key()
    for pos, label, getter, unit in CRITERIA:
        if bk[pos] != rk[pos]:
            b, r = getter(best["score"]), getter(runner["score"])
            fmt = (lambda v: f"{v:.2f}") if unit == "" else (lambda v: f"{v:.1f} {unit}")
            lead = "Ties on the higher-priority checks, then w" if pos > 0 else "W"
            if pos == 4:
                return f"{lead}ins on travel time: {fmt(b)} vs {fmt(r)} for {runner['name']}."
            return f"{lead}ins on {label}: {fmt(b)} vs {fmt(r)} for {runner['name']}."
    return f"Identical to {runner['name']} on every check."


def plan(trip: TripInput, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    raws = find_routes(trip.origin, trip.destination)
    routes = [build_route(r, trip) for r in raws]
    for i, r in enumerate(routes):
        r["id"] = i
        r["name"] = f"Route {'ABC'[i]}"
        r["arrival"] = _iso(trip.departure + timedelta(seconds=r["total_s"]))
    start = apply_weather(routes, trip, now)

    best_i = risk.pick_best([r["score"] for r in routes])
    order = sorted(range(len(routes)), key=lambda i: routes[i]["score"].sort_key())
    for rank, i in enumerate(order, start=1):
        routes[i]["rank"] = rank
        routes[i]["recommended"] = i == best_i
    reason = explain(routes[best_i], [r for i, r in enumerate(routes) if i != best_i])

    heat = heatmap.build(raws, start, trip.load_lb, HEATMAP_HOURS)

    for r in routes:
        del r["score"]
        for c in r["checkpoints"]:
            c["elapsed_s"] = round(c["elapsed_s"])
            c["lng"], c["lat"] = round(c["lng"], 5), round(c["lat"], 5)
    return {
        "input": {
            "origin": {"lng": trip.origin[0], "lat": trip.origin[1], "label": trip.origin_label},
            "destination": {"lng": trip.destination[0], "lat": trip.destination[1], "label": trip.destination_label},
            "departure": _iso(trip.departure),
            "load_lb": trip.load_lb,
            "interval_mi": trip.interval_mi,
        },
        "routes": routes,
        "recommendation": {"route_id": best_i, "reason": reason},
        "heatmap": heat,
        "assumptions": {
            "truck_time_factor": eta_mod.TRUCK_TIME_FACTOR,
            "hos": "30 min break after 8 h driving; 10 h rest after 11 h driving",
            "wind": "sustained 10 m wind speed (gusts shown for context)",
            "rain": "hourly rain + showers, in/hr",
            "snow": "hourly snowfall, in/hr",
        },
    }
