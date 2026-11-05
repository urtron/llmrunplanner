import pytest

from llmrunplanner.domain import CriticalSpeed, Distance
from llmrunplanner.metrics.prediction import race_predictions

# CV = 4 m/s, D' = 200 m: t(5 km) = (5000 - 200) / 4 = 1200 s
CS = CriticalSpeed(cv_mps=4.0, d_prime_m=200.0, r2=1.0, efforts=[], valid=True, issues=[])


def _by_key():
    return {(p.distance, p.exponent): p.time_s for p in race_predictions(CS)}


def test_twelve_predictions():
    assert len(race_predictions(CS)) == 12


@pytest.mark.parametrize("b", [1.06, 1.08, 1.10])
def test_riegel_from_reference_5k(b):
    d = _by_key()
    # t = 1200 * (D / 5)^b
    assert d[(Distance.K5, b)] == pytest.approx(1200.0, abs=1e-9)
    assert d[(Distance.K10, b)] == pytest.approx(1200 * 2**b, rel=1e-9)
    assert d[(Distance.HM, b)] == pytest.approx(1200 * (21.0975 / 5) ** b, rel=1e-9)
    assert d[(Distance.M, b)] == pytest.approx(1200 * (42.195 / 5) ** b, rel=1e-9)


def test_larger_exponent_gives_slower_marathon():
    d = _by_key()
    assert d[(Distance.M, 1.06)] < d[(Distance.M, 1.08)] < d[(Distance.M, 1.10)]


def test_invalid_critical_speed_gives_no_predictions():
    assert race_predictions(CS.model_copy(update={"valid": False})) == []
    assert race_predictions(CS.model_copy(update={"cv_mps": None})) == []
    assert race_predictions(CS.model_copy(update={"d_prime_m": None})) == []
