from datetime import date, timedelta

import pytest

from llmrunplanner.domain import BestEffort
from llmrunplanner.metrics.hr_quality import valid_hr_mask
from llmrunplanner.metrics.threshold import critical_speed, estimate_threshold, threshold_warnings

from ..factories import run

CUTOFF = date(2024, 9, 1)
D_PRIME_REASON = (
    "D′ poniżej 100 m: najlepsze odcinki były prawdopodobnie niemaksymalne, tempo progowe może być zbyt wolne."
)
ONE_ACTIVITY_REASON = "Wszystkie odcinki pochodzą z jednej Aktywności: Próg tempa opiera się na jednym biegu."


def _efforts(durations, cv=4.0, d_prime=200.0, ids=None):
    ids = ids or [f"a{i}" for i in range(len(durations))]
    return [
        BestEffort(duration_s=t, distance_m=cv * t + d_prime, activity_id=i, date=CUTOFF)
        for t, i in zip(durations, ids)
    ]


def _items(*runs_):
    return [(a, s, valid_hr_mask(s)) for a, s in runs_]


def _maximal_run(day, cv=4.0, d_prime_m=60.0, activity_id=None):
    # 180 s szybciej, potem 1620 s ze stałą prędkością cv: najlepsze okno t >= 180 zaczyna się na starcie,
    # dystans = cv·t + 180·(v1 − cv) = cv·t + d_prime_m, v1 = cv + d_prime_m / 180
    v1 = cv + d_prime_m / 180
    kw = {"id": activity_id} if activity_id else {}
    return run(day, [(180, v1, 150), (1620, cv, 150)], **kw)


def test_critical_speed_exact_line():
    cs = critical_speed(_efforts([180, 600, 1200]))
    # y = 4,0·t + 200 -> CV 4,0 m/s, D′ 200 m
    assert cs.valid
    assert cs.cv_mps == pytest.approx(4.0, abs=1e-9)
    assert cs.d_prime_m == pytest.approx(200.0, abs=1e-6)
    assert 1000.0 / cs.cv_mps == pytest.approx(250.0, abs=1e-9)
    assert threshold_warnings(cs) == []


def test_small_d_prime_is_valid_but_uncertain():
    cs = critical_speed(_efforts([180, 600, 1200], d_prime=60.0))
    assert cs.valid
    assert cs.d_prime_m == pytest.approx(60.0, abs=1e-6)
    assert threshold_warnings(cs) == [D_PRIME_REASON]


def test_two_durations_are_invalid_with_no_warnings():
    cs = critical_speed(_efforts([180, 1200]))
    assert not cs.valid
    assert threshold_warnings(cs) == []


def test_single_activity_efforts_are_uncertain():
    cs = critical_speed(_efforts([180, 600, 1200], ids=["x", "x", "x"]))
    assert cs.valid
    assert threshold_warnings(cs) == [ONE_ACTIVITY_REASON]


def test_both_reasons_in_order():
    cs = critical_speed(_efforts([180, 600, 1200], d_prime=60.0, ids=["x", "x", "x"]))
    assert threshold_warnings(cs) == [D_PRIME_REASON, ONE_ACTIVITY_REASON]


def test_scattered_efforts_are_accepted_without_r2_gate():
    # odchyłki od prostej 4t + 200: +500, -500, +500, -500, +500 (rozrzut dużo większy od nachylenia na tej rozpiętości)
    durations = [180, 300, 600, 900, 1200]
    noise = [500, -500, 500, -500, 500]
    efforts = [
        BestEffort(duration_s=t, distance_m=4.0 * t + 200 + n, activity_id=f"a{t}", date=CUTOFF)
        for t, n in zip(durations, noise)
    ]
    cs = critical_speed(efforts)
    assert cs.r2 is not None and cs.r2 < 0.95
    assert cs.valid
    assert cs.issues == []


def test_estimate_single_run_is_uncertain_with_both_reasons():
    items = _items(_maximal_run(CUTOFF - timedelta(days=5), cv=4.0, d_prime_m=60.0))
    th = estimate_threshold(items, 190, 50, CUTOFF)
    # y = 4,0·t + 60 -> CV 4,0 m/s -> 250 s/km; D′ 60 m < 100
    assert th.pace_s_per_km == pytest.approx(250.0, abs=1e-6)
    assert th.uncertain is True
    assert th.warnings == [D_PRIME_REASON, ONE_ACTIVITY_REASON]
    assert th.window_days == 182


def test_estimate_invalid_fit_is_not_uncertain():
    items = _items(run(CUTOFF - timedelta(days=5), [(100, 3.0, 150)]))  # za krótki na odcinki
    th = estimate_threshold(items, 190, 50, CUTOFF)
    assert th.pace_s_per_km is None
    assert th.uncertain is False
    assert th.warnings == []
    assert th.window_days == 182


def test_window_edge_is_182_days():
    old = _maximal_run(CUTOFF - timedelta(days=183), activity_id="old")
    edge = _maximal_run(CUTOFF - timedelta(days=182), activity_id="edge")
    th = estimate_threshold(_items(old, edge), 190, 50, CUTOFF)
    assert {e.activity_id for e in th.critical_speed.efforts} == {"edge"}


def test_threshold_hr_uses_the_same_182_day_window():
    items = _items(
        run(CUTOFF - timedelta(days=10), [(1300, 3.0, 170)]),
        run(CUTOFF - timedelta(days=20), [(1300, 3.0, 170)]),
        run(CUTOFF - timedelta(days=150), [(1300, 3.0, 170)]),
    )
    th = estimate_threshold(items, 190, 50, CUTOFF)
    assert th.hr_bpm == 170


def test_estimate_valid_fit_from_two_activities_is_not_uncertain():
    # A (1000 s): 180 s szybciej, potem 820 s ze stałą prędkością 4,0 -> odcinki t <= 1000 leżą na prostej 4,0·t + 150;
    # B (1800 s): ta sama konstrukcja, ale tylko B ma odcinek 1200 s. Przy remisie wygrywa pierwsza Aktywność (A).
    # D′ = 150 m >= 100, odcinki z dwóch Aktywności -> brak powodów niepewności.
    a = run(CUTOFF - timedelta(days=5), [(180, 4.0 + 150 / 180, 150), (820, 4.0, 150)], id="A")
    b = _maximal_run(CUTOFF - timedelta(days=9), cv=4.0, d_prime_m=150.0, activity_id="B")
    th = estimate_threshold(_items(a, b), 190, 50, CUTOFF)
    cs = th.critical_speed
    assert cs.valid
    assert len({e.activity_id for e in cs.efforts}) >= 2
    assert cs.d_prime_m == pytest.approx(150.0, abs=1e-6)
    assert th.pace_s_per_km == pytest.approx(250.0, abs=1e-6)
    assert th.uncertain is False
    assert th.warnings == []


def test_threshold_hr_ignores_runs_older_than_the_window():
    # 20-minutowe średnie w oknie: 170, 170, 165, a przed oknem (183 dni) 180; trzecia najwyższa z okna to 165,
    # ze starym biegiem byłoby 170. 165 / 190 = 86,8% mieści się w 80–95% tętna maksymalnego.
    items = _items(
        run(CUTOFF - timedelta(days=10), [(1300, 3.0, 170)]),
        run(CUTOFF - timedelta(days=20), [(1300, 3.0, 170)]),
        run(CUTOFF - timedelta(days=30), [(1300, 3.0, 165)]),
        run(CUTOFF - timedelta(days=183), [(1300, 3.0, 180)]),
    )
    th = estimate_threshold(items, 190, 50, CUTOFF)
    assert th.hr_bpm == 165
