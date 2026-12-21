# Intake Hub — модуль интеграции заявок на сервисное обслуживание техники

Модуль принимает заявки на сервисное обслуживание офисной и торговой техники из двух источников (CSV-файл и HTTP-портал в формате JSON), проверяет и нормализует поля, рассчитывает регламентный срок (SLA) и стоимость по прайс-листу, идемпотентно сохраняет данные в SQLite и формирует сводку.

## Состав проекта

| Путь | Назначение |
|---|---|
| `intake_hub/` | Пакет: `config`, `models`, `sources`, `validation`, `pricing`, `sla`, `storage`, `pipeline`, `report`, `cli`, `web`, `templates/`, `static/` |
| `data/` | `requests.csv` (40 строк), `price_list.csv` (12 моделей), `portal_requests.json` (25 заявок имитатора) |
| `tools/` | `fake_portal.py` (имитатор портала), `build_facts.py`, `make_screenshots.py` |
| `tests/` | 10 тестовых модулей + `conftest.py` (89 автотестов `pytest`, покрытие 100 %) |
| `docs/` | Эксплуатационная документация (`README.md`) и собранные факты (`facts.json`) |
| `requirements.txt` | Зависимости Python |
| `pyproject.toml`, `.flake8` | Конфигурация проекта, `pytest`, `coverage` и `flake8` |

## Установка и запуск

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 1. Запуск локального имитатора портала (127.0.0.1:8765)
python3 tools/fake_portal.py --port 8765

# 2. Пакетный приём заявок из CSV и HTTP-портала
python3 -m intake_hub run --csv data/requests.csv --portal http://127.0.0.1:8765/api/requests

# 3. Просмотр сводки, выгрузка в CSV и список заявок
python3 -m intake_hub report --export data/export.csv
python3 -m intake_hub show --status accepted

# 4. Веб-интерфейс оператора
python3 -m intake_hub web --port 5000
```

Режим имитации сбоя портала: `python3 tools/fake_portal.py --fail-first 2` (первые 2 запроса возвращают HTTP 503).

## Проверка качества и тесты

```bash
python3 -m pytest -v
python3 -m coverage run -m pytest && python3 -m coverage report -m
python3 -m flake8 .
```
