import math
from datetime import date, timedelta

import numpy as np
import pytest

from llmrunplanner.domain import ActivityMetrics, DailyLoad, HeartRateProfile, Sex, Zone
from llmrunplanner.metrics.hr_quality import valid_hr_mask
from llmrunplanner.metrics.load import daily_load, fitness, hrtss, monotony, trimp
from llmrunplanner.metrics.params import LOAD_INIT_DAYS

from ..factories import make_activity, make_samples

PROFILE = HeartRateProfile(hr_max=200, hr_rest=50, hr_max_source="override", hr_rest_source="override")


def _banister(minutes: float, hr: float) -> float:
    x = (hr - 50) / (200 - 50)
    return minutes * x * 0.64 * math.exp(1.92 * x)


def _all(samples):
    return np.ones(len(samples.t_s), dtype=bool)


def _daily(values):
    d0 = date(2024, 1, 1)
    return [DailyLoad(date=d0 + timedelta(days=i), km=0, minutes=0, trimp=v, trained=v > 0) for i, v in enumerate(values)]


def test_trimp_constant_hr():
    s = make_samples([(600, 3.0, 150)])
    # x = (150 - 50) / 150 = 2/3; 10 min * x * 0.64 * e^(1.92 x)
    expected = 10 * (2 / 3) * 0.64 * math.exp(1.92 * 2 / 3)
    assert trimp(s, valid_hr_mask(s), PROFILE, Sex.M) == pytest.approx(expected, rel=1e-9)


def test_trimp_female_coefficients():
    s = make_samples([(600, 3.0, 150)])
    expected = 10 * (2 / 3) * 0.86 * math.exp(1.67 * 2 / 3)
    assert trimp(s, valid_hr_mask(s), PROFILE, Sex.F) == pytest.approx(expected, rel=1e-9)


def test_trimp_intervals_exceed_mean_hr_equivalent():
    intervals = make_samples([(300, 3.0, 120), (300, 3.0, 180)])
    steady = make_samples([(600, 3.0, 150)])
    got_i = trimp(intervals, _all(intervals), PROFILE, Sex.M)
    got_s = trimp(steady, _all(steady), PROFILE, Sex.M)
    # 5 min przy 120 i 5 min przy 180, wzór Banistera osobno dla każdej połowy
    assert got_i == pytest.approx(_banister(5, 120) + _banister(5, 180), rel=1e-9)
    assert got_i > got_s


def test_hrtss_one_hour_at_threshold_is_100():
    s = make_samples([(3600, 3.0, 170)])
    # y = (170 - 50) / (170 - 50) = 1; 3600 / 3600 * 100 * 1
    assert hrtss(s, valid_hr_mask(s), 50, 170) == pytest.approx(100.0, abs=1e-9)


def test_fitness_empty():
    assert fitness([]) == []


def test_fitness_constant_series():
    last = fitness(_daily([50] * 100))[-1]
    assert last.ctl == pytest.approx(50.0, abs=1e-9)
    assert last.atl == pytest.approx(50.0, abs=1e-9)
    assert last.tsb == pytest.approx(0.0, abs=1e-9)


def test_atl_after_week_of_100_following_28_zeros():
    last = fitness(_daily([0] * 28 + [100] * 7))[-1]
    # atl_n = 100 * (1 - (1 - 1/7)^n), n = 7; start 0, bo średnia z pierwszych 28 dni to 0
    assert last.atl == pytest.approx(100 * (1 - (6 / 7) ** 7), abs=1e-9)


def test_ctl_initialised_from_mean_of_first_days_not_zero():
    assert LOAD_INIT_DAYS == 28
    # pierwsze 28 dni: na przemian 0 i 60, średnia 30
    series = [0, 60] * 14 + [30] * 10
    points = fitness(_daily(series))
    # dzień 1: ctl = 30 + (0 - 30) / 42 = 30 * 41 / 42 (od zera byłoby 0)
    assert points[0].ctl == pytest.approx(30 * 41 / 42, abs=1e-9)
    # dzień 1: atl = 30 + (0 - 30) / 7 = 30 * 6 / 7
    assert points[0].atl == pytest.approx(30 * 6 / 7, abs=1e-9)


def test_monotony_and_strain():
    mono, strain = monotony([0, 100, 0, 100, 0, 100, 0])
    # średnia 300/7; wariancja populacyjna = 30000/7 - (300/7)^2 = 120000/49, odchylenie sqrt(120000)/7 = 200 sqrt(3) / 7
    # monotonia = 300 / (200 sqrt(3)) = sqrt(3) / 2; strain = suma tygodnia 300 * monotonia
    assert mono == pytest.approx(math.sqrt(3) / 2, abs=1e-9)
    assert strain == pytest.approx(300 * math.sqrt(3) / 2, abs=1e-9)


def test_monotony_all_zero_week():
    assert monotony([0] * 7) == (None, None)


@pytest.mark.parametrize("n", [6, 8])
def test_monotony_requires_seven_days(n):
    with pytest.raises(ValueError):
        monotony([1.0] * n)


def _metrics(activity_id, day, trimp_value, zone_seconds):
    return ActivityMetrics(
        activity_id=activity_id,
        date=day,
        trimp=trimp_value,
        hrtss=None,
        hr_valid_share=1.0,
        zone_seconds_hr=zone_seconds,
        zone_seconds_pace=None,
        ef=None,
        is_steady=False,
        decoupling_pct=None,
    )


def test_daily_load_fills_gaps_with_zero_days():
    a1 = make_activity(date(2024, 1, 1), id="r1", duration_s=1800, distance_m=5000)
    a2 = make_activity(date(2024, 1, 4), id="r2", duration_s=3600, distance_m=10000)
    metrics = {"r1": _metrics("r1", a1.local_date, 40.0, {Zone.Z1: 600.0}), "r2": _metrics("r2", a2.local_date, 80.0, {})}
    days = daily_load([a1, a2], metrics, date(2024, 1, 1), date(2024, 1, 6))
    # końcowy dzień jest wyłączony: 1..5 stycznia
    assert [d.date for d in days] == [date(2024, 1, i) for i in range(1, 6)]
    assert [d.trained for d in days] == [True, False, False, True, False]
    assert [d.trimp for d in days] == [40.0, 0.0, 0.0, 80.0, 0.0]
    assert [d.km for d in days] == [5.0, 0.0, 0.0, 10.0, 0.0]


def test_daily_load_sums_two_runs_on_one_day():
    day = date(2024, 1, 2)
    a1 = make_activity(day, id="r1", start_hour=7, duration_s=1800, distance_m=5000)
    a2 = make_activity(day, id="r2", start_hour=18, duration_s=1200, distance_m=3000)
    metrics = {
        "r1": _metrics("r1", day, 40.0, {Zone.Z1: 600.0, Zone.Z2: 0.0}),
        "r2": _metrics("r2", day, 25.0, {Zone.Z1: 300.0, Zone.Z3: 120.0}),
    }
    (d,) = daily_load([a1, a2], metrics, day, day + timedelta(days=1))
    assert d.trimp == 65.0
    assert d.km == 8.0
    # 1800 s + 1200 s = 50 min
    assert d.minutes == pytest.approx(50.0)
    # Z1: (600 + 300) / 60 = 15 min, Z3: 120 / 60 = 2 min, zerowe Strefy pominięte
    assert d.zone_minutes == {Zone.Z1: pytest.approx(15.0), Zone.Z3: pytest.approx(2.0)}
    assert d.trained
