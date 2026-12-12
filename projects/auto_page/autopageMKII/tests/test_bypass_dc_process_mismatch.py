import os
import sys
import unittest
from unittest.mock import MagicMock

PROJECT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from functions.pos.pricing_engine import POSPricingReconciler


class TestBypassDcInProcessPriceMismatches(unittest.TestCase):
    """POS สูงกว่าราคาเป้าหมาย (diff < 0) และแถว cp_data เป็น NONE + dc_amount ต้องลดราคาด้วย DC"""

    def setUp(self):
        self.mock_bot = MagicMock()
        self.mock_app = MagicMock()
        self.mock_bot.app = self.mock_app
        self.mock_bot.ProductManager = MagicMock()
        self.reconciler = POSPricingReconciler(self.mock_bot)
        self.reconciler.app = self.mock_app
        self.reconciler.driver = MagicMock()
        self.reconciler.apply_candidate_coupons_if_missing = MagicMock(return_value=True)
        self.reconciler.smco_set_discount_product = MagicMock()
        self.reconciler.smco_set_overcharge_product = MagicMock()
        # จำลองว่าทุกชุดที่อยู่ในตารางพบบน SMCO (scan จริงคืน [] เมื่อไม่พบสินค้าในตะกร้า) และไม่มีคูปองใหม่
        self.reconciler.scan_matching_cp_candidates_on_smco = MagicMock(
            side_effect=lambda item_no, cp_candidates, **kw: list(cp_candidates))
        self.reconciler.find_all_matching_coupons_on_smco = MagicMock(return_value=[])
        self.reconciler.find_suggested_cp_for_discount = MagicMock(return_value=None)
        self.reconciler._record_missing_cp_with_dates = MagicMock()
        self.mock_app.items = [
            {'เลขอ้างอิง SKU (SKU Reference No.)': 'PR5-000631', 'ชื่อสินค้า': 'CANON', 'จำนวน': 1}
        ]
        self.mock_app.cus_purchase_time.get.return_value = '2026-12-12 13:26'
        self.reconciler.find_all_cp_candidates_from_excel = MagicMock(return_value=[
            {"cp_name": "None", "oc_amount": "", "dc_amount": "1131", "source": "TABLE"}
        ])

    def test_bypass_row_with_dc_lowers_price_when_pos_is_higher(self):
        verification_result = {
            "price": {
                "PR5-000631": {"ok": False, "actual": 2790.0, "expected": 1659.0, "diff": -1131.0}
            }
        }

        self.reconciler.process_price_mismatches(verification_result)

        self.reconciler.smco_set_discount_product.assert_called_once_with('PR5-000631', '1131', qty=1)


if __name__ == "__main__":
    unittest.main()
