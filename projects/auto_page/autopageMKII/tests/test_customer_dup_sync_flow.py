"""เทสเส้นทาง add_new_customer: เข้าหน้าลูกค้า (sync) เฉพาะใบกำกับบริษัท และเฉพาะหลังชื่อซ้ำ

ครอบคลุม:
- ใบกำกับบุคคล (รหัสสาขาว่าง) ไม่เข้าหน้าลูกค้าแม้ชื่อซ้ำ
- ใบกำกับบริษัทที่ชื่อซ้ำ เข้าหน้าลูกค้า 1 ครั้งด้วยรหัสลูกค้าที่ซ้ำ
- เพิ่มลูกค้าสำเร็จ (ไม่มี popup ซ้ำ) ไม่เข้าหน้าลูกค้า

รัน: python -m unittest projects/auto_page/autopageMKII/tests/test_customer_dup_sync_flow.py
"""
import contextlib
import importlib.util
import io
import os
import sys
import types
import unittest

PROJECT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

MODULE_PATH = os.path.join(PROJECT_DIR, "autopage_MKII_ver5.x.x.py")
_spec = importlib.util.spec_from_file_location("autopage_v5_dupflow", MODULE_PATH)
_mod = importlib.util.module_from_spec(_spec)
sys.modules["autopage_v5_dupflow"] = _mod
with contextlib.redirect_stdout(io.StringIO()):
    _spec.loader.exec_module(_mod)
Bot_POS = _mod.Bot_POS

import pandas as pd  # noqa: E402


class _Var:
    def __init__(self, v):
        self._v = v

    def get(self):
        return self._v


class _Popup:
    def __init__(self, text):
        self.text = text


def _make_bot(branch_type, shopee_code, popup_text, dup_code="C2512101353"):
    """Bot_POS ปลอม: add/resolver/sync เป็น stub ที่บันทึกการเรียก"""
    calls = {"sync": [], "resolver": 0}

    def resolver(self_, popup_el):
        calls["resolver"] += 1
        # เลียนแบบ duplicated_cus_name_resolver: popup สำเร็จ return ก่อนตั้งรหัสซ้ำ
        if OK_POPUP in popup_el.text:
            return
        self_._dup_cus_code = dup_code

    df = pd.DataFrame([{"รหัสประจำสาขา": shopee_code}])
    bot = types.SimpleNamespace(
        cus_order="TEST",
        current_checkpoint="",
        app=types.SimpleNamespace(
            is_tax_required=_Var(True),
            marketplace_target=_Var("SHOPEE"),
            is_auto_invoice_mode=_Var(False),
            branch_type=branch_type,
            tax_branch_num=_Var("00006" if shopee_code else "สำนักงานใหญ่"),
            data_frame=[df],
            target_row=0,
            report_manager=types.SimpleNamespace(record_customer_result=lambda *a, **k: None),
        ),
        addCustomer=lambda *a, **k: None,
        wait_and_get_popup=lambda t=5: _Popup(popup_text),
        duplicated_cus_name_resolver=lambda popup: resolver(bot, popup),
        sync_customer_record_after_duplicate=lambda code: calls["sync"].append(code),
        click_popup_confirm_button=lambda timeout=5: True,
        _dup_cus_code=None,
    )
    return bot, calls


DUP_POPUP = "C2512101353 ชื่อซ้ำ"
OK_POPUP = "Save Successfully."


class TestDuplicateSyncFlow(unittest.TestCase):
    def _run(self, *args, **kwargs):
        bot, calls = _make_bot(*args, **kwargs)
        with contextlib.redirect_stdout(io.StringIO()):
            Bot_POS.add_new_customer(bot)
        return calls

    def test_company_invoice_with_duplicate_visits_customer_page_once(self):
        calls = self._run("สาขาย่อย", "00006", DUP_POPUP)
        self.assertEqual(calls["resolver"], 1)
        self.assertEqual(calls["sync"], ["C2512101353"])

    def test_personal_invoice_with_duplicate_never_visits_customer_page(self):
        calls = self._run("สาขาย่อย", None, DUP_POPUP)
        self.assertEqual(calls["resolver"], 1)
        self.assertEqual(calls["sync"], [])

    def test_successful_add_without_duplicate_never_visits_customer_page(self):
        calls = self._run("สาขาย่อย", "00006", OK_POPUP)
        self.assertEqual(calls["resolver"], 1)
        self.assertEqual(calls["sync"], [])


if __name__ == "__main__":
    unittest.main()
