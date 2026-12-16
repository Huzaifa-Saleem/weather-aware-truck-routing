import pytest

from routing.services import geo, planner


def test_haversine_known_distance():
    chicago, memphis = (-87.6298, 41.8781), (-90.0490, 35.1495)
    assert geo.haversine_mi(chicago, memphis) == pytest.approx(482, rel=0.01)


def test_interpolate_clamps_and_blends():
    xs, ys = [0, 10, 20], [0, 100, 300]
    assert geo.interpolate(xs, ys, -5) == 0
    assert geo.interpolate(xs, ys, 15) == 200
    assert geo.interpolate(xs, ys, 25) == 300


def test_simplify_keeps_endpoints_and_corners():
    line = [(0, 0), (1, 0.0001), (2, 0), (2, 1), (2, 2)]
    idx = geo.simplify_indices(line, 0.01)
    assert idx[0] == 0 and idx[-1] == 4
    assert 2 in idx  # the corner
    assert 1 not in idx  # the near-collinear point


def test_point_index_widens_search_for_longitude():
    # 0.3 deg of longitude at 60N is ~10.4 mi; with a 0.05 deg cell the search
    # has to look several cells away to find it.
    idx = geo.PointIndex([(10.3, 60.0)], cell_deg=0.05)
    assert idx.near((10.0, 60.0), radius_mi=11)
    assert not idx.near((10.0, 60.0), radius_mi=9)


@pytest.mark.parametrize(
    "total, interval, expected",
    [
        (60, 25, [0, 25, 50, 60]),
        (50.2, 25, [0, 25, 50.2]),  # last mark merged into the destination
        (8, 10, [0, 8]),
        (100, 50, [0, 50, 100]),
    ],
)
def test_checkpoint_miles(total, interval, expected):
    assert planner._checkpoint_miles(total, interval) == pytest.approx(expected)
