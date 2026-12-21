"""Хранилище заявок на SQLite."""

import json
import sqlite3
from collections import Counter
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path

from intake_hub.models import PricedRequest, RejectedRequest
from intake_hub.pricing import PriceList

SCHEMA = """
CREATE TABLE IF NOT EXISTS price_items (
    model_code TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    base_price REAL NOT NULL,
    norm_hours REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS requests (
    request_id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    customer_name TEXT NOT NULL,
    phone TEXT NOT NULL,
    email TEXT NOT NULL,
    model_code TEXT NOT NULL REFERENCES price_items(model_code),
    problem TEXT NOT NULL,
    priority TEXT NOT NULL,
    created_at TEXT NOT NULL,
    deadline TEXT NOT NULL,
    cost REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'accepted',
    UNIQUE (source, external_id)
);
CREATE TABLE IF NOT EXISTS rejects (
    reject_id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    raw_json TEXT NOT NULL,
    reasons TEXT NOT NULL,
    received_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    accepted INTEGER NOT NULL,
    rejected INTEGER NOT NULL,
    duplicates INTEGER NOT NULL,
    total_cost REAL NOT NULL
);
"""

TRANSITIONS = {
    "new": {"accepted"},
    "accepted": {"in_work", "cancelled"},
    "in_work": {"done", "cancelled"},
    "done": set(),
    "cancelled": set(),
}
STATUSES = tuple(TRANSITIONS)
TS_FORMAT = "%Y-%m-%d %H:%M:%S"


class Storage:
    """Работа с базой данных заявок."""

    def __init__(self, db_path: str | Path) -> None:
        """Запомнить путь к базе (файл создаётся при первом обращении)."""
        self.db_path = str(db_path)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Открыть соединение с внешними ключами; зафиксировать или откатить."""
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def init_schema(self) -> None:
        """Создать таблицы, если их ещё нет."""
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    def sync_price_items(self, price_list: PriceList) -> None:
        """Записать позиции прайс-листа (нужны для внешнего ключа заявок)."""
        with self._connect() as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO price_items VALUES (?, ?, ?, ?)",
                [
                    (i.model_code, i.title, i.base_price, i.norm_hours)
                    for i in price_list.items.values()
                ],
            )

    def upsert_request(self, priced: PricedRequest) -> bool:
        """Сохранить заявку; дубликат по (source, external_id) не вставляется.

        Возвращает True, если заявка добавлена, и False, если это дубликат.
        """
        req = priced.request
        with self._connect() as conn:
            cursor = conn.execute(
                "INSERT OR IGNORE INTO requests (source, external_id, customer_name, phone,"
                " email, model_code, problem, priority, created_at, deadline, cost, status)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    req.source, req.external_id, req.customer_name, req.phone, req.email,
                    req.model_code, req.problem, req.priority, req.created_at,
                    priced.deadline.strftime(TS_FORMAT), priced.cost, priced.status,
                ),
            )
            return cursor.rowcount == 1

    def save_reject(self, rejected: RejectedRequest) -> None:
        """Сохранить отклонённую заявку; повторная отправка заменяет прежнюю запись."""
        raw = rejected.raw
        with self._connect() as conn:
            if raw.external_id:
                conn.execute(
                    "DELETE FROM rejects WHERE source = ? AND external_id = ?",
                    (raw.source, raw.external_id),
                )
            conn.execute(
                "INSERT INTO rejects (source, external_id, raw_json, reasons, received_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (
                    raw.source,
                    raw.external_id,
                    json.dumps(raw.to_dict(), ensure_ascii=False),
                    ",".join(rejected.reasons),
                    datetime.now().strftime(TS_FORMAT),
                ),
            )

    def save_run(self, accepted: int, rejected: int, duplicates: int, total_cost: float) -> int:
        """Записать итог запуска конвейера, вернуть run_id."""
        with self._connect() as conn:
            cursor = conn.execute(
                "INSERT INTO runs (started_at, accepted, rejected, duplicates, total_cost)"
                " VALUES (?, ?, ?, ?, ?)",
                (datetime.now().strftime(TS_FORMAT), accepted, rejected, duplicates, total_cost),
            )
            return int(cursor.lastrowid or 0)

    def list_requests(
        self, status: str | None = None, source: str | None = None
    ) -> list[dict]:
        """Вернуть заявки, при необходимости отфильтрованные по статусу и источнику."""
        query = "SELECT * FROM requests WHERE 1 = 1"
        params: list[str] = []
        if status:
            query += " AND status = ?"
            params.append(status)
        if source:
            query += " AND source = ?"
            params.append(source)
        query += " ORDER BY request_id"
        with self._connect() as conn:
            return [dict(row) for row in conn.execute(query, params)]

    def list_rejects(self) -> list[dict]:
        """Вернуть отклонённые заявки; причины разложены в список ``reason_list``."""
        with self._connect() as conn:
            rows = [dict(r) for r in conn.execute("SELECT * FROM rejects ORDER BY reject_id")]
        for row in rows:
            row["reason_list"] = [c for c in row["reasons"].split(",") if c]
        return rows

    def change_status(self, request_id: int, new_status: str) -> None:
        """Перевести заявку в новый статус по допустимым переходам.

        Исключения:
            ValueError: переход недопустим или заявка не найдена.
        """
        with self._connect() as conn:
            row = conn.execute(
                "SELECT status FROM requests WHERE request_id = ?", (request_id,)
            ).fetchone()
            if row is None:
                raise ValueError(f"Заявка {request_id} не найдена")
            if new_status not in TRANSITIONS.get(row["status"], set()):
                raise ValueError(f"Переход {row['status']} -> {new_status} недопустим")
            conn.execute(
                "UPDATE requests SET status = ? WHERE request_id = ?", (new_status, request_id)
            )

    def stats(self) -> dict:
        """Агрегированная статистика по базе."""
        with self._connect() as conn:
            by_status = Counter()
            by_source = Counter()
            by_priority: dict[str, dict] = {}
            for row in conn.execute("SELECT status, source, priority, cost FROM requests"):
                by_status[row["status"]] += 1
                by_source[row["source"]] += 1
                entry = by_priority.setdefault(row["priority"], {"count": 0, "cost": 0.0})
                entry["count"] += 1
                entry["cost"] = round(entry["cost"] + row["cost"], 2)
            reasons: Counter = Counter()
            rejects = conn.execute("SELECT reasons FROM rejects").fetchall()
            for row in rejects:
                reasons.update(code for code in row["reasons"].split(",") if code)
            run_dups = conn.execute("SELECT COALESCE(SUM(duplicates), 0) FROM runs").fetchone()[0]
        total = sum(entry["cost"] for entry in by_priority.values())
        return {
            "requests": sum(by_status.values()),
            "rejects": len(rejects),
            "duplicates": int(run_dups),
            "total_cost": round(total, 2),
            "by_status": dict(by_status),
            "by_source": dict(by_source),
            "by_priority": by_priority,
            "reasons": dict(reasons),
        }
