"""Сводка по заявкам: расчёт, текстовый вывод и экспорт в CSV."""

import csv
from pathlib import Path

from intake_hub.storage import Storage

PRIORITY_ORDER = ("urgent", "high", "normal")
PRIORITY_TITLES = {"urgent": "срочный", "high": "высокий", "normal": "обычный"}
REASON_TITLES = {
    "PHONE": "некорректный телефон",
    "EMAIL": "некорректный email",
    "MODEL": "неизвестная модель",
    "PRIORITY": "неверный приоритет",
    "DATE": "неверная дата",
    "NAME": "некорректное имя",
    "PROBLEM": "не описана неисправность",
}
CSV_COLUMNS = (
    "request_id", "source", "external_id", "customer_name", "phone", "email",
    "model_code", "problem", "priority", "created_at", "deadline", "cost", "status",
)


def build_summary(storage: Storage) -> dict:
    """Собрать сводку: счётчики, сумма, разбивка по приоритетам, источникам, причинам."""
    stats = storage.stats()
    by_priority = [
        {
            "priority": code,
            "count": stats["by_priority"].get(code, {}).get("count", 0),
            "cost": stats["by_priority"].get(code, {}).get("cost", 0.0),
        }
        for code in PRIORITY_ORDER
    ]
    return {
        "accepted": stats["requests"],
        "rejected": stats["rejects"],
        "duplicates": stats["duplicates"],
        "total_cost": stats["total_cost"],
        "by_priority": by_priority,
        "by_source": stats["by_source"],
        "by_status": stats["by_status"],
        "reasons": dict(sorted(stats["reasons"].items(), key=lambda kv: (-kv[1], kv[0]))),
    }


def format_money(value: float) -> str:
    """Форматировать сумму: ``12 345,67 руб.``."""
    text = f"{value:,.2f}".replace(",", " ").replace(".", ",")
    return f"{text} руб."


def render_text(summary: dict) -> str:
    """Построить текстовую сводку для консоли."""
    lines = [
        "СВОДКА ПО ЗАЯВКАМ",
        "=" * 56,
        f"Принято заявок:      {summary['accepted']}",
        f"Отклонено:           {summary['rejected']}",
        f"Дубликатов:          {summary['duplicates']}",
        f"Общая стоимость:     {format_money(summary['total_cost'])}",
        "",
        "По приоритетам:",
    ]
    for row in summary["by_priority"]:
        title = PRIORITY_TITLES[row["priority"]]
        lines.append(f"  {title:<10} {row['count']:>4} шт.  {format_money(row['cost']):>20}")
    lines.append("")
    lines.append("По источникам:")
    for source, count in sorted(summary["by_source"].items()):
        lines.append(f"  {source:<10} {count:>4} шт.")
    lines.append("")
    lines.append("Причины отклонения:")
    if not summary["reasons"]:
        lines.append("  нет")
    for code, count in summary["reasons"].items():
        lines.append(f"  {code:<9} {count:>3}  {REASON_TITLES.get(code, code)}")
    return "\n".join(lines)


def export_csv(storage: Storage, path: str | Path) -> int:
    """Выгрузить заявки в CSV (UTF-8, разделитель ``;``); вернуть число строк."""
    rows = storage.list_requests()
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS, delimiter=";")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row[key] for key in CSV_COLUMNS})
    return len(rows)
