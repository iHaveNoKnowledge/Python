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


class TestRecorderExpectedSalePrice(unittest.TestCase):
    """sale_price ที่บันทึกลง cp_data ต้องเป็น expected = ราคาขาย + ส่วนลด Shopee - ส่วนลดผู้ขาย (ไม่ใช่ราคาขายหลังหัก Shopee)"""

    def setUp(self):
        self.mock_bot = MagicMock()
        self.mock_app = self.mock_bot.app
        self.mock_app.marketplace_target.get.return_value = "Shopee"
        self.mock_app.financials = None

    def test_sale_price_is_expected_including_shopee_discount(self):
        """MNL-002532 (ออเดอร์ 261213RB3PJ7M3): ราคาขาย 6710 + Shopee 190 = 6900 ต้องบันทึกเป็น 6900"""
        with tempfile.TemporaryDirectory() as tmpdir:
            excel_path = os.path.join(tmpdir, "cp_data.xlsx")
            df = pd.DataFrame([
                {"sku": "MNL-002532", "sale_price": 6900.0, "cp_name": "", "usage_start_date": "",
                 "usage_end_date": "", "last_order_id": "", "last_used_cp": "", "last_actual_price": ""}
            ])
            df.to_excel(excel_path, index=False)

            self.mock_app.cp_table_location = excel_path
            self.mock_app.cp_df = df
            self.mock_app.items = [{
                "เลขอ้างอิง SKU (SKU Reference No.)": "MNL-002532",
                "ราคาขาย": 6710.0,
                "ราคาตั้งต้น": 6900.0,
                "ส่วนลดจาก Shopee": 190.0,
                "โค้ดส่วนลดชำระโดยผู้ขาย": 0.0,
                "จำนวน": 1,
            }]

            reconciler = POSPricingReconciler(self.mock_bot)
            reconciler._dual_cp_loader = MagicMock()
            reconciler.scrape_pos_cart_items = MagicMock(return_value=[
                {"sku": "MNL-002532", "unit_net": 6900.0, "coupons": "NONE"}
            ])

            reconciler.record_pos_cart_summary_to_excel("261213RB3PJ7M3")

            res_df = pd.read_excel(excel_path)
            self.assertEqual(len(res_df), 1, "ต้องจับคู่แถว 6900 เดิม ไม่สร้างแถว 6710 ใหม่")
            self.assertAlmostEqual(float(res_df.loc[0, "sale_price"]), 6900.0, places=2)
            self.assertEqual(str(res_df.loc[0, "last_order_id"]).strip(), "261213RB3PJ7M3")


if __name__ == "__main__":
    unittest.main()
