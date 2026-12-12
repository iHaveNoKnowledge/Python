"""
ตัวแปลงค่าของข้อมูล Lazada ก่อนนำไปใช้ในระบบ

- normalize_postcode: แปลงรหัสไปรษณีย์เป็นข้อความธรรมดา
  pandas อ่านคอลัมน์ตัวเลขที่มีช่องว่างเป็น float แล้ว astype(str) จะได้ '10330.0'
  ซึ่งไม่ตรงกับตัวเลือกใน dropdown ของ SMCO

หมายเหตุ: โมดูลนี้ไม่ import Tk หรือ pandas เพื่อให้ทดสอบได้ตรงๆ
"""

import math
import re

# * ที่มาของ tax_info: มาจาก vatinfo หรือถอยไปใช้ที่อยู่จาก Excel ของออเดอร์นั้น
TAX_INFO_SOURCE_VAT = 'vatinfo'
TAX_INFO_SOURCE_EXCEL = 'excel'


def normalize_postcode(value) -> str:
    """คืนรหัสไปรษณีย์เป็นข้อความ เช่น 10330.0 -> '10330'

    ค่าว่าง (None, NaN, ช่องว่าง) คืน ''
    """
    if value is None:
        return ""
    if isinstance(value, float):
        if math.isnan(value):
            return ""
        if value.is_integer():
            return str(int(value))
        return str(value)
    if isinstance(value, int):
        return str(value)
    text = str(value).strip()
    if re.fullmatch(r'\d+\.0+', text):
        return text.split('.')[0]
    return text


def is_blank_search_value(value) -> bool:
    """ค่าที่จะใช้เลือกใน dropdown ว่างหรือไม่ (None หรือมีแต่ช่องว่าง)"""
    return not str(value or '').strip()


def is_complete_tax_address(tax_info) -> bool:
    """ผลจาก VAT lookup ครบจังหวัด/อำเภอ/ตำบลหรือไม่

    ไม่ครบ = ตั้ง dropdown ที่อยู่ไม่ได้ จึงใช้ตัดสินทั้งว่าจะใช้ที่อยู่นี้หรือไม่ และจะ cache หรือไม่
    """
    if not isinstance(tax_info, dict):
        return False
    return all(str(tax_info.get(k, '') or '').strip()
               for k in ('province', 'district', 'sub_district'))


def remember_tax_info(cache: dict, tax_num, tax_info) -> bool:
    """เก็บผล tax lookup ลง cache เฉพาะผลที่มาจาก vatinfo และมีจังหวัด/อำเภอ/ตำบลครบ

    ผลที่ถอยไปใช้ที่อยู่จาก Excel (source == TAX_INFO_SOURCE_EXCEL) เป็นของออเดอร์นั้นออเดอร์เดียว
    ถ้า cache ไว้ใต้เลขผู้เสียภาษี ออเดอร์ถัดไปที่เลขเดียวกันจะได้ที่อยู่ของออเดอร์ก่อนหน้า

    คืน True ถ้าเก็บลง cache, False ถ้าไม่เก็บ
    """
    if not isinstance(tax_info, dict):
        return False
    if tax_info.get('source') != TAX_INFO_SOURCE_VAT:
        return False
    if not is_complete_tax_address(tax_info):
        return False
    cache[tax_num] = tax_info
    return True
