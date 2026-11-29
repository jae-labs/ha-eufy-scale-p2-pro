"""Measurement parsing tests."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("measurements", Path(__file__).parents[1] / "custom_components/eufy_scale_p2_pro/api/measurements.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class TestMeasurements(unittest.TestCase):
    def test_latest_by_profile(self):
        records = [
            {"customer_id": "a", "product_code": "T9149", "update_time": 5, "scale_data": {"weight": 840}},
            {"customer_id": "a", "product_code": "T9149", "update_time": 2, "scale_data": {"weight": 900}},
            {"customer_id": "a", "product_code": "other", "update_time": 9, "scale_data": {"weight": 100}},
            {"customer_id": "b", "update_time": 3, "scale_data": {"weight": 600}},
        ]
        result = module.latest(records)
        self.assertEqual(module.value(result["a"]["values"], "weight"), 84)
        self.assertEqual(result["b"]["timestamp"], 3)

    def test_missing_values(self):
        self.assertIsNone(module.value({"body_fat": 0}, "body_fat"))
        self.assertIsNone(module.value({"body_fat": True}, "body_fat"))
        self.assertEqual(module.value({"body_fat": 20.2}, "body_fat"), 20.2)
