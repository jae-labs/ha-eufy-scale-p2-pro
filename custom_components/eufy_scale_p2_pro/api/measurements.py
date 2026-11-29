"""Measurement selection and field mappings."""
FIELDS = {
    "weight": ("Weight", "kg", 0.1),
    "body_fat": ("Body fat", "%", 1),
    "body_fat_mass": ("Body fat mass", "kg", 1),
    "muscle_mass": ("Muscle mass", "kg", 1),
    "skeletal_muscle_mass": ("Skeletal muscle mass", "kg", 1),
    "bone_mass": ("Bone mass", "kg", 1),
    "water": ("Body water", "%", 1),
    "subcutaneous_fat_rate": ("Subcutaneous fat", "%", 1),
    "visceral_fat": ("Visceral fat", None, 1),
    "bmi": ("BMI", None, 1),
    "bmr": ("Basal metabolic rate", "kcal/d", 1),
    "body_age": ("Body age", "yr", 1),
    "protein_ratio": ("Protein", "%", 1),
    "heart_rate": ("Heart rate", "bpm", 1),
}


def latest(records):
    result = {}
    for record in records:
        customer = record.get("customer_id")
        timestamp = record.get("update_time") or record.get("create_time")
        values = record.get("scale_data")
        model = record.get("product_code")
        if not customer or not isinstance(timestamp, (int, float)) or not isinstance(values, dict):
            continue
        if model and not str(model).upper().startswith("T9149"):
            continue
        customer = str(customer)
        if customer in result and result[customer]["timestamp"] >= timestamp:
            continue
        result[customer] = {"timestamp": timestamp, "values": values}
    return result


def value(values, key):
    number = values.get(key)
    if isinstance(number, bool) or not isinstance(number, (float, int)) or number <= 0:
        return None
    return round(number * FIELDS[key][2], 2)
