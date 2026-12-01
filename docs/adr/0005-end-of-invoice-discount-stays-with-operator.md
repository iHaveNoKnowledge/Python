# ADR-0005: ส่วนลดท้ายบิลให้ผู้ใช้ตัดสิน บอทยังไม่ตรวจ

- สถานะ: Accepted (ชั่วคราว รอกฎ seller voucher)
- วันที่: 2026-12-01

## Context

บางออเดอร์มีส่วนลดท้ายบิล (Last Discount Amt, `nonSubsidize`) ทำให้ POS total ≠ target โดยชอบธรรม แต่:
- seller voucher ทั้งสองแบบ (ลดระดับสินค้าบนหน้า POS และลดท้ายบิล) มาจากคอลัมน์เดียวกันใน marketplace data จึงแยกประเภทไม่ได้
- ช่องส่วนลดท้ายบิลกรอกได้เฉพาะตอน `checklast = true` คือหลังเคลียร์หน้าและก่อนเพิ่ม payment type เท่านั้น (ดูศัพท์ checklast ใน GLOSSARY)

## Decision

- POS total = target ผ่าน
- POS total ≠ target หรือคำนวณไม่ได้ ให้ผู้ใช้ตัดสินเองผ่าน dialog ตามเดิม รวมถึงตัวเลือก "อยู่หน้านี้ต่อ"
- บอทยังไม่อ่านหรือตรวจช่อง Last Discount Amt

## Consequences

- ตัวเลือก "อยู่หน้านี้ต่อ" ไม่ได้รับการตรวจโดยบอท เป็นการตัดสินของผู้ใช้
- ถ้าจะให้บอทตรวจส่วนลดได้ ต้องมีกฎที่แยกชนิด seller voucher ได้ก่อน แล้วค่อยเขียน ADR ใหม่ที่แทน ADR นี้
- ข้อเท็จจริงของ SMCO สำหรับอนาคต: `checklast` ถูกตั้ง true ใน `clearScr`, หลัง `cancelPayment` และเมื่อไม่มีบรรทัดชำระเงินเหลือ; ตั้ง false เมื่อเพิ่ม payment type (`poscomponentV3.js`)
