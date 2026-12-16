import pytest

from routing.services import risk
from routing.services.risk import HIGH, LOW, MODERATE, NO_TRAVEL, SEVERE


@pytest.mark.parametrize(
    "mph, expected",
    [(0, LOW), (24.9, LOW), (25, MODERATE), (34.9, MODERATE), (35, HIGH), (44.9, HIGH),
     (45, SEVERE), (54.9, SEVERE), (55, NO_TRAVEL), (80, NO_TRAVEL)],
)
def test_wind_bands(mph, expected):
    assert risk.wind_level(mph) == expected


@pytest.mark.parametrize(
    "rate, expected",
    [(0, LOW), (0.09, LOW), (0.10, MODERATE), (0.25, HIGH), (0.49, HIGH), (0.50, SEVERE),
     (1.00, SEVERE), (1.01, NO_TRAVEL)],
)
def test_rain_bands(rate, expected):
    assert risk.rain_level(rate) == expected


@pytest.mark.parametrize(
    "rate, expected",
    [(0.4, LOW), (0.5, MODERATE), (1.0, HIGH), (2.0, SEVERE), (3.0, SEVERE), (3.1, NO_TRAVEL)],
)
def test_snow_bands(rate, expected):
    assert risk.snow_level(rate) == expected


def test_worst_condition_wins():
    r = risk.classify(wind_mph=10, rain_in_hr=0.3, snow_in_hr=0.6, load_lb=10_000)
    assert r.level == HIGH
    assert r.reasons == ["rain High"]


class TestLoadRules:
    def test_55_mph_is_no_travel_for_any_load(self):
        assert risk.classify(55, 0, 0, load_lb=0).level == NO_TRAVEL

    def test_45_54_mph_heavy_load_is_no_travel(self):
        assert risk.classify(48, 0, 0, load_lb=30_001).level == NO_TRAVEL

    def test_45_54_mph_at_30000_lb_stays_severe(self):
        # "> 30,000 lb" is strict
        assert risk.classify(48, 0, 0, load_lb=30_000).level == SEVERE

    def test_35_44_mph_over_40000_lb_is_severe(self):
        r = risk.classify(40, 0, 0, load_lb=40_001)
        assert r.level == SEVERE
        assert "40,000" in r.reasons[0]

    def test_35_44_mph_light_load_stays_high(self):
        assert risk.classify(40, 0, 0, load_lb=40_000).level == HIGH

    def test_load_rule_never_lowers_level(self):
        # heavy snow is already No Travel; the wind+load rule must not downgrade it
        assert risk.classify(40, 0, 3.5, load_lb=45_000).level == NO_TRAVEL


class TestRanking:
    def score(self, miles, duration_h=10):
        return risk.score_segments(miles, duration_h * 3600)

    def test_fewest_severe_miles_beats_faster_route(self):
        a = self.score([(90, LOW), (10, SEVERE)], duration_h=5)
        b = self.score([(150, HIGH)], duration_h=9)
        assert risk.pick_best([a, b]) == 1

    def test_high_miles_break_severe_tie(self):
        a = self.score([(80, LOW), (20, HIGH)])
        b = self.score([(95, LOW), (5, HIGH)])
        assert risk.pick_best([a, b]) == 1

    def test_average_risk_breaks_high_tie(self):
        a = self.score([(50, LOW), (50, MODERATE)])
        b = self.score([(90, LOW), (10, MODERATE)])
        assert risk.pick_best([a, b]) == 1

    def test_travel_time_is_last_tiebreak(self):
        a = self.score([(100, LOW)], duration_h=8)
        b = self.score([(100, LOW)], duration_h=7)
        assert risk.pick_best([a, b]) == 1

    def test_no_travel_miles_are_worst(self):
        a = self.score([(99, LOW), (1, NO_TRAVEL)])
        b = self.score([(50, SEVERE), (50, LOW)])
        assert risk.pick_best([a, b]) == 1

    def test_average_is_distance_weighted(self):
        s = self.score([(30, LOW), (10, SEVERE)])
        assert s.avg_risk == pytest.approx(0.75)
