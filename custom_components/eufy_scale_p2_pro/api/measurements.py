"""Measurement filtering and field mappings for T9149."""

from __future__ import annotations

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
    if not model:
        return True
    return str(model).upper().startswith(MODEL_P2_PRO)


def latest(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for record in records:
        if not is_p2_pro(record):
            continue
        customer = record.get("customer_id")
        timestamp = record.get("update_time") or record.get("create_time")
        values = record.get("scale_data")
        if not customer or not isinstance(timestamp, (int, float)) or not isinstance(values, dict):
            continue
        customer_id = str(customer)
        if customer_id in result and result[customer_id]["timestamp"] >= timestamp:
            continue
        result[customer_id] = {"timestamp": timestamp, "values": values}
    return result


def value(values: dict[str, Any], key: str) -> float | None:
    number = values.get(key)
    if isinstance(number, bool) or not isinstance(number, (float, int)) or number <= 0:
        return None
    return round(number * FIELDS[key][2], 2)
