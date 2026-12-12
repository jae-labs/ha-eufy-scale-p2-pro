"""Measurement filtering, value mapping, and hourly statistics aggregation for T9149."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from math import isfinite
from statistics import mean
from typing import Any

from ..const import MODEL_P2_PRO

FIELDS: dict[str, tuple[str, str | None, float]] = {
    "weight": ("Weight", "kg", 0.1),
    "body_fat": ("Body fat", "%", 1.0),
    "body_fat_mass": ("Body fat mass", "kg", 1.0),
    "muscle_mass": ("Muscle mass", "kg", 1.0),
    "skeletal_muscle_mass": ("Skeletal muscle mass", "kg", 1.0),
    "bone_mass": ("Bone mass", "kg", 1.0),
    "water": ("Body water", "%", 1.0),
    "subcutaneous_fat_rate": ("Subcutaneous fat", "%", 1.0),
    "visceral_fat": ("Visceral fat", None, 1.0),
    "bmi": ("BMI", None, 1.0),
    "bmr": ("Basal metabolic rate", "kcal/d", 1.0),
    "body_age": ("Body age", "yr", 1.0),
    "protein_ratio": ("Protein", "%", 1.0),
    "heart_rate": ("Heart rate", "bpm", 1.0),
}


def is_p2_pro(record: dict[str, Any]) -> bool:
    model = record.get("product_code") or record.get("model") or record.get("device_model")
    return bool(model and MODEL_P2_PRO in str(model).upper())


def parse_measurement_time(record: dict[str, Any]) -> tuple[int | float, datetime] | None:
    """Return a usable Unix timestamp and its corresponding UTC datetime."""
    update_time = record.get("update_time")
    # False is malformed, not the legacy numeric-zero fallback sentinel.
    if isinstance(update_time, bool):
        return None
    timestamp = update_time or record.get("create_time")
    if isinstance(timestamp, bool) or not isinstance(timestamp, (int, float)):
        return None
    try:
        return timestamp, datetime.fromtimestamp(timestamp, UTC)
    except (OverflowError, OSError, ValueError):
        return None


def latest(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for record in records:
        if not is_p2_pro(record):
            continue
        customer = record.get("customer_id")
        measurement_time = parse_measurement_time(record)
        values = record.get("scale_data")
        if not customer or measurement_time is None or not isinstance(values, dict) or not values:
            continue
        timestamp, _ = measurement_time
        customer_id = str(customer)
        if customer_id in result and result[customer_id]["timestamp"] >= timestamp:
            continue
        result[customer_id] = {"timestamp": timestamp, "values": values}
    return result


def value(values: dict[str, Any], key: str) -> float | None:
    number = values.get(key)
    if isinstance(number, bool) or not isinstance(number, (float, int)) or number <= 0:
        return None
    try:
        scaled = number * FIELDS[key][2]
    except OverflowError:
        return None
    return round(scaled, 2) if isfinite(scaled) else None


def hourly_statistics(
    records: list[dict[str, Any]],
    customer: str,
    key: str,
    *,
    include_sample_times: bool = False,
) -> list[dict[str, Any]]:
    buckets: dict[datetime, list[tuple[float, float]]] = defaultdict(list)
    for record in records:
        if not is_p2_pro(record):
            continue
        if str(record.get("customer_id") or "") != customer:
            continue
        measurement_time = parse_measurement_time(record)
        values = record.get("scale_data")
        if measurement_time is None or not isinstance(values, dict):
            continue
        val = value(values, key)
        if val is None:
            continue
        timestamp, dt = measurement_time
        hour_start = dt.replace(minute=0, second=0, microsecond=0)
        buckets[hour_start].append((float(timestamp), val))

    stats: list[dict[str, Any]] = []
    for hour_start in sorted(buckets):
        points = sorted(buckets[hour_start], key=lambda item: item[0])
        vals = [val for _, val in points]
        total = sum(vals)
        average = total / len(vals) if isfinite(total) else mean(vals)
        stats.append(
            {
                "start": hour_start,
                "mean": round(average, 2),
                "min": min(vals),
                "max": max(vals),
                "state": vals[-1],
            }
        )
        if include_sample_times:
            stats[-1]["sample_times"] = tuple(timestamp for timestamp, _ in points)
    return stats
