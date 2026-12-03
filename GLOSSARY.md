# GLOSSARY — AutoPage MKII (SMCO POS bot)

คำศัพท์ที่ใช้ในโปรเจกต์ `projects/auto_page/autopageMKII/` ใช้คำตามนี้ในชื่อ issue, test และการอภิปราย

## ราคาและยอดเงิน

- **Target (ยอดที่ต้องออกบิล)** — ยอดที่ลูกค้าต้องจ่ายตามข้อมูลจาก marketplace ถือเป็น source of truth ค่านี้คือ `final_price` ที่ส่งเข้า `check_and_prompt_price_mismatch`
- **POS total (ยอด POS)** — ยอดรวมที่คำนวณจากราคาบรรทัดสินค้าบนหน้า POS หน้าแรก (ราคาต่อหน่วยจริง × จำนวน) คำนวณโดย `verify_item_price` และ `pos_total_from_price_rows` นี่คือตัวตัดสินหลัก
- **Total Amt** — ช่องแสดง POS total บนหน้าชำระเงินของ SMCO
- **Receive Amt (ช่องรับเงิน)** — ช่องที่บอทกรอก target ลงไป (`ripCash00` / `payment.paymentAmt`) SMCO จะเขียนทับค่านี้ตอน blur
- **Change (เงินทอน)** — กล่อง `wrimagecard-lightGray` คำนวณเป็น Receive − Total ไม่ใช่หลักฐานว่าราคาตรง เพราะเมื่อ Receive ถูกเขียนทับ Change จะเป็น 0 เสมอ ดู ADR-0001
- **calPayment** — ฟังก์ชัน SMCO ที่รันตอน blur ของช่องชำระเงิน และเป็นต้นเหตุของการเขียนทับ Receive
- **Price mismatch (ราคาไม่ตรง)** — POS total ≠ target ผู้ใช้ต้องตัดสินใจผ่าน dialog
- **SKU mismatch (สินค้าไม่ตรง)** — จำนวนสินค้าหรือค่าขนส่งบน POS ไม่ตรงกับ order (`verify_item_qty`)
- **POS total unknown (ยอด POS คำนวณไม่ได้)** — อ่านราคาบรรทัดไม่ได้ ถือว่าไม่รู้ยอด ไม่ใช่ว่าตรง ต้องให้ผู้ใช้ตัดสิน
- **Last Discount Amt (ส่วนลดท้ายบิล, `nonSubsidize`)** — ช่องส่วนลดบน SMCO ที่บอทไม่เคยกรอก ปัจจุบันไม่ได้ใช้กับ seller voucher
- **checklast (`searchDate.checklast`)** — สถานะที่เปิด/ล็อกช่อง Last Discount ตั้งเป็น true เมื่อเคลียร์หน้าหรือไม่มีบรรทัดชำระเงิน และเป็น false เมื่อเพิ่ม payment type
- **Seller voucher (`โค้ดส่วนลดชำระโดยผู้ขาย`)** — ยอดส่วนลดจากผู้ขายต่อ**ออเดอร์** ค่าอาจถูกเขียนซ้ำในทุกแถวของออเดอร์เดียวกัน ดู ADR-0006
- **S.V.Notice** — checkbox บนแถบด้านบนของแอป เมื่อเปิดจะแสดง popup แจ้งยอด seller voucher ตอนค้นหาออเดอร์
- **Expected (ราคาคาดหวัง)** — ราคาต่อชิ้นที่ควรได้หลังหัก seller voucher ที่จัดสรรให้ SKU แล้ว คำนวณใน `OrderFinancials.recalculate` ใช้จับคู่ CP และตรวจราคาบน POS
- **Unallocated voucher (voucher ที่ยังไม่ได้จัดสรร)** — voucher ระดับออเดอร์ของออเดอร์หลาย SKU ที่ไม่รู้ว่าเป็นของ SKU ไหน ยังไม่หักเข้า SKU ใด แต่หักที่ยอดออกบิล ดู ADR-0006
- **CP ที่หาไม่เจอ (missing CP)** — ไม่มี CP ใน `cp_data.xlsx` ที่ตรงกับราคาคาดหวัง ในโหมด auto ระบบหยุดออเดอร์และบันทึก pattern ให้ production ตามมาทำ ดู ADR-0006

## หน้าจอและการทำงาน

- **Page 1 (หน้าแรก / หน้า POS)** — หน้าที่เพิ่มสินค้าและราคาบรรทัด
- **Payment page (หน้าชำระเงิน / หน้าสุดท้าย)** — หน้าที่กรอก Receive และกด submit invoice แถวสินค้าบนหน้านี้มักถูกซ่อน (`ng-hide`) ดังนั้น `.text` อ่านได้ค่าว่าง ต้องใช้ `textContent`
- **Semi-auto** — บอทหยุดรอผู้ใช้ เช่น สแกน SKU หรือปรับราคา ไม่ควรตัดการรอนี้ออกโดยไม่ตรวจ workflow ใน README
- **Auto invoice mode (`is_auto_invoice_mode`)** — โหมดที่ข้ามการตรวจ price mismatch

## ไฟล์และโหมดการทำงาน

- **Accel mode** — โหมดประมวลผลออเดอร์ทีละแถวจาก workbook ใน `tables/`
- **Processed_Logs** — ชีตผลการประมวลผลใน Accel workbook
- **`.bak`** — สำเนาเวอร์ชันสุดท้ายที่สมบูรณ์ของไฟล์ Accel ก่อนการบันทึก
- **CP data (`cp_data.xlsx`)** — ข้อมูลราคา/โปรโมชันที่ใช้ตรวจ SKU เป็นข้อมูลธุรกิจที่ห้ามเขียนทับระหว่างทดสอบ

## สภาพแวดล้อม

- **Production Chrome (พอร์ต 8989)** — Chrome ที่บอทจริงใช้งานกับ POS จริง ไม่เริ่มหรือควบคุมจาก agent session
- **Test Chrome (พอร์ต 8990)** — Chrome สำหรับ e2e ตาม skill `run-autopage-mkii`
- **Mock SMCO (127.0.0.1:8765)** — เซิร์ฟเวอร์จำลอง SMCO สำหรับ e2e
