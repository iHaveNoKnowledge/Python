import os
import sys
import unittest
from unittest.mock import MagicMock, patch

PROJECT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from functions.pos.payment_handler import POSPaymentHandler


def _ok_verification():
    return {
        "po_no": {"ok": True}, "cus_name": {"ok": True}, "cash_price": {"ok": True},
        "cn_remark": {"ok": True}, "balance": {"ok": True, "value": 0.0},
        "btn_payment": {"ok": True}, "all_ok": True,
    }


def _bad_change_verification():
    v = _ok_verification()
    v["balance"] = {"ok": False, "value": -50.0}
    v["all_ok"] = False
    return v


class TestGreenButtonVerifiedClick(unittest.TestCase):
    """ปุ่มเขียวต้องไม่ถูกกดเมื่อ Change ไม่เป็น 0 และต้องกดด้วย Selenium click เท่านั้น (ไม่มี JS click)"""

    def setUp(self):
        self.bot = MagicMock()
        self.app = self.bot.app
        self.app.cus_order.get.return_value = "261213TESTORDER"
        self.driver = self.bot.driver
        self.btn = MagicMock()
        self.driver.find_element.return_value = self.btn
        self.handler = POSPaymentHandler(self.bot)

    def test_does_not_click_when_change_is_nonzero(self):
        with patch.object(self.handler, "verify_final_page_elements", return_value=_bad_change_verification()):
            ok = self.handler._click_green_button_verified("test")

        self.assertFalse(ok)
        self.btn.click.assert_not_called()
        self.driver.execute_script.assert_not_called()

    def test_clicks_with_selenium_only_when_verified(self):
        with patch.object(self.handler, "verify_final_page_elements", return_value=_ok_verification()):
            ok = self.handler._click_green_button_verified("test")

        self.assertTrue(ok)
        self.btn.click.assert_called_once()
        for call in self.driver.execute_script.call_args_list:
            self.assertNotIn("click()", call.args[0], "ห้ามใช้ JS click กับปุ่มเขียว")

    def test_no_js_fallback_when_selenium_click_fails(self):
        self.btn.click.side_effect = Exception("element not interactable")
        with patch.object(self.handler, "verify_final_page_elements", return_value=_ok_verification()):
            ok = self.handler._click_green_button_verified("test")

        self.assertFalse(ok)
        for call in self.driver.execute_script.call_args_list:
            self.assertNotIn("click()", call.args[0], "ห้าม fallback เป็น JS click")

    def test_verify_is_run_before_every_click(self):
        with patch.object(self.handler, "verify_final_page_elements", return_value=_ok_verification()) as v:
            self.handler._click_green_button_verified("test", expected_price=3553.0)

        v.assert_called_once()
        self.assertEqual(v.call_args.kwargs.get("expected_price"), 3553.0)


if __name__ == "__main__":
    unittest.main()
