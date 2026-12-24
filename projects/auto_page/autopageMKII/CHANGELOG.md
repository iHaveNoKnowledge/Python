
# 📋 AutoPage MKII - Project Changelog & Dev Notes

> **คู่มือการบันทึก**:
>
> - 📌 **ปัญหาที่เจอใหม่ / ฟีเจอร์ที่ต้องทำ**: เพิ่มในส่วน [1. งานที่ต้องทำและปัญหาที่รอแก้](#-1-งานที่ต้องทำและปัญหาที่รอแก้-active-backlog--issues)
> - 💡 **เกร็ดความรู้ / ข้อจำกัดระบบ**: บันทึกในส่วน [2. ข้อควรระวังและ Reference ประจำระบบ](#-2-ข้อควรระวังและ-reference-ประจำระบบ-developer-notes)
> - ✅ **เมื่อแก้เสร็จแล้ว**: ติ๊ก `[x]` และย้ายประวัติลงในส่วน [3. ประวัติการแก้ไขแต่ละเวอร์ชัน](#-3-ประวัติการแก้ไขแต่ละเวอร์ชัน-changelog)

---

## 📌 1. งานที่ต้องทำและปัญหาที่รอแก้ (Active Backlog & Issues)

### 🐛 บัค & การปรับปรุงที่กำลังติดตาม (In Progress / Issues)

- [ ] **[cp_data: เคลียร์โน้ตบอทปนใน `suggested_remark` 49 แถว]**:
  - หลังแก้ logic propagation เสร็จแล้ว (ดู changelog 2026-11-13) — ไฟล์มี 55 แถวที่มี "ยิงต่ำกว่า … (auto-suggest)" โดยเป็นของจริงแค่ 6 แถว (เลขในโน้ตตรงกับ oc) อีก 49 แถวถูก propagation ใส่ รอ confirm ก่อนตัดเฉพาะส่วนโน้ตออก
- [ ] **[Tests: 2 เคสล้ม + 1 loader error (pre-existing)]**:
  - `test_seller_voucher_pricing` (2 เคส), `test_cp_date_auto_correction` (loader error) — ล้มอยู่ก่อนแล้ว (ยืนยันซ้ำแล้วด้วย stash โค้ดแล้วรัน) ไม่เกี่ยวกับการแก้รอบนี้ (เคส `test_realtime_ambiguity_and_remark` ที่เคยล้ม แก้แล้วใน changelog 2026-11-13)
- [X] **[Payment: สูตร pos_price ของ Price Mismatch ขัดกันในไฟล์เดียว]**:
  - **ความหมายที่ยืนยันแล้ว** (ดูภาพหน้า SMCO): Total Amt = ยอด POS หน้าแรกหลังปรับราคายิง, Receive Amt = ยอดเป้าหมายที่ต้องออกบิลจาก marketplace, Change (`wrimagecard-lightGray`) = Receive − Total = เป้าหมาย − POS
  - **สูตรที่ถูก**: `pos_price = target − balance` (เป็น POS total)
  - **แก้**: `functions/pos/payment_handler.py` บรรทัดของ Verify (`~557`) จากเดิม `final_price + bal_val` เป็น `final_price − bal_val` ให้ตรงกับ pop-up path; อัปเดตค่าคาดหวังใน `tests/test_final_page_validator.py` (3 เคส) ให้ตรงกับความหมายนี้
  - **หมายเหตุ**: commit `b862907f` เคยเปลี่ยนสูตร pop-up เป็น `target + balance` ซึ่งผิด ถูก revert แล้ว
  - **ดึงสูตรเป็น helper**: `POSPaymentHandler.pos_total_from_change(target, change)` ใช้ทั้งสองเส้นทาง
  - **อ่าน Change ไม่ได้**: ไม่ตั้ง balance เป็น 0 แล้วถือว่าตรงอีกต่อไป แต่แสดง warning (พร้อมรายการ SKU ที่ไม่ตรง ถ้ามี) และคืน False ให้ผู้ใช้ตรวจเอง
  - **ตัดสินจากยอด POS ที่คำนวณได้ (ไม่ใช่ Change)**: `ProductManager.verify_item_price` เพิ่ม `qty` ต่อแถว แล้ว `POSPaymentHandler.pos_total_from_price_rows` รวม (ราคาต่อหน่วยจริง x จำนวน) ทุกแถว; ยอดรวมต่างจากเป้าหมาย = เตือน; Change ที่ไม่ตรงกับ (เป้าหมาย - ยอด POS) = เตือนเป็นตัวตรวจซ้ำ
  - ถ้าคำนวณยอด POS ไม่ได้: ไม่ถือว่าตรง; ถ้ามี SKU ไม่ตรงให้เปิด pop-up เดิม (ไม่แสดงยอด POS), ถ้าไม่มีให้แจ้งเตือนทั่วไป
  - **ยังไม่ได้ทดสอบบนหน้า SMCO จริง**: การจับคู่แถวราคา/จำนวนและค่าขนส่ง SV0-000101 ต้องยืนยันบนหน้าจอ
  - **เทสต์**: `test_final_page_validator` 24/24 OK รวมตัวอย่างจริง และกรณีใหม่ของการตัดสินจากยอด POS (เป้าหมาย 10740, Change -50 → POS 10790) ทั้ง helper และ pop-up path
  - ล้มอยู่ก่อนงาน accel viewer (ทดสอบซ้ำบน commit `22cec4fc` แล้ว) — ยังไม่แก้ เพราะเป็นตัวเลขเงิน ต้องยืนยันว่า `_get_remaining_balance` (ค่าใน `wrimagecard-lightGray`) เป็นยอด "ยังต้องชำระ" หรือ "ยอดเกิน" ก่อน
- [X] **[CP Pattern Viewer: พิมพ์ค้นหาค้างบางจังหวะ — debounce/throttle]**:
  - **สาเหตุ**: `_make_search_bar` bind `<KeyRelease>` → `on_change()` (populate) ทุกตัวอักษร บน main thread เดียวกับ input → rebuild widget ทั้งแผงชนกับการพิมพ์
  - **แก้** (`functions/cp_pattern_viewer.py`):
    - `_make_search_bar`: debounce ~150ms ด้วย `entry.after(150, fire)` + `after_cancel` ของ pending id บนทุก keystroke; bind `<<Paste>>`/`<<Cut>>`/`<Return>` (Enter = flush ทันที)
    - เก็บ pending id ใน `entry._debounce_after_id`; เพิ่ม `_cancel_pending_debounce(entry)` helper เรียกที่ต้น `populate()` ทุกหน้า (SKU list / price list / pattern detail) เพื่อไม่ให้ render ซ้ำเมื่อ sort/refresh
  - **เทสต์**: `test_cp_pattern_viewer_sort_search` 21/21 OK; `py_compile` OK

### 🚀 ฟีเจอร์ในอนาคต (Planned Features)

- [ ] **[Auto Export Data]** ระบบดึง Exported Data จาก Marketplace อัตโนมัติด้วย Automation Workflow`CP Pattern Viewer: พิมพ์ค้นหาค้างบางจังหวะ — input กับ filter ยังแย่งกัน`

---

## 💡 2. ข้อควรระวังและ Reference ประจำระบบ (Developer Notes)

### 🏢 ข้อมูลระบบภาษี & ลูกค้า (Tax & Customer Rules)

1. **การค้นหาข้อมูลนิติบุคคล**:
   - ค้นหาผ่าน DataForThai: `https://www.dataforthai.com/business/search/{เลข13หลัก}`
2. **SMCO Interface กับใบกำกับภาษี**:
   - หน้าเว็บแสดงผลด้วยภาษาไทย แต่ตอน Search หาในระบบต้องใช้ชื่อภาษาอังกฤษ
   - ลูกค้าที่ขอสำนักงานใหญ่ อาจมีคำว่า `สนญ.` หรือ `(00000)` อยู่ในชื่อ ต้องผ่าน `tax_name_formatter()`
3. **การแก้ไขที่อยู่ (Re-address)**:
   - หลัง Edit ที่อยู่ลูกค้าในระบบ SMCO แล้ว ไม่จำเป็นต้องโหลดลูกค้าใหม่ ระบบจะดึงที่อยู่ล่าสุดมาลงบิลจริง

### 🖨️ ระบบการพิมพ์ & Background Worker (Printing & Subprocess)

1. **SumatraPDF Silence Print**:
   - ต้องใช้ `subprocess.Popen` (Non-blocking) ห้ามใช้ `subprocess.run` แบบ Synchronous เพื่อป้องกัน Tkinter GUI ค้าง (Not Responding)
   - ใช้ Flag `-silent` เพื่อป้องกันหน้าต่าง Popup แจ้งเตือนของ SumatraPDF

### 🛡️ ความปลอดภัยของ State ข้อมูลคำสั่งซื้อ (Order State Isolation & Leak Prevention)

1. **การรีเซ็ต State เมื่อเริ่มค้นหาออเดอร์ใหม่**:
   - ฟังก์ชัน `reset_all_display()` ต้องเคลียร์ `self.items = []`, `self.nondistortedData = {}`, `self.tracking_from_data = []` และ `self.financials.items = []` เสมอ ห้ามให้มีข้อมูลของออเดอร์ก่อนหน้าหลงเหลือ
2. **กรณีค้นหาออเดอร์ไม่พบในไฟล์นำเข้า (Export File Not Found)**:
   - ต้องล้าง `self.items = []`, หยุดการทำงานของ `operation_thread` ทันที และโยน `ValueError` เพื่อบันทึกลง `Failed_Orders` **ห้ามปล่อยให้ Thread หลุดไปเข้าขั้นตอนเปิดบิลเด็ดขาด**
3. **Safeguard หน้าประตูก่อนเปิดบิล (`operation_task_thread`)**:
   - ก่อนสั่ง `operation_start()` ต้องตรวจสอบเสมอว่า `self.app.items` ต้องไม่เป็นค่าว่างเปล่า หากว่างเปล่าต้องยกเลิกออเดอร์ทันที ห้ามแตะต้องหน้า POS
4. **การทดสอบความปลอดภัย (Regression Testing & Logic Integrity)**:
   - ทุกครั้งที่มีการแก้ไข/ปรับปรุงฟังก์ชันใดๆ (เช่น Pricing Engine, Payment, Customer, Order Guard) จะต้องรัน Test Suites ที่เกี่ยวข้องใน `tests/` เสมอ เช่น:
     - `python -m unittest tests/test_seller_voucher_pricing.py` (ตรวจสอบการหัก Seller Voucher และค้นหา CP ที่ตรงกับราคาลด)
     - `python -m unittest tests/test_sonic_blow_cp_selector.py` (ตรวจสอบความถูกต้องของ Sonic Blow CP Selector และ XPath)
     - `pytest tests/test_order_leak_guard.py` (ตรวจสอบความปลอดภัยของ Order State Isolation)
     - `python -m unittest tests/test_final_page_validator.py` (ตรวจสอบความถูกต้องของหน้าชำระเงินสุดท้าย)
   - เพื่อป้องกันไม่ให้ logic เดิมหลุด ถดถอย หรือกระทบ flow อื่นเด็ดขาด
5. **การจัดการ Seller Voucher กับ Campaign Coupon (CP) & Final Payment**:
   - ปัจจุบันส่วนลดจากผู้ขาย (`โค้ดส่วนลดชำระโดยผู้ขาย` / `ส่วนลดจากร้านค้า`) ถูกนำมาผูกเป็น Campaign Coupon (CP) บน SMCO POS
   - ใน `OrderFinancials.recalculate()` จะคำนวณ `item_expected_prices` โดยหัก Seller Voucher ออกจากราคา SKU เป้าหมาย ทำให้กระบวนการจับคู่ CP ใน `cp_data.xlsx` และตรวจเช็คราคาบน POS ตะกร้าสินค้าตรงกับราคาที่ได้รับส่วนลดจริง
   - ยอดเงินหน้าสุดท้าย (`#ripCash00` ใน `POSPaymentHandler`) คิดจาก `final_price = sum_price - seller_voucher` ซึ่งตัดยอดพอดีกับยอดรวมตะกร้าบน POS (Grand Total) ทำให้ยอดคงเหลือ (`wrimagecard-lightGray`) เท่ากับ `0.00` บาทอย่างสมบูรณ์

### 🏷️ รูปแบบ SKU & การ parse (SKU Format & Parsing)

1. **รูปแบบ**: `PREFIX-CODE` — prefix ตัวอักษร ≥2 ตัว (ตามด้วย alnum ได้) + `-` + ตัวเลข **ไม่เกิน 6 หลัก** (เกิน = กรอกผิด ไม่ตัดให้)
2. **สองฟังก์ชัน อย่าสลับ**:
   - `correct_sku_pattern()` → คืน `list` (ใช้กับ caller เดิมทั้งหมด)
   - `parse_sku_pattern()` → คืน `(valid, bad)` (ใช้เฉพาะ flow ตรวจ/แก้ SKU)
   - ห้ามเปลี่ยน signature ของ `correct_sku_pattern` เป็น tuple — `pricing_engine.py` ใช้ `any(variant in div_text ...)` จะพังทันที (`'in <string>' requires string as left operand, not list`)
3. **การแก้ SKU เป็น in-memory**: `_replace_sku_token()` แก้ `self.data_frame` ไม่ได้เขียนไฟล์ xlsx

---

## 📦 3. ประวัติการแก้ไขแต่ละเวอร์ชัน (Changelog)

### [ver5.x.x] - 2026-12-24 (Seller Voucher ใน auto inv: กดคูปองทั้งชุดตาม cp_name ครั้งเดียว ไม่ปลด top-up แล้วกดกลับ)

- [X] **[ขั้น Seller Voucher ปลด top-up ที่อยู่ในสูตร cp_data แล้วต้องกดกลับในขั้นถัดไป]**:
  - **สาเหตุ**: `find_and_apply_seller_voucher_on_smco` ส่งเฉพาะรหัส SV ให้ `cp_sonic_blow_process` ซึ่งปลดทุกคูปองที่ไม่อยู่ในรายการ top-up ที่ POS ติดมาให้จึงถูกปลด แล้ว Phase 2 ต้องกดกลับ
  - **แก้** (`functions/pos/pricing_engine.py`): ถ้า cp_data มีแถวที่ใช้ได้แถวเดียวและแถวนั้นมีรหัส SV ให้กดทั้งชุดตาม `cp_name` ในครั้งเดียว ถ้ามีหลายแถวยังกดเฉพาะ SV แล้วให้ Phase 2 ตัดสินตามเดิม
  - **พฤติกรรมที่ต่างจากเดิม**: แถวที่สูตรใน `cp_name` คำนวณแล้วไม่เท่า `sale_price` ของแถวเอง แต่กด SV ตัวเดียวแล้วราคาตรงพอดี เดิมผ่าน ตอนนี้หยุดออเดอร์ที่การตรวจราคารอบ 2 ให้คนตรวจ
  - **ไม่ได้เปลี่ยน**: ออเดอร์ที่ไม่มี SV และเงื่อนไข auto inv ที่รับ SV เฉพาะ 1 SKU จำนวน 1 ชิ้น
  - **เทสต์**: เพิ่ม `tests/test_seller_voucher_keeps_topup.py` (7 เคส) และแก้ค่าที่คาดหวัง 1 จุดใน `tests/test_seller_voucher_pricing.py` ให้เป็นการกดทั้งชุด
  - **เทียบโค้ดเดิมกับใหม่ (POS จำลอง)**: 10,350 กรณี ผลเหมือนกัน 10,296 ต่าง 54 ไม่มีกรณีที่กดมากขึ้น
  - **jev gate**: 0.36 ก่อนแนบหลักฐาน และ 0.53 หลังแนบ ต่ำกว่าเกณฑ์ 0.80 จึงหยุดรายงานก่อน แล้วผู้ใช้อนุมัติให้ใส่
  - **ยังไม่ได้ทดสอบบน SMCO จริง**

### [ver5.x.x] - 2026-12-17 (เทสต์กันปุ่มเขียวถูก JS click กลับมา)

- [X] **[Guard: ห้าม JS click ที่ปุ่มเขียวหน้าท้าย]**:
  - **เหตุผล**: ปุ่มเขียวต้อง verify หน้าท้ายก่อน (Change = 0) ถ้ามีคนเพิ่ม JS click กลับมาอาจกดปุ่มทั้งที่หน้ายังไม่พร้อม (ดูรายการ 2026-12-15)
  - **เทสต์**: `tests/test_green_button_no_js_click.py` สแกนซอร์สแบบ AST ใน `payment_handler.py` และ `autopage_MKII_ver5.x.x.py`
    - `_click_green_button_verified` ต้องไม่มี `execute_script` ที่ click
    - JS click ต้องไม่มี element ของ btnPayment / wrimagecard-green / `btn_payment` เป็นเป้าหมาย (ปุ่ม swal2 OK และ `.swal2-overlay` ยังใช้ได้)
  - **ตรวจแล้ว**: ผ่านทั้ง 3 โมดูลที่เกี่ยวข้อง (36 เคส) และ fail เมื่อจำลองการใส่ JS click กลับเข้าไปใน `payment_handler.py`
  - **ไม่ได้เปลี่ยน**: โค้ดกดปุ่มใน flow ราคา/ลูกค้า (`okChagePriceProduct`, `saveCustomerBtn`) ยังใช้ JS click ตามเดิม
- [X] **[ปิด SweetAlert popup error หลังกดปุ่มเขียว: กดปุ่มยืนยันที่มองเห็นก่อน overlay]**:
  - **สาเหตุ**: ทาง `POSPaymentHandler.final_popup_handler` (ทางที่ทำงานจริง) ในกรณี popup ที่ไม่มีเลขบิลหา `swal2-confirm` ถ้าไม่เจอจะ error แล้วกดปุ่มเขียวซ้ำทันที โดยไม่ปิด popup ทำให้ popup ที่ไม่มีปุ่ม OK ค้างอยู่
  - **แก้**: เพิ่ม `POSPaymentHandler.dismiss_swal_popup()` ถ้ามี `swal2-confirm` ที่มองเห็นให้กดปุ่มนั้น ไม่มีค่อยกด overlay (ยัง JS click ได้เพราะเป็นปุ่มของ popup ไม่ใช่ปุ่มเขียว) และเรียกใช้ในกรณี popup ที่ไม่มีเลขบิล
  - **หมายเหตุ**: `_legacy_final_popup_after_green_btn_handler` ใน `autopage_MKII_ver5.x.x.py` ไม่มีที่เรียก จึงไม่ได้แก้ตรงนั้น
  - **เทสต์**: `TestDismissSwalPopup` (4 เคส) และ `TestLivePopupHandlerUsesDismissHelper` ใน `tests/test_green_button_no_js_click.py`

- [X] **[ไฟล์ Lazada ที่แปลงแล้วถูกตัดสินเป็น SHOPEE]**:
  - **สาเหตุ**: `define_marketplace` ดูแค่ชื่อคอลัมน์ว่ามีคำว่า shopee/lazada หรือไม่ ตัวแปลง Lazada ใช้ชื่อคอลัมน์แบบ Shopee (`ส่วนลดจาก Shopee`) เพื่อให้ pipeline Shopee อ่านได้ จึงตัดสินเป็น SHOPEE
  - **แก้**: ตัวแปลงใส่คอลัมน์ marker `marketplace = LAZADA` ในไฟล์ผลลัพธ์ และ `functions/marketplace_detect.py` เช็ค marker ก่อน ถ้าไม่มีจึงใช้ชื่อคอลัมน์แบบเดิม
  - **ไฟล์ที่แปลงแล้ว**: `group_by_order` ตรวจ marker แล้วอ่านไฟล์ตรง ไม่แปลงซ้ำ (ไม่งั้น group_by_order จะหาคอลัมน์แบบ Lazada ไม่เจอ) และตั้ง `lazada_output_path` เป็นไฟล์นั้น
  - **ไฟล์ Shopee เดิม**: ไม่มี marker จึงยังได้ SHOPEE เหมือนเดิม
  - **เทสต์**: `tests/test_marketplace_detect.py` (10 เคส) และชุด Lazada/address/customer name ผ่านทั้งหมด (60 เคส, skip 1)
  - **ยังไม่ได้ทดสอบ**: ไม่มีไฟล์ Lazada ตัวอย่างใน repo และยังไม่ได้เปิด GUI จริงกับไฟล์ที่แปลงแล้ว

### [ver5.x.x] - 2026-12-15 (ปุ่มเขียวต้อง verify หน้าท้ายก่อนทุกครั้ง และกดด้วย Selenium เท่านั้น บันทึกยอดก่อนกด)
- **อาการ**: หน้าท้ายกดปุ่มเขียวได้ทั้งที่ Change ติด − เพราะ Amount ต่ำกว่า POS total
- **สาเหตุที่พบจากการอ่านโค้ด (ยังไม่ยืนยันจาก log ของเคสนั้น)**: ทางกดซ้ำใน `autopage_MKII_ver5.x.x.py` (Safety Net และกดซ้ำหลังปิด popup) กดปุ่มเขียวโดยไม่ verify และมี JS click fallback
- **แก้**: เพิ่ม `POSPaymentHandler._click_green_button_verified` เป็นทางเดียวในการกดปุ่มเขียว ทำงานดังนี้ verify หน้าท้ายก่อน (PO, ชื่อ, Amount = เป้า, Change = 0, ปุ่มพร้อม) ถ้าไม่ผ่านจะไม่กด และกดด้วย Selenium `.click()` เท่านั้น ไม่มี JS click fallback
- **ทางที่เปลี่ยน**: ขั้นกดหลักหลัง verify, กดซ้ำหลัง popup ที่ไม่มีเลขบิล (ทั้งโหมด strict และค่าเดิม), `_verified_green_retry`, Safety Net และกดซ้ำหลังปิด popup ใน main loop
- **บันทึกก่อนกด** (loguru): `[ยอดก่อนกดปุ่มเขียว]` มี Order, PO, ชื่อลูกค้า, Tracking, Amount (ripCash00), Receive (เป้า), ยอด POS (รวมจาก SKU), Change และผลรวม verify
- **ไม่ได้เปลี่ยน**: การกด JS ของปุ่มอื่น (ช่องทางชำระ LAZ/Shopee, cnRefFlag, swal confirm, radio เต็มรูปแบบ, ปุ่มย้อนกลับ)
- **กฎ Lazada (ยืนยันโดยผู้ใช้)**: Lazada ไม่ใช้ค่าขนส่ง `final_price = sum_price - seller_voucher` ถูกต้องแล้ว ไม่ต้องรวม `cus_ship_cost` (ต่างจาก Shopee)
- **เทสต์**: `tests/test_green_button_verified_click.py` (4 เคส) และ `tests/test_final_page_validator.py` (เคส default mode เปลี่ยนเป็นยืนยันว่าไม่กดโดยไม่ verify)
- **ยังไม่ได้ทดสอบบน SMCO จริง**

### [ver5.x.x] - 2026-12-15 (แนะนำ DC/CP ต้องบันทึกที่ราคา expected ของ SKU เสมอ ไม่ทับแถวราคาอื่น)
- **อาการ**: MNL-002498 ออเดอร์ 261212MM8M6UWD ได้แถว sale_price 3560 (ราคาจริงของออเดอร์) พร้อม suggested_dc_amount 7 ทั้งที่ expected = 3553 ทำให้ suggest ไปอยู่ที่แถวราคาอื่นของ SKU เดียวกัน
- **สาเหตุ**: `process_price_mismatches` (ตอนบันทึก pattern ลง cp_data) ตั้ง `target_rec_price = cand_net` เมื่อราคาที่คำนวณจาก candidate ต่างจาก expected ค่า cand_net ได้มาจาก actual price เมื่อ base price หาไม่เจอ จึงทำให้แถวถูกบันทึกที่ราคาจริงของออเดอร์
- **แก้**: บันทึก pattern ที่ `expected_price` เสมอ ตัดการใช้ `cand_net` ออก การจับคู่แถวยังต้องตรงทั้ง SKU และราคา expected (±0.05) เหมือนเดิม ถ้าไม่ตรงก็ไม่แก้แถวที่มีอยู่
- **เทสต์**: รัน test_coupon_date_suggestion, test_seller_voucher_pricing, test_seller_voucher_two_step_suggestion, test_recorder_expected_sale_price, test_bypass_cp_dc_adjustment, test_bypass_dc_process_mismatch, test_auto_oc_dc_adjustment, test_co6_store_filter_sv ผ่าน 70 ข้อ
- **DC ของ suggest (payload GAS ใน `record_pos_cart_summary_to_excel`)**: จับคู่แถวด้วย SKU + expected (เดิมใช้ราคาจริง) ตั้ง sale_price/expected_price เป็น expected และถ้าบอทไม่ได้ปรับ DC รอบนี้ DC ของ pattern = ราคาจริง − expected ของออเดอร์นั้น แทนการคัดลอกค่าจากแถวที่ราคาเท่าราคาจริง
- **บั๊กที่พบระหว่างทำ**: `m_row.get('suggested_dc_amount') or m_row.get('dc_amount')` คืนค่า NaN (truthy) ทำให้ DC ของแถวไม่ถูกใช้ เปลี่ยนเป็นเลือกค่าแรกที่ไม่ว่างจริง ใช้กับ OC ด้วย (suggested_oc_amount ว่างแล้ว oc_amount ของแถวหายไป)
- **เทสต์**: `tests/test_suggest_dc_actual_minus_expected.py` (2 เคส: ราคาจริง 3560 ได้ DC 7, ราคาจริง 3590 ได้ DC 37)
- **ยังไม่ได้แก้แถวข้อมูลจริง** (cp_data แถว 3560 ที่มี DC 7 ยังอยู่) ต้องสำรองไฟล์และอนุมัติก่อน
- **ยังไม่ได้ทดสอบบน SMCO จริง**

### [ver5.x.x] - 2026-12-15 (บันทึก sale_price ใน cp_data เป็น expected ของ SKU ไม่ใช่ราคาขายหลังหัก Shopee)
- **อาการ**: MNL-002532 ออเดอร์ 261213RB3PJ7M3 ราคาขาย 6710 + ส่วนลด Shopee 190 = expected 6900 แต่ cp_data (แถวที่ 241) บันทึก sale_price = 6710 และ last_actual_price = 6900 ทำให้คู่แถวไม่ตรงกับ expected
- **สาเหตุ**: `record_pos_cart_summary_to_excel` ใช้ `ราคาขาย` จากไฟล์ออเดอร์เป็น `rec_price` ซึ่งยังไม่บวกส่วนลด Shopee กลับ
- **แก้**: `rec_price` ใช้ expected ต่อหน่วย = (ราคาขาย + ส่วนลดจาก Shopee - ส่วนลดผู้ขาย) / จำนวน ตามสูตร OrderFinancials โดยดึงจาก `financials.item_expected_prices` ก่อน และถ้าไม่มีจึงคำนวณจากแถวออเดอร์ ถ้าได้ 0 จะถอยไปใช้ราคาขายเดิม
- **เทสต์**: `tests/test_recorder_expected_sale_price.py` (MNL-002532: 6710 + 190 ต้องจับคู่แถว 6900 ไม่สร้างแถวใหม่)
- **ยังไม่ได้แก้แถวข้อมูลจริง** (แถว 241 ยัง sale_price 6710) ต้องสำรองไฟล์และอนุมัติก่อน
- **ยังไม่ได้ทดสอบบน SMCO จริง**

### [ver5.x.x] - 2026-12-14 (ดู log คูปองที่ถูกกรองทิ้งจาก product master พร้อมเหตุผล; เทสต์การเลือก SV 500 ตามร้านของ CO6-012008)
- **เหตุผล**: รอบนี้ product master ของ PR5-000660 ลิสต์คูปองประมาณ 14 รายการ แต่ `Merging` เหลือแค่ 2 รายการ จึงไม่รู้ว่าคูปองใดถูกทิ้งและเพราะอะไร
- **เพิ่ม (log อย่างเดียว)**: `get_aggregated_combo_coupons` บันทึกคูปองที่ถูกกรองทิ้งระดับ info พร้อมเหตุผล (`usedFlag`, `payment`, `prefix/type`, `branch/store`, `date`) และค่า `couponDetailCash`, `couponDetailDisc`, `couponDesc`, `couponDetailRemark`, วันที่, `couponType` ค่าที่คืนและการเลือกคูปองไม่เปลี่ยน
- **เทสต์**: `tests/test_co6_store_filter_sv.py` ใช้ข้อมูลคูปองของ CO6-012008 (SV 500 สามตัว CP2612110006/0008/0009 และ 300 หนึ่งตัว) ยืนยันว่าเมื่อ store = 208 เหลือ CP2612110006 เพียงตัวเดียว
- **ยังไม่ได้ทดสอบบน SMCO จริง**; ยังไม่ได้ยืนยันว่า session จริงของบอทมี store ที่อ่านได้ และยังไม่ได้แก้ตัวจับ SV ให้รู้จักคำว่า "Voucher" (is_seller_voucher_desc)

### [ver5.x.x] - 2026-12-14 (Seller Voucher ไม่พบบน SMCO: แนะนำ CP/DC ก่อนแบบไม่มี SV แล้วค่อยรายงาน SV ที่ขาด)
- **อาการ**: PR5-000660 (ออเดอร์ 261214SM4SFRF1) ราคาก่อนหัก SV 6103, SV 50 → SV 50 ไม่พบบน SMCO → ยกเลิกออเดอร์ และคำแนะนำว่างทั้งหมด (`suggested_cp` ว่าง) ทั้งที่มี CP/DC ที่ลดได้ตรงเป้า. เคสเดียวกันวันนี้: MNL-002395, MNL-002614, MNL-002384, MNL-002422
- **สาเหตุ**: เมื่อ SV ไม่พบ ตัวหาคำแนะนำถูกเรียกด้วย `require_seller_voucher=True` และหาเฉพาะส่วนลดเท่ากับ SV จึงไม่มีการหา CP/DC ที่ทำให้ราคาตรงเป้า
- **แก้ (2 ขั้น)**:
  1. ขั้นที่ 1 (ไม่สนใจ SV): ส่วนลดที่ต้องการ = ราคาก่อนหัก SV − (ราคาเป้าหมาย + SV) หา CP/DC อย่างเดียว (`find_suggested_cp_for_discount(..., exclude_seller_voucher=True)`) ไม่รวม SV เข้าคู่
  2. ขั้นที่ 2 (SV): SV ไม่พบบน SMCO จึง fail โดยแจ้งว่า "มี CP/DC [..] ที่ทำให้ราคาก่อนหัก SV ตรงเป้า แต่ไม่มี Seller Voucher" หรือ "ไม่พบ CP/DC ที่ทำให้ราคาตรงเป้า" แล้วข้ามออเดอร์เหมือนเดิม คำแนะนำลง `suggested_cp` เท่านั้น ไม่เลือกคูปองจริง
- **ไม่เปลี่ยน**: เส้น SV พบบน SMCO (APPLIED / UNCONFIGURED และกฎไม่ auto-OC เมื่อมี SV)
- **เทสต์**: `tests/test_seller_voucher_two_step_suggestion.py` (3 เคส) และชุดคำแนะนำที่เกี่ยวข้องผ่าน
- **ยังไม่ได้ทดสอบบน SMCO จริง**; ยังไม่ได้แตะแถว PR5-000660 ใน cp_data.xlsx

### [ver5.x.x] - 2026-12-13 (คำแนะนำ Seller Voucher ต้องรวม DC top-up ที่ติดบนหน้า POS ด้วย)

- [X] **[MNL-002516 (ออเดอร์ 261212MNVS55KK): บอทแนะนำแค่ CP2612110030 ทั้งที่มี DC2611280001 top-up ติดมาตั้งแต่ต้น]**:
  - **เหตุผล**: เส้น Seller Voucher (UNCONFIGURED) ใช้ผล `find_suggested_cp_for_discount(require_seller_voucher=True)` เป็น suggested_cp โดยตรง ไม่ได้รวม top-up ที่อยู่ใน `last_preselected_smco_coupons` ต่างจากเส้น diff > 0 ที่รวมอยู่แล้ว
  - **แก้** (`functions/pos/pricing_engine.py`, Phase 1): เติมรหัสที่ขึ้นต้นด้วย DC จาก `last_preselected_smco_coupons` เข้า suggested_cp เฉพาะเมื่อมีคำแนะนำ Seller Voucher อยู่แล้ว ไม่เปลี่ยนการเลือกคูปองหรือการคำนวณราคา
  - **ยังไม่รู้**: ค่า OC ที่ถูกต้อง (5088 − ราคาหลัง DC+CP) ต้องใช้ราคาที่ SMCO แสดงจริงเมื่อมี DC2611280001 + CP2612110030 ยังไม่มีข้อมูลนี้
  - **ผลรันทดสอบ 15:47 (ยังไม่ผ่าน)**: `last_preselected_smco_coupons` ไม่มี DC2611280001 จึงไม่ได้เติม DC; คำแนะนำยังเป็น CP2612110030 เดียว และ SKU ยังขึ้น UNCONFIGURED
  - **หมายเหตุ**: แถว MNL-002516 ว่าง cp_name/usage date หลังผู้ใช้ลบแถวเองแล้วให้บอทสร้างใหม่ (ไม่ใช่บอทล้างเอง)
  - **ข้อมูลจาก SMCO (ภาพหน้าจอ 15:54)**: ราคาฐาน 5,280; CP2612110030 −150; DC2611280001 −100 (ติดมาตั้งแต่แรก) รวม 5,030; OC ที่ต้องใช้ = 58 (5,088 − 5,030)
  - **เพิ่มล็อกอ่านอย่างเดียว** (`functions/pos/pricing_engine.py`): `get_product_coupon_flags` และ `[coupon-flags]` ใน scan บันทึก couponType/basicFlag/conditionFlag ของคูปองใน response เพื่อยืนยันกฎคูปองติดอัตโนมัติ (design: couponType 10520001 + basicFlag true + conditionFlag false) ยังไม่ใช้ตัดสินใจ; gate `jev` 0.91 (ล็อกอย่างเดียว; การใช้ค่าตัดสินใจ 0.78 ต่ำกว่าเกณฑ์จึงยังไม่ทำ)
  - **เทสต์**: ชุดเทสต์ที่เกี่ยวข้อง 82 ข้อผ่าน
  - **สูตรที่ยืนยันแล้ว (ผู้ใช้ยืนยัน)**: ยิงขายขึ้น 5,180 (รวม DC2611280001 −100 จากฐาน 5,280) → OC = 5,238 − 5,180 = 58 → 5,180 − 150 (SV) + 58 = 5,088
  - **ข้อมูลจริงที่แก้** (`tables/cp_data.xlsx` แถว 303 Sheet1, MNL-002516): เติมเฉพาะช่องว่าง cp_name = `CP2612110030 DC2611280001`, usage 2026-12-11 00:00:01 ถึง 2026-12-31 23:59:59, oc_amount = 58; สำรองไฟล์ `cp_data_backup_before_MNL002516_oc58_20261213_160729.xlsx`
  - **แก้โค้ด** (`functions/pos/pricing_engine.py`, Phase 1 เส้น UNCONFIGURED): คำนวณ suggested_oc_amount = (expected + SV) − actual ก่อนใส่ SV (เฉพาะผลบวก) แล้วบันทึกเป็นคำแนะนำใน cp_data; ไม่ใส่ OC จริงในรอบนี้; gate `jev` 0.89; ชุดเทสต์ที่เกี่ยวข้อง 82 ข้อผ่าน (ยังไม่มีเทสต์เฉพาะสูตรนี้); ยังไม่ได้ทดสอบบน SMCO จริง
  - **gate `jev`**: 0.83 (ผ่าน)
  - **เทสต์**: ชุดเทสต์ที่เกี่ยวข้อง 65 ข้อผ่าน ยังไม่มีเทสต์ใหม่สำหรับเส้นนี้
  - **ข้อมูลจริง**: แก้ `suggested_cp` ของแถว MNL-002516 (แถว 281 ชีต Sheet1) เป็น `CP2612110030 DC2611280001` หลังสำรองไฟล์ `cp_data_backup_before_MNL002516_20261213_154525.xlsx` ไม่ได้แก้ cp_name และ oc_amount (gate `jev` 0.43 ต่ำกว่า 0.90 ผู้ใช้สั่งแก้เอง)
  - **ยังไม่ได้ทดสอบ**: บน SMCO จริง

### [ver5.x.x] - 2026-12-13 (conflict_resolver หายเพราะบอทเขียนทับทั้งไฟล์ cp_data; เพิ่มล็อก admin)

- [X] **[ชีต conflict_resolver (admin_selection) หายทุกครั้งที่บอทอัปเดต cp_data]**:
  - **เหตุผล**: `df.to_excel(excel_path)` ใน 4 จุดของ `pricing_engine.py` (sync_product_master_coupon_dates, add_missing_cp_to_excel, record_pos_cart_summary, update ~6265) เขียนทับทั้งเล่มเหลือชีตเดียว ล็อก 2026-12-13 10:39:59 ตามด้วย `[Admin Lookup] rows=0` ที่ 10:40:12 และไฟล์ถูกสร้างแถว PENDING ใหม่ที่ admin_selection ว่างเวลา 10:40:30
  - **แก้** (`functions/pos/pricing_engine.py`): helper `_write_first_sheet_keep_others` เขียนเฉพาะชีตแรกและคงชีตอื่นไว้ ถ้าอ่านชีตอื่นไม่ได้จะ raise ก่อนเขียน (กันข้อมูลหาย)
  - **เพิ่มล็อก**: `get_admin_resolver_override` บันทึก `[Admin Lookup]` ทุกครั้ง พร้อมจำนวนแถวและเหตุผลที่คืนว่าง; เปลี่ยน `print` เป็น `logger.error`
  - **เทสต์**: `tests/test_cp_write_keeps_conflict_sheet.py` (2 ข้อ) ผ่าน; ชุดเทสต์ pricing ที่เกี่ยวข้อง 65 ข้อผ่าน; เทสต์ทั้งชุด 413 ข้อ: ผ่านยกเว้นที่รู้อยู่แล้ว (test_seller_voucher_pricing 2 ข้อ), และ 5 โมดูลที่ import ไม่ได้เพราะไม่มี `pytest` ในเครื่อง
  - **gate `jev`**: ล็อก 0.93 (ผ่าน); การเขียนทับ 0.71 (ผู้ใช้สั่งให้ทำ)
  - **ยังไม่ได้ทำ**: คืนแถว admin ที่หาย (ผู้ใช้ต้องกรอกใหม่), ลบแถว cp_data ซ้ำ (row 276/277 ของ MNL-002548) รอการสำรองไฟล์และอนุมัติ
  - **ยังไม่ได้ทดสอบ**: บน SMCO จริง


- [ ] **[admin_selection ที่กรอกใน conflict_resolver ไม่ถูกใช้ (SKU MNL-002548 ราคา 3000)]**:
  - **หลักฐาน**: ล็อก 2026-12-13 10:16:58 ขึ้น `Conflict Resolver` 2 ชุด แล้วเข้าเงื่อนไข `admin_cand is None` (บรรทัดเตือน "หยุดเพื่อให้ตรวจสอบก่อน") ทั้งที่แถว admin_selection = `CP2612030009 CP2612020023` status APPROVED อยู่ในไฟล์ที่แอปใช้ (keyring `session_cp_path`)
  - **ที่ตรวจแล้ว**: เรียก `get_admin_resolver_override` ตรงด้วยไฟล์เดียวกันได้ค่าถูกต้อง; `load_conflict_resolver_df` อ่านแถวถูก; เทสต์ conflict 4 ข้อ ผ่าน
  - **เพิ่ม** (`functions/pos/pricing_engine.py`): `get_admin_resolver_override` บันทึกล็อก `[Admin Lookup]` ทุกครั้ง (จำนวนแถว, จำนวนแถว sku+ราคาตรง, เหตุผลที่คืนว่าง) และเปลี่ยน `print` เป็น `logger.error` ค่าที่คืนไม่เปลี่ยน
  - **gate `jev`**: 0.93 (ผ่าน)
  - **ยังไม่ได้แก้**: สาเหตุที่ทำให้อ่าน admin ได้ว่างในรอบจริง (รอล็อกรอบถัดไป), และแถว cp_data ซ้ำ (row 276 SHOPEE / row 277 ไม่มี marketplace) ที่ถูกสร้างโดย `_record_missing_cp_with_dates`
  - **ยังไม่ได้ทดสอบ**: บน SMCO จริง

### [ver5.x.x] - 2026-12-12 (บันทึก cp_data ใช้ราคาตามออเดอร์ ไม่ใช้ราคาตะกร้าก่อนหัก DC/OC จนเกิดแถวผี)

- [X] **[order 261211KP1KE25X สร้าง cp_data แถว PR5-000631 ราคา 2790 ทั้งที่ออเดอร์ราคา 1659]**:
  - **เหตุผล**: auto_inv ผ่านการตรวจราคาแล้ว `reconcile_and_verify` เรียก `record_pos_cart_summary_to_excel` และ `finish_order()` ต่อทันที (ไม่มีการกดเอง) ตัวบันทึกใช้ราคาตะกร้า POS (`unit_net` = 2790 ก่อนหัก DC) ไปจับคู่แถว ไม่เจอ จึงสร้างแถวใหม่ที่ `sale_price=2790`
  - **แก้** (`functions/pos/pricing_engine.py`): ตัวบันทึกใช้ `ราคาขาย` ของแถวออเดอร์เป็น `sale_price` ทั้งตอนจับคู่และตอนสร้างแถวใหม่; `last_actual_price` ยังเป็นราคาตะกร้า; ถ้าไม่มีราคาออเดอร์ใช้ราคาตะกร้าเหมือนเดิม
  - **เทสต์**: `test_coupon_date_suggestion.py` เพิ่ม `test_record_pos_cart_summary_matches_order_price_not_pre_dc_cart_price` (1659 จับคู่แถวเดิม ไม่สร้างแถว 2790); เทสต์เดิมผ่านทั้งหมด (35 OK)
  - **gate `jev`**: 0.52 (ต่ำกว่า 0.80) ผู้ใช้สั่งให้แก้ต่อ
  - **ยังไม่ได้ทำ**: ลบแถว 269 (`PR5-000631`, 2790) ออกจาก `tables/cp_data.xlsx` ยังรอการสำรองไฟล์และการอนุมัติ; ยังไม่ได้ยืนยันว่า `ราคาขาย` เป็นราคาต่อหน่วยที่บิลจริงในทุกช่องทาง (Shopee หักส่วนลดแล้วหรือยัง)
  - **ยังไม่ได้ทดสอบ**: บน SMCO จริง

### [ver5.x.x] - 2026-12-12 (ลูกค้าใบกำกับบุคคล/บริษัท: ไม่เข้าหน้าลูกค้าหลังเลือกจากรายการ; เข้าเฉพาะใบกำกับบริษัทที่ชื่อซ้ำ)

- [X] **[เลือกลูกค้าแล้วค้างที่หน้า SMCO :: ลูกค้า]**:
  - **เหตุผล**: หลังคลิกชื่อลูกค้าจาก ul bot ยังเรียก `sync_selected_customer_record_safe` เพื่อตรวจชื่อ/branchCode ทำให้ใบกำกับบุคคลที่ป้ายมีวงเล็บเปิดหน้าลูกค้า แล้วค้างโดยไม่มีรหัสลูกค้า
  - **แก้** (`autopage_MKII_ver5.x.x.py`): ลบการเรียก sync หลังคลิกจาก ul ทั้งบุคคลและบริษัท; `sync_customer_record_after_duplicate(cus_code)` เรียกจาก `add_new_customer()` หลัง `duplicated_cus_name_resolver` เท่านั้น และเรียกเฉพาะใบกำกับบริษัท (รหัสสาขาไม่ว่าง) ครั้งเดียวต่อ order; `duplicated_cus_name_resolver` เก็บรหัสซ้ำใน `_dup_cus_code`
  - **ไม่ได้แตะ**: เส้นทางแก้ที่อยู่ที่เปิดหน้าลูกค้า; `duplicated_cus_name_resolver` ยังทำงานเดิมกับใบกำกับบุคคลที่ชื่อซ้ำ
  - **เทสต์**: `tests/test_customer_dup_sync_flow.py` (บุคคลซ้ำไม่เข้าหน้า, บริษัทซ้ำเข้า 1 ครั้ง, เพิ่มสำเร็จไม่เข้า); `test_customer_hq_select`, `test_customer_name`, `test_customer_edit_info`, `test_customer_modal_test_handler` ผ่าน
  - **ยังไม่ได้ทดสอบ**: เส้นทางเลือกจาก ul บน SMCO จริง (ยืนยันจากการลบการเรียกในโค้ดเท่านั้น)
- [X] **[ลูกค้าถูก Add ซ้ำวนลูป: ตัดรหัสลูกค้าผิดตำแหน่ง]**:
  - **เหตุผล**: `_CODE_SPLIT_RE = [^-]-(.*)` ตัดที่ขีดตัวแรกในชื่อ เช่น `ดับเบิ้ลยู-เวลเนส` ทำให้ชื่อไม่ตรงกับ ul จึง Add ใหม่ซ้ำทุกรอบ
  - **แก้** (`functions/customer_name.py`): ตัดเฉพาะรหัสนำหน้าที่มีตัวเลข ขีดในชื่อไม่ถูกตัด
- [X] **[หน้าลูกค้า: กด save เสมอ และกด submit ที่ popup ยืนยันหลัง save]**:
  - **แก้** (`autopage_MKII_ver5.x.x.py`): `sync_selected_customer_record` ไม่ return ก่อน save แม้ไม่มีค่าที่ต้องแก้; หลังกด save รอปุ่ม submit (selector เดียวกับ `duplicated_cus_name_resolver`) แล้วกด ถ้าไม่มีก็ผ่าน
  - **เทสต์**: ปรับ 3 เคสใน `test_customer_hq_select` จากคาดหวัง "ไม่ save" เป็น "save" (ไม่เขียนค่าซ้ำ)
  - **gate `jev`**: แก้ทั้งสามข้อด้วย P(safe) 0.41 (regex), 0.39 (save เสมอ) หลังผู้ใช้สั่งให้ทำ; ข้อ submit ไม่ได้รัน gate
  - **ยังไม่ได้ทดสอบ**: popup submit และการ save บน SMCO จริง (เทสต์ใช้ fake driver)

### [ver5.x.x] - 2026-12-12 (หน้าต่างดู Accel: ปรับคอลัมน์ได้ + เลือกชีตได้; ย้ายปุ่ม View; ปุ่มเลือกใส่ Transfer ขนาดเท่า View)

- [X] **[Accel viewer: ปรับความกว้างคอลัมน์ และสลับชีต]**:
  - **เหตุผล**: คอลัมน์ในหน้าต่างเดิมปรับขนาดไม่ได้ ข้อความยาวถูกตัดจนอ่านไม่ครบ และดูได้เฉพาะชีต `Processed_Logs`
  - **แก้**: `functions/accel_viewer.py` เปลี่ยนจาก Text เป็น `ttk.Treeview` (ลากเส้นคั่นหัวคอลัมน์เพื่อปรับความกว้างได้, เลือกหลายแถวด้วย Shift/Ctrl) เพิ่มตัวเลือกชีตจาก `list_sheets`/`read_sheet` ชีตเริ่มต้นคือ `Processed_Logs` ถ้ามี; หัวคอลัมน์ว่างแสดงเป็น `Column N`
  - **เปลี่ยนพฤติกรรม**: การคัดลอกเป็นทั้งแถว (ค่าเต็มทุกคอลัมน์) ไม่ใช่ช่วงสี่เหลี่ยมเซลล์แบบเดิม เพราะ Treeview เลือกทีละช่องไม่ได้
  - **เทสต์**: `tests/test_accel_viewer.py` (ลบเทสต์ `_display` ที่ไม่มีแล้ว, เพิ่มเทสต์รายชื่อชีต/อ่านชีตอื่น/ชีตเริ่มต้น) + smoke บน GUI ด้วยไฟล์ `Accel_mode11_12_2026.xlsx` (สำเนา): สลับไป `Sheet1` ได้, หัวและจำนวนแถวตรงกับชีต
- [X] **[Accel viewer: คัดลอกทีละเซลล์]**:
  - **เหตุผล**: Ctrl+C คัดลอกทั้งแถวเสมอ ทำให้ต้องการค่าเพียงเซลล์เดียวไม่ได้
  - **แก้**: `functions/accel_viewer.py` จำเซลล์ที่คลิกล่าสุด (`<Button-1>`, หาคอลัมน์จาก `bbox`) Ctrl+C คัดลอกค่าเฉพาะเซลล์นั้นเมื่อแถวนั้นยังถูกเลือกอยู่ Ctrl+Shift+C คัดลอกทั้งแถวแบบเดิม
  - **เทสต์**: smoke บน GUI กับสำเนา `accel_copy.xlsx`: คลิกคอลัมน์ที่ 2 แล้ว Ctrl+C ได้ค่า `TH269825980576W`, Ctrl+Shift+C ได้ 8 tab ต่อแถว (ยังไม่ทดสอบด้วยเมาส์จริง)
  - **Gate**: `jev` ให้ 0.75 ก่อนแก้ (ต่ำกว่า 0.80) ผู้ใช้สั่งให้ทำตามแผนต่อ
- [X] **[CP Patterns: หน้าย่อยที่เปิดใหม่ไม่ได้ focus]**:
  - **เหตุผล**: เปิดหน้าย่อย (price list / pattern detail) จากหน้า CP Patterns แล้ว focus ยังอยู่ที่หน้าก่อนหน้า
  - **แก้**: `functions/cp_pattern_viewer.py` เพิ่ม `_take_focus` เรียกจาก `_register_view` ให้หน้าต่างใหม่ `deiconify`/`lift`/`focus_force` ทั้งตอนว่างและหลัง 300 ms
  - **เทสต์**: `tests/test_cp_pattern*.py` 30 เคสผ่าน + smoke GUI: หน้าต่างที่ลงทะเบียนล่าสุดได้ focus (ยังไม่ทดสอบการเปิดจากเมนูจริง)
  - **Gate**: `jev` ให้ 0.77 (ต่ำกว่า 0.80) ผู้ใช้ยอมรับและสั่งให้ทำต่อ
- [X] **[Auto-Inv: cp_name = None ทำให้ dc_amount/oc_amount ไม่ถูกปรับราคา]**:
  - **เหตุผล**: แถว cp_data ที่ `cp_name` เป็น `None` (ตัวสัญญาณ bypass) ถูก `return`/`continue` ก่อนถึงการปรับ OC/DC ทำให้ SKU `PR5-000631` (แถว 268, dc_amount 1131) ไม่ถูกลดราคา (order 261211KP1KE25X)
  - **แก้**: `functions/pos/pricing_engine.py` เพิ่ม `has_oc_dc_adjustment` ทั้งสามจุดที่ bypass ข้ามทั้งแถว (ราว 5649, 5954, และใน `apply_chosen_pricing_candidate`) ตอนนี้ bypass หมายถึงไม่เลือกคูปองอย่างเดียว ถ้าแถวมี OC/DC เป็นตัวเลขหรือ `auto` จะปรับราคาตามยอดนั้น แถว bypass ที่ไม่มี OC/DC ยังข้ามเหมือนเดิม
  - **ยังไม่แก้**: loop `diff > 0` (ราว 5445) ที่ bypass ยัง `break` ก่อนอ่าน oc_amount (ยังไม่เปลี่ยนเพราะเป็นการคิดราคาขึ้น)
  - **เทสต์**: `tests/test_bypass_cp_dc_adjustment.py` (3 เคส) + เทสต์ pricing ที่เกี่ยวข้อง 52 เคสผ่าน; `test_seller_voucher_pricing` 2 เคสล้มเหลวเหมือนรายการค้างเดิมใน CLAUDE.md
  - **ยังไม่ทดสอบบน SMCO จริง**: ยังไม่ได้ยืนยันกับ order 261211KP1KE25X
  - **ข้อจำกัด (ตรวจจาก log ภายหลัง)**: order 261211KP1KE25X ไม่ได้ผ่านเส้นทางนี้ เพราะแถว 268 มี `usage_start_date = 2026-12-12` แต่ order สั่งวันที่ 2026-12-11 15:21 `find_all_cp_candidates_from_excel` จึงตัดแถวนี้ออกก่อนถึงการปรับราคา (log: `no matching sale_price ... Available prices in valid date range: [1662]`) ผลคือ `Order skipped, CP/DC not set`
  - **Gate**: `jev` ให้ 0.68 (ต่ำกว่า 0.80) ผู้ใช้สั่งให้ทำตามแผน
- [X] **[Auto-Inv: ความหมายของ cp_name = NONE / no / ว่าง]**:
  - **ความหมาย (ผู้ใช้กำหนด)**: `NONE` = ไม่แตะคูปองบน SMCO แต่ปรับ DC/OC ตามค่าในแถว; `no` = เอาคูปองและ Auto Top-up ออกทั้งหมดบน SMCO แล้วไม่ปรับ DC/OC ของแถว; ว่าง = คงเดิม (ไม่มี OC/DC จะหยุดด้วย `CP/DC not set`)
  - **แก้**: `functions/pos/pricing_engine.py` เพิ่ม `is_clear_all_cp` (ตรงตัว `no` ไม่สนตัวพิมพ์, ไม่รวม `NO CP`/`NO_CP`), `clear_all_cp_on_smco` (ใช้ `cp_sonic_blow_process` กับ token `__CLEAR_ALL__` ที่ไม่ตรงคูปองใด เพื่อปลดทุกคูปองและกด OK), เรียกจาก `apply_chosen_pricing_candidate` และ loop diff > 0; ตัวจับคู่ SMCO นับ `no` เป็นชุดไม่มีคูปอง (กันการจับ substring กับชื่อคูปอง); diff > 0 แถว NONE ที่มี oc_amount ปรับ OC ได้แทนการถูกข้าม
  - **เทสต์**: `tests/test_clear_all_cp_marker.py` (5 เคส) และ `tests/test_bypass_dc_process_mismatch.py` (1 เคส, แก้ setUp ให้จำลอง scan SMCO) รวมเทสต์ pricing ที่เกี่ยวข้อง 58 เคสผ่าน; `test_seller_voucher_pricing` 2 เคสล้มเหลวเหมือนรายการค้างเดิม
  - **ยังไม่ทำ**: ชีต `hint` ใน `tables/cp_data.xlsx` (ไฟล์ข้อมูลจริง ต้องสำรองไฟล์และได้รับอนุมัติก่อน)
  - **ยังไม่ทดสอบบน SMCO จริง**: ค่า `no` ใช้ `cp_sonic_blow_process` กับ token สมมติ ต้องยืนยันว่าปลดคูปองทั้งหมดและกด OK ได้จริง
  - **Gate**: `jev` ให้ 0.54 (ต่ำกว่า 0.80) ผู้ใช้สั่งให้ทำต่อตามแผน
- [X] **[Accel GUI: ย้ายปุ่ม View และลดขนาดปุ่มเลือกใส่ Transfer]**:
  - **แก้** (`autopage_MKII_ver5.x.x.py`): ปุ่ม `View` อยู่ถัดจากปุ่ม `open` (คอลัมน์ 4) ปุ่ม `เลือกใส่ Transfer` ขนาด 50×25 เท่าปุ่ม View ข้อความยาวอาจถูกตัดในปุ่มขนาดนี้

### [ver5.x.x] - 2026-12-11 (ราคาตั้งต้นใช้ price list ณ ตอนออกบิล ไม่ใช่วันสั่งซื้อ — ไม่แนะนำ CP ทั้งที่ใช้ได้)

- **ปัญหา**: ออเดอร์ `261209F4THV7XB` SKU `MNL-002574` ราคาที่ต้องออก 4,660 บอทบันทึก `"ไม่มี pattern, cp/dcที่พบ: 2 อัน"` ทั้งที่ `DC2611280001` (2,400) + `CP2612090024` (500) บน SMCO ได้ 4,660 พอดี
- **สาเหตุ**: `_find_price_in_cache()` ใน `get_base_price_for_sku` เลือกราคาใน `productPrices` ตามวันสั่งซื้อ (9 ธ.ค. 20:03) จึงได้ราคา Shopee 7,710 (หมดอายุ 10 ธ.ค. 15:10) แต่ POS ออกบิลด้วยราคาปัจจุบัน 7,560; ตัวตรวจ `base − ส่วนลดรวม == expected_price` ใน `find_suggested_cp_for_discount` / `find_all_matching_coupons_on_smco` ได้ 7,710 − 2,900 = 4,810 จึงตัดทุกชุดทิ้ง
- **แก้**: `functions/pos/pricing_engine.py` `_find_price_in_cache` ให้คะแนนช่วงวันที่ของราคาเทียบกับ `datetime.now()` (เวลาออกบิล) เสมอ; ลบการอ่าน `cus_purchase_time` ที่ไม่มีผู้ใช้แล้วออก; การตรวจวันที่ของคูปองยังใช้วันสั่งซื้อเหมือนเดิม
- **เทสต์**: เพิ่ม `test_mnl_002574_price_list_changed_after_order_uses_billing_price` (ข้อมูลจริงจาก `getProductMasterInfoPOSV3.htm`); `test_preselected_coupon_recommendation` 17/17, `test_coupon_date_suggestion` 34/34, `test_realtime_ambiguity_and_remark` 13/13, `test_sonic_blow_cp_selector` 9/9 OK; `test_seller_voucher_pricing` 2 เคสล้มตามเดิม (pre-existing)
- **jev gate**: 0.89
- **ยังไม่ได้ทำ**: ยังไม่ได้รันออเดอร์นี้ซ้ำบน SMCO จริง; แถว `MNL-002574` ใน `cp_data.xlsx` ยังมี remark "ไม่มี pattern" ค้างอยู่ (ไม่ได้แตะไฟล์ live)

### [ver5.x.x] - 2026-12-09 (Lazada: แยก ตำบล/อำเภอ/จังหวัด จากที่อยู่ก้อนเดียว ไทย/อังกฤษ; ป๊อปอัปแก้ที่อยู่/SKU เปิดไม่ได้)

- **ปัญหา**: ออเดอร์ `1132257612440226` (ที่อยู่อังกฤษ `857/119 Moo 12 Nong Prue Banglamung Chonburi, 20150`) VAT ไม่พบข้อมูล แล้วตำบล/อำเภอ/จังหวัดว่าง บอทเดาตำบลจาก Google และข้ามการแก้ที่อยู่ลูกค้า
- **สาเหตุ**: export ของ Lazada ไม่มีช่องตำบลเลย (`billingAddr2` ว่างทุกออเดอร์) และ 8 จาก 42 ออเดอร์ขอใบกำกับไม่มีอำเภอ/จังหวัด; `_split_lazada_address` ยัดที่อยู่เต็มลงช่อง `แขวง/ตำบล` เมื่อไม่มี `·` (GUI แสดงซ้ำ); ตัวหาตำบลเดิมเทียบชื่อไทยเท่านั้น
- **แก้**:
  - โมดูลใหม่ `functions/address_resolver.py` (`resolve_address_parts`): กรองตาราง Tambon ด้วยรหัสไปรษณีย์ แล้วจับชื่อตำบล/อำเภอ/จังหวัดทั้งไทยและอังกฤษ (normalize ช่องว่าง เช่น `Banglamung` = `Bang Lamung`) ตำบลที่ชื่อซ้ำอำเภอต้องมี ต./แขวง นำหน้าหรือปรากฏ 2 ครั้ง กำกวมคืน `None`
  - `order_search` เรียก `_resolve_lazada_address_parts` เติมตำบล/อำเภอ/จังหวัดไทย และให้ GUI ใช้เฉพาะส่วนถนน/บ้านเลขที่
  - `_split_lazada_address`: ไม่มี `·` ให้ตำบลว่าง แทนการยัดที่อยู่เต็ม
  - `_address_seperator`: ถ้าลูปเดิมหาตำบลไม่เจอ (รวมกรณีอำเภอ/จังหวัดถูกเติมแล้วแต่ที่อยู่เป็นอังกฤษ) เทียบตารางก่อน ไม่ไป Google ไม่ขึ้น popup และไม่ตั้ง `is_random_subdistrict_used`
  - `open_edit_address_popup` และ `_build_sku_fix_popup`: `CTkToplevel(self)` -> `CTkToplevel(self.root)` (เดิม `AttributeError: 'MyApp' object has no attribute 'tk'` ทุกครั้งที่กดปุ่ม)
- **ผลกับไฟล์จริง** (อ่านอย่างเดียว): 22 จาก 24 ออเดอร์ที่ตำบลหรือจังหวัดว่างแยกได้; 2 ออเดอร์ (`1132478471317473`, `1132576892424198`) ไม่มีชื่อตำบลในข้อความ ยังไป Google + เตือนตามเดิม
- **แก้ตามมา (street ตัดชื่อกลางข้อความ)**: `_remove_unprefixed` ไม่ตัดชื่อตำบล/อำเภอ/จังหวัดที่ไม่มีคำนำหน้า ถ้าชื่อนั้นติดกับคำข้างหน้าและยังมีที่อยู่ต่อท้าย (เป็นส่วนของชื่ออาคาร) ชื่อที่อยู่ท้ายสุดยังตัดเหมือนเดิม เทียบผลทั้ง 42 ออเดอร์ก่อน/หลัง: ตำบล/อำเภอ/จังหวัดไม่เปลี่ยน, street เปลี่ยน 3 ออเดอร์ ดีขึ้นทั้งหมด (`สำนักงานสรรพากรพื้นที่กรุงเทพมหานคร 3` เดิมเหลือ `สำนักงานสรรพากรพื้นที่ 3`; `คอนโดลุมพินีราษฎร์บูรณะ` เดิมเหลือ `คอนโดลุมพินี`) jev gate 0.92
- **แก้ตามมา (`/` ค้างท้าย street)**: ที่อยู่แบบ `ถนน · ตำบล/ English` ตัดชื่อแล้วเหลือ ` /` ท้าย ตอนนี้ตัด `/` ที่หัว/ท้าย street ออก (`/` กลางข้อความ เช่น `8/282`, `24/7 coffee shop` ยังอยู่) เทียบ 42 ออเดอร์: street เปลี่ยน 16 ออเดอร์ ทุกรายการเปลี่ยนแค่ตัด ` /` ท้าย ตำบล/อำเภอ/จังหวัดไม่เปลี่ยน jev gate 0.94
- **ข้อจำกัดที่รู้แล้ว ยังไม่แก้**: ลูปเดิมของ `_address_seperator` เลือกตำบลที่ชื่อซ้ำอำเภอผิดเมื่อข้อความมีชื่ออำเภอ (ไม่แตะเพราะเป็นเส้นทางของออเดอร์ที่ข้อมูลครบ); ไฟล์ `Laz.order.toship...xlsx` ที่สร้างก่อนแก้ยังว่างอยู่จนกว่าบอทเปิดออเดอร์หรือแปลงไฟล์ใหม่
- **เทส**: `tests/test_address_resolver.py` (ใหม่) + Lazada/VAT เดิม: 59 เคสผ่าน; เทสไฟล์จริง (33 เคส) ผ่าน env `AUTOPAGE_LAZ_ORIGINAL`; ป๊อปอัปแก้ที่อยู่ทดสอบเปิดบน Tk ซ่อนหน้าต่างแล้ว ป๊อปอัป SKU ยังไม่ได้ทดสอบเปิดจริง
- **jev gate**: resolver 0.90, `_split_lazada_address` 0.84, fallback ก่อน Google 0.93, ป๊อปอัป 0.71 (ต่ำกว่าเกณฑ์ ผู้ใช้สั่งแก้)

### [ver5.x.x] - 2026-12-09 (VAT lookup ที่อยู่ไม่ครบ: ถอยไปใช้ที่อยู่จาก Excel, ไม่ cache, ไม่เลือกจังหวัดรายการแรกในขั้นแก้ไขที่อยู่)

- **ปัญหา**: `get_vatinfo_data` เลือกเส้นทางด้วย `if bool(result) == False` เท่านั้น ผล VAT ที่ตอบกลับมา (truthy) แต่ `provnam`/`ampnam`/`tamnam` ว่าง จึงถูกใช้เป็นที่อยู่ ทำให้ `province`/`district`/`sub_district` ที่ส่งให้ dropdown เป็นค่าว่าง ตั้ง dropdown ไม่ได้
- **แก้**:
  - `functions/lazada_data.py`: `remember_tax_info(cache, tax_num, tax_info)` (ใหม่) เก็บลง cache เฉพาะผลที่ `source == 'vatinfo'` และที่อยู่ครบ; ค่าคงที่ `TAX_INFO_SOURCE_VAT` / `TAX_INFO_SOURCE_EXCEL`
  - `autopage_MKII_ver5.x.x.py` `get_vatinfo_data`: เงื่อนไขเลือกเส้นทางเปลี่ยนเป็น `if not is_complete_tax_address(result)` ผล VAT ที่ที่อยู่ไม่ครบจึงถอยไปใช้ `manual_result_strcuture` (ที่อยู่จาก Excel) เหมือนกรณีหาไม่เจอ; ติด key `source` ให้ผลลัพธ์ทั้งสองเส้นทาง
  - `autopage_MKII_ver5.x.x.py` `addCustomer('tax_laz')`: ใช้ `remember_tax_info` แทนการเช็ค `is_complete_tax_address` ตรงๆ ผลที่มาจาก Excel fallback จึงไม่ถูก cache ใต้เลขผู้เสียภาษี (เดิมถ้าที่อยู่ Excel ครบจะถูก cache แล้วรั่วไปออเดอร์ถัดไปที่เลขเดียวกัน)
  - `autopage_MKII_ver5.x.x.py` `_fill_address_revision_form`: บล็อกจังหวัดข้ามการ click/พิมพ์/ENTER เมื่อค่าว่าง (`is_blank_search_value`) พร้อม `logger.warning` เดิมพิมพ์ว่างแล้วกด ENTER จะได้จังหวัดรายการแรกของ dropdown (ปิดงานค้างจาก changelog 2026-12-04)
- **ชื่อจดทะเบียนยังใช้ของ VAT**: เมื่อ VAT ตอบชื่อมาแต่ที่อยู่ไม่ครบ จะทิ้งแต่ที่อยู่ ชื่อยังใช้ของ VAT และยังผ่านการเติมช่องว่างหลัง `บริษัท`/`ห้างหุ้นส่วนจำกัด` ตามเดิม (ย้ายบล็อกนั้นออกมาคุมด้วย `if vat_name:`) กรณี VAT ไม่ตอบอะไรเลยพฤติกรรมไม่เปลี่ยน
- **ไม่แตะ**: `select_li_from_dropdown`, dropdown ของเส้นทางเพิ่มลูกค้าใหม่, การเลือกรหัสไปรษณีย์, การเลือกลูกค้า และเส้นทางกดบันทึก; บล็อกอำเภอ/ตำบลในขั้นแก้ไขที่อยู่ไม่ถูกครอบ เพราะผ่าน `select_li_from_dropdown` ที่ raise `AddressDropdownNoMatchError` อยู่แล้ว ครอบเพิ่มจะลบเส้นทาง fail ของ auto invoice
- **ข้อสำคัญ**: jev gate ของการแก้นี้ได้ 0.42 → 0.65 → 0.52 บนคำถามรวม (safe และคงพฤติกรรมเดิม) ซึ่งเป็นคำถามแบบ compound ที่ AGENTS.md ระบุว่าไม่ควรถาม jev; คำถามที่แยกเป็นข้อเดียวได้ 0.96 (ปิดบั๊ก), 0.91 (ผล VAT ที่ครบพฤติกรรมเดิม), 0.09 (cache รั่ว) และข้อ 0.47 (ลบเส้นทาง error เดิมหรือไม่) ยืนยันด้วยการอ่านโค้ดว่าไม่ลบ
- **เทสต์**: `tests/test_vat_address_fallback.py` (ใหม่, 14 เคส), `tests/test_lazada_data.py` (7 เคส), `tests/test_lazada_address_guards.py` (7 เคส) รวม 28 เคส OK; `py_compile` OK (SyntaxWarning `break`/`continue` ใน `finally` ที่บรรทัด ~7745 มีอยู่ก่อนแล้ว ไม่ใช่จากการแก้นี้); ตรวจคุณภาพเทสต์ด้วยการใส่บั๊กกลับ 3 แบบ (cache ผล Excel, cache ตำบลว่าง, นับช่องว่างเป็นมีค่า) เทสต์จับได้ทั้ง 3 แบบ
- **ยังไม่ได้ทำ**: ยังไม่ได้ทดสอบ end-to-end ใน GUI กับ SMCO จริง; ยังไม่มีเลขผู้เสียภาษีตัวอย่างที่ VAT ตอบที่อยู่ไม่ครบมายืนยันบนหน้าจอจริง; การเลือกเส้นทางใน `get_vatinfo_data` เองยังไม่มีเทสต์อัตโนมัติ (ต้องใช้ Tk/DataFrame) ตรวจด้วยการอ่าน diff เท่านั้น

### [ver5.x.x] - 2026-12-09 (ซิงก์ลูกค้าไม่เคยทำงานจริง: อ่านรหัสจาก dropdown ที่มีเครื่องหมาย ×)

- **ปัญหา**: textContent ของ `#select2-memberSearch-container` เริ่มด้วยปุ่มลบ `×` (`select2-selection__clear`) เช่น `×cx200600023450-...` แต่ `sync_selected_customer_record_safe` ใช้ `re.match(r'\s*(C\w+)-')` ซึ่งไม่ match ทำให้ log ขึ้น `sync customer record skipped` ทุกออเดอร์ (พบจากออเดอร์ `261202RKWJEYWP`) ผลคือการซิงก์ชื่อ/branchCode ไม่เคยทำงานจริง
- **แก้**: `functions/customer_name.py` `customer_code_from_label(label)` (ใหม่) ใช้ `re.search(r'^\s*\W*([A-Za-z][A-Za-z0-9]*)-')` รองรับรหัสทุกรูปแบบ (เช่น `C2606251124`, `C000002`, `cx200600023450`, `CX...`) และ `×` นำหน้า; `selected_label_is_ok` ตัด prefix รหัสด้วย pattern เดียวกัน; `autopage_MKII_ver5.x.x.py` `sync_selected_customer_record_safe` ใช้ helper นี้แทน regex เดิม
- **หมายเหตุ**: jev gate ได้ 0.69 (ต่ำกว่าเกณฑ์ 0.80) ผู้ใช้ยืนยันให้แก้ต่อ
- **เทสต์**: `tests/test_customer_hq_select.py` ผ่าน 37 เคส (รวม `TestCustomerCodeFromLabel` 4 เคส); `tests/test_customer_edit_info.py` ผ่าน
- **ผลกระทบ**: หลังแก้ การซิงก์จะทำงานจริงในออเดอร์ที่ไม่ข้าม และอาจบันทึกข้อมูลลูกค้าบน SMCO
- **ยังไม่ได้ทำ**: ยังไม่ได้รันกับ SMCO จริงหลังแก้รอบนี้
- **ข้อจำกัดที่ยอมรับ (ค้างไว้ก่อน)**: ป้ายลูกค้าที่วงเล็บสาขาไม่ครบ เช่น `(สำนักงานใหญ่` หรือ `สำนักงานใหญ่)` จะไม่ถูกเลือก (ไม่เติมวงเล็บให้) และถ้าไม่มีรายการอื่นที่ตรง จะไปเส้นทางเพิ่มลูกค้าใหม่ ผู้ใช้ให้ค้างไว้จัดการทีหลัง
- **หมายเหตุรายการ Lost Data**: รายการ `Z1`–`Z17` (`... (Lost Data)`) ไม่ใช่ลูกค้าที่ใช้งานจริง (ค้นด้วยรหัสแล้วไม่มีผลตอบกลับจาก server) และชื่อไม่ตรงกับออเดอร์จึงไม่ถูกเลือก; `customer_code_from_label` แยกรหัสที่ขีดแรก จึงไม่จำเป็นต้องรองรับรหัสที่มีขีดอยู่ข้างใน

### [ver5.x.x] - 2026-12-08 (ลูกค้าบุคคล (Personal) ไม่ถูกเขียน branchCode 00000; แก้ปุ่มเลือกรายการลูกค้าให้คลิกใน memberSearch; ข้ามการเปิดหน้าลูกค้าเมื่อชื่อ/สาขาถูกแล้ว)

- **ปัญหา 1 (Personal)**: ออเดอร์สาขาย่อยที่คอลัมน์ `รหัสประจำสาขา` ว่าง (ลูกค้าบุคคล) ถูกมองเป็นสำนักงานใหญ่ เพราะ `find_branch("nan")` คืน `สำนักงานใหญ่` ทำให้ sync เขียน `branchCode = 00000` และบันทึก ทั้งที่ควรไม่แตะ branchCode
- **ปัญหา 2 (เลือกรายการผิด)**: `select_cus_name_from_lis` หาชื่อที่ตรงได้ถูกต้อง แต่คลิกด้วย XPath แบบ absolute `/html/body/span/span/span[2]/ul/li[i+1]` ซึ่งไม่ใช่ list ของ `#select2-memberSearch-results` ทำให้วนลูป `No customer found` ไม่รู้จบ
- **แก้**:
  - `functions/customer_name.py` `expected_branch_code(branch_type, effective_branch, shopee_branch_code=None)`: สาขาย่อยที่รหัสประจำสาขาว่าง = Personal คืน `''` (ไม่ใช้ค่า fallback ของ `find_branch`)
  - `autopage_MKII_ver5.x.x.py` `sync_selected_customer_record`: ส่งค่า `รหัสประจำสาขา` ของแถวออเดอร์เข้า `expected_branch_code`
  - `autopage_MKII_ver5.x.x.py` `select_cus_name_from_lis`: คลิก li ด้วย `//ul[@id='select2-memberSearch-results']/li[i+1]` (3 จุด)
  - `functions/customer_name.py` `selected_label_is_ok(label, desired_name, branch_type, effective_branch, shopee_branch_code)` (ใหม่): ตรวจ label หลังเลือกว่าชื่อหลักและวงเล็บสาขาตรงกับออเดอร์
  - `autopage_MKII_ver5.x.x.py` `sync_selected_customer_record_safe`: ถ้า `selected_label_is_ok` เป็นจริง จะข้ามการเปิดหน้าลูกค้า (log `ข้ามการซิงก์หน้าลูกค้า`); ถ้าไม่จริงหรือเช็คไม่ได้ จะซิงก์ตามเดิม
- **ข้อควรทราบ**: ออเดอร์ที่ถูกข้ามจะ **ไม่ตรวจ branchCode** โค้ดตรวจ branchCode ใน `sync_selected_customer_record` ยังคงอยู่ แต่ไม่ถูกเรียกสำหรับออเดอร์ที่ข้าม เป็นการตัดสินใจของผู้ใช้เพื่อความเร็ว และจะหาแหล่งข้อมูลสาขาอื่นมาแทนในภายหลัง
- **เทสต์**: `tests/test_customer_hq_select.py` ผ่าน 33 เคส (รวม `TestPersonalCustomer`, `TestSelectedLabelSkip`, `TestResolverSaveLocator`); `tests/test_customer_edit_info.py` ผ่าน
- **ยังไม่ได้ทำ**: ยังไม่ได้รันกับ SMCO จริงหลังการแก้รอบนี้; การทดสอบกับ SMCO จริงทั้ง 124 เลขผู้เสียภาษีทำได้เพียงบางส่วน (เคสที่ 1 `0105568237297` -> `C2606251124` ผ่านขั้นตอนเลือกและซิงก์แบบ dry-run โดยบล็อกการบันทึก); ยังไม่กดบันทึกลูกค้าใดบน 8989

### [ver5.x.x] - 2026-12-08 (เลือกลูกค้า HQ ผิด + ซิงก์ชื่อ TH/EN และ branchCode หลังเลือกลูกค้า)

- **ปัญหา**: ออเดอร์ 261203VPTRKQPT (ขอใบกำกับสำนักงานใหญ่) เคยเลือกลูกค้า `บริษัท เกษมกิจ จำกัด (โรงแรมเคปภูดู)` เพราะเส้นทาง HQ ของ `select_cus_name_from_lis` คลิกรายการแรกที่มีชื่อบางส่วนและไม่มี `สาขา+เลข 5 หลัก` ทำให้วงเล็บชื่อโรงแรมที่ไม่มีเลขสาขาผ่านไปได้ ลูกค้า `C2512101353` ยังมี Name TH/EN เป็น `บริษัท เกษมกิจ จำกัด ( สำนักงานใหญ่)` (มีช่องว่างในวงเล็บ) และ branchCode `00028` ทั้งที่สำนักงานใหญ่คือ `00000`
- **แก้**:
  - `functions/customer_name.py`: `is_hq_customer_match` / `is_hq_candidate` / `customer_core_key` (เส้นทาง HQ ต้องชื่อหลักตรงเป๊ะ และวงเล็บต้องเป็นสำนักงานใหญ่หรือไม่มีวงเล็บ); `fix_branch_label_spacing` (ตัดช่องว่างทั้งหมดในวงเล็บสาขา); `fix_branch_number_in_name` (เลขหลังคำว่า สาขา ในวงเล็บให้ตรงกับรหัสสาขาที่ออเดอร์ใช้จริง เฉพาะสาขาย่อยรหัส 5 หลักที่ไม่ใช่ 00000); `expected_branch_code` (รับค่า `tax_branch_num`: สำนักงานใหญ่ -> `00000`); `plan_customer_record_fix` (ตั้ง Name EN ให้เท่ากับ TH เสมอ)
  - `autopage_MKII_ver5.x.x.py` `select_cus_name_from_lis`: เส้นทาง HQ ใช้ `is_hq_customer_match` แทน `not re.search(r"สาขา.*?\d{5}")`; เก็บ `desire_raw` ก่อนตัดคำ
  - `autopage_MKII_ver5.x.x.py` `get_customer_name_ready`: หลังคลิกเลือกลูกค้าแล้วเรียก `sync_selected_customer_record_safe()` (ครอบ error, บันทึก `SYNCED` / `SYNC_FAILED`, สลับกลับ tab POS เสมอ)
  - `sync_selected_customer_record` (ใหม่): เปิดหน้าลูกค้าด้วย `get_tabs` / `open_customer_edit_page` / `direct_to_customer_info` (path เดียวกับ `duplicated_cus_name_resolver`), กดแก้ไข, อ่าน `input[ng-model='storeModel.nameTh']` / `nameEn` / `input#branchCode`, คำนวณ changes แล้วบันทึกเฉพาะเมื่อมีค่าต่าง
  - ปุ่มบันทึก: ใช้ relative locator `//div//a[@id='createButton' and @ng-click='save()']` ทั้งใน `sync_selected_customer_record` และ `duplicated_cus_name_resolver` (แทน absolute xpath ที่ชี้ไปยังลิงก์ที่ซ่อนอยู่)
- **ลำดับความสำคัญ**: `tax_branch_num` เป็นค่าที่ออเดอร์ใช้จริง และอาจถูกทับด้วยหมายเหตุลูกค้า (`note_extractor`) ซึ่งเป็นค่าที่ลูกค้ากรอกล่าสุด ส่วนคอลัมน์ `รหัสประจำสาขา` ในตารางเป็นค่าเก่าที่ค้างไว้ จึงไม่ใช้คอลัมน์นี้โดยตรงกับ sync
- **ข้อสำคัญ**: jev gate ของการเขียนข้อมูลลูกค้าอัตโนมัติได้ 0.23 ก่อนผู้ใช้ตัดสินใจให้ทำอัตโนมัติทุกออเดอร์ (ไม่เปลี่ยนเลขในชื่อในรอบนั้น); การเปลี่ยนเลขสาขาในชื่อได้ 0.79 แล้วแคบขอบเขตเป็น 0.95 ก่อนแก้; การใช้ `tax_branch_num` แทนคอลัมน์ค้างเก่าได้ 0.95
- **เทสต์**: `tests/test_customer_hq_select.py` (fake driver; ไม่แตะ SMCO จริง) ผ่านทั้งหมด รวม `TestBeforeAfterReport` (ค่าคาดหวัง / ก่อนเปลี่ยน / หลังเปลี่ยน ของ 4 เคส sync) และ `TestResolverSaveLocator`; `tests/test_customer_edit_info.py` ผ่าน
- **ยังไม่ได้ทำ**: ยังไม่ได้บันทึกค่าใดบน 8989 ยังไม่ได้ทดสอบ end-to-end ใน GUI กับ SMCO จริง; ทดสอบจริงกับ `C2512101353` ทำแบบกรอกค่าในฟอร์มเท่านั้น ยังไม่กดบันทึก
- **ข้อควรทราบ**: กฎตัดช่องว่างในวงเล็บสาขาทำให้ `(สาขา 00006)` กลายเป็น `(สาขา00006)`; เลขสาขาที่อยู่นอกวงเล็บ (เช่น `(โรงแรม ...) สาขาที่ 00001`) ไม่ถูกเปลี่ยน; `note_extractor` ที่ทับ `tax_branch_num` เป็นพฤติกรรมที่ตั้งใจ

### [ver5.x.x] - 2026-12-04 (แก้ที่อยู่ลูกค้า Lazada: ไม่ cache ค่าว่าง VAT, ไม่เลือกรายการแรกเมื่อค่าที่จะเลือกว่าง)

- **ปัญหา**: ค่าตำบล/อำเภอว่างทำให้ `Typed ''` แล้วกด ENTER เลือกรายการแรกใน dropdown ค่า VAT ที่ได้จากเส้นทาง fallback ถูก cache ไว้ใน `self.tax_info` จึงใช้ค่าว่างซ้ำกับออเดอร์ถัดไปที่เลขผู้เสียภาษีเดียวกัน
- **แก้**:
  - `addCustomer('tax_laz')`: cache ผล VAT เฉพาะเมื่อจังหวัด/อำเภอ/ตำบลครบ (`is_complete_tax_address`)
  - `select_li_from_dropdown`: ถ้าค่าที่จะเลือกว่าง จะ raise `AddressDropdownNoMatchError` ก่อนพิมพ์หรือกด ENTER (`is_blank_search_value`) ออเดอร์ auto invoice จะหยุดผ่านเส้นทาง error เดิม
  - `get_res_vatinfo`: ตั้งค่าเริ่มต้น `status` และ `output` ก่อน loop กัน NameError/UnboundLocalError
- **ข้อควรทราบ**: เลขผู้เสียภาษี `0833555001488` ที่ทดสอบได้ผล VAT ครบ (ภูเก็ต/เมืองภูเก็ต/วิชิต/83000) จึงไม่ได้รับผลจากการแก้นี้
- **ข้อสำคัญ**: jev gate ของการแก้นี้ได้ 0.81 (ผ่านเกณฑ์)
- **เทสต์**: `tests/test_lazada_address_guards.py` (7 เคส) และชุด test ที่เกี่ยวข้องผ่านทั้งหมด
- **ยังไม่ได้ทำ**: ทดสอบ end-to-end ใน GUI กับ SMCO จริง; เส้นทางจังหวัดในขั้นแก้ไขที่อยู่ยังกดกรอกตรงๆ โดยไม่ผ่าน `select_li_from_dropdown` (แยกเป็นงานถัดไป)

### [ver5.x.x] - 2026-12-04 (Lazada รหัสไปรษณีย์กลายเป็น '10330.0': ใช้ billingPostCode และ helper normalize_postcode)

- **ปัญหา**: `group_by_order` อ่าน `billingAddr5` ซึ่งมีค่าว่าง ทำให้ pandas อ่านเป็น float แล้ว `astype(str)` ได้ `10330.0` จึงไม่ตรงกับตัวเลือกใน dropdown ของ SMCO. ไฟล์ตัวอย่างยืนยัน: `billingAddr5` ว่าง 472 จาก 1,890 แถว ส่วน `billingPostCode` เป็นจำนวนเต็มครบทุกแถว และตรงกับ `billingAddr5` ทุกแถวที่มีค่า
- **แก้**:
  - `functions/lazada_data.py` (ใหม่): `normalize_postcode(value)` คืนข้อความรหัสไปรษณีย์ (ค่าว่างคืน `''`, `10330.0` -> `10330`)
  - `autopage_MKII_ver5.x.x.py` `group_by_order`: ใช้ `billingPostCode` เป็นรหัสไปรษณีย์ของ Lazada (ถ้าไม่มีคอลัมน์นี้จึงใช้ `billingAddr5` เดิม)
- **ผลต่อพฤติกรรม**: แถวที่ `billingAddr5` ว่างแต่ `billingPostCode` มีค่า (472 แถวในไฟล์ตัวอย่าง) จะได้รหัสไปรษณีย์แล้ว การหาตำบลและการเลือกรหัสใน dropdown ของ SMCO จะทำงานในแถวเหล่านี้ และในโหมดออกใบกำกับอัตโนมัติ ถ้ารหัสไม่มีใน dropdown กระบวนการจะหยุด ผู้ใช้ต้องจัดการเอง (ติดต่อลูกค้าหรือแจ้งฝั่ง DB ให้เพิ่มที่อยู่)
- **ข้อสำคัญ**: jev gate ให้ 0.63 (ต่ำกว่าเกณฑ์ 0.80) ผู้ใช้ยืนยันรับผลข้างต้นแล้วจึงแก้
- **เทสต์**: `tests/test_lazada_data.py` (7 เคส) และ `tests/test_customer_name.py` ผ่านทั้งหมด (16 เคส) จำลองขั้นตอนบนไฟล์ตัวอย่าง: 1,177 ออเดอร์ ไม่มี `.0` และไม่มีค่าว่าง
- **ยังไม่ได้ทำ**: ทดสอบ end-to-end ใน GUI กับ SMCO จริง; `billingPhone` และ `taxCode` ยังใช้ `astype(str)` แบบเดิม (ไฟล์ตัวอย่างนี้ไม่มีค่าว่างในสองคอลัมน์นี้)

### [ver5.x.x] - 2026-12-04 (แยกสูตรชื่อลูกค้าเป็น helper ตาม marketplace; Lazada ไม่แปลชื่อ)

- **เหตุผล**: สูตรชื่อลูกค้าอยู่ inline ในไฟล์หลัก ทดสอบยาก และ Lazada ต่างจาก Shopee (template กลาง). คอลัมน์ `ชื่อผู้ใช้ (ผู้ซื้อ)` แปลไม่ได้แล้ว ส่วน `ชื่อ` มีทั้งไทยและสากลและ NLP ไทยใน SMCO เลือกลูกค้าได้แม่นขึ้น
- **แก้**:
  - `functions/customer_name.py` (ใหม่): `build_customer_name(marketplace, data, masked_name, masked_tel, translate_fn)` และ `skip_translation_for(marketplace)`
  - SHOPEE: พฤติกรรมเดิมทุกประการ (แปล `ชื่อ`; ถ้าพังต่อด้วย `ชื่อผู้ใช้ (ผู้ซื้อ)` + ชื่อ mask + เบอร์)
  - LAZADA: ใช้เฉพาะ `ชื่อ` (ตัดช่องว่างเกินและ zero-width space) ไม่แปล ไม่ fallback ไป `ชื่อผู้ใช้ (ผู้ซื้อ)` ค่าที่ไม่ใช่ string คืนค่าว่าง
  - `autopage_MKII_ver5.x.x.py`: บล็อก inline แทนด้วยการเรียก helper; `cus_name_simplifyer` ข้าม translator เมื่อเป็น LAZADA
- **เทสต์**: `tests/test_customer_name.py` (9 เคส: Shopee เดิม, fallback, Lazada ไม่แปล/ไม่ใช้ username/ค่า NaN, skip เฉพาะ Lazada). รัน `test_customer_name`, `test_name_translator`, `test_tax_name_formatting` ผ่านทั้งหมด (21 เคส)
- **ยังไม่ได้ทำ**: ทดสอบ end-to-end ใน GUI กับออเดอร์ Lazada จริง; `cus_name_simplifyer` ยังกรองอักขระที่ไม่ใช่ ASCII/ไทยเหมือนเดิม ต้องยืนยันว่าชื่อที่เป็นภาษาอื่นยังเลือกใน SMCO ได้

### [ver5.x.x] - 2026-12-04 (issue #7: กดปุ่มเขียวซ้ำหลัง popup ไม่มีเลขบิลต้อง verify ก่อน — strict mode เฉพาะ dev)

- **ปัญหา** (UAT order `1131227000709899`, เป้า 1081 / POS รวม 1080): `#ripCash00` มี `ng-blur` (`calPayment`) ที่เขียนยอด POS ทับตอน Selenium click ทำให้ช่องเสียโฟกัส และใน `final_popup_handler` กรณี popup ไม่มีเลขบิล บอทกด OK แล้วกด `#btnPayment` ซ้ำโดยไม่ verify
- **แก้** (`functions/pos/payment_handler.py`):
  - `POSPaymentHandler(bot, strict_green_button=False)` ค่าเริ่มต้นคงพฤติกรรมเดิม (ไฟล์ LITE ที่ deploy แล้วใช้ `POSPaymentHandler` ตัวเดียวกัน จึงไม่เปลี่ยน)
  - `autopage_MKII_ver5.x.x.py` เปิด `strict_green_button=True`: กดซ้ำผ่าน `_verified_green_retry()` ซึ่ง verify หน้าท้ายก่อนทุกครั้ง กดเฉพาะเมื่อ `all_ok` และแจ้ง GUI พร้อมชื่อช่องที่ไม่ผ่านเมื่อไม่กด
- **ยังไม่ได้ทำ**:
  - `verify_final_page_elements` ยังใช้ Change = 0 เป็นเงื่อนไข (เข้มกว่า ADR-0001 ตัวอักษร จึงคงไว้; ต้องตัดสินเรื่องนิยามกับ ADR)
  - issue #6 (`sale_price` ของแถวใหม่ใน `record_pos_cart_summary_to_excel` ควรเป็นราคาออเดอร์) ยังไม่แก้ เพราะเปลี่ยนการจับคู่แถวและยังไม่ผ่านเกณฑ์ jev
  - การกดเขียวด้วยเมาส์ของคนบนหน้าเว็บ บอทควบคุมไม่ได้
- **ทดสอบ**: `tests/test_final_page_validator.py` คลาส `TestGreenButtonRetryGuard` 5 เคส (Receive 1080 หลัง blur, Change 1.00 ค้าง, ปุ่มซ่อน, ตรงเป้า 1081 กดหนึ่งครั้ง, ค่าเริ่มต้นยังกดซ้ำแบบเดิม) รันจาก root ผ่าน 30/30 ในไฟล์นี้

### [ver5.x.x] - 2026-12-01 (seller voucher ระดับออเดอร์: นับครั้งเดียว และไม่เดาว่าเป็นของ SKU ไหน)

- [X] **[ออเดอร์หลาย SKU ที่มี seller voucher ระดับออเดอร์ถูกหักเข้า SKU สูงสุดโดยไม่มีหลักฐาน]**:
  - **เหตุผล**: voucher ระดับออเดอร์ไม่ได้ระบุว่าเป็นของ SKU ไหน กฎเดิมหักเข้า SKU ที่ยอดสูงสุด ทำให้ expected ของ CO6-011872 เป็น 16,340 แทน 16,390 (ออเดอร์ 261130KJW8AS4F)
  - **หมายเหตุ**: การนำเข้าปัจจุบันส่ง voucher เป็นยอดระดับออเดอร์ ไม่ได้ใส่ในรายการสินค้า ดังนั้นการนับค่าซ้ำข้ามแถวที่เพิ่มไว้เป็นการป้องกันเท่านั้น ไม่ใช่บั๊กที่เกิดจริง
  - **เพิ่มเติม**: log สรุปออเดอร์แสดง seller voucher ระดับออเดอร์ และ expected ราย SKU; ป้ายบรรทัดยอดก่อนหัก voucher แก้ให้ตรงกับค่าที่แสดง
  - **แก้** (`functions/pos/pricing_engine.py` ใน `OrderFinancials.recalculate`): ค่าที่ไม่ใช่ศูนย์เท่ากันทุกแถว (มากกว่า 1 แถว) นับเป็นยอดระดับออเดอร์ครั้งเดียว; SKU เดียวหักเข้า SKU นั้น; หลาย SKU ไม่หักเข้า SKU ใด (ยอดยังหักที่ `final_billing_price` และแจ้งผ่าน S.V.Notice)
  - **เทสต์**: `tests/test_seller_voucher_order_level.py` (5 เคส); `tests/test_seller_voucher_pricing.py` แก้ `test_order_financials_order_level_seller_voucher_fallback` ให้ยืนยันพฤติกรรมใหม่ (ไม่หักเข้า SKU แพงสุด)
  - **ผลเทสต์**: `test_seller_voucher_pricing` เหลือ 2 เคสที่ล้มอยู่ก่อนแล้ว (ตามรายการ pre-existing); `test_final_page_validator` และ `test_preselected_coupon_recommendation` ผ่าน
  - **ข้อจำกัด**: ยังไม่ได้ทดสอบบน SMCO จริงกับออเดอร์หลาย SKU; `test_realtime_ambiguity_and_remark` ล้มจากการ import `functions` ไม่เกี่ยวกับการแก้นี้
  - **เอกสาร**: ADR-0006 (แทนที่ ADR-0005) และ GLOSSARY

### [ver5.x.x] - 2026-12-01 (แปลชื่อลูกค้าด้วย translators/alibaba แทน deep-translator)

- [X] **[แปลชื่อลูกค้าที่ deep-translator โดน rate limit และ googletrans 3.0.0/4.0.2 ใช้ไม่ได้]**:
  - **เหตุผล**: deep-translator ตอบ `TooManyRequests` ทุกคำขอ; googletrans 3.0.0 พังที่ detect; googletrans 4.0.2 คืนข้อความเดิมโดยไม่แปล (ดู issue #5)
  - **แก้**: logic ย้ายไป `functions/name_translator.py` (`translate_name`) ใช้ `translators` 6.0.4 backend `alibaba` (ไม่ต้องใช้ API key) เมธอด `MyApp.translator` เรียก `translate_name` คืนชื่อเดิมเมื่อแปลพังหรือผลว่าง `requirements.txt` เปลี่ยนจาก `deep-translator==1.11.4` เป็น `translators==6.0.4`
  - **เทสต์**: `tests/test_name_translator.py` (6 เคส: ชื่อใช้ได้ไม่เรียกแปล, ชื่อต่างประเทศถูกแปล, error/ผลว่าง/None คืนชื่อเดิม)
  - **ข้อจำกัด**: เป็น endpoint ฟรีที่ไม่เป็นทางการ อาจถูกบล็อก; ชื่อลูกค้าถูกส่งไปยังบริการของ Alibaba ต้องตรวจนโยบายข้อมูลก่อนใช้งานจริง; ทดสอบการแปลจริงกับ Alibaba แล้ว (ชื่อไทย "สมชาย ใจดี" → "Somchai Jaidee") แต่ยังไม่ได้ทดสอบในแอป GUI

### [ver5.x.x] - 2026-11-30 (must-fix จาก review PR #1: ราคาสตางค์, ยอด POS ไม่รู้, .bak, dialog บนเธรด UI)

- [X] **[verify_item_price ตัดสตางค์ทิ้ง]**: `split('.')[0]` ทำให้ "1,234.50" เป็น 1234 แก้เป็นคงทศนิยม (`functions/product_manager.py`) เทสต์: `test_satang_is_kept`
- [X] **[ยอด POS คำนวณไม่ได้ เดิมแจ้งเตือนจากเธรดบอทแล้วให้ผ่าน]**: `check_and_prompt_price_mismatch` ส่งเคสนี้เข้า `prompt_price_mismatch_dialog` ที่รันบนเธรด UI และรอผู้ใช้ตอบ dialog มี `pos_unknown` เพื่อแสดงว่า "คำนวณไม่ได้" แทนตัวเลข (`functions/pos/payment_handler.py`) เทสต์: `test_unknown_pos_total_and_no_sku_opens_dialog_not_messagebox`
- [X] **[.bak ถูกทับด้วยไฟล์เสีย]**: `_commit_with_backup` สำรองเฉพาะเมื่อไฟล์จริงเป็น xlsx ที่สมบูรณ์ (`functions/accel_mode.py`) เทสต์: `test_commit_does_not_overwrite_good_bak_with_corrupt_live_file`
- [X] **[restore ตอนอ่านทับไฟล์ที่กำลังถูกเขียน]**: การอ่านจะคืนค่าจาก .bak เฉพาะเมื่อไฟล์เสียและไม่ถูกแก้ไขมาอย่างน้อย 5 วินาที (`restore_accel_backup_if_corrupt(min_age_s=5.0)`) การบันทึกและ default ไม่เปลี่ยน เทสต์: `test_restore_skipped_for_fresh_corrupt_file_when_min_age_set`, `test_restore_old_corrupt_file_when_min_age_set`
- [X] **[ลบ dead ternary `diff_sign`]**: ค่า diff ถูกส่งไปข้อความตรงๆ อยู่แล้ว

- **ยังไม่ได้ทำ**: ย้อน googletrans/httpcore กลับ (`autopage_MKII_ver5.x.x.py`) ยังไม่ผ่าน jev gate (0.69) รอยืนยันก่อน; ยืนยันพฤติกรรม SMCO ที่ onblur ปรับค่า target กับหน้าจริงก่อนจัดการ `change_disagrees`

### [ver5.x.x] - 2026-11-30 (verify_item_price อ่านราคาจาก textContent เมื่อ .text ว่าง)

- [X] **[Price mismatch จากหน้า Payment: `pos_prices` ว่าง ทำให้ราคาเป็น NOT_FOUND]**:
  - **เหตุผล**: `check_and_prompt_price_mismatch` เรียก `verify_item_price` ตอนอยู่หน้า Payment ซึ่งแถวสินค้าถูกซ่อน (ng-hide) ทำให้ `.text` ของ element ราคาเป็น `''` ทุกแถว เกิด `could not convert string to float: ''` แล้ว `pos_prices = {}` (ขณะที่ `verify_item_qty` อ่าน qty ได้เพราะใช้ `textContent` อยู่แล้ว)
  - **แก้** (`functions/product_manager.py`): เพิ่ม `_read_text(el)` อ่าน `.text` ก่อน ถ้าว่างจึง fallback เป็น `textContent`; ใช้กับ SKU, qty, ราคาใน `verify_item_price` — ถ้า `.text` อ่านได้ผลลัพธ์เหมือนเดิมทุกประการ, XPath และการคำนวณราคา/หารด้วย qty ไม่เปลี่ยน
  - **เทสต์**: `tests/test_verify_item_price_hidden_text.py` (4 เคส: ซ่อนแล้วอ่านจาก textContent, `.text` อ่านได้ไม่เปลี่ยน, qty หารราคาถูก, ว่างทั้งคู่ยังเป็น NOT_FOUND); `test_final_page_validator` (24) และ `test_price_mismatch_summary` (6) ผ่าน
  - **ข้อจำกัด**: ยังไม่ได้ยืนยันกับ DOM จริงของหน้า Payment; fallback ใช้ textContent ซึ่งอาจรวมข้อความที่ซ่อนอยู่ใน element ราคา ต้องตรวจบนเครื่องจริงก่อนปิดงาน
  - **หมายเหตุ**: รันเทสต์ที่พิมพ์ภาษาไทยบน Windows ต้องตั้ง `PYTHONUTF8=1` ไม่เช่นนั้น stdout เป็น cp1252 แล้วเทสต์ล้มด้วย `UnicodeEncodeError` (ไม่เกี่ยวกับโค้ด)

### [ver5.x.x] - 2026-11-24 (Accel Processed_Logs viewer, .bak-safe Accel writes)

- [X] **[Accel: หน้าต่างดู Processed_Logs (อ่านอย่างเดียว)]**:
  - **เหตุผล**: ดูผลการออกบิล (bill_no, price, sn, tracking) โดยไม่ต้องเปิด xlsx ด้วย Excel/LibreOffice ซึ่งเสี่ยงให้ไฟล์เสียและเปิดช้า
  - **แก้**: `functions/accel_viewer.py` (ใหม่) — อ่านด้วย pandas เท่านั้น ไม่เขียนไฟล์ แสดง 9 คอลัมน์, ค้นหาทุกคอลัมน์, คลิกหัวคอลัมน์เพื่อเรียง, โหลดใหม่อัตโนมัติเมื่อ mtime/ขนาดไฟล์เปลี่ยน, แถบเตือนเมื่อ `excel_save_failed`; ลากเลือกช่องแล้ว Ctrl+C คัดลอกเป็นข้อความแยกด้วย tab (ค่าเต็ม ไม่ตัด, รองรับ keycode ของ layout ไทย)
  - ปุ่ม `View` ใน top frame (คอลัมน์ 10) แสดงเฉพาะตอน Accel mode ทำงาน; หน้าต่างไม่ใช้ grab/topmost
  - **เทสต์**: `tests/test_accel_viewer.py` (กรอง/เรียง/คัดลอก/ตัดข้อความ) + smoke บน GUI จริง: คลิกหัวคอลัมน์เรียง, ลากเลือก+Ctrl+C ได้ค่าตรงช่วง, ไฟล์เปลี่ยนแล้วโหลดใหม่, แถบเตือนขึ้น
- [X] **[Accel Excel: สำรอง .bak + ตรวจไฟล์หลังบันทึก + กู้คืนไฟล์เสีย]**:
  - **แก้** (`functions/accel_mode.py`): `_commit_with_backup` — ก่อนแทนที่ copy ไฟล์เดิมเป็น `<ชื่อ>.xlsx.bak`; หลังเขียนถ้า `is_valid_xlsx` ไม่ผ่านจะคืนค่าจาก .bak และถือว่าบันทึกล้มเหลว; `restore_accel_backup_if_corrupt` ตอนโหลดไฟล์ (กรณีโปรแกรมปิดกลางการ copy จะกู้คืนตอนบันทึกรอบถัดไปหรือเปิดไฟล์ครั้งถัดไป); fallback `copyfile` สำหรับ LibreOffice ยังคงเดิม และไม่สร้าง `.bak` ให้ไฟล์ temp ภายใน
  - **แจ้งเตือน**: callback `on_save_failed` (ตั้งจากหน้าหลัก `_on_accel_save_failed`) แสดง messagebox ครั้งเดียวต่อการล้มเหลวหนึ่งช่วง ผ่าน `root.after`; ข้อมูลค้างจะถูกบันทึกในรอบที่สำเร็จถัดไป
  - **เทสต์**: `tests/test_accel_backup_restore.py` (11 เคส); `test_accel_save_atomic` และ test accel อื่นผ่านทั้งหมด (รวม 60 เคส)
  - **ข้อจำกัด**: ถ้าโปรแกรมถูกปิดกลางการ copy ไฟล์อาจค้างครึ่งเดียว ยังไม่ได้ทดสอบกับ LibreOffice/Excel ที่เปิดไฟล์จริงในรอบนี้ (ทดสอบด้วยไฟล์จำลองเท่านั้น)

### [ver5.x.x] - 2026-11-23 (CP viewer responsiveness, non-modal, Thai-layout shortcuts)

- [X] **[CP Pattern Viewer: การค้นหาไม่ค้างแล้ว — row cache]**:
  - **สาเหตุ**: ทุกครั้งที่ผลค้นหาเปลี่ยน `populate()` destroy แล้วสร้าง CTk widget ของทุกแถวใหม่ (CTkFrame + CTkLabel หลายตัวต่อแถว) บน main thread — วัดได้ GUI ค้าง ~0.9 วินาทีต่อการพิมพ์ 1 ตัว และ ~1.1 วินาทีตอนล้างช่องค้นหา (CP Data 123 SKU)
  - **แก้** (`functions/cp_pattern_viewer.py`):
    - เพิ่ม `_CachedRows`: สร้างแถวครั้งเดียว (lazy ตอนแสดงครั้งแรก) แล้วค้นหาด้วย `pack` / `pack_forget` เท่านั้น; `sig` (ค่าของข้อมูลต้นทาง + path) เปลี่ยนเมื่อไรจึงสร้างใหม่ทั้งหมด
    - หน้า SKU list / price list: แถวและเส้นคั่นเป็น `tk.Frame` / `tk.Label` ธรรมดา (`_tk_cell`, `_paint_tk`) แทน CTk; สีแถวคงที่ตามตำแหน่งในลิสต์เต็ม และ `configure` เฉพาะตอนสีเปลี่ยน
    - หน้า pattern detail: การ์ด (มีช่องแก้ไข) cache ด้วย — แก้ค่าที่ยังไม่บันทึกแล้วค้นหาไม่หาย; เลข "No. n" อัปเดตตามลำดับที่แสดงผ่าน `on_shown` และปุ่มลบใช้เลขล่าสุด
  - **ผลวัด** (UI จริง, CP Data 123 SKU): พิมพ์ตัวแรก 0.88s → ~0.14s; พิมพ์ตัวต่อไป ~0.9s → ~0.01s; ล้างช่องค้นหา 1.15s → ~0.34s (ที่เหลือคือ Tk วาด 123 แถวพร้อมกันครั้งเดียว — ยังไม่ทำ virtualization)
  - **เทสต์**: `test_cp_pattern_viewer_sort_search` + `test_cp_pattern_complete` 30/30 OK; smoke บน GUI: price list ค้นไม่พบ → `แสดง 0/1` และล้างกลับได้; detail: แก้ค่าในการ์ดแล้วค้นหา/ล้าง ค่ายังอยู่, ข้อความ "ไม่พบแถวที่ค้นหา" ขึ้นถูกต้อง
- [X] **[CP Pattern Viewer: หน้าต่างไม่บล็อกหน้าหลัก]**:
  - **สาเหตุ**: CP Patterns (SKU list / price list / pattern detail) ตั้ง `grab_set()` และ `-topmost` ทำให้หน้าต่างหลักคลิกไม่ได้จนกว่าจะปิด
  - **แก้**: เอา `grab_set()` (ทั้ง 3 constructor และใน `_focus_existing_view`) และ `-topmost` ออก — เป็นหน้าต่างปกติ ทดสอบ: เปิดค้างไว้แล้ว paste ในช่องออเดอร์หน้าหลักได้; `root.grab_current()` = None
  - **หมายเหตุ**: หน้าต่าง "Data Source" ตอนเปิดแอปยัง modal (`grab_set`) ตามเดิม ไม่เกี่ยวกับ CP viewer
- [X] **[Shortcut Ctrl+X/C/V/A ใช้ได้กับแป้นภาษาไทย และทุกหน้าต่าง]** (`autopage_MKII_ver5.x.x.py`):
  - **สาเหตุ**: `_onKeyRelease` (จับ shortcut ตาม keycode แล้วส่ง `<<Paste>>` ฯลฯ เมื่อ keysym ไม่ใช่ตัวอังกฤษ) ผูกไว้กับ `root` เท่านั้น และอยู่ใน `if __name__ == "__main__"` — `CTkToplevel` (CP Patterns, popup ต่างๆ) ไม่ได้รับ event เพราะ bindtags ไม่มี `.` ของ root
  - **ตรวจแล้ว**: รหัส VK ของแป้นไทยตรงกับอังกฤษ (`VkKeyScanExW`: C=0x43, V=0x56, X=0x58, A=0x41) จึงไม่ใช่ปัญหาที่ keycode
  - **แก้**: ย้าย `_onKeyRelease` เป็นระดับ module, ผูกด้วย `self.root.bind_all("<Key>", _onKeyRelease, add="+")` ใน `_setup_smart_scroll`; ลบ binding ซ้ำที่ root และ `UserAccount.subwindow` (กัน paste ซ้ำสองครั้ง)
  - **ทดสอบ**: CP window keysym อังกฤษ/ไทย paste ได้ครั้งเดียว; หน้าหลักเช่นกัน
- [X] **[เครื่องมือทดสอบ GUI — `.claude/skills/run-autopage-mkii/`]** (ไม่กระทบตัวแอป): `driver.py` รันแอปจริงใน process เดียว + control socket (`serve` / `send`), รองรับ attach browser 8989 ที่ login แล้ว (`--chrome-port 8989`), แยก keyring service (`AutoSamaticMKII-driver`), auto-answer messagebox (default No), watchdog dump stack, คำสั่ง `exec` สำหรับ script หลายบรรทัด

- **ผลเทสต์ทั้งชุด**: 263 ผ่าน / 9 ไม่ผ่าน — 6 เทสต์ (final_page_validator, order_leak_guard, seller_voucher_pricing) และ 3 เทสต์ (test_baseurlfinder) ไม่ผ่านเหมือนก่อนการแก้ครั้งนี้ (ตรวจ 6 เทียบกับ backup ก่อนแก้ shortcut แล้ว)
- **ยังเหลือ**: ล้างช่องค้นหา ~0.34s (วาดหลายร้อยแถว) — ถ้า CP Data โตมากอาจต้อง virtualization; ยังไม่ได้ทดสอบ CP Data ขนาดใหญ่ และการเรียงหลายการ์ดในหน้า pattern detail บน GUI จริง

### [ver5.x.x] - 2026-11-20 (debounce)

- [X] **[CP Pattern Viewer: debounce ช่องค้นหา]**: `_make_search_bar` debounce ~150ms (`after`/`after_cancel`) + bind `<<Paste>>`/`<<Cut>>`/`<Return>` (Enter = flush); `_cancel_pending_debounce()` ที่ต้น `populate()` ทั้ง 3 หน้ากัน render ซ้ำ; tests 21/21 OK, py_compile OK

### [ver5.x.x] - 2026-11-20

- [X] **[SKU: ตรวจ/แก้ SKU ผิดรูปแบบก่อนเริ่มออเดอร์ + popup แก้ในโหมด manual]**:
  - **สาเหตุ**: `correct_sku_pattern()` เดิมแค่ split `+` แล้ว `zfill(6)` — SKU ที่กรอกเลขเกิน 6 หลัก (เช่น `SP2-0017134`) หลุดเข้า flow ต่อโดยไม่เตือน และ parse พลาดเมื่อมีอักขระแปลก (เลขไทย, dash หลายแบบ, zero-width space) หรือ SKU ติดกันไม่มีตัวคั่น
  - **แก้** (`autopage_MKII_ver5.x.x.py`):
    - **parser**: เพิ่ม `parse_sku_pattern()` คืน `(valid, bad)` — normalize ด้วย `NFKC`, แปลงเลขไทย, รวม dash (`-`/`−`/`–`/`—`) และตัด zero-width/BOM, ใช้ `_SKU_RE = ([A-Za-z]{2}[A-Za-z0-9]{0,5})-([0-9]+)`; เลขหลัง `-` เกิน 6 หลัก → `bad` (ไม่ตัด/ไม่เดา), ไม่เกิน → `valid` + `zfill(6)`
    - **backward-compat**: `correct_sku_pattern()` คงคืน `list` เหมือนเดิม (wrapper เรียก `parse_sku_pattern`) เพราะ caller ในโมดูลร่วม (`functions/pos/pricing_engine.py`, `functions/product_manager.py`, `functions/order_display_manager.py`, `functions/accel_mode.py`) คาดหวัง list
    - **validate ก่อนออเดอร์**: `_validate_and_fix_order_skus()` ถูกเรียกใน `_order_search_internal()` หลังตั้ง `filter_data`/`target_row` ก่อนสร้าง `raw_items`
      - `is_auto_invoice_mode` → เจอ SKU ผิด = `raise ValueError` ทันที (order failed)
      - manual → popup: บอก SKU ที่ผิด + `เนื่องจาก <เหตุผล>` + ช่องใส่ค่าใหม่ + radio (`แก้เฉพาะ order ปัจจุบัน` / `แก้ SKU ที่เหมือนกันทั้งหมด`) + ปุ่ม Y/N
    - **popup thread-safe**: `_ask_sku_fix()` เรียก `_build_sku_fix_popup()` ผ่าน `self.root.after(0, ...)` + `threading.Event` (validate ทำงานใน worker thread), popup เป็น `CTkToplevel` + `grab_set()` + `wait_window()`
    - **แทนค่า**: `_replace_sku_token()` ใช้ `str.replace(..., case=False, regex=True)` บน `data_frame` (scope `order` = AND ด้วย `หมายเลขคำสั่งซื้อ`, scope `all` = ทุก order) แล้ว recompute `filter_data`/`target_row`; token ซ้ำใน order เดียวกันถามครั้งเดียว
  - **เทสต์**: `sku_compat_test.py` (pricing_engine `variant in div_text` + wrapper คืน list + valid/bad split + None/ค่าว่าง) และ `sku_wiring_test.py` (scope order/all, N, auto_inv raise, multi-SKU, lowercase) ผ่านทั้งหมด; `py_compile` OK
  - **หมายเหตุ**: แก้เป็น in-memory (`self.data_frame`) เท่านั้น ไม่เขียนกลับไฟล์ xlsx ต้นฉบับ; ถ้ารัน accel_mode + manual แบบไม่มีคนเฝ้า popup จะบล็อกรอ (ควร gate เป็น raise ถ้าเป็นงาน unattended)

### [ver5.x.x] - 2026-11-14

- [X] **[CP Pattern Viewer: เรียงลำดับคอลัมน์ + ช่องค้นหา + ลบปุ่ม ✕ ซ้ำ]**:

  - **สาเหตุ**: หน้าต่าง CP Patterns ทั้ง 3 หน้า (SKU list / price list / pattern detail) ไม่มีตัวเรียงลำดับและช่องค้นหา ต้องไล่ดูมือเวลา SKU เยอะ (ตอนนี้ 123 รุ่น) และหัวตารางมีปุ่ม ✕ ซ้ำกับ X ของ title bar Windows (มี 2 จุดปิดหน้าต่าง)
  - **แก้** (`functions/cp_pattern_viewer.py`):
    - **เรียงลำดับ**: หัวตารางคลิกได้ทุกคอลัมน์ (คลิก = asc, คลิกซ้ำ = desc, คลิกคอลัมน์อื่น = คอลัมน์ใหม่ asc) พร้อมลูกศร ▲/▼ บอกทิศทาง — หน้า SKU: sku/complete/prc patterns, หน้าราคา: price/complete/patterns (เรียงตัวเลขจริง ไม่ใช่ lexical), หน้า pattern: strip เรียง No./CP-DC/start/end/oc/dc (ค่าว่าง/แปลงค่าไม่ได้ = ท้ายสุดทั้ง asc/desc, No. = ตามตำแหน่งไฟล์)
    - **ค้นหา**: แถบค้นหาใต้หัวตารางทุกหน้า — หน้า 1-2 ค้น substring ในค่าใดก็ได้ของแถว (ราคารับทั้งแบบมี/ไม่มี comma), หน้า 3 ค้นทุก field ใน `EDITOR_COLS` (รวม remark ไทย และวันที่ dd/mm/yyyy) — footer แสดงจำนวนที่เจอ/ทั้งหมด และข้อความ "ไม่พบ…" เมื่อ search ไม่แมตช์
    - **ลบปุ่ม ✕** บนหัวตารางของทั้ง 3 หน้า (ใช้ X ของ title bar จุดเดียว)
  - **เทสต์**: เพิ่ม `tests/test_cp_pattern_viewer_sort_search.py` (17 เคส: filter/sort 3 หน้า + empty-last + numeric sort) — รันรวมกับ `test_cp_pattern_complete` 26/26 OK; GUI smoke เปิดจริง 3 หน้าต่าง + จำลองคลิก sort (▲/▼ สลับจริง) + ค้นหากรองได้/ไม่พบข้อความครบ ผ่านทั้งหมด
  - **หมายเหตุทดสอบ GUI**: `event_generate` ของ Tk ไม่ fire synthetic `<KeyRelease>` (ต้องเช็ค binding ผ่าน `entry._entry.bind()` แล้วเรียก populate ตรงๆ) และ window ที่ `grab_set()` ค้างจะ redirect event ของหน้าต่างอื่นไปหาตัวเอง — ก่อนจำลอง event ข้ามหน้าต่างต้อง `grab_release()` + `update()` ก่อน
- [X] **[CP Pattern Viewer: ไม่ต้องโหลด xlsx ใหม่ทุก keystroke — cache ฝั่งอ่าน]**:

  - **สาเหตุ**: ทุกพิมพ์ค้นหา/คลิกเรียงเรียก `populate()` ซึ่งเดิมบังคับอ่านใหม่ทั้งไฟล์ — หน้า 1 `_force_reload_cp` (reset mtime แล้ว `pd.read_excel` ใหม่ + `summarize_cp_data` ~600ms), หน้า 2-3 `read_cp_rows` (openpyxl อ่านทั้งไฟล์ ~57ms) → พิมพ์ค้นหาแต่ละตัวอักษรหน่วง
  - **แก้** (`functions/cp_pattern_viewer.py`) — filter/sort ยังทำใน memory ฝั่ง UI ล้วน ไม่แตะ xlsx เขียน/เรียงอยู่แล้ว ที่แก้คือฝั่ง "อ่าน":
    - หน้า 2-3: `_read_rows_cached` — cache rows ด้วย mtime+size ของไฟล์ (`_sku_price_rows` คัดลอก dict ก่อนติด `_price` cache จึงไม่เปื้อน), ไฟล์เปลี่ยน (บอทเขียน/บันทึกจาก viewer) ค่อยอ่านใหม่
    - หน้า 1: เปลี่ยนจาก `_force_reload_cp` เป็นเรียก `reload_cp_df_if_modified()` ตรงๆ (mtime guard ของ app มีอยู่แล้ว) + `_summarize_cached` (key = df identity + path + mtime — เก็บ df ไว้ใน cache กัน id ถูก reuse หลัง gc; in-place ที่ pricing_engine `.loc[...] =` นั้นมาพร้อมเขียนไฟล์ → mtime เปลี่ยน → cache self-invalidate)
    - `_force_reload_cp` (ตอนบันทึก/เพิ่ม/ลบจาก viewer) clear ทั้ง 2 cache → อ่านใหม่ทันทีตามเดิม
  - **ผลวัด**: rows อ่าน 57.7ms → 0.75ms (cache hit), summarize 601ms → 0.2ms — keystroke ตอน warm รวม ~1ms + stat เดียว
  - **เทสต์**: เพิ่ม 4 เคสใน `tests/test_cp_pattern_viewer_sort_search.py` (อ่านซ้ำไม่ยิง openpyxl ซ้ำ / cache ไม่โดน `_price` เสีย / force clear cache / summary cache รอจน df หรือ mtime เปลี่ยน) — 30/30 OK, GUI smoke ผ่าน
  - **ยังไม่สมบูรณ์**: พิมพ์ค้นหายังค้างเป็นบางจังหวะ — ทุกตัวอักษรยังรัน `populate()` (กรอง+เรียง+สร้าง widget ใหม่ทั้งแผง) บน main thread เดียวกับ input ไม่ได้แยกงานกัน (ดู backlog: debounce/throttle หรือแยก thread)

### [ver5.x.x] - 2026-11-13

- [X] **[Conflict Resolver CASE 2: บอทกดเลือกคูปองเองทั้งที่ `cp_name` ยังว่าง]**:

  - **สาเหตุ**: flow `diff < 0` ที่เจอ ≥2 candidate (สูตรจากตาราง + คูปองสดบน SMCO) เข้า CASE 2 แล้ว scoring เลือกผชนะออกมา "ดำเนินการออกบิลต่อด้วย chosen_cand โดยไม่อุดตัน" ทันที — ไม่มี gate หยุดเหมือน CASE 1 (ฟังก์ชัน `_raise_ambiguous_cp_guide` มีอยู่ในไฟล์แต่ไม่เคยถูกเรียก) ทำให้คูปองที่ยังไม่ยืนยันในตารางถูกกดใช้เองตอนออกบิล
  - **แก้** (`functions/pos/pricing_engine.py`): เพิ่ม gate ก่อนเรียก `apply_chosen_pricing_candidate` — ถ้า `admin_cand is None` และ `chosen_cand.source == "SMCO"` (พบสดๆ บน SMCO ยังไม่ยืนยันใน cp_data) ให้ log เตือนแล้วเรียก `_raise_missing_cp_guide` หยุดออเดอร์เพื่อให้ Admin ยืนยันเหมือน CASE 1 (บันทึก suggested_cp ไว้ก่อนแล้วตามเดิม) — ผู้ชนะที่เป็นสูตรยืนยันแล้ว (TABLE), Admin อนุมัติผ่าน conflict_resolver, สัญญาณ bypass, หรือ candidate ที่มีเฉพาะ OC/DC (ไม่กดคูปอง) ยังออกบิลต่อตามเดิม
  - **เทสต์**: อัปเดต `tests/test_realtime_ambiguity_and_remark.py::test_ambiguity_detection_halts_order_when_multiple_recipes_found` ให้ตรงพฤติกรรมใหม่ (raise ValueError + record suggested + ไม่ apply) — ไฟล์นี้จากเคย fail 1 เคส (pre-existing) ตอนนี้ 13/13 ผ่าน; ชุด related 83/83 OK, `test_cp_pattern_complete` ผ่าน; เหลือแค่ pre-existing เดิม `test_seller_voucher_pricing` (2) + `test_cp_date_auto_correction` (loader)
- [X] **[cp_data: `last_order_id` / `last_used_cp` / `last_actual_price` ไม่ตรง `sale_price`]**:

  - **สาเหตุ**: `record_pos_cart_summary_to_excel` มี fallback จับคู่แถวหลวม 2 ชั้น — ชั้นที่ 2 จับด้วยราคา expected และชั้นที่ 3 จับเฉพาะ sku / ราคาใกล้สุดที่สุด ทำให้ history ของบิลราคาหนึ่งถูกเขียนลงแถวราคาอื่น (เช่น บิล 6503 ลงแถว 6453 ของ `MNL-002404`) ทำให้ suggest ไม่ชัดว่าใช้กับราคาไหน; ฝั่ง GAS push ก็มี `row_m = sku only` fallback เติมค่า `cp_name`/`oc`/`suggested_*` จากแถวผิดราคาเข้า payload (ข้อมูลจริง 5 จาก 63 แถวไม่ตรงกัน)
  - **แก้** (`functions/pos/pricing_engine.py`): local — เขียนเฉพาะแถว `sku` + `sale_price ≈ act_price` (±0.05, คง mp/cp refine) ตัดทั้ง 2 fallback, ไม่เจอแถวตรงราคา -> สร้างแถวใหม่ตามราคาบิล (ตรงกับ `gas_backend.js` ที่บังคับ price match + `appendRow` อยู่แล้ว ไม่ต้องแก้); GAS push — ตัด `row_m = sku only` ไม่ให้ prefill จากแถวผิดราคา; เพิ่ม guard `act_price > 0` ทั้ง 2 เส้นทาง กันสร้าง/เขียนแถว `sale_price=0` ขยะ (แบบ `COA-002069`)
  - **ข้อมูลเดิม**: ย้าย history 4 แถวไปแถวราคาบิลจริง (3144 / 6503 / 6897 / 11425) และแก้ `COA-002069` `sale_price` 0 → 3000 — ตรวจซ้ำแล้วเหลือ 0 แถวไม่ตรง (backup: `tables/cp_data_backup_20261113_173151.xlsx`)
  - **เทสต์**: เพิ่ม 3 เคสใน `tests/test_coupon_date_suggestion.py` (ราคาบิลต่าง -> สร้างแถวใหม่ไม่แตะแถวเดิม / ไม่ prefill แถวผิดราคาเข้า GAS payload / ราคา 0 -> ข้ามทั้งเขียนและ push) — รันผ่านทั้งชุด 34/34, suites ที่เกี่ยวข้อง 49/49
- [X] **[Suggest ปนกัน: โน้ตบอท "ยิงต่ำกว่า … (auto-suggest)" ถูก propagate ไปยังหลายแถว]**:

  - **สาเหตุ**: `resolve_multi_coupon_info` step 3 ดึง `suggested_remark` จากแถวแรกใน `cp_df` ที่แมตช์รหัสคูปอง (`cp_name` / `suggested_cp` / `last_used_cp`) มาใช้เป็น remark ของคูปอง — โน้ตบอทที่เขียนลงแถว SKU เดียวจึงกลายเป็น "remark ของคูปอง" แล้วถูกเขียนซ้ำลงทุกแถวที่ใช้คูปองเดียวกัน (ผ่าน `record_pos_cart_summary_to_excel` และ GAS push) แถมไม่เคยถูกล้าง เพราะ `extract_target_price_from_text` ส regex ไม่เจอ ("ยิงต่ำกว่า 19.00" ไม่มีคำว่า "ราคา…") → guard ล้าง remark ขัดแย้งราคาข้ามไปหมด แถวที่ราคาตรง default อยู่แล้วจึงยังโดนปน
  - **แก้** (`functions/pos/pricing_engine.py`): เพิ่ม `strip_bot_auto_suggest_note()` ตัดเฉพาะส่วนโน้ตบอทออกจาก remark (เก็บส่วนคูปองจริงไว้ เช่น "promotion …") แล้วใช้ใน step 3 — เลือกแถวที่ remark มีเนื้อหาจริงหลังตัดโน้ตก่อน และถ้าโน้ตบอททำให้ค่าว่าง จะไม่ทับ remark จริงจากข้อมูลคูปองที่มีอยู่แล้ว
  - **ข้อมูลเดิมใน `tables/cp_data.xlsx`**: 55 แถวมีโน้ตนี้ — genuine 6 แถว (เลขในโน้ตตรงกับ oc/suggested_oc) vs ถูก propagate 49 แถว (รอเคลียร์ — ดู backlog)
  - **เทสต์**: เพิ่ม `tests/test_coupon_date_suggestion.py::test_resolve_multi_coupon_info_ignores_bot_auto_suggest_note` (5 เคส) — รันผ่านทั้งชุด 31/31, suites ที่เกี่ยวข้อง 45/45 (`test_accel_multi_qty_sn` 7/7 ยังผ่าน)

### [ver5.x.x] - 2026-11-12

- [X] **[Accel fill multiple: ไม่กด ok หลังตรวจสอบ sn]**:

  - **สาเหตุ**: หลังกด Verify โค้ดเข้าเส้นทาง "แถวสีแดง" แล้วเก็บ failed_rows ref ไว้ข้ามรอบ — Angular re-render หลังติ๊ก checkbox ทำให้ element เดิม stale exception หลุดออกจากฟังก์ชัน (accel_fill_sku ไม่ได้ catch) จึงไม่มีทางไปกด OK
  - **แก้**: แถวสีแดง: วนตาม index แล้วค้น element ใหม่ทุกครั้ง + retry 3 รอบ ไม่ถือ ref ข้ามรอบ (accel_mode.py:1362)
    แถวสีแดงต้องคงอยู่ 3 วินาทีจึงถือว่า fail จริง — แถวสีชั่วคราวหลัง Verify จะไม่แย่งทางจากปุ่ม OK อีก (accel_mode.py:1272)
    ปุ่ม OK: ค้นใหม่ + retry 3 ครั้ง ถ้าล้มเหลวจะวนลูปใหม่แทนที่จะ raise (accel_mode.py:1316)
    ป้องกัน stale รอบ polls verify/OK, การเช็ค modal, ค้นช่อง input ว่าง, เช็ค class ปุ่ม Serial
    ตัด SN จาก Excel เฉพาะแถวที่ติ๊ก checkbox สำเร็จแล้วเท่านั้น กันแถวแดงค้างใน Modal

### [ver5.x.x] - 2026-11-11

- [X] **[Accel Excel: error `File is not a zip file` ตอนบันทึกผลลัพธ์]**:

  - **สาเหตุ**: `_save_df_to_excel()` เขียนทับไฟล์จริงโดยตรง (`pd.ExcelWriter(..., mode='a')` และ `wb.save(path)` เปิดไฟล์ด้วย `'wb'`) จึงมีช่วงที่ไฟล์บนดิสก์ถูก truncate/เขียนค้างครึ่งเดียว ขณะที่ thread อื่นอ่านไฟล์เดียวกัน หรือ `_apply_excel_formatting()` (เขียนทั้งไฟล์ซ้ำหลังทุก save) กำลังโหลด/บันทึกทับอยู่ ทำให้ `zipfile` โยน `BadZipFile: File is not a zip file` (จำลองซ้ำได้: เขียนแบบเดิมพร้อมอ่านพร้อมกันเกิด error 1,930 ครั้ง)
  - เขียนแบบ atomic: สร้างไฟล์ชั่วคราวในโฟลเดอร์เดียวกัน → `os.replace()` พร้อม retry 150 ms ทำให้ผู้อ่านเห็นได้แค่ไฟล์เก่าหรือไฟล์ใหม่ที่สมบูรณ์ ไม่มีทางเห็นไฟล์ที่เขียนค้างครึ่งเดียว
  - **Fallback สำหรับไฟล์ที่ถูกเปิดค้าง (LibreOffice/Excel)**: Windows ไม่อนุญาตให้ rename ทับไฟล์ที่มีโปรแกรมอื่นเปิดอยู่ แต่ยังเปิดให้เขียนทับได้ → ถ้า `os.replace()` โดน PermissionError จะ `shutil.copyfile()` เขียนทับโดยตรงต่อทันที (ตรงกับพฤติกรรมเดิมที่ใช้ได้ตอนเปิดไฟล์ค้าง) ทำให้บันทึกผลออเดอร์ต่อได้โดยไม่ต้องปิด LibreOffice
  - เพิ่ม `_serialized_accel_access` + `_ACCEL_FILE_LOCK` (RLock) ครอบ read-modify-write ของ `record_failed_order()`, `record_completed_order()`, `_record_to_processed_logs()`, `_update_price_mismatch_summary()`, `reload_accel_file_if_modified()` และ `deduct_accel_file_data()` แก้ปัญหา lost update เมื่อบันทึกหลายชีตพร้อมกัน
  - เพิ่ม `is_valid_xlsx()` ตรวจก่อนเปิด/บันทึก: ถ้าไฟล์เสียอยู่แล้วจะไม่ถูกเขียนทับ (ข้อมูลเดิมไม่หาย) และ log error หลักครบถ้วน (เดิม `except Exception as e` กลืน error หลัก เหลือแต่ error ของ fallback)
  - `_save_df_to_excel()` คืนค่า `bool` และตั้ง `excel_save_failed` ถูกต้อง: caller ไม่พิมพ์ "success" ปลอม, fallback ด้วย openpyxl ปิด workbook ใน `finally` และคงลำดับชีตเดิม, ไม่เหลือไฟล์ `.~accel_*.xlsx` ค้าง
  - เพิ่ม `tests/test_accel_save_atomic.py` (8 เคส: atomic save, ไฟล์เสียไม่ถูกทำลาย, rename โดนบล็อกแล้ว fallback เขียนทับ, ไฟล์ถูกล็อกสนิท, fallback, concurrency/lost update)
- [X] **[CP Pattern Viewer: เงื่อนไข complete / scroll / singleton window]**:

  - `_row_complete()` นับ `cp_name = "NONE"` เป็นวิธีลดที่ถูกต้อง (ไม่มีคูปอง ใช้ OC/DC แทน) และนับเฉพาะแถวที่มีวิธีลด **และ** มี `usage_start_date` + `usage_end_date` ครบ (complete 3 → 9 แถวใน `tables/cp_data.xlsx`)
  - ป้าย complete/incomplete อัปเดตทันทีหลังกดบันทึก (`_save_pattern_with_remark(..., state_lbl=...)`)
  - mouse wheel เลื่อนเฉพาะ `CTkScrollableFrame` ของหน้าต่างที่ pointer อยู่ ผ่าน `winfo_containing()` + `return "break"` ไม่ให้ handler `bind_all` ของแอปหลักไปเลื่อน canvas ผิดหน้าต่าง
  - หน้าต่าง SKU list / price list / pattern เป็น singleton ต่อ key (`("sku_list",)`, `("price_list", SKU)`, `("pattern", SKU, price)`) เปิดซ้ำจะ focus หน้าต่างเดิมแทนการสร้างใหม่
  - เพิ่ม `tests/test_cp_pattern_complete.py` (9 เคส)

### [ver5.x.x] - 2026-11-10

- [X] **[ทำ gui cp_data management]**:
  - **สร้าง**: สร้าง gui ครบ 3 หน้า แต่ยังไม่ได้เทสว่าดีจริงไหม

### [ver5.3.0] - 2026-11-05

- [X] **[Final Page PO No. Fill Race / Dynamic Payment Input Lookup]**:
  - **สาเหตุ**: หน้า Payment ยังไม่มี input PO No. จนกว่าจะกดช่องทาง `SHOPEE` แล้ว `addPaymentType()` สร้าง payment row ผ่าน server แบบ async ทำให้ `find_element("//input[@id='textbox81037000102']")` ที่รันทันทีหลังคลิกเจอ `NoSuchElementException` และค่า PO No. ไม่ถูกกรอก
  - เพิ่ม `_find_payment_input()` ใน `functions/pos/payment_handler.py` ค้นหา input จาก Angular `inputCode` (`IP005` = PO No., `IP002` = Customer Name) และรอ element สูงสุด 6 วินาที แทนการยึด id ที่ถูกสร้างใหม่ทุกครั้ง
  - ใช้ helper นี้กับ PO No., Customer Name, `verify_final_page_elements()` และ `_recover_missing_elements()` โดยยัง fallback ไปใช้ id เดิม (`textbox81037000102` / `textbox81037000101`) หากอ่าน Angular scope ไม่ได้
  - เพิ่ม guard กด payment channel เฉพาะเมื่อหน้ายังไม่มีช่อง PO No. ป้องกันการกดซ้ำจนเกิด payment row ซ้ำและ popup `Save Failed: Batch update returned unexpected row count`
- [X] **[WebDriver Reconnect: Refresh Cached Driver on All Components]**:
  - **สาเหตุ**: `reconnect_driver()` สร้าง driver ใหม่แล้วอัปเดตแค่ `AutoAddProduct` / `ProductManager` แต่ component อื่นที่ cache `self.driver = bot.driver` ไว้ตอน `__init__` (`MarketplaceScraper`, `POSPaymentHandler`, `POSPricingReconciler`, `SMCOFormHandler`, `CustomerModalTestHandler`) ยังชี้ไปที่ chromedriver port เก่า ทำให้ reconnect ขึ้นสำเร็จแต่รอบถัดไปยิง connection refused ซ้ำ (อาการ "ต่อติดแต่บอทไม่ทำงาน")
  - เพิ่ม `_refresh_cached_driver()` ใน `functions/browser_manager.py` สแกน instance attributes ของ bot แล้วสลับ `driver`, `wait50`, `wait5`, `wait`, `network_capture` ที่ยังอ้าง old driver ไปเป็น session ใหม่ก่อนเรียก `get_tabs()`

### [ver5.3.0] - 2026-11-04

- [X] **[Payment Mismatch Dialog Order Context & Your Turn Status]**:
  - เพิ่มเลข Order ใน dialog โดยตรวจให้ตรงกับ `filter_data` ของ order ที่กำลังทำ เพื่อป้องกันการแสดงเลขจาก order เก่า
  - เมื่อตรวจพบว่ากลับมาหน้าแรก POS แล้วหลังปิด dialog หรือกดย้อนกลับ ให้รีเซ็ต `is_bot_browser_busy` เพื่อแสดงสถานะ **Your Turn** สีเขียว
- [X] **[Shopee Shipping Charge Validation & Lazada Exclusion]**:
  - ตรวจ `SV0-000101` ในฐานะรหัสค่าขนส่ง โดยเทียบการมีอยู่และยอดบน POS กับ `ค่าจัดส่งที่ชำระโดยผู้ซื้อ` ของ order ปัจจุบันจาก `filter_data`; แจ้งกรณีไม่พบรหัสหรือยอดไม่ตรง
  - ตรวจค่าส่งนี้เฉพาะ Shopee ซึ่งเป็น marketplace ที่เพิ่มค่าขนส่งลง POS; Lazada ไม่ต้องมี `SV0-000101` และไม่แจ้งเตือนเมื่อไม่มีรหัสนี้

### [ver5.3.0] - 2026-11-03

- [X] **[Bot life cycle when using Accel file in normal mode]**:
  - **Bot stop working when no sn accroding to ordered SKU**: แก้บัคเนื่องจากมีการตัด order ออกเป็น "จบการทำงาน" เมื่อไม่มี SN ที่ใช้ได้ ใน manual mode ซึ่งจริงๆแล้ว manual mode มันไม่ควรตัดจบแต่ควรไปต่อด้วย user แบบ manual ส่วนการตัดจบมันเปน พฤติกรรมของ auto_inv mode เท่านั้น

### [ver5.3.0] - 2026-10-22

- [X] **[Dual-Source CP Data: Pure Local vs GAS Sync Toggle Switch Architecture]**:

  - **Dynamic Toggle Switch UI**: เพิ่มสวิตช์ `CTkSwitch` สำหรับสลับโหมดการทำงานระหว่าง **Pure Local (ออฟไลน์ 100%)** และ **GAS Sync (Cloud Google Sheet)** ไว้ที่แถวเดียวกับ `CP Data` (`self.cp_file_frame` คอลัมน์ 3 ถัดจากปุ่ม "open")
  - **Default Local-Only Safety**: เมื่อเปิดโปรแกรม สถานะเริ่มต้นของสวิตช์จะเป็น **OFF** เสมอ (`is_gas_sync_enabled = False`) เพื่อความปลอดภัยสูงสุดและป้องกันการยิง API คลาวด์โดยไม่ตั้งใจ
  - **Zero Network Pure Local Mode**: เมื่อปิดสวิตช์ (`enable_gas_sync = False`):
    - `fetch_from_gas()` และ `fetch_conflict_resolver_gas()` จะคืนค่าเป็น DataFrame ว่างเปล่าทันทีโดยไม่สร้าง HTTP GET request (0 latency, 0 network activity)
    - `push_record_to_gas()` และ `push_conflict_record()` จะข้ามการส่ง HTTP POST ขึ้น Google Sheet ทันที และบันทึกคูปองใหม่หรือ conflict ลงไฟล์ Local Excel (`tables/cp_data.xlsx`) ในเครื่องเท่านั้น
  - **Dynamic Label Feedback**: ป้ายกำกับบนสวิตช์จะเปลี่ยนเป็น `"GAS Sync: OFF"` (สีเทา) เมื่อปิด และ `"GAS Sync: ON"` (สีเขียว) เมื่อเปิด โดยทำงานแบบเงียบ (Silent) ไม่รบกวนกล่องข้อความ UI Log
  - **Synchronized Pricing Engine Reconciler**: ใน `POSPricingReconciler` จะซิงค์สถานะ `enable_gas_sync` ของ `DualSourceCPLoader` ให้ตรงกับตัวแปรบนหน้าต่าง GUI ทุกครั้งที่มีการสลับสวิตช์หรือเรียกฟังก์ชันบันทึกราคา
  - เพิ่มชุดทดสอบ Unit Test ครอบคลุมใน [test_cp_data_gas_toggle.py](file:///c:/Users/Satawad_Ta/Documents/GitHub/Python/projects/auto_page/autopageMKII/tests/test_cp_data_gas_toggle.py) (ผ่าน 100%)
- [X] **[CP Data Redundant Entry Sanitization & Accel Mode Test Batch Verification]**:

  - **Redundant Recipe Sanitization**: ทำความสะอาดและลบแถวสูตรคูปองที่ซ้ำซ้อน/คลาดเคลื่อนใน `tables/cp_data.xlsx` (เช่น แถว `MNL-002412` ราคา 2,839 บาท ที่มี `suggested_cp` ค้าง) เพื่อให้คงเหลือเฉพาะ Pattern ที่ถูกต้องตามสูตรโปรโมชั่นจริง
  - **Accel Mode Test Batch Execution**: ทดสอบการประมวลผลออเดอร์จริงผ่าน `tables/Accel_mode_test.xlsx` พร้อมตรวจสอบการบันทึกสถานะ `Completed_Orders` และ `Processed_Logs` อย่างสมบูรณ์

### [ver5.3.0] - 2026-10-30

- [X] **[Order Date Filtering & Campaign Period Guard for CP Patterns (`PW1-000651`)]**:

  - **Root Cause Resolution**: แก้ไขปัญหาที่ `cp_data.xlsx` บันทึก 2 patterns ซ้ำซ้อนสำหรับ SKU `PW1-000651` (ราคา 1,699 บาท) โดยมี pattern เก่า `CP2609250003 DC2610090008` ปรากฏอยู่ทั้งที่คูปอง `DC2610090008` เป็นโปรโมชัน Flash Sale ที่หมดอายุไปแล้วตั้งแต่วันที่ 12 Oct 26:
    - ใน API SMCO (`getProductMasterInfoPOSV3.htm`) ตัวคูปอง `DC2610090008` ระบบลง `endDate` เป็น `12/11/2026` แต่ในข้อความ Remark/Description ระบุว่า `"Promotion AIP_APW Shopee Flash Sale วันที่ 9-12 Oct 26 (Add-On)"`
    - เพิ่มการตรวจสอบช่วงวันที่จริงจากข้อความ Description/Remark ด้วย `extract_coupon_date_range()` ใน `is_coupon_valid_for_order()` โดยหากวันสั่งซื้อของลูกค้า (`order_date` เช่น 30 ต.ค.) เลยช่วงวันสิ้นสุดแคมเปญ Flash Sale (12 ต.ค.) จะถือว่าคูปองหมดอายุทันที แม้ฟิลด์ `endDate` ใน API ของ SMCO จะยังไม่หมดอายุ
    - ใน `reconcile_and_verify()` และ `_record_missing_cp_with_dates()` เพิ่มการกรองด้วย `purchased_date` (วันที่ลูกค้าสั่งซื้อ) อย่างเข้มงวด ทั้งก่อนคัดเลือก candidate และก่อนบันทึกลงไฟล์ `cp_data.xlsx` ป้องกันไม่ให้บันทึก pattern ที่ไม่อยู่ในช่วงวันสั่งซื้อของลูกค้า
    - คลีนแถวคูปองที่หมดอายุใน `cp_data.xlsx` สำหรับ `PW1-000651 1699` คงเหลือเฉพาะ pattern ปัจจุบันที่ถูกต้องเพียงรายการเดียวคือ `CP2609250003 CP2610240004` (24/10/2026 - 31/10/2026)
  - **Unit Test Coverage**: เพิ่มเทสเคส `test_pw1_000651_filters_expired_flash_sale_coupon_by_order_date` ใน [test_coupon_date_suggestion.py](file:///c:/Users/Satawad_Ta/Documents/GitHub/Python/projects/auto_page/autopageMKII/tests/test_coupon_date_suggestion.py) ผ่าน 100%
- [X] **[POS Cart Effective Base Price Fix with Preselected Discounts (`MNL-002168`)]**:

  - **Root Cause Resolution**: แก้ไขปัญหาที่บอทรายงาน `"ไม่มี pattern, cp/dcที่พบ: 5 อัน"` สำหรับออเดอร์ SKU `MNL-002168` ราคา 25,867 บาท (Base Price 53,267.00 บาท) ที่มีคูปอง Topup `CP2609280033` (24,000 บาท) เลือกอยู่บนตะกร้า POS:
    - ใน `POSPricingReconciler.get_base_price_for_sku()` ขั้นตอนที่ 4 เดิมคืนค่า `actual_price` (29,267.00) โดยไม่ได้บวกส่วนลดของคูปองที่เลือกอยู่แล้ว (`pre_discount` 24,000.00 บาท) กลับเข้าไป ทำให้ฐานราคาตั้งต้นถูกเข้าใจผิดว่าเป็น 29,267.00 แทนที่จะเป็น 53,267.00
    - เมื่อนำคอมโบ `CP2609280033` (24,000) + `CP2609290087` (3,400) รวมส่วนลด 27,400 มาคำนวณราคาสุทธิ `calc_net_price = effective_base_price - combo_total_disc` จะได้ $29,267 - 27,400 = 1,867$ บาท ซึ่งไม่ตรงกับ `expected_price` (25,867 บาท) ส่งผลให้ชุดคูปองที่ถูกต้องถูกปฏิเสธทิ้งทั้งหมด
    - แก้ไขให้ขั้นตอนที่ 4 ใน `get_base_price_for_sku()` บวก `eff_pre` (จาก `pre_discount` หรือ `last_preselected_smco_coupons`) กลับเข้าสู่ `actual_price` เสมอ คืนค่าฐานราคาตั้งต้นที่ถูกต้อง 53,267.00 บาท
    - **SMCO API `discountAmt` Fallback**: ใน `get_aggregated_combo_coupons()` เพิ่มการอ่านฟิลด์ `discountAmt` (เช่น 24,000 และ 3,400) จาก `productCouponDetail` เพิ่มเติมจาก `couponDetailCash`/`couponDetailDisc` ป้องกันปัญหามูลค่าคูปองกลายเป็น 0.0 เมื่อดึงผ่าน API SMCO
    - **Discount Protection Guard**: ใน `scan_matching_cp_candidates_on_smco()` เพิ่มการตรวจสอบไม่ให้คูปองที่สแกนจากหน้าเว็บ (มีส่วนลดถูกต้องอยู่แล้ว) ถูกทับด้วยค่า 0.0 จาก API
    - **Historical ProductPrices Date & Store Filtering**: ใน API Response `getProductMasterInfoPOSV3.htm` ราคาจริงไม่ได้อยู่ที่ฟิลด์ `price` ระดับบนสุด (ซึ่งเป็น `None`) แต่อยู่ในอาเรย์ `productPrices` ซึ่งเก็บประวัติราคาย้อนหลังกว่า 208 รายการ เดิมระบบดึงรายการแรกที่พบซึ่งเป็นราคาเก่า 49,990 บาท ทำให้คำนวณส่วนลดผิดพลาด ปรับปรุงให้ `_find_price_in_cache()` คัดเลือกราคาโดยตรวจสอบ `branchId`, `storeId`, Marketplace (`priceCtrlCode`), วันที่สั่งซื้อ (`startDate <= order_date <= endDate`), และสถานะ Approved ทำให้ได้ฐานราคาปัจจุบันที่ถูกต้องคือ 53,267.00 บาท
    - ส่งผลให้ `find_suggested_cp_for_discount()` และ `find_all_matching_coupons_on_smco()` ตรวจพบชุดคูปอง `"CP2609280033 CP2609290087"` ($53,267 - 27,400 = 25,867$) ได้อย่างสมบูรณ์แบบ
  - **Unit Test Coverage**: เพิ่มเทสเคส `test_mnl_002168_preselected_topup_and_addon_combination_matches_expected` และ `test_mnl_002168_historical_product_prices_selects_active_date_price` ใน [test_preselected_coupon_recommendation.py](file:///c:/Users/Satawad_Ta/Documents/GitHub/Python/projects/auto_page/autopageMKII/tests/test_preselected_coupon_recommendation.py) ผ่าน 100%
- [X] **[Auto OC/DC Difference Calculator & In-Place 'auto' Replacement (`cp_data`)]**:

  - **Auto Adjustment Shortcut (`oc_amount="auto"` / `dc_amount="auto"`)**: เพิ่มความสามารถในการใส่คำว่า `"auto"` (แบบ case-insensitive) ในช่อง `oc_amount` หรือ `dc_amount` ในตาราง `cp_data.xlsx` หรือชีต GAS
  - **Per-Unit (Qty=1) Invariant Calculation**: คำนวณส่วนต่างระหว่างราคาต่อหน่วยบน POS (`actual_unit_price`) กับราคาต่อหน่วยเป้าหมาย (`expected_price`) โดยตรึงเป็น Qty=1 เสมอ เพื่อป้องกันปัญหาส่วนลดทวีคูณหรือเบิ้ลตามจำนวนชิ้น (`item_qty`) เมื่อเรียก `smco_set_discount_product(sku, dc_val, qty=item_qty)`
  - **Automatic In-Place Overwrite**: เมื่อคำนวณและปรับราคาสำเร็จ บอทจะทำการบันทึกยอดเงินจริง (เช่น `101`) ทับคำว่า `"auto"` ในหน่วยความจำ `self.app.cp_df`, ไฟล์ Excel `cp_data.xlsx` และส่งคำขออัปเดตขึ้น Google Sheet (GAS) ทันที เพื่อให้ออเดอร์ถัดไปสามารถดึงคูปอง + ส่วนลดคงที่ไปใช้งานได้เลยโดยไม่ต้องคำนวณซ้ำ
  - **Negative Difference Guard (คูปองลดเกินราคาเป้าหมาย)**: หากใส่คูปองแล้ว ราคาบน POS หล่นไปต่ำกว่าราคาเป้าหมาย (`diff < 0`) จะบล็อกไม่ให้ใส่ส่วนลดเพิ่ม, ไม่เขียนทับคำว่า `"auto"` และหยุดการทำงานพร้อมแจ้ง Error อย่างชัดเจนเพื่อความปลอดภัย
  - **GAS Backend Sync Support (`gas_backend.js`)**: เพิ่มตัวตรวจจับ `isAutoAdj` เพื่อให้ระบบ Google Apps Script สามารถระบุแถวเดิมที่มีค่า `"AUTO"` และอัปเดตทับแถวนั้นทันที แทนที่จะแทรกเป็นแถวใหม่

### [ver5.3.0] - 2026-10-12

- [X] **[Preselected Top-up + Add-on Pairing & Authoritative Date Preservation (`MNL-002309`)]**:
  - **Preselected Top-up + Add-on Combination**: แก้ไขตรรกะการจับคู่คูปองใน `find_suggested_cp_for_discount()` และ `find_all_matching_coupons_on_smco()` เมื่อสินค้าบน POS มีคูปอง Auto Top-up ติดมาแล้ว (เช่น `CP2609280033` ลด 2,000 บาท ทำให้ราคาตั้งต้น 14,195 ลดเหลือ 12,195) และต้องการลดราคาเพิ่มอีก 2,000 บาทเพื่อเข้าสู่เป้าหมาย 10,195:
    - ยกเลิกเงื่อนไขเดิมที่เคยบล็อกไม่ให้รวมคูปองเมื่อ `target_discount >= pre_discount` (2,000 >= 2,000)
    - รวมคูปอง Top-up เดิมกับคูปอง Add-on ใหม่ (`CP2609290087`) เป็นสูตรแนะนำชุดเดียวกันคือ `"CP2609280033 CP2609290087"` แทนที่จะแยกหลุดเป็น 2 ตัวเลือกเดี่ยวใน `cp_data.xlsx`
    - กรองไม่ให้แนะนำคูปองที่มีเฉพาะตัวเลือกที่เลือกอยู่แล้วเดิม (`preselected`) เพียงลำพังเมื่อยังต้องการลดราคาเพิ่ม (`target_discount > 0`) เนื่องจากไม่ก่อให้เกิดส่วนลดเพิ่มเติม
    - **Mathematical Net Price Invariant Verification**: เพิ่มการตรวจสอบความถูกต้องทางคณิตศาสตร์อย่างเด็ดขาด `(effective_base_price - combo_total_disc == expected_price)` ในทุก Candidate ทำให้คูปองเดี่ยว (เช่น `CP2609280033` ลด 2,000 เหลือ 12,195 หรือ `CP2609290087` ลด 2,000 เหลือ 12,195) ถูกคัดทิ้งอย่างสิ้นเชิง และเหลือเพียงชุดคอมโบที่ลดได้ถึง 10,195 จริง (`CP2609280033 CP2609290087`) เพียงชุดเดียวเท่านั้น
    - **Auto Top-up Coupon Auto-Detection**: เพิ่มฟังก์ชัน `is_topup_coupon_desc()` ช่วยดักจับคูปอง Top-up จากคำอธิบายและ Remark เข้าสู่ `preselected` ทันที แม้หน้าจอ DOM ของ POS จะยังไม่ได้เปิด Modal หรือติ๊ก checkbox
    - **Placeholder Assignment Guard**: ป้องกันไม่ให้ `sync_product_master_coupon_dates_to_excel()` นำคูปอง Top-up หรือคูปองเดี่ยวที่ให้ส่วนลดไม่ตรงกับราคาขายไปหยอดลงในแถวว่างของ `cp_data.xlsx`
  - **Authoritative Start/End Date Preservation จาก API Network Cache**:
    - ใน `scan_matching_cp_candidates_on_smco()` และ `resolve_multi_coupon_info()` ดึง `startDate` และ `endDate` โดยตรงจาก `_product_master_cache` (ที่ได้จาก `/getProductMasterInfoPOSV3.htm`) เติมให้กับทุกคูปองที่สแกนพบบนหน้า Modal
    - ป้องกันปัญหาคูปองที่สแกนจาก Modal มีเฉพาะ Start Date จาก regex รหัสคูปองแต่ไม่มี End Date
    - ในชุด Combination หลายใบ จะคำนวณ `start_date` เป็นวันเริ่มที่ใหม่ที่สุด และ `end_date` เป็นวันหมดอายุที่สั้นที่สุดของทุกคูปองในชุดอย่างแม่นยำ

### [ver5.3.0] - 2026-10-10

- [X] **[Standalone Coupon Separation & Universal SMCO Live Fetch Fix]**:

  - **Standalone vs Combined Preselected Resolution (`MNL-002358`)**: ปรับปรุงเงื่อนไขใน `find_suggested_cp_for_discount()` ไม่ให้พ่วง `preselected` (เช่น `CP2609290086`) เข้ามาอัตโนมัติ เมื่อคูปองที่ค้นพบ (เช่น `CP2610090037`) ให้ส่วนลดเต็มจำนวนจากราคาตั้งต้น (`abs(sub_disc - (target_discount + pre_discount)) <= 0.05`) หรือเป็นคูปองที่มี Remark ระบุราคาขายเป้าหมายตรงกับ `expected_price` (`is_remark_target_match = True`) ระบบจะแนะนำคูปองเดี่ยวๆ พร้อมสั่ง Deselect คูปอง Auto Top-up ส่วนเกินออก ทำให้ราคาจบตรง 2,157 บาทพอดี ไม่ลดซ้ำซ้อน
  - **Universal Live SMCO POS Fetch (`MNL-002120`)**: เพิ่มเมธอด `fetch_product_master_info(sku)` และปรับปรุง `resolve_multi_coupon_info(sku=...)` ให้ยิงดึงข้อมูลสดผ่าน POS API `/getProductMasterInfoPOSV3.htm` อัตโนมัติเมื่อคูปองที่ใช้ยังไม่มีข้อมูลในแคช (ครอบคลุมทั้ง Single SKU ที่ไม่ได้ผ่าน `auto_add_product` และ Combo SKU) ทำให้ได้ช่วงวันที่โปรโมชั่นจริง (`01/10/2026 - 31/10/2026`) ครบทั้ง Start และ End Date แทนที่จะตกไปใช้ Fallback จากตัวเลขรหัสคูปอง
  - **Partial Fallback Guard in Cart Summary**: เพิ่ม Guard ใน `record_pos_cart_summary_to_excel()` หากวันที่ได้มาเป็นเพียง Fallback ที่ไม่มี End Date จะไม่อนุญาตให้เขียนทับ `usage_start_date` เดิมที่มีอยู่แล้ว
- [X] **[Separate Suggestion Isolation & Empty Placeholder Update (`cp_data`)]**:

  - **Isolated Suggestion Update**: เมื่อได้รับ Suggestion สำหรับ SKU และราคาเป้าหมายที่มีแถวเดิมใน `cp_data.xlsx` แต่ `cp_name` ยังว่างอยู่ ระบบจะทำการอัปเดตข้อมูลลงเฉพาะกลุ่มคอลัมน์แนะนำ (`suggested_cp`, `suggested_usage_start_date`, `suggested_usage_end_date`, `suggested_remark`) โดยคงช่องใช้จริง (`cp_name`, `usage_start_date`, `usage_end_date`) ไว้เป็นค่าว่างเพื่อรอการยิงผ่านจริงหรือการยืนยัน
  - **Non-Conflicting Multi-Pattern Split**: หากระบบค้นพบหลาย Pattern สำหรับ SKU และราคาเดียวกัน (เช่น Pattern 1 เป็น Single CP, Pattern 2 เป็น Combo CP+DC) ระบบจะนำ Pattern แรกหยอดลงในแถวเดิมที่ว่าง และทำการแตกแถวใหม่ (Insert New Row) สำหรับ Pattern ที่ 2, 3... โดยทุกแถวยังคงมี `cp_name` ว่างไว้ทั้งหมด ทำให้ตาราง `cp_data` ทำหน้าที่เป็นกระดานรวบรวมตัวเลือก (Suggestion Board) ได้อย่างสมบูรณ์ และไม่เกิดความขัดแย้งของข้อมูล
- [X] **[No-Coupon `cp_name = "NONE"` & Multi-Source Auto-Population of `usage_start_date` / `usage_end_date`]**:

  - **No-Coupon `cp_name = "NONE"`**: กำหนดค่า `cp_name = "NONE"` อัตโนมัติสำหรับรายการสินค้าที่ไม่มีการใช้คูปอง CP/DC (ซึ่ง `last_adjustment_method == "NONE"`) ทั้งใน Local Excel (`cp_data.xlsx`) และ Payload ของ Google Sheets Web App ช่วยให้ผู้ใช้ตรวจสอบสถานะได้ทันทีจากคอลัมน์ C (`cp_name`) โดยไม่ต้องเลื่อนสายตาไปดูคอลัมน์ `last_adjustment_method` ทางขวาสุด
  - **Multi-Source Auto-Population of `usage_start_date` & `usage_end_date`**: ปรับปรุงการดึงวันที่ของคูปองใน `get_coupon_start_and_end_dates()` และ `resolve_multi_coupon_info()` ให้ดึงข้อมูลจากหลายแหล่ง:

    1. ข้อมูลสดจาก Modal (`last_scanned_smco_coupon_details`)
    2. แคชของ SMCO Product Master API (`_product_master_cache`) รองรับทั้ง `startDate` และ `endDate`
    3. ข้อมูลประวัติจาก `cp_df` / `cp_data.xlsx`
    4. Fallback ดึงวันเริ่มต้นจากรหัสคูปองโดยตรง เช่น `DC2609280008` -> `28/09/2026`

    - ทำให้กรณีออเดอร์ที่เป็น `AUTO_MATCH` (ราคาตรงตั้งแต่แรกบน POS โดยไม่ต้องเปิด Modal สแกน) สามารถบันทึกค่า `usage_start_date` และ `usage_end_date` ลงตารางได้อย่างครบถ้วน
  - **Multi-Coupon Date Hierarchy**: สำหรับรายการที่มีคูปองหลายใบ (เช่น `CP... DC...`) จะเลือกคูปองที่มี `usage_start_date` ใหม่ที่สุด และหาก `usage_start_date` เท่ากัน จะเลือกคูปองที่มี `usage_end_date` สั้นที่สุด/สิ้นสุดไวที่สุดเสมอ
- [X] **[CP Sonic Blow Dual-Mode Architecture (`manual` vs `auto_inv`)]** แยกโหมดการทำงานของ `cp_sonic_blow_process()` ใน [pricing_engine.py](file:///c:/Users/Satawad_Ta/Documents/GitHub/Python/projects/auto_page/autopageMKII/functions/pos/pricing_engine.py) ออกเป็น 2 โหมดอิสระตามบริบทการใช้งาน:

  - **Manual Mode (`mode="manual"`)**: ทำงานเป็น Toggle บริสุทธิ์สำหรับการกดคลิกผ่านปุ่มลัดหรือ UI ของผู้ใช้
  - **Auto Invoice Mode (`mode="auto_inv"`)**: ทำงานเป็น Bidirectional Exact State Sync เพื่อจับคู่และปรับสถานะคูปองให้ตรงกับ Master Data (`cp_data`) 100% โดยจะสั่งเลือกคูปองเป้าหมาย และสั่งยกเลิกติ๊ก (Deselect) คูปองที่ไม่ต้องการหรือคูปอง Auto Top-up ที่ระบบ POS ติ๊กติดมาให้เองโดยอัตโนมัติ
- [X] **[Full CP/DC Combinations (1–4 Tokens) & Preselected Auto Top-Up Pairing & No-Pattern Remark]**:

  - **Full Subset Combinations Search (1–4 CP/DC)**: ปรับปรุง `find_suggested_cp_for_discount()` และ `find_all_matching_coupons_on_smco()` ใน [pricing_engine.py](<file:///c:/Users/ONLINE_MIS/Desktop/Trans-am%2031-01-2022/Projects/python/Python/projects/auto_page/autopageMKII/functions/pos/pricing_engine.py>) ให้ค้นหาความน่าจะเป็นทุกรูปแบบของชุดคูปอง (Pure CP/DC coupons) 1–4 ใบอย่างครอบคลุม โดยไม่พึ่งพาสูตรปรับราคา OC/DC
  - **Preselected (Auto Top-Up) Pairing Preservation**: แก้ไขกรณีที่สินค้ามีคูปอง Auto Top-up ติดมาตั้งแต่ต้น (เช่น ยิง SKU `MNL-002535` ติด `DC2609280008` ลด 100 บาท แล้วบอทกดเพิ่ม `CP2610100002` ลด 57 บาท เพื่อให้ได้ราคาเป้าหมาย 3,890 บาท) ให้บันทึกรหัสคูปองที่ใช้จริงครบทุกตัวเป็น `"DC2609280008 CP2610100002"` โดยรักษาลำดับของคูปองที่เลือกไว้ก่อนหน้าและคูปองใหม่ได้อย่างถูกต้อง
  - **Fallback No-Pattern Remark Format**: เมื่อระบบทดลองจับคู่ทุก Combination แล้วไม่พบ Pattern ที่ตรงกับราคาเป้าหมาย จะสร้าง Remark ในรูปแบบ `"ไม่มี pattern, cp/dcที่พบ: {cp_dc_count} อัน"` (นับจำนวนคูปอง CP/DC ทั้งหมดที่สแกนพบบนหน้า Modal SMCO POS) และบันทึกลงชีต/Excel เพื่อแจ้งให้ผู้ใช้ทราบสถานะอย่างชัดเจน
- [X] **[Preselected Auto Top-Up Conflict & Pre-Overcharge Candidate Check (`diff > 0`)]** แก้ไขปัญหาตรรกะการปรับราคาเมื่อราคาบน POS ต่ำกว่าราคาเป้าหมาย (`diff_val > 0`):

  - สำหรับกรณีสินค้าชุด (เช่น เซ็ตหมึก `SP2-001414 + SP2-001415 + SP2-001416 + SP2-001417` ที่ราคาซื้อคือ 1,128 บาท แต่บน POS ติด Auto Top-up จนราคาลดลงเหลือ 1,000 บาท):
  - ระบบจะตรวจสอบค้นหาคูปองแคมเปญที่ระบุราคาเป้าหมายใน Remark หรือสแกนพบ candidate คูปองที่ตรงกับราคาซื้อก่อนเสมอ ก่อนที่จะตัดสินใจทำ Overcharge
  - เมื่อสั่งเลือกคูปองแคมเปญดังกล่าว ระบบ SMCO POS จะปลดคูปอง Auto Top-up เดิมออกโดยอัตโนมัติ ทำให้ราคาสุทธิปรับตรงกับ 1,128 บาทพอดี โดยไม่ต้องใช้วิธี Overcharge
- [X] **[Payment / Installment Promotions Strict Filtering]** เพิ่มตัวกรองคัดทิ้งคูปองประเภทผ่อนชำระและโปรโมชันช่องทางชำระเงิน:

  - ตัดคูปองที่มี `couponTypeEn == "Payment"`, `couponTypeTh == "Payment"`, หรือรหัสขึ้นต้นด้วย `IS` (เช่น `IS2604170001` ใน `PR5-000673`) ออกจาก `get_aggregated_combo_coupons()` และ `scan_matching_cp_candidates_on_smco()` ทั้งหมด
  - บังคับยอมรับเฉพาะคูปองประเภท `Topup` และ `Add-on` ที่ขึ้นต้นด้วย `CP` หรือ `DC` เท่านั้น ป้องกันการหยิบคูปองผิดประเภทมาออกบิลเงินสดออนไลน์
- [X] **[Auto-Match Adjustment Method & Dynamic Coupon Date Metadata Auto-Extraction]** ปรับปรุงการบันทึกประวัติการปรับราคาและข้อมูลวันที่สำหรับสินค้าที่ราคาตรงเป้าหมายทันที:

  - สำหรับ SKU ที่ยิงลงตะกร้าแล้วราคาตรงกับราคาขายจริงทันทีโดยมีคูปองแคมเปญติดมา: บันทึก `last_adjustment_method = "AUTO_MATCH"` (แทนคำว่า `CP` เดิม) เพื่อให้ทราบชัดเจนว่าเป็นออเดอร์ที่ราคาตรงเองตั้งแต่ต้น
  - ดึงข้อมูล `usage_start_date`, `usage_end_date` และ `suggested_remark` จาก Coupon Details ของคูปองที่ติดมา บันทึกลงตาราง `cp_data` อัตโนมัติผ่าน `resolve_multi_coupon_info()`
- [X] **[Dynamic Conflict Resolver Payload & Multi-User Concurrency Hardening]** ปรับปรุงโครงสร้างตารางและการทำงานของ `conflict_resolver`:

  - ปรับ Payload และโครงสร้างข้อมูลให้รองรับ Candidate จำนวนไม่จำกัด ($N$ Candidates) ผ่านฟิลด์ `candidates` (ข้อความ Multi-line) และ `candidates_count` ควบคู่กับ legacy fields `candidate_1` ถึง `candidate_3`
  - ปรับปรุง Google Apps Script Backend ให้รองรับการทำงานพร้อมกันหลายเครื่อง (Multi-User) โดยใช้ `LockService.getScriptLock()`, บังคับ `SpreadsheetApp.flush()`, และแปลงตัวเลขอย่างปลอดภัยด้วย `parseSafeFloat` ป้องกันปัญหาเครื่องหมายจุลภาค (Comma) ทำให้ข้อมูลไม่ชนกันและไม่เกิดแถวซ้ำซ้อน
- [X] **[Conflict Resolver Tab & Live SMCO Active Candidate Filtering & Dual-Month Date Auto-Correction]** เพิ่มระบบจัดการความขัดแย้งผ่านแท็บ `conflict_resolver` ร่วมกับระบบคัดกรองคูปองสดจาก SMCO และป้องกันความคลาดเคลื่อนของวันที่:

  - **Conflict Resolver Multi-Sheet Architecture**: เพิ่มแท็บ `conflict_resolver` บน Google Sheets และ Local Excel (`cp_data.xlsx`) สำหรับรวบรวมเคสที่ SKU และราคาเป้าหมายมีตัวเลือกโปรโมชันซ้ำซ้อนกัน โดยมีคอลัมน์ `sku`, `sale_price`, `candidate_1`, `candidate_2`, `candidate_3`, `suggested_winner`, `reason`, `admin_selection`, `status`, `last_updated`
  - **Smart Tie-Breaking Auto-Proceed**: เมื่อเกิดความขัดแย้งและยังไม่มีการตัดสินใจจาก Admin ระบบจะไม่หยุดข้ามออเดอร์ให้คิวสะดุด แต่จะใช้การประเมินคะแนนอัจฉริยะ (Date Validity + Date Recency + Simplicity No OC) เลือกตัวที่ดีที่สุด (`suggested_winner`) ไปออกบิลต่อทันที พร้อมส่งบันทึกเข้า `conflict_resolver`
  - **Admin Selection Priority**: หาก Admin เข้าไประบุรหัสคูปองใน `admin_selection` และตั้ง `status = APPROVED` บอทจะล็อกใช้ตามที่ Admin สั่ง 100% ทันที
  - **Used CP Mask Isolation**: ปรับปรุง `record_pos_cart_summary_to_excel()` ใน [pricing_engine.py](file:///c:/Users/Satawad_Ta/Documents/GitHub/Python/projects/auto_page/autopageMKII/functions/pos/pricing_engine.py) ให้แมตช์แถวด้วย `used_cp` ป้องกันไม่ให้ออเดอร์ที่สำเร็จไปอัปเดตทับแถวคูปองอื่นของ SKU เดียวกัน จนเกิดแถวเบิ้ลหรือวันที่ปนเปื้อน
  - **Dual-Month US Locale Auto-Correction**: ปรับปรุง `_clean_dataframe()` ใน [cp_data_loader.py](file:///c:/Users/Satawad_Ta/Documents/GitHub/Python/projects/auto_page/autopageMKII/functions/pos/cp_data_loader.py) ตรวจจับการสลับวัน/เดือนของโปรโมชัน (เช่น `04/09` เพี้ยนเป็น 9 เม.ย. และ `08/10` เพี้ยนเป็น 10 ส.ค.) และแปลงกลับเป็น `04 ก.ย.` และ `08 ต.ค.` อย่างแม่นยำ
  - เพิ่มชุดทดสอบ Unit Test ครอบคลุมใน [test_conflict_resolver_and_live_filter.py](file:///c:/Users/Satawad_Ta/Documents/GitHub/Python/projects/auto_page/autopageMKII/tests/test_conflict_resolver_and_live_filter.py) (ผ่าน 100%)
- [X] **[Auto-Record Ambiguous Recipe Patterns & Multi-CP/DC Comma-Separated Remark & Date Hierarchy Rules]** บันทึกสูตร Pattern อัตโนมัติเมื่อพบความคลุมเครือ พร้อมจัดรูปแบบ Remark และลำดับความสำคัญของวันที่สำหรับ Multi-CP/DC:

  - **Auto-Record Patterns on Ambiguity Alert**: เมื่อระบบตรวจพบทางเลือก CP/DC มากกว่า 1 ชุดบนหน้าเว็บ SMCO (Ambiguity Alert) และหยุดข้ามออเดอร์ (`Order skipped, multiple ambiguous CP/DC options found`) ระบบจะใช้โอกาสนี้บันทึกข้อมูลทุกชุด Pattern ที่ตรวจพบ (โดยเฉพาะสูตร/คูปองใหม่ที่พบบน SMCO) ลงใน `cp_data.xlsx` และซิงค์ไปยัง Google Sheet พร้อมข้อมูลข้อเสนอแนะ (`suggested_cp`, `suggested_usage_start_date`, `suggested_usage_end_date`, `suggested_remark`) โดยไม่ทับสูตรเดิมที่มีอยู่ เพื่อให้ Admin ตรวจสอบและเลือกใช้ได้ทันที
  - **Multi-Coupon Comma-Separated Remark Order**: กรณี SKU มีการใช้ CP/DC หลายตัว (เช่น Combo หรือมีทั้งคูปองและส่วนลด) ใน [pricing_engine.py](file:///c:/Users/Satawad_Ta/Documents/GitHub/Python/projects/auto_page/autopageMKII/functions/pos/pricing_engine.py) ฟังก์ชัน `resolve_multi_coupon_info()` จะรวบรวมข้อความ Remark ของคูปองแต่ละตัวมาเรียงต่อกันตามลำดับของรหัส CP/DC และคั่นด้วยเครื่องหมาย `", "` ในคอลัมน์ `suggested_remark` เดียวกัน
  - **Smart Date Preference Hierarchy**: สำหรับช่วงเวลาการใช้งานของชุดคูปองหลายตัว:
    1. เปรียบเทียบ `suggested_usage_start_date`: เลือกคูปองที่มีวันเริ่มต้นใหม่กว่า (ล่าสุดกว่า)
    2. หากวันเริ่มต้นเท่ากัน: เลือกคูปองที่มี `suggested_usage_end_date` สั้นกว่า (หมดอายุไวกว่า) เพื่อความถูกต้องและปลอดภัยของระยะเวลาโปรโมชั่น
  - เพิ่มการทดสอบครอบคลุมใน `tests/test_realtime_ambiguity_and_remark.py` (ผ่าน 100%)
- [X] **[Combo Coupon Description Preference & Remark Conflict Resolution]** แก้ไขปัญหาคูปองสินค้าเซ็ต (Combo SKU) ที่ Remark ถูกเคลียร์เป็น `"-"` หรือค่าว่างเนื่องจากความขัดแย้งของราคาย่อย:

  - **Campaign Description Prioritization**: สำหรับสินค้าประเภทเซ็ต (เช่น `SP2-001753+SP2-001755`) คูปองแคมเปญระดับเซ็ต เช่น `CP2609300040` มักมีรายละเอียดแคมเปญ (`desc`) ระบุราคาเซ็ตไว้ชัดเจน (เช่น `"Shp/TT เดือน ต.ค. ราคาเซ็ทละ 1056"`) แต่ SKU ย่อย (เช่น `SP2-001753`) อาจส่ง Remark ย่อยของตัวเองเข้ามาแทน (เช่น `"Shp/TT เดือน ต.ค. ราคา 409"`) ทำให้เดิมถูกระบบตรวจจับว่าราคา 409 ไม่ตรงกับ 1,056 บาท แล้วทำการล้างค่าทิ้งเป็น `""` / `"-"`
  - **Dynamic Price-Matching Remark Selection**: ปรับปรุง `get_aggregated_combo_coupons()`, `find_suggested_cp_for_discount()` และ `find_all_matching_coupons_on_smco()` ใน [pricing_engine.py](file:///c:/Users/Satawad_Ta/Documents/GitHub/Python/projects/auto_page/autopageMKII/functions/pos/pricing_engine.py) ให้ตรวจสอบและให้ลำดับความสำคัญสูงสุดแก่ข้อความ (ไม่ว่าจะเป็น `desc` หรือ `remark`) ที่ระบุราคาเป้าหมายตรงกับราคาขายของเซ็ต (`expected_price` = 1,056 บาท) ช่วยให้ดึงข้อความ `"Shp/TT เดือน ต.ค. ราคาเซ็ทละ 1056"` มาใช้งานได้อย่างแม่นยำ ไม่ถูกตัดสิทธิ์หรือถูกเคลียร์ทิ้ง
  - อัปเดตข้อมูลบน Google Sheets และ local `tables/cp_data.xlsx` ให้แถว 1,056 บาท มี `suggested_remark = "Shp/TT เดือน ต.ค. ราคาเซ็ทละ 1056"` เรียบร้อย
- [X] **[CP/DC Distinct Recipe Pattern Separation & Cross-Contamination Prevention]** ป้องกันการเขียนทับสูตรคูปองและแยกแถวสำหรับแต่ละ Pattern อย่างเด็ดขาด:

  - **Recipe Pattern Identity Separation**: ปรับปรุง `add_missing_cp_to_excel()` ใน [pricing_engine.py](file:///c:/Users/Satawad_Ta/Documents/GitHub/Python/projects/auto_page/autopageMKII/functions/pos/pricing_engine.py) ให้แยกแยะเอกลักษณ์ของแต่ละสูตร (Pattern Identity) จากทั้ง `sku`, `sale_price`, `cp_name`, `suggested_cp`, `oc_amount`, และ `dc_amount` โดยจะไม่อัปเดตทับแถวเดิมหากเป็นคนละคูปอง หรือมีการปรับราคาต่างกัน (เช่น สูตรเดิม `CP2609140012 + OC 5 4` กับสูตรใหม่ `CP2610050027` ที่ไม่มี OC) แต่จะแยกบันทึกเป็นอีกแถวหนึ่งอย่างชัดเจน
  - **Zero OC/DC Contamination**: ป้องกันค่า `oc_amount` หรือ `dc_amount` จากสูตรเดิมรั่วไหลมาติดกับสูตรคูปองใหม่ โดยรับค่าและส่งต่อค่า adjustments เฉพาะของสูตรนั้นๆ ทั้งใน Local Excel และ Payload ไปยัง Google Sheets
  - **Multi-Recipe Loader Deduplication Fix**: ปรับปรุง `_merge_dfs()` และ `_is_exact_duplicate()` ใน [cp_data_loader.py](file:///c:/Users/Satawad_Ta/Documents/GitHub/Python/projects/auto_page/autopageMKII/functions/pos/cp_data_loader.py) ให้รวมคอลัมน์คูปองและการปรับราคาลงใน Subset การ Deduplicate เพื่อไม่ให้สูตรทางเลือกที่สองใน SKU และราคาเดียวกันถูกตัดทิ้ง ทำให้ทั้งสองสูตรคงอยู่ใน Memory และทำงานร่วมกับ Ambiguity Detection ได้อย่างสมบูรณ์
  - **Data Separation & Cleanup**: ทำการแยกแถวใน `tables/cp_data.xlsx` และปรับปรุงข้อมูลแถวเดิมบน Google Sheets ให้ทั้งสูตรเดิม (`CP2609140012 + OC 5 4`) และสูตรใหม่ (`CP2610050027` ไม่ปรับราคา) แยกกันอย่างถูกต้อง
- [X] **[DualSource CP Loader Real-Time Google Sheet & Local Sync & Remark Conflict Sanitization]** แก้ไขปัญหาคอลัมน์ `suggested_remark` และ `suggested_cp` ไม่อัปเดตบน Google Sheets และ local `cp_data.xlsx`:

  - **Local Path Fallback & Guaranteed Loader**: เพิ่มการค้นหาพาธสำรอง `tables/cp_data.xlsx` ใน `POSPricingReconciler.__init__`, `add_missing_cp_to_excel()` และ `record_pos_cart_summary_to_excel()` ป้องกันการหยุดทำงานเมื่อ `cp_table_location` ยังไม่ได้ถูกเซ็ตใน Session
  - **Remark Conflict Sanitization**: ตรวจสอบความสอดคล้องระหว่างราคาที่ระบุในข้อความ Remark กับราคาขายจริง (`act_price` / `expected_price`) เช่น กรณีสินค้าเซ็ต 1,056 บาท แต่ Remark ติดข้อความ "ราคา 409" มาจาก SKU ย่อย ระบบจะเคลียร์ค่าใน Local Excel เป็นค่าว่าง และส่ง `"-"` ไปยัง Google Apps Script เพื่อบังคับเขียนทับลบค่าเดิมทิ้งทันที
  - **Deduplication Logic Fix (`_is_exact_duplicate`)**: ปรับปรุงการตรวจสอบใน `DualSourceCPLoader` ให้ตรวจจับเมื่อมีการเคลียร์ฟิลด์ (เช่น ค่าเดิมมี แต่ค่าใหม่ส่ง `""` หรือ `"-"`) เพื่อไม่ให้เข้าใจผิดว่าเป็นแถวซ้ำซ้อน และส่ง POST อัปเดตไปยัง Google Sheet ได้สำเร็จ พร้อมเคลียร์ Cache ทันที
  - **Cloud-to-Local Auto Sync (`sync_to_local_excel`)**: เพิ่มระบบซิงค์ข้อมูลจาก Google Sheets กลับลงมายัง Local Excel (`cp_data.xlsx`) อัตโนมัติเมื่อมีการโหลดข้อมูลผ่าน `load_cp_df()` ทำให้ข้อมูลฝั่ง Local เป็นปัจจุบันตรงกับบนคลาวด์เสมอ
  - เพิ่มชุดทดสอบ Unit Test ครอบคลุมใน [test_realtime_ambiguity_and_remark.py](file:///c:/Users/Satawad_Ta/Documents/GitHub/Python/projects/auto_page/autopageMKII/tests/test_realtime_ambiguity_and_remark.py)

### [ver5.3.0] - 2026-10-10

- [X] **[Manual Invoice Mode Accel Processed_Logs & SN Deduction Support]** รองรับการตัด SN และบันทึกผลการออกบิลลงชีต `Processed_Logs` ของไฟล์ Accel สำหรับการออกบิลแบบ Manual:
  - แก้ไขเงื่อนไขใน `autopage_MKII_ver5.x.x.py` ที่ฟังก์ชัน `_update_accel_on_complete`, จุดดักจับข้อผิดพลาดระหว่างยืนยันบิล (Final popup), จุด submit retry, จุดยกเลิกคำสั่งซื้อ และจุดค้นหาออเดอร์ (`order_search`)
  - เปลี่ยนจากการตรวจสอบ `is_accel_mode_activated.get()` (สวิตช์ Auto Run) เพียงอย่างเดียว เป็นการตรวจสอบการมีอยู่จริงของไฟล์ Accel (`self.app.accel_mode.accel_file_dir`)
  - เมื่อออกบิลแบบ Manual โดยที่โหลดไฟล์ Accel ไว้อยู่ในระบบ ระบบจะตัด SN ที่ถูกใช้งาน (`deduct_accel_file_data`) และบันทึกข้อมูล `Completed` พร้อมเลขบิล (`bill_no`), `tracking`, และราคาลงในชีต `Processed_Logs` ของไฟล์ Accel เสมอ
  - เพิ่มชุดทดสอบ Unit Test `test_manual_mode_records_to_processed_logs_when_accel_file_present` ใน `tests/test_accel_unified_processed_logs.py`
- [X] **[Pricing Engine Seller Voucher Detail & Combo Coupon Calculation]** ปรับปรุงระบบคำนวณและรายงานราคาส่วนลดคูปอง:
  - ปรับปรุงข้อความถามราคาเป้าหมายในโหมดรันให้แสดงมูลค่า Seller Voucher สุทธิอย่างชัดเจน เช่น `(seller voucher 200.00 บาท)`
  - ปรับปรุง `find_all_matching_coupons_on_smco()` ให้คำนวณและรวมคูปอง Preselected (เช่น `DC...`) กับคูปองเสริม (เช่น `CP...`) เป็นชุดคอมโบเดี่ยวที่ได้ราคาสุทธิถูกต้อง
  - เคลียร์ข้อความ Remark "ไม่มี pattern..." ออกจากตาราง `cp_data` เมื่อยิงสินค้าสำเร็จ เพื่อไม่ให้มีข้อความเตือนตกค้างในระบบ

### [ver5.3.0] - 2026-10-05

- [X] **[Pricing Engine Real-Time SMCO Candidate Discovery & Multi-Recipe Ambiguity Protection (Strict Safety)]** เพิ่มระบบตรวจจับโปรโมชั่น/คูปองใหม่บนเว็บ SMCO แบบ Real-time และระบบป้องกันความคลุมเครือของสูตรคูปอง:
  - พัฒนาระบบ `find_all_matching_coupons_on_smco()` ใน [pricing_engine.py](file:///c:/Users/Satawad_Ta/Documents/GitHub/Python/projects/auto_page/autopageMKII/functions/pos/pricing_engine.py) สแกนหาคูปอง/คอมโบใหม่ที่เปิดใช้งานสดๆ บนหน้าเว็บ SMCO (เช่น คูปองเดี่ยวตัวใหม่ `CP2610050027` ที่ตรงกับราคาสุทธิของเซ็ตสินค้า เช่น 993) แม้ใน `cp_data.xlsx` จะเคยมีสูตรผสมเดิมบันทึกไว้ (เช่น `CP2609140012 + OC 5 4`)
  - **Real-time Ambiguity Guard (Strict Safety)**: เมื่อพบว่ามีทางเลือกคูปอง/สูตรผสมที่ทำราคาได้ตรงเป้าหมายมากกว่า 1 ทางเลือก (ทั้งจากตารางและจากหน้าเว็บสด) บอทจะหยุดทำงานทันที ไม่สุ่มเลือก เพื่อความปลอดภัยสูงสุด:
    1. ยกเลิกออเดอร์พร้อมส่งคำเตือน `_raise_ambiguous_cp_guide`
    2. รวบรวมสูตรคูปองที่เป็นไปได้ทั้งหมดบันทึกลงในคอลัมน์ `suggested_cp` ของชีต `Processed_Logs`
    3. ระบุข้อความชัดเจนเพื่อให้ Admin ตัดสินใจและอัปเดตตาราง Master Data
  - ปรับปรุง `is_coupon_valid_for_order()` ให้แปลงวันที่ด้วย `parse_smart_date()` ป้องกันข้อผิดพลาด `TypeError` ระหว่าง `str` และ `datetime.date`
- [X] **[Payment Handler Foreground & Focus-Force Price Mismatch Alert Dialog]** ปรับปรุงหน้าต่าง Pop-up แจ้งเตือนยอดเงินไม่ตรงกันในโหมด Manual ให้แสดงแทรกหน้าจอและส่งเสียงเตือน:
  - เพิ่ม `winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)` เพื่อส่งเสียงเตือนระดับ System Alert ของ Windows
  - บังคับให้หน้าต่าง Dialog โผล่ขึ้นมาหน้าสุดของ Desktop เสมอ ไม่โดนโปรแกรมอื่น (เช่น Google Chrome หรือ Excel) บดบัง โดยใช้ `parent.attributes('-topmost', True)`, `parent.lift()`, `parent.focus_force()` ร่วมกับ Windows Win32 API (`ctypes.windll.user32.SetForegroundWindow` และ `BringWindowToTop`)
- [X] **[Persistent 1-Hour Local Session, Path Memory & Dynamic Login/Logout UI]** พัฒนาระบบบันทึก Session การ Login แบบ Local ชั่วคราว 1 ชั่วโมง จดจำพาธไฟล์สำคัญ และปรับหน้าต่างบัญชีผู้ใช้:
  - `AccountManager` ใน `functions/utils/crypto.py`: บันทึก Credential (`user_id`, `password`) รวมถึงพาธโฟลเดอร์ Accel (`accel_file_dir`) และพาธไฟล์คูปอง CP (`cp_table_location`) ลงใน Keyring
  - **Sliding Session Heartbeat**: เพิ่มตัวนับเวลา Heartbeat ทุก 5 นาทีขณะบอทเปิดทำงาน และเรียก `touch_session()` ตอนปิดโปรแกรม เพื่อเริ่มนับเวลาหมดอายุ 1 ชั่วโมงจากวินาทีที่ปิดบอทจริง ๆ ป้องกันปัญหารหัสผ่านหายระหว่างการใช้งานต่อเนื่อง
  - **Auto-Restore & Startup Non-Intrusive**: ตอนเปิดโปรแกรม หากมี Active Session อยู่ จะโหลด Credential, โหลดข้อมูล Accel File และโหลด CP Data File ขึ้นมาพร้อมทำงานทันที โดยไม่เด้งหน้าต่าง Login ขึ้นมาขวาง
  - **Dynamic UserAccount Window**:
    - หากยังไม่ Login: แสดงปุ่ม **Submit** ปุ่มเดียว (ซ่อนปุ่ม Logout)
    - หาก Login อยู่แล้ว: แสดง 2 ปุ่มคู่ **Submit** (สำหรับแก้ไขข้อมูล) และ **Logout** (สีแดง สำหรับล้าง Session และเคลียร์พาธทั้งหมด)
    - รองรับการปิดหน้าต่างด้วยปุ่ม `[X]` โดยไม่กระทบ Session ที่ใช้งานอยู่
  - เพิ่มชุดทดสอบ Unit Test ครอบคลุมใน `tests/test_crypto_session.py` (ผ่าน 100%)
- [X] **[Manual Mode Final Page Price Mismatch Pop-up Warning & Return-to-Page-1 Guard]** เพิ่มระบบ Pop-up แจ้งเตือนและป้องกันการออกบิลผิดพลาดในโหมด Manual (`not is_auto_invoice_mode`):
  - เมื่อเข้าสู่หน้าชำระเงิน (Payment Page) และกรอกยอดเงินลงใน `#ripCash00` ระบบจะตรวจสอบยอดคงเหลือ (`wrimagecard-lightGray`)
  - หากพบว่าราคาที่ทำมาจากหน้าแรก (POS Cart) ไม่ตรงกับราคาที่ลูกค้าต้องจ่ายจริง (`abs(balance_val) >= 0.01`):
    - แสดง Pop-up Dialog แจ้งรายละเอียดราคาที่ต้องออกบิล, ราคาบน POS, และส่วนต่าง พร้อมถามความประสงค์ว่าจะย้อนกลับไปหน้าแรกเพื่อแก้ไขราคาหรือไม่
    - หากผู้ใช้เลือก "Yes": บอทจะเรียก `return_to_first_page()` กดย้อนกลับไปหน้าเปิดการขายอัตโนมัติ และวนลูปรอให้ผู้ใช้ปรับแก้ราคาแล้วเข้าสู่หน้าชำระเงินใหม่อีกครั้ง
    - หากผู้ใช้เลือก "No": บอทจะคงสถานะไว้บนหน้าชำระเงิน และระบบจะบล็อกไม่ให้กดปุ่มชำระเงินเขียว (`#btnPayment`) ผ่านปุ่ม Finish Order ใน GUI จนกว่ายอดเงินจะถูกต้อง
  - เพิ่ม Unit Test ครอบคลุม 4 กรณีใน `tests/test_final_page_validator.py`

### [ver5.3.0] - 2026-10-02

- [X] **[Pricing Engine Preselected Coupon Isolation & Panel Scrape Guard]** แก้ไขปัญหาคูปองจาก SKU อื่นหรือออเดอร์ก่อนหน้า (เช่น `CP2609290081`) หลุดมารายงานเป็น "คูปองเริ่มต้นที่ติดมากับสินค้า" และติดไปในคำแนะนำ `suggested_cp`:
  - ปรับปรุง `find_suggested_cp_for_discount()` ให้ตรวจสอบและกรอง `preselected_codes` เทียบกับ `valid_detail_codes` ของ SKU ปัจจุบันเสมอ หากคูปองไม่ได้มีอยู่ในรายการของ SKU นั้นจริง จะถูกตัดทิ้งทันที
  - ปรับปรุง `get_existing_panel_coupons()` ให้ค้นหาเฉพาะจาก Element ที่เป็น Badge/Label/Tooltip ของคูปองโดยตรง แทนการค้นหาจากข้อความรวมทั้ง Panel ซึ่งอาจเผลอหยิบรหัสคูปองจากข้อความอื่น
  - เพิ่มการล้างค่า `self.last_preselected_smco_coupons = []` ใน `reconcile_and_verify()` และตอนเริ่ม `scan_matching_cp_candidates_on_smco()` เพื่อป้องกัน State คูปองตกค้างข้าม SKU หรือข้ามออเดอร์
  - เพิ่ม Unit Test `test_stale_preselected_coupon_not_in_sku_details_is_ignored` ใน `tests/test_preselected_coupon_recommendation.py` (ผ่าน 100%)
- [X] **[DualSourceCPLoader `oc_amount` & `dc_amount` Multi-Value String Preservation]** แก้ไขปัญหาบอทดึงข้อมูล `oc_amount` และ `dc_amount` ที่มีหลายค่า (เช่น `"5 4"` สำหรับสินค้าเซ็ต Multi-SKU Combo) จาก Google Sheets แล้วกลายเป็น `NaN`:
  - ปรับปรุงฟังก์ชัน `_clean_dataframe()` ใน [functions/pos/cp_data_loader.py](file:///c:/Users/Satawad_Ta/Documents/GitHub/Python/projects/auto_page/autopageMKII/functions/pos/cp_data_loader.py) โดยแยกการแปลง `pd.to_numeric` เฉพาะคอลัมน์ที่เป็นตัวเลขเดี่ยว (`sale_price`, `expected_price`, `last_actual_price`)
  - สำหรับ `oc_amount` และ `dc_amount` ให้คงสถานะเป็น `str` เพื่อรักษาค่าที่คั่นด้วยช่องว่าง (เช่น `"5 4"`, `"10 20"`) ไม่ให้ถูกแปลงเป็น `NaN`
  - ทำให้ `POSPricingReconciler` และ `smco_set_overcharge_product` สามารถแยกตัวเลขแต่ละตัวไปปรับราคา Overcharge/Discount ให้กับแต่ละ SKU ในชุดสินค้าได้อย่างแม่นยำ 100%
  - เพิ่ม Unit Test `test_space_separated_oc_amount_preserved_and_matched` ใน `tests/test_cp_date_auto_correction.py` (ผ่าน 100%)
- [X] **[Accel Mode & Pricing Engine Duplicate Failed Orders Fix]** แก้ไขปัญหาชีต `Failed_Orders` บันทึกรายการล้มเหลวเบิ้ล 2 แถวติดกันสำหรับออเดอร์เดียวกัน:
  - นำการเรียก `record_failed_with_checkpoint` ซ้ำซ้อนก่อนคำสั่ง `raise err` ออกจาก `reconcile_and_verify()` ใน `functions/pos/pricing_engine.py` เพื่อให้ Exception ถูกจัดการและบันทึกเพียงจุดเดียวที่ลูปหลัก `operation_task_thread`
  - เพิ่มกลไก Debounce Guard (4 วินาที) ใน `record_failed_order()` ที่ `functions/accel_mode.py` ป้องกันการบันทึกซ้ำซ้อนในกรณีที่มีการเรียกฟังก์ชันติดต่อกันอย่างรวดเร็ว
  - เพิ่มชุดทดสอบ Unit Test `test_record_failed_order_debounces_rapid_duplicate_calls` ใน `tests/test_accel_unified_processed_logs.py`
- [X] **[CP Data Auto-Learn `last_adjustment_method` Auto Invoice Fix]** ปรับปรุงเงื่อนไขการบันทึก `last_adjustment_method` ใน `record_pos_cart_summary_to_excel()`:
  - ในโหมด Auto Invoice (`is_auto_invoice_mode == True`): หากในตะกร้า POS มีคูปองติดมาโดยอัตโนมัติจากระบบ SMCO ให้บันทึกเป็น `CP` แทนที่จะเป็น `MANUAL`
  - บันทึกเป็น `MANUAL` เฉพาะเมื่อรันในโหมด Manual ที่ผู้ใช้เป็นผู้ปรับราคาหรือเลือกคูปองด้วยตนเองบนหน้าเว็บ
- [X] **[Accel Mode Processed_Logs Auto-Hide Past Date Rows]** เพิ่มการซ่อนแถวที่อยู่นอกเหนือจากวันที่ปัจจุบัน (`datetime.datetime.now().strftime("%Y-%m-%d")`) ในชีต `Processed_Logs` อัตโนมัติ:
  - ในฟังก์ชัน `_apply_excel_formatting()` ตรวจสอบค่าคอลัมน์ `timestamp` ในชีต `Processed_Logs` และตั้งค่า `ws.row_dimensions[row].hidden = True` สำหรับแถวของวันก่อนหน้า
  - เมื่อผู้ใช้เปิดไฟล์ Excel ขึ้นมาอ่าน จะมองเห็นเฉพาะข้อมูลของวันปัจจุบันทันทีโดยไม่ต้องเสียเวลากด Filter วันที่เอง โดยที่ข้อมูลในอดีตทั้งหมดยังคงถูกบันทึกไว้อย่างครบถ้วน 100%
- [X] **[Accel Mode Failed_Orders Append-Only History Log]** ปรับปรุงชีต `Failed_Orders` ให้ทำหน้าที่เป็น Timeline Audit History อย่างแท้จริง:
  - ยกเลิกการลบแถวออกจากชีต `Failed_Orders` เมื่อออเดอร์ถูก Retry จนสำเร็จ เพื่อให้ผู้ใช้สามารถย้อนดูประวัติข้อผิดพลาดในอดีตได้ครบถ้วน 100% แม้ทุกออเดอร์จะเสร็จสิ้นแล้ว
  - ปรับการบันทึกใน `record_failed_order()` ให้เป็นแบบ Append-Only เก็บทุกครั้งที่เกิดข้อผิดพลาดโดยไม่ทับของเดิม
  - ให้ชีต `Processed_Logs` รับหน้าที่เป็น Current State ล่าสุด (อัปเดตสถานะ Failed -> Completed เพียงแถวเดียว) อย่างชัดเจน
- [X] **[Pricing Engine Scoped CP Button & Scanned State Leak Isolation]** แก้ไขปัญหา Index Mismatch ในการเปิด Modal คูปอง และล้าง State ตกค้างข้ามคำสั่งซื้อ:
  - ปรับการค้นหาปุ่มเปิดคูปอง (`btn-coupon`) ใน `scan_matching_cp_candidates_on_smco()` และ `cp_sonic_blow_process()` ให้ค้นหาแบบ Scoped ภายใน DOM Panel ของ SKU นั้นโดยตรง (`target_panel.find_elements(...)`) แทนการใช้ Global Button Array Index ซึ่งอาจหยิบปุ่มผิดตัวหากมีสินค้าบางรายการไม่มีปุ่มคูปอง
  - เพิ่มการล้างค่า `self.last_scanned_smco_coupons = []` และ `self.last_scanned_smco_coupon_details = []` ใน `reconcile_and_verify()` และ `reset_all_display()` ป้องกันข้อมูลคูปองจาก SKU ของออเดอร์ก่อนหน้าหลุดมารายงานใน Remark ของออเดอร์ถัดไป
- [X] **[Accel Mode Completed_Orders Lean Execution Audit Columns]** ปรับลดคอลัมน์ในชีต `Completed_Orders` ให้เหลือเฉพาะ Execution Checklist:
  - กำหนด 3 คอลัมน์หลัก: `['timestamp', 'orders', 'status']` บันทึก 1 แถวต่อ 1 Order อย่างกระชับ สะอาดตา และไม่ซ้ำซ้อนกับ `Processed_Logs`
  - ย้ายรายละเอียดธุรกรรมทั้งหมด (Tracking, บิล, ราคา, Serial Number, รายละเอียดส่วนลด/การปรับราคา) ไปไว้ในชีต `Processed_Logs` ซึ่งทำหน้าที่เป็น Full Transaction Ledger แทน
- [X] **[Accel Mode Processed_Logs Column Reordering & Orders Column Freeze]** ปรับลำดับคอลัมน์ในชีต `Processed_Logs` และตรึงแนว (Freeze Panes) อัตโนมัติ:
  - จัดเรียงลำดับคอลัมน์ใหม่ตามข้อกำหนด: `['timestamp', 'tracking', 'orders', 'bill_no', 'price', 'sn', 'status', 'error_category', 'remark']`
  - ตรึงแนว (Freeze Panes) ไว้ที่คอลัมน์ `orders` (เซลล์ `D2` ตรึง Header และคอลัมน์ A, B, C: `timestamp`, `tracking`, `orders`) ทุกครั้งที่มีการเปิด/อ่านไฟล์ Excel เข้าสู่ State (`_read_accel_file_to_state`) และทุกครั้งที่มีการบันทึกผลลัพธ์
  - ปรับปรุงฟังก์ชัน `_apply_excel_formatting()` ให้คำนวณตำแหน่งคอลัมน์ `orders` แบบ Dynamic และเซ็ต `freeze_panes` อย่างแม่นยำ

### [ver5.3.0] - 2026-10-01

- [X] **[Accel Mode Unified Result Sheet - `Processed_Logs` & Retry Auto-Resolve]** ปรับปรุงโครงสร้างชีตผลลัพธ์ของ Accel Mode ให้ยุบรวม `Completed_Orders` และ `Failed_Orders` เข้าด้วยกันเป็นชีตเดียว `Processed_Logs` แบบ Single Source of Truth:
  - กำหนด 9 คอลัมน์มาตรฐาน: `['timestamp', 'tracking', 'orders', 'status', 'bill_no', 'price', 'sn', 'error_category', 'remark']`
  - แก้ไขปัญหาเลขออเดอร์ซ้ำซ้อนเวลาทำ Retry:
    - เมื่อออเดอร์ไม่ผ่าน บันทึกสถานะเป็น `Failed` พร้อม `error_category` และข้อความ `remark`
    - เมื่อนำออเดอร์กลับมารันใหม่จนผ่าน (`Completed`) ระบบจะอัปเดตแถวเดิมใน `Processed_Logs` จาก `Failed` เป็น `Completed` พร้อมใส่ `bill_no`, `price`, `sn` และแสตมป์เวลาล่าสุด โดยไม่สร้างแถวซ้ำ
    - ลบเลขออเดอร์ที่สำเร็จแล้วออกจากชีต `Failed_Orders` เก่าอัตโนมัติ เพื่อไม่ให้มีรายการที่แก้ผ่านแล้วตกค้างในชีต Failed
  - รักษา Backward Compatibility 100% กับชีต `Completed_Orders` และ `Failed_Orders` เดิม รวมถึงรองรับการปรับ AutoFilter, FreezePanes และ Column Widths ครบถ้วน
- [X] **[Accel Mode Completed_Orders Column Reordering]** ย้ายคอลัมน์ `timestamp` ไปไว้คอลัมน์แรกสุด (Column A / Index 0) ในชีท `Completed_Orders` เพื่อความสะดวกในการตรวจสอบประวัติและเรียงลำดับเวลาการทำงาน:
  - ปรับลำดับคอลัมน์มาตรฐานเป็น `['timestamp', 'tracking', 'orders', 'bill_no', 'price', 'pricing_detail', 'status', 'sn']`
  - ปรับปรุงฟังก์ชัน `record_completed_order()` ใน `functions/accel_mode.py` ให้บันทึกตามโครงสร้างใหม่
  - อัปเดตและจัดโครงสร้างคอลัมน์ในไฟล์ Excel `tables/Accel_mode_uat.xlsx` รวมถึงไฟล์ชุดตัวอย่างใน `assets/tables/` ทั้งหมด
- [X] **[CP Date Auto-Correction & Timezone Normalization]** เพิ่มระบบ Auto-Correction สำหรับวันที่โปรโมชันใน `cp_data_loader.py` และ `pricing_engine.py`:
  - ดักจับกรณี `usage_start_date > usage_end_date` จาก Google Sheets / Excel ที่ติด Locale US (`MM/DD/YYYY`) แล้วทำการ Auto-Swap วันกับเดือนกลับเป็นวันที่ถูกต้อง (เช่น 10 ก.ย. สลับกลับเป็น 9 ต.ค.) ให้อัตโนมัติ
  - แปลงวันที่และเวลาในรูปแบบ ISO UTC (เช่น `"2026-09-10T16:59:59.000Z"`) ให้เป็นเวลาท้องถิ่น Bangkok (UTC+7: `23:59:59`) อัตโนมัติ ป้องกันวันที่ขยับผิดพลาด
  - เพิ่มฟังก์ชัน `swap_day_month()` และ `correct_cp_date_range()` ใน `pricing_engine.py` ครอบคลุมทั้งฝั่ง Cloud GAS และ Local Excel
- [X] **[Google Apps Script & CP Data Dual-Source Sync]** ปรับปรุงระบบซิงค์ข้อมูล CP ระหว่าง Local Excel (`cp_data.xlsx`) และ Google Apps Script Web App ให้รองรับโครงสร้าง 19 คอลัมน์อย่างสมบูรณ์:
  - เพิ่มการส่งฟิลด์คำแนะนำคูปอง (`suggested_cp`, `suggested_usage_start_date`, `suggested_usage_end_date`, `suggested_remark`)
  - อัปเดตคอลัมน์ `last_updated` ด้วยเวลาปัจจุบันเสมอทั้งกรณีเพิ่มแถวใหม่ (Insert) และแก้ไขแถวเดิม (Update)
  - ปรับปรุง `_is_exact_duplicate()` ใน `DualSourceCPLoader` ให้ตรวจสอบทุกฟิลด์เพื่อป้องกันการ skip บันทึกเมื่อมีข้อมูล suggestion ใหม่
- [X] **[Pricing Engine Two-Phase Reconciliation & Safety Verification]** ยืนยันและตรวจสอบความถูกต้องของระบบการปรับราคา (Overcharge / Discount) 2 ขั้นตอน:
  - **Phase 1 (Seller Voucher)**: หากคำสั่งซื้อมีส่วนลดจากผู้ขาย ระบบจะหักยอดส่วนลดจากราคาสินค้าเป้าหมายก่อนเข้าสู่การจับคู่คูปอง
  - **Phase 2 (Price Reconciliation)**:
    - *กรณีราคาเริ่มต้นต่ำกว่าราคาซื้อ (`diff > 0`)*: ปรับเพิ่มราคา (Overcharge) ได้ทันทีตามส่วนต่าง
    - *กรณีราคาเริ่มต้นสูงกว่าราคาซื้อ (`diff < 0`)*: บังคับค้นหาและเลือก Campaign Coupon (CP) พร้อมตรวจสอบ `oc_amount`/`dc_amount` อย่างเข้มงวด หากราคาหลังหักล้างยังไม่ตรงกับราคาเป้าหมาย ระบบจะปฏิเสธการแก้ราคาอัตโนมัติและแจ้งเตือนส่งต่อให้ทีม Production ทันทีเพื่อความถูกต้องของบัญชี

### [ver5.3.0] - 2026-09-24

- [X] **[Accel Mode Multi-SKU Modal Two-Loop Refactoring]** ปรับปรุงโครงสร้างของ `_fill_multi_sku_modal()` ใน `accel_mode.py` ให้แยกเป็น 2 Loops อิสระอย่างชัดเจน (Loop กรอก และ Loop ตรวจสอบ/Reject):
  - **Loop 1 (ลูปการกรอก Serial)**: วนลูปกรอก SN ลงในช่องว่าง (`ng-empty`) จนกระทั่งไม่มีช่องว่างเหลือ (`if not empty_inputs: break`) โดยตัดการยุ่งเกี่ยวกับ Checkbox ออกจากกระบวนการกรอก เพื่อเตรียมพร้อมเข้าสู่ขั้นตอนตรวจสอบ
  - **Loop 2 (ลูปตรวจสอบ ยืนยัน หรือ Reject/Void)**:
    - **Verify Trigger**: รอจนปุ่ม Verify (`_verifyInsertSerial`) หลุดจากสถานะ `disabled` แล้วกดคลิก
    - **ตรวจเช็ค 2 ทางเลือก**:
      - **ทางเลือกที่ 1 (ผ่านทั้งหมด)**: รอจนปุ่ม OK (`_okInsertSerial`) ปลดล็อค -> คลิกปุ่ม OK บันทึก SN ที่ผ่านลง `used_serials` และตัดจากหน่วยความจำ แล้วจบการทำงานทันที (Return True)
      - **ทางเลือกที่ 2 (พบข้อผิดพลาด / Reject)**: เมื่อมีแถวที่เป็นสีแดง (`font-color-secondary-red`):
        - ดึงค่า SN จากแถวแดงโดยตรง (`td[serialNo] -> p` หรือ `input`) เพื่อความแม่นยำ 100% ในการลบ
        - ติ๊ก Checkbox (`input[@ng-model='element.checkBox']`) เฉพาะแถวสีแดงนั้น
        - ลบ SN เสียออกจากหน่วยความจำและตัดออกจาก Excel
        - กดปุ่ม Void โดยระบุ XPath เจาะจง `//div[@class='pull-right']/button[@id='_deleteInsertSerial']` (และคลิกที่ `span`) เพื่อป้องกันการชนกับปุ่มซ้ำที่ซ่อนอยู่ใน DOM ของโมดูลอื่น
        - หน่วงเวลา 1.0 วินาที เพื่อให้ระบบเคลียร์แถวเสียและแสดงช่องว่างใหม่ แล้วหลุดจาก Loop 2 วนกลับไปเข้า **Loop 1** เพื่อกรอก SN ตัวใหม่แทนที่

### [ver5.3.0] - 2026-09-29

- [X] **[Dual-Source CP Loader & Google Apps Script Sync]** เพิ่มโมดูล `DualSourceCPLoader` (`functions/pos/cp_data_loader.py`) รองรับการอ่านและเขียนข้อมูลคูปอง/ส่วนต่างราคาแบบ Real-time ระหว่าง Cloud Google Sheets (ผ่าน Google Apps Script Web App) และ Local Excel (`cp_data.xlsx`):
  - ระบบ In-Memory TTL Cache (120s) และ Fallback ใช้งาน Local Excel อัตโนมัติเมื่อ Offline
  - Client-side & Server-side Deduplication ป้องกันการส่งข้อมูลซ้ำซ้อน ช่วยประหยัดโควตาและลดความหน่วง
  - ระบบ Auto-Learn ส่งข้อมูลการออกบิลที่สำเร็จ (`AUTO_LEARN_SUCCESS`) พร้อมประวัติ `last_used_cp`, `last_order_id`, `last_adjustment_method`, `last_actual_price` ขึ้น Google Sheets ให้ทีมงานใช้งานร่วมกันได้ทันที
  - เพิ่มระบบ Action List "Move to Bottom" เลื่อนแถวที่ไม่มี CP หรือปรับราคาไม่ได้ไปไว้ล่างสุดของตาราง Excel เพื่อให้จัดการต่อง่าย
- [X] **[Early SN Sufficiency Pre-Check]** เพิ่มฟังก์ชัน `check_sn_sufficiency()` ใน `functions/accel_mode.py` และ `autopage_MKII_ver5.x.x.py` ตรวจสอบความพร้อมของ Serial Number ล่วงหน้าก่อนเริ่มยิงข้อมูลเข้าระบบ SMCO POS:
  - ตัดข้ามออเดอร์และบันทึกลง `Failed_Orders` ทันทีหากจำนวน SN ไม่เพียงพอกับ QTY ในคำสั่งซื้อ ประหยัดเวลาและป้องกันการค้างหน้า POS
- [X] **[Accel Multi-QTY Modal Fill Loop Fix]** แก้ไขลูปการกรอก Serial Number ในหน้าต่าง Modal (`_fill_multi_sku_modal`) ให้วนกรอกครบทุกแถวจนถึง `target_qty` โดยกด `ENTER` ให้ AngularJS สร้างแถวใหม่อย่างต่อเนื่องก่อนเข้าสู่ลูปตรวจสอบสถานะความถูกต้อง (เขียว/แดง)

### [ver5.3.0] - 2026-09-16

- [X] **[Accel Mode Multi-QTY Serial Number Modal Flow & Combo Aggregation]** ปรับปรุงระบบกรอก Serial Number (SN) บน SMCO POS ใน Accel Mode ให้รองรับ SKU ที่มี QTY > 1 และสินค้าชุด Combo อย่างสมบูรณ์ แก้ไขปัญหา SN ถูกล้างทิ้งฟรีเมื่อมี SN เสีย:
  - **ปัญหาเดิม**: เมื่อ SKU ต้องการกรอก SN มากกว่า 1 ตัว บอทใช้วิธียิง SN ทีละตัวผ่านช่องค้นหาบนหัวเว็บ SMCO หากตัวแรกผ่านแต่ตัวที่สองไม่ผ่าน กลไกจัดการข้อผิดพลาดเดิมจะไปกดปุ่มถังขยะสีแดง (`btn-danger`) บนตารางตะกร้าสินค้า ซึ่งลบสินค้าทั้งแถวทิ้ง ทำให้ SN ตัวแรกที่ถูกต้องถูกระบบ SMCO ล้างทิ้งไปด้วย และเสียโควตา SN ไปฟรี
  - **ตรรกะใหม่ Multi-QTY (QTY > 1)**:
    - เปลี่ยนไปใช้ **Red Serial Button (`btn-serial` / `ng-redalert`)** เพื่อเปิด Modal จัดการ SN ของสินค้านั้น
    - กรอก SN จากคิวลงในช่องของ Modal ทีเดียวตามจำนวน QTY แล้วกดปุ่มตรวจสอบความถูกต้อง (`_testInsertSerial`)
    - ใช้ **Dynamic Waiting** วนลูปตรวจสอบสถานะปุ่มยืนยัน (`_okInsertSerial`) และแถวที่ผิดพลาด (`.font-color-secondary-red`) พร้อม Safe Buffer Delay ป้องกันปัญหา Timing ช้า-เร็วบนเว็บ SMCO
    - **การจัดการ SN เสียเฉพาะตัว**: หากมีบางแถวใน Modal ขึ้นสีแดง (Serial ไม่ถูกต้อง/ไม่มีในสต็อก) ระบบจะคลิกเลือก Checkbox และกดปุ่มลบเฉพาะตัวที่เสียผ่าน `_deleteInsertSerial` โดยที่แถวสินค้าและ SN ตัวที่ถูกต้องใน Modal ยังคงอยู่ครบถ้วน ไม่กระทบตะกร้าสินค้า
    - บันทึกตัดทอนเฉพาะ SN ตัวที่เสียออกจากข้อมูลคิว พร้อมดึง SN ตัวสำรองตัวใหม่มาเติมใส่ Modal แล้วตรวจสอบซ้ำจนครบ
  - **การจัดการกรณี SN สำรองไม่เพียงพอ (Shortage Handling)**:
    - **โหมด Manual**: ปิดการทำงานอัตโนมัติ ไม่ปิด Modal ทิ้ง และสลับสถานะเป็น `Bot Status: Your Turn (Serial Shortage)` พร้อมแจ้งเตือนใน Log เพื่อให้ผู้ใช้ตัดสินใจหรือหยิบ SN นอกระบบมาเติมเอง
    - **โหมด Auto Invoice**: ปิด Modal อย่างปลอดภัย (`_safe_close_modal`), คืนสิทธิ์ SN ที่ผ่านแล้วแต่ยังไม่ถูกบันทึกกลับเข้าคิวในหน่วยความจำ (`restore_uncommitted_serials`), สั่งบันทึกลงชีต `Failed_Orders` พร้อมระบุสาเหตุ `Serial Shortage`, ล้างตะกร้าสินค้า และกดย้อนกลับไปหน้าแรกเพื่อเริ่มออเดอร์ถัดไป
  - **รองรับ SKU แบบ Combo (สินค้าชุดที่มีเครื่องหมาย `+`)**:
    - ใน `ProductManager.auto_add_all_items`: แตก Combo SKU ออกเป็นสินค้าย่อย หากตัวใดไม่ต้องการ SN จะยิงเข้าตะกร้าสินค้าตามปกติ ส่วนสินค้าย่อยที่ต้องการ SN จะถูกส่งต่อให้ Accel Mode
    - ใน `AccelMode._aggregate_order_skus`: รวมยอด QTY สุทธิของ SKU เดียวกันที่กระจายอยู่หลายบรรทัดหรือใน Combo ชุดต่างๆ ให้เป็นก้อนเดียว ก่อนส่งเข้ากระบวนการเติม SN เพื่อให้ยอดตรงกับแถวบนตะกร้า POS ของ SMCO
  - **Uncommitted Serial Restoration Guard**:
    - เพิ่ม `restore_uncommitted_serials()` ใน `AccelMode` และผูกเข้ากับ `record_failed_with_checkpoint` เพื่อคืน Serial Number ที่บอทดึงไปทดสอบแล้วแต่เกิดเหตุการณ์ Order ล้มเหลวกลางคัน ให้กลับมาอยู่ในคิวพร้อมใช้สำหรับออเดอร์ถัดไปเสมอ ไม่สูญหาย
  - เพิ่มชุดทดสอบอัตโนมัติใน [test_accel_multi_qty_sn.py](<file:///c:/Users/ONLINE_MIS/Desktop/Trans-am%2031-01-2022/Projects/python/Python/projects/auto_page/autopageMKII/tests/test_accel_multi_qty_sn.py>) ผ่านฉลุย 100% (6/6 tests)
- [X] **[Tracking Error Handling: Manual vs Auto Inv Mode]** ปรับปรุงพฤติกรรมเมื่อไม่พบเลข Tracking หรือ Tracking ไม่ครบในขั้นตอน Phase 2 (Payment Page) ให้แยกการทำงานตามโหมดอย่างถูกต้อง:
  - **โหมด Manual (ไม่มีการเปิด `auto_inv`)**:
    - หากหา Tracking ไม่พบ ไม่สั่งย้อนกลับไปหน้าแรก (`self.return_to_first_page()` ถูกยกเลิกสำหรับโหมด Manual)
    - คงสถานะหน้าจออยู่ที่ Phase 2 (หน้าชำระเงิน) ต่อไป โดยบอทจะกรอกข้อมูลส่วนที่เหลือให้ครบถ้วน (เลข Order ใน Remark, ช่องทางการชำระเงิน, PO No., ชื่อลูกค้า, ราคาสุทธิ)
    - แจ้งเตือนใน Log เพื่อให้ผู้ใช้ทราบว่ากรอกข้อมูลอื่นเสร็จแล้ว และรอให้ผู้ใช้ตรวจสอบ/ระบุเลข Tracking เอง แล้วกดปุ่มชำระเงิน (ปุ่มเขียว) ต่อไปได้ทันที
  - **โหมด Auto Invoice (`is_auto_invoice_mode == True`)**:
    - หากหา Tracking ไม่พบ จะตัดรอบส่งเป็น `FAILED` ทันทีโดยเรียก `_handle_auto_inv_accel_abort`
    - บันทึกประวัติข้อผิดพลาดลงชีต `Failed_Orders` ในไฟล์ Excel (`.xlsx`) และตัดออเดอร์ออกจาก Sheet1
    - รายงานสถานะ `FAILED` ลง `report_manager`
    - กดย้อนกลับไปหน้าแรกและสั่งล้างตะกร้า POS (`clean_pos_cart`) ทันทีเพื่อเตรียมเริ่มรอบออเดอร์ถัดไปโดยอัตโนมัติ
  - ปรับปรุงเงื่อนไขใน [payment_handler.py](<file:///c:/Users/ONLINE_MIS/Desktop/Trans-am%2031-01-2022/Projects/python/Python/projects/auto_page/autopageMKII/functions/pos/payment_handler.py>) และ [autopage_MKII_ver5.x.x.py](<file:///c:/Users/ONLINE_MIS/Desktop/Trans-am%2031-01-2022/Projects/python/Python/projects/auto_page/autopageMKII/autopage_MKII_ver5.x.x.py>) (`record_failed_with_checkpoint`)
  - เพิ่มชุดทดสอบใน [test_shopee_tracking_mismatch_accel.py](<file:///c:/Users/ONLINE_MIS/Desktop/Trans-am%2031-01-2022/Projects/python/Python/projects/auto_page/autopageMKII/tests/test_shopee_tracking_mismatch_accel.py>) ครอบคลุมทั้งโหมด Manual และ Auto Invoice ผ่านฉลุย 100%

### [ver5.3.0] - 2026-10-10

- [X] **[Auto Add SKU Network Interception & Coupon Dates Auto-Sync]** ดักจับข้อมูลช่วงวันและคูปองจริง (`startDate`, `endDate`) จาก Network Response `/getProductMasterInfoPOSV3.htm` เมื่อยิงสินค้า (Auto Add SKU):
  - เพิ่มเมธอด `sync_product_master_coupon_dates_to_excel` ใน `functions/pos/pricing_engine.py` สกัด `startDate`, `endDate`, `couponCode`, `remark` จาก `productCouponDetail` ใน response ที่ดักจับได้ทันที
  - อัปเดต `usage_start_date`, `usage_end_date`, `suggested_usage_start_date`, `suggested_usage_end_date` ลง `self.app.cp_df`, `tables/cp_data.xlsx` และ push ขึ้น Google Sheets (GAS) ทันทีที่มีการยิง SKU
  - ปรับปรุง `accel_fill_sku` ใน `functions/accel_mode.py`: สำหรับสินค้าที่ไม่มีใน `accel_file` (สินค้าที่ไม่มี SN เช่น จอภาพ, อุปกรณ์เสริม) ระบบจะทำการแอดสินค้าลงตะกร้า POS ด้วย `AutoAddProduct.auto_add_product` อัตโนมัติ แทนการข้าม
  - ปรับปรุง `record_pos_cart_summary_to_excel`: ให้เขียนทับ `suggested_usage_start_date` และ `suggested_usage_end_date` ด้วยช่วงวันจริงจาก Network Response เสมอ เพื่อขจัดปัญหาวันที่ค้างจากการเดา Regex เดิม
  - เพิ่มชุดทดสอบอัตโนมัติใน `tests/test_coupon_date_suggestion.py` ผ่านครบ 23 ข้อ 100%

### [ver5.3.0] - 2026-09-30

- [X] **[Suggested CP DateTime, Remark & 1-to-1 Column Alignment]** ปรับปรุงระบบบันทึกคูปองแนะนำ (`suggested_cp`) ให้รองรับการเก็บเวลา (Time), Remark และจัดลำดับคอลัมน์ตรงกับคอลัมน์ใช้งานจริง:
  - เพิ่ม `parse_smart_datetime` และ `format_smart_datetime_str` รักษาข้อมูลเวลา (Time เช่น `17/09/2026 00:00:01`, `30/09/2026 23:59:59`) จาก SMCO API และข้อความคูปอง
  - ปรับปรุงตรรกะการเลือกคูปองแนะนำ (`find_suggested_cp_for_discount`):
    - หากมีหลายคูปอง ให้เลือกคูปองที่วันเริ่มใช้งานใหม่สุด (`max(start_date)`)
    - หากวันเริ่มเท่ากัน ให้เลือกคูปองที่สิ้นสุด/หมดอายุไวกว่า (`min(end_date)`)
    - ดึงข้อความ `couponDetailRemark` เก็บเข้า `suggested_remark`
  - แยกและจัดลำดับคอลัมน์ใน `cp_data.xlsx` เป็น 4 คอลัมน์ติดกัน:
    `suggested_cp` | `suggested_usage_start_date` | `suggested_usage_end_date` | `suggested_remark`
    ตรงตามลำดับคอลัมน์ใช้งานจริง (`cp_name` | `usage_start_date` | `usage_end_date` | `remark`) เพื่อให้ผู้ใช้สามารถ Copy-Paste ทั้งบล็อก 4 คอลัมน์ได้ทันทีโดยไม่ต้องจัดเรียงใหม่
  - เพิ่มชุดทดสอบอัตโนมัติใน [test_coupon_date_suggestion.py](file:///c:/Users/Satawad_Ta/Documents/GitHub/Python/projects/auto_page/autopageMKII/tests/test_coupon_date_suggestion.py) ครอบคลุมกฎการเลือกวันที่, เวลา, Remark และโครงสร้างคอลัมน์ ผ่าน 100%
- [X] **[Network Interception & Multi-SKU Combo Coupon Mathematical Aggregation]** เพิ่มระบบดักจับข้อมูลคูปองจาก Network Response และรวมมูลค่าส่วนลดข้าม Sub-SKU ของสินค้าชุด (Combo Set) ทางคณิตศาสตร์:
  - บันทึก Response จาก Network API `/smartcore/smartpos/pointofsales/posmainv3/getProductMasterInfoPOSV3.htm` เมื่อยิงสินค้าแต่ละ SKU ใน `functions/auto_add_product.py` ผ่าน `record_product_master_response`
  - เพิ่ม `get_smco_session_context` ใน `functions/pos/pricing_engine.py` สกัดข้อมูลผู้ใช้และสาขา (`emp_id`, `branch_id`, `store_id`) จาก JWT Token (`sub`) ใน Cookie/Storage อัตโนมัติ เพื่อใช้กรองคูปองเฉพาะสาขาที่ล็อกอิน (`couponBranchs`)
  - เพิ่ม `get_aggregated_combo_coupons` คำนวณผลรวมส่วนลดจริงของแต่ละ Coupon Code (`couponDetailCash + couponDetailDisc`) จากทุก Sub-SKU ในเซ็ต (เช่น `SP1-001420+SP1-001421+...`)
  - ผสานรายการคูปองที่คำนวณส่วนลดรวมแล้วเข้าสู่ `scan_matching_cp_candidates_on_smco` และ `find_suggested_cp_for_discount` ทำให้ระบบสามารถจับคู่และแนะนำ `suggested_cp` สำหรับสินค้าชุดได้แม่นยำ 100% แม้ใน Remark จะไม่ได้ระบุราคาเป้าหมายไว้
  - เพิ่มชุดทดสอบอัตโนมัติใน `tests/test_coupon_date_suggestion.py` ผ่านฉลุย 100%

### [ver5.3.0] - 2026-09-15

- [X] **[Address Dropdown Exact Match Priority]** แก้ไขปัญหาการเลือก อำเภอ/เขต/จังหวัด ใน `select_li_from_dropdown` ผิดพลาดเมื่อคำค้นหาเป็นคำย่อยของคำอื่น (เช่น ค้นหา "วัฒนา" แต่ระบบไปเลือก "ทวีวัฒนา"):
  - ปรับปรุงตรรกะใน [autopage_MKII_ver5.x.x.py](<file:///c:/Users/ONLINE_MIS/Desktop/Trans-am%2031-01-2022/Projects/python/Python/projects/auto_page/autopageMKII/autopage_MKII_ver5.x.x.py>) ให้ตรวจสอบและคลิกรายการที่เป็น Exact Match (`txt == th_val or txt == en_val`) ก่อนเสมอในรอบแรก เพื่อป้องกันปัญหา Substring Match ที่ทำให้คำค้นหาสั้นไปจับคู่โดนคำยาวที่อยู่ลำดับก่อนหน้า
  - หากไม่พบ Exact Match จะเลือกตาม Index จาก API (`matched_item_idx`) ซึ่งตรงกับลำดับรายการที่แสดงใน Select2 Dropdown ของ SMCO
  - คง Fallback ด้วย Partial Match และ `Keys.ENTER` ไว้เฉพาะกรณีที่ Index เกินขอบเขตของตัวเลือกใน DOM

### [ver5.3.0] - 2026-09-11

- [X] **[Test Mode Accel Auto-Advance on Pass]** เพิ่มระบบข้ามไปออเดอร์ถัดไปอัตโนมัติใน Test Mode เมื่อเปิดรันคู่กับ Accel Mode + Auto Invoice:
  - หาก `is_testing == True` และรันบน `is_accel_mode == True` คู่กับ `is_auto_invoice_mode == True`:
    - **กรณี Test ผ่าน (All OK)**: บันทึกข้อมูลออเดอร์ที่ทดสอบสำเร็จลงไฟล์ Accel (`deduct_accel_file_data`, `record_completed_order`), รายงานผลลง `report_manager.finish_order("SUCCESS")`, กดย้อนกลับไปหน้าแรก (`return_to_first_page`), ล้างตะกร้าสินค้า (`clean_pos_cart`), และส่งสัญญาณให้คิวของ Accel Mode ดำเนินการออเดอร์ถัดไปได้ทันทีอย่างต่อเนื่องโดยไม่ติดค้างที่หน้าจอ
    - **กรณี Test ไม่ผ่าน (Fail)**: บอทจะหยุดการทำงานทันที, ปิด Accel Mode (`is_accel_mode_activated = False`), ปรับสถานะป้ายเป็น `Bot Status: Your Turn (Test Failed)` และค้างหน้าจอไว้เพื่อให้ผู้ใช้เข้ามาตรวจสอบสาเหตุได้อย่างแม่นยำ
    - **กรณีทดสอบแบบ Manual ออเดอร์เดี่ยว (ไม่ใช่ Accel Mode)**: คงพฤติกรรมเดิมไว้ทุกประการ โดยบอทจะหยุดที่ Checkpoint ตามที่เลือกเพื่อให้ผู้ใช้ตรวจสอบและดำเนินการต่อเอง
- [X] **[Pre-selected Default CP Pairing Recommendation]** เพิ่มระบบแนะนำคูปองแบบคู่ผสม (คูปองเริ่มต้น + คูปองที่ต้องเพิ่ม) เมื่อตรวจพบคูปองที่ถูกเลือกเป็นค่าเริ่มต้น (`btn-primary`) บนหน้าต่างคูปองของ SMCO:
  - ใน `scan_matching_cp_candidates_on_smco` ตรวจสอบสถานะปุ่ม `btn-primary` เพื่อดึงรหัสคูปองที่ถูกเลือกอยู่แล้ว (รวมทั้ง Default CP และ Seller Voucher) เก็บเข้า `last_preselected_smco_coupons`
  - ใน `find_suggested_cp_for_discount` คำนวณคูปองแนะนำใหม่แล้วนำมาเชื่อมคู่กับคูปองเริ่มต้น เช่น `'CP2608280058 CP2608310072'`
  - ใน `_raise_missing_cp_guide` แจ้งเตือนแจกแจงชัดเจนว่าสินค้ามีคูปองเริ่มต้นใด และต้องเพิ่มคูปองใด พร้อมบันทึกรหัสคู่ผสมลงในคอลัมน์ `suggested_cp` ของ `cp_data.xlsx` ทันที เพื่อให้ผู้ใช้คัดลอกไปใช้ใน `cp_name` ได้โดยไม่ต้องเปิดดูหน้าเว็บเอง
  - เพิ่มชุดทดสอบอัตโนมัติ 7 ข้อใน `tests/test_preselected_coupon_recommendation.py` ผ่านฉลุย 100%
- [X] **[Dynamic Smart Wait & Flexible Regex for Coupon Suggestion]** ปรับปรุงระบบสแกนคูปองบน SMCO (`scan_matching_cp_candidates_on_smco`) และการแกะวันที่:
  - อัปเกรดการรอเปิด Modal จากเดิม 0.4 วินาที (8 * 0.05s) เป็น **Dynamic Smart Wait สูงสุด 3.0 วินาที** (30 * 0.1s) เพื่อรองรับสินค้าชุดหลาย SKU (Combo Pack) ที่ AngularJS ใช้เวลาเรนเดอร์ Modal นานกว่าปกติ แก้ปัญหารายการคูปองว่างเปล่าจนไม่เกิด `suggested_cp`
  - ปรับปรุง `extract_coupon_date_range` ให้รองรับรูปแบบวันที่หลากหลายทั้ง พ.ศ./ค.ศ., ปี 2 หลัก (`26`), ตัวคั่นขีด/ทับ/จุด (`/`, `-`, `.`) และคำเชื่อม (`-`, `to`, `ถึง`, `~`)
  - อัปเดตชุดทดสอบ `tests/test_coupon_date_suggestion.py` ครอบคลุมรูปแบบวันที่ใหม่ทั้งหมด ผ่านฉลุย 100%
- [X] **[Multi-SKU Combo Set Remark Target Price Suggestion]** เพิ่มระบบตรวจจับราคาเป้าหมายจาก Remark ของคูปองสำหรับสินค้าเซ็ต (1 รายการ มีหลาย SKU):
  - สำหรับสินค้าที่เป็นเซ็ตหลาย SKU บนหน้า POS จะถูกแยกเป็นหลายแถว ทำให้ส่วนลดรายชิ้นที่แสดงใน Popup (เช่น `321.-`) ไม่ตรงกับส่วนต่างราคารวมของทั้งชุด (เช่น `1,827.-`)
  - เพิ่มฟังก์ชัน `extract_target_price_from_text` ดึงราคาเป้าหมายจากช่อง `couponDetailRemark` และ Description ของคูปอง เช่น `'Dynamic ก.ย. Shp ราคา 9673'` -> ได้ราคาเป้าหมาย `9673.0`
  - ปรับปรุง `find_suggested_cp_for_discount` ให้รับพารามิเตอร์ `expected_price` และจับคู่คูปองจากราคาใน Remark ร่วมกับการตรวจวันที่ ทำให้ระบบสามารถแนะนำ `suggested_cp` (เช่น `CP2609090005`) ให้กับสินค้าเซ็ตได้อย่างแม่นยำ 100% แม้ส่วนลดต่อชิ้นจะไม่ตรงกับส่วนต่างราคารวม
  - เพิ่มชุดทดสอบอัตโนมัติใน `tests/test_coupon_date_suggestion.py` ผ่านฉลุย 100%

### [5.2.5LITE] - 2026-09-09

- [X] **[Seller Voucher CP Integration & SSOT Pricing Guard]** ปรับปรุงระบบคำนวณราคาเพื่อรองรับการเปลี่ยนผ่านของ Seller Voucher ไปเป็น Campaign Coupon (CP) บน SMCO POS:
  - ปรับปรุง `OrderFinancials.recalculate()` ใน `functions/pos/pricing_engine.py` ให้อ่านค่า `โค้ดส่วนลดชำระโดยผู้ขาย` / `ส่วนลดจากร้านค้า` ทั้งในระดับแถวสินค้าและระดับออเดอร์ นำไปหักออกจากราคาคาดหวัง (`item_expected_prices`) ของ SKU เป้าหมาย เพื่อให้บอทค้นหาและเลือก CP ใน `cp_data.xlsx` ที่มีมูลค่าส่วนลดตรงกับ Seller Voucher
  - ปรับปรุง `ProductManager.verify_item_price()` และ `verify_total_price()` ใน `functions/product_manager.py` ให้ใช้ `OrderFinancials` เป็น Single Source of Truth (SSOT) ในการเปรียบเทียบราคาต่อชิ้นและยอดรวมตะกร้าสินค้าบน POS แทนการคำนวณราคาแบบเดิม
  - ป้องกันข้อผิดพลาด `KeyError: 'เลขอ้างอิง SKU'` ใน `verify_item_price()` เมื่อมีค่าจัดส่งหรือไม่มีคอลัมน์ SKU ในแถวเสริม
  - เพิ่มชุดทดสอบอัตโนมัติ `tests/test_seller_voucher_pricing.py` ครอบคลุมการคำนวณของ OrderFinancials, การจับคู่ CP ของ PricingReconciler และการตรวจราคาของ ProductManager ผ่านฉลุย 100%
- [X] **[Accel Mode Queue Skipping & Shifting Fix]** แก้ไขปัญหา Accel Mode ข้ามออเดอร์เว้นออเดอร์ (1 -> 3 -> 5) ที่เกิดจากการลบแถวออเดอร์ที่สำเร็จออกจาก Excel แล้ว Index ของแถวที่เหลือถอยร่นขึ้นมา 1 ตำแหน่งแต่ตัวนับวนลูปส่งค่า `count + 1` โดยเปลี่ยนสถาปัตยกรรมลูปเป็น **Processed Queue Tracker** ตรวจจับและหยิบออเดอร์แรกในรายการที่ยังไม่ถูกเริ่มรันในรอบนั้นเสมอ (`processed_orders`) พร้อมรองรับกรณีออเดอร์ Failed หรือถูกข้าม (ไม่ลบแถวออกจาก Sheet1 แต่ไม่วนซ้ำออเดอร์เดิม) และเพิ่มชุดทดสอบอัตโนมัติ 3 เคสใน `tests/test_accel_mode_queue.py`
- [X] **[CP Sonic Blow Multi-Item Modal Fix]** แก้ไขปัญหา `Demonic CP Bot inner Exception Error: Message: element not interactable` ใน `functions/pos/pricing_engine.py` (`cp_sonic_blow_process` และ `scan_matching_cp_candidates_on_smco`) ซึ่งทำให้บอทเลือกคูปองได้ไม่ครบทุก SKU เมื่อมีหลายรายการ:
  - เพิ่มระบบตรวจเช็คและรอให้ modal backdrop (`.modal-backdrop`, `.modal.in`) ปิดสนิทก่อนคลิกปุ่มคูปองของ SKU ถัดไป
  - เพิ่ม `scrollIntoView` เลื่อนปุ่มคูปองให้อยู่กึ่งกลางหน้าจอก่อนคลิก
  - ใช้การคลิกด้วย Selenium ปกติ (`.click()`) ร่วมกับจังหวะพักรอ (`0.35s`) ให้ AngularJS digest cycle และ DOM เรนเดอร์เสร็จสมบูรณ์ เพื่อเลี่ยงการถูกตรวจจับจากการคลิกด้วย JavaScript
- [X] **[POS Fast Cart Clear Optimization]** ปรับปรุงระบบล้างสินค้าตกค้างบนตะกร้า POS (`Cart Sanitation Guard`) ก่อนเริ่มออเดอร์ใหม่ ให้ใช้ Fast Clear โดยคลิกปุ่มเคลียร์ `//span[@id='select2-memberSearch-container']//span[@class='select2-selection__clear']` พร้อมตรวจจับและกดยืนยัน Pop-up SweetAlert2 (`OK`/`ตกลง`) อัตโนมัติ แทนการรีโหลดหน้า `posmainv3.htm` แบบเดิม ช่วยลดเวลาการทำงานได้อย่างมาก พร้อมคง Fallback รีโหลดหน้าเว็บหากไม่พบปุ่มเคลียร์
- [X] **[Final Page Payment Loop]** ปรับปรุงลูป `process_final_payment()` ใน `functions/pos/payment_handler.py` ไม่ให้ข้ามหรือหลุดการทำงานก่อนเวลา โดยสั่งกรอกข้อมูลหน้าท้าย (PO No, Customer Name, Cash, CN Remark) ให้ครบถ้วน แล้วรอในลูปจนกว่าบอทจะชำระเงินสำเร็จ (ตรวจพบหน้าต่างปิดลง) หรือผู้ใช้กดย้อนกลับไปหน้าที่ 1
- [X] **[Accel Mode Excel Integrity & Sheet Isolation]** แก้ไขปัญหาไฟล์ Accel Excel เสียหายและชีตหาย รวมถึงบัค `ValueError: ไม่พบออเดอร์ ... ในไฟล์นำเข้า` ใน `functions/accel_mode.py`:
  - เพิ่ม `_get_main_sheet_name()` ตรวจหาชีตข้อมูลหลักอัตโนมัติ (ไม่หยิบชีต `Completed_Orders` หรือ `Failed_Orders`)
  - บังคับระบุ `sheet_name` ในการอ่าน `pd.read_excel()` ให้ตรงกับชีตหลักทุกจุด
  - ปรับปรุง `_save_df_to_excel()` ให้บันทึกข้อมูลแบบแยกชีตด้วย `openpyxl` โดยไม่ลบชีตอื่นทิ้ง
  - ป้องกัน `KeyError: 'cp'` กรณีไฟล์ Excel นำเข้าไม่มีคอลัมน์ `cp`
- [X] **[Address Tokenization]** นำ `PyThaiNLP` (`word_tokenize`) และ `RapidFuzz` เข้ามาช่วยตัดคำและทำความสะอาดที่อยู่ (`clean_address`) รองรับที่อยู่ที่พิมพ์ติดกันเป็นพรืดและคำย่อการปกครองซ้ำซ้อน
- [X] **[Test / Batch Report System]** เพิ่มโมดูล `TestReportManager` (`functions/utils/report_manager.py`) บันทึกและสรุปสถานะการสร้างลูกค้า (`customer_status`) และการแก้ไขที่อยู่ (`address_status`) พร้อมระบบ Export รายงานออกมาเป็นไฟล์ Excel อัตโนมัติในโฟลเดอร์ `reports/`
- [X] **[Final Page Element Verification Guard]** เพิ่มฟังก์ชัน `verify_final_page_elements()` และระบบ Auto-recovery ใน `functions/pos/payment_handler.py` ตรวจสอบความครบถ้วนของ PO No. (`#textbox81037000102`), Customer Name (`#textbox81037000101`), ยอดเงิน Cash (`#ripCash00`), หมายเหตุ (`cnRemark`) และยอดคงเหลือ (`wrimagecard-lightGray == 0.00`) ก่อนกดปุ่มเขียว (`#btnPayment`) พร้อมชุดทดสอบอัตโนมัติ 6 ข้อใน `tests/test_final_page_validator.py`
- [X] **[Test Mode Segmented Checkpoints]** เพิ่มระบบเลือกจุดหยุดใน Test Mode (`test_mode_frame`) ด้วย `CTkOptionMenu` แบบไดนามิก (แสดงเฉพาะเมื่อกด `Ctrl+Alt+T`) รองรับ 5 ระดับจุดหยุด: [1] หลังเลือกลูกค้า [2] หลังตรวจที่อยู่ [3] หลังยิงสินค้า/คูปองหน้าแรก [4] หลังกรอกหน้าท้าย (ก่อนกดปุ่มเขียว) [5] ไม่หยุด-รันจนจบวงรอบ พร้อมระบบส่งมอบหน้าจอ (`Your Turn`) และชุดทดสอบใน `tests/test_test_mode_checkpoints.py`
- [X] **[Add Customer Test Shortcut & Validation System]** เพิ่มโมดูล `CustomerModalTestHandler` (`functions/pos/customer_test_handler.py`) พร้อมปุ่มลัด `[🧪 Test Add Customer]` บน UI (และคีย์ลัด `Ctrl+Alt+C`) สำหรับทดสอบเปิดหน้าต่างสร้างลูกค้า กรอก `memNameTh`/`memNameEn` (ค่าเดียวกันเสมอ), `identity` (Tax ID), `addressCustomer` และตรวจสอบ dropdowns 4 ตัว (Province, District, SubDistrict, Zip) ทั้งภาษาไทย/อังกฤษ และตรวจสอบสถานะปุ่ม `//button[@ng-click='saveNewMember()']` ว่า attribute `disabled="disabled"` หลุดหายไปเมื่อกรอกครบ พร้อมระบบบันทึกรายงานผลการทดสอบลงไฟล์ Excel ในโฟลเดอร์ `reports/` อัตโนมัติ และชุดทดสอบครบ 5 เคสใน `tests/test_customer_modal_test_handler.py`

### [5.2.4LITE / 5.2.5] - 2026-08-27

- [X] **[Accel Mode / Multi-QTY Serial Modal Retry Guard]** แก้ไขปัญหาบอทคลิกเปิด Modal Serial ไม่สำเร็จแล้วค้างวนลูปหาช่องกรอก SN ในหน้า POS (เกิดจาก `find_elements` เจอ element ใน DOM แต่ไม่ได้เช็ค `is_displayed()`, ปัญหา index ไม่ตรงเมื่อกรองเฉพาะ `ng-redalert`, และการคลิกเร็วเกินไปก่อน Angular settle) โดยปรับเปลี่ยนไปค้นหาปุ่มจาก Ancestor Panel ของ SKU โดยตรง, หน่วงเวลาและ scroll เข้า view, รอสถานะ `ng-redalert` และเพิ่มระบบ Retry Click หาก Modal ยังไม่แสดงผลจริงบนหน้าจอ
- [X] **[GAS / CP Data Date Sync & Textual Period Support]** แก้ไขปัญหาการซิงค์วันที่คูปองลง Google Sheet ที่แสดงผลวัน-เดือนสลับกัน (US locale auto-coercion) และการตกหล่นของ field aliases (`suggested_start_date`, `suggested_end_date`, `remark`) ในโหมดอัปเดตแถวเดิม โดยปรับปรุง `doPost(e)` ให้แปลงวันที่เป็น `Date` object และกำหนด number format เป็น `dd/MM/yyyy` พร้อมปรับ `pricing_engine.py` รองรับข้อความชื่อเดือนภาษาไทย/อังกฤษ (เช่น `period 1-31 oct 2026`, `10-30 Sep 2026`) และการจับคู่คูปองคอมโบใน `sync_product_master_coupon_dates_to_excel`
- [X] **[Print]** ปรับ `print_pdf_silence_sumatra` ในทั้ง `ver5.x.x.py` และ `ver5.2.4LITE.py` เป็นแบบ Non-blocking (`subprocess.Popen`) แก้ปัญหา Tkinter Not Responding
- [X] **[Payment]** ปรับปรุง XPath ปุ่มชำระเงินเป็น `//div[contains(@class,'wrimagecard')]//a[@id='btnPayment']` พร้อมระบบ Retry และแก้ปัญหา Popup LockAcquisitionException
- [X] **[Pricing Engine]** แยกโมดูล `functions/pos/pricing_engine.py` (OrderFinancials & POSPricingReconciler) เป็น Single Source of Truth ป้องกันคำนวณซ้ำซ้อน
- [X] **[Safety Net]** เพิ่มระบบ Auto-retry กดปุ่มชำระเงินซ้ำอัตโนมัติทุก 3 วินาที หากค้างหน้าชำระเงินโดยไม่มี Popup
- [X] **[Tracking]** เพิ่มระบบตรวจเช็ค Package Card และ Tracking Number ก่อนออกบิล หากไม่ครบจะยกเลิกออเดอร์เข้า Failed_Orders ทันที
- [X] **[CP/DC Multi-Candidate]** เพิ่มระบบ Ambiguity Guard หากพบคูปองตรงกันมากกว่า 1 ตัวบน SMCO จะหยุดปรับราคาและแจ้งเตือน User เพื่อความปลอดภัย
- [X] **[Logging / Error Handling]** ปรับปรุง order_search ให้บันทึกเลข Order, ประเภท Exception, ข้อความ Error และ Stacktrace ลง Log พร้อมบันทึกลง Failed_Orders ของ Accel file
- [X] **[Log Rotation & Retention]** ตั้งค่า Loguru จำกัดขนาดไฟล์ Log ที่ 10 MB พร้อมหมุนไฟล์อัตโนมัติ (Rotation), บีบอัดไฟล์เก่าเป็น .zip (Compression), เก็บย้อนหลัง 15 วัน (Retention) และบังคับ UTF-8
- [X] **[Completed_Orders Multi-Tracking]** ปรับ `record_completed_order` ใน Accel mode ให้แยกบันทึก 1 Row ต่อ 1 Tracking Number พร้อมจับคู่ SKU และ SN ของแต่ละ Tracking อัตโนมัติ
- [X] **[Cancelled Order SN Guard]** ป้องกันค่า SN ตกค้างใน Order ที่ถูกยกเลิก/ข้าม โดยล้าง `used_serials` ก่อนเริ่มรอบค้นหาและหลังบันทึกทุกครั้ง พร้อมบล็อกไม่ให้เขียน SN ลงแถวที่ถูกยกเลิก
- [X] **[In-Memory SN Recovery]** แก้ปัญหา SN หายจาก Memory เมื่อรอบก่อนหน้า Abort/Fail กลางคัน (เช่น ติดปรับราคา) โดยสั่งซิงค์ `obj_data_from_accel_file` จาก `accel_df_state` ก่อนเริ่มยิง SN ทุกครั้ง ทำให้สามารถยิง SN ได้ตามปกติเมื่อวนกลับมารันใหม่
- [X] **[Order State Leak Guard]** ป้องกันการนำข้อมูลสินค้าของออเดอร์ก่อนหน้ามาออกบิลซ้ำ เมื่อค้นหาออเดอร์ใหม่ไม่พบในไฟล์นำเข้า โดยรีเซ็ต `self.items = []`, สั่งตัดการทำงานของ `operation_thread` ทันที, บันทึกลง `Failed_Orders`, และเพิ่ม Safeguard บล็อกไม่ให้เริ่มรันถ้า `self.items` ว่างเปล่า
- [X] **[Real-time Self-Verification & Cart Sanitation]** เพิ่มระบบตรวจสอบตัวเองแบบ Real-Time (1) เช็คความถูกต้องกับตาราง Marketplace โดยตรงใน `verify_item_qty` (2) ตรวจสอบแบบสองทิศทาง (Bidirectional Check) ดักจับสินค้าแปลกปลอม/สินค้าตกค้างบน POS ทันที (3) ระบบ Cart Sanitation รีโหลดหน้า POS อัตโนมัติหากพบสินค้าตกค้างบนตะกร้าก่อนเริ่มออเดอร์ใหม่ พร้อมชุด Automated Test 7 ข้อ
- [X] **[Sonic Blow CP Selector Optimization]** ปรับปรุง Locator ปุ่ม Coupon บน SMCO POS เป็น XPath `//button[contains(@class,'btn-coupon') and contains(@ng-click,'display')]` ทั้งใน `sonic_blow_cp_selector` และ `scan_matching_cp_candidates_on_smco` แก้ปัญหาตรวจพบ element แฝง (8 elements แทนที่จะเป็น 4) ซึ่งทำให้เกิดข้อผิดพลาด `element not interactable` สลับเว้นตัว พร้อมทั้งตัด Delays ที่หน่วงเวลาออก คืนความเร็วในการทำงานสูงสุดโดยยังคง Retry และ Backdrop Clearance Logic ไว้อย่างสมบูรณ์

### [5.2.0LITE - 5.2.3LITE]

#### Added & Fixed

- [X] **[CP Data Sync]** เพิ่มระบบ `scan_and_sync_missing_cp_data()` ซิงค์ราคาที่ต้องออกบิลได้ทันทีที่อัปเดตไฟล์ `cp_data.xlsx`
- [X] **[Accel Mode]** ย้าย Order ที่สำเร็จเข้าชีต `Completed_Orders` และตัด Serial ที่ใช้แล้วออกจากไฟล์ Excel ทันที
- [X] **[SN Modal Support]** รองรับการกรอก Serial Number ผ่าน Modal กรณีปุ่ม Checkbox ปกติไม่แสดง
- [X] **[Hotkeys]** เพิ่มคีย์ลัด `Ctrl + Alt + T` สำหรับเปิด Test Mode

### [5.0.0LITE - 5.1.5LITE]

#### Added & Fixed

- [X] **[CustomTkinter]** ย้าย UI มาใช้ `customtkinter` เพื่อให้รองรับ Responsive Scaling ตามความละเอียดหน้าจอ
- [X] **[Address Corrector]** ปรับปรุงการตรวจสอบ Address รองรับภาษาไทย-อังกฤษ และตัดอักขระพิเศษ (เช่น `\u200B`, `\u00A0`, `·`)
- [X] **[Tax Name Formatter]** จัดมาตรฐานชื่อนิติบุคคล แปลงคำย่อ (บมจ., หจก., สนญ.) ให้อยู่ในฟอร์แมตที่ถูกต้อง
- [X] **[Auto Inv Mode]** เพิ่มโหมดกรอกสินค้าและคำนวณส่วนต่างราคาอัตโนมัติ

### [4.0.0 - 4.2.2]

#### Added & Fixed

- [X] **[SMCO v8.0]** ปรับปรุง Locator XPath ให้รองรับระบบ Smart Core เวอร์ชันใหม่
- [X] **[Finish Button]** เพิ่มปุ่ม Finish (ปุ่มซิ่ง) สำหรับปิดจ็อบออเดอร์อย่างรวดเร็ว
- [X] **[Pricing Logic]** เพิ่มฟังก์ชัน Overcharge (OC) และ Discount (DC)

### [3.0.0 - 3.2.2]

#### Added & Fixed

- [X] **[SumatraPDF]** เริ่มใช้งาน SumatraPDF สำหรับ Silent Printing
- [X] **[Stop Button]** เพิ่มปุ่มหยุดการทำงาน (Stop Button) รองรับการขัดจังหวะในลูป
- [X] **[Serial State]** ปรับปรุง State การตัด Serial Number ป้องกันการดึงเลขเดิมซ้ำ
