from datetime import date

import pytest

from llmrunplanner.domain import CriticalSpeed, SubSport, Threshold
from llmrunplanner.metrics.aerobic import decoupling, efficiency_factor, is_steady
from llmrunplanner.metrics.hr_quality import valid_hr_mask
from llmrunplanner.metrics.zones import zone_bounds

from ..factories import run

DAY = date(2024, 6, 1)
# Z1 poniżej 153 bpm, Z2 153-162
_cs = CriticalSpeed(cv_mps=1000 / 300, d_prime_m=200, r2=1.0, efforts=[], valid=True, issues=[])
ZONES = zone_bounds(
    Threshold(critical_speed=_cs, pace_s_per_km=300.0, hr_bpm=180, hr_issues=[], window_days=182, uncertain=False, warnings=[])
)


def _check(pieces, **kw):
    activity, samples = run(DAY, pieces, **kw)
    mask = valid_hr_mask(samples)
    steady = is_steady(activity, samples, mask, ZONES)
    return activity, samples, mask, steady


def test_ef_of_steady_run():
    activity, samples, mask, _ = _check([(1500, 3.0, 150)])
    # prędkość 3,0 m/s * 60 = 180 m/min, tętno 150: EF = 180 / 150
    assert efficiency_factor(activity, samples, mask, ZONES) == pytest.approx(1.2, abs=1e-9)


def test_ef_none_for_short_run():
    activity, samples, mask, _ = _check([(1000, 3.0, 150)])
    assert efficiency_factor(activity, samples, mask, ZONES) is None


def test_ef_none_for_hard_run():
    # tętno 175 to Z4 (171-180), poza Z1-Z2: udział spokojnego tempa 0 < 0,8
    activity, samples, mask, _ = _check([(1500, 3.0, 175)])
    assert efficiency_factor(activity, samples, mask, ZONES) is None


def test_treadmill_has_no_ef_and_no_decoupling():
    activity, samples, mask, steady = _check([(3600, 3.0, 140)], sub_sport=SubSport.TREADMILL)
    assert efficiency_factor(activity, samples, mask, ZONES) is None
    assert not steady
    assert decoupling(samples, mask, steady) is None


def test_decoupling_second_half_hr_5_percent_higher():
    # t = 0..2099 przy 140, t = 2100..3600 przy 147 (= 140 * 1,05); część po pominięciu 600 s dzieli się w punkcie
    # (600 + 3600) / 2 = 2100, więc połowy to dokładnie 140 i 147
    activity, samples, mask, steady = _check([(2099, 3.0, 140), (1501, 3.0, 147)])
    assert steady
    # EF2 / EF1 = 140 / 147 = 1 / 1,05; decoupling = (1 - 1 / 1,05) * 100
    assert decoupling(samples, mask, steady) == pytest.approx((1 - 1 / 1.05) * 100, abs=1e-9)


def test_decoupling_ignores_first_10_minutes():
    # pierwsze 600 s (t = 0..599) przy tętnie 120 nie wchodzi do żadnej połowy
    activity, samples, mask, steady = _check([(599, 3.0, 120), (1500, 3.0, 140), (1501, 3.0, 147)])
    assert steady
    assert decoupling(samples, mask, steady) == pytest.approx((1 - 140 / 147) * 100, abs=1e-9)


def test_short_run_is_not_steady_and_has_no_decoupling():
    # 30 min < STEADY_MIN_DURATION_S = 45 min
    activity, samples, mask, steady = _check([(1800, 3.0, 140)])
    assert not steady
    assert decoupling(samples, mask, steady) is None


def test_run_with_interval_block_is_not_steady():
    # tętno stałe w Z1, żeby wyłączyć tylko kryterium zmienności tempa: minuta 4,0 m/s, minuta 2,0 m/s
    pieces = [(60, 4.0 if k % 2 == 0 else 2.0, 140) for k in range(60)]
    activity, samples, mask, steady = _check(pieces)
    assert not steady
    assert decoupling(samples, mask, steady) is None
    # ten sam czas i dystans w równym tempie jest równy (kontrola, że to zmienność tempa decyduje)
    _, _, _, steady_even = _check([(3600, 3.0, 140)])
    assert steady_even
