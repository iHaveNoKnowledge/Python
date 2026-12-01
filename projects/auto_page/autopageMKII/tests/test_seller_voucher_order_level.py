"""
ทดสอบ OrderFinancials: seller voucher ระดับออเดอร์
- ค่าเดียวกันซ้ำทุกแถว (เช่น 50 ทั้ง 2 แถว) ต้องนับครั้งเดียว
- ออเดอร์ SKU เดียว หักเข้า SKU นั้นครั้งเดียว
- ออเดอร์หลาย SKU ไม่หักเข้า SKU ใด (ไม่เดาว่า voucher เป็นของ SKU ไหน)
- ค่า voucher ระดับแถวที่ต่างกันยังทำงานแบบเดิม
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from functions.pos.pricing_engine import OrderFinancials

SKU = "เลขอ้างอิง SKU (SKU Reference No.)"


def _row(sku, price, voucher, qty="1"):
    return {SKU: sku, "ราคาขายสุทธิ": price, "จำนวน": qty,
            "ส่วนลดจาก Shopee": "0", "โค้ดส่วนลดชำระโดยผู้ขาย": voucher}


class OrderLevelVoucherTest(unittest.TestCase):

    def test_repeated_order_voucher_counted_once_multi_sku(self):
        """ออเดอร์ 2 SKU voucher 50 ซ้ำทั้งสองแถว -> ต้องไม่หัก 100 และไม่หักเข้า SKU ใด"""
        items = [_row("IP4-002322", "299.00", "50"), _row("CO6-011872", "16390.00", "50")]
        fin = OrderFinancials(items=items, seller_voucher=50.0, marketplace="SHOPEE")
        self.assertEqual(fin.item_expected_prices["IP4-002322"], 299.0)
        self.assertEqual(fin.item_expected_prices["CO6-011872"], 16390.0)
        self.assertEqual(fin.final_billing_price, 16639.0)  # sum 16689 - voucher 50

    def test_repeated_order_voucher_single_sku_applied_once(self):
        """SKU เดียวมี 2 แถว voucher 50 ซ้ำ -> หัก 50 ครั้งเดียว"""
        items = [_row("ME1-001277", "150.00", "50"), _row("ME1-001277", "150.00", "50")]
        fin = OrderFinancials(items=items, seller_voucher=50.0, marketplace="SHOPEE")
        self.assertEqual(fin.aggregated_items["ME1-001277"]["total_seller_voucher"], 50.0)
        # (150+150 - 50) / 2 หน่วย = 125 ต่อชิ้น
        self.assertEqual(fin.item_expected_prices["ME1-001277"], 125.0)

    def test_single_row_single_sku_voucher_goes_to_that_sku(self):
        items = [_row("SP4-000302", "1500.00", "60", qty="10")]
        fin = OrderFinancials(items=items, seller_voucher=60.0, marketplace="SHOPEE")
        self.assertEqual(fin.item_expected_prices["SP4-000302"], 144.0)

    def test_order_voucher_multi_sku_is_not_allocated_to_any_sku(self):
        """voucher ระดับออเดอร์ที่ไม่มีข้อมูลระดับแถว และมีหลาย SKU -> ไม่หักเข้า SKU สูงสุด"""
        items = [_row("AAA-000001", "1000.00", ""), _row("BBB-000002", "5000.00", "")]
        fin = OrderFinancials(items=items, seller_voucher=200.0, marketplace="SHOPEE")
        self.assertEqual(fin.item_expected_prices["AAA-000001"], 1000.0)
        self.assertEqual(fin.item_expected_prices["BBB-000002"], 5000.0)
        self.assertEqual(fin.aggregated_items["BBB-000002"]["total_seller_voucher"], 0.0)
        self.assertEqual(fin.final_billing_price, 5800.0)  # ยอดออกบิลยังหัก voucher ระดับออเดอร์

    def test_distinct_row_level_values_still_summed_per_row(self):
        """ค่าต่างกันในแต่ละแถว = ยอดระดับแถว หักเข้าแถวนั้นตามเดิม"""
        items = [_row("CCC-000003", "1000.00", "30"), _row("DDD-000004", "2000.00", "70")]
        fin = OrderFinancials(items=items, seller_voucher=100.0, marketplace="SHOPEE")
        self.assertEqual(fin.item_expected_prices["CCC-000003"], 970.0)
        self.assertEqual(fin.item_expected_prices["DDD-000004"], 1930.0)


if __name__ == "__main__":
    unittest.main()
