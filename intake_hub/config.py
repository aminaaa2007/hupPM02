"""Настройки модуля интеграции заявок."""

from dataclasses import dataclass


@dataclass
class Settings:
    """Параметры работы конвейера.

    Атрибуты:
        db_path: путь к файлу базы данных SQLite.
        price_csv: путь к CSV-прайс-листу.
        portal_url: адрес JSON-API портала заявок.
        retries: число повторных попыток HTTP-запроса после первой.
        timeout: таймаут одного HTTP-запроса, секунды.
        work_start: начало рабочего дня (час).
        work_end: конец рабочего дня (час).
        csv_path: файл заявок по умолчанию для импорта из веб-интерфейса.
    """

    db_path: str = "data/intake.db"
    price_csv: str = "data/price_list.csv"
    portal_url: str = "http://127.0.0.1:8765/api/requests"
    retries: int = 3
    timeout: float = 3.0
    work_start: int = 9
    work_end: int = 18
    csv_path: str = "data/requests.csv"
