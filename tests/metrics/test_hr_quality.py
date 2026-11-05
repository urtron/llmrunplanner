from datetime import date

import numpy as np
import pytest

from llmrunplanner.domain import GarminMetric, GarminMetricKind, Samples
from llmrunplanner.metrics.hr_quality import heart_rate_profile, sample_dt, valid_hr_mask
from llmrunplanner.metrics.params import HR_REST_DEFAULT, MAX_SAMPLE_GAP_S

from ..factories import make_athlete


def _series(t, hr, cadence=None):
    n = len(t)
    return Samples(
        t_s=t, hr=hr, speed_mps=[None] * n, distance_m=[None] * n, altitude_m=[None] * n, cadence=cadence or [None] * n
    )


def test_three_sample_spike_is_masked_but_neighbours_are_not():
    hr = [140] * 50
    hr[20:23] = [180] * 3
    mask = valid_hr_mask(_series(list(range(50)), hr))
    assert not mask[20:23].any()
    assert mask[:20].all()
    assert mask[23:].all()


def _cadence_run(locked_samples):
    # tętno 140 przy kadencji 80 (2 · 80 = 160, daleko); przez locked_samples próbek tętno = 160 = 2 · kadencja
    hr = [140] * 150
    for i in range(10, 10 + locked_samples):
        hr[i] = 160
    return valid_hr_mask(_series(list(range(150)), hr, [80] * 150))


def test_hr_tracking_twice_cadence_for_90_s_is_masked():
    # 91 próbek co 1 s to 90 s ciągu, czyli co najmniej CADENCE_LOCK_MIN_S = 60
    mask = _cadence_run(91)
    assert int((~mask).sum()) == 91


def test_hr_tracking_twice_cadence_for_30_s_is_not_masked():
    mask = _cadence_run(31)
    assert int((~mask).sum()) == 0


def test_sample_dt_caps_gap():
    dt = sample_dt(_series([0, 1, 601], [150] * 3))
    assert MAX_SAMPLE_GAP_S == 5
    assert dt.tolist() == [0.0, 1.0, float(MAX_SAMPLE_GAP_S)]


def test_sample_dt_first_sample_has_zero_weight():
    assert sample_dt(_series([0, 1, 2], [150] * 3))[0] == 0.0
    assert np.array_equal(sample_dt(_series([7], [150])), [0.0])


CUTOFF = date(2024, 9, 1)


def _rhr(day, value):
    return GarminMetric(athlete_id="a1", date=day, kind=GarminMetricKind.RESTING_HR, value=value)


def test_resting_hr_is_median_of_garmin_values_in_30_days_before_cutoff():
    garmin = [
        _rhr(date(2024, 8, 1), 99),  # 31 dni przed odcięciem, poza oknem
        _rhr(date(2024, 8, 2), 50),  # pierwszy dzień okna (odcięcie - 30 dni)
        _rhr(date(2024, 8, 10), 44),
        _rhr(date(2024, 8, 31), 46),
        _rhr(date(2024, 9, 1), 99),  # dzień odcięcia, poza oknem
        GarminMetric(athlete_id="a1", date=date(2024, 8, 20), kind=GarminMetricKind.LT_SPEED, value=0.4),
    ]
    p = heart_rate_profile(make_athlete(), 190, garmin, CUTOFF)
    # mediana {50, 44, 46} = 46
    assert p.hr_rest == 46
    assert p.hr_rest_source == "garmin"
    assert p.hr_max == 190
    assert p.hr_max_source == "data"


def test_resting_hr_defaults_to_60_without_garmin_values():
    p = heart_rate_profile(make_athlete(), 190, [], CUTOFF)
    assert HR_REST_DEFAULT == 60
    assert (p.hr_rest, p.hr_rest_source) == (60, "default")
    p = heart_rate_profile(make_athlete(), 190, [_rhr(date(2024, 7, 1), 45)], CUTOFF)
    assert (p.hr_rest, p.hr_rest_source) == (60, "default")


def test_resting_hr_override_wins():
    garmin = [_rhr(date(2024, 8, 10), 44)]
    p = heart_rate_profile(make_athlete(hr_rest_override=52), 190, garmin, CUTOFF)
    assert (p.hr_rest, p.hr_rest_source) == (52, "override")


def test_missing_hr_max_raises():
    with pytest.raises(ValueError):
        heart_rate_profile(make_athlete(), None, [], CUTOFF)
