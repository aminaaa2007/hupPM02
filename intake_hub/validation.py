"""Проверка и нормализация входных заявок.

Коды причин отклонения: PHONE, EMAIL, MODEL, PRIORITY, DATE, NAME, PROBLEM.
"""

import re
from collections.abc import Collection
from datetime import datetime

from intake_hub.models import RawRequest, Request

PRIORITIES = ("normal", "high", "urgent")
REASON_CODES = ("PHONE", "EMAIL", "MODEL", "PRIORITY", "DATE", "NAME", "PROBLEM")
DATE_FORMATS = ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S")
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")
MODEL_RE = re.compile(r"^[A-Z]{2,4}-\d{3}$")
MIN_PROBLEM_LEN = 5
MIN_YEAR = 2020


def normalize_phone(value: str) -> str | None:
    """Привести телефон к виду ``+7 (900) 000-00-00``.

    Возвращает None, если номер не содержит 10 значащих цифр
    (допустимы префиксы ``+7`` и ``8``).
    """
    digits = re.sub(r"\D", "", value or "")
    if len(digits) == 11 and digits[0] in "78":
        digits = digits[1:]
    if len(digits) != 10 or digits[0] not in "3489":
        return None
    return f"+7 ({digits[:3]}) {digits[3:6]}-{digits[6:8]}-{digits[8:]}"


def parse_datetime(value: str) -> datetime | None:
    """Разобрать дату заявки; вернуть None при неверном формате."""
    for fmt in DATE_FORMATS:
        try:
            parsed = datetime.strptime((value or "").strip(), fmt)
        except ValueError:
            continue
        return parsed if parsed.year >= MIN_YEAR else None
    return None


def validate(
    raw: RawRequest, known_models: Collection[str] | None = None
) -> tuple[Request | None, list[str]]:
    """Проверить заявку.

    Аргументы:
        raw: необработанная заявка.
        known_models: допустимые коды моделей (если None — проверяется только формат).

    Возвращает пару (заявка или None, список кодов причин). Если список причин
    пуст, заявка корректна и все поля нормализованы.
    """
    reasons: list[str] = []
    name = " ".join((raw.customer_name or "").split())
    if len(name) < 2 or any(ch.isdigit() for ch in name):
        reasons.append("NAME")
    phone = normalize_phone(raw.phone)
    if phone is None:
        reasons.append("PHONE")
    email = (raw.email or "").strip().lower()
    if not EMAIL_RE.match(email):
        reasons.append("EMAIL")
    model = (raw.model_code or "").strip().upper()
    if not MODEL_RE.match(model) or (known_models is not None and model not in known_models):
        reasons.append("MODEL")
    problem = " ".join((raw.problem or "").split())
    if len(problem) < MIN_PROBLEM_LEN:
        reasons.append("PROBLEM")
    priority = (raw.priority or "").strip().lower()
    if priority not in PRIORITIES:
        reasons.append("PRIORITY")
    created_dt = parse_datetime(raw.created_at)
    if created_dt is None:
        reasons.append("DATE")
    if reasons or phone is None or created_dt is None:
        return None, reasons
    request = Request(
        external_id=raw.external_id,
        source=raw.source,
        customer_name=name,
        phone=phone,
        email=email,
        model_code=model,
        problem=problem,
        priority=priority,
        created_at=created_dt.strftime("%Y-%m-%d %H:%M:%S"),
        created_dt=created_dt,
    )
    return request, []
