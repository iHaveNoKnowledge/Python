"""ตัดสินว่าไฟล์ออเดอร์เป็นของ marketplace ไหน (SHOPEE / LAZADA)

ลำดับการตัดสิน:
1. ถ้ามีคอลัมน์ LAZADA_MARKER_COLUMN ที่มีค่า LAZADA แสดงว่าเป็นไฟล์ที่ตัวแปลง Lazada สร้างไว้แล้ว -> LAZADA
   (ไฟล์นี้ใช้ชื่อคอลัมน์แบบ Shopee เพื่อให้ระบบ Shopee อ่านได้ จึงตรวจจากชื่อคอลัมน์อย่างเดียวไม่ได้)
2. ไม่งั้นดูจากชื่อคอลัมน์: ชื่อที่มีคำว่า shopee หรือ lazada (ไม่สนตัวพิมพ์)
   ถ้ามีแค่ตัวเดียวใช้ตัวนั้น; ไม่มีหรือมีทั้งสองแบบ -> ValueError
"""
from typing import Iterable

LAZADA_MARKER_COLUMN = "marketplace"
LAZADA_MARKER_VALUE = "LAZADA"
_SEARCH_WORDS = ("shopee", "lazada")


def has_lazada_marker(columns: Iterable, values_by_column=None) -> bool:
    """คืน True ถ้ามีคอลัมน์ marker และ (ถ้าให้ค่ามา) มีแถวที่เป็น LAZADA"""
    cols = list(columns)
    if LAZADA_MARKER_COLUMN not in cols:
        return False
    if values_by_column is None:
        return True
    values = values_by_column(LAZADA_MARKER_COLUMN)
    return any(str(v).strip().upper() == LAZADA_MARKER_VALUE for v in values)


def detect_marketplace(df) -> str:
    """รับ DataFrame ของไฟล์ออเดอร์ คืน 'SHOPEE' หรือ 'LAZADA'"""
    columns = list(df.columns)
    if has_lazada_marker(columns, lambda c: df[c].tolist()):
        return LAZADA_MARKER_VALUE

    matches = [
        word for col in columns for word in _SEARCH_WORDS if word in str(col).lower()
    ]
    if matches and all(item == matches[0] for item in matches):
        return matches[0].upper()
    raise ValueError(
        "Error: Cannot varify the marketplace from this file, check the file you've imported")
