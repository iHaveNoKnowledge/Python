# AutoPage MKII: ภาพรวมโปรเจกต์

เอกสารนี้สำหรับคนที่ต้องเข้ามาอ่านหรือแก้โค้ดโปรเจกต์นี้ โดยไม่เคยทำงานกับมันมาก่อน อ่านจบแล้วควรรู้ว่าโปรแกรมทำอะไร แบ่งเป็นส่วนใด จุดไหนอันตราย และควรอ่านเอกสารอื่นต่อที่ไหน

> หมายเหตุ: `docs/legacy/README_autopage_MKII.md` เขียนถึงเวอร์ชัน 4.2.1 ซึ่งเก่าแล้ว เก็บไว้เพื่ออ้างอิง ให้ใช้เอกสารนี้เป็นจุดเริ่มต้นแทน

---

## 1. โปรแกรมนี้ทำอะไร

AutoPage MKII เป็นแอป Windows ที่มี GUI และบอท Selenium ช่วยพนักงานหน้าร้านคีย์ออเดอร์เข้าระบบ POS ชื่อ **SMCO** แบบกึ่งอัตโนมัติ (semi-auto) คือบอททำงานซ้ำ ๆ ให้ และหยุดรอคนในจุดที่ต้องตัดสินใจ

ขั้นตอนหลักคือ

1. อ่านออเดอร์จาก marketplace (Shopee, Lazada) จากไฟล์ Excel หรือ PDF
2. ทำความสะอาดชื่อและที่อยู่ลูกค้า แล้วเพิ่มหรือเลือกลูกค้าบน SMCO
3. หยิบสินค้าตาม SKU ลงตะกร้า ใส่ส่วนลดหรือคูปองตามกฎใน `cp_data.xlsx`
4. ตรวจยอด POS เทียบกับยอดเป้าหมาย (Target) ก่อนชำระเงิน ถ้าไม่ตรงให้คนตัดสินผ่าน dialog
5. ชำระเงินและออกบิล บันทึกผลลง log

---

## 2. เริ่มต้นใช้งาน

| สิ่งที่ต้องการ | คำสั่งหรือไฟล์ |
|---|---|
| รันแอปจริง | `python autopage_MKII_ver5.x.x.py` (ไฟล์พัฒนาปัจจุบัน) ส่วน build exe ใช้ entry `autopage_MKII_ver5.3.0LITE.py` |
| ติดตั้ง dependency | `requirements.txt` ที่ root ของ repo (ไม่มี lockfile ของโปรเจกต์นี้) |
| ตั้งค่า | ไฟล์ `.env` (ไม่อยู่ใน git) และ `autopage_config.py` |
| ทดสอบ | จาก root ของ repo: `python -m unittest discover -s projects/auto_page/autopageMKII/tests -p "test_*.py"` ใช้เวลามากกว่า 2 นาที |
| ตรวจ syntax หลังแก้ไฟล์ | `python -m py_compile <ไฟล์>` |
| build เป็น exe | `powershell -File to_exe_tools/build_exe.ps1` (PyInstaller) |

ข้อควรระวังเรื่องการรัน

- **อย่าเริ่มแอปจาก agent session** ตัวจริงจะต่อ Chrome production ที่พอร์ต **8989** และควบคุม SMCO จริง
- ทดสอบ e2e ใช้ mock SMCO ที่ `127.0.0.1:8765` และ Chrome ทดสอบที่พอร์ต **8990** ดู `.claude/skills/run-autopage-mkii/`
- เทสต์ที่ล้มอยู่ก่อนแล้วมี 2 เคส ได้แก่ `test_seller_voucher_pricing` และ `test_cp_date_auto_correction` ดูรายละเอียดใน [CHANGELOG](CHANGELOG.md)

---

## 3. โครงสร้างโค้ด

```
autopageMKII/
├── autopage_MKII_ver5.x.x.py       # ไฟล์พัฒนาปัจจุบัน (แก้ไฟล์นี้)
├── autopage_MKII_ver5.3.0LITE.py   # entry ที่ใช้ build exe ตามค่าเริ่มต้น
├── autopage_MKII_ver*.py (ที่เหลือ)  # สำเนาเวอร์ชันเก่า ไม่แก้ เว้นแต่มีคำสั่ง
├── autopage_config.py              # ค่า runtime ต่อ instance (อ่านจาก env)
├── functions/
│   ├── pos/                        # ทุกอย่างที่คุยกับหน้าจอ SMCO
│   │   ├── payment_handler.py      # หน้าชำระเงิน ตรวจยอด POS กับ Target
│   │   ├── pricing_engine.py       # คำนวณราคาและส่วนลด
│   │   ├── cp_data_loader.py       # โหลด cp_data.xlsx
│   │   ├── customer_test_handler.py
│   │   └── frontpage/smcoformhandler.py
│   ├── accel_mode.py               # โหมด Accel: คิว batch จาก workbook
│   ├── accel_viewer.py             # หน้าต่างดูผล Accel (อ่านอย่างเดียว)
│   ├── marketplace_detect.py       # ตัดสินว่าไฟล์เป็น SHOPEE หรือ LAZADA
│   ├── marketplace_scraper.py
│   ├── lazada_data.py
│   ├── customer_name.py            # ทำความสะอาดชื่อลูกค้า
│   ├── address_resolver.py         # ทำความสะอาดที่อยู่
│   ├── name_translator.py          # แปลชื่อ (translators, backend alibaba)
│   ├── browser_manager.py          # ต่อ Chrome ผ่าน Selenium
│   ├── cp_pattern_viewer.py        # หน้าดู CP pattern
│   ├── tracking_manager.py
│   ├── product_manager.py          # ค้นหาและตรวจสินค้า
│   ├── order_display_manager.py
│   ├── BaseUrlFinder/
│   └── utils/                      # crypto, helpers, report_manager
├── tests/                          # unittest ประมาณ 57 ไฟล์
├── tables/                         # workbook Accel (ข้อมูลจริง ระวังการแก้)
├── docs/plans/                     # แผนงานที่ยังไม่ทำ
├── deprecated_functions/           # โค้ดเก่าที่ยังไม่ลบ
└── to_exe_tools/                   # สคริปต์ build exe
```

ไฟล์ `autopage_MKII_ver*.py` หลายตัวเป็นสำเนาเวอร์ชันเก่า ให้แก้เฉพาะ `autopage_MKII_ver5.x.x.py` และโมดูลใน `functions/` เท่านั้น

---

## 4. แนวคิดที่ต้องรู้ก่อนแก้โค้ด

คำศัพท์เต็มอยู่ใน [GLOSSARY.md](../../../GLOSSARY.md) ที่ root ของ repo ส่วนนี้สรุปเฉพาะที่จำเป็น

- **Target (ยอดที่ต้องออกบิล)** คือ `final_price` ที่มาจาก marketplace เป็นค่าจริงที่สุด
- **POS total** คือยอดที่คำนวณจากราคาบรรทัดบนหน้า POS (ราคาต่อหน่วย × จำนวน) ใช้เป็นตัวตัดสินหลัก
- **ช่อง Change (`wrimagecard-lightGray`) ห้ามใช้ตัดสินว่าราคาตรง** เพราะ SMCO เขียนทับ Receive ตอน blur ทำให้ Change เป็น 0 เสมอ ดู [ADR-0001](../../../docs/adr/0001-price-check-from-pos-line-prices.md)
- **อ่านยอด POS ไม่ได้ ไม่ใช่ว่าตรง** ต้องให้คนตัดสิน ดู [ADR-0002](../../../docs/adr/0002-unknown-pos-total-goes-to-operator.md)
- **Missing CP** คือ SKU ที่ไม่มีราคาใน `cp_data.xlsx` ในโหมด auto ระบบจะหยุดออเดอร์นั้นและบันทึกไว้ ดู [ADR-0006](../../../docs/adr/0006-seller-voucher-allocation-and-missing-cp.md)
- **Seller voucher** เป็นส่วนลดระดับออเดอร์ ซึ่งอาจต้องจัดสรรให้แต่ละ SKU ก่อนเทียบราคา ดู ADR-0006
- **ราคาตั้งต้นต้องมาจาก price list ที่ active ณ เวลาออกบิล** ดู [ADR-0007](../../../docs/adr/0007-base-price-from-billing-time-price-list.md)
- **ส่วนลดท้ายบิลและ Last Discount** ยังให้คนตัดสิน บอทไม่แตะ ดู [ADR-0005](../../../docs/adr/0005-end-of-invoice-discount-stays-with-operator.md)

ทุกหน้าที่เป็นตัวเลขเงินหรือการบันทึกข้อมูลถาวรมีหลักเดียวกันคือ **ถ้าไม่แน่ใจ ให้หยุดและถามคน** ไม่เดาแทน

---

## 5. โหมดการทำงาน

**โหมดปกติ (Normal)** กรอกออเดอร์ทีละรายการจาก GUI

**โหมด Accel** ประมวลผลหลายออเดอร์ต่อเนื่อง
- อ่านไฟล์ใน `tables/` เป็นคิว
- ผลลัพธ์เขียนลงชีต `Processed_Logs` ในไฟล์เดิม
- ก่อนบันทึกต้องผ่านการเขียนแบบ atomic และเก็บสำเนา `.bak` ที่สมบูรณ์ไว้ ดู [ADR-0003](../../../docs/adr/0003-accel-bak-restore-policy.md)
- หน้า `accel_viewer.py` เปิดดูผลได้โดยไม่เขียนไฟล์ จึงปลอดภัยต่อการเปิดระหว่างบอททำงาน

**โหมด auto invoice (`is_auto_invoice_mode`)** ข้ามการตรวจ price mismatch จึงต้องระวังเป็นพิเศษ

### ลำดับการทำงานของ pipeline

นำเข้าไฟล์ marketplace (Excel) → ทำความสะอาดชื่อ ที่อยู่ และเบอร์ → ค้น SKU และคำนวณราคาด้วย `pricing_engine` → บอทกรอกลูกค้า ที่อยู่ ตะกร้า และการชำระเงินใน SMCO → ได้ใบกำกับภาษีเป็น PDF (base64) → พิมพ์เงียบผ่าน SumatraPDF หรือ Win32

### เรื่องที่ควรรู้เกี่ยวกับ thread และ semi-auto

- **Tk main thread ต้องว่าง** งานของบอทรันใน `threading.Thread` ที่ `MyApp` สร้าง การแตะ widget จาก worker ต้องกลับเข้า main loop ก่อน อาการ "driver not reachable" ส่วนใหญ่มาจาก Tk thread ที่ค้าง
- **บอทตั้งใจรอคน** เช่น รอยิงบาร์โค้ด SKU รอปรับราคาหรือคูปอง และรอกด F2 เพื่อจบ อย่าตัดการรอนี้ออกโดยไม่ตรวจ workflow ก่อน
- **ส่วนที่ระวังที่สุด** คือการแยกออเดอร์ออกจากกัน (`test_order_leak_guard.py`) รูปแบบและการ parse SKU กฎชื่อผู้เสียภาษี และการเรียก subprocess ของการพิมพ์ ดู `CHANGELOG.md` ส่วนที่ 2 ก่อนแก้

### การยืนยันตัวตน

รหัสเข้า SMCO เก็บใน Windows keyring ภายใต้ service `AutoSamaticMKII` ส่วน e2e driver ใช้ `AutoSamaticMKII-driver` เพื่อไม่ให้ไปลบ session ของ production

---

## 6. แนวปฏิบัติของโปรเจกต์

- ภาษาที่ใช้ในโค้ดและเอกสารคือภาษาไทย ทั้ง comment, log, changelog และข้อความบน UI
- อ่านและเขียนไฟล์เป็น UTF-8 เสมอ ห้ามบันทึกเป็น cp874
- ไฟล์ข้อมูลธุรกิจ เช่น `cp_data.xlsx`, `Addresscleaner_TambonData.xlsx` และ `tables/Accel_mode*.xlsx` **ห้ามเขียนทับระหว่างทดสอบ** ให้ใช้สำเนาหรือ fixture ใน `tests/mock_smco/`
- ข้อมูลลับอยู่ใน `.env` เช่น `TYPESAFE_API_KEY` ห้าม print หรือ commit
- การตัดสินใจเชิงออกแบบให้บันทึกเป็น ADR ใหม่ใน `docs/adr/`
- ก่อนแก้ logic ราคา ให้อ่าน ADR ที่เกี่ยวข้องก่อน
- รัน unittest ที่เกี่ยวข้องให้ผ่านก่อนรายงานว่าเสร็จ หากเทสต์แสดงภาษาไทยบน Windows ให้ตั้ง `PYTHONUTF8=1` มิฉะนั้น cp1252 จะ error ปลอม
- รายละเอียดหน้า SMCO ที่โค้ดไม่บอก เช่น `.text` ว่างสำหรับ element ที่ซ่อน, Receive ถูกเขียนทับตอน blur และ `checklast` ควบคุมช่อง Last Discount อยู่ใน [CLAUDE.md](CLAUDE.md) ส่วน "SMCO page gotchas"
- ประวัติการแก้ไขและงานค้างอยู่ใน [CHANGELOG.md](CHANGELOG.md)
- ก่อนเปลี่ยนโค้ดที่เกี่ยวกับการเงินหรือการคีย์ข้อมูลลง SMCO ให้ตรวจ [CLAUDE.md](CLAUDE.md) และ `AGENTS.md` ของโปรเจกต์ก่อน

---

## 7. ไปอ่านต่อที่ไหน

| อยากรู้เรื่อง | อ่านที่ |
|---|---|
| กฎการทำงานสำหรับ agent และการรันเทสต์ | [CLAUDE.md](CLAUDE.md) |
| ประวัติการแก้ไขและงานค้าง | [CHANGELOG.md](CHANGELOG.md) |
| คำศัพท์ | [GLOSSARY.md](../../../GLOSSARY.md) |
| เหตุผลของการออกแบบ | [docs/adr/](../../../docs/adr/) |
| แผนงานระยะยาว | [docs/plans/](docs/plans/) |
| คู่มือค้นหาที่อยู่ใน DB | [guides/find_SMCO_address_enum_from_DB.md](guides/find_SMCO_address_enum_from_DB.md) |

---

## 8. สิ่งที่ยังไม่ได้ยืนยันในเอกสารนี้

- เอกสารนี้อ่านจากไฟล์ README, CLAUDE.md, CHANGELOG, GLOSSARY, ADR, docstring ของโมดูลหลัก และชื่อไฟล์ใน tests ยังไม่ได้รันแอปหรือไล่ flow ทั้งหมดในโค้ด
- รายละเอียดการทำงานภายในของ `pos/payment_handler.py` และ `accel_mode.py` ควรอ่านจากโค้ดจริงก่อนแก้
- ไฟล์ `_tmp_*.py` และ `tempCodeRunnerFile.py` ในโฟลเดอร์นี้ดูจากชื่อแล้วเป็นไฟล์ชั่วคราว ยังไม่ได้ตรวจว่าไม่มีโค้ดไหนเรียกใช้
- ส่วน pipeline, thread และการยืนยันตัวตนในเอกสารนี้สรุปจาก CLAUDE.md ของโปรเจกต์ ยังไม่ได้ตรวจกับโค้ดทุกบรรทัด
