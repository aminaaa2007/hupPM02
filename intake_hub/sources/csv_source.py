"""Чтение заявок из CSV-файла (UTF-8, разделитель ``;``)."""

import csv
from pathlib import Path

from intake_hub.models import RawRequest
from intake_hub.sources.http_source import SourceError

FIELDS = (
    "external_id",
    "customer_name",
    "phone",
    "email",
    "model_code",
    "problem",
    "priority",
    "created_at",
)


class CsvSource:
    """Источник заявок — CSV-файл."""

    name = "csv"

    def __init__(self, path: str | Path) -> None:
        """Запомнить путь к файлу."""
        self.path = Path(path)

    def read(self) -> list[RawRequest]:
        """Прочитать все строки файла и вернуть список необработанных заявок.

        Исключения:
            SourceError: файл не найден или не читается.
        """
        try:
            with self.path.open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle, delimiter=";"))
        except OSError as exc:
            raise SourceError(f"CSV недоступен: {self.path}: {exc}") from exc
        return [self._to_raw(row) for row in rows]

    def _to_raw(self, row: dict) -> RawRequest:
        """Преобразовать строку CSV в RawRequest, пропущенные поля — пустые."""
        values = {key: (row.get(key) or "").strip() for key in FIELDS}
        return RawRequest(source=self.name, **values)
