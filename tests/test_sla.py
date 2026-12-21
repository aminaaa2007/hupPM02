"""Тесты расчёта срока по SLA."""

from datetime import datetime

import pytest

from intake_hub.config import Settings
from intake_hub.sla import align_to_work_time, calc_deadline

CFG = Settings()


def dt(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%d %H:%M")


def test_urgent_within_day():
    assert calc_deadline(dt("2026-11-02 10:00"), "urgent", CFG) == dt("2026-11-02 14:00")


def test_high_fits_exactly_to_end_of_day():
    assert calc_deadline(dt("2026-11-02 10:00"), "high", CFG) == dt("2026-11-02 18:00")


def test_urgent_carries_to_next_day():
    assert calc_deadline(dt("2026-11-02 16:00"), "urgent", CFG) == dt("2026-11-03 11:00")


def test_normal_is_24_working_hours():
    # понедельник 10:00: 8 ч + 9 ч + 7 ч => среда 16:00
    assert calc_deadline(dt("2026-11-02 10:00"), "normal", CFG) == dt("2026-11-04 16:00")


def test_friday_evening_goes_to_monday():
    assert calc_deadline(dt("2026-11-06 17:00"), "urgent", CFG) == dt("2026-11-09 12:00")


def test_weekend_creation_starts_monday():
    assert calc_deadline(dt("2026-11-07 12:00"), "urgent", CFG) == dt("2026-11-09 13:00")
    assert calc_deadline(dt("2026-11-08 12:00"), "urgent", CFG) == dt("2026-11-09 13:00")


def test_before_work_start():
    assert calc_deadline(dt("2026-11-03 06:30"), "urgent", CFG) == dt("2026-11-03 13:00")


def test_custom_work_hours():
    cfg = Settings(work_start=8, work_end=17)
    assert calc_deadline(dt("2026-11-02 07:00"), "urgent", cfg) == dt("2026-11-02 12:00")


def test_align_to_work_time():
    assert align_to_work_time(dt("2026-11-02 12:00"), CFG) == dt("2026-11-02 12:00")
    assert align_to_work_time(dt("2026-11-02 18:00"), CFG) == dt("2026-11-03 09:00")
    assert align_to_work_time(dt("2026-11-06 19:00"), CFG) == dt("2026-11-09 09:00")


def test_unknown_priority():
    with pytest.raises(KeyError):
        calc_deadline(dt("2026-11-02 10:00"), "asap", CFG)
