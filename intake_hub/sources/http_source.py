"""Получение заявок с HTTP-портала (JSON) с повторными запросами при сбоях."""

import logging
import time

import requests

from intake_hub.models import RawRequest

logger = logging.getLogger("intake_hub.http")


class SourceError(Exception):
    """Источник заявок недоступен или вернул некорректный ответ."""


class HttpSource:
    """Источник заявок — JSON-API портала."""

    name = "portal"

    def __init__(
        self, url: str, retries: int = 3, timeout: float = 3.0, backoff: float = 0.2
    ) -> None:
        """Сохранить параметры.

        Аргументы:
            url: адрес API.
            retries: число повторных попыток после первой.
            timeout: таймаут одного запроса, секунды.
            backoff: пауза перед повтором, секунды (растёт линейно).
        """
        self.url = url
        self.retries = retries
        self.timeout = timeout
        self.backoff = backoff
        self.attempts = 0

    def fetch(self) -> list[RawRequest]:
        """Запросить заявки; при 5xx и сетевых ошибках повторять запрос.

        Исключения:
            SourceError: исчерпаны попытки либо ответ не является корректным JSON.
        """
        total = self.retries + 1
        last_error = "неизвестная ошибка"
        for attempt in range(1, total + 1):
            self.attempts = attempt
            try:
                response = requests.get(self.url, timeout=self.timeout)
            except (requests.Timeout, requests.ConnectionError) as exc:
                last_error = f"сетевая ошибка: {exc.__class__.__name__}"
            else:
                if response.status_code < 500:
                    return self._parse(response)
                last_error = f"HTTP {response.status_code}"
            if attempt < total:
                logger.warning(
                    "Повторный запрос %d из %d: %s (%s)", attempt, self.retries,
                    self.url, last_error,
                )
                time.sleep(self.backoff * attempt)
        raise SourceError(f"Портал недоступен после {total} попыток: {last_error}")

    def _parse(self, response: requests.Response) -> list[RawRequest]:
        """Разобрать ответ с кодом < 500."""
        if response.status_code != 200:
            raise SourceError(f"Портал вернул HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError as exc:
            raise SourceError("Ответ портала не является JSON") from exc
        items = payload.get("items") if isinstance(payload, dict) else payload
        if not isinstance(items, list):
            raise SourceError("В ответе портала нет списка заявок")
        result: list[RawRequest] = []
        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                logger.warning(
                    "Пропущен некорректный элемент ответа портала "
                    "(индекс %d, тип %s): ожидался JSON-объект",
                    idx,
                    type(item).__name__,
                )
                continue
            result.append(self._to_raw(item))
        return result

    def _to_raw(self, item: dict) -> RawRequest:
        """Преобразовать элемент JSON в RawRequest."""
        def get(key: str) -> str:
            value = item.get(key)
            return "" if value is None else str(value).strip()

        return RawRequest(
            external_id=get("external_id"),
            source=self.name,
            customer_name=get("customer_name"),
            phone=get("phone"),
            email=get("email"),
            model_code=get("model_code"),
            problem=get("problem"),
            priority=get("priority"),
            created_at=get("created_at"),
        )
