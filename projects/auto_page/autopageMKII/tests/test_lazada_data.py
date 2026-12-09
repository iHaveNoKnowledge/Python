"""
ทดสอบ functions/lazada_data.normalize_postcode
- จำนวนเต็มและ float ที่เป็นจำนวนเต็มต้องได้ข้อความไม่มี .0
- ค่าว่าง (None, NaN, ช่องว่าง) ต้องได้ ''
- ข้อความเดิมคงไว้ ตัดช่องว่างหัวท้าย และตัด .0 ที่ท้ายข้อความ
- สร้างข้อความเดิมจาก pandas ที่มีช่องว่างแล้วต้องได้ค่าที่ถูกต้อง
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from functions.lazada_data import normalize_postcode


class NormalizePostcodeTest(unittest.TestCase):

    def test_whole_number_float_has_no_decimal(self):
        self.assertEqual(normalize_postcode(10330.0), "10330")

    def test_int_becomes_text(self):
        self.assertEqual(normalize_postcode(10330), "10330")

    def test_nan_and_none_become_empty(self):
        self.assertEqual(normalize_postcode(float('nan')), "")
        self.assertEqual(normalize_postcode(None), "")

    def test_blank_text_becomes_empty(self):
        self.assertEqual(normalize_postcode("   "), "")

    def test_text_with_trailing_dot_zero_is_fixed(self):
        self.assertEqual(normalize_postcode("10330.0"), "10330")

    def test_plain_text_is_kept_and_trimmed(self):
        self.assertEqual(normalize_postcode(" 10330 "), "10330")

    def test_non_integer_float_is_kept_as_text(self):
        self.assertEqual(normalize_postcode(10.5), "10.5")


if __name__ == '__main__':
    unittest.main()
