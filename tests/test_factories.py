from datetime import date

from .factories import make_samples, run


def test_make_samples_single_piece():
    # 600 s * 3,0 m/s = 1800 m; 1 Hz daje 601 punktów
    s = make_samples([(600, 3.0, 150)])
    assert len(s.t_s) == 601
    assert s.distance_m[-1] == 1800.0
    assert all(h == 150 for h in s.hr)


def test_run_derives_duration_and_distance():
    day = date(2024, 5, 1)
    activity, samples = run(day, [(600, 3.0, 150)])
    assert activity.duration_s == 600
    assert activity.distance_m == 1800.0
    assert activity.local_date == day
    assert len(samples.t_s) == 601
