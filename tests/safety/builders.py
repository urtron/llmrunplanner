from datetime import date, timedelta
from functools import cache

from llmrunplanner.domain import (
    AthleteMetrics,
    Distance,
    HistorySummary,
    RacePrediction,
    Threshold,
)
from llmrunplanner.metrics import compute_athlete_metrics
from llmrunplanner.metrics.zones import zone_bounds
from llmrunplanner.safety.params import GATE_EXPONENTS
from llmrunplanner.summary import build_history_summary

from ..factories import make_athlete, make_threshold, run

DATA_CUTOFF = date(2024, 9, 1)
_RUN_SPEED_MPS = 3.0
_RUN_HR = 150
_RUNS_PER_WEEK = 3


def default_threshold() -> Threshold:
    return make_threshold(hr_bpm=170, pace_s_per_km=300.0)


@cache
def _real_history(weekly_km: float, weeks_of_history: int):
    athlete = make_athlete(hr_max_override=190, hr_rest_override=50)
    run_m = weekly_km * 1000 / _RUNS_PER_WEEK
    duration = round(run_m / _RUN_SPEED_MPS)
    activities, samples = [], {}
    for w in range(weeks_of_history):
        week_start = DATA_CUTOFF - timedelta(days=7 * (w + 1))
        for offset in (1, 3, 5):
            a, s = run(week_start + timedelta(days=offset), [(duration, _RUN_SPEED_MPS, _RUN_HR)])
            activities.append(a)
            samples[a.id] = s
    return athlete, activities, compute_athlete_metrics(athlete, activities, samples, [], DATA_CUTOFF)


def gate_inputs(
    *,
    threshold: Threshold | None = None,
    weekly_km: float = 30.0,
    weeks_of_history: int = 16,
    prediction_10k_s: float | None = 3000.0,
) -> tuple[HistorySummary, AthleteMetrics]:
    """Syntetyczna historia (3 biegi tygodniowo z poprawnym tętnem) i wskaźniki z jawnie ustawionym Progiem."""
    athlete, activities, real = _real_history(weekly_km, weeks_of_history)
    thr = threshold if threshold is not None else default_threshold()
    predictions = (
        []
        if prediction_10k_s is None
        else [RacePrediction(distance=Distance.K10, exponent=GATE_EXPONENTS[Distance.K10], time_s=prediction_10k_s)]
    )
    metrics = real.model_copy(update={"threshold": thr, "zones": zone_bounds(thr), "predictions": predictions})
    summary = build_history_summary(athlete, activities, metrics, metrics.daily, DATA_CUTOFF)
    return summary, metrics
