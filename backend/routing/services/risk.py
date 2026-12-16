"""Weather risk classification and route ranking.

Levels are integers so they can be compared, averaged and sent to the map as-is:
0 Low, 1 Moderate, 2 High, 3 Severe, 4 No Travel.

Threshold bands follow the assessment table. A value sitting exactly on a
boundary goes to the higher band (25 mph wind is Moderate, 0.25 in/hr rain is
High), except where the table uses a strict ">" for No Travel (rain > 1.00,
snow > 3.0), so 1.00 in/hr rain is Severe and 1.01 is No Travel.
"""
from __future__ import annotations

from dataclasses import dataclass, field

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = range(5)
LEVEL_NAMES = ["Low", "Moderate", "High", "Severe", "No Travel"]

# Lower bound (inclusive) of Moderate, High, Severe. No Travel handled separately.
WIND_BANDS = (25.0, 35.0, 45.0)
WIND_NO_TRAVEL = 55.0  # >= 55 mph
RAIN_BANDS = (0.10, 0.25, 0.50)
RAIN_NO_TRAVEL = 1.00  # > 1.00 in/hr
SNOW_BANDS = (0.5, 1.0, 2.0)
SNOW_NO_TRAVEL = 3.0  # > 3.0 in/hr


def _band(value: float, bands: tuple[float, float, float]) -> int:
    level = LOW
    for i, lower in enumerate(bands, start=1):
        if value >= lower:
            level = i
    return level


def wind_level(mph: float) -> int:
    if mph >= WIND_NO_TRAVEL:
        return NO_TRAVEL
    return _band(mph, WIND_BANDS)


def rain_level(in_per_hr: float) -> int:
    if in_per_hr > RAIN_NO_TRAVEL:
        return NO_TRAVEL
    return _band(in_per_hr, RAIN_BANDS)


def snow_level(in_per_hr: float) -> int:
    if in_per_hr > SNOW_NO_TRAVEL:
        return NO_TRAVEL
    return _band(in_per_hr, SNOW_BANDS)


@dataclass
class RiskResult:
    level: int
    reasons: list[str] = field(default_factory=list)

    @property
    def name(self) -> str:
        return LEVEL_NAMES[self.level]


def classify(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float) -> RiskResult:
    """Risk at one point: the worst of wind, rain and snow, then load rules on top."""
    parts = {
        "wind": wind_level(wind_mph),
        "rain": rain_level(rain_in_hr),
        "snow": snow_level(snow_in_hr),
    }
    level = max(parts.values())
    reasons = [
        f"{k} {LEVEL_NAMES[v]}" for k, v in parts.items() if v == level and v > LOW
    ]

    # Load rules only ever raise the level.
    if 45.0 <= wind_mph < 55.0 and load_lb > 30_000 and level < NO_TRAVEL:
        level = NO_TRAVEL
        reasons = [f"wind {wind_mph:.0f} mph with load over 30,000 lb"]
    elif 35.0 <= wind_mph < 45.0 and load_lb > 40_000 and level < SEVERE:
        level = SEVERE
        reasons = [f"wind {wind_mph:.0f} mph with load over 40,000 lb"]

    return RiskResult(level=level, reasons=reasons)


@dataclass
class RouteScore:
    miles_by_level: list[float]  # index = level
    avg_risk: float  # distance-weighted mean level
    duration_s: float

    def sort_key(self) -> tuple:
        # No Travel is not in the brief's list but is clearly worse than Severe,
        # so it is compared first. Then the brief's order: Severe miles, High
        # miles, average risk, travel time. Rounding stops float noise from
        # deciding a tie.
        return (
            round(self.miles_by_level[NO_TRAVEL], 1),
            round(self.miles_by_level[SEVERE], 1),
            round(self.miles_by_level[HIGH], 1),
            round(self.avg_risk, 3),
            self.duration_s,
        )


def score_segments(segments: list[tuple[float, int]], duration_s: float) -> RouteScore:
    """segments: (miles, level) pairs covering the whole route."""
    miles = [0.0] * 5
    for seg_miles, level in segments:
        miles[level] += seg_miles
    total = sum(miles)
    avg = sum(m * lvl for lvl, m in enumerate(miles)) / total if total else 0.0
    return RouteScore(miles_by_level=miles, avg_risk=avg, duration_s=duration_s)


def pick_best(scores: list[RouteScore]) -> int:
    return min(range(len(scores)), key=lambda i: scores[i].sort_key())
