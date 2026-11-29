"""Tests for T9149 measurement filtering and value mapping."""

from __future__ import annotations

from custom_components.eufy_scale_p2_pro.api.measurements import is_p2_pro, latest, value


def test_is_p2_pro_filtering() -> None:
    assert is_p2_pro({"product_code": "eufy T9149"})
    assert is_p2_pro({"product_code": "T9149"})
    assert is_p2_pro({"product_code": "t9149111"})
    assert is_p2_pro({"model": "T9149"})
    assert not is_p2_pro({"product_code": "eufy T9148"})
    assert not is_p2_pro({})


def test_latest_filters_to_p2_pro_and_picks_newest() -> None:
    records = [
        {"customer_id": "a", "product_code": "eufy T9149", "update_time": 5, "scale_data": {"weight": 840}},
        {"customer_id": "a", "product_code": "eufy T9149", "update_time": 2, "scale_data": {"weight": 900}},
        {"customer_id": "a", "product_code": "eufy T9148", "update_time": 9, "scale_data": {"weight": 100}},
        {"customer_id": "b", "update_time": 3, "scale_data": {"weight": 600}},
        {"customer_id": "c", "device_model": "T9149", "create_time": 7, "scale_data": {"weight": 725}},
    ]
    result = latest(records)
    assert set(result) == {"a", "c"}
    assert value(result["a"]["values"], "weight") == 84.0
    assert value(result["c"]["values"], "weight") == 72.5


def test_missing_or_invalid_values() -> None:
    assert value({"body_fat": 0}, "body_fat") is None
    assert value({"body_fat": -5}, "body_fat") is None
    assert value({"body_fat": True}, "body_fat") is None
    assert value({}, "body_fat") is None
    assert value({"body_fat": 20.2}, "body_fat") == 20.2
