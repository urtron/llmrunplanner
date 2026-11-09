from llmrunplanner.metrics.hr_quality import hr_max_from_data, valid_hr_mask

from ..factories import make_samples


def _series(*piece_lists):
    out = []
    for pieces in piece_lists:
        s = make_samples(pieces)
        out.append((s, valid_hr_mask(s)))
    return out


def _flat(peak):
    # Spokojny bieg z jednym 30-sekundowym odcinkiem na tętnie szczytowym.
    return [(120, 3.0, 150), (30, 3.0, peak), (120, 3.0, 150)]


def test_third_highest_peak_of_four():
    # szczyty 200, 195, 190, 180 -> trzeci najwyższy = 190
    assert hr_max_from_data(_series(*[_flat(p) for p in (180, 200, 190, 195)])) == 190


def test_artefact_plateau_in_one_activity_is_ignored():
    # jedna Aktywność z plateau 215 przez 60 s, dziesięć ze szczytem 190:
    # szczyty: 215, 190 x10 -> trzeci najwyższy = 190
    plateau = [(120, 3.0, 150), (60, 3.0, 215), (120, 3.0, 150)]
    assert hr_max_from_data(_series(plateau, *[_flat(190) for _ in range(10)])) == 190


def test_fewer_activities_than_rank_uses_lowest_peak():
    # szczyty 200 i 190, rangi 3 brak -> najniższy dostępny = 190
    assert hr_max_from_data(_series(_flat(200), _flat(190))) == 190


def test_single_activity():
    assert hr_max_from_data(_series(_flat(188))) == 188


def test_short_spike_does_not_raise_peak():
    # 3 próbki po 230 w biegu na 170 usuwa maska skoków; szczyt zostaje 170
    spike = [(120, 3.0, 170), (3, 3.0, 230), (120, 3.0, 170)]
    assert hr_max_from_data(_series(spike)) == 170


def test_no_valid_hr_returns_none():
    # tętno poza zakresem 35-230 w każdej próbce
    assert hr_max_from_data(_series([(60, 3.0, 20)])) is None
    assert hr_max_from_data([]) is None
