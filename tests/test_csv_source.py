"""Тесты CSV-источника."""

import pytest

from intake_hub.sources import CsvSource, SourceError


def test_reads_project_file(settings):
    rows = CsvSource(settings.csv_path).read()
    assert len(rows) == 40
    assert {r.source for r in rows} == {"csv"}
    assert rows[0].external_id == "C-1000"


def test_reads_utf8_and_strips(tmp_path):
    path = tmp_path / "a.csv"
    path.write_text(
        "external_id;customer_name;phone;email;model_code;problem;priority;created_at\n"
        " A-1 ;Иванов Пётр;+7 (900) 000-00-00;a@example.com;PRN-110;Не печатает;normal;"
        "2026-11-02 10:00\n",
        encoding="utf-8",
    )
    (row,) = CsvSource(path).read()
    assert row.external_id == "A-1"
    assert row.customer_name == "Иванов Пётр"


def test_missing_columns_become_empty(tmp_path):
    path = tmp_path / "b.csv"
    path.write_text("external_id;customer_name\nB-1;Петров Иван\n", encoding="utf-8")
    (row,) = CsvSource(path).read()
    assert row.phone == ""
    assert row.priority == ""


def test_missing_file_raises(tmp_path):
    with pytest.raises(SourceError):
        CsvSource(tmp_path / "none.csv").read()
