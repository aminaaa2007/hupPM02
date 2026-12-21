"""Тесты сводки и экспорта."""

import csv

from intake_hub.pipeline import Pipeline
from intake_hub.report import build_summary, export_csv, format_money, render_text
from intake_hub.sources import CsvSource
from intake_hub.storage import Storage


def loaded(settings):
    store = Storage(settings.db_path)
    Pipeline(settings, [CsvSource(settings.csv_path)], store).run()
    return store


def test_summary_numbers(settings):
    summary = build_summary(loaded(settings))
    assert summary["accepted"] == 31
    assert summary["rejected"] == 7
    assert summary["duplicates"] == 2
    assert sum(r["count"] for r in summary["by_priority"]) == 31
    assert [r["priority"] for r in summary["by_priority"]] == ["urgent", "high", "normal"]


def test_render_text_contains_sections(settings):
    text = render_text(build_summary(loaded(settings)))
    assert "Принято заявок:      31" in text
    assert "Причины отклонения" in text
    assert "PHONE" in text


def test_render_text_no_rejects(settings):
    store = Storage(settings.db_path)
    store.init_schema()
    assert "нет" in render_text(build_summary(store))


def test_format_money():
    assert format_money(1234567.5) == "1 234 567,50 руб."


def test_export_csv(settings, tmp_path):
    out = tmp_path / "sub" / "out.csv"
    assert export_csv(loaded(settings), out) == 31
    with out.open(encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle, delimiter=";"))
    assert len(rows) == 31
    assert rows[0]["status"] == "accepted"
