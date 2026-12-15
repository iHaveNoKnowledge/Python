import os
import sys
import tempfile
import unittest
from unittest.mock import MagicMock

import pandas as pd

PROJECT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from functions.pos.pricing_engine import POSPricingReconciler


SKU = "MNL-002498"
EXPECTED = 3553.0
PATTERN = "CP2611300006 DC2611280001"


class TestSuggestDcEqualsActualMinusExpected(unittest.TestCase):
    """payload ที่ส่งไป GAS (record_pos_cart_summary_to_excel) ต้อง:
    - จับคู่แถวด้วย SKU + expected (ไม่ใช่ราคาจริง) และ sale_price เป็น expected
    - suggested_dc_amount ของ pattern ที่มี DC = ราคาจริง − expected ของออเดอร์นั้น
    - ไม่คัดลอก DC ของแถวที่ราคาเท่ากับราคาจริง"""

    def setUp(self):
        self.mock_bot = MagicMock()
        self.mock_app = self.mock_bot.app
        self.mock_app.marketplace_target.get.return_value = "Shopee"
        self.mock_app.financials = None

    def _run(self, actual, tmpdir, row_over=None):
        excel_path = os.path.join(tmpdir, "cp_data.xlsx")
        row = {"sku": SKU, "sale_price": EXPECTED, "cp_name": "", "suggested_cp": PATTERN,
               "dc_amount": "7", "suggested_dc_amount": "", "usage_start_date": "", "usage_end_date": "",
               "last_order_id": "", "last_used_cp": "", "last_actual_price": ""}
        row.update(row_over or {})
        df = pd.DataFrame([row])
        df.to_excel(excel_path, index=False)

        self.mock_app.cp_table_location = excel_path
        self.mock_app.cp_df = df
        self.mock_app.items = [{
            "เลขอ้างอิง SKU (SKU Reference No.)": SKU,
            "ราคาขาย": 3455.0,
            "ราคาตั้งต้น": 3553.0,
            "ส่วนลดจาก Shopee": 98.0,
            "โค้ดส่วนลดชำระโดยผู้ขาย": 0.0,
            "จำนวน": 1,
        }]

        reconciler = POSPricingReconciler(self.mock_bot)
        reconciler._dual_cp_loader = MagicMock()
        reconciler.scrape_pos_cart_items = MagicMock(return_value=[
            {"sku": SKU, "unit_net": float(actual), "coupons": PATTERN}
        ])
        reconciler.record_pos_cart_summary_to_excel("261212TESTORDER")

        self.assertTrue(reconciler._dual_cp_loader.push_record_to_gas.called)
        return reconciler._dual_cp_loader.push_record_to_gas.call_args[0][0]

    def test_gas_payload_dc_is_actual_minus_expected_and_matches_expected_row(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            payload = self._run(3560.0, tmpdir)

        self.assertAlmostEqual(float(payload["sale_price"]), EXPECTED, places=2)
        self.assertAlmostEqual(float(payload["expected_price"]), EXPECTED, places=2)
        self.assertEqual(str(payload["suggested_dc_amount"]), "7")
        self.assertAlmostEqual(float(payload["last_actual_price"]), 3560.0, places=2)

    def test_gas_payload_dc_for_other_order_price_uses_its_own_gap(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            payload = self._run(3590.0, tmpdir)

        self.assertEqual(str(payload["suggested_dc_amount"]), "37")
        self.assertAlmostEqual(float(payload["sale_price"]), EXPECTED, places=2)

    def test_gas_payload_oc_falls_back_to_oc_amount_when_suggested_oc_blank(self):
        # suggested_oc_amount ว่าง (NaN) ต้องไม่ทำให้ตกค่า oc_amount ของแถว (30)
        with tempfile.TemporaryDirectory() as tmpdir:
            payload = self._run(EXPECTED, tmpdir, row_over={"oc_amount": "30", "dc_amount": ""})

        self.assertEqual(str(payload["suggested_oc_amount"]), "30")


if __name__ == "__main__":
    unittest.main()
