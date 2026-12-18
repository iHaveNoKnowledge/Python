import os
import sys
import unittest
from unittest.mock import MagicMock

PROJECT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

import pandas as pd

from functions.pos.pricing_engine import POSPricingReconciler, is_clear_all_cp, CLEAR_ALL_SENTINEL


SKU = 'MNL-002265'


class TestClearAllCpMarker(unittest.TestCase):
    """cp_name = 'no' = เอาคูปอง/Auto Top-up ออกทั้งหมดบน SMCO, NONE = ไม่แตะคูปองเดิม"""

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
        self.reconciler.cp_sonic_blow_process = MagicMock(return_value=True)
        # จำลองว่าทุกชุดที่อยู่ในตารางพบบน SMCO (scan จริงคืน [] เมื่อไม่พบสินค้าในตะกร้า) และไม่มีคูปองใหม่
        self.reconciler.scan_matching_cp_candidates_on_smco = MagicMock(
            side_effect=lambda item_no, cp_candidates, **kw: list(cp_candidates))
        self.reconciler.find_all_matching_coupons_on_smco = MagicMock(return_value=[])
        self.reconciler.find_suggested_cp_for_discount = MagicMock(return_value=None)
        self.reconciler._record_missing_cp_with_dates = MagicMock()
        self.mock_app.items = [
            {'เลขอ้างอิง SKU (SKU Reference No.)': SKU, 'ชื่อสินค้า': 'ACER Monitor', 'จำนวน': 1}
        ]
        self.mock_app.cus_purchase_time.get.return_value = '2026-12-12 13:26'

    def test_is_clear_all_cp_exact_match_only(self):
        self.assertTrue(is_clear_all_cp('no'))
        self.assertTrue(is_clear_all_cp('NO'))
        self.assertTrue(is_clear_all_cp('  No  '))
        self.assertFalse(is_clear_all_cp('NO CP'))
        self.assertFalse(is_clear_all_cp('NO_CP'))
        self.assertFalse(is_clear_all_cp('NONE'))
        self.assertFalse(is_clear_all_cp('NORMAL'))
        self.assertFalse(is_clear_all_cp(''))
        self.assertFalse(is_clear_all_cp(None))

    def test_apply_no_clears_all_and_skips_dc(self):
        chosen = {'cp_name': 'no', 'oc_amount': '', 'dc_amount': '1131'}
        result = self.reconciler.apply_chosen_pricing_candidate(
            item={'จำนวน': 1}, sku_key=SKU, item_no_1indexed=1,
            chosen_cand=chosen, expected_price=1659.0, purchased_date='12/12/2026',
        )
        self.assertTrue(result)
        self.reconciler.cp_sonic_blow_process.assert_called_once_with(1, CLEAR_ALL_SENTINEL)
        self.reconciler.smco_set_discount_product.assert_not_called()
        self.reconciler.apply_candidate_coupons_if_missing.assert_not_called()

    def test_find_all_keeps_no_row_and_matches_as_no_coupon(self):
        self.mock_app.cp_df = pd.DataFrame([{
            'sku': SKU, 'sale_price': 1659.0, 'cp_name': 'no',
            'usage_start_date': '01/10/2026', 'usage_end_date': '31/12/2026',
            'oc_amount': '', 'dc_amount': '',
        }])
        self.mock_app.correct_sku_pattern.return_value = [SKU]
        cands = self.reconciler.find_all_cp_candidates_from_excel(SKU, 1659.0, '15/12/2026')
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0]['cp_name'], 'no')

    def test_process_mismatch_no_clears_when_pos_higher(self):
        self.reconciler.find_all_cp_candidates_from_excel = MagicMock(return_value=[
            {"cp_name": "no", "oc_amount": "", "dc_amount": "1131", "source": "TABLE"}
        ])
        verification_result = {"price": {SKU: {"ok": False, "actual": 2790.0, "expected": 1659.0, "diff": -1131.0}}}
        self.reconciler.process_price_mismatches(verification_result)
        self.reconciler.cp_sonic_blow_process.assert_called_with(1, CLEAR_ALL_SENTINEL)
        self.reconciler.smco_set_discount_product.assert_not_called()

    def test_diff_positive_none_with_oc_applies_overcharge(self):
        self.reconciler.find_all_cp_candidates_from_excel = MagicMock(return_value=[
            {"cp_name": "NONE", "oc_amount": "57.0", "dc_amount": ""}
        ])
        verification_result = {"price": {SKU: {"ok": False, "actual": 3475.0, "expected": 3532.0, "diff": 57.0}}}
        self.reconciler.process_price_mismatches(verification_result)
        self.reconciler.smco_set_overcharge_product.assert_called_once_with(SKU, '57.0')
        self.reconciler.cp_sonic_blow_process.assert_not_called()


if __name__ == "__main__":
    unittest.main()
