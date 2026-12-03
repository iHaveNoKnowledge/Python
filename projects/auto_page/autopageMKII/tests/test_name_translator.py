"""
ทดสอบ functions/name_translator.translate_name
- ชื่อที่ใช้ได้อยู่แล้ว (ไทย/อังกฤษ/ตัวเลข) ต้องไม่เรียกการแปล
- ชื่ออื่นต้องแปลผ่าน translate_fn ที่ฉีดเข้ามา
- เมื่อแปลพัง หรือผลว่าง ต้องคืนชื่อเดิม ไม่ crash
"""

import os
import sys
import unittest
from unittest.mock import MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from functions.name_translator import translate_name


class TranslateNameTest(unittest.TestCase):

    def test_thai_name_passes_through_without_calling_translator(self):
        fn = MagicMock(return_value="SHOULD NOT BE USED")
        self.assertEqual(translate_name("สมชาย ใจดี", translate_fn=fn), "สมชาย ใจดี")
        fn.assert_not_called()

    def test_english_name_passes_through(self):
        fn = MagicMock(return_value="SHOULD NOT BE USED")
        self.assertEqual(translate_name("Wang Wei", translate_fn=fn), "Wang Wei")
        fn.assert_not_called()

    def test_foreign_name_is_translated(self):
        fn = MagicMock(return_value="Somchai Jaidee")
        # ใช้ตัวอักษรที่ regex ไม่รองรับ เช่น จีน เพื่อให้เข้าเส้นทางแปล
        self.assertEqual(translate_name("李小龙", translate_fn=fn), "Somchai Jaidee")
        fn.assert_called_once_with("李小龙")

    def test_translator_error_returns_original(self):
        fn = MagicMock(side_effect=RuntimeError("blocked"))
        self.assertEqual(translate_name("李小龙", translate_fn=fn), "李小龙")

    def test_empty_result_returns_original(self):
        fn = MagicMock(return_value="   ")
        self.assertEqual(translate_name("李小龙", translate_fn=fn), "李小龙")

    def test_none_result_returns_original(self):
        fn = MagicMock(return_value=None)
        self.assertEqual(translate_name("李小龙", translate_fn=fn), "李小龙")


if __name__ == "__main__":
    unittest.main()
