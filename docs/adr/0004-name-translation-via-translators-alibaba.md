# ADR-0004: แปลชื่อลูกค้าด้วย translators (backend alibaba)

- สถานะ: Accepted (รอการตรวจนโยบายข้อมูลก่อนใช้งานจริง)
- วันที่: 2026-12-01

## Context

ชื่อลูกค้าบางรายเป็นภาษาต่างประเทศ ต้องแปลเป็นอังกฤษก่อนกรอกในหน้า SMCO ทางเลือกที่ทดสอบแล้ว:
- deep-translator: ถูก rate limit (`TooManyRequests`) ทุกคำขอ
- googletrans 3.0.0: พังที่ detect
- googletrans 4.0.2: คืนข้อความเดิมโดยไม่แปล
- translators (alibaba): แปลได้ ชื่อไทย "ประยุทธ์ มีสุข" → "Prayut Mee Suk" ใกล้การถอดเสียงมากกว่า Bing ("Prayut is happy")
- Google Cloud Translation API: เสถียรที่สุด แต่ต้องใช้ key และมีค่าใช้จ่าย

## Decision

ใช้ `translators` 6.0.4 backend `alibaba` ผ่าน `functions/name_translator.py` ชื่อที่ใช้ได้อยู่แล้ว (ไทย/อังกฤษ/ตัวเลข) ไม่แปล error หรือผลว่างจะคืนชื่อเดิม

## Consequences

- ชื่อลูกค้าจะถูกส่งไปยังบริการของ Alibaba ต้องตรวจนโยบายข้อมูลก่อนใช้งานจริง
- เป็น endpoint ฟรีที่ไม่เป็นทางการ อาจถูกบล็อกได้ ถ้าถูกบล็อกระบบจะคืนชื่อเดิมและต้องพิจารณาทางเลือกใหม่
- commit `e1247713` ยังไม่ได้ push (hook บล็อก) ดู issue #5
