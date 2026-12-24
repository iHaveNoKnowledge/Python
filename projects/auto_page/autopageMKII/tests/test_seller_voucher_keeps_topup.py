"""
ขั้น Seller Voucher (SV) ใน auto inv ต้องไม่ปลด top-up ที่ cp_data ให้ใช้
รันโค้ดเลือกคูปองจริงกับหน้า POS จำลอง ที่ราคาเปลี่ยนตามคูปอง/OC/DC ที่เลือกอยู่
"""

import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from functions.pos import pricing_engine as pe

COL_SKU = "เลขอ้างอิง SKU (SKU Reference No.)"
TOPUP, ADDON, SV = "DC2611280001", "CP2612090024", "CP2612110030"
DISCOUNT = {TOPUP: 100.0, ADDON: 40.0, SV: 150.0}
BASE = 5280.0


class CouponButton:
    def __init__(self, selected):
        self.selected = selected
        self.clicks = 0

    @property
    def text(self):
        return "Selected" if self.selected else "Select"

    def get_attribute(self, _name):
        return "btn btn-primary" if self.selected else "btn"

    def is_displayed(self):
        return True

    def click(self):
        self.selected = not self.selected
        self.clicks += 1


class FakePos:
    """หน้า POS จำลอง: สินค้าทุกตัวมี top-up ติดมาตั้งแต่แรก"""

    def __init__(self, skus):
        self.coupons = {s: {c: CouponButton(c == TOPUP) for c in DISCOUNT} for s in skus}
        self.current = None
        self.switch_to = MagicMock()

    def execute_script(self, script, *_args):
        return list(self.coupons) if "innerText" in script else None

    def find_elements(self, _by, query):
        if "modal" in query:
            return []
        if "panel-default" in query:
            return [self._panel(s) for s in self.coupons]
        if "okCoupon" in query:
            return [SimpleNamespace(is_displayed=lambda: True, click=self._close)]
        if self.current and "selectCoupon" in query:
            return list(self.coupons[self.current].values())
        if self.current and "price-sku-h1" in query:
            return [SimpleNamespace(text=c) for c in self.coupons[self.current]]
        return []

    def _close(self):
        self.current = None

    def _panel(self, sku):
        def find_elements(_by, query):
            if "tooltip" in query:
                return [SimpleNamespace(text=c, get_attribute=lambda _n: "") for c in self.selected(sku)]
            return [SimpleNamespace(click=lambda: setattr(self, "current", sku))]
        return SimpleNamespace(text=sku, find_elements=find_elements)

    def selected(self, sku):
        return {c for c, b in self.coupons[sku].items() if b.selected}

    def clicks(self, coupon):
        return [btns[coupon].clicks for btns in self.coupons.values()]


class SellerVoucherKeepsTopupTest(unittest.TestCase):

    def setUp(self):
        sleeper = patch.object(pe.time, "sleep")
        sleeper.start()
        self.addCleanup(sleeper.stop)

    def _run(self, rows, expected, sku="AA1-000001", voucher=150.0):
        """รัน process_price_mismatches แล้วคืน (pos, ราคาสุดท้าย)"""
        subs = sku.split("+")
        pos = FakePos(subs)
        adjust = {"oc": 0.0, "dc": 0.0}

        # คูปองของเซ็ต: ยอดรวมทั้งเซ็ตเท่ากับ DISCOUNT จึงแบ่งเท่ากันต่อตัว
        def price():
            off = sum(DISCOUNT[c] / len(subs) for s in subs for c in pos.selected(s))
            return round(BASE - off + adjust["oc"] - adjust["dc"], 2)

        def verify():
            actual = price()
            return {sku: {"expected": expected, "actual": actual, "diff": round(expected - actual, 2),
                          "ok": actual == expected}}

        app, bot = MagicMock(), MagicMock()
        app.items = [{COL_SKU: sku, "จำนวน": 1}]
        app.correct_sku_pattern = lambda text: str(text).split("+")
        app.is_auto_invoice_mode.get.return_value = True
        app.financials = SimpleNamespace(seller_voucher=voucher)
        app.cus_seller_voucher.get.return_value = voucher
        bot.app, bot.driver = app, pos
        bot.ProductManager.verify_item_price.side_effect = verify

        rec = pe.POSPricingReconciler(bot)
        rec.app, rec.bot, rec.driver = app, bot, pos
        rec.last_scanned_smco_coupon_details = [
            {"code": c, "discount": d, "desc": "Seller Voucher" if c == SV else "Promotion"}
            for c, d in DISCOUNT.items()]
        rows = [{"oc_amount": "", "dc_amount": "", "source": "TABLE", **r} for r in rows]
        rec.find_all_cp_candidates_from_excel = lambda *_a: rows
        rec.get_admin_resolver_override = lambda *_a: ""
        rec.scan_matching_cp_candidates_on_smco = lambda *_a, **_k: [
            r for r in rows if set(r["cp_name"].replace(",", " ").split()) <= set(DISCOUNT)]
        rec.find_suggested_cp_for_discount = lambda *_a, **_k: None
        rec.find_all_matching_coupons_on_smco = lambda *_a, **_k: []
        rec.smco_set_overcharge_product = lambda _s, v, **_k: adjust.__setitem__("oc", float(v))
        rec.smco_set_discount_product = lambda _s, v, **_k: adjust.__setitem__("dc", float(v))

        rec.process_price_mismatches({"price": verify()})
        return pos, price()

    def test_topup_in_recipe_is_never_clicked(self):
        pos, final = self._run([{"cp_name": f"{SV} {TOPUP}"}], expected=5030.0)
        self.assertEqual(pos.selected("AA1-000001"), {SV, TOPUP})
        self.assertEqual(pos.clicks(TOPUP), [0])
        self.assertEqual(final, 5030.0)

    def test_topup_with_overcharge_reaches_order_price(self):
        """MNL-002516: 5,280 - 100 (top-up) - 150 (SV) + OC 58 = 5,088"""
        pos, final = self._run([{"cp_name": f"{SV} {TOPUP}", "oc_amount": "58"}], expected=5088.0)
        self.assertEqual(pos.clicks(TOPUP), [0])
        self.assertEqual(final, 5088.0)

    def test_topup_with_manual_discount_reaches_order_price(self):
        pos, final = self._run([{"cp_name": f"{SV} {TOPUP}", "dc_amount": "30"}], expected=5000.0)
        self.assertEqual(pos.clicks(TOPUP), [0])
        self.assertEqual(final, 5000.0)

    def test_topup_and_addon_with_voucher(self):
        pos, final = self._run([{"cp_name": f"{TOPUP}, {ADDON} {SV}"}], expected=4990.0)
        self.assertEqual(pos.selected("AA1-000001"), {TOPUP, ADDON, SV})
        self.assertEqual(pos.clicks(TOPUP), [0])
        self.assertEqual(final, 4990.0)

    def test_topup_not_in_recipe_is_still_removed(self):
        pos, final = self._run([{"cp_name": SV}], expected=5130.0)
        self.assertEqual(pos.selected("AA1-000001"), {SV})
        self.assertEqual(final, 5130.0)

    def test_bundle_keeps_topup_on_every_item(self):
        pos, final = self._run([{"cp_name": f"{SV} {TOPUP}"}], expected=5030.0, sku="AA1-000001+BB1-000002")
        self.assertEqual([pos.selected(s) for s in ("AA1-000001", "BB1-000002")], [{SV, TOPUP}] * 2)
        self.assertEqual(pos.clicks(TOPUP), [0, 0])
        self.assertEqual(final, 5030.0)

    def test_several_rows_do_not_commit_to_the_first_row(self):
        """หลายแถว: ขั้น SV ต้องไม่ใช้สูตรของแถวแรก ราคาที่ตรงกับแถว SV อย่างเดียวจึงจบได้"""
        rows = [{"cp_name": f"{SV} {TOPUP}"}, {"cp_name": SV}]
        pos, final = self._run(rows, expected=5130.0)
        self.assertEqual(pos.selected("AA1-000001"), {SV})
        self.assertEqual(final, 5130.0)


if __name__ == "__main__":
    unittest.main()
