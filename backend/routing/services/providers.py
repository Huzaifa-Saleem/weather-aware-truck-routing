"""Thin clients for the third-party APIs: OSRM (routes), Open-Meteo (weather),
Photon (geocoding). All free and keyless. Responses are cached briefly so that
moving the interval selector or re-running the same trip is instant.
"""
from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import requests
from django.conf import settings
from django.core.cache import cache

TIMEOUT = 20
SESSION = requests.Session()
SESSION.headers["User-Agent"] = "spotter-truck-routing-demo/1.0"


class ProviderError(Exception):
    pass


def _get(url: str, params: dict) -> requests.Response:
    try:
        return SESSION.get(url, params=params, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise ProviderError(f"could not reach {url.split('/')[2]}") from exc


def _cached(key_parts: object, ttl: int, fn):
    key = "p:" + hashlib.sha1(json.dumps(key_parts, sort_keys=True).encode()).hexdigest()
    hit = cache.get(key)
    if hit is not None:
        return hit
    value = fn()
    cache.set(key, value, ttl)
    return value


# --------------------------------------------------------------------------- routing

@dataclass
class RawRoute:
    coords: list[tuple[float, float]]  # every vertex, (lng, lat)
    seg_meters: list[float]  # len = len(coords) - 1
    seg_seconds: list[float]
    distance_m: float
    duration_s: float
    summary: str


def _osrm(points: list[tuple[float, float]], alternatives: int) -> list[RawRoute]:
    path = ";".join(f"{lng:.5f},{lat:.5f}" for lng, lat in points)
    params = {
        "overview": "full",
        "geometries": "geojson",
        "annotations": "distance,duration",
        "steps": "true",  # needed for leg summaries (road names)
        "alternatives": str(alternatives) if alternatives else "false",
    }

    def fetch():
        url = f"{settings.OSRM_URL}/route/v1/driving/{path}"
        r = _get(url, params)
        if r.status_code != 200:
            raise ProviderError(f"Routing service returned {r.status_code}")
        data = r.json()
        if data.get("code") != "Ok":
            raise ProviderError(data.get("message") or "No route found between those places")
        return data

    data = _cached(["osrm", path, params], 900, fetch)
    routes = []
    for rt in data["routes"]:
        dist, dur = [], []
        for leg in rt["legs"]:
            dist += leg["annotation"]["distance"]
            dur += leg["annotation"]["duration"]
        coords = [tuple(c) for c in rt["geometry"]["coordinates"]]
        routes.append(
            RawRoute(coords, dist, dur, rt["distance"], rt["duration"], _summary(rt))
        )
    return routes


def _summary(rt: dict) -> str:
    names = [leg.get("summary", "") for leg in rt["legs"]]
    names = [n for n in ", ".join(names).split(", ") if n]
    seen: list[str] = []
    for n in names:
        if n not in seen:
            seen.append(n)
    return " / ".join(seen[:3]) or "Route"


def route(origin: tuple[float, float], dest: tuple[float, float], via=None, alternatives: int = 3):
    pts = [origin] + ([via] if via else []) + [dest]
    return _osrm(pts, 0 if via else alternatives)


# --------------------------------------------------------------------------- weather

HOURLY_VARS = ["wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall"]
MAX_LOCATIONS_PER_CALL = 100


@dataclass
class HourlySeries:
    start: datetime  # UTC, on the hour
    wind: list[float]  # mph, sustained 10 m wind
    gust: list[float]  # mph
    rain: list[float]  # in/hr, rain + convective showers
    snow: list[float]  # in/hr, snowfall

    def at(self, i: int):
        return self.wind[i], self.gust[i], self.rain[i], self.snow[i]

    def __len__(self):
        return len(self.wind)


def _round_loc(lng: float, lat: float) -> tuple[float, float]:
    # Snap to a 0.05 deg (~5 km) lattice. That is finer than the weather models
    # behind Open-Meteo (~3-13 km), and it lets overlapping route stretches and
    # repeat plans share one lookup, which matters because the free API counts
    # every location as a call (600/min).
    return (round(round(lng * 20) / 20, 2), round(round(lat * 20) / 20, 2))


class WeatherRateLimited(ProviderError):
    pass


def _series_from(res: dict, start: datetime) -> HourlySeries:
    h = res["hourly"]
    n = len(h["time"])
    num = lambda xs: [float(x) if x is not None else 0.0 for x in xs]  # noqa: E731
    rain = num(h["rain"])
    showers = num(h.get("showers") or [0.0] * n)
    return HourlySeries(
        start=start,
        wind=num(h["wind_speed_10m"]),
        gust=num(h["wind_gusts_10m"]),
        rain=[a + b for a, b in zip(rain, showers)],
        snow=num(h["snowfall"]),
    )


def hourly_forecast(
    points: list[tuple[float, float]], start: datetime, hours: int
) -> dict[tuple[float, float], HourlySeries]:
    """Hourly weather for each point from `start` (UTC hour) for `hours` hours.

    Keyed by the snapped (lng, lat) that `lookup_key` gives. Each location is
    cached on its own, so a second plan only pays for locations it has not
    seen in the last 15 minutes.
    """
    start = start.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    end = start + timedelta(hours=hours - 1)
    window = (start.strftime("%Y-%m-%dT%H:%M"), end.strftime("%Y-%m-%dT%H:%M"))
    unique = sorted({_round_loc(*p) for p in points})
    key = lambda loc: f"wx:{loc[0]}:{loc[1]}:{window[0]}:{window[1]}"  # noqa: E731

    out: dict[tuple[float, float], HourlySeries] = {}
    cached = cache.get_many([key(loc) for loc in unique])
    missing = []
    for loc in unique:
        hit = cached.get(key(loc))
        if hit is not None:
            out[loc] = hit
        else:
            missing.append(loc)

    chunks = [missing[i : i + MAX_LOCATIONS_PER_CALL] for i in range(0, len(missing), MAX_LOCATIONS_PER_CALL)]

    def fetch_chunk(chunk):
        params = {
            "latitude": ",".join(f"{lat:.2f}" for _, lat in chunk),
            "longitude": ",".join(f"{lng:.2f}" for lng, _ in chunk),
            "hourly": ",".join(HOURLY_VARS),
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "GMT",
            "start_hour": window[0],
            "end_hour": window[1],
        }
        if settings.OPEN_METEO_API_KEY:
            params["apikey"] = settings.OPEN_METEO_API_KEY
        r = _get(settings.OPEN_METEO_URL, params)
        if r.status_code != 200:
            try:
                reason = r.json().get("reason")
            except ValueError:
                reason = None
            if r.status_code == 429 or (reason and "limit" in reason.lower()):
                raise WeatherRateLimited(
                    "The free weather API's per-minute limit was hit. Wait about a minute and try again."
                )
            raise ProviderError(reason or f"Weather service returned {r.status_code}")
        data = r.json()
        return chunk, data if isinstance(data, list) else [data]

    fresh = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for chunk, results in pool.map(fetch_chunk, chunks):
            for loc, res in zip(chunk, results):
                fresh[loc] = _series_from(res, start)
    if fresh:
        cache.set_many({key(loc): s for loc, s in fresh.items()}, 900)
    out.update(fresh)
    return out


def lookup_key(lng: float, lat: float) -> tuple[float, float]:
    return _round_loc(lng, lat)


# --------------------------------------------------------------------------- geocoding

def geocode(query: str, limit: int = 5) -> list[dict]:
    params = {"q": query, "limit": limit, "lang": "en", "lat": 39.8, "lon": -98.6}

    def fetch():
        r = _get(settings.PHOTON_URL, params)
        if r.status_code != 200:
            raise ProviderError(f"Geocoder returned {r.status_code}")
        return r.json()

    data = _cached(["geo", params], 86400, fetch)
    results = []
    for f in data.get("features", []):
        p = f["properties"]
        lng, lat = f["geometry"]["coordinates"]
        parts = [p.get("name"), p.get("city") if p.get("city") != p.get("name") else None, p.get("state"), p.get("countrycode")]
        label = ", ".join(x for x in parts if x)
        results.append({"label": label, "lng": lng, "lat": lat})
    return results
