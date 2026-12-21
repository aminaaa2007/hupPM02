"""Тесты прайс-листа и расчёта стоимости."""

import pytest

from intake_hub.pricing import calc_cost


def test_load_price_list(price_list):
    assert len(price_list) == 12
    assert "KKM-410" in price_list
    assert "NOPE-1" not in price_list
    assert "PRN-110" in price_list.models()


def test_cost_normal(price_list):
    # PRN-110: 1400 + 1200 * 1.0 = 2600
    assert price_list.calc_cost("PRN-110", "normal") == 2600.0


def test_cost_priority_surcharge(price_list):
    assert price_list.calc_cost("PRN-110", "high") == 3250.0
    assert price_list.calc_cost("PRN-110", "urgent") == 3900.0


def test_cost_custom_hours(price_list):
    assert price_list.calc_cost("SCN-150", "normal", hours=2) == 800 + 2400


def test_cost_wrapper_matches_method(price_list):
    assert calc_cost(price_list, "POS-310", "high") == price_list.calc_cost("POS-310", "high")


def test_cost_unknown_model_or_priority(price_list):
    with pytest.raises(KeyError):
        price_list.calc_cost("ZZZ-000", "normal")
    with pytest.raises(KeyError):
        price_list.calc_cost("PRN-110", "someday")
