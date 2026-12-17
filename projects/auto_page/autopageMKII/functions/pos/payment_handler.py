import gc
import re
import threading
import time
from typing import Any, Optional

from loguru import logger
from selenium.common.exceptions import InvalidSessionIdException
from selenium.webdriver.common.by import By
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


class POSPaymentHandler:
    """
    Handles POS Final Payment page workflows:
    - Waiting and detecting the Payment summary page
    - Filling Remark (Order No) & applying Tracking Number
    - Selecting Payment Channel (Shopee / LAZ / Transfer)
    - Calculating and entering Final Price into Cash input
    - Entering PO No. & Customer Name
    - Checking wrimagecard balance and clicking Green Button (#btnPayment) with retries
    - Handling and validating the Final Success / Error Popup (swal2) and triggering receipt print & Excel updates
    """

    def __init__(self, bot: Any, strict_green_button: bool = False):
        self.bot = bot
        self.app = bot.app
        self.driver = bot.driver
        self.wait50 = bot.wait50
        self.last_page: Optional[WebElement] = None
        # True (เปิดใน dev เท่านั้น): popup ที่ไม่มีเลขบิลจะกดปุ่มเขียวซ้ำหลัง verify ผ่านเท่านั้น (ดู _verified_green_retry)
        # False (ค่าเดิม): พฤติกรรมเดิมของไฟล์ที่ deploy แล้ว (LITE) ไม่เปลี่ยน
        self.strict_green_button = bool(strict_green_button)

    @property
    def cus_order(self) -> str:
        return self.app.cus_order.get()

    def _find_payment_input(self, input_code: str, timeout: float = 0.0) -> Optional[WebElement]:
        """
        ค้นหา input ของหน้าชำระเงินด้วย Angular inputCode (IP005 = PO No, IP002 = Name)
        เพราะ id ของ input ถูกสร้างใหม่ทุกครั้งที่ payment row ถูกเพิ่ม จึงต้องรอให้ row โผล่ก่อน
        """
        deadline = time.monotonic() + max(0.0, timeout)
        script = """
            var code = arguments[0];
            var inputs = document.querySelectorAll('input');
            for (var i = 0; i < inputs.length; i++) {
                var el = inputs[i];
                if (!(el.offsetWidth || el.offsetHeight || el.getClientRects().length)) continue;
                try {
                    var scope = angular.element(el).scope();
                    if (scope && scope.type && scope.type.inputId &&
                        scope.type.inputId.inputCode === code) {
                        return el;
                    }
                } catch (err) {}
            }
            return null;
        """
        while True:
            try:
                element = self.driver.execute_script(script, input_code)
            except Exception as err:
                print(f"Cannot search payment input {input_code}: {err}")
                element = None
            if isinstance(element, WebElement):
                return element
            if time.monotonic() >= deadline:
                return None
            time.sleep(0.15)

    def process_final_payment(self) -> bool:
        """
        Executes the final payment page loop and billing submission.
        Returns True if payment and billing completion succeeded, False otherwise.
        """
        if getattr(self.bot, 'is_forbid', False) or getattr(self.bot, 'is_skip', False):
            print("process_final_payment: Order is cancelled/forbidden/skipped. Bypassing final payment immediately.")
            logger.info(f"Order: {getattr(self.bot, 'cus_order', '')} is cancelled/skipped, bypassing final payment.")
            return False

        self.bot.autofinal = True
        while self.bot.autofinal and not self.bot.operation_thread.is_set():
            if hasattr(self.bot, 'check_abort'):
                self.bot.check_abort()
            self.app.is_bot_browser_busy.set(False)
            print("Enter final loop")
            print("Waiting for element to appear")

            while self.bot.parent.winfo_exists() and not self.bot.operation_thread.is_set():
                if hasattr(self.bot, 'interruptible_sleep'):
                    self.bot.interruptible_sleep(0.55)
                else:
                    time.sleep(0.55)
                saler_name_input_element = None
                title_attribute = ""
                is_final_page_displayed = False

                # / ตรวจสอบการเข้าหน้าท้ายว่าติดปัญหาไหม
                while not self.bot.operation_thread.is_set():
                    try:
                        # 1. ตรวจสอบว่าหน้าสุดท้าย (Payment / ชำระเงิน) โผล่มาหรือยัง
                        some_last_page_text_element_xpath = "//*[contains(text(),' Payment: ') or contains(text(), 'ชำระเงิน:') or contains(text(), 'CN Reason')]"
                        final_page_elements = self.driver.find_elements(
                            By.XPATH, some_last_page_text_element_xpath
                        )
                        is_final_page_displayed = any(el.is_displayed() for el in final_page_elements)

                        # ถ้าตรวจพบหน้าสุดท้ายแล้ว ให้หลุดลูปเพื่อไปทำขั้นตอนชำระเงิน
                        if is_final_page_displayed:
                            break

                        # 2. ถ้ายังไม่พบหน้าสุดท้าย แสดงว่ายังอยู่หน้า 1 หรือกำลังเปลี่ยนหน้า
                        saler_elements = self.driver.find_elements(
                            By.CSS_SELECTOR, '#select2-salePersonSearch-container'
                        )
                        if saler_elements:
                            saler_name_input_element = saler_elements[0]
                            title_attribute = saler_name_input_element.get_attribute("title") or ""
                        else:
                            saler_name_input_element = None
                            title_attribute = ""

                        # ยังอยู่หน้าแรก รอให้ผู้ใช้กดไปหน้าสอง (Payment)
                        time.sleep(1)
                        continue

                    except InvalidSessionIdException:
                        print("Invalid session ID. Attempting to relaunch driver.")
                        self.app.update_log("❌ Browser session lost. Attempting to relaunch the browser...")
                        logger.error(f"Order: {self.cus_order} - Browser session lost during final page wait loop.")
                        self.bot.reconnect_driver()
                        try:
                            self.driver.switch_to.window(self.bot.merged_dict['SMCO :: เปิดการขาย'])
                        except Exception as sw_err:
                            print(f"Cannot switch to SMCO window after reconnect: {sw_err}")
                        time.sleep(1)
                        continue

                    except Exception as err:
                        err_str = str(err).lower()
                        if "target window already closed" in err_str or "no such window" in err_str:
                            print("Browser window is closed. Exiting wait loop.")
                            self.bot.autofinal = False
                            break
                        else:
                            print(f"Waiting for final page... ({type(err).__name__})")
                            time.sleep(1)
                            continue

                if not self.bot.autofinal:
                    break

                # Extract employee name from title
                matched_obj = re.search(r"^[A-Z0-9?]+", title_attribute)
                emp_name_from_element = matched_obj.group() if matched_obj else ""

                if not is_final_page_displayed:
                    if emp_name_from_element == "":
                        print("Emp name disappeared")
                        break
                    else:
                        continue

                # ตอนนี้ยืนยันว่าเข้าหน้า Payment แล้ว
                self.app.is_bot_browser_busy.set(True)
                time.sleep(0.55)
                print("Page Payment")

                # Check or reload last_page element
                reload = False
                if not hasattr(self, "last_page") or not isinstance(self.last_page, WebElement):
                    reload = True
                else:
                    try:
                        _ = self.last_page.text
                    except Exception as err:
                        print("Old last_page element stale, reloading:", err)
                        reload = True

                if reload:
                    print("Reloading last_page element...")
                    while not self.bot.operation_thread.is_set():
                        try:
                            self.last_page = self.driver.find_element(
                                By.XPATH, '/html/body/div[2]/div[3]/div[6]/div[1]/span[1]'
                            )
                            print("Reloaded last_page successfully")
                            break
                        except Exception as e:
                            try:
                                self.last_page = self.driver.find_element(
                                    By.XPATH, "//*[contains(normalize-space(), 'Payment:') or contains(normalize-space(), 'ชำระเงิน:')]"
                                )
                                print("Reloaded last_page via text fallback successfully")
                                break
                            except Exception:
                                pass
                            print("Cannot reload last_page element:", e)
                            time.sleep(0.5)

                if self.last_page and any(kw in (self.last_page.text or '') for kw in ["Payment", "ชำระเงิน"]):
                    try:
                        # 1. Collect and apply Tracking Number & Order No to Remark Modal
                        time.sleep(0.75)
                        remark_text = self.cus_order
                        is_accel = bool(hasattr(self.app, 'is_accel_mode') and self.app.is_accel_mode.get()) or bool(
                            hasattr(self.app, 'is_accel_mode_activated') and self.app.is_accel_mode_activated.get())
                        is_auto_inv = bool(hasattr(self.app, 'is_auto_invoice_mode')
                                           and self.app.is_auto_invoice_mode.get())

                        if getattr(self.app, 'tracking_from_data_complete', False):
                            print(f"Tracking จาก data ครบ: {self.app.tracking_from_data} ข้าม collect_tracking")
                            self.app.update_log(
                                f"✅ เลข tracking มีใน data ครบ ({len(self.app.tracking_from_data)} รายการ) ไม่ต้องย้อนไป shopee"
                            )
                            self.bot.tracking_manager.trackings = list(self.app.tracking_from_data)
                        else:
                            expected_tracking_count = (
                                len(self.app.filter_data)
                                if
                                hasattr(self.app, 'filter_data') and self.app.filter_data is
                                not None and not getattr(self.app.filter_data, 'empty', True) else None)
                            try:
                                self.bot.tracking_manager.collect_tracking(
                                    remark_text, expected_count=expected_tracking_count)
                            except Exception as track_err:
                                if is_auto_inv:
                                    print(
                                        f"Tracking collection failed in auto_inv: {track_err}, returning SMCO to first page and logging failed order...")
                                    marketplace = self.app.marketplace_target.get() if hasattr(self.app, 'marketplace_target') else "Marketplace"
                                    fail_msg = f"เลข Tracking บน {marketplace}  ไม่ครบตามจำนวน Package หรือหาไม่พบ: {
                                        track_err} "
                                    return self._handle_auto_inv_accel_abort(fail_msg, category="TRACKING_ERROR")
                                else:
                                    print(
                                        f"Tracking collection failed in manual mode: {track_err}. Staying on payment page without returning...")
                                    self.app.update_log(
                                        f"⚠️ {track_err} -> ไม่พบ Tracking (โหมด Manual: อยู่หน้าชำระเงินต่อ ไม่ย้อนกลับ)")
                                    self.bot.tracking_manager.trackings = []

                        # กรอก Order ไปที่ cnRemark และ modal (ref1RemarkTemp), Tracking ไปที่ ref2/ref3RemarkTemp
                        self.bot.tracking_manager.apply_tracking_to_final_page(order_no=self.cus_order)

                        # 3. Select Payment Type and Calculate final_price
                        time.sleep(0.75)
                        final_price = 0
                        if self.app.marketplace_target.get() == 'SHOPEE':
                            final_price = (self.app.sum_price + self.app.cus_ship_cost.get()) - self.app.cus_seller_voucher.get()
                            if self._find_payment_input("IP005", timeout=0.0) is None:
                                try:
                                    channel_key = f"{self.bot.operation_states.get('purchased_channel')}"
                                    channel = self.bot.channel_options.get(channel_key, "SHOPEE")
                                    print("Payment channel:", channel)
                                    payment_type_btn_element = self.driver.find_element(
                                        By.XPATH, f"//a//label[text()='{channel}']")
                                    self.driver.execute_script("arguments[0].click();", payment_type_btn_element)
                                except Exception:
                                    payment_type_btn_element = self.driver.find_element(
                                        By.XPATH, "//a[contains(., 'Transfer') and @ng-click='addPaymentType(btnsubList)']")
                                    self.driver.execute_script("arguments[0].click();", payment_type_btn_element)

                        elif self.app.marketplace_target.get() == 'LAZADA':
                            final_price = self.app.sum_price - self.app.cus_seller_voucher.get()
                            payment_type_btn_element = self.driver.find_element(By.XPATH, "//a[contains(., 'LAZ')]")
                            self.driver.execute_script("arguments[0].click();", payment_type_btn_element)

                        self.app.final_price = final_price

                        #/ 4. Fill PO No.
                        try:
                            po_no_input_element = self._find_payment_input("IP005", timeout=6.0)
                            if po_no_input_element is None:
                                po_no_input_element = self.driver.find_element(
                                    By.XPATH, "//input[@id='textbox81037000102']")
                            self.bot.js_input_value(po_no_input_element, self.cus_order)
                        except Exception as e:
                            print("Cannot fill PO No:", e)

                        # 5. Toggle CN Ref Flag if dev user or finish order triggered
                        if self.app.user_id.get() == "62078" or self.app.is_finish_order_triggered.get():
                            try:
                                cn_flag_element = self.driver.find_element(By.CSS_SELECTOR, '#cnRefFlag')
                                self.driver.execute_script("arguments[0].click();", cn_flag_element)
                            except Exception as cn_err:
                                print("Cannot toggle cnRefFlag:", cn_err)
                                
                        #! คือไร deplecated เพราะเป็น element ที่หาไม่เจอ
                        try:
                            self.driver.find_element(
                                By.XPATH,
                                '/html/body/div[1]/div[2]/div[6]/form/div[2]/div/div[5]/div[3]/div[1]/div[1]/div/div/div/div/div[2]/center/button[2]'
                            ).click()
                        except Exception:
                            pass

                        # 6. Fill Customer Name into textbox81037000101
                        cus_name_val = self.app.cus_name.get() if self.app.cus_name.get() else self.cus_order
                        final_cus_name_input_element = self._find_payment_input("IP002", timeout=3.0)
                        if final_cus_name_input_element is None:
                            final_cus_name_input_element = self.driver.find_element(
                                By.XPATH, "//input[@id='textbox81037000101']")
                        self.bot.js_input_value(final_cus_name_input_element, cus_name_val)

                    except Exception as err:
                        print("Final page form filling failed, skip to waiting for price:", err)
                        if is_auto_inv:
                            cat = "TRACKING_ERROR" if "tracking" in str(err).lower() else "GENERAL_ERROR"
                            return self._handle_auto_inv_accel_abort(
                                f"เกิดข้อผิดพลาดในการกรอกข้อมูลหน้าท้าย: {err} ", category=cat)
                        break

                    # 7. Enter final price into ripCash00
                    try:
                        print("Auto enter price:", final_price)
                        final_price_element = self.driver.find_element(By.XPATH, "//input[@id='ripCash00']")
                        self.bot.js_input_value(final_price_element, final_price)
                    except Exception as e:
                        print("auto_final_price broken:", e)

                    # / 7.1 Check price mismatch in Manual Mode (not auto_inv)
                    if not is_auto_inv:
                        returned = self.check_and_prompt_price_mismatch(final_price)
                        if returned:
                            continue

                    self.app.is_bot_browser_busy.set(False)
                    print("กรอกข้อมูลหน้าท้ายเรียบร้อย: รอผู้ใช้กดปุ่มเขียว หรือกดย้อนกลับไปหน้าที่ 1")
                    if not self.bot.tracking_manager.trackings:
                        self.app.update_log(
                            "⚠️ ไม่พบเลข Tracking: กรอกข้อมูลอื่นหน้าท้ายเรียบร้อยแล้ว รอผู้ใช้ตรวจสอบ/ใส่ tracking และกดปุ่มชำระเงิน (ปุ่มเขียว)")
                    else:
                        self.app.update_log(
                            "✅ กรอกข้อมูลหน้าท้ายเรียบร้อย: รอผู้ใช้กดปุ่มชำระเงิน (ปุ่มเขียว) หรือกดย้อนกลับไปหน้า 1")

                    # 8. Test Mode Guard: Checkpoint 4 (หยุดหลังกรอกหน้าท้าย - ก่อนกดปุ่มเขียว)
                    if hasattr(
                            self.bot, 'should_stop_at_test_checkpoint') and self.bot.should_stop_at_test_checkpoint(
                            "4. หลังกรอกหน้าท้าย (ก่อนกดปุ่มเขียว)"):
                        verification = self.verify_final_page_elements(
                            expected_po=self.cus_order,
                            expected_cus_name=cus_name_val,
                            expected_price=final_price,
                        )
                        is_all_ok = bool(verification.get("all_ok"))
                        status_text = "✅ ครบถ้วน (All OK)" if is_all_ok else "❌ ไม่ครบถ้วน"
                        print(f"[Test Mode Checkpoint 4] Final page verification: {status_text} -> {verification}")
                        self.app.update_log(
                            f"[Test Mode] ตรวจสอบหน้าท้ายก่อนกดปุ่มเขียว: {status_text}"
                        )

                        # ตรวจสอบเงื่อนไข Auto-advance: Test Mode + Accel Mode + Auto Invoice Mode คู่กัน
                        is_accel = bool(hasattr(self.app, 'is_accel_mode') and self.app.is_accel_mode.get())
                        is_auto_inv = bool(hasattr(self.app, 'is_auto_invoice_mode')
                                           and self.app.is_auto_invoice_mode.get())
                        is_auto_advance = is_accel and is_auto_inv

                        if is_auto_advance:
                            if is_all_ok:
                                self.app.update_log(
                                    "🚀 [Test Mode + Accel] ผลการ Test หน้าท้ายผ่าน (All OK)! กำลังบันทึกผลและกดย้อนกลับเพื่อเริ่ม Order ถัดไป...")
                                logger.info(
                                    f"Order: {self.cus_order} - Test Mode Checkpoint 4 passed in Accel+AutoInv mode. Auto-advancing to next order.")

                                # 1. บันทึกผลการทดสอบลงไฟล์ Accel
                                try:
                                    tracking_no = (
                                        ", ".join(self.bot.tracking_manager.trackings)
                                        if hasattr(self.bot, 'tracking_manager') and self.bot.tracking_manager.trackings
                                        else ""
                                    )
                                    used_sns = getattr(self.app.accel_mode, "used_serials", [])
                                    pricing_detail = getattr(self.app, 'last_pricing_detail', "")
                                    self.app.accel_mode.deduct_accel_file_data(
                                        self.cus_order, sku_serials=used_sns, remove_order=True, update_memory=True
                                    )
                                    self.app.accel_mode.record_completed_order(
                                        self.cus_order,
                                        tracking=tracking_no,
                                        bill_no="TEST_MODE",
                                        status="TEST_SUCCESS (หน้าท้ายครบถ้วน/All OK)",
                                        price=str(round(final_price, 2)),
                                        serials=used_sns,
                                        pricing_detail=pricing_detail
                                    )
                                except Exception as rec_err:
                                    logger.warning(f"บันทึกผล Accel mode test ล้มเหลว: {rec_err}")

                                # 2. รายงาน Report Manager
                                if hasattr(self.app, 'report_manager'):
                                    self.app.report_manager.finish_order(self.cus_order, overall_status="SUCCESS")

                                # 3. กดย้อนกลับไปหน้าแรก และ ล้างตะกร้า POS
                                self.return_to_first_page()
                                time.sleep(0.5)
                                if hasattr(self.bot, 'clean_pos_cart'):
                                    self.bot.clean_pos_cart()

                                self.bot.autofinal = False
                                return True
                            else:
                                # Test ไม่ผ่าน: หยุดการทำงานทันทีเพื่อให้ผู้ใช้ตรวจสอบจุดผิดพลาด
                                err_details = [
                                    k for k, v in verification.items()
                                    if k != 'all_ok' and isinstance(v, dict) and not v.get('ok', False)]
                                msg_fail = f"❌ [Test Mode Checkpoint 4] ข้อมูลหน้าท้ายไม่ครบถ้วน ({err_details}) บอทหยุดเพื่อให้ผู้ใช้ตรวจสอบ"
                                print(msg_fail)
                                self.app.update_log(msg_fail)
                                logger.error(f"Order: {self.cus_order} - {msg_fail}")

                                if hasattr(self.app, 'report_manager'):
                                    self.app.report_manager.finish_order(
                                        self.cus_order, overall_status="FAILED", note=str(err_details))

                                if hasattr(self.app, 'is_accel_mode_activated'):
                                    self.app.is_accel_mode_activated.set(False)

                                if hasattr(self.app, 'display_bot_status_label'):
                                    self.app.display_bot_status_label.configure(
                                        text="Bot Status: Your Turn (Test Failed)",
                                        fg_color="#ff2b2b",
                                        text_color="#ffffff",
                                    )

                                self.bot.autofinal = False
                                return False

                        # Single test (ไม่ใช่ Accel Mode): รักษาพฤติกรรมเดิม (หยุดหน้าท้าย ให้ผู้ใช้ตรวจสอบ/กดต่อเอง)
                        self.bot.autofinal = False
                        return True

                    # 9. Loop รอผู้ใช้กดปุ่มเขียว หรือกดย้อนกลับไปหน้าที่ 1
                    while not self.bot.operation_thread.is_set() and self.bot.autofinal:
                        time.sleep(0.5)

                        # กรณีที่ 1: ตรวจสอบว่าผู้ใช้กดย้อนกลับไปหน้าแรก (Page 1) หรือไม่
                        try:
                            final_page_elements = self.driver.find_elements(
                                By.XPATH, some_last_page_text_element_xpath
                            )
                            is_still_final_page = any(el.is_displayed() for el in final_page_elements)
                        except Exception:
                            is_still_final_page = False

                        if not is_still_final_page:
                            print("ตรวจพบว่าออกจากหน้า Payment แล้ว (กดย้อนกลับไปหน้าแรก)")
                            self.app.update_log("🔙 ตรวจพบการย้อนกลับไปหน้าแรก รอให้ผู้ใช้เข้าหน้า Payment อีกครั้ง...")
                            self.last_page = None
                            break  # ออกจากลูปนี้ เพื่อกลับไปลูปหลักด้านบนที่รอเข้าหน้า Payment ใหม่

                        # กรณีที่ 2: ตรวจสอบว่าผู้ใช้กดปุ่ม Finish Order ในโปรแกรม (CTk GUI) หรือไม่
                        if self.app.is_finish_order_triggered.get():
                            # บล็อกการกดปุ่มชำระเงินหากมี SKU ไม่ตรงในโหมด Manual
                            if not is_auto_inv:
                                pm = getattr(self.bot, 'ProductManager', None)
                                if pm and hasattr(pm, 'verify_item_qty'):
                                    try:
                                        qty_chk = pm.verify_item_qty()
                                        if isinstance(qty_chk, dict) and any(
                                            not v.get("ok", True)
                                            for v in qty_chk.values()
                                            if isinstance(v, dict)
                                        ):
                                            print("❌ [Payment Guard] ตรวจพบ SKU ยังไม่ตรง บล็อกการคลิก Finish Order")
                                            self.app.update_log(
                                                "❌ ตรวจพบ SKU บน POS ไม่ตรงกับ Order กรุณาแก้ไขก่อนกดชำระเงิน")
                                            self.app.is_finish_order_triggered.set(False)
                                            continue
                                    except Exception as sku_guard_err:
                                        print("Error in SKU finish_order guard:", sku_guard_err)

                            try:
                                verification = self.verify_final_page_elements(
                                    expected_po=self.cus_order,
                                    expected_cus_name=cus_name_val,
                                    expected_price=final_price,
                                )
                                if not verification.get("all_ok", False):
                                    print(
                                        f"⚠️ [Payment Verification] Initial check failed: {verification}. Attempting auto-recovery..."
                                    )
                                    self.app.update_log(
                                        "⚠️ ข้อมูลหน้าท้ายยังไม่ครบ กำลังพยายามเติมค่าซ้ำอัตโนมัติ..."
                                    )
                                    self._recover_missing_elements(
                                        verification, final_price, cus_name_val
                                    )
                                    time.sleep(0.5)
                                    verification = self.verify_final_page_elements(
                                        expected_po=self.cus_order,
                                        expected_cus_name=cus_name_val,
                                        expected_price=final_price,
                                    )

                                if verification.get("all_ok", False):
                                    time.sleep(0.5)
                                    print(
                                        "✅ All final page elements verified! Clicking btnPayment with retries..."
                                    )
                                    self.app.update_log(
                                        "✅ ตรวจสอบข้อมูลหน้าท้ายครบถ้วน กำลังกดปุ่มชำระเงิน (ปุ่มเขียว)..."
                                    )
                                    self._click_green_button_verified("กดปุ่มเขียวหลังตรวจหน้าท้ายครบ", expected_price=final_price)
                                else:
                                    failed_fields = [
                                        k
                                        for k, v in verification.items()
                                        if k != "all_ok" and not v.get("ok", False)
                                    ]
                                    err_msg = (
                                        f"ไม่สามารถกดปุ่มเขียวได้ เนื่องจากข้อมูลหน้าท้ายไม่ครบถ้วน: {failed_fields}"
                                    )
                                    print(f"❌ {err_msg}")
                                    self.app.update_log(f"❌ {err_msg}")
                                    logger.error(f"Order: {self.cus_order} - {err_msg}")
                                    is_accel = bool(hasattr(self.app, 'is_accel_mode') and self.app.is_accel_mode.get()) or bool(
                                        hasattr(self.app, 'is_accel_mode_activated') and self.app.is_accel_mode_activated.get())
                                    is_auto_inv = bool(hasattr(self.app, 'is_auto_invoice_mode')
                                                       and self.app.is_auto_invoice_mode.get())
                                    if is_auto_inv:
                                        return self._handle_auto_inv_accel_abort(
                                            err_msg, category="VERIFICATION_FAILED")
                                    elif "balance" in failed_fields:
                                        bal_val = verification.get("balance", {}).get("value")
                                        if bal_val is None:
                                            bal_val = self._get_remaining_balance()
                                        pos_price = self.pos_total_from_change(final_price, bal_val)
                                        diff = round(bal_val, 2)
                                        dialog_kwargs = {
                                            "target_price": final_price,
                                            "pos_price": pos_price,
                                            "diff": diff,
                                        }
                                        order_no = self._get_active_order_no()
                                        if order_no:
                                            dialog_kwargs["order_no"] = order_no
                                        should_return = self.prompt_price_mismatch_dialog(**dialog_kwargs)
                                        if should_return:
                                            self.return_to_first_page()
                                            self._set_your_turn_if_back_on_first_page(wait_seconds=3.0)
                                            self.last_page = None
                                            break
                                        self._set_your_turn_if_back_on_first_page(wait_seconds=3.0)
                            except Exception as e:
                                print(f"Verification and payment submission failed: {e}")
                                logger.error(f"Verification and payment error: {e}")
                            finally:
                                self.app.is_finish_order_triggered.set(False)

                        # กรณีที่ 3: ตรวจสอบว่า Popup สรุปการชำระเงิน (swal2-content) โผล่มาหรือยัง
                        # (เกิดขึ้นเมื่อผู้ใช้กดปุ่มเขียวบนหน้าเว็บเอง หรือ บอทกดให้สำเร็จ)
                        try:
                            final_popups = self.driver.find_elements(By.XPATH, "//div[@class = 'swal2-content']")
                            if any(fp.is_displayed() for fp in final_popups):
                                print("🎉 ตรวจพบ Popup สรุปการชำระเงิน (swal2-content)")
                                self.app.update_log("🎉 ตรวจพบหน้าต่างสรุปบิล กำลังดำเนินการบันทึกและพิมพ์...")
                                popup_success = self.final_popup_handler(is_etax=False, operation_obj=self.bot)
                                self.bot.autofinal = False
                                return popup_success
                        except Exception as pop_check_err:
                            pass

                    # ถ้าหลุดลูปด้านบนโดยที่ยังไม่ได้ return popup_success (เช่น ผู้ใช้กดย้อนกลับ)
                    # ให้วนกลับไปรอบใหม่ของ while self.bot.parent.winfo_exists()
                    continue

                else:
                    actual_txt = self.last_page.text if self.last_page else 'None'
                    print(f"last_page text was '{actual_txt}', expected 'Payment' or 'ชำระเงิน'")
                    time.sleep(1)
                    continue

        print("operation_thread is set or autofinal is false, exit final loop")
        return True

    def _click_green_button_verified(self, context: str, expected_price: Optional[float] = None) -> bool:
        """กดปุ่มเขียว (#btnPayment) ทางเดียวที่อนุญาต: verify หน้าท้ายก่อนเสมอ และกดด้วย Selenium click เท่านั้น

        - ถ้า verify ไม่ผ่าน (PO, ชื่อ, ripCash00 ไม่เท่าเป้า, Change ไม่เป็น 0, ปุ่มไม่พร้อม) จะไม่กด
        - ไม่มี JS click fallback: ถ้า Selenium click ไม่ได้ ก็ไม่กด และแจ้งผ่าน log/GUI
        คืน True เมื่อสั่งกดแล้ว, False เมื่อไม่กด
        """
        verification = self.verify_final_page_elements(
            expected_po=self.cus_order,
            expected_cus_name=None,
            expected_price=expected_price,
        )
        if not verification.get("all_ok", False):
            failed_fields = [k for k, v in verification.items() if k != "all_ok" and not v.get("ok", False)]
            label = "ไม่กดปุ่มเขียวซ้ำ" if "ซ้ำ" in context else "ไม่กดปุ่มเขียว"
            msg = f"⛔ {label} ({context}): หน้าท้ายยังไม่ตรงกับเป้า {failed_fields}"
            print(msg)
            self.app.update_log(msg)
            logger.error(f"Order: {self.cus_order} - {msg}")
            return False

        try:
            btn_payment = self.driver.find_element(
                By.XPATH, "//div[contains(@class,'wrimagecard')]//a[@id='btnPayment']")
        except Exception:
            btn_payment = self.driver.find_element(By.XPATH, "//a[@id='btnPayment']")
        # scrollIntoView ไม่ใช่การกด จึงใช้ได้; การกดจริงต้องเป็น Selenium click เท่านั้น
        self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", btn_payment)
        time.sleep(0.2)
        try:
            btn_payment.click()
        except Exception as click_err:
            msg = f"⛔ กดปุ่มเขียว ({context}) ด้วย Selenium ไม่สำเร็จ: {click_err}"
            print(msg)
            self.app.update_log(msg)
            logger.error(f"Order: {self.cus_order} - {msg}")
            return False
        logger.info(f"Order: {self.cus_order} - กดปุ่มเขียวแล้ว ({context})")
        return True

    def dismiss_swal_popup(self) -> str:
        """ปิด SweetAlert2 popup ที่ค้างหน้าท้าย

        - ถ้ามีปุ่มยืนยัน (swal2-confirm) ที่มองเห็นอยู่ ให้กดปุ่มนั้นก่อน (popup error บางอันมีปุ่มแต่ไม่ยอมปิดด้วยการกด overlay)
        - ถ้าไม่มีปุ่มที่มองเห็น ค่อยกด overlay ด้วย JS (popup ที่ไม่มีปุ่ม OK ปิดได้ด้วยการกดพื้นหลัง)
        คืนค่า "button", "overlay" หรือ "none" ตามทางที่ใช้
        ไม่ใช่ปุ่มเขียว จึงอนุญาตให้ใช้ JS click ได้
        """
        try:
            buttons = self.driver.find_elements(
                By.XPATH, "//button[contains(@class,'swal2-confirm')]")
        except Exception:
            buttons = []
        for btn in buttons:
            try:
                if not btn.is_displayed():
                    continue
            except Exception:
                continue
            try:
                btn.click()
            except Exception:
                self.driver.execute_script("arguments[0].click();", btn)
            return "button"

        try:
            self.driver.execute_script("document.querySelector('.swal2-overlay').click();")
            return "overlay"
        except Exception:
            return "none"

    def verify_final_page_elements(
        self,
        expected_po: Optional[str] = None,
        expected_cus_name: Optional[str] = None,
        expected_price: Optional[float] = None,
    ) -> dict:
        """
        ตรวจสอบว่าข้อมูลใน Element ต่างๆ บนหน้าท้าย (Payment Page) มีค่าครบถ้วนและถูกต้องก่อนกดปุ่มเขียว
        - PO No. (textbox81037000102)
        - Customer Name (textbox81037000101)
        - Final Price (ripCash00)
        - CN Remark (posPaymentHead.data.cnRemark)
        - Remaining Balance (wrimagecard-lightGray) ต้องเป็น 0.00
        - Payment Button (#btnPayment) ต้องแสดงผลและพร้อมคลิก
        """
        target_po = expected_po if expected_po is not None else self.cus_order
        target_name = (
            expected_cus_name
            if expected_cus_name is not None
            else (
                self.app.cus_name.get()
                if hasattr(self.app, 'cus_name') and self.app.cus_name.get()
                else self.cus_order
            )
        )
        target_price = (
            expected_price
            if expected_price is not None
            else getattr(self.app, 'final_price', 0.0)
        )

        results: dict = {
            "po_no": {"ok": False, "value": "", "expected": target_po},
            "cus_name": {"ok": False, "value": "", "expected": target_name},
            "cash_price": {"ok": False, "value": None, "expected": target_price},
            "cn_remark": {"ok": False, "value": "", "expected": target_po},
            "balance": {"ok": False, "value": None, "expected": 0.0},
            "btn_payment": {"ok": False},
            "all_ok": False,
        }

        # 1. Check PO No.
        try:
            po_el = self._find_payment_input("IP005", timeout=1.0)
            if po_el is None:
                po_el = self.driver.find_element(By.XPATH, "//input[@id='textbox81037000102']")
            actual_po = (po_el.get_attribute("value") or "").strip()
            results["po_no"]["value"] = actual_po
            results["po_no"]["ok"] = bool(actual_po) and (
                not target_po or target_po in actual_po or actual_po == target_po
            )
        except Exception as e:
            results["po_no"]["error"] = str(e)

        # 2. Check Customer Name
        try:
            name_el = self._find_payment_input("IP002", timeout=1.0)
            if name_el is None:
                name_el = self.driver.find_element(By.XPATH, "//input[@id='textbox81037000101']")
            actual_name = (name_el.get_attribute("value") or "").strip()
            results["cus_name"]["value"] = actual_name
            results["cus_name"]["ok"] = bool(actual_name)
        except Exception as e:
            results["cus_name"]["error"] = str(e)

        # 3. Check Cash Input (ripCash00)
        try:
            cash_el = self.driver.find_element(By.XPATH, "//input[@id='ripCash00']")
            actual_cash_str = (
                (cash_el.get_attribute("value") or "").replace(",", "").strip()
            )
            if actual_cash_str != "":
                actual_cash = float(actual_cash_str)
                results["cash_price"]["value"] = actual_cash
                if target_price is not None:
                    results["cash_price"]["ok"] = abs(actual_cash - float(target_price)) < 0.01
                else:
                    results["cash_price"]["ok"] = True
            else:
                results["cash_price"]["value"] = None
                results["cash_price"]["ok"] = False
        except Exception as e:
            results["cash_price"]["error"] = str(e)

        # 4. Check CN Remark
        try:
            remark_el = None
            try:
                remark_el = self.driver.find_element(
                    By.XPATH, "//textarea[@ng-model='posPaymentHead.data.cnRemark']"
                )
            except Exception:
                remark_el = self.driver.find_element(
                    By.XPATH, "//div[@class='col-sm-4 nopadding']/textarea"
                )
            actual_remark = (remark_el.get_attribute("value") or "").strip()
            results["cn_remark"]["value"] = actual_remark
            results["cn_remark"]["ok"] = bool(actual_remark) and (
                not target_po or target_po in actual_remark
            )
        except Exception as e:
            results["cn_remark"]["error"] = str(e)

        # 5. Check Remaining Balance (wrimagecard-lightGray)
        try:
            balance_el = None
            try:
                balance_el = self.driver.find_element(
                    By.XPATH, "//div[contains(@class, 'wrimagecard-lightGray')]"
                )
            except Exception:
                balance_el = self.driver.find_element(
                    By.XPATH,
                    "//div[@class='col-sm-12    wrimagecard-lightGray wrimagecard-topimage ng-binding']",
                )
            balance_text = balance_el.text.strip().replace(",", "")
            balance_val = float(balance_text)
            results["balance"]["value"] = balance_val
            results["balance"]["ok"] = abs(balance_val) < 0.01
        except Exception as e:
            results["balance"]["error"] = str(e)

        # 6. Check Payment Button (#btnPayment)
        try:
            btn_el = self.driver.find_element(
                By.XPATH, "//div[contains(@class,'wrimagecard')]//a[@id='btnPayment']"
            )
            results["btn_payment"]["ok"] = btn_el.is_displayed()
        except Exception as e:
            try:
                btn_el = self.driver.find_element(By.XPATH, "//a[@id='btnPayment']")
                results["btn_payment"]["ok"] = btn_el.is_displayed()
            except Exception as e2:
                results["btn_payment"]["error"] = str(e2)

        results["all_ok"] = all(
            v.get("ok", False) for k, v in results.items() if k != "all_ok"
        )

        # บันทึกยอดก่อนกดปุ่มเขียว: PO, ชื่อลูกค้า, order, tracking, Amount, ยอด POS, Receive, Change
        pos_total = None
        try:
            pm = getattr(self.bot, 'ProductManager', None)
            if pm and hasattr(pm, 'verify_item_price'):
                pos_total = self.pos_total_from_price_rows(pm.verify_item_price())
        except Exception:
            pos_total = None
        try:
            trk = getattr(getattr(self.bot, 'tracking_manager', None), 'trackings', []) or []
            tracking_txt = ", ".join(str(t) for t in trk)
        except Exception:
            tracking_txt = ""
        logger.info(
            f"[ยอดก่อนกดปุ่มเขียว] Order={self.cus_order} | PO={results['po_no'].get('value')} | "
            f"ชื่อลูกค้า={results['cus_name'].get('value')} | Tracking={tracking_txt} | "
            f"Amount(ripCash00)={results['cash_price'].get('value')} | Receive(เป้า)={target_price} | "
            f"ยอด POS={pos_total} | Change={results['balance'].get('value')} | ผ่านทั้งหมด={results['all_ok']}"
        )

        status_icon = "✅" if results["all_ok"] else "❌"
        print(f"[POSPaymentHandler.verify_final_page_elements] {status_icon} Verification: {results}")
        return results

    def _recover_missing_elements(
        self,
        verification: dict,
        final_price: float,
        cus_name_val: str,
    ) -> None:
        """
        พยายามกรอกข้อมูลในช่องที่ตรวจสอบแล้วพบว่ายังไม่ผ่าน/หลุดหาย
        """
        # เติม PO No.
        if not verification.get("po_no", {}).get("ok", False):
            try:
                print("⚠️ Auto-recovery: Re-filling PO No...")
                po_el = self._find_payment_input("IP005", timeout=3.0)
                if po_el is None:
                    po_el = self.driver.find_element(By.XPATH, "//input[@id='textbox81037000102']")
                self.bot.js_input_value(po_el, self.cus_order)
            except Exception as e:
                print(f"Failed to recover PO No: {e}")

        # เติม Customer Name
        if not verification.get("cus_name", {}).get("ok", False):
            try:
                print("⚠️ Auto-recovery: Re-filling Customer Name...")
                name_el = self._find_payment_input("IP002", timeout=3.0)
                if name_el is None:
                    name_el = self.driver.find_element(By.XPATH, "//input[@id='textbox81037000101']")
                self.bot.js_input_value(name_el, cus_name_val)
            except Exception as e:
                print(f"Failed to recover Customer Name: {e}")

        # เติม Final Price
        if not verification.get("cash_price", {}).get("ok", False):
            try:
                print("⚠️ Auto-recovery: Re-filling Cash Price...")
                price_el = self.driver.find_element(By.XPATH, "//input[@id='ripCash00']")
                self.bot.js_input_value(price_el, final_price)
            except Exception as e:
                print(f"Failed to recover Cash Price: {e}")

        # เติม CN Remark
        if not verification.get("cn_remark", {}).get("ok", False):
            try:
                print("⚠️ Auto-recovery: Re-filling CN Remark...")
                remark_xpath = "//div[@class='col-sm-4 nopadding']/textarea[@ng-model='posPaymentHead.data.cnRemark']"
                el = self.driver.find_element(By.XPATH, remark_xpath)
                self.bot.js_input_value(el, self.cus_order)
            except Exception as e:
                print(f"Failed to recover CN Remark: {e}")

    def final_popup_handler(self, is_etax: bool = False, operation_obj: Any = None) -> bool:
        """
        Monitors for the SweetAlert2 popup after clicking the green payment button.
        Extracts receipt number, prints receipt, and updates Excel records.
        """
        self.app.is_bot_browser_busy.set(False)
        loop_counter = 0

        while not self.bot.operation_thread.is_set():
            time.sleep(1)
            loop_counter += 1

            # Periodic Garbage Collection (every ~60 seconds)
            if loop_counter % 60 == 0:
                print(f"Performing garbage collection... (Loop count: {loop_counter})")
                gc.collect()

            try:
                final_popup = self.driver.find_element(By.XPATH, """//div[@class = 'swal2-content']""")
                self.bot.check_for_refresh_popup(final_popup)
                convert_full_tax_modal_element = self.driver.execute_script(
                    """ return document.querySelector("div[id='convertFullTaxModal']"); """
                )
                is_final_page = self.driver.find_element(
                    By.XPATH, '/html/body/div[2]/div[3]/div[6]/div[1]/span[1]')
            except Exception as loop_err:
                continue

            if final_popup.is_displayed():
                self.app.is_bot_browser_busy.set(True)
                print("final pop-up has displayed!")
                try:
                    time.sleep(0.5)

                    # Extract alert text from swal2-content
                    alert_text = ""
                    try:
                        alert_text = self.driver.find_element(By.XPATH, """//div[@class = 'swal2-content']""").text
                    except Exception:
                        pass

                    match = re.search(r'(?:ABB-)?B\d+-\w.*\d+-\d+', alert_text)
                    print(f"match: {match}, alert_text: '{alert_text}'")

                    if match:
                        inv_number = match.group()
                        print("inv_number: ", inv_number)
                        self.app.update_log(f'เลขบิล: {inv_number}')
                        self.bot.current_checkpoint = f"สร้างใบเสร็จสำเร็จ (เลขบิล: {inv_number})"

                        # E-tax flow if required
                        if is_etax and inv_number != "":
                            print("has etax")
                            try:
                                self.bot.etax_reprint(inv_number)
                            except Exception as e:
                                print(f"etax_reprint error: {e}")
                                logger.error(f"etax_reprint error: {e}")
                            self.bot._update_accel_on_complete(inv_number, is_etax=True)
                            time.sleep(0.75)
                            return True

                        # Update Excel record
                        self.bot._update_accel_on_complete(inv_number, is_etax=False)

                        # Close popup overlay (คลิกพื้นหลังสีดำ)
                        print("click container!")
                        self.driver.execute_script("document.querySelector('.swal2-overlay').click();")

                        # Wait for canvas/PDF embed to load & trigger print
                        self.wait50.until(EC.visibility_of_element_located(
                            (By.XPATH, '/html/body/div[2]/div[3]/div[10]/div/div[2]/div[2]/div/embed')
                        ))
                        time.sleep(1)

                        try:
                            self.bot.get_pdf_src_and_print(inv_number)
                            self.bot.current_checkpoint = "พิมพ์เอกสารใบเสร็จสำเร็จ"
                        except Exception as e:
                            print(f"get_pdf_src_and_print error: {e}")
                            logger.error(f"get_pdf_src_and_print error: {e}")

                        return True
                    else:
                        print("Popup displayed but no invoice number pattern matched yet, dismissing and re-clicking green button...")
                        try:
                            # 1. ปิด Popup แจ้งเตือน: ปุ่ม OK ที่มองเห็นก่อน ไม่มีค่อยกด overlay (popup error บางอันไม่มีปุ่ม)
                            dismissed = self.dismiss_swal_popup()
                            print(f"Dismissed non-invoice popup via: {dismissed}")
                            time.sleep(0.75)

                            # 2. กดปุ่มเขียว (#btnPayment) อีกครั้งเพื่อจบ Order
                            if self.strict_green_button:
                                # dev: ต้อง verify ก่อนทุกครั้ง ห้ามกดซ้ำแบบไม่ตรวจ (เดิมกดซ้ำโดยไม่ verify -> ripCash00 blur เขียนยอด POS ทับ)
                                self._verified_green_retry()
                            else:
                                self._click_green_button_verified("กดซ้ำหลัง popup ที่ไม่มีเลขบิล")
                            time.sleep(0.5)
                        except Exception as pop_err:
                            print(f"Error handling non-invoice popup or re-clicking green button: {pop_err}")
                            time.sleep(0.5)
                        continue

                except Exception as err:
                    print("เกิดข้อผิดพลาดระหว่างจัดการ Popup หน้าท้าย:", err)
                    time.sleep(1)
                    continue

            elif not is_final_page.is_displayed():
                print("หน้า final หายไป")
            elif convert_full_tax_modal_element and getattr(convert_full_tax_modal_element, 'is_displayed', lambda: False)():
                while not self.bot.operation_thread.is_set() and convert_full_tax_modal_element.is_displayed():
                    print("หน้าเลือกแบบย่อแบบเต็มยังแสดงผลอยู่")
                    if self.app.is_tax_required.get():
                        try:
                            el = self.driver.find_element(
                                By.CSS_SELECTOR, "input[name='radioConvertFullTaxModal'][ng-value='93003002']")
                            self.driver.execute_script("arguments[0].click();", el)
                            cus_name_element = self.driver.find_element(
                                By.XPATH, "//span[@id='select2-memberSearchft-container']")
                            convert_tax_cus_name = self.driver.execute_script(
                                "return arguments[0].getAttribute('title');", cus_name_element)
                            print("convert_tax_cus_name: ", convert_tax_cus_name)
                            if convert_tax_cus_name is None:
                                print("ยังไม่ได้เลือกใบกำกับ")
                                self.bot.set_cus_name_search_type_last_page()
                                self.bot.select_cusname_address_last_page()
                            break
                        except Exception as err:
                            print("radioConvertFullTaxModalErr: ", err)
                            time.sleep(0.5)
                            continue
                    else:
                        print("ไม่เอาใบกำกับ")
                    time.sleep(1)
            else:
                continue

    def _verified_green_retry(self) -> bool:
        """กดปุ่มเขียว (#btnPayment) ซ้ำหลัง popup ที่ไม่มีเลขบิล โดย verify หน้าท้ายก่อนทุกครั้ง

        ใช้เมื่อ self.strict_green_button=True (dev เท่านั้น)
        - ถ้า verify ไม่ผ่าน (เช่น ripCash00=1080 ทั้งที่เป้า 1081 หลัง onblur, หรือ Change ยังไม่ 0) จะไม่กด และแจ้งใน GUI
        - เหตุผลที่ต้องกดหลัง verify: Selenium click ทำให้ช่องเสียโฟกัส -> calPayment เขียนยอด POS ทับ
          เมื่อ verify ผ่าน (cash == เป้า และ Change == 0) ยอด POS เท่ากับเป้าอยู่แล้ว การ blur จึงไม่เปลี่ยนค่า
        คืน True เมื่อกดแล้ว, False เมื่อไม่กด
        """
        return self._click_green_button_verified("กดซ้ำหลัง verify (strict)")

    def return_to_first_page(self) -> None:
        """
        กดย้อนกลับจากหน้าชำระเงิน (Payment) กลับไปยังหน้าแรก (เปิดการขาย) ของ SMCO
        """
        try:
            # 1. สลับมาที่แท็บ SMCO เปิดการขาย
            if hasattr(self.bot, 'merged_dict') and 'SMCO :: เปิดการขาย' in self.bot.merged_dict:
                try:
                    self.driver.switch_to.window(self.bot.merged_dict['SMCO :: เปิดการขาย'])
                except Exception:
                    pass

            # 2. ค้นหาและกดปุ่มย้อนกลับ / Cancel บนหน้าจอชำระเงิน
            back_clicked = False
            back_selectors = [
                (By.XPATH, "//a[@class='btn btn-danger btn-sm' and @ng-click='cancelPayment()']"),
                (By.XPATH, "//button[@ng-click='cancelPayment()' or @ng-click='back()' or @ng-click='cancel()']"),
                (By.XPATH, "//a[@id='btnBack' or @id='btnCancel']"),
                (By.XPATH, "//button[contains(., 'ย้อนกลับ') or contains(., 'กลับหน้าแรก') or contains(., 'ยกเลิก')]"),
                (By.XPATH, "//a[contains(., 'ย้อนกลับ') or contains(., 'กลับหน้าแรก') or contains(., 'ยกเลิก')]"),
                (By.XPATH, "//div/a[@id='controlKeyF1' or @id='controlKeyEsc']"),
            ]

            for by, selector in back_selectors:
                try:
                    elements = self.driver.find_elements(by, selector)
                    for el in elements:
                        if el.is_displayed():
                            try:
                                el.click()
                            except Exception:
                                self.driver.execute_script("arguments[0].click();", el)
                            print(f"Clicked back button using selector: {selector}")
                            back_clicked = True
                            time.sleep(0.75)
                            break
                    if back_clicked:
                        break
                except Exception:
                    continue

            # 3. ลองส่งปุ่ม ESC (Keyboard fallback)
            if not back_clicked:
                try:
                    from selenium.webdriver.common.action_chains import \
                        ActionChains
                    from selenium.webdriver.common.keys import Keys
                    ActionChains(self.driver).send_keys(Keys.ESCAPE).perform()
                    print("Sent ESC key to return from payment page")
                    time.sleep(0.5)
                except Exception as esc_err:
                    print(f"Error sending ESC key: {esc_err}")

        except Exception as e:
            print(f"Error returning to first page: {e}")

    def _handle_auto_inv_accel_abort(self, error_msg: str, category: str = "GENERAL_ERROR") -> bool:
        """
        ในโหมด auto_inv + accel_mode เมื่อพบปัญหาในการออกบิลหน้าท้าย:
        1. ไม่หยุดรอผู้ใช้ (Do NOT wait)
        2. กดย้อนกลับไปหน้าแรก และล้างตะกร้า POS (clean_pos_cart)
        3. บันทึกข้อผิดพลาดลงชีต Failed_Orders
        4. ตัดออเดอร์ออกจาก Sheet1 ของไฟล์ Accel (deduct_accel_file_data)
        5. บันทึกผล FAILED ใน report_manager
        6. คืนค่า False เพื่อจบการทำงานและข้ามไปออเดอร์ถัดไปทันที
        """
        print(f"[Auto Inv + Accel Abort] {error_msg}")
        self.app.update_log(f"❌ [Auto Inv + Accel] {error_msg} -> ตัดข้ามเป็น Failed Order และล้างตะกร้าทันที")
        logger.error(f"Order: {self.cus_order} - Auto Inv + Accel error: {error_msg}")

        # 1. กดย้อนกลับไปหน้าแรก
        try:
            self.return_to_first_page()
        except Exception as ret_err:
            print(f"Error returning to first page: {ret_err}")

        time.sleep(0.5)

        # 2. ล้างตะกร้า POS หน้าแรก
        if hasattr(self.bot, 'clean_pos_cart'):
            try:
                self.bot.clean_pos_cart()
            except Exception as clean_err:
                print(f"Error cleaning POS cart: {clean_err}")

        # 3. บันทึก Failed Order และตัดออเดอร์ออกจาก Accel Sheet1
        if hasattr(self.app, 'accel_mode'):
            try:
                self.app.accel_mode.record_failed_order(self.cus_order, str(error_msg), category=category)
                self.app.accel_mode.deduct_accel_file_data(self.cus_order, remove_order=True, update_memory=True)
            except Exception as acc_err:
                print(f"Error recording failed order / deducting accel file: {acc_err}")

        # 4. บันทึก Report Manager
        if hasattr(self.app, 'report_manager'):
            try:
                self.app.report_manager.finish_order(self.cus_order, overall_status="FAILED", note=str(error_msg))
            except Exception as rep_err:
                print(f"Error reporting to report manager: {rep_err}")

        # 5. รีเซ็ตสถานะและธงเพื่อก้าวข้ามไปออเดอร์ถัดไป
        self.bot.autofinal = False
        self.bot.is_skip = True
        self.app.is_bot_browser_busy.set(False)
        if hasattr(self.app, 'is_finish_order_triggered'):
            self.app.is_finish_order_triggered.set(False)

        return False

    def _get_remaining_balance(self) -> float:
        """
        อ่านค่ายอดคงเหลือ (Remaining Balance) จาก wrimagecard-lightGray บนหน้าชำระเงิน
        """
        balance_el = None
        try:
            balance_el = self.driver.find_element(
                By.XPATH, "//div[contains(@class, 'wrimagecard-lightGray')]"
            )
        except Exception:
            balance_el = self.driver.find_element(
                By.XPATH,
                "//div[@class='col-sm-12    wrimagecard-lightGray wrimagecard-topimage ng-binding']",
            )
        # balance_el = self.driver.find_element(
        #     By.XPATH, "//span[@class='col-xs-6 font-base font-color-base text-right ng-binding']"
        # )

        balance_text = (balance_el.text or "").strip().replace(",", "")
        return float(balance_text) if balance_text else 0.0

    def _get_active_order_no(self) -> str:
        """Return the order ID only when the active DataFrame matches the running order."""
        order_no = getattr(self.app, "order", "")
        if not isinstance(order_no, str):
            return ""
        order_no = order_no.strip()
        if not order_no:
            return ""

        order_df = getattr(self.app, "filter_data", None)
        try:
            if order_df is None or order_df.empty:
                return ""
            order_col = "หมายเลขคำสั่งซื้อ"
            if order_col not in order_df.columns:
                return ""
            dataframe_orders = {
                str(value).strip()
                for value in order_df[order_col].dropna().tolist()
                if str(value).strip()
            }
            # A mismatch means the selected DataFrame may belong to a previous order.
            if dataframe_orders != {order_no}:
                return ""
        except Exception:
            return ""
        return order_no

    def _set_your_turn_if_back_on_first_page(self, wait_seconds: float = 0.0) -> bool:
        """Set the bot idle once the POS first page is visible again."""
        deadline = time.monotonic() + max(0.0, wait_seconds)
        while True:
            try:
                first_page_elements = self.driver.find_elements(
                    By.CSS_SELECTOR, "#select2-salePersonSearch-container"
                )
                if any(element.is_displayed() for element in first_page_elements):
                    break
            except Exception:
                pass

            if time.monotonic() >= deadline:
                return False
            time.sleep(0.2)

        # check_threads derives the visible status from this flag; setting only the
        # label would be overwritten as long as the browser remained marked busy.
        try:
            if hasattr(self.app, "is_bot_browser_busy"):
                self.app.is_bot_browser_busy.set(False)
        except Exception as busy_err:
            print(f"Could not clear browser busy status after returning to POS first page: {busy_err}")
        return True

    def prompt_price_mismatch_dialog(
        self,
        target_price: float,
        pos_price: float,
        diff: float,
        mismatched_skus: Optional[list[str]] = None,
        order_no: str = "",
        pos_unknown: bool = False,
    ) -> bool:
        """
        แสดง Pop-up แจ้งเตือนยอดเงินไม่ตรง หรือ SKU ไม่ตรง และถามว่าต้องการย้อนกลับไปหน้าแรกหรือไม่
        ดึงหน้าต่างขึ้นมาแทรกด้านหน้าสุด (Topmost & Focus Force) เพื่อไม่ให้โดนโปรแกรมอื่นบัง
        """
        has_sku_err = bool(mismatched_skus)
        has_price_err = pos_unknown or abs(diff) >= 0.01

        if has_sku_err and has_price_err:
            title = "ตรวจพบสินค้า/ค่าขนส่งและยอดเงินไม่ตรงกับคำสั่งซื้อ!"
        elif has_sku_err:
            title = "ตรวจพบรายการสินค้า/ค่าขนส่งไม่ตรงกับคำสั่งซื้อ!"
        elif pos_unknown:
            title = "ตรวจยอด POS ไม่ได้ กรุณาตรวจราคาก่อนยืนยัน!"
        else:
            title = "ยอดเงินไม่ตรงกับราคาที่ต้องออกบิล!"

        msg_lines = ["ตรวจพบข้อมูลสินค้าหรือราคาไม่ตรงกับคำสั่งซื้อ!"]
        if order_no:
            msg_lines.append(f"เลข Order: {order_no}")
        msg_lines.append("")

        if has_sku_err:
            msg_lines.append("รายการสินค้า / ค่าขนส่งที่ผิดปกติบน POS:")
            msg_lines.extend(mismatched_skus)
            msg_lines.append("")

        if has_price_err:
            msg_lines.append("ยอดเงินไม่ตรง:" if not pos_unknown else "ตรวจยอดไม่ได้:")
            msg_lines.append(f"• ราคาที่ต้องออกบิล (ลูกค้าจ่าย):  {target_price:,.2f} บาท")
            if pos_unknown or pos_price is None:
                msg_lines.append("• ราคาที่ทำมาจากหน้าแรก (POS):    คำนวณไม่ได้ (ตรวจราคาบนหน้าจอเอง)\n")
            else:
                diff_sign = f"+{diff:,.2f}" if diff > 0 else f"{diff:,.2f}"
                msg_lines.append(f"• ราคาที่ทำมาจากหน้าแรก (POS):    {pos_price:,.2f} บาท")
                msg_lines.append(f"• ส่วนต่าง:                      {diff_sign} บาท\n")

        msg_lines.append("ต้องการให้บอทย้อนกลับไปหน้าแรก (Page 1) เพื่อแก้ไขให้ถูกต้องหรือไม่?")
        message = "\n".join(msg_lines)

        result_holder = [False]
        done_event = threading.Event()

        def _show():
            parent = getattr(self.app, 'root', None)
            prev_topmost = False
            try:
                # ส่งเสียงแจ้งเตือนระบบ
                try:
                    import winsound
                    winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
                except Exception:
                    pass

                # ดึงหน้าต่างหลักขึ้นมาแทรกหน้าสุดทันที (Topmost & Focus Force)
                if parent and hasattr(parent, 'winfo_exists') and parent.winfo_exists():
                    try:
                        prev_topmost = bool(parent.attributes('-topmost'))
                    except Exception:
                        prev_topmost = False
                    parent.attributes('-topmost', True)
                    parent.lift()
                    parent.focus_force()

                    # Force Windows Foreground Window
                    try:
                        import ctypes
                        hwnd = parent.winfo_id()
                        ctypes.windll.user32.SetForegroundWindow(hwnd)
                        ctypes.windll.user32.BringWindowToTop(hwnd)
                    except Exception:
                        pass

                from tkinter import messagebox
                if parent and hasattr(parent, 'winfo_exists') and parent.winfo_exists():
                    res = messagebox.askyesno(
                        title=title,
                        message=message,
                        parent=parent,
                        icon=messagebox.WARNING,
                    )
                else:
                    res = messagebox.askyesno(
                        title=title,
                        message=message,
                        icon=messagebox.WARNING,
                    )
                result_holder[0] = bool(res)
            except Exception as e:
                print(f"Error displaying price mismatch dialog: {e}")
                result_holder[0] = False
            finally:
                # คืนค่าสถานะ topmost เดิมหลังจากผู้ใช้ตอบกลับแล้ว
                if parent and hasattr(parent, 'winfo_exists') and parent.winfo_exists():
                    try:
                        parent.attributes('-topmost', prev_topmost)
                    except Exception:
                        pass
                done_event.set()

        parent = getattr(self.app, 'root', None)
        if parent and hasattr(parent, 'after') and hasattr(parent, 'winfo_exists') and parent.winfo_exists():
            parent.after(0, _show)
            for _ in range(240):
                if done_event.wait(timeout=0.5):
                    break
                if hasattr(self.bot, 'operation_thread') and self.bot.operation_thread.is_set():
                    break
        else:
            _show()

        return result_holder[0]

    @staticmethod
    def pos_total_from_change(target_price: float, change: float) -> float:
        """ยอด POS (Total Amt) จากค่า Change บนหน้าชำระเงิน

        Change (wrimagecard-lightGray) = Receive (ยอดเป้าหมายจาก marketplace) - Total (ยอด POS)
        ดังนั้น POS = เป้าหมาย - Change
        ตัวอย่างจริง: เป้าหมาย 10740, Change -50 -> POS 10790
        """
        return round(float(target_price) - float(change), 2)

    @staticmethod
    def pos_total_from_price_rows(price_result) -> Optional[float]:
        """ยอด POS รวม = ผลรวม (ราคาต่อหน่วยจริงบน POS x จำนวน) ของทุกแถว SKU

        คืน None เมื่อข้อมูลไม่ครบ (ไม่ใช่ dict, แถวไม่มี actual/qty, หรือ NOT_FOUND)
        """
        if not isinstance(price_result, dict) or not price_result:
            return None
        total = 0.0
        for info in price_result.values():
            if not isinstance(info, dict):
                return None
            actual = info.get("actual")
            qty = info.get("qty")
            if actual in (None, "NOT_FOUND") or qty in (None, "NOT_FOUND"):
                return None
            try:
                total += float(actual) * float(qty)
            except (TypeError, ValueError):
                return None
        return round(total, 2)

    def check_and_prompt_price_mismatch(self, final_price: float) -> bool:
        """
        ตรวจสอบ SKU และยอดเงินในโหมด Manual หากไม่ตรงกับคำสั่งซื้อ จะแสดง Pop-up แจ้งเตือน
        และให้ทางเลือกย้อนกลับไปหน้าแรก (Page 1) เพื่อแก้ไข
        """
        is_auto_inv = bool(
            hasattr(self.app, 'is_auto_invoice_mode')
            and self.app.is_auto_invoice_mode.get()
        )
        if is_auto_inv:
            return False

        # 1. ตรวจสอบ SKU และจำนวนสินค้าผ่าน ProductManager (ถ้ามี)
        mismatched_skus: list[str] = []
        pm = getattr(self.bot, 'ProductManager', None)
        if pm and hasattr(pm, 'verify_item_qty'):
            try:
                qty_res = pm.verify_item_qty()
                if isinstance(qty_res, dict):
                    for sku, info in qty_res.items():
                        if isinstance(info, dict) and not info.get("ok", True):
                            exp = info.get("expected", 0)
                            act = info.get("actual", "NOT_FOUND")
                            if info.get("is_shipping_charge"):
                                expected_shipping = float(info.get("expected_price", 0) or 0)
                                actual_shipping = info.get("actual_price", "NOT_FOUND")
                                if act == "NOT_FOUND":
                                    mismatched_skus.append(
                                        f"• ค่าขนส่ง Order {expected_shipping:,.2f} บาท: "
                                        "ไม่พบรหัส SV0-000101 บน POS (ยังไม่ได้ใส่ค่าขนส่ง)"
                                    )
                                elif actual_shipping == "NOT_FOUND":
                                    mismatched_skus.append(
                                        f"• พบ SV0-000101 แต่ยังอ่านยอดค่าขนส่งจาก POS ไม่ได้ "
                                        f"(Order ต้องเป็น {expected_shipping:,.2f} บาท)"
                                    )
                                else:
                                    mismatched_skus.append(
                                        f"• ค่าขนส่ง Order {expected_shipping:,.2f} บาท "
                                        f"แต่ SV0-000101 บน POS เป็น {float(actual_shipping):,.2f} บาท"
                                    )
                            elif exp == 0:
                                mismatched_skus.append(f"• {sku}: ไม่ได้สั่งใน Order แต่พบบน POS (เกิน {act} ชิ้น)")
                            elif act == "NOT_FOUND":
                                mismatched_skus.append(f"• {sku}: ต้องการ {exp} ชิ้น แต่ไม่พบบน POS (ยิงไม่ติด/ขาด)")
                            else:
                                mismatched_skus.append(f"• {sku}: ต้องการ {exp} ชิ้น แต่บน POS มี {act} ชิ้น")
            except Exception as pm_err:
                print("Cannot verify item qty in check_and_prompt_price_mismatch:", pm_err)

        # 2. ยอด POS คำนวณจากราคาบรรทัด SKU ที่บอทอ่านจากหน้า POS (ตัวตัดสินหลัก)
        pos_total_calc = None
        if pm and hasattr(pm, 'verify_item_price'):
            try:
                pos_total_calc = self.pos_total_from_price_rows(pm.verify_item_price())
            except Exception as price_err:
                print("Cannot verify item price in check_and_prompt_price_mismatch:", price_err)

        # 3. กล่อง Change: ใช้เป็นตัวตรวจซ้ำเท่านั้น (onblur อาจปรับค่าจนผิดได้)
        balance_unreadable = False
        try:
            time.sleep(0.3)
            balance_val: float = self._get_remaining_balance()
        except Exception as b_err:
            print("Cannot read remaining balance:", b_err)
            balance_val: float = 0.0
            balance_unreadable = True

        target_price = float(final_price)

        pos_unknown = pos_total_calc is None
        if pos_unknown:
            # ห้ามถือว่าราคาตรงเมื่อไม่รู้ยอด POS -> ส่งเข้า dialog บนเธรด UI และรอผู้ใช้ตอบ
            self.app.update_log("⚠️ คำนวณยอด POS จากราคาบนหน้าจอไม่ได้ จึงตรวจยอดไม่ได้ ต้องให้ผู้ใช้ตรวจก่อนยืนยัน")
            logger.warning(f"Order: {self.cus_order} - POS total unknown, waiting for operator")
            pos_price = None
            diff = 0.0
            price_mismatch: bool = True
        else:
            pos_price = pos_total_calc
            diff = round(target_price - pos_price, 2)  # Change = เป้าหมาย - ยอด POS
            pos_mismatch: bool = abs(diff) >= 0.01
            change_disagrees: bool = (not balance_unreadable) and abs(balance_val - diff) >= 0.01
            if change_disagrees:
                logger.warning(
                    f"Order: {self.cus_order} - Change box {balance_val} ไม่ตรงกับยอด POS ที่คำนวณได้ "
                    f"(ส่วนต่าง {diff}) อาจถูก validate SMCO ปรับค่า")
            price_mismatch = pos_mismatch or change_disagrees

        # หากทั้ง SKU และราคาถูกต้อง -> ไม่ต้องเตือน
        if not mismatched_skus and not price_mismatch:
            return False

        if mismatched_skus:
            warn_sku_log = f"⚠️ [Item/Shipping Mismatch] พบสินค้า/ค่าขนส่งไม่ตรง: {'; '.join(mismatched_skus)}"
            print(warn_sku_log)
            self.app.update_log(warn_sku_log)
            logger.warning(f"Order: {self.cus_order} - {warn_sku_log}")

        if price_mismatch and not pos_unknown:
            warn_log = (
                f"⚠️ [Price Mismatch] ยอดเงินไม่ตรง! "
                f"ต้องออกบิล: {target_price:,.2f} บ. | "
                f"บน POS (หน้าแรก): {pos_price:,.2f} บ. | "
                f"ส่วนต่าง: {diff:,.2f} บ."
            )
            print(warn_log)
            self.app.update_log(warn_log)
            logger.warning(f"Order: {self.cus_order} - {warn_log}")

        order_no = self._get_active_order_no()
        dialog_kwargs = {"order_no": order_no} if order_no else {}
        dialog_kwargs["pos_unknown"] = pos_unknown
        if mismatched_skus:
            should_return = self.prompt_price_mismatch_dialog(
                target_price=target_price,
                pos_price=pos_price,
                diff=diff,
                mismatched_skus=mismatched_skus,
                **dialog_kwargs,
            )
        else:
            should_return = self.prompt_price_mismatch_dialog(
                target_price=target_price,
                pos_price=pos_price,
                diff=diff,
                **dialog_kwargs,
            )

        if should_return:
            self.app.update_log("🔙 ผู้ใช้เลือกย้อนกลับไปหน้าแรกเพื่อแก้ไขข้อมูล/ราคา...")
            logger.info(
                f"Order: {self.cus_order} - User confirmed returning to page 1 to fix SKU/price mismatch."
            )
            self.return_to_first_page()
            self._set_your_turn_if_back_on_first_page(wait_seconds=3.0)
            self.last_page = None
            return True
        else:
            is_back_on_first_page = self._set_your_turn_if_back_on_first_page(wait_seconds=3.0)
            if is_back_on_first_page:
                self.app.update_log("🔙 ตรวจพบว่าผู้ใช้ย้อนกลับไปหน้าแรกแล้ว สถานะพร้อมให้ผู้ใช้ดำเนินการต่อ")
            else:
                self.app.update_log(
                    "⚠️ ผู้ใช้เลือกไม่ออกบิล/อยู่หน้าชำระเงินต่อ โปรดตรวจสอบสินค้าและราคาก่อนกดชำระเงิน"
                )
            return False
