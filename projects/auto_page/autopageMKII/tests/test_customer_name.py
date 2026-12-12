"""
ทดสอบ functions/customer_name.build_customer_name และ skip_translation_for
- SHOPEE: พฤติกรรมเดิม (แปลชื่อ 'ชื่อ', ถ้าพังต่อด้วย customerName + ชื่อ mask + เบอร์)
- LAZADA: ใช้เฉพาะ 'ชื่อ' ไม่แปล ไม่ fallback ไป 'ชื่อผู้ใช้ (ผู้ซื้อ)'
"""

import os
import sys
import unittest
from unittest.mock import MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from functions.customer_name import build_customer_name, skip_translation_for


class ShopeeNameTest(unittest.TestCase):

    def test_translates_normalized_billing_name(self):
        fn = MagicMock(side_effect=lambda t: t)
        data = {'ชื่อ': "  สมชาย​  ใจดี  "}
        out = build_customer_name('SHOPEE', data, "M*", "08x", fn)
        fn.assert_called_once_with("สมชาย ใจดี")
        self.assertEqual(out, "สมชาย ใจดี")

    def test_falls_back_when_translator_fails(self):
        fn = MagicMock(side_effect=RuntimeError("down"))
        data = {'ชื่อ': "x", 'ชื่อผู้ใช้ (ผู้ซื้อ)': "(buyer)"}
        out = build_customer_name('SHOPEE', data, "M*", "08x", fn)
        self.assertEqual(out, "buyer M* 08x")

    def test_fallback_when_billing_name_missing(self):
        fn = MagicMock(side_effect=lambda t: t)
        data = {'ชื่อผู้ใช้ (ผู้ซื้อ)': "buyer"}
        out = build_customer_name('SHOPEE', data, "M*", "08x", fn)
        self.assertEqual(out, "buyer M* 08x")

    def test_unknown_marketplace_uses_shopee_path(self):
        fn = MagicMock(side_effect=lambda t: t)
        build_customer_name('', {'ชื่อ': "สมชาย"}, "", "", fn)
        fn.assert_called_once_with("สมชาย")


class LazadaNameTest(unittest.TestCase):

    def test_uses_billing_name_without_translating(self):
        fn = MagicMock(side_effect=lambda t: "SHOULD NOT BE USED")
        data = {'ชื่อ': "李小龙 สมชาย", 'ชื่อผู้ใช้ (ผู้ซื้อ)': "buyer"}
        out = build_customer_name('LAZADA', data, "M*", "08x", fn)
        fn.assert_not_called()
        self.assertEqual(out, "李小龙 สมชาย")

    def test_never_uses_customer_username(self):
        data = {'ชื่อ': "", 'ชื่อผู้ใช้ (ผู้ซื้อ)': "buyer"}
        out = build_customer_name('LAZADA', data, "M*", "08x", MagicMock())
        self.assertEqual(out, "")

    def test_non_string_billing_name_returns_empty(self):
        data = {'ชื่อ': float('nan')}
        out = build_customer_name('LAZADA', data, "M*", "08x", MagicMock())
        self.assertEqual(out, "")

    def test_normalizes_whitespace_and_zero_width_space(self):
        data = {'ชื่อ': " A​   B "}
        out = build_customer_name('LAZADA', data, "", "", MagicMock())
        self.assertEqual(out, "A B")


class SkipTranslationTest(unittest.TestCase):

    def test_only_lazada_skips(self):
        self.assertTrue(skip_translation_for('LAZADA'))
        self.assertFalse(skip_translation_for('SHOPEE'))
        self.assertFalse(skip_translation_for(''))


if __name__ == '__main__':
    unittest.main()
