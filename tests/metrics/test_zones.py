from datetime import date

import numpy as np
import pytest

from llmrunplanner.domain import CriticalSpeed, Threshold, Zone
from llmrunplanner.metrics.hr_quality import sample_dt, valid_hr_mask
from llmrunplanner.metrics.zones import SEILER_ZONE, time_in_zones_hr, time_in_zones_pace, zone_bounds, zone_of_hr, zone_of_pace

from ..factories import make_activity, make_samples


def _threshold(pace=300.0, hr=180):
    cs = CriticalSpeed(cv_mps=1000 / pace, d_prime_m=200, r2=1.0, efforts=[], valid=True, issues=[])
    return Threshold(critical_speed=cs, pace_s_per_km=pace, hr_bpm=hr, hr_issues=[], window_days=182, uncertain=False, warnings=[])


ZONES = zone_bounds(_threshold())


def test_hr_bounds():
    # 180 * (0,85; 0,90; 0,95; 1,00)
    assert [z.hr_high for z in ZONES[:4]] == pytest.approx([153.0, 162.0, 171.0, 180.0])
    assert [z.hr_low for z in ZONES[1:]] == pytest.approx([153.0, 162.0, 171.0, 180.0])
    assert ZONES[0].hr_low is None and ZONES[4].hr_high is None


def test_pace_bounds():
    # 300 * (1,295; 1,135; 1,055; 1,005)
    assert [z.pace_fast_s_per_km for z in ZONES[:4]] == pytest.approx([388.5, 340.5, 316.5, 301.5])
    assert [z.pace_slow_s_per_km for z in ZONES[1:]] == pytest.approx([388.5, 340.5, 316.5, 301.5])
    assert ZONES[0].pace_slow_s_per_km is None and ZONES[4].pace_fast_s_per_km is None


def test_pace_mid_is_factor_of_threshold_pace():
    # 300 * (1,35; 1,215; 1,095; 1,03; 0,97)
    assert [z.pace_mid_s_per_km for z in ZONES] == pytest.approx([405.0, 364.5, 328.5, 309.0, 291.0])


@pytest.mark.parametrize(
    ("hr", "zone"),
    [(100, "Z1"), (152.9, "Z1"), (153, "Z2"), (161.9, "Z2"), (162, "Z3"), (170.9, "Z3"), (171, "Z4"), (179.9, "Z4"), (180, "Z5"), (200, "Z5")],
)
def test_zone_of_hr_at_boundaries(hr, zone):
    assert zone_of_hr(hr, ZONES).value == zone


@pytest.mark.parametrize(
    ("pace", "zone"),
    [
        (450, "Z1"),
        (388.6, "Z1"),
        (388.5, "Z2"),  # granica należy do szybszej Strefy
        (340.6, "Z2"),
        (340.5, "Z3"),
        (316.6, "Z3"),
        (316.5, "Z4"),
        (301.6, "Z4"),
        (250, "Z5"),
    ],
)
def test_zone_of_pace_at_boundaries(pace, zone):
    assert zone_of_pace(pace, ZONES).value == zone


@pytest.mark.parametrize(("i", "zone"), [(0, "Z2"), (1, "Z3"), (2, "Z4"), (3, "Z5")])
def test_zone_of_pace_exactly_on_computed_bound_is_faster_zone(i, zone):
    # 1,005 * 300 nie ma dokładnej reprezentacji, więc granicę bierzemy z obliczonych granic Stref
    assert zone_of_pace(ZONES[i].pace_fast_s_per_km, ZONES).value == zone


def test_zone_of_hr_vectorised():
    assert [z.value for z in zone_of_hr(np.array([100.0, 175.0, 190.0]), ZONES)] == ["Z1", "Z4", "Z5"]


def test_zone_bounds_none_when_threshold_component_missing():
    assert zone_bounds(_threshold().model_copy(update={"hr_bpm": None})) is None
    assert zone_bounds(_threshold().model_copy(update={"pace_s_per_km": None})) is None


def test_seiler_mapping():
    assert [SEILER_ZONE[z] for z in Zone] == [1, 1, 2, 3, 3]


def test_time_in_zones_hr_splits_by_piece_duration():
    # tętno 140 (Z1, poniżej 153) przez 300 s i 170 (Z3, 162-171) przez 200 s; próbka t=0 ma wagę 0
    s = make_samples([(300, 3.0, 140), (200, 3.0, 170)])
    seconds = time_in_zones_hr(s, valid_hr_mask(s), ZONES)
    assert seconds == {Zone.Z1: 300.0, Zone.Z2: 0.0, Zone.Z3: 200.0, Zone.Z4: 0.0, Zone.Z5: 0.0}


def test_time_in_zones_pace_constant_speed_in_one_zone():
    # 3,0 m/s = 333,3 s/km, między 316,5 a 340,5: Z3; wszystkie 500 s
    s = make_samples([(300, 3.0, 140), (200, 3.0, 170)])
    activity = make_activity(date(2024, 5, 1), duration_s=500, distance_m=1500.0)
    seconds = time_in_zones_pace(activity, s, ZONES)
    assert seconds[Zone.Z3] == pytest.approx(float(sample_dt(s).sum()))
    assert sum(v for z, v in seconds.items() if z != Zone.Z3) == 0.0
