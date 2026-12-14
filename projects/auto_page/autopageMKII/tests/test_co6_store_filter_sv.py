import os
import sys
import unittest
from unittest.mock import MagicMock, patch

PROJECT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from functions.pos.pricing_engine import POSPricingReconciler


def _voucher(code, store_id, cash, desc_prefix):
    """คูปอง Voucher 500 บาท (รูปแบบเดียวกับ productCouponDetail ของ CO6-012008)"""
    return {
        "couponCode": code,
        "couponDetailCash": cash,
        "couponDetailDisc": 0.0,
        "couponType": 10520005,
        "couponTypeEn": "Add-on",
        "couponTypeTh": "Add-on",
        "couponDetailRemark": "Voucher",
        "couponDesc": f"({desc_prefix}) Promotion Support Sale Out Notebook Lenovo Voucher Online Period 11-31 Dec '26 (NW) (Add On)",
        "startDate": "Dec 11, 2026 12:00:01 AM",
        "endDate": "Dec 31, 2026 11:59:59 PM",
        "couponBranchs": [{"couponBranchId": 180, "couponStoreId": store_id}],
        "usedFlag": False,
        "basicFlag": True,
        "conditionFlag": False,
    }


class TestCo6StoreFilterSellerVoucher(unittest.TestCase):
    """เลือก SV 500 ของ CO6-012008 ให้เหลือตัวเดียวตาม branch/store ของ session"""

    def setUp(self):
        self.mock_bot = MagicMock()
        self.app = self.mock_bot.app
        self.app.marketplace_target.get.return_value = "Shopee"
        self.mock_bot.items = [{"เลขอ้างอิง SKU (SKU Reference No.)": "CO6-012008"}]
        self.app.items = self.mock_bot.items
        self.reconciler = POSPricingReconciler(self.mock_bot)
        self.reconciler._product_master_cache = {
            "CO6-012008": [{
                "productCouponDetail": [
                    _voucher("CP2612110006", 208, 500.0, "SITS1"),
                    _voucher("CP2612110008", 207, 500.0, "SITL1"),
                    _voucher("CP2612110009", 723, 500.0, "SITLE"),
                    _voucher("CP2612110010", 206, 300.0, "SITO1"),
                ]
            }]
        }

    def _aggregated_codes_for_store(self, store_id):
        ctx = {"branch_id": 180, "store_id": store_id, "emp_id": None, "store_code": None, "token": None}
        with patch.object(self.reconciler, "get_smco_session_context", return_value=ctx):
            res = self.reconciler.get_aggregated_combo_coupons("CO6-012008")
        return [c["code"] for c in res]

    def test_store_208_keeps_only_cp2612110006_among_500_vouchers(self):
        """session อยู่ร้าน 208 -> SV 500 ที่เหลือต้องเป็น CP2612110006 เพียงตัวเดียว"""
        codes = self._aggregated_codes_for_store(208)
        vouchers_500 = [c for c in codes if c in ("CP2612110006", "CP2612110008", "CP2612110009")]
        self.assertEqual(vouchers_500, ["CP2612110006"])


if __name__ == "__main__":
    unittest.main()
