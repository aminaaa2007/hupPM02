"""Веб-интерфейс на Flask: сводка, список заявок, отклонённые, форма новой заявки."""

from collections.abc import Callable
from datetime import datetime

from flask import Flask, flash, redirect, render_template, request, url_for

from intake_hub.config import Settings
from intake_hub.models import PricedRequest, RawRequest, RejectedRequest
from intake_hub.pipeline import Pipeline
from intake_hub.pricing import PriceList
from intake_hub.report import (
    PRIORITY_TITLES,
    REASON_TITLES,
    build_summary,
    format_money,
)
from intake_hub.sla import calc_deadline
from intake_hub.sources import CsvSource, HttpSource
from intake_hub.storage import STATUSES, Storage
from intake_hub.validation import validate

FORM_FIELDS = ("customer_name", "phone", "email", "model_code", "problem", "priority")


def create_app(settings: Settings | None = None, clock: Callable[[], datetime] | None = None):
    """Создать приложение Flask.

    Аргументы:
        settings: настройки (по умолчанию значения Settings()).
        clock: функция текущего времени (для тестов и воспроизводимых снимков).
    """
    cfg = settings or Settings()
    now = clock or datetime.now
    app = Flask(__name__)
    app.config["SECRET_KEY"] = "intake-hub-demo"
    storage = Storage(cfg.db_path)
    price_list = PriceList.load(cfg.price_csv)
    storage.init_schema()
    storage.sync_price_items(price_list)

    app.jinja_env.filters["money"] = format_money
    app.jinja_env.globals.update(
        priority_titles=PRIORITY_TITLES, reason_titles=REASON_TITLES
    )

    @app.get("/")
    def index():
        return render_template("index.html", summary=build_summary(storage), active="index")

    @app.get("/requests")
    def requests_list():
        status = request.args.get("status") or None
        source = request.args.get("source") or None
        rows = storage.list_requests(status=status, source=source)
        return render_template(
            "requests.html", rows=rows, status=status, source=source,
            statuses=STATUSES, active="requests",
        )

    @app.get("/rejects")
    def rejects():
        return render_template("rejects.html", rows=storage.list_rejects(), active="rejects")

    @app.route("/new", methods=["GET", "POST"])
    def new_request():
        values = {name: "" for name in FORM_FIELDS}
        values["priority"] = "normal"
        errors: list[str] = []
        created = None
        if request.method == "POST":
            values = {name: request.form.get(name, "").strip() for name in FORM_FIELDS}
            moment = now()
            raw = RawRequest(
                external_id="W-" + moment.strftime("%Y%m%d%H%M%S%f"),
                source="web",
                created_at=moment.strftime("%Y-%m-%d %H:%M:%S"),
                **values,
            )
            validated, errors = validate(raw, price_list.models())
            if validated is not None:
                deadline = calc_deadline(validated.created_dt, validated.priority, cfg)
                cost = price_list.calc_cost(validated.model_code, validated.priority)
                storage.upsert_request(PricedRequest(validated, deadline, cost, "accepted"))
                created = {"deadline": deadline, "cost": cost, "request": validated}
                values = {name: "" for name in FORM_FIELDS}
                values["priority"] = "normal"
            else:
                storage.save_reject(RejectedRequest(raw=raw, reasons=errors))
        return render_template(
            "new.html", values=values, errors=errors, created=created,
            models=price_list.items.values(), active="new",
        )

    @app.post("/import")
    def import_requests():
        sources = [
            CsvSource(cfg.csv_path),
            HttpSource(cfg.portal_url, cfg.retries, cfg.timeout, backoff=0.1),
        ]
        result = Pipeline(cfg, sources, storage).run()
        flash(
            f"Импорт завершён: принято {result.accepted}, отклонено {result.rejected}, "
            f"дубликатов {result.duplicates}."
        )
        for error in result.errors:
            flash(f"Ошибка источника: {error}")
        return redirect(url_for("index"))

    return app
