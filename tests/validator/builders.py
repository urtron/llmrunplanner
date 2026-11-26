from datetime import date, timedelta
from functools import cache

from llmrunplanner.domain import (
    Block,
    CalendarWeek,
    CriticalSpeed,
    Distance,
    Goal,
    HistorySummary,
    Phase,
    Segment,
    Skeleton,
    SkeletonWeek,
    Threshold,
    WeekDraft,
    Workout,
    WorkoutType,
    Zone,
    ZoneBounds,
)
from llmrunplanner.metrics.zones import zone_bounds
from llmrunplanner.validator import SkeletonContext, WeekContext

from ..safety.builders import gate_inputs

RACE_DATE = date(2025, 3, 2)


@cache
def _base_summary() -> HistorySummary:
    return gate_inputs()[0]


@cache
def zones() -> list[ZoneBounds]:
    """Strefy z Progu: tętno progowe 180, tempo progowe 300 s/km; tempa reprezentatywne Z1–Z5 to
    405; 364,5; 328,5; 309; 291 s/km."""
    cs = CriticalSpeed(cv_mps=1000 / 300, d_prime_m=200, r2=1.0, efforts=[], valid=True, issues=[])
    thr = Threshold(
        critical_speed=cs, pace_s_per_km=300.0, hr_bpm=180, hr_issues=[], window_days=182, uncertain=False, warnings=[]
    )
    return zone_bounds(thr)


def skeleton_ctx(
    volumes: list[float],
    phases: list[Phase],
    *,
    distance: Distance = Distance.K10,
    avg_weekly_km_last_4w: float = 30.0,
    key_workouts: list[list[WorkoutType]] | None = None,
) -> SkeletonContext:
    keys = key_workouts if key_workouts is not None else [[] for _ in volumes]
    skeleton = Skeleton(
        weeks=[
            SkeletonWeek(number=i + 1, phase=p, target_volume_km=km, key_workouts=k)
            for i, (km, p, k) in enumerate(zip(volumes, phases, keys, strict=True))
        ]
    )
    summary = _base_summary().model_copy(update={"avg_weekly_km_last_4w": avg_weekly_km_last_4w})
    return SkeletonContext(
        skeleton=skeleton,
        goal=Goal(distance=distance, race_date=RACE_DATE),
        summary=summary,
        n_weeks=len(volumes),
    )


def week_ctx(
    workouts: list[Workout],
    *,
    target_km: float,
    distance: Distance = Distance.K10,
    race_week: bool = False,
    phase: Phase = Phase.BUILD,
) -> WeekContext:
    goal = Goal(distance=distance, race_date=RACE_DATE)
    end = RACE_DATE if race_week else RACE_DATE - timedelta(days=7)
    week = CalendarWeek(number=2 if race_week else 1, start=end - timedelta(days=6), end=end)
    return WeekContext(
        draft=WeekDraft(workouts=workouts),
        phase=phase,
        week=week,
        goal=goal,
        target_volume_km=target_km,
        zones=zones(),
    )


def workout(day: int, type: WorkoutType, *blocks: tuple[int, list[tuple[Zone, int]]]) -> Workout:
    """Jednostka z Bloków (repeat, [(Strefa, dystans Segmentu w metrach), ...])."""
    return Workout(
        day=day,
        type=type,
        blocks=[
            Block(repeat=repeat, segments=[Segment(zone=z, distance_m=m) for z, m in segments])
            for repeat, segments in blocks
        ],
    )
