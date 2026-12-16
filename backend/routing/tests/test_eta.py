import pytest

from routing.services import eta


def hours(x):
    return x * 3600


def drive(total_h, legs=100, hos=True):
    seg_s = [hours(total_h) / eta.TRUCK_TIME_FACTOR / legs] * legs
    seg_mi = [1.0] * legs
    return eta.timeline(seg_mi, seg_s, hos=hos)


def test_short_trip_has_no_stops():
    miles, elapsed, stops = drive(5)
    assert stops == []
    assert elapsed[-1] == pytest.approx(hours(5))
    assert miles[-1] == pytest.approx(100)


def test_break_after_8_hours_driving():
    _, elapsed, stops = drive(9)
    assert [s.kind for s in stops] == ["break"]
    assert stops[0].at_elapsed_s == pytest.approx(hours(8))
    assert elapsed[-1] == pytest.approx(hours(9.5))


def test_rest_after_11_hours_driving():
    _, elapsed, stops = drive(12)
    assert [s.kind for s in stops] == ["break", "rest"]
    # 8h drive + 0.5 break + 3h drive = 11.5h, then 10h rest, then 1h drive
    assert stops[1].at_elapsed_s == pytest.approx(hours(11.5))
    assert elapsed[-1] == pytest.approx(hours(22.5))


def test_rest_resets_break_clock():
    _, _, stops = drive(20)
    kinds = [s.kind for s in stops]
    # 8h -> break, 11h -> rest, then 8h of fresh driving (19h total) -> break
    assert kinds == ["break", "rest", "break"]


def test_hos_off_is_plain_scaled_time():
    _, elapsed, stops = drive(12, hos=False)
    assert stops == []
    assert elapsed[-1] == pytest.approx(hours(12))


def test_stop_mile_is_where_driving_paused():
    miles, _, stops = drive(9, legs=90)  # 90 miles in 9 h -> 10 mph
    assert stops[0].at_mile == pytest.approx(80, abs=1.5)
