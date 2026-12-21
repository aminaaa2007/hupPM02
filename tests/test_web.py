"""Тесты веб-интерфейса Flask."""

from datetime import datetime

import pytest

from intake_hub.pipeline import Pipeline
from intake_hub.sources import CsvSource
from intake_hub.storage import Storage
from intake_hub.web import create_app

NOW = datetime(2026, 11, 9, 10, 0, 0)


@pytest.fixture
def client(settings):
    Pipeline(settings, [CsvSource(settings.csv_path)], Storage(settings.db_path)).run()
    app = create_app(settings, clock=lambda: NOW)
    return app.test_client()


def valid_form(**over):
    data = {
        "customer_name": "Сидоров Илья", "phone": "+7 (900) 555-44-33",
        "email": "sidorov@example.com", "model_code": "MFU-210",
        "problem": "Замятие бумаги", "priority": "urgent",
    }
    data.update(over)
    return data


def test_index_shows_cards(client):
    html = client.get("/").get_data(as_text=True)
    assert "Принято" in html and "Отклонено" in html and "Дубликаты" in html
    assert ">31<" in html


def test_requests_page_and_filters(client):
    html = client.get("/requests").get_data(as_text=True)
    assert "C-1000" in html
    assert "Показано заявок: 31" in html
    none = client.get("/requests?status=done").get_data(as_text=True)
    assert "Заявок нет" in none
    portal = client.get("/requests?source=portal").get_data(as_text=True)
    assert "Заявок нет" in portal


def test_rejects_page(client):
    html = client.get("/rejects").get_data(as_text=True)
    assert "Всего отклонено: 7" in html
    assert "PHONE" in html


def test_new_form_get(client):
    html = client.get("/new").get_data(as_text=True)
    assert "Создать заявку" in html
    assert "PRN-110" in html


def test_new_form_success(client):
    response = client.post("/new", data=valid_form())
    html = response.get_data(as_text=True)
    assert "Заявка принята" in html
    assert "09.11.2026 14:00" in html
    assert "3 900,00 руб." not in html  # MFU-210 urgent: (2000+1800)*1.5 = 5700
    assert "5 700,00 руб." in html
    assert "Показано заявок: 32" in client.get("/requests").get_data(as_text=True)


def test_new_form_errors(client):
    response = client.post("/new", data=valid_form(phone="12", email="x", problem=""))
    html = response.get_data(as_text=True)
    assert "Заявка не принята" in html
    assert "PHONE" in html and "EMAIL" in html and "PROBLEM" in html
    assert "Всего отклонено: 8" in client.get("/rejects").get_data(as_text=True)


def test_import_without_portal(settings, client):
    settings.portal_url = "http://127.0.0.1:9/api/requests"
    settings.retries = 0
    app = create_app(settings, clock=lambda: NOW)
    response = app.test_client().post("/import", follow_redirects=True)
    html = response.get_data(as_text=True)
    assert "Импорт завершён" in html
    assert "Ошибка источника" in html


def test_unknown_page_404(client):
    assert client.get("/nope").status_code == 404
