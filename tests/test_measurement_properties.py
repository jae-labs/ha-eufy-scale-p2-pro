"""Bounded offline properties for batches of synthetic T9149 measurements."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st

from custom_components.eufy_scale_p2_pro.api.measurements import hourly_statistics, latest, value

_BASE_HOUR = datetime(2026, 1, 2, 8, tzinfo=UTC)
_BASE_TIMESTAMP = int(_BASE_HOUR.timestamp())
_CUSTOMER = "synthetic-profile"

# Use the same bounded settings in local and PR runs.
_PROPERTY_SETTINGS = settings(max_examples=60, derandomize=True, database=None)
_READINGS = st.dictionaries(
    keys=st.integers(min_value=0, max_value=3 * 3600 - 1),
    values=st.integers(min_value=20, max_value=200),
    min_size=1,
    max_size=12,
)
_UNUSABLE = st.sampled_from((True, "invalid", float("nan"), float("inf"), -(10**20), 10**20))
_BAD_INSERTIONS = st.lists(
    st.tuples(st.integers(min_value=0, max_value=20), _UNUSABLE),
    min_size=1,
    max_size=6,
)


def _record(timestamp: object, weight_kg: int) -> dict[str, Any]:
    return {
        "customer_id": _CUSTOMER,
        "product_code": "T9149",
        "update_time": timestamp,
        "scale_data": {"weight": weight_kg * 10},
    }


@_PROPERTY_SETTINGS
@given(readings=_READINGS, bad_insertions=_BAD_INSERTIONS)
def test_unusable_timestamps_do_not_change_valid_batch(
    readings: dict[int, int],
    bad_insertions: list[tuple[int, bool | str | float]],
) -> None:
    valid = [_record(_BASE_TIMESTAMP + seconds, kg) for seconds, kg in readings.items()]
    mixed = list(valid)
    for position, timestamp in bad_insertions:
        mixed.insert(position % (len(mixed) + 1), _record(timestamp, 201))

    assert latest(mixed) == latest(valid)
    assert hourly_statistics(mixed, _CUSTOMER, "weight") == hourly_statistics(
        valid, _CUSTOMER, "weight"
    )


@_PROPERTY_SETTINGS
@given(readings=_READINGS)
def test_batch_order_preserves_latest_and_hourly_statistics(readings: dict[int, int]) -> None:
    newest = max(readings)
    expected_latest = {
        _CUSTOMER: {
            "timestamp": _BASE_TIMESTAMP + newest,
            "values": {"weight": readings[newest] * 10},
        },
    }
    by_hour: dict[int, list[int]] = defaultdict(list)
    for seconds in sorted(readings):
        by_hour[seconds // 3600].append(readings[seconds])
    expected_history = [
        {
            "start": _BASE_HOUR + timedelta(hours=hour),
            "mean": round(sum(weights) / len(weights), 2),
            "min": min(weights),
            "max": max(weights),
            "state": weights[-1],
        }
        for hour, weights in by_hour.items()
    ]

    valid = [_record(_BASE_TIMESTAMP + seconds, kg) for seconds, kg in readings.items()]
    for records in (valid, list(reversed(valid))):
        assert latest(records) == expected_latest
        assert hourly_statistics(records, _CUSTOMER, "weight") == expected_history


@_PROPERTY_SETTINGS
@given(
    readings=_READINGS,
    bad_values=st.lists(
        st.sampled_from((float("nan"), float("inf"), float("-inf"), 10**400)),
        min_size=1,
        max_size=6,
    ),
)
def test_unusable_values_do_not_reach_sensors_or_hourly_history(
    readings: dict[int, int],
    bad_values: list[int | float],
) -> None:
    valid = [_record(_BASE_TIMESTAMP + seconds, kg) for seconds, kg in readings.items()]
    mixed = list(valid)
    for offset, bad_value in enumerate(bad_values):
        bad_reading = _record(_BASE_TIMESTAMP + offset, 0)
        bad_reading["scale_data"] = {"weight": bad_value}
        mixed.insert(2 * offset, bad_reading)

    assert hourly_statistics(mixed, _CUSTOMER, "weight") == hourly_statistics(
        valid, _CUSTOMER, "weight"
    )
    for bad_value in bad_values:
        assert value({"weight": bad_value}, "weight") is None


@_PROPERTY_SETTINGS
@given(
    raw_weight=st.sampled_from((1.5e308, 1.7e308, 1.79e308)),
    samples=st.integers(min_value=12, max_value=24),
)
def test_hourly_mean_remains_finite_when_the_sum_overflows(
    raw_weight: float,
    samples: int,
) -> None:
    records = [
        {**_record(_BASE_TIMESTAMP + offset, 0), "scale_data": {"weight": raw_weight}}
        for offset in range(samples)
    ]
    expected_weight = round(raw_weight * 0.1, 2)

    assert hourly_statistics(records, _CUSTOMER, "weight") == [
        {
            "start": _BASE_HOUR,
            "mean": expected_weight,
            "min": expected_weight,
            "max": expected_weight,
            "state": expected_weight,
        },
    ]


@_PROPERTY_SETTINGS
@given(
    readings=_READINGS,
    other_readings=_READINGS,
    newest_weight=st.integers(min_value=20, max_value=200),
    gap=st.integers(min_value=1, max_value=600),
)
def test_empty_payloads_cannot_hide_newer_partial_measurements(
    readings: dict[int, int],
    other_readings: dict[int, int],
    newest_weight: int,
    gap: int,
) -> None:
    other_customer = "synthetic-other-profile"
    older = [
        {**_record(_BASE_TIMESTAMP + offset, kg), "scale_data": {"weight": kg * 10, "body_fat": 18}}
        for offset, kg in readings.items()
    ]
    other = [
        {**_record(_BASE_TIMESTAMP + offset, kg), "customer_id": other_customer}
        for offset, kg in other_readings.items()
    ]
    newest_time = _BASE_TIMESTAMP + max(readings) + gap
    newest = _record(newest_time, newest_weight)
    blanks = [
        {
            **_record(max(newest_time, _BASE_TIMESTAMP + max(other_readings)) + gap, 0),
            "customer_id": customer,
            "scale_data": {},
        }
        for customer in (_CUSTOMER, other_customer, "synthetic-unmeasured-profile")
    ]
    expected = {
        _CUSTOMER: {"timestamp": newest_time, "values": {"weight": newest_weight * 10}},
        other_customer: {
            "timestamp": _BASE_TIMESTAMP + max(other_readings),
            "values": {"weight": other_readings[max(other_readings)] * 10},
        },
    }

    assert latest([*older, *other, newest]) == expected
    assert latest([blanks[0], *older, *other, newest, *blanks[1:]]) == expected
