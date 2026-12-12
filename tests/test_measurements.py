"""Tests for T9149 measurement filtering, value mapping, and hourly statistics."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from custom_components.eufy_scale_p2_pro.api.measurements import (
    hourly_statistics,
    is_p2_pro,
    latest,
    value,
)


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


def test_hourly_statistics_groups_same_hour_and_sorts() -> None:
    t1 = int(datetime(2026, 7, 10, 8, 10, tzinfo=UTC).timestamp())
    t2 = int(datetime(2026, 7, 10, 8, 50, tzinfo=UTC).timestamp())
    t3 = int(datetime(2026, 7, 11, 9, 15, tzinfo=UTC).timestamp())
    records = [
        {"customer_id": "a", "product_code": "eufy T9149", "update_time": t3, "scale_data": {"weight": 850}},
        {"customer_id": "a", "product_code": "eufy T9149", "update_time": t2, "scale_data": {"weight": 842}},
        {"customer_id": "a", "product_code": "eufy T9149", "update_time": t1, "scale_data": {"weight": 838}},
        {"customer_id": "b", "product_code": "eufy T9149", "update_time": t1, "scale_data": {"weight": 600}},
    ]
    stats = hourly_statistics(records, "a", "weight")
    assert len(stats) == 2
    assert stats[0]["start"] == datetime(2026, 7, 10, 8, 0, tzinfo=UTC)
    assert stats[0]["min"] == 83.8
    assert stats[0]["max"] == 84.2
    assert stats[0]["mean"] == 84.0
    assert stats[0]["state"] == 84.2
    assert stats[1]["start"] == datetime(2026, 7, 11, 9, 0, tzinfo=UTC)
    assert stats[1]["state"] == 85.0


def test_latest_skips_incomplete_records_and_keeps_first_at_same_timestamp() -> None:
    valid = {"customer_id": 42, "model": "T9149", "update_time": 10, "scale_data": {"weight": 740}}
    records = [
        {**valid, "customer_id": ""},
        {**valid, "update_time": "invalid"},
        {**valid, "scale_data": []},
        valid,
        {**valid, "scale_data": {"weight": 800}},
    ]

    assert latest(records) == {"42": {"timestamp": 10, "values": {"weight": 740}}}


def test_hourly_statistics_ignores_invalid_data_and_unsupported_models() -> None:
    timestamp = datetime(2026, 1, 2, 8, 1, tzinfo=UTC).timestamp()
    valid = {
        "customer_id": "a",
        "product_code": "T9149",
        "create_time": timestamp,
        "scale_data": {"weight": 740},
    }
    records = [
        {**valid, "product_code": "T9148"},
        {**valid, "create_time": "invalid"},
        {**valid, "scale_data": []},
        {**valid, "scale_data": {"weight": False}},
        {**valid, "scale_data": {}},
        valid,
    ]

    assert hourly_statistics(records, "a", "weight") == [
        {
            "start": datetime(2026, 1, 2, 8, tzinfo=UTC),
            "mean": 74.0,
            "min": 74.0,
            "max": 74.0,
            "state": 74.0,
        },
    ]


@pytest.mark.parametrize("bad_timestamp", [True, False, float("nan"), float("inf"), 10**20])
def test_bad_timestamp_cannot_hide_valid_measurements(
    bad_timestamp: bool | float | int,
) -> None:
    timestamp = datetime(2026, 1, 2, 8, 1, tzinfo=UTC).timestamp()
    valid = {
        "customer_id": "test-profile",
        "model": "T9149",
        "create_time": timestamp,
        "scale_data": {"weight": 740},
    }
    invalid = {**valid, "update_time": bad_timestamp, "scale_data": {"weight": 900}}
    records = [invalid, valid]

    assert latest(records) == {
        "test-profile": {"timestamp": timestamp, "values": {"weight": 740}},
    }
    assert hourly_statistics(records, "test-profile", "weight") == [
        {
            "start": datetime(2026, 1, 2, 8, tzinfo=UTC),
            "mean": 74.0,
            "min": 74.0,
            "max": 74.0,
            "state": 74.0,
        },
    ]


@pytest.mark.parametrize("update", [{}, {"update_time": None}, {"update_time": 0}])
def test_legacy_absent_update_time_uses_creation_time(update) -> None:
    timestamp = datetime(2026, 1, 2, 8, 1, tzinfo=UTC).timestamp()
    record = {
        "customer_id": "test-profile",
        "model": "T9149",
        "create_time": timestamp,
        "scale_data": {"weight": 740},
        **update,
    }
    assert latest([record])["test-profile"]["timestamp"] == timestamp
    assert hourly_statistics([record], "test-profile", "weight")[0]["start"] == datetime(
        2026, 1, 2, 8, tzinfo=UTC
    )
