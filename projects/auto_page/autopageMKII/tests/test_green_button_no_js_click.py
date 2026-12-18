"""Guard: ปุ่มเขียวหน้าท้าย (#btnPayment) ต้องกดด้วย Selenium click เท่านั้น ห้าม JS click

เหตุผล: ปุ่มเขียวหน้าท้ายต้อง verify หน้าท้ายก่อน (Amount = เป้า, Change = 0) และ JS click
จะข้ามการเช็ค visibility/enabled ของ Selenium ทำให้ ng-click ทำงานทั้งที่หน้ายังไม่พร้อม
(ดู CHANGELOG [ver5.x.x] 2026-12-15). ปุ่มใน modal เปลี่ยนราคา/ลูกค้า (pricing_engine.py)
ใช้ JS click ได้ตามปกติ จึงไม่อยู่ในการตรวจนี้.

เทสต์นี้สแกนซอร์สแบบ static จึงไม่ต้องเปิดเบราว์เซอร์.
"""
import ast
import os
import re
import unittest

APP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))

# ไฟล์ที่มีทางกดปุ่มเขียวหน้าท้ายในเวอร์ชันปัจจุบัน (ไม่รวมไฟล์ LITE/เวอร์ชันเก่าที่ freeze แล้ว)
GUARDED_FILES = [
    os.path.join(APP_DIR, 'functions', 'pos', 'payment_handler.py'),
    os.path.join(APP_DIR, 'autopage_MKII_ver5.x.x.py'),
]

GREEN_MARKERS = ('btnPayment', 'wrimagecard-green')


def _is_js_click_call(node: ast.AST) -> bool:
    """execute_script(...) ที่ script string มี .click( หรือ dispatchEvent(new MouseEvent"""
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    if not (isinstance(func, ast.Attribute) and func.attr == 'execute_script'):
        return False
    if not node.args or not isinstance(node.args[0], ast.Constant) or not isinstance(node.args[0].value, str):
        return False
    script = node.args[0].value
    return bool(re.search(r'\.click\s*\(', script)) or 'MouseEvent' in script


class TestGreenButtonNoJsClick(unittest.TestCase):

    def test_verified_click_function_has_no_js_click(self):
        """_click_green_button_verified ต้องไม่มี execute_script ที่ click"""
        path = os.path.join(APP_DIR, 'functions', 'pos', 'payment_handler.py')
        with open(path, encoding='utf-8') as f:
            tree = ast.parse(f.read(), filename=path)

        funcs = [n for n in ast.walk(tree)
                 if isinstance(n, ast.FunctionDef) and n.name == '_click_green_button_verified']
        self.assertEqual(len(funcs), 1, "ต้องพบ _click_green_button_verified ใน payment_handler.py ตัวเดียว")

        offenders = [n.lineno for n in ast.walk(funcs[0]) if _is_js_click_call(n)]
        self.assertEqual(offenders, [], f"พบ JS click ใน _click_green_button_verified ที่บรรทัด {offenders}")

    def test_no_js_click_targets_green_button(self):
        """JS click ต้องไม่ได้รับ element ของปุ่มเขียว (btnPayment) เป็นเป้าหมาย

        ตรวจจากเป้าหมายของ JS click ไม่ใช่ระยะบรรทัด: ปุ่ม OK ของ swal2 และ overlay ที่อยู่ใกล้กัน
        เป็นคนละปุ่มและยังอนุญาตให้ใช้ JS click ได้
        """
        problems = []
        for path in GUARDED_FILES:
            with open(path, encoding='utf-8') as f:
                source = f.read()
            tree = ast.parse(source, filename=path)
            for node in ast.walk(tree):
                if not _is_js_click_call(node):
                    continue
                # arguments[0] ของ execute_script คือ element ที่จะถูกคลิก
                target_src = ""
                if len(node.args) >= 2:
                    target_src = ast.get_source_segment(source, node.args[1]) or ""
                script_src = node.args[0].value
                text = f"{target_src} {script_src}"
                if any(m in text for m in GREEN_MARKERS) or re.search(r'\bbtn_payment\b', text):
                    problems.append(f"{os.path.basename(path)}:{node.lineno} JS click ไปที่ปุ่มเขียว: {text.strip()[:120]}")

        self.assertEqual(problems, [], "\n".join(problems))


class TestDismissSwalPopup(unittest.TestCase):
    """dismiss_swal_popup: ปุ่มยืนยันที่มองเห็นก่อน, ไม่มีค่อย overlay (popup ไม่มีปุ่ม OK)"""

    def setUp(self):
        from unittest.mock import MagicMock
        from functions.pos.payment_handler import POSPaymentHandler
        self.bot = MagicMock()
        self.driver = self.bot.driver
        self.handler = POSPaymentHandler(self.bot)

    def _btn(self, displayed=True, click_raises=False):
        from unittest.mock import MagicMock
        b = MagicMock()
        b.is_displayed.return_value = displayed
        if click_raises:
            b.click.side_effect = Exception("not interactable")
        return b

    def _scripts(self):
        return [c.args[0] for c in self.driver.execute_script.call_args_list if c.args]

    def test_visible_confirm_button_is_clicked_before_overlay(self):
        btn = self._btn(displayed=True)
        self.driver.find_elements.return_value = [btn]
        self.assertEqual(self.handler.dismiss_swal_popup(), "button")
        btn.click.assert_called_once()
        self.assertFalse(any("swal2-overlay" in s for s in self._scripts()))

    def test_hidden_confirm_button_falls_back_to_overlay(self):
        self.driver.find_elements.return_value = [self._btn(displayed=False)]
        self.assertEqual(self.handler.dismiss_swal_popup(), "overlay")
        self.assertTrue(any("swal2-overlay" in s for s in self._scripts()))

    def test_no_button_uses_overlay(self):
        self.driver.find_elements.return_value = []
        self.assertEqual(self.handler.dismiss_swal_popup(), "overlay")

    def test_button_click_failure_uses_js_click_on_same_button(self):
        btn = self._btn(displayed=True, click_raises=True)
        self.driver.find_elements.return_value = [btn]
        self.assertEqual(self.handler.dismiss_swal_popup(), "button")
        self.assertTrue(any("arguments[0].click" in s for s in self._scripts()))


class TestLivePopupHandlerUsesDismissHelper(unittest.TestCase):
    """final_popup_handler (ทางที่ทำงานจริง) ต้องปิด popup error ผ่าน dismiss_swal_popup

    ระวัง: autopage_MKII_ver5.x.x.py มี _legacy_final_popup_after_green_btn_handler ที่ไม่มีใครเรียก
    การแก้ที่นั่นจึงไม่มีผลกับการทำงานจริง เทสต์นี้กันไม่ให้แก้ผิดที่
    """

    def test_non_invoice_branch_calls_dismiss_helper(self):
        path = os.path.join(APP_DIR, 'functions', 'pos', 'payment_handler.py')
        with open(path, encoding='utf-8') as f:
            tree = ast.parse(f.read(), filename=path)
        funcs = [n for n in ast.walk(tree)
                 if isinstance(n, ast.FunctionDef) and n.name == 'final_popup_handler']
        self.assertEqual(len(funcs), 1)
        calls = [n for n in ast.walk(funcs[0])
                 if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                 and n.func.attr == 'dismiss_swal_popup']
        self.assertTrue(calls, "final_popup_handler ต้องเรียก dismiss_swal_popup ในกรณี popup ที่ไม่มีเลขบิล")


if __name__ == '__main__':
    unittest.main()
