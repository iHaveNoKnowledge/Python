"""
ทดสอบการตัดสินใจเรื่องที่อยู่จาก VAT lookup (get_vatinfo_data / tax_laz)

- ผล VAT ที่จังหวัด/อำเภอ/ตำบลไม่ครบ ต้องถูกตัดสินว่า "ใช้เป็นที่อยู่ไม่ได้"
  เพื่อให้ get_vatinfo_data ถอยไปใช้ที่อยู่จาก Excel (manual_result_strcuture)
- ผลที่ถอยไปใช้ Excel (source == excel) ต้องไม่ถูก cache ใต้เลขผู้เสียภาษี
  เพราะเป็นที่อยู่ของออเดอร์นั้นออเดอร์เดียว ถ้า cache ไว้จะรั่วไปออเดอร์ถัดไป
- ผล VAT ที่ครบ ต้องถูกใช้และถูก cache ตามเดิม
- ค่าที่เป็นข้อความว่าง ' ' นับเป็นว่าง

โมดูลนี้ไม่ import Tk หรือ Selenium
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from functions.lazada_data import (is_complete_tax_address, remember_tax_info,
                                   TAX_INFO_SOURCE_VAT, TAX_INFO_SOURCE_EXCEL)


def vat_result(**overrides):
    """ผล VAT lookup ที่ครบ ตามรูปแบบที่ normalize_vat_api_data คืนมา"""
    result = {
        'tax_num': '0835561000001',
        'branch': '(สำนักงานใหญ่)',
        'name': 'บริษัท ทดสอบ จำกัด',
        'address': '99 หมู่ 1 ตำบล/แขวง วิชิต เขต เมืองภูเก็ต จังหวัด ภูเก็ต 83000',
        'address_shortened': '99 หมู่ 1',
        'province': 'ภูเก็ต',
        'district': 'เมืองภูเก็ต',
        'sub_district': 'วิชิต',
        'postal_code': '83000',
        'source': TAX_INFO_SOURCE_VAT,
    }
    result.update(overrides)
    return result


class VatAddressUsableTest(unittest.TestCase):
    """ผล VAT ใช้เป็นที่อยู่ได้หรือไม่ (เงื่อนไขที่ get_vatinfo_data ใช้เลือก branch)"""

    def test_complete_vat_result_is_usable(self):
        self.assertTrue(is_complete_tax_address(vat_result()))

    def test_empty_district_is_not_usable(self):
        self.assertFalse(is_complete_tax_address(vat_result(district='')))

    def test_blank_string_district_counts_as_empty(self):
        self.assertFalse(is_complete_tax_address(vat_result(district='   ')))

    def test_blank_string_province_counts_as_empty(self):
        self.assertFalse(is_complete_tax_address(vat_result(province=' ')))

    def test_blank_string_sub_district_counts_as_empty(self):
        self.assertFalse(is_complete_tax_address(vat_result(sub_district='\t')))

    def test_vat_result_with_name_but_no_address_is_not_usable(self):
        """มีชื่อจดทะเบียนแต่ที่อยู่ว่าง ยังใช้เป็นที่อยู่ไม่ได้"""
        partial = vat_result(province='', district='', sub_district='')
        self.assertTrue(partial['name'])
        self.assertFalse(is_complete_tax_address(partial))

    def test_no_vat_data_is_not_usable(self):
        self.assertFalse(is_complete_tax_address({}))


class RememberTaxInfoTest(unittest.TestCase):
    """cache ใต้เลขผู้เสียภาษี: เก็บเฉพาะผลจาก vatinfo ที่ที่อยู่ครบ"""

    def setUp(self):
        self.cache = {}
        self.tax_num = '0835561000001'

    def test_complete_vat_result_is_cached(self):
        info = vat_result()
        self.assertTrue(remember_tax_info(self.cache, self.tax_num, info))
        self.assertEqual(self.cache[self.tax_num], info)

    def test_empty_district_is_not_cached(self):
        self.assertFalse(remember_tax_info(
            self.cache, self.tax_num, vat_result(district='')))
        self.assertEqual(self.cache, {})

    def test_blank_string_district_is_not_cached(self):
        self.assertFalse(remember_tax_info(
            self.cache, self.tax_num, vat_result(district='   ')))
        self.assertEqual(self.cache, {})

    def test_excel_fallback_is_not_cached_even_when_complete(self):
        """ที่อยู่จาก Excel ครบก็ห้าม cache เพราะเป็นของออเดอร์นั้นออเดอร์เดียว"""
        excel_info = vat_result(source=TAX_INFO_SOURCE_EXCEL)
        self.assertTrue(is_complete_tax_address(excel_info))
        self.assertFalse(remember_tax_info(self.cache, self.tax_num, excel_info))
        self.assertEqual(self.cache, {})

    def test_result_without_source_is_not_cached(self):
        info = vat_result()
        del info['source']
        self.assertFalse(remember_tax_info(self.cache, self.tax_num, info))
        self.assertEqual(self.cache, {})

    def test_empty_and_non_dict_are_not_cached(self):
        self.assertFalse(remember_tax_info(self.cache, self.tax_num, {}))
        self.assertFalse(remember_tax_info(self.cache, self.tax_num, None))
        self.assertEqual(self.cache, {})

    def test_cached_entry_is_reusable_by_tax_number(self):
        """ผล vatinfo ที่ครบ ออเดอร์ถัดไปที่เลขเดียวกันต้องหยิบใช้ได้"""
        info = vat_result()
        remember_tax_info(self.cache, self.tax_num, info)
        self.assertEqual(self.cache.get(self.tax_num)['sub_district'], 'วิชิต')


if __name__ == '__main__':
    unittest.main()
