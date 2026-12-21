"""Модели данных конвейера обработки заявок."""

from dataclasses import asdict, dataclass, field
from datetime import datetime


@dataclass
class RawRequest:
    """Заявка в том виде, в котором она пришла из источника (все поля — строки)."""

    external_id: str
    source: str
    customer_name: str
    phone: str
    email: str
    model_code: str
    problem: str
    priority: str
    created_at: str

    def to_dict(self) -> dict:
        """Вернуть заявку в виде словаря."""
        return asdict(self)


@dataclass
class Request:
    """Заявка, прошедшая проверку: поля нормализованы, дата разобрана."""

    external_id: str
    source: str
    customer_name: str
    phone: str
    email: str
    model_code: str
    problem: str
    priority: str
    created_at: str
    created_dt: datetime


@dataclass
class PricedRequest:
    """Проверенная заявка с рассчитанными сроком, стоимостью и статусом."""

    request: Request
    deadline: datetime
    cost: float
    status: str = "accepted"


@dataclass
class RejectedRequest:
    """Отклонённая заявка и список кодов причин отклонения."""

    raw: RawRequest
    reasons: list[str] = field(default_factory=list)
