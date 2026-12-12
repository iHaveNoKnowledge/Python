import os
import sys
import unittest
from unittest.mock import MagicMock

PROJECT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

import pandas as pd

from functions.pos.pricing_engine import POSPricingReconciler, has_oc_dc_adjustment


class TestBypassCpWithDcAdjustment(unittest.TestCase):
    """cp_name = None (bypass marker) ต้องไม่ทำให้ dc_amount/oc_amount ของแถวถูกข้าม"""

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
        self.mock_app.cp_df = pd.DataFrame([{
            'sku': 'PR5-000631', 'sale_price': 1659.0, 'cp_name': 'None',
            'oc_amount': '', 'dc_amount': '1131',
        }])

    def test_helper_detects_numeric_and_auto(self):
        self.assertTrue(has_oc_dc_adjustment('', '1131'))
        self.assertTrue(has_oc_dc_adjustment('50', ''))
        self.assertTrue(has_oc_dc_adjustment('', 'auto'))
        self.assertFalse(has_oc_dc_adjustment('', ''))
        self.assertFalse(has_oc_dc_adjustment('NONE', 'none'))
        self.assertFalse(has_oc_dc_adjustment(None, None))

    def test_bypass_row_with_dc_still_applies_dc_without_coupon(self):
        item = {'เลขอ้างอิง SKU (SKU Reference No.)': 'PR5-000631', 'จำนวน': 1}
        chosen = {'cp_name': 'None', 'oc_amount': '', 'dc_amount': '1131'}

        result = self.reconciler.apply_chosen_pricing_candidate(
            item=item, sku_key='PR5-000631', item_no_1indexed=1,
            chosen_cand=chosen, expected_price=1659.0, purchased_date='12/12/2026',
        )

        self.assertTrue(result)
        self.reconciler.apply_candidate_coupons_if_missing.assert_not_called()
        self.reconciler.smco_set_discount_product.assert_called_once_with('PR5-000631', '1131', qty=1)
        self.reconciler.smco_set_overcharge_product.assert_not_called()

    def test_bypass_row_without_adjustment_still_skips(self):
        item = {'เลขอ้างอิง SKU (SKU Reference No.)': 'PR5-000631', 'จำนวน': 1}
        chosen = {'cp_name': 'None', 'oc_amount': '', 'dc_amount': ''}

        result = self.reconciler.apply_chosen_pricing_candidate(
            item=item, sku_key='PR5-000631', item_no_1indexed=1,
            chosen_cand=chosen, expected_price=1659.0, purchased_date='12/12/2026',
        )

        self.assertTrue(result)
        self.reconciler.apply_candidate_coupons_if_missing.assert_not_called()
        self.reconciler.smco_set_discount_product.assert_not_called()
        self.reconciler.smco_set_overcharge_product.assert_not_called()


if __name__ == '__main__':
    unittest.main()
