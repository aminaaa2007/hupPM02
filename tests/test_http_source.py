"""Тесты HTTP-источника на имитаторе портала."""

import pytest
import requests

from intake_hub.sources import HttpSource, SourceError
from tools.fake_portal import start_in_thread


def test_fetch_ok(portal):
    source = HttpSource(portal.url, retries=2, timeout=2, backoff=0)
    rows = source.fetch()
    assert len(rows) == 25
    assert rows[0].source == "portal"
    assert source.attempts == 1


def test_retries_after_503(failing_portal):
    source = HttpSource(failing_portal.url, retries=3, timeout=2, backoff=0)
    rows = source.fetch()
    assert len(rows) == 25
    assert source.attempts == 3
    assert failing_portal.hits == 3


def test_gives_up_when_retries_exhausted(failing_portal):
    source = HttpSource(failing_portal.url, retries=1, timeout=2, backoff=0)
    with pytest.raises(SourceError, match="HTTP 503"):
        source.fetch()
    assert source.attempts == 2


def test_404_is_not_retried(portal):
    source = HttpSource(portal.url.replace("requests", "other"), retries=3, backoff=0)
    with pytest.raises(SourceError, match="404"):
        source.fetch()
    assert source.attempts == 1


def test_connection_error_after_retries():
    server = start_in_thread()
    url = server.url
    server.shutdown()
    server.server_close()
    source = HttpSource(url, retries=1, timeout=0.5, backoff=0)
    with pytest.raises(SourceError, match="сетев"):
        source.fetch()
    assert source.attempts == 2


def _fake_response(monkeypatch, status=200, payload=None, bad_json=False):
    class Resp:
        status_code = status

        def json(self):
            if bad_json:
                raise ValueError("bad")
            return payload

    monkeypatch.setattr(requests, "get", lambda *a, **k: Resp())


def test_invalid_json(monkeypatch):
    _fake_response(monkeypatch, bad_json=True)
    with pytest.raises(SourceError, match="JSON"):
        HttpSource("http://x").fetch()


def test_payload_without_list(monkeypatch):
    _fake_response(monkeypatch, payload={"items": "no"})
    with pytest.raises(SourceError, match="списка"):
        HttpSource("http://x").fetch()


def test_plain_list_payload_and_none_values(monkeypatch, caplog):
    _fake_response(monkeypatch, payload=[{"external_id": 7, "phone": None}, "junk"])
    with caplog.at_level("WARNING", logger="intake_hub.http"):
        (row,) = HttpSource("http://x").fetch()
    assert row.external_id == "7"
    assert row.phone == ""
    assert any("индекс 1" in rec.message and "str" in rec.message for rec in caplog.records)
