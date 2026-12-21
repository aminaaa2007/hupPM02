"""Общие фикстуры тестов."""

from pathlib import Path

import pytest

from intake_hub.config import Settings
from intake_hub.models import RawRequest
from intake_hub.pricing import PriceList
from intake_hub.storage import Storage
from tools.fake_portal import start_in_thread

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


@pytest.fixture
def settings(tmp_path) -> Settings:
    """Настройки с временной базой и реальным прайс-листом."""
    return Settings(
        db_path=str(tmp_path / "test.db"),
        price_csv=str(DATA / "price_list.csv"),
        csv_path=str(DATA / "requests.csv"),
    )


@pytest.fixture
def price_list() -> PriceList:
    """Прайс-лист из data/price_list.csv."""
    return PriceList.load(DATA / "price_list.csv")


@pytest.fixture
def storage(settings, price_list) -> Storage:
    """Инициализированное хранилище с прайс-листом."""
    store = Storage(settings.db_path)
    store.init_schema()
    store.sync_price_items(price_list)
    return store


@pytest.fixture
def good_raw() -> RawRequest:
    """Корректная необработанная заявка."""
    return RawRequest(
        external_id="T-1", source="csv", customer_name="Иванов Пётр",
        phone="8 (900) 111-22-33", email="Ivanov@Example.com", model_code="prn-110",
        problem="Не печатает", priority="High", created_at="2026-11-02 10:00",
    )


@pytest.fixture
def portal():
    """Имитатор портала без сбоев."""
    server = start_in_thread()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def failing_portal():
    """Имитатор портала: первые два запроса — 503."""
    server = start_in_thread(fail_first=2)
    yield server
    server.shutdown()
    server.server_close()
