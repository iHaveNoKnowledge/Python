import os
import sys
import unittest
from unittest.mock import MagicMock, patch

PROJECT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from functions.pos.payment_handler import POSPaymentHandler
from selenium.webdriver.common.by import By


def _pos_rows(pos_total: float) -> dict:
    """แถวราคาบน POS ที่รวมกันได้ยอด pos_total (ราคาต่อหน่วย x จำนวน 1)"""
    return {"ITEM": {"expected": pos_total, "actual": pos_total, "qty": 1, "ok": True}}


class TestFinalPageValidator(unittest.TestCase):
    def setUp(self):
        # กัน messagebox จริงค้างการรันเทสต์
        warn_patch = patch("tkinter.messagebox.showwarning")
        warn_patch.start()
        self.addCleanup(warn_patch.stop)

        self.mock_bot = MagicMock()
        self.mock_app = MagicMock()
        self.mock_driver = MagicMock()
        self.mock_wait50 = MagicMock()

        self.mock_bot.app = self.mock_app
        self.mock_bot.driver = self.mock_driver
        self.mock_bot.wait50 = self.mock_wait50
        self.mock_bot.cus_order = "240827ABC12345"
        self.mock_app.cus_order.get.return_value = "240827ABC12345"
        self.mock_app.cus_name.get.return_value = "สมชาย รักดี"
        self.mock_app.final_price = 1250.00

        self.handler = POSPaymentHandler(self.mock_bot)

    def _create_mock_element(self, value: str = "", text: str = "", is_displayed: bool = True):
        el = MagicMock()
        el.get_attribute.side_effect = lambda attr: value if attr in ["value", "title"] else ""
        el.text = text
        el.is_displayed.return_value = is_displayed
        return el

    def test_verify_all_elements_valid(self):
        """ทุก Element มีค่าครบถ้วนและถูกต้อง -> all_ok ต้องเป็น True"""
        po_el = self._create_mock_element(value="240827ABC12345")
        name_el = self._create_mock_element(value="สมชาย รักดี")
        cash_el = self._create_mock_element(value="1,250.00")
        remark_el = self._create_mock_element(value="240827ABC12345 TH1234567890")
        balance_el = self._create_mock_element(text="0.00")
        btn_el = self._create_mock_element(is_displayed=True)

        def mock_find(by, xpath):
            if "textbox81037000102" in xpath:
                return po_el
            elif "textbox81037000101" in xpath:
                return name_el
            elif "ripCash00" in xpath:
                return cash_el
            elif "cnRemark" in xpath:
                return remark_el
            elif "wrimagecard-lightGray" in xpath:
                return balance_el
            elif "btnPayment" in xpath:
                return btn_el
            raise ValueError(f"Unexpected xpath: {xpath}")

        self.mock_driver.find_element.side_effect = mock_find

        res = self.handler.verify_final_page_elements(
            expected_po="240827ABC12345",
            expected_cus_name="สมชาย รักดี",
            expected_price=1250.00,
        )

        self.assertTrue(res["all_ok"])
        self.assertTrue(res["po_no"]["ok"])
        self.assertTrue(res["cus_name"]["ok"])
        self.assertTrue(res["cash_price"]["ok"])
        self.assertTrue(res["cn_remark"]["ok"])
        self.assertTrue(res["balance"]["ok"])
        self.assertTrue(res["btn_payment"]["ok"])

    def test_verify_fails_when_po_no_empty(self):
        """PO No. ว่างเปล่า -> all_ok ต้องเป็น False"""
        po_el = self._create_mock_element(value="")
        name_el = self._create_mock_element(value="สมชาย รักดี")
        cash_el = self._create_mock_element(value="1,250.00")
        remark_el = self._create_mock_element(value="240827ABC12345")
        balance_el = self._create_mock_element(text="0.00")
        btn_el = self._create_mock_element(is_displayed=True)

        def mock_find(by, xpath):
            if "textbox81037000102" in xpath:
                return po_el
            elif "textbox81037000101" in xpath:
                return name_el
            elif "ripCash00" in xpath:
                return cash_el
            elif "cnRemark" in xpath:
                return remark_el
            elif "wrimagecard-lightGray" in xpath:
                return balance_el
            elif "btnPayment" in xpath:
                return btn_el
            raise ValueError(f"Unexpected xpath: {xpath}")

        self.mock_driver.find_element.side_effect = mock_find

        res = self.handler.verify_final_page_elements(
            expected_po="240827ABC12345",
            expected_cus_name="สมชาย รักดี",
            expected_price=1250.00,
        )

        self.assertFalse(res["all_ok"])
        self.assertFalse(res["po_no"]["ok"])
        self.assertEqual(res["po_no"]["value"], "")

    def test_verify_fails_when_cash_price_mismatch(self):
        """ยอดเงินใน Cash ไม่ตรงกับ expected_price -> all_ok ต้องเป็น False"""
        po_el = self._create_mock_element(value="240827ABC12345")
        name_el = self._create_mock_element(value="สมชาย รักดี")
        cash_el = self._create_mock_element(value="1,000.00")  # ไม่ตรงกับ 1250
        remark_el = self._create_mock_element(value="240827ABC12345")
        balance_el = self._create_mock_element(text="0.00")
        btn_el = self._create_mock_element(is_displayed=True)

        def mock_find(by, xpath):
            if "textbox81037000102" in xpath:
                return po_el
            elif "textbox81037000101" in xpath:
                return name_el
            elif "ripCash00" in xpath:
                return cash_el
            elif "cnRemark" in xpath:
                return remark_el
            elif "wrimagecard-lightGray" in xpath:
                return balance_el
            elif "btnPayment" in xpath:
                return btn_el
            raise ValueError(f"Unexpected xpath: {xpath}")

        self.mock_driver.find_element.side_effect = mock_find

        res = self.handler.verify_final_page_elements(
            expected_po="240827ABC12345",
            expected_cus_name="สมชาย รักดี",
            expected_price=1250.00,
        )

        self.assertFalse(res["all_ok"])
        self.assertFalse(res["cash_price"]["ok"])
        self.assertEqual(res["cash_price"]["value"], 1000.00)

    def test_verify_fails_when_balance_not_zero(self):
        """ยอดคงเหลือ wrimagecard ไม่ใช่ 0.00 -> all_ok ต้องเป็น False"""
        po_el = self._create_mock_element(value="240827ABC12345")
        name_el = self._create_mock_element(value="สมชาย รักดี")
        cash_el = self._create_mock_element(value="1,250.00")
        remark_el = self._create_mock_element(value="240827ABC12345")
        balance_el = self._create_mock_element(text="250.00")  # ยังค้างจ่าย 250
        btn_el = self._create_mock_element(is_displayed=True)

        def mock_find(by, xpath):
            if "textbox81037000102" in xpath:
                return po_el
            elif "textbox81037000101" in xpath:
                return name_el
            elif "ripCash00" in xpath:
                return cash_el
            elif "cnRemark" in xpath:
                return remark_el
            elif "wrimagecard-lightGray" in xpath:
                return balance_el
            elif "btnPayment" in xpath:
                return btn_el
            raise ValueError(f"Unexpected xpath: {xpath}")

        self.mock_driver.find_element.side_effect = mock_find

        res = self.handler.verify_final_page_elements(
            expected_po="240827ABC12345",
            expected_cus_name="สมชาย รักดี",
            expected_price=1250.00,
        )

        self.assertFalse(res["all_ok"])
        self.assertFalse(res["balance"]["ok"])
        self.assertEqual(res["balance"]["value"], 250.00)

    def test_verify_fails_when_btn_payment_hidden(self):
        """ปุ่มเขียวไม่แสดงผล -> all_ok ต้องเป็น False"""
        po_el = self._create_mock_element(value="240827ABC12345")
        name_el = self._create_mock_element(value="สมชาย รักดี")
        cash_el = self._create_mock_element(value="1,250.00")
        remark_el = self._create_mock_element(value="240827ABC12345")
        balance_el = self._create_mock_element(text="0.00")
        btn_el = self._create_mock_element(is_displayed=False)

        def mock_find(by, xpath):
            if "textbox81037000102" in xpath:
                return po_el
            elif "textbox81037000101" in xpath:
                return name_el
            elif "ripCash00" in xpath:
                return cash_el
            elif "cnRemark" in xpath:
                return remark_el
            elif "wrimagecard-lightGray" in xpath:
                return balance_el
            elif "btnPayment" in xpath:
                return btn_el
            raise ValueError(f"Unexpected xpath: {xpath}")

        self.mock_driver.find_element.side_effect = mock_find

        res = self.handler.verify_final_page_elements(
            expected_po="240827ABC12345",
            expected_cus_name="สมชาย รักดี",
            expected_price=1250.00,
        )

        self.assertFalse(res["all_ok"])
        self.assertFalse(res["btn_payment"]["ok"])

    def test_recover_missing_elements(self):
        """ทดสอบฟังก์ชัน _recover_missing_elements ต้องสั่ง js_input_value ให้กับ element ที่ขาด"""
        failed_verification = {
            "po_no": {"ok": False},
            "cus_name": {"ok": False},
            "cash_price": {"ok": False},
            "cn_remark": {"ok": False},
            "balance": {"ok": True},
            "btn_payment": {"ok": True},
            "all_ok": False,
        }

        mock_el = MagicMock()
        self.mock_driver.find_element.return_value = mock_el

        self.handler._recover_missing_elements(
            failed_verification, final_price=1500.0, cus_name_val="ทดสอบ"
        )

        # ต้องมีการเรียก js_input_value 4 ครั้งสำหรับ 4 fields ที่ ok=False
        self.assertEqual(self.mock_bot.js_input_value.call_count, 4)

    def test_check_and_prompt_price_mismatch_ignored_in_auto_inv(self):
        """ในโหมด Auto Invoice Mode ต้องไม่แสดง popup เตือน manual price mismatch"""
        self.mock_app.is_auto_invoice_mode.get.return_value = True
        self.handler._get_remaining_balance = MagicMock(return_value=150.0)
        self.handler.prompt_price_mismatch_dialog = MagicMock()

        res = self.handler.check_and_prompt_price_mismatch(final_price=1250.0)
        self.assertFalse(res)
        self.handler.prompt_price_mismatch_dialog.assert_not_called()

    def test_check_and_prompt_price_mismatch_ignored_when_balance_is_zero(self):
        """เมื่อยอด balance เป็น 0.00 (ราคาตรงกัน) ต้องไม่แสดง popup"""
        self.mock_app.is_auto_invoice_mode.get.return_value = False
        self.handler._get_remaining_balance = MagicMock(return_value=0.0)
        self.mock_bot.ProductManager.verify_item_price.return_value = _pos_rows(1250.0)
        self.handler.prompt_price_mismatch_dialog = MagicMock()

        res = self.handler.check_and_prompt_price_mismatch(final_price=1250.0)
        self.assertFalse(res)
        self.handler.prompt_price_mismatch_dialog.assert_not_called()

    def test_check_and_prompt_price_mismatch_returns_to_page1_when_user_confirms(self):
        """เมื่อราคาไม่ตรง และ user ยืนยันย้อนกลับ (Yes) -> ต้องเรียก return_to_first_page และคืนค่า True"""
        self.mock_app.is_auto_invoice_mode.get.return_value = False
        self.handler._get_remaining_balance = MagicMock(return_value=100.0)  # Change +100: POS ต่ำกว่าเป้า 100
        self.mock_bot.ProductManager.verify_item_price.return_value = _pos_rows(1150.0)
        self.handler.prompt_price_mismatch_dialog = MagicMock(return_value=True)
        self.handler.return_to_first_page = MagicMock()

        res = self.handler.check_and_prompt_price_mismatch(final_price=1250.0)

        self.assertTrue(res)
        self.handler.prompt_price_mismatch_dialog.assert_called_once_with(
            target_price=1250.0,
            pos_price=1150.0,
            diff=100.0,
            pos_unknown=False,
        )
        self.handler.return_to_first_page.assert_called_once()
        self.assertIsNone(self.handler.last_page)

    def test_check_and_prompt_price_mismatch_stays_when_user_declines(self):
        """เมื่อราคาไม่ตรง และ user ปฏิเสธ (No) -> ต้องไม่เรียก return_to_first_page และคืนค่า False"""
        self.mock_app.is_auto_invoice_mode.get.return_value = False
        self.handler._get_remaining_balance = MagicMock(return_value=-50.0)  # Change -50: POS สูงกว่าเป้า 50
        self.mock_bot.ProductManager.verify_item_price.return_value = _pos_rows(1300.0)
        self.handler.prompt_price_mismatch_dialog = MagicMock(return_value=False)
        self.handler.return_to_first_page = MagicMock()

        res = self.handler.check_and_prompt_price_mismatch(final_price=1250.0)

        self.assertFalse(res)
        self.handler.prompt_price_mismatch_dialog.assert_called_once_with(
            target_price=1250.0,
            pos_price=1300.0,
            diff=-50.0,
            pos_unknown=False,
        )
        self.handler.return_to_first_page.assert_not_called()

    def test_check_and_prompt_sku_mismatch_ink_set(self):
        """เมื่อ SKU หมึกเซ็ตย่อยขาดไป 1 ตัว -> ต้องแสดง popup เตือน SKU และส่งกลับ True เมื่อกดยืนยัน"""
        self.mock_app.is_auto_invoice_mode.get.return_value = False
        self.handler._get_remaining_balance = MagicMock(return_value=0.0)
        
        # จำลอง ProductManager.verify_item_qty ตรวจพบหมึกเซ็ต SP2-001846 ขาด
        mock_pm = MagicMock()
        mock_pm.verify_item_qty.return_value = {
            "SP2-001845": {"expected": 1, "actual": 1, "ok": True},
            "SP2-001846": {"expected": 1, "actual": "NOT_FOUND", "ok": False},
            "SP2-001847": {"expected": 1, "actual": 1, "ok": True},
            "SP2-001848": {"expected": 1, "actual": 1, "ok": True},
        }
        self.mock_bot.ProductManager = mock_pm

        self.handler.prompt_price_mismatch_dialog = MagicMock(return_value=True)
        self.handler.return_to_first_page = MagicMock()

        res = self.handler.check_and_prompt_price_mismatch(final_price=1500.0)

        self.assertTrue(res)
        self.handler.prompt_price_mismatch_dialog.assert_called_once()
        call_kwargs = self.handler.prompt_price_mismatch_dialog.call_args[1]
        self.assertEqual(call_kwargs["target_price"], 1500.0)
        self.assertIn("SP2-001846", call_kwargs["mismatched_skus"][0])
        self.handler.return_to_first_page.assert_called_once()

    def test_check_and_prompt_sku_mismatch_shipping_sv0(self):
        """เมื่อค่าขนส่ง SV0-000101 ไม่พบบน POS -> ต้องแสดง popup เตือน SKU ขนส่ง"""
        self.mock_app.is_auto_invoice_mode.get.return_value = False
        self.handler._get_remaining_balance = MagicMock(return_value=0.0)

        mock_pm = MagicMock()
        mock_pm.verify_item_qty.return_value = {
            "SV0-000101": {"expected": 1, "actual": "NOT_FOUND", "ok": False},
            "PR2-000123": {"expected": 1, "actual": 1, "ok": True},
        }
        self.mock_bot.ProductManager = mock_pm

        self.handler.prompt_price_mismatch_dialog = MagicMock(return_value=False)
        self.handler.return_to_first_page = MagicMock()

        res = self.handler.check_and_prompt_price_mismatch(final_price=500.0)

        self.assertFalse(res)
        self.handler.prompt_price_mismatch_dialog.assert_called_once()
        call_kwargs = self.handler.prompt_price_mismatch_dialog.call_args[1]
        self.assertIn("SV0-000101", call_kwargs["mismatched_skus"][0])
        self.handler.return_to_first_page.assert_not_called()

    def test_check_and_prompt_both_sku_and_price_mismatch(self):
        """เมื่อมีทั้ง SKU ไม่ตรง และยอดเงินไม่ตรง -> ต้องแสดง popup สรุปทั้งสองรายการพร้อมกัน"""
        self.mock_app.is_auto_invoice_mode.get.return_value = False
        self.handler._get_remaining_balance = MagicMock(return_value=120.0)

        mock_pm = MagicMock()
        mock_pm.verify_item_qty.return_value = {
            "SP2-001845": {"expected": 1, "actual": 0, "ok": False},
        }
        mock_pm.verify_item_price.return_value = _pos_rows(880.0)
        self.mock_bot.ProductManager = mock_pm

        self.handler.prompt_price_mismatch_dialog = MagicMock(return_value=True)
        self.handler.return_to_first_page = MagicMock()

        res = self.handler.check_and_prompt_price_mismatch(final_price=1000.0)

        self.assertTrue(res)
        self.handler.prompt_price_mismatch_dialog.assert_called_once()
        call_kwargs = self.handler.prompt_price_mismatch_dialog.call_args[1]
        self.assertEqual(call_kwargs["target_price"], 1000.0)
        self.assertEqual(call_kwargs["diff"], 120.0)
        self.assertEqual(call_kwargs["pos_price"], 880.0)
        self.assertIn("SP2-001845", call_kwargs["mismatched_skus"][0])
        self.handler.return_to_first_page.assert_called_once()


class TestPosTotalFromChangeExample(unittest.TestCase):
    """ตัวอย่างจริงจากหน้าจอ SMCO: เป้าหมาย (Receive) 10740, Change -50, POS (Total) 10790"""

    def test_helper_example(self):
        self.assertEqual(POSPaymentHandler.pos_total_from_change(10740.0, -50.0), 10790.0)

    def test_helper_opposite_sign(self):
        self.assertEqual(POSPaymentHandler.pos_total_from_change(10740.0, 50.0), 10690.0)

    def test_popup_path_shows_example_pos_total(self):
        bot = MagicMock()
        app = MagicMock()
        bot.app = app
        app.is_auto_invoice_mode.get.return_value = False
        bot.ProductManager.verify_item_qty.return_value = {}
        handler = POSPaymentHandler(bot)
        handler._get_remaining_balance = MagicMock(return_value=-50.0)
        handler.bot.ProductManager.verify_item_price.return_value = _pos_rows(10790.0)
        handler.prompt_price_mismatch_dialog = MagicMock(return_value=False)
        handler.return_to_first_page = MagicMock()
        handler._get_active_order_no = MagicMock(return_value="")

        with patch("functions.pos.payment_handler.time.sleep"):
            handler.check_and_prompt_price_mismatch(final_price=10740.0)

        kwargs = handler.prompt_price_mismatch_dialog.call_args[1]
        self.assertEqual(kwargs["target_price"], 10740.0)
        self.assertEqual(kwargs["pos_price"], 10790.0)
        self.assertEqual(kwargs["diff"], -50.0)


class TestPosTotalDecision(unittest.TestCase):
    """ตัดสินจากยอด POS ที่คำนวณจากราคาบรรทัด (verify_item_price); Change เป็นตัวตรวจซ้ำเท่านั้น"""

    def _handler(self):
        bot = MagicMock()
        app = MagicMock()
        bot.app = app
        app.is_auto_invoice_mode.get.return_value = False
        bot.ProductManager.verify_item_qty.return_value = {}
        handler = POSPaymentHandler(bot)
        handler._get_active_order_no = MagicMock(return_value="")
        handler.prompt_price_mismatch_dialog = MagicMock(return_value=False)
        handler.return_to_first_page = MagicMock()
        return handler

    def _run(self, handler, final_price):
        with patch("functions.pos.payment_handler.time.sleep"),                 patch("tkinter.messagebox.showwarning") as warn:
            res = handler.check_and_prompt_price_mismatch(final_price=final_price)
        return res, warn

    # --- helper ---
    def test_helper_sums_actual_times_qty(self):
        rows = {
            "A": {"expected": 100, "actual": 100.0, "qty": 2},
            "B": {"expected": 50, "actual": 50.0, "qty": 1},
        }
        self.assertEqual(POSPaymentHandler.pos_total_from_price_rows(rows), 250.0)

    def test_helper_returns_none_when_unknown(self):
        h = POSPaymentHandler.pos_total_from_price_rows
        self.assertIsNone(h(None))
        self.assertIsNone(h({}))
        self.assertIsNone(h(MagicMock()))
        self.assertIsNone(h({"A": {"actual": "NOT_FOUND", "qty": 1}}))
        self.assertIsNone(h({"A": {"actual": 10.0}}))

    # --- decision ---
    def test_matching_pos_total_and_change_no_dialog(self):
        handler = self._handler()
        handler.bot.ProductManager.verify_item_price.return_value = _pos_rows(10740.0)
        handler._get_remaining_balance = MagicMock(return_value=0.0)
        res, warn = self._run(handler, 10740.0)
        self.assertFalse(res)
        handler.prompt_price_mismatch_dialog.assert_not_called()
        warn.assert_not_called()

    def test_pos_total_differs_from_target_shows_pos_total(self):
        handler = self._handler()
        handler.bot.ProductManager.verify_item_price.return_value = _pos_rows(10790.0)
        handler._get_remaining_balance = MagicMock(return_value=-50.0)
        res, _ = self._run(handler, 10740.0)
        self.assertFalse(res)
        kw = handler.prompt_price_mismatch_dialog.call_args[1]
        self.assertEqual(kw["pos_price"], 10790.0)
        self.assertEqual(kw["diff"], -50.0)

    def test_change_disagreeing_with_pos_total_is_flagged(self):
        """POS ตรงกับเป้าหมาย แต่กล่อง Change ไม่เป็น 0 (อาจถูก onblur ปรับ) -> ต้องเตือน"""
        handler = self._handler()
        handler.bot.ProductManager.verify_item_price.return_value = _pos_rows(10740.0)
        handler._get_remaining_balance = MagicMock(return_value=-50.0)
        handler.prompt_price_mismatch_dialog.assert_not_called()
        res, _ = self._run(handler, 10740.0)
        handler.prompt_price_mismatch_dialog.assert_called_once()
        kw = handler.prompt_price_mismatch_dialog.call_args[1]
        self.assertEqual(kw["pos_price"], 10740.0)
        self.assertEqual(kw["diff"], 0.0)

    def test_unreadable_change_uses_pos_total(self):
        handler = self._handler()
        handler.bot.ProductManager.verify_item_price.return_value = _pos_rows(10790.0)
        handler._get_remaining_balance = MagicMock(side_effect=RuntimeError("element gone"))
        res, warn = self._run(handler, 10740.0)
        self.assertFalse(res)
        warn.assert_not_called()
        kw = handler.prompt_price_mismatch_dialog.call_args[1]
        self.assertEqual(kw["pos_price"], 10790.0)

    def test_unknown_pos_total_and_no_sku_opens_dialog_not_messagebox(self):
        """ยอด POS คำนวณไม่ได้ -> ไม่เรียก messagebox จากเธรดบอท แต่ส่งเข้า dialog (เธรด UI) และไม่ถือว่าตรง"""
        handler = self._handler()
        handler.bot.ProductManager.verify_item_price.return_value = None
        handler._get_remaining_balance = MagicMock(return_value=0.0)
        res, warn = self._run(handler, 10740.0)
        warn.assert_not_called()
        handler.prompt_price_mismatch_dialog.assert_called_once()
        kw = handler.prompt_price_mismatch_dialog.call_args[1]
        self.assertTrue(kw["pos_unknown"])
        self.assertIsNone(kw["pos_price"])
        self.assertFalse(res)  # operator chose to stay (dialog mocked to False)

    def test_known_pos_total_passes_pos_unknown_false(self):
        handler = self._handler()
        handler.bot.ProductManager.verify_item_price.return_value = _pos_rows(10740.0)
        handler._get_remaining_balance = MagicMock(return_value=0.0)
        res, warn = self._run(handler, 10740.0)
        self.assertFalse(res)
        handler.prompt_price_mismatch_dialog.assert_not_called()

    def test_unknown_pos_total_with_sku_mismatch_still_opens_dialog(self):
        handler = self._handler()
        handler.bot.ProductManager.verify_item_qty.return_value = {
            "SP2-001845": {"expected": 1, "actual": "NOT_FOUND", "ok": False},
        }
        handler.bot.ProductManager.verify_item_price.return_value = None
        handler._get_remaining_balance = MagicMock(return_value=0.0)
        res, warn = self._run(handler, 10740.0)
        warn.assert_not_called()
        kw = handler.prompt_price_mismatch_dialog.call_args[1]
        self.assertIsNone(kw["pos_price"])
        self.assertIn("SP2-001845", kw["mismatched_skus"][0])


def _mk(value: str = "", text: str = "", displayed: bool = True):
    el = MagicMock()
    el.get_attribute.side_effect = lambda attr: value if attr in ["value", "title"] else ""
    el.text = text
    el.is_displayed.return_value = displayed
    return el


class TestGreenButtonRetryGuard(unittest.TestCase):
    """เคสจริง order 1131227000709899: เป้า 1081 แต่ POS รวม 1080

    ripCash00 มี ng-blur (calPayment) ที่เขียนยอด POS ทับตอน Selenium click ทำให้ช่องเสียโฟกัส
    popup ที่ไม่มีเลขบิลจะกดปุ่มเขียวซ้ำ ต้องไม่กดถ้าหน้าท้ายยังไม่ตรงเป้า (strict mode ใน dev)
    """

    TARGET = 1081.0
    ORDER_NO = "1131227000709899"

    def setUp(self):
        warn_patch = patch("tkinter.messagebox.showwarning")
        warn_patch.start()
        self.addCleanup(warn_patch.stop)
        sleep_patch = patch("functions.pos.payment_handler.time.sleep")
        sleep_patch.start()
        self.addCleanup(sleep_patch.stop)

        self.mock_bot = MagicMock()
        self.mock_app = MagicMock()
        self.mock_driver = MagicMock()
        self.mock_bot.app = self.mock_app
        self.mock_bot.driver = self.mock_driver
        self.mock_bot.wait50 = MagicMock()
        self.mock_bot.cus_order = self.ORDER_NO
        self.mock_app.cus_order.get.return_value = self.ORDER_NO
        self.mock_app.cus_name.get.return_value = "สมชาย รักดี"
        self.mock_app.final_price = self.TARGET
        # วนลูป final_popup_handler หนึ่งรอบ แล้วออก
        self.mock_bot.operation_thread.is_set.side_effect = [False] + [True] * 50

    def _page(self, cash: str, balance: str, btn_displayed: bool = True) -> dict:
        els = {
            "popup": _mk(text="", displayed=True),  # swal2-content: popup ที่ไม่มีเลขบิล
            "confirm": _mk(displayed=True),
            "po": _mk(value=self.ORDER_NO),
            "name": _mk(value="สมชาย รักดี"),
            "cash": _mk(value=cash),
            "remark": _mk(value=self.ORDER_NO),
            "balance": _mk(text=balance),
            "btn": _mk(displayed=btn_displayed),
        }

        def mock_find(by, xpath):
            if "swal2-content" in xpath:
                return els["popup"]
            if "swal2-confirm" in xpath:
                return els["confirm"]
            if "textbox81037000102" in xpath or "IP005" in xpath:
                return els["po"]
            if "textbox81037000101" in xpath:
                return els["name"]
            if "ripCash00" in xpath:
                return els["cash"]
            if "cnRemark" in xpath:
                return els["remark"]
            if "wrimagecard-lightGray" in xpath:
                return els["balance"]
            if "btnPayment" in xpath:
                return els["btn"]
            return MagicMock()  # element อื่นที่ไม่ใช่ตัวตัดสิน

        self.mock_driver.find_element.side_effect = mock_find
        return els

    def _js_clicked(self) -> bool:
        return any(
            c.args and "arguments[0].click" in str(c.args[0])
            for c in self.mock_driver.execute_script.call_args_list
        )

    def _refused_messages(self) -> list:
        return [c.args[0] for c in self.mock_app.update_log.call_args_list if c.args]

    def test_strict_refuses_retry_when_receive_shows_pos_total_1080(self):
        """หลัง blur: ช่อง Receive = 1080 (ยอด POS) และ Change = 0 -> cash ไม่ตรงเป้า 1081 -> ห้ามกดซ้ำ"""
        els = self._page(cash="1,080.00", balance="0.00")
        handler = POSPaymentHandler(self.mock_bot, strict_green_button=True)

        handler.final_popup_handler(is_etax=False, operation_obj=self.mock_bot)

        els["btn"].click.assert_not_called()
        self.assertFalse(self._js_clicked())
        self.assertTrue(
            any("ไม่กดปุ่มเขียวซ้ำ" in m and "cash_price" in m for m in self._refused_messages()),
            self._refused_messages(),
        )

    def test_strict_refuses_retry_when_change_still_one_baht(self):
        """ช่อง Receive ยัง 1081 แต่ Change = 1.00 (POS = 1080) -> balance ไม่ผ่าน -> ห้ามกดซ้ำ"""
        els = self._page(cash="1,081.00", balance="1.00")
        handler = POSPaymentHandler(self.mock_bot, strict_green_button=True)

        handler.final_popup_handler(is_etax=False, operation_obj=self.mock_bot)

        els["btn"].click.assert_not_called()
        self.assertFalse(self._js_clicked())
        self.assertTrue(
            any("ไม่กดปุ่มเขียวซ้ำ" in m and "balance" in m for m in self._refused_messages()),
            self._refused_messages(),
        )

    def test_strict_refuses_retry_when_button_hidden(self):
        """ยอดตรงเป้า แต่ปุ่มเขียวไม่แสดง -> verify ไม่ผ่าน -> ห้ามกดซ้ำ"""
        els = self._page(cash="1,081.00", balance="0.00", btn_displayed=False)
        handler = POSPaymentHandler(self.mock_bot, strict_green_button=True)

        handler.final_popup_handler(is_etax=False, operation_obj=self.mock_bot)

        els["btn"].click.assert_not_called()
        self.assertFalse(self._js_clicked())

    def test_strict_clicks_once_when_receive_and_change_match_target(self):
        """Receive = 1081 และ Change = 0 (POS = 1081 ตรงเป้า) -> verify ผ่าน กดปุ่มเขียวซ้ำหนึ่งครั้ง"""
        els = self._page(cash="1,081.00", balance="0.00")
        handler = POSPaymentHandler(self.mock_bot, strict_green_button=True)

        handler.final_popup_handler(is_etax=False, operation_obj=self.mock_bot)

        els["btn"].click.assert_called_once()
        self.assertFalse(
            any("ไม่กดปุ่มเขียวซ้ำ" in m for m in self._refused_messages()),
            self._refused_messages(),
        )

    def test_default_mode_keeps_legacy_blind_retry(self):
        """ค่าเดิม (strict_green_button=False, ใช้โดยไฟล์ LITE ที่ deploy แล้ว) ยังกดซ้ำโดยไม่ verify เหมือนเดิม
        เทสต์นี้ยืนยันว่าค่าเริ่มต้นไม่เปลี่ยนพฤติกรรม ไม่ได้แปลว่าพฤติกรรมนี้ถูกต้อง"""
        els = self._page(cash="1,080.00", balance="0.00")
        handler = POSPaymentHandler(self.mock_bot)
        self.assertFalse(handler.strict_green_button)

        handler.final_popup_handler(is_etax=False, operation_obj=self.mock_bot)

        els["btn"].click.assert_called_once()


if __name__ == "__main__":
    unittest.main()

