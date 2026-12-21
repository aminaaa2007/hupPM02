"""Тесты конвейера обработки."""

from intake_hub.pipeline import Pipeline
from intake_hub.sources import CsvSource, HttpSource
from intake_hub.storage import Storage


def make(settings, *sources):
    return Pipeline(settings, list(sources), Storage(settings.db_path))


def test_csv_run_counts(settings):
    result = make(settings, CsvSource(settings.csv_path)).run()
    assert (result.accepted, result.rejected, result.duplicates) == (31, 7, 2)
    assert result.total == 40
    assert result.reasons["PHONE"] == 2
    assert result.total_cost > 0
    assert result.errors == []


def test_second_run_is_idempotent(settings):
    pipeline = make(settings, CsvSource(settings.csv_path))
    pipeline.run()
    second = pipeline.run()
    assert second.accepted == 0
    assert second.duplicates == 33
    assert len(pipeline.storage.list_requests()) == 31
    assert len(pipeline.storage.list_rejects()) == 7


def test_two_sources(settings, portal):
    source = HttpSource(portal.url, retries=1, backoff=0)
    result = make(settings, CsvSource(settings.csv_path), source).run()
    assert result.per_source == {"csv": 40, "portal": 25}
    assert result.accepted == 31 + 23
    assert result.rejected == 7 + 2


def test_failed_source_is_skipped(settings, failing_portal):
    source = HttpSource(failing_portal.url, retries=1, backoff=0)
    result = make(settings, source, CsvSource(settings.csv_path)).run()
    assert len(result.errors) == 1
    assert "portal" in result.errors[0]
    assert result.accepted == 31


def test_process_prices_and_deadline(settings, good_raw):
    pipeline = make(settings)
    priced = pipeline.process(good_raw)
    assert priced.cost == 3250.0
    assert priced.deadline.strftime("%Y-%m-%d %H:%M") == "2026-11-02 18:00"
    assert priced.status == "accepted"


def test_process_rejects_unknown_model(settings, good_raw):
    import dataclasses

    outcome = make(settings).process(dataclasses.replace(good_raw, model_code="ABC-123"))
    assert outcome.reasons == ["MODEL"]


def test_run_records_history(settings):
    pipeline = make(settings, CsvSource(settings.csv_path))
    result = pipeline.run()
    assert result.run_id == 1
    assert pipeline.storage.stats()["duplicates"] == 2
