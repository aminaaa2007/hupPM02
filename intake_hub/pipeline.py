"""Конвейер обработки заявок: чтение, проверка, расчёт, срок, хранение."""

import logging
import time
from dataclasses import dataclass, field

from intake_hub.config import Settings
from intake_hub.models import PricedRequest, RawRequest, RejectedRequest
from intake_hub.pricing import PriceList
from intake_hub.sla import calc_deadline
from intake_hub.sources.http_source import SourceError
from intake_hub.storage import Storage
from intake_hub.validation import validate

logger = logging.getLogger("intake_hub.pipeline")


@dataclass
class RunResult:
    """Итог одного запуска конвейера."""

    accepted: int = 0
    rejected: int = 0
    duplicates: int = 0
    total_cost: float = 0.0
    reasons: dict[str, int] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    per_source: dict[str, int] = field(default_factory=dict)
    seconds: float = 0.0
    run_id: int = 0

    @property
    def total(self) -> int:
        """Всего обработано заявок."""
        return self.accepted + self.rejected + self.duplicates


def _load(source) -> list[RawRequest]:
    """Получить заявки из источника (метод read или fetch)."""
    if hasattr(source, "read"):
        return source.read()
    return source.fetch()


class Pipeline:
    """Конвейер: read -> validate -> price -> sla -> store."""

    def __init__(self, settings: Settings, sources: list, storage: Storage) -> None:
        """Создать конвейер с набором источников и хранилищем."""
        self.settings = settings
        self.sources = sources
        self.storage = storage
        self.price_list = PriceList.load(settings.price_csv)

    def process(self, raw: RawRequest) -> PricedRequest | RejectedRequest:
        """Проверить одну заявку и рассчитать срок и стоимость."""
        request, reasons = validate(raw, self.price_list.models())
        if request is None:
            return RejectedRequest(raw=raw, reasons=reasons)
        deadline = calc_deadline(request.created_dt, request.priority, self.settings)
        cost = self.price_list.calc_cost(request.model_code, request.priority)
        return PricedRequest(request=request, deadline=deadline, cost=cost, status="accepted")

    def run(self) -> RunResult:
        """Выполнить обработку всех источников и записать итог запуска."""
        started = time.perf_counter()
        self.storage.init_schema()
        self.storage.sync_price_items(self.price_list)
        result = RunResult()
        for source in self.sources:
            try:
                raws = _load(source)
            except SourceError as exc:
                logger.error("Источник %s пропущен: %s", source.name, exc)
                result.errors.append(f"{source.name}: {exc}")
                continue
            result.per_source[source.name] = len(raws)
            for raw in raws:
                self._handle(raw, result)
        result.total_cost = round(result.total_cost, 2)
        result.seconds = round(time.perf_counter() - started, 3)
        result.run_id = self.storage.save_run(
            result.accepted, result.rejected, result.duplicates, result.total_cost
        )
        return result

    def _handle(self, raw: RawRequest, result: RunResult) -> None:
        """Обработать одну заявку и обновить счётчики результата."""
        outcome = self.process(raw)
        if isinstance(outcome, RejectedRequest):
            self.storage.save_reject(outcome)
            result.rejected += 1
            for code in outcome.reasons:
                result.reasons[code] = result.reasons.get(code, 0) + 1
        elif self.storage.upsert_request(outcome):
            result.accepted += 1
            result.total_cost += outcome.cost
        else:
            result.duplicates += 1
