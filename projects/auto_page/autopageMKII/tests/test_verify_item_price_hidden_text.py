"""
ทดสอบ ProductManager.verify_item_price เมื่อ element ถูกซ่อน (.text ว่าง)
เช่นตอนอยู่หน้า Payment ที่แถวสินค้าติด ng-hide  ต้องอ่านค่าจาก textContent แทน
และห้ามเปลี่ยนผลลัพธ์เมื่อ .text อ่านได้ปกติ (หน้า POS)
"""

import os
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from functions.product_manager import ProductManager


class FakeEl:
    """จำลอง WebElement: text = ค่าที่แสดงผล, textContent = ค่าใน DOM (ซ่อนได้)"""

    def __init__(self, text: str, text_content: str | None = None):
        self.text = text
        self._text_content = text_content if text_content is not None else text

    def get_attribute(self, name):
        if name == "textContent":
            return self._text_content
        return None


class FakeDriver:
    def __init__(self, skus, prices, qtys):
        self._map = {
            ProductManager.XPATH_SKU_TEXTS: skus,
            ProductManager.XPATH_UNIT_PRICE: prices,
            ProductManager.XPATH_QTY_DISPLAY: qtys,
        }

    def find_elements(self, by, xpath):
        return self._map.get(xpath, [])


def _make_pm(driver, expected_price=11200.0):
    pm = ProductManager.__new__(ProductManager)
    pm.driver = driver
    pm.COL_SKU = "SKU"
    pm.COL_PRICE = "ราคา"
    pm.COL_QTY = "จำนวน"
    pm.shipping_dict = {}

    app = MagicMock()
    app.items = [{"SKU": "MS4-000945", "ราคา": str(expected_price), "จำนวน": "1"}]
    app.cus_ship_cost.get.return_value = False
    app.correct_sku_pattern.side_effect = lambda sku: [sku]
    app.financials = None
    pm.app = app
    return pm


class TestVerifyItemPriceHiddenText(unittest.TestCase):

    def setUp(self):
        self.sleep_patch = patch("functions.product_manager.time.sleep")
        self.sleep_patch.start()

    def tearDown(self):
        self.sleep_patch.stop()

    def test_hidden_price_uses_text_content(self):
        """.text ว่างแต่ textContent มีราคา -> อ่านได้ ไม่ตกไป NOT_FOUND"""
        driver = FakeDriver(
            skus=[FakeEl("MS4-000945")],
            prices=[FakeEl("", "11,200.00")],
            qtys=[FakeEl("", "1")],
        )
        result = _make_pm(driver).verify_item_price()

        self.assertEqual(result["MS4-000945"]["actual"], 11200.0)
        self.assertTrue(result["MS4-000945"]["ok"])

    def test_visible_text_is_unchanged(self):
        """.text อ่านได้ปกติ -> ใช้ค่าจาก .text (ไม่สนใจ textContent) เหมือนเดิม"""
        driver = FakeDriver(
            skus=[FakeEl("MS4-000945")],
            prices=[FakeEl("11,200.00", "99,999.00")],
            qtys=[FakeEl("1")],
        )
        result = _make_pm(driver).verify_item_price()

        self.assertEqual(result["MS4-000945"]["actual"], 11200.0)
        self.assertTrue(result["MS4-000945"]["ok"])

    def test_qty_divides_price_when_hidden(self):
        """ราคาเป็นยอดรวมของบรรทัด (qty=2) ต้องหารด้วย qty หลังอ่านจาก textContent"""
        driver = FakeDriver(
            skus=[FakeEl("MS4-000945")],
            prices=[FakeEl("", "22,400.00")],
            qtys=[FakeEl("", "2")],
        )
        pm = _make_pm(driver, expected_price=11200.0)
        pm.app.items = [{"SKU": "MS4-000945", "ราคา": "11200", "จำนวน": "2"}]
        result = pm.verify_item_price()

        self.assertEqual(result["MS4-000945"]["actual"], 11200.0)

    def test_satang_is_kept(self):
        """ราคามีสตางค์ (1,234.50) ต้องไม่ถูกตัดทิ้งเหลือ 1234"""
        driver = FakeDriver(
            skus=[FakeEl("MS4-000945")],
            prices=[FakeEl("1,234.50")],
            qtys=[FakeEl("1")],
        )
        pm = _make_pm(driver, expected_price=1234.5)
        pm.app.items = [{"SKU": "MS4-000945", "ราคา": "1234.5", "จำนวน": "1"}]
        result = pm.verify_item_price()

        self.assertEqual(result["MS4-000945"]["actual"], 1234.5)
        self.assertTrue(result["MS4-000945"]["ok"])

    def test_both_empty_still_not_found(self):
        """ทั้ง .text และ textContent ว่าง -> ยังคง NOT_FOUND ไม่ crash"""
        driver = FakeDriver(
            skus=[FakeEl("MS4-000945")],
            prices=[FakeEl("", "")],
            qtys=[FakeEl("1")],
        )
        result = _make_pm(driver).verify_item_price()

        self.assertEqual(result["MS4-000945"]["actual"], "NOT_FOUND")
        self.assertFalse(result["MS4-000945"]["ok"])


if __name__ == "__main__":
    unittest.main()
