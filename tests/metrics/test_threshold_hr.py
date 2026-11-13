from datetime import date, timedelta

import pytest

from llmrunplanner.metrics.hr_quality import valid_hr_mask
from llmrunplanner.metrics.threshold import threshold_hr

from ..factories import run

D0 = date(2024, 5, 1)


def _series(*piece_lists):
    out = []
    for i, pieces in enumerate(piece_lists):
        activity, samples = run(D0 + timedelta(days=i), pieces)
        out.append((activity, samples, valid_hr_mask(samples)))
    return out


def _w(hr):
    return [(1200, 3.0, hr)]


def test_third_highest_of_best_means():
    # średnie 20 min: 180, 176, 172, 160; trzecia najwyższa to 172
    series = _series(_w(180), _w(176), _w(172), _w(160))
    assert threshold_hr(series, 200) == (172, [])


def test_too_few_activities():
    value, issues = threshold_hr(_series(_w(180), _w(176)), 200)
    assert value is None
    assert issues == ["Za mało Aktywności z ciągłym 20-minutowym pomiarem tętna: 2, wymagane co najmniej 3."]


def test_two_windows_in_one_activity_count_once():
    # Aktywność A ma dwa okna (180 i 178), B jedno (176): to 2 Aktywności, nie 3 okna
    a = [(1200, 3.0, 180), (300, 2.0, 100), (1200, 3.0, 178)]
    value, issues = threshold_hr(_series(a, _w(176)), 200)
    assert value is None
    assert "2, wymagane" in issues[0]


def test_below_plausible_range():
    # 80% z 200 = 160; trzecia najwyższa 150
    value, issues = threshold_hr(_series(_w(170), _w(160), _w(150)), 200)
    assert value is None
    assert len(issues) == 1 and "150" in issues[0] and "160–190" in issues[0]


def test_above_plausible_range():
    # 95% z 200 = 190; trzecia najwyższa 192
    value, issues = threshold_hr(_series(_w(196), _w(194), _w(192)), 200)
    assert value is None
    assert len(issues) == 1 and "192" in issues[0] and "160–190" in issues[0]


def test_short_effort_does_not_qualify():
    # 15 min ciągłego tętna 190 nie tworzy okna 20 min; kwalifikują się tylko 2 Aktywności
    value, issues = threshold_hr(_series(_w(180), _w(176), [(900, 3.0, 190)]), 200)
    assert value is None
    assert "2, wymagane" in issues[0]


def test_window_with_too_many_invalid_samples_does_not_qualify():
    # 180 z 1200 próbek bez tętna = 15% braków, powyżej dopuszczalnych 10%
    gappy = [(500, 3.0, 190), (180, 3.0, None), (520, 3.0, 190)]
    series = _series(_w(180), _w(176), _w(172), gappy)
    assert threshold_hr(series, 200) == (172, [])


@pytest.mark.parametrize("hr_max", [200])
def test_activity_without_hr_ignored(hr_max):
    series = _series(_w(180), _w(176), _w(172))
    activity, samples, mask = series[0]
    series[0] = (activity.model_copy(update={"has_hr": False}), samples, mask)
    value, issues = threshold_hr(series, hr_max)
    assert value is None and "2, wymagane" in issues[0]
