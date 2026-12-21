"""Прайс-лист и расчёт стоимости обслуживания."""

import csv
from dataclasses import dataclass
from pathlib import Path

LABOR_RATE = 1200.0
SURCHARGE = {"normal": 0.0, "high": 0.25, "urgent": 0.50}


@dataclass
class PriceItem:
    """Позиция прайс-листа."""

    model_code: str
    title: str
    base_price: float
    norm_hours: float


class PriceList:
    """Прайс-лист моделей техники."""

    def __init__(self, items: list[PriceItem], labor_rate: float = LABOR_RATE) -> None:
        """Создать прайс-лист из списка позиций."""
        self.items = {item.model_code: item for item in items}
        self.labor_rate = labor_rate

    @classmethod
    def load(cls, path: str | Path) -> "PriceList":
        """Загрузить прайс-лист из CSV (разделитель ``;``, UTF-8)."""
        with Path(path).open(encoding="utf-8-sig", newline="") as handle:
            rows = csv.DictReader(handle, delimiter=";")
            items = [
                PriceItem(
                    model_code=row["model_code"].strip(),
                    title=row["title"].strip(),
                    base_price=float(row["base_price"]),
                    norm_hours=float(row["norm_hours"]),
                )
                for row in rows
            ]
        return cls(items)

    def __contains__(self, model_code: str) -> bool:
        """Есть ли модель в прайс-листе."""
        return model_code in self.items

    def __len__(self) -> int:
        """Число позиций."""
        return len(self.items)

    def models(self) -> list[str]:
        """Список кодов моделей."""
        return list(self.items)

    def calc_cost(self, model_code: str, priority: str, hours: float | None = None) -> float:
        """Рассчитать стоимость: (база + ставка * часы) * (1 + надбавка приоритета).

        Аргументы:
            model_code: код модели из прайс-листа.
            priority: normal, high или urgent.
            hours: фактические нормо-часы; по умолчанию берутся из прайс-листа.

        Исключения:
            KeyError: неизвестная модель или приоритет.
        """
        item = self.items[model_code]
        norm = item.norm_hours if hours is None else hours
        base = item.base_price + self.labor_rate * norm
        return round(base * (1 + SURCHARGE[priority]), 2)


def calc_cost(
    price_list: PriceList, model_code: str, priority: str, hours: float | None = None
) -> float:
    """Функциональная обёртка над :meth:`PriceList.calc_cost`."""
    return price_list.calc_cost(model_code, priority, hours)
