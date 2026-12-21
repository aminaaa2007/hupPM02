"""Расчёт срока выполнения заявки по SLA с учётом рабочего времени."""

from datetime import datetime, timedelta

from intake_hub.config import Settings

SLA_HOURS = {"normal": 24, "high": 8, "urgent": 4}
SATURDAY = 5


def _is_weekend(moment: datetime) -> bool:
    """Суббота или воскресенье."""
    return moment.weekday() >= SATURDAY


def _next_day_start(moment: datetime, cfg: Settings) -> datetime:
    """Начало ближайшего рабочего дня после даты ``moment``."""
    day = (moment + timedelta(days=1)).replace(
        hour=cfg.work_start, minute=0, second=0, microsecond=0
    )
    while _is_weekend(day):
        day += timedelta(days=1)
    return day


def align_to_work_time(moment: datetime, cfg: Settings) -> datetime:
    """Сдвинуть момент на ближайшее рабочее время (не раньше исходного)."""
    start = moment.replace(hour=cfg.work_start, minute=0, second=0, microsecond=0)
    end = moment.replace(hour=cfg.work_end, minute=0, second=0, microsecond=0)
    if _is_weekend(moment):
        return _next_day_start(moment - timedelta(days=1), cfg)
    if moment < start:
        return start
    if moment >= end:
        return _next_day_start(moment, cfg)
    return moment


def calc_deadline(created_dt: datetime, priority: str, cfg: Settings) -> datetime:
    """Вычислить срок: SLA-часы отсчитываются только в рабочие часы будних дней.

    Нормативы: normal — 24 рабочих часа, high — 8, urgent — 4.

    Исключения:
        KeyError: неизвестный приоритет.
    """
    remaining = timedelta(hours=SLA_HOURS[priority])
    cursor = align_to_work_time(created_dt, cfg)
    while True:
        day_end = cursor.replace(hour=cfg.work_end, minute=0, second=0, microsecond=0)
        available = day_end - cursor
        if remaining <= available:
            return cursor + remaining
        remaining -= available
        cursor = _next_day_start(cursor, cfg)
