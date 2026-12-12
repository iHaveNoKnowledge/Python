"""เทสการเลือกลูกค้า HQ ใน dropdown ของ SMCO (select_cus_name_from_lis)

ครอบคลุม:
- helper ใน functions/customer_name.py (ชื่อหลัก / สำนักงานใหญ่ / สาขา)
- เมธอดจริง Bot_POS.select_cus_name_from_lis กับ fake driver (ไม่แตะ Chrome จริง)

รัน: python -m unittest projects/auto_page/autopageMKII/tests/test_customer_hq_select.py
"""
import contextlib
import importlib.util
import io
import os
import re
import sys
import threading
import types
import unittest

PROJECT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from functions.customer_name import (  # noqa: E402
    customer_core_key,
    is_hq_candidate,
    is_hq_customer_match,
)

MODULE_PATH = os.path.join(PROJECT_DIR, "autopage_MKII_ver5.x.x.py")
_spec = importlib.util.spec_from_file_location("autopage_v5_hq", MODULE_PATH)
_mod = importlib.util.module_from_spec(_spec)
sys.modules["autopage_v5_hq"] = _mod
with contextlib.redirect_stdout(io.StringIO()):
    _spec.loader.exec_module(_mod)
Bot_POS = _mod.Bot_POS

import pandas as pd  # noqa: E402

# รายการจริงจาก dropdown SMCO เมื่อค้นด้วยเลขผู้เสียภาษี 0105509001118
REAL_HQ_LIST = [
    "C210386890-บริษัท เกษมกิจ (โรงแรม เคปพันวา ภูเก็ต) สาขาที่ 00001",
    "C2401081352-บริษัท เกษมกิจ จำกัด (โรงแรมคลาสสิค คามิโอ) สาขาที่ 00025",
    "C2209091066-บริษัทเกษมกิจ จำกัด  (สำนักงานใหญ่)",
    "C201100027190-บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่)",
    "C2508190118-บริษัท เกษมกิจ จำกัด (โรงแรมเคปนิทรา หัวหิน) สาขาที่ 00022",
    "C2512101353-บริษัท เกษมกิจ จำกัด ( สำนักงานใหญ่)",
    "C2401081347-บริษัท เกษมกิจ จำกัด (โรงแรมคลาสสิค คามิโม) สาขาที่ 00025",
    "C2312201525-บริษัท เกษมกิจ จำกัด (โรงแรมแคนทารี่ฮิลส์ เชียงใหม่) สาขาที่00020",
]
TRAP_HOTEL_NO_BRANCH_NUMBER = "C2999999999-บริษัท เกษมกิจ จำกัด (โรงแรมเคปภูดู)"
DESIRE_HQ = "บริษัท เกษมกิจ จำกัด"


class Var:
    def __init__(self, v):
        self.v = v

    def get(self):
        return self.v

    def set(self, v):
        self.v = v


class _El:
    def __init__(self, drv, xp):
        self.drv, self.xp = drv, xp
        self.text = ""

    def click(self):
        self.drv.clicked.append(self.xp)

    def is_displayed(self):
        return False


class _Driver:
    def __init__(self):
        self.clicked = []
        self.switch_to = types.SimpleNamespace(window=lambda *a, **k: None)

    def find_element(self, by, xp):
        if xp.startswith("/html/body/div[16]"):
            raise Exception("no alert")
        return _El(self, xp)

    def find_elements(self, by, xp):
        return []


def _select(desire, candidates, branch_code="00000", branch_type="สำนักงานใหญ่",
            df_branch_code=None):
    """เรียกเมธอดจริง คืน (idx ที่คลิก) หรือ None ถ้าไม่คลิกและไปเส้นทาง Add ใหม่"""
    drv = _Driver()
    added = []
    df = pd.DataFrame([{"รหัสประจำสาขา": df_branch_code}])
    app = types.SimpleNamespace(
        marketplace_target=Var("SHOPEE"), is_tax_required=Var(True),
        tax_num=Var("0105509001118"), tax_branch_num=Var(branch_code),
        branch_type=branch_type, data_frame=[df], target_row=0,
        cus_name=Var(desire), cus_tax_name_lazada=Var(""),
        report_manager=types.SimpleNamespace(record_customer_result=lambda *a, **k: None),
    )
    self = types.SimpleNamespace(
        cus_order="TEST", app=app, driver=drv, operation_thread=threading.Event(),
        cus_name_span_elmt=None, merged_dict={"SMCO :: เปิดการขาย": "h"}, tax_info={},
        cus_search_input=desire, cus_name_dropdown_elmt_loc="",
        add_new_customer=lambda cb: added.append(True),
        get_customer_name_ready=lambda *a, **k: None,
    )
    with contextlib.redirect_stdout(io.StringIO()):
        Bot_POS.select_cus_name_from_lis(self, desire, candidates)
    if added:
        return None
    clicks = [c for c in drv.clicked if "select2-memberSearch-results']/li[" in c]
    if not clicks:
        return None
    return int(re.search(r"li\[(\d+)\]", clicks[-1]).group(1)) - 1


class TestCustomerHelpers(unittest.TestCase):
    def test_core_key_ignores_branch_label_and_spacing(self):
        self.assertEqual(customer_core_key("C1-บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่)"), "เกษมกิจ")
        self.assertEqual(customer_core_key("C2-บริษัทเกษมกิจ จำกัด  (สำนักงานใหญ่)"), "เกษมกิจ")
        self.assertEqual(customer_core_key("C3-บริษัท เกษมกิจ (โรงแรม เคปพันวา) สาขาที่ 00001"), "เกษมกิจ")

    def test_core_key_keeps_different_companies_apart(self):
        self.assertNotEqual(customer_core_key("บริษัท เกษมกิจการค้า จำกัด"), customer_core_key(DESIRE_HQ))

    def test_hq_label_accepted_with_any_spacing(self):
        self.assertTrue(is_hq_candidate("C1-บริษัท เกษมกิจ จำกัด ( สำนักงานใหญ่)"))
        self.assertTrue(is_hq_candidate("C1-บริษัท เกษมกิจ จำกัด (สํานักงานใหญ่)"))
        self.assertTrue(is_hq_candidate("C1-บริษัท เกษมกิจ จำกัด"))

    def test_branch_and_hotel_labels_rejected(self):
        self.assertFalse(is_hq_candidate(TRAP_HOTEL_NO_BRANCH_NUMBER))
        self.assertFalse(is_hq_candidate("C1-บริษัท เกษมกิจ (โรงแรม เคปพันวา ภูเก็ต) สาขาที่ 00001"))
        self.assertFalse(is_hq_candidate("C1-บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่) สาขาที่ 00002"))

    def test_hq_match_requires_exact_core_name(self):
        self.assertTrue(is_hq_customer_match("C1-บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่)", DESIRE_HQ))
        self.assertFalse(is_hq_customer_match("C1-บริษัท เกษมกิจการค้า จำกัด (สำนักงานใหญ่)", DESIRE_HQ))


class TestSelectCustomerHQ(unittest.TestCase):
    def test_real_dropdown_picks_an_hq_entry(self):
        idx = _select(DESIRE_HQ, REAL_HQ_LIST)
        self.assertIsNotNone(idx)
        self.assertIn("(สำนักงานใหญ่)", REAL_HQ_LIST[idx].replace(" ", "").replace("สํานัก", "สำนัก"))
        self.assertIn("เกษมกิจ", REAL_HQ_LIST[idx])

    def test_hotel_entry_without_branch_number_is_skipped(self):
        idx = _select(DESIRE_HQ, [TRAP_HOTEL_NO_BRANCH_NUMBER] + REAL_HQ_LIST)
        self.assertIsNotNone(idx)
        self.assertNotEqual(([TRAP_HOTEL_NO_BRANCH_NUMBER] + REAL_HQ_LIST)[idx], TRAP_HOTEL_NO_BRANCH_NUMBER)
        self.assertIn("(สำนักงานใหญ่)", ([TRAP_HOTEL_NO_BRANCH_NUMBER] + REAL_HQ_LIST)[idx])

    def test_similar_company_name_is_not_picked(self):
        cands = ["C1111-บริษัท เกษมกิจการค้า จำกัด", "C2209091066-บริษัทเกษมกิจ จำกัด (สำนักงานใหญ่)"]
        self.assertEqual(_select(DESIRE_HQ, cands), 1)

    def test_branch_path_still_picks_matching_branch(self):
        idx = _select(DESIRE_HQ, REAL_HQ_LIST, branch_code="00025", branch_type="สาขาย่อย",
                      df_branch_code="00025")
        self.assertEqual(idx, 1)
        self.assertIn("00025", REAL_HQ_LIST[idx])


if __name__ == "__main__":
    unittest.main()


from functions.customer_name import (  # noqa: E402
    branch_label_has_inner_space,
    expected_branch_code,
    fix_branch_label_spacing,
)


class TestBranchLabelHelpers(unittest.TestCase):
    def test_space_after_open_paren_is_removed(self):
        self.assertEqual(fix_branch_label_spacing("บริษัท เกษมกิจ จำกัด ( สำนักงานใหญ่)"),
                         "บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่)")
        self.assertTrue(branch_label_has_inner_space("บริษัท เกษมกิจ จำกัด ( สำนักงานใหญ่)"))

    def test_clean_label_untouched(self):
        self.assertFalse(branch_label_has_inner_space("บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่)"))

    def test_expected_branch_code(self):
        self.assertEqual(expected_branch_code("สำนักงานใหญ่", None), "00000")
        self.assertEqual(expected_branch_code("สาขาย่อย", "00006", "00006"), "00006")
        self.assertEqual(expected_branch_code("สาขาย่อย", "00006", 6), "00006")
        self.assertEqual(expected_branch_code("สาขาย่อย", None, "00006"), "")
        # สาขาย่อยที่รหัสประจำสาขาว่าง = Personal
        self.assertEqual(expected_branch_code("สาขาย่อย", "สำนักงานใหญ่", None), "")


class _FakeEl:
    def __init__(self, value="", text=""):
        self.value = value
        self.text = text
        self.clicked = 0

    def get_attribute(self, name):
        return {"value": self.value, "textContent": self.text}.get(name, "")

    def is_displayed(self):
        return True

    def is_enabled(self):
        return True

    def click(self):
        self.clicked += 1


class _FakeSyncDriver:
    def __init__(self, name_th, name_en, branch):
        self.els = {
            "input[ng-model='storeModel.nameTh']": _FakeEl(name_th),
            "input[ng-model='storeModel.nameEn']": _FakeEl(name_en),
            "input#branchCode": _FakeEl(branch),
            "div.btn-group.pull-right a.btn.btn-default": _FakeEl(),
        }
        self.save = _FakeEl()
        self.switched = []
        self.switch_to = types.SimpleNamespace(window=lambda h: self.switched.append(h))

    def find_element(self, by, sel):
        if sel == "//div//a[@id='createButton' and @ng-click='save()']":
            return self.save
        return self.els[sel]

    def find_elements(self, by, sel):
        return [self.els[sel]] if sel in self.els else []

    def execute_script(self, *a, **k):
        return None


class TestSyncSelectedCustomerRecord(unittest.TestCase):
    def _run(self, name_th, name_en, branch, branch_type="สำนักงานใหญ่", shopee_code=None):
        drv = _FakeSyncDriver(name_th, name_en, branch)
        writes = []
        rec = []
        df = pd.DataFrame([{"รหัสประจำสาขา": "00001" if branch_type == "สาขาย่อย" else None}])
        self_ = types.SimpleNamespace(
            cus_order="TEST", driver=drv, merged_dict={"SMCO :: เปิดการขาย": "pos", "SMCO :: ลูกค้า": "cus"},
            current_checkpoint="", operation_thread=threading.Event(),
            app=types.SimpleNamespace(branch_type=branch_type, data_frame=[df], target_row=0,
                                      tax_branch_num=types.SimpleNamespace(get=lambda: shopee_code or "สำนักงานใหญ่"),
                                      report_manager=types.SimpleNamespace(
                                          record_customer_result=lambda *a, **k: rec.append(k or a))),
            get_tabs=lambda *a, **k: None,
            direct_to_customer_info=lambda code: None,
            js_input_value=lambda el, v: writes.append(v),
            wait_and_get_popup=lambda t=5: _FakeEl(text="Save Successfully."),
            click_popup_confirm_button=lambda timeout=5: True,
        )
        with contextlib.redirect_stdout(io.StringIO()):
            _mod.Bot_POS.sync_selected_customer_record(self_, "C2512101353")
        return writes, drv.save.clicked, rec

    def test_hq_with_space_and_wrong_branch_is_fixed_and_saved(self):
        writes, saved, _ = self._run("บริษัท เกษมกิจ จำกัด ( สำนักงาน ใหญ่)",
                                     "บริษัท เกษมกิจ จำกัด ( สำนักงาน ใหญ่)", "00028")
        self.assertEqual(saved, 1)
        self.assertIn("บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่)", writes)
        self.assertIn("00000", writes)

    def test_en_is_forced_equal_to_th(self):
        writes, saved, _ = self._run("บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่)",
                                     "Kasemkij Co., Ltd.", "00000")
        self.assertEqual(saved, 1)
        self.assertEqual(writes, ["บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่)"])

    def test_already_correct_record_is_still_saved_without_writes(self):
        # กด save เสมอ แม้ค่าถูกอยู่แล้ว (ไม่เขียนค่าซ้ำ)
        writes, saved, _ = self._run("บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่)",
                                     "บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่)", "00000")
        self.assertEqual(writes, [])
        self.assertEqual(saved, 1)

    def test_branch_order_uses_shopee_branch_code(self):
        writes, saved, _ = self._run("บริษัท เกษม จำกัด (สาขาที่ 00006)",
                                     "บริษัท เกษม จำกัด (สาขาที่ 00006)", "00001",
                                     branch_type="สาขาย่อย", shopee_code="00006")
        self.assertIn("00006", writes)
        self.assertNotIn("00001", writes)
        self.assertEqual(saved, 1)


# ---------------------------------------------------------------------------
# รายงานก่อน/หลังเปลี่ยน (ไม่กด save จริง: ทุก driver เป็น fake)
# ---------------------------------------------------------------------------
_TH_SEL = "input[ng-model='storeModel.nameTh']"
_EN_SEL = "input[ng-model='storeModel.nameEn']"
_BR_SEL = "input#branchCode"


def _sync_before_after(name_th, name_en, branch, branch_type="สำนักงานใหญ่", shopee_code=None, column="00001"):
    drv = _FakeSyncDriver(name_th, name_en, branch)
    df = pd.DataFrame([{"รหัสประจำสาขา": column if branch_type == "สาขาย่อย" else None}])  # คอลัมน์ค้างเก่า
    self_ = types.SimpleNamespace(
        cus_order="TEST", driver=drv, merged_dict={"SMCO :: เปิดการขาย": "pos", "SMCO :: ลูกค้า": "cus"},
        current_checkpoint="", operation_thread=threading.Event(),
        app=types.SimpleNamespace(branch_type=branch_type, data_frame=[df], target_row=0,
                                  tax_branch_num=types.SimpleNamespace(get=lambda: shopee_code or "สำนักงานใหญ่"),
                                  report_manager=types.SimpleNamespace(record_customer_result=lambda *a, **k: None)),
        get_tabs=lambda *a, **k: None,
        direct_to_customer_info=lambda code: None,
        js_input_value=lambda el, v: setattr(el, "value", v),
        wait_and_get_popup=lambda t=5: _FakeEl(text="Save Successfully."),
        click_popup_confirm_button=lambda timeout=5: True,
    )
    with contextlib.redirect_stdout(io.StringIO()):
        _mod.Bot_POS.sync_selected_customer_record(self_, "C2512101353")
    return {
        "name_th": drv.els[_TH_SEL].value,
        "name_en": drv.els[_EN_SEL].value,
        "branch": drv.els[_BR_SEL].value,
        "saved": drv.save.clicked,
    }


class TestBeforeAfterReport(unittest.TestCase):
    CASES = [
        ("C2512101353 เดิม (ช่องว่างในวงเล็บ + branch 00028)",
         "บริษัท เกษมกิจ จำกัด ( สำนักงาน ใหญ่)", "บริษัท เกษมกิจ จำกัด ( สำนักงาน ใหญ่)", "00028",
         "สำนักงานใหญ่", None,
         "บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่)", "บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่)", "00000", 1),
        ("ถูกอยู่แล้ว (ไม่ต้องบันทึก)",
         "บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่)", "บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่)", "00000",
         "สำนักงานใหญ่", None,
         "บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่)", "บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่)", "00000", 1),
        ("EN ไม่ตรง TH (EN ต้องถูกบังคับให้เท่ากัน)",
         "บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่)", "Kasemkij Co., Ltd.", "00000",
         "สำนักงานใหญ่", None,
         "บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่)", "บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่)", "00000", 1),
        ("สาขาย่อย: หมายเหตุลูกค้า 00006 ทับคอลัมน์ค้างเก่า 00001",
         "บริษัท เกษม จำกัด (สาขา 00001)", "บริษัท เกษม จำกัด (สาขา 00001)", "00001",
         "สาขาย่อย", "00006",
         "บริษัท เกษม จำกัด (สาขา00006)", "บริษัท เกษม จำกัด (สาขา00006)", "00006", 1),
    ]

    def test_print_expected_before_after(self):
        lines = []
        for (label, th0, en0, br0, btype, shopee, th_exp, en_exp, br_exp, saved_exp) in self.CASES:
            got = _sync_before_after(th0, en0, br0, btype, shopee)
            lines.append(f"\n[{label}]")
            lines.append(f"  name_th   expected={th_exp!r}\n            before={th0!r}\n            after ={got['name_th']!r}")
            lines.append(f"  name_en   expected={en_exp!r}\n            before={en0!r}\n            after ={got['name_en']!r}")
            lines.append(f"  branch    expected={br_exp!r}\n            before={br0!r}\n            after ={got['branch']!r}")
            lines.append(f"  saved     expected={saved_exp}  actual={got['saved']}")
            self.assertEqual(got["name_th"], th_exp)
            self.assertEqual(got["name_en"], en_exp)
            self.assertEqual(got["branch"], br_exp)
            self.assertEqual(got["saved"], saved_exp)
        print("\n=== SYNC BEFORE/AFTER ===" + "\n".join(lines))


class _ResolverDriver:
    def __init__(self):
        self.save = _FakeEl()
        self.current_url = "http://192.168.0.11:8080/smartcore/smartpos/pointofsales/posmainv3.htm?mc=POS202002"
        self.switch_to = types.SimpleNamespace(window=lambda h: None)

    def find_element(self, by, sel):
        if sel == "//div//a[@id='createButton' and @ng-click='save()']":
            return self.save
        if "swal2-confirm" in sel:
            return _FakeEl()
        raise AssertionError(f"unexpected locator: {sel}")

    def find_elements(self, by, sel):
        return []

    def execute_script(self, *a, **k):
        return None


class TestResolverSaveLocator(unittest.TestCase):
    def test_duplicated_resolver_uses_relative_save_and_reports_tax(self):
        drv = _ResolverDriver()
        tax = {"value": "", "after": None}

        def fake_edit_cus_info(code):
            # จำลองขั้น edit_cus_info (เขียนเลขผู้เสียภาษี) เฉพาะในเทสนี้
            tax["after"] = "0105509001118"

        self_ = types.SimpleNamespace(
            cus_order="TEST", driver=drv, current_checkpoint="", operation_thread=threading.Event(),
            merged_dict={"SMCO :: เปิดการขาย": "pos", "SMCO :: ลูกค้า": "cus"},
            app=types.SimpleNamespace(
                tax_num=Var("0105509001118"),
                smco_api=types.SimpleNamespace(get_cus_data=lambda **k: types.SimpleNamespace(json=lambda: []))),
            wait5=types.SimpleNamespace(until=lambda cond: None),
            get_cookies_from_driver=lambda: {},
            get_tabs=lambda *a, **k: None,
            direct_to_customer_info=lambda code: None,
            edit_cus_info=fake_edit_cus_info,
        )
        popup = _FakeEl(text="C2512101353 duplicated customer name")
        with contextlib.redirect_stdout(io.StringIO()):
            _mod.Bot_POS.duplicated_cus_name_resolver(self_, popup)
        print("\n=== RESOLVER (tax field, simulated edit_cus_info) ===\n"
              f"  save locator matched & clicked: expected=1 actual={drv.save.clicked}\n"
              f"  tax before={tax['value']!r}  expected_after='0105509001118'  after={tax['after']!r}")
        self.assertEqual(drv.save.clicked, 1)
        self.assertEqual(tax["after"], "0105509001118")


from functions.customer_name import fix_branch_number_in_name  # noqa: E402


class TestBranchNumberInName(unittest.TestCase):
    def test_branch_number_follows_shopee_code(self):
        self.assertEqual(fix_branch_number_in_name("บริษัท เกษม จำกัด (สาขา00001)", "00006"),
                         "บริษัท เกษม จำกัด (สาขา00006)")

    def test_hq_name_untouched(self):
        self.assertEqual(fix_branch_number_in_name("บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่)", "00006"),
                         "บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่)")

    def test_hq_order_never_rewrites(self):
        self.assertEqual(fix_branch_number_in_name("บริษัท เกษม จำกัด (สาขา00001)", "00000"),
                         "บริษัท เกษม จำกัด (สาขา00001)")

    def test_non_branch_parentheses_untouched(self):
        self.assertEqual(fix_branch_number_in_name("บริษัท เกษม (โรงแรม เคปพันวา) 00001", "00006"),
                         "บริษัท เกษม (โรงแรม เคปพันวา) 00001")


class TestEffectiveBranchPriority(unittest.TestCase):
    def test_note_branch_wins_over_stale_column(self):
        got = _sync_before_after("บริษัท เกษม จำกัด (สาขา00001)", "บริษัท เกษม จำกัด (สาขา00001)", "00001",
                                 "สาขาย่อย", "00006")
        self.assertEqual(got["branch"], "00006")
        self.assertEqual(got["name_th"], "บริษัท เกษม จำกัด (สาขา00006)")

    def test_expected_code_helper_uses_effective_value(self):
        self.assertEqual(expected_branch_code("สาขาย่อย", "00006", "00006"), "00006")
        self.assertEqual(expected_branch_code("สาขาย่อย", "6", "6"), "00006")
        self.assertEqual(expected_branch_code("สำนักงานใหญ่", "สำนักงานใหญ่"), "00000")
        self.assertEqual(expected_branch_code("สาขาย่อย", ""), "")


class TestPersonalCustomer(unittest.TestCase):
    def test_personal_branch_order_without_code_writes_nothing(self):
        # สาขาย่อย + รหัสประจำสาขาว่าง = Personal: ไม่มีวงเล็บ ไม่มี branchCode (ไม่เขียนค่า แต่ยังกด save)
        name = "ประภาส พูลเกษม"
        got = _sync_before_after(name, name, "", "สาขาย่อย", "สำนักงานใหญ่", column=None)
        self.assertEqual(got["name_th"], name)
        self.assertEqual(got["name_en"], name)
        self.assertEqual(got["branch"], "")
        self.assertEqual(got["saved"], 1)


class TestSelectedLabelSkip(unittest.TestCase):
    """ข้ามการเปิดหน้าลูกค้าเมื่อชื่อ/วงเล็บสาขาใน dropdown ถูกแล้ว (branchCode ยังไม่ถูกตรวจ)"""

    def test_hq_label_ok_skips(self):
        from functions.customer_name import selected_label_is_ok
        self.assertTrue(selected_label_is_ok(
            "×C2606251124-บริษัท เอ็กซ์เพิร์ท พาร์ทเนอร์ส จำกัด (สำนักงานใหญ่)",
            "บริษัท เอ็กซ์เพิร์ท พาร์ทเนอร์ส จำกัด", "สำนักงานใหญ่", "สำนักงานใหญ่", None))

    def test_hotel_label_does_not_skip(self):
        from functions.customer_name import selected_label_is_ok
        self.assertFalse(selected_label_is_ok(
            "C2999999999-บริษัท เกษมกิจ จำกัด (โรงแรมเคปภูดู)",
            "บริษัท เกษมกิจ จำกัด", "สำนักงานใหญ่", "สำนักงานใหญ่", None))

    def test_branch_label_ok_skips_only_with_matching_number(self):
        from functions.customer_name import selected_label_is_ok
        self.assertTrue(selected_label_is_ok(
            "C1-บริษัท กรไทย จำกัด (สาขา00006)", "บริษัท กรไทย จำกัด", "สาขาย่อย", "00006", "00006"))
        self.assertFalse(selected_label_is_ok(
            "C1-บริษัท กรไทย จำกัด (สาขา00001)", "บริษัท กรไทย จำกัด", "สาขาย่อย", "00006", "00006"))

    def test_personal_without_bracket_skips(self):
        from functions.customer_name import selected_label_is_ok
        self.assertTrue(selected_label_is_ok(
            "C1600-ประภาส พูลเกษม", "ประภาส พูลเกษม", "สาขาย่อย", "สำนักงานใหญ่", None))
        self.assertFalse(selected_label_is_ok(
            "C1600-ประภาส พูลเกษม (สำนักงานใหญ่)", "ประภาส พูลเกษม", "สาขาย่อย", "สำนักงานใหญ่", None))

    def test_different_name_does_not_skip(self):
        from functions.customer_name import selected_label_is_ok
        self.assertFalse(selected_label_is_ok(
            "C2-บริษัท อื่น จำกัด (สำนักงานใหญ่)", "บริษัท เอ็กซ์เพิร์ท จำกัด", "สำนักงานใหญ่", "สำนักงานใหญ่", None))


class TestCustomerCodeFromLabel(unittest.TestCase):
    """select2 textContent มี '×' นำหน้าเมื่อเลือกลูกค้าแล้ว (ต้องอ่านรหัสได้)"""

    def test_label_with_clear_mark(self):
        from functions.customer_name import customer_code_from_label
        self.assertEqual(customer_code_from_label(
            "×cx200600023450-บริษัท เรียล อินทิกริตี จำกัด (สำนักงานใหญ่)"), "cx200600023450")

    def test_label_without_clear_mark(self):
        from functions.customer_name import customer_code_from_label
        self.assertEqual(customer_code_from_label("C2606251124-บริษัท เอ็กซ์เพิร์ท จำกัด"), "C2606251124")

    def test_empty_or_no_code_returns_none(self):
        from functions.customer_name import customer_code_from_label
        self.assertIsNone(customer_code_from_label(""))
        self.assertIsNone(customer_code_from_label("Select customer"))

    def test_short_z_codes_from_lost_data_list(self):
        from functions.customer_name import customer_code_from_label, selected_label_is_ok
        self.assertEqual(customer_code_from_label("Z15-Z15 (Lost Data)"), "Z15")
        self.assertEqual(customer_code_from_label("Z5-น.ส.วิชาดา พงษ์สวัสดิ์"), "Z5")
        self.assertEqual(customer_code_from_label("×Z1-Z1 (Lost Data)"), "Z1")
        self.assertFalse(selected_label_is_ok("Z5-น.ส.วิชาดา พงษ์สวัสดิ์ (สำนักงานใหญ่)",
                                              "น.ส.วิชาดา พงษ์สวัสดิ์", "สาขาย่อย", "สำนักงานใหญ่", None))

    def test_all_code_shapes(self):
        from functions.customer_name import customer_code_from_label
        self.assertEqual(customer_code_from_label("×C000002-ศิริวรรณ 0861546347"), "C000002")
        self.assertEqual(customer_code_from_label("×CX200600023450-บริษัท เรียล จำกัด"), "CX200600023450")
        self.assertEqual(customer_code_from_label("cx200600023450-บริษัท เรียล จำกัด"), "cx200600023450")
        self.assertEqual(customer_code_from_label("×C2606251124-บริษัท เอ็กซ์เพิร์ท จำกัด"), "C2606251124")


# ---------------------------------------------------------------------------
# ใบกำกับบุคคล: ป้ายที่มีวงเล็บสาขา/สนญ. ต้องไม่ถูกเลือก
# (ประเภทสาขา = "สาขาย่อย" แต่คอลัมน์ รหัสประจำสาขา ว่าง = ลูกค้าบุคคล)
# ---------------------------------------------------------------------------
PERSONAL_NAME = "ประภาส พูลเกษม"


def _select_personal(candidates):
    """เรียก select_cus_name_from_lis ในเส้นทางใบกำกับบุคคล"""
    return _select(PERSONAL_NAME, candidates, branch_code="สำนักงานใหญ่",
                   branch_type="สาขาย่อย", df_branch_code=None)


class TestSelectPersonalSkipsBracketedLabels(unittest.TestCase):
    """กฎเดียวกับ selected_label_is_ok เมื่อ expected == '' คือป้ายต้องไม่มี '(' เลย"""

    def test_branch_decoy_before_plain_name_is_skipped(self):
        cands = [f"CX2401010001-{PERSONAL_NAME} (สาขา00001)",
                 f"C1600-{PERSONAL_NAME}"]
        self.assertEqual(_select_personal(cands), 1)

    def test_only_bracketed_candidate_falls_through_to_add_new(self):
        # ไม่มีป้ายไม่มีวงเล็บเลย -> ต้องไป Add ลูกค้าใหม่ (helper คืน None)
        cands = [f"CX2401010001-{PERSONAL_NAME} (สาขา00001)",
                 f"C2301010003-{PERSONAL_NAME} (สำนักงานใหญ่)"]
        self.assertIsNone(_select_personal(cands))

    def test_plain_name_after_several_bracketed_entries_is_picked(self):
        # ลำดับผู้สมัครเดิม: ตัวไม่มีวงเล็บตัวแรกชนะ แม้จะอยู่ท้ายสุด
        cands = [f"CX2401010001-{PERSONAL_NAME} (สาขา00001)",
                 f"C2301010003-{PERSONAL_NAME} (สำนักงานใหญ่)",
                 f"C2999999999-{PERSONAL_NAME} (โรงแรมเคปภูดู)",
                 f"C1600-{PERSONAL_NAME}"]
        self.assertEqual(_select_personal(cands), 3)


# ---------------------------------------------------------------------------
# ชื่อ บมจ.: วงเล็บ (มหาชน) ต้องไม่ทำให้คีย์ชื่อหลักต่างกัน
# ---------------------------------------------------------------------------
PUBLIC_CO_ORDER_NAME = "บริษัท ปูนซิเมนต์ไทย จำกัด (มหาชน)"
PUBLIC_CO_HQ_LABEL = "C2606251124-บริษัท ปูนซิเมนต์ไทย จำกัด (มหาชน) (สำนักงานใหญ่)"
PUBLIC_CO_PLAIN_LABEL = "C2606251124-บริษัท ปูนซิเมนต์ไทย จำกัด (มหาชน)"


class TestPublicCompanyCoreKey(unittest.TestCase):
    def test_hq_label_and_order_name_share_one_key(self):
        key = customer_core_key(PUBLIC_CO_ORDER_NAME)
        self.assertEqual(key, "ปูนซิเมนต์ไทย")
        self.assertEqual(customer_core_key(PUBLIC_CO_HQ_LABEL), key)
        self.assertEqual(customer_core_key(PUBLIC_CO_PLAIN_LABEL), key)

    def test_hq_entry_for_public_company_is_recognised_and_picked(self):
        cands = ["C2999999999-บริษัท ปูนซิเมนต์ไทย จำกัด (มหาชน) (โรงแรมเคปภูดู)",
                 "CX2401010001-บริษัท ปูนซิเมนต์ไทย จำกัด (มหาชน) (สาขา00001)",
                 PUBLIC_CO_HQ_LABEL]
        # วงเล็บสุดท้ายต้องถูกอ่านเป็นสำนักงานใหญ่ ไม่ใช่วงเล็บ (มหาชน)
        self.assertTrue(is_hq_candidate(PUBLIC_CO_HQ_LABEL))
        self.assertTrue(is_hq_customer_match(PUBLIC_CO_HQ_LABEL, PUBLIC_CO_ORDER_NAME))
        self.assertEqual(_select(PUBLIC_CO_ORDER_NAME, cands), 2)

    def test_other_public_company_is_not_matched(self):
        self.assertFalse(is_hq_customer_match(
            "C1-บริษัท ปูนซิเมนต์นครหลวง จำกัด (มหาชน) (สำนักงานใหญ่)",
            PUBLIC_CO_ORDER_NAME))

    def test_normal_company_still_matches_only_itself(self):
        self.assertTrue(is_hq_customer_match("C1-บริษัท เกษมกิจ จำกัด (สำนักงานใหญ่)", DESIRE_HQ))
        self.assertFalse(is_hq_customer_match("C1-บริษัท เกษมกิจการค้า จำกัด (สำนักงานใหญ่)", DESIRE_HQ))
        self.assertFalse(is_hq_customer_match(PUBLIC_CO_HQ_LABEL, DESIRE_HQ))
