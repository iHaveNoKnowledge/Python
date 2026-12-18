import os
import sys
import unittest

import pandas as pd

PROJECT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from functions.marketplace_detect import (
    LAZADA_MARKER_COLUMN, detect_marketplace, has_lazada_marker)


class TestDetectMarketplace(unittest.TestCase):

    def test_converted_lazada_file_with_marker_is_lazada(self):
        """ไฟล์ที่ตัวแปลง Lazada สร้าง ใช้คอลัมน์แบบ Shopee แต่ต้องได้ LAZADA เพราะมี marker"""
        df = pd.DataFrame({
            'หมายเลขคำสั่งซื้อ': ['1'],
            'ส่วนลดจาก Shopee': [0.0],
            'โค้ดส่วนลดชำระโดย Shopee (เช่น โค้ดจากโปรแกรม ร้านโค้ดคุ้ม)': [0.0],
            LAZADA_MARKER_COLUMN: ['LAZADA'],
        })
        self.assertEqual(detect_marketplace(df), 'LAZADA')

    def test_marker_is_case_and_space_insensitive(self):
        df = pd.DataFrame({'ส่วนลดจาก Shopee': [0.0], LAZADA_MARKER_COLUMN: [' lazada ']})
        self.assertEqual(detect_marketplace(df), 'LAZADA')

    def test_shopee_export_without_marker_is_shopee(self):
        df = pd.DataFrame({'ส่วนลดจาก Shopee': [0.0], 'หมายเลขคำสั่งซื้อ': ['1']})
        self.assertEqual(detect_marketplace(df), 'SHOPEE')

    def test_marker_with_other_value_does_not_force_lazada(self):
        df = pd.DataFrame({'ส่วนลดจาก Shopee': [0.0], LAZADA_MARKER_COLUMN: ['SHOPEE']})
        self.assertEqual(detect_marketplace(df), 'SHOPEE')

    def test_raw_lazada_export_with_lazada_column_name_is_lazada(self):
        df = pd.DataFrame({'ส่วนลดจาก Lazada': [0.0], 'orderNumber': ['1']})
        self.assertEqual(detect_marketplace(df), 'LAZADA')

    def test_mixed_keywords_without_marker_raises(self):
        df = pd.DataFrame({'ส่วนลดจาก Shopee': [0.0], 'ส่วนลดจาก Lazada': [0.0]})
        with self.assertRaises(ValueError):
            detect_marketplace(df)

    def test_no_keyword_and_no_marker_raises(self):
        df = pd.DataFrame({'orderNumber': ['1'], 'unitPrice': [10.0]})
        with self.assertRaises(ValueError):
            detect_marketplace(df)


class TestHasLazadaMarker(unittest.TestCase):

    def test_missing_column_is_false(self):
        self.assertFalse(has_lazada_marker(['ส่วนลดจาก Shopee']))

    def test_column_without_values_check_is_true(self):
        self.assertTrue(has_lazada_marker([LAZADA_MARKER_COLUMN]))

    def test_values_check_uses_callback(self):
        self.assertFalse(has_lazada_marker([LAZADA_MARKER_COLUMN], lambda c: ['SHOPEE']))
        self.assertTrue(has_lazada_marker([LAZADA_MARKER_COLUMN], lambda c: ['LAZADA']))


if __name__ == '__main__':
    unittest.main()
