"""Тесты проверки и нормализации заявок."""

import dataclasses

import pytest

from intake_hub.validation import normalize_phone, parse_datetime, validate


@pytest.mark.parametrize(
    "value",
    ["+7 (900) 111-22-33", "8 900 111 22 33", "+79001112233", "900-111-22-33", "89001112233"],
)
def test_normalize_phone_formats(value):
    assert normalize_phone(value) == "+7 (900) 111-22-33"


@pytest.mark.parametrize("value", ["", "12-34", "+7 (900) 12", "+7 (000) 111-22-33", "abc"])
def test_normalize_phone_invalid(value):
    assert normalize_phone(value) is None


def test_validate_ok_normalizes_fields(good_raw):
    request, reasons = validate(good_raw)
    assert reasons == []
    assert request.phone == "+7 (900) 111-22-33"
    assert request.email == "ivanov@example.com"
    assert request.model_code == "PRN-110"
    assert request.priority == "high"
    assert request.created_dt.hour == 10


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("phone", "12", "PHONE"),
        ("email", "bad.example.com", "EMAIL"),
        ("model_code", "XX", "MODEL"),
        ("priority", "critical", "PRIORITY"),
        ("created_at", "02.11.2026", "DATE"),
        ("customer_name", "", "NAME"),
        ("customer_name", "Ivanov 123", "NAME"),
        ("problem", "ab", "PROBLEM"),
    ],
)
def test_validate_reports_each_code(good_raw, field, value, code):
    raw = dataclasses.replace(good_raw, **{field: value})
    request, reasons = validate(raw)
    assert request is None
    assert reasons == [code]


def test_validate_unknown_model_with_catalog(good_raw):
    raw = dataclasses.replace(good_raw, model_code="ZZZ-999")
    assert validate(raw, known_models={"PRN-110"})[1] == ["MODEL"]
    assert validate(raw)[1] == []


def test_validate_multiple_reasons(good_raw):
    raw = dataclasses.replace(good_raw, phone="1", email="x", priority="?")
    request, reasons = validate(raw)
    assert request is None
    assert reasons == ["PHONE", "EMAIL", "PRIORITY"]


def test_parse_datetime_variants():
    assert parse_datetime("2026-11-02T10:30:00").minute == 30
    assert parse_datetime("2026-11-02 10:30:15").second == 15
    assert parse_datetime("2026-11-31 10:00") is None
    assert parse_datetime("1999-01-01 10:00") is None
