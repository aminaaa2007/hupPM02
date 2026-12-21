"""Тесты хранилища SQLite."""

import sqlite3
from datetime import datetime

import pytest

from intake_hub.models import PricedRequest, RawRequest, RejectedRequest
from intake_hub.validation import validate


def make_priced(raw, cost=3250.0, status="accepted"):
    request, reasons = validate(raw)
    assert not reasons
    return PricedRequest(request, datetime(2026, 11, 2, 18, 0), cost, status)


def test_schema_has_four_tables(storage):
    with sqlite3.connect(storage.db_path) as conn:
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"requests", "rejects", "price_items", "runs"} <= names


def test_upsert_and_list(storage, good_raw):
    assert storage.upsert_request(make_priced(good_raw)) is True
    (row,) = storage.list_requests()
    assert row["model_code"] == "PRN-110"
    assert row["deadline"] == "2026-11-02 18:00:00"
    assert row["status"] == "accepted"


def test_duplicate_is_ignored(storage, good_raw):
    storage.upsert_request(make_priced(good_raw))
    assert storage.upsert_request(make_priced(good_raw, cost=1.0)) is False
    assert len(storage.list_requests()) == 1
    assert storage.list_requests()[0]["cost"] == 3250.0


def test_same_id_other_source_is_not_duplicate(storage, good_raw):
    import dataclasses

    storage.upsert_request(make_priced(good_raw))
    other = dataclasses.replace(good_raw, source="portal")
    assert storage.upsert_request(make_priced(other)) is True


def test_foreign_key_enforced(storage, good_raw):
    priced = make_priced(good_raw)
    priced.request.model_code = "ZZZ-999"
    with pytest.raises(sqlite3.IntegrityError):
        storage.upsert_request(priced)


def test_filters(storage, good_raw):
    import dataclasses

    storage.upsert_request(make_priced(good_raw))
    other = dataclasses.replace(good_raw, external_id="T-2", source="portal")
    storage.upsert_request(make_priced(other))
    assert len(storage.list_requests(source="portal")) == 1
    assert len(storage.list_requests(status="done")) == 0
    assert len(storage.list_requests(status="accepted", source="csv")) == 1


def test_reject_saved_and_replaced(storage):
    raw = RawRequest("R-1", "csv", "", "1", "x", "?", "", "", "")
    storage.save_reject(RejectedRequest(raw, ["NAME", "PHONE"]))
    storage.save_reject(RejectedRequest(raw, ["NAME"]))
    (row,) = storage.list_rejects()
    assert row["reason_list"] == ["NAME"]
    assert '"external_id": "R-1"' in row["raw_json"]


def test_reject_without_external_id_kept(storage):
    raw = RawRequest("", "csv", "", "", "", "", "", "", "")
    storage.save_reject(RejectedRequest(raw, ["NAME"]))
    storage.save_reject(RejectedRequest(raw, ["NAME"]))
    assert len(storage.list_rejects()) == 2


def test_status_transitions(storage, good_raw):
    storage.upsert_request(make_priced(good_raw))
    request_id = storage.list_requests()[0]["request_id"]
    storage.change_status(request_id, "in_work")
    storage.change_status(request_id, "done")
    assert storage.list_requests()[0]["status"] == "done"
    with pytest.raises(ValueError, match="недопустим"):
        storage.change_status(request_id, "cancelled")


def test_status_unknown_request(storage):
    with pytest.raises(ValueError, match="не найдена"):
        storage.change_status(999, "in_work")


def test_stats(storage, good_raw):
    storage.upsert_request(make_priced(good_raw))
    storage.save_reject(RejectedRequest(RawRequest("R", "csv", "", "", "", "", "", "", ""),
                                        ["NAME", "EMAIL"]))
    storage.save_run(1, 1, 2, 3250.0)
    stats = storage.stats()
    assert stats["requests"] == 1
    assert stats["rejects"] == 1
    assert stats["duplicates"] == 2
    assert stats["total_cost"] == 3250.0
    assert stats["reasons"] == {"NAME": 1, "EMAIL": 1}
    assert stats["by_priority"]["high"]["count"] == 1
