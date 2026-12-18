import os
import sys
import unittest
from unittest.mock import MagicMock

PROJECT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from functions.pos.pricing_engine import POSPricingReconciler


class TestSellerVoucherTwoStepSuggestion(unittest.TestCase):
    """ขั้นที่ 1 ของการแนะนำเมื่อ Seller Voucher ไม่พบบน SMCO: หา CP/DC อย่างเดียว (ตัด SV ออก)"""

    def setUp(self):
        self.mock_bot = MagicMock()
        self.app = self.mock_bot.app
        self.app.marketplace_target.get.return_value = "Shopee"
        self.app.cus_purchase_time.get.return_value = "2026-12-14 10:00:00"
        self.app.correct_sku_pattern.side_effect = lambda x: [x]
        self.mock_bot.merged_dict = {"SMCO :: เปิดการขาย": "window_handle_smco"}
        self.mock_bot.items = [{"เลขอ้างอิง SKU (SKU Reference No.)": "PR5-000660"}]
        self.app.items = self.mock_bot.items
        self.reconciler = POSPricingReconciler(self.mock_bot)
        self.reconciler.last_preselected_smco_coupons = []

    def test_exclude_sv_finds_cp_that_reaches_pre_sv_price(self):
        """มี CP ลด 1187 พอดี และมี SV 50 อยู่ด้วย ขั้นที่ 1 ต้องแนะนำ CP ไม่ใช่ SV"""
        self.reconciler.last_scanned_smco_coupon_details = [
            {"code": "CP2612140002", "discount": 50.0, "desc": "Seller Voucher 50", "is_selected": False},
            {"code": "CP2612100015", "discount": 1187.0, "desc": "Promo 1187", "is_selected": False},
        ]

        res = self.reconciler.find_suggested_cp_for_discount(
            1187.0, require_seller_voucher=False, exclude_seller_voucher=True
        )
        self.assertIsNotNone(res)
        self.assertEqual(res["suggested_code"], "CP2612100015")
        self.assertNotIn("CP2612140002", res["suggested_code"])

    def test_exclude_sv_does_not_combine_sv_with_cp(self):
        """CP 1137 + SV 50 = 1187 แต่ขั้นที่ 1 ต้องไม่รวม SV จึงไม่มีคำแนะนำ (SV จะเป็นขั้นที่ 2)"""
        self.reconciler.last_scanned_smco_coupon_details = [
            {"code": "CP2612140002", "discount": 50.0, "desc": "Seller Voucher 50", "is_selected": False},
            {"code": "CP2612100015", "discount": 1137.0, "desc": "Promo 1137", "is_selected": False},
        ]

        res = self.reconciler.find_suggested_cp_for_discount(
            1187.0, require_seller_voucher=False, exclude_seller_voucher=True
        )
        self.assertIsNone(res)

    def test_exclude_sv_returns_none_when_only_sv_matches(self):
        """ถ้าส่วนลดที่ต้องการตรงกับ SV เท่านั้น และไม่มี CP/DC ตรง ขั้นที่ 1 ต้องไม่แนะนำอะไร"""
        self.reconciler.last_scanned_smco_coupon_details = [
            {"code": "CP2612140002", "discount": 50.0, "desc": "Seller Voucher 50", "is_selected": False},
        ]

        res = self.reconciler.find_suggested_cp_for_discount(
            50.0, require_seller_voucher=False, exclude_seller_voucher=True
        )
        self.assertIsNone(res)


if __name__ == "__main__":
    unittest.main()
