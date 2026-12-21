"""Интерфейс командной строки: run, report, show, web."""

import argparse
import logging
import sys

from intake_hub.config import Settings
from intake_hub.pipeline import Pipeline, RunResult
from intake_hub.report import (
    PRIORITY_TITLES,
    build_summary,
    export_csv,
    format_money,
    render_text,
)
from intake_hub.sources import CsvSource, HttpSource
from intake_hub.storage import STATUSES, Storage


def build_parser() -> argparse.ArgumentParser:
    """Создать разборщик аргументов командной строки."""
    defaults = Settings()
    parser = argparse.ArgumentParser(
        prog="intake_hub", description="Интеграция заявок на сервисное обслуживание"
    )
    parser.add_argument("--db", default=defaults.db_path, help="файл базы данных SQLite")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="принять заявки из источников и обработать")
    run.add_argument("--csv", help="CSV-файл с заявками")
    run.add_argument("--portal", help="URL JSON-API портала")
    run.add_argument("--price-list", default=defaults.price_csv, help="CSV-прайс-лист")
    run.add_argument("--retries", type=int, default=defaults.retries, help="повторы запроса")
    run.add_argument("--timeout", type=float, default=defaults.timeout, help="таймаут, с")
    report = sub.add_parser("report", help="показать сводку")
    report.add_argument("--export", help="выгрузить заявки в CSV-файл")
    show = sub.add_parser("show", help="показать список заявок")
    show.add_argument("--status", choices=STATUSES, help="фильтр по статусу")
    show.add_argument("--source", choices=("csv", "portal", "web"), help="фильтр по источнику")
    web = sub.add_parser("web", help="запустить веб-интерфейс")
    web.add_argument("--port", type=int, default=5000)
    return parser


def _print_run(result: RunResult) -> None:
    """Напечатать итог запуска конвейера."""
    print("ИТОГ ЗАПУСКА")
    print(f"  Получено из источников: {result.total}  {result.per_source}")
    print(f"  Принято:    {result.accepted}")
    print(f"  Отклонено:  {result.rejected}")
    print(f"  Дубликатов: {result.duplicates}")
    print(f"  Стоимость принятых: {format_money(result.total_cost)}")
    if result.reasons:
        pairs = ", ".join(f"{k}={v}" for k, v in sorted(result.reasons.items()))
        print(f"  Причины отклонения: {pairs}")
    for error in result.errors:
        print(f"  ОШИБКА источника: {error}")
    print(f"  Время прогона: {result.seconds:.3f} с")


def cmd_run(args: argparse.Namespace) -> int:
    """Команда run."""
    settings = Settings(
        db_path=args.db, price_csv=args.price_list, retries=args.retries, timeout=args.timeout
    )
    sources: list = []
    if args.csv:
        sources.append(CsvSource(args.csv))
    if args.portal:
        sources.append(HttpSource(args.portal, settings.retries, settings.timeout))
    if not sources:
        print("Не указан ни один источник (--csv, --portal)", file=sys.stderr)
        return 2
    result = Pipeline(settings, sources, Storage(args.db)).run()
    _print_run(result)
    return 1 if result.errors else 0


def cmd_report(args: argparse.Namespace) -> int:
    """Команда report."""
    storage = Storage(args.db)
    storage.init_schema()
    print(render_text(build_summary(storage)))
    if args.export:
        count = export_csv(storage, args.export)
        print(f"\nВыгружено строк: {count} -> {args.export}")
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    """Команда show."""
    storage = Storage(args.db)
    storage.init_schema()
    rows = storage.list_requests(status=args.status, source=args.source)
    header = f"{'ID':>3}  {'Источник':<7} {'Номер':<8} {'Клиент':<22} {'Модель':<8} "
    header += f"{'Приоритет':<10} {'Срок':<16} {'Стоимость':>10}  Статус"
    print(header)
    print("-" * len(header))
    for row in rows:
        line = f"{row['request_id']:>3}  {row['source']:<7} {row['external_id']:<8} "
        line += f"{row['customer_name'][:22]:<22} {row['model_code']:<8} "
        line += f"{PRIORITY_TITLES[row['priority']]:<10} {row['deadline'][:16]:<16} "
        line += f"{row['cost']:>10.2f}  {row['status']}"
        print(line)
    print(f"Всего: {len(rows)}")
    return 0


def cmd_web(args: argparse.Namespace) -> int:  # pragma: no cover - запуск сервера
    """Команда web."""
    from intake_hub.web import create_app

    create_app(Settings(db_path=args.db)).run(port=args.port)
    return 0


def main(argv: list[str] | None = None) -> int:
    """Точка входа CLI; возвращает код завершения."""
    logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="%(levelname)s %(message)s")
    args = build_parser().parse_args(argv)
    handlers = {"run": cmd_run, "report": cmd_report, "show": cmd_show, "web": cmd_web}
    return handlers[args.command](args)
