"""
ทดสอบ helper ที่ใช้ตัดสินเรื่องที่อยู่ Lazada/VAT
- is_blank_search_value: ค่าว่างต้องถูกจับได้ ไม่ให้พิมพ์ '' แล้วกด ENTER เลือกรายการแรก
- is_complete_tax_address: cache เฉพาะผล VAT ที่มีจังหวัด/อำเภอ/ตำบลครบ
- ข้อมูลตัวอย่างจาก VAT API (ภูเก็ต) ต้องผ่านการตรวจว่าครบ
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from functions.lazada_data import is_blank_search_value, is_complete_tax_address


class BlankSearchValueTest(unittest.TestCase):

    def test_empty_and_whitespace_are_blank(self):
        self.assertTrue(is_blank_search_value(''))
        self.assertTrue(is_blank_search_value('   '))
        self.assertTrue(is_blank_search_value(None))

    def test_real_value_is_not_blank(self):
        self.assertFalse(is_blank_search_value('วิชิต'))
        self.assertFalse(is_blank_search_value('ภูเก็ต'))


class CompleteTaxAddressTest(unittest.TestCase):

    def test_complete_result_is_cached(self):
        info = {'province': 'ภูเก็ต', 'district': 'เมืองภูเก็ต',
                'sub_district': 'วิชิต', 'postal_code': '83000'}
        self.assertTrue(is_complete_tax_address(info))

    def test_missing_sub_district_is_not_cached(self):
        info = {'province': 'ภูเก็ต', 'district': 'เมืองภูเก็ต', 'sub_district': ''}
        self.assertFalse(is_complete_tax_address(info))

    def test_missing_key_is_not_cached(self):
        self.assertFalse(is_complete_tax_address({'province': 'ภูเก็ต', 'district': 'เมืองภูเก็ต'}))

    def test_none_values_are_not_cached(self):
        info = {'province': None, 'district': 'เมืองภูเก็ต', 'sub_district': 'วิชิต'}
        self.assertFalse(is_complete_tax_address(info))

    def test_empty_or_non_dict_is_not_cached(self):
        self.assertFalse(is_complete_tax_address({}))
        self.assertFalse(is_complete_tax_address(None))


if __name__ == '__main__':
    unittest.main()
