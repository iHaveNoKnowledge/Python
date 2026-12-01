"""
แปลชื่อลูกค้าที่ไม่ใช่ไทย/อังกฤษ/ตัวเลข เป็นภาษาอังกฤษ

ใช้ไลบรารี translators (backend 'alibaba') ซึ่งไม่ต้องใช้ API key
ทดสอบแล้วว่าถอดชื่อไทยได้ใกล้เคียงกว่า backend 'bing'
หมายเหตุ: เป็น endpoint ฟรีที่ไม่เป็นทางการ อาจถูกจำกัดอัตราหรือบล็อกได้
"""

import re

from loguru import logger

# ชื่อที่เป็นไทย/อังกฤษ/ตัวเลข/สัญลักษณ์ที่อนุญาต ใช้ตามเดิม ไม่แปล
_USABLE_NAME_PATTERN = re.compile(
    r'^[a-zA-Z0-9ก-๙\s\W_!@#$%^&*()\-_=+/[\]{}|;:\',<.>/?]+$')

TRANSLATOR_BACKEND = 'alibaba'


def _translate_with_alibaba(text: str) -> str:
    # import ภายในฟังก์ชัน เพื่อให้แอปเริ่มทำงานได้แม้ไม่มีไลบรารี
    import translators as ts
    return ts.translate_text(
        text, translator=TRANSLATOR_BACKEND, from_language='auto', to_language='en')


def translate_name(text: str, translate_fn=None) -> str:
    """คืนชื่อเดิมถ้าใช้ได้อยู่แล้ว มิฉะนั้นแปลเป็นอังกฤษ และคืนชื่อเดิมเมื่อแปลไม่ได้

    translate_fn: ฟังก์ชันแปลที่ฉีดเข้ามาได้ (ใช้ในเทสต์); ค่าเริ่มต้นคือ backend alibaba
    """
    if re.match(_USABLE_NAME_PATTERN, text):
        return text
    fn = translate_fn or _translate_with_alibaba
    try:
        translated = (fn(text) or '').strip()
    except Exception as e:
        logger.warning(f"แปลชื่อไม่สำเร็จ ใช้ชื่อเดิมแทน: {e}")
        return text
    if not translated:
        logger.warning("ผลการแปลชื่อว่างเปล่า ใช้ชื่อเดิมแทน")
        return text
    logger.info(f"แปลชื่อแล้ว: {translated}")
    return translated
