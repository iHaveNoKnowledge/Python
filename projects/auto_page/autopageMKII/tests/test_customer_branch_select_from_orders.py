# -*- coding: utf-8 -*-
"""เทสออฟไลน์: เลือกลูกค้าใน dropdown ของ SMCO จากออเดอร์ marketplace จริง

อ่านไฟล์ออเดอร์จริงแบบ read-only แล้วสร้าง dropdown ปลอมต่อ 1 เลขผู้เสียภาษี
= ตัวเลือกที่ถูก 1 ตัว + ตัวหลอก (เลขสาขาผิด, สลับ HQ/สาขา, วงเล็บชื่อโรงแรม,
ชื่อคล้ายที่ขึ้นต้นคำเดียวกัน, รายการขยะ Lost Data) แล้วเรียกเมธอดจริง
Bot_POS.select_cus_name_from_lis ผ่าน helper `_select` ของ
tests/test_customer_hq_select.py (fake driver ตัวเดียวกัน ไม่แตะ Chrome จริง)

ชื่อที่ใช้ค้นหา = ตัวสร้างชื่อจริงของบอท
    functions/customer_name.build_customer_name -> MyApp.tax_name_formatter
รหัสสาขา = MyApp.find_branch  (เรียกแบบ unbound เหมือน test_customer_hq_select.py)
รหัสสาขาที่ "ควรเป็น" = functions.customer_name.expected_branch_code
(สาขาย่อยที่รหัสว่าง = ลูกค้าบุคคล -> '' ไม่ใช่สำนักงานใหญ่ ทั้งที่ find_branch
คืน 'สำนักงานใหญ่' เป็น fallback)

ไม่มีข้อมูลลูกค้าจริงเขียนลง repo: ทุกชื่อถูกอ่านจากไฟล์ตอนรันเท่านั้น

รัน: PYTHONUTF8=1 python -m unittest projects/auto_page/autopageMKII/tests/test_customer_branch_select_from_orders.py
ข้ามทั้งโมดูลถ้าไม่มีไฟล์ออเดอร์ (ตั้ง path เองได้ด้วย env AUTOPAGE_ORDER_FILE)
"""
import os
import re
import sys
import types
import unittest
from collections import Counter
from typing import NamedTuple

# ปิด NLI reranker (openjev) ให้เทสเป็นออฟไลน์ล้วน ต้องตั้งก่อน import โมดูลแอป
os.environ.setdefault("OPENJEV_ENABLED", "0")

PROJECT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
for _p in (PROJECT_DIR, TESTS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pandas as pd  # noqa: E402

import test_customer_hq_select as hq  # noqa: E402  (ใช้ _select + fake driver เดิม)
from functions.customer_name import (  # noqa: E402
    build_customer_name,
    expected_branch_code,
)

MyApp = hq._mod.MyApp

DEFAULT_ORDER_FILE = r"C:\Users\Satawad_Ta\Downloads\Order.toship.20261202_20261209.xlsx"
ORDER_FILE = os.environ.get("AUTOPAGE_ORDER_FILE", DEFAULT_ORDER_FILE)

COL_ORDER = "หมายเลขคำสั่งซื้อ"
COL_WANT_TAX = "ผู้ซื้อร้องขอใบกำกับภาษี"
COL_TAX_TYPE = "ประเภทใบกำกับภาษี"
COL_BRANCH_TYPE = "ประเภทสาขา"
COL_BRANCH_CODE = "รหัสประจำสาขา"
COL_TAX_NUM = "หมายเลขประจำตัวผู้เสียภาษี"
COL_NAME = "ชื่อ"

HQ_TYPE = "สำนักงานใหญ่"
SUB_TYPE = "สาขาย่อย"

# โปรไฟล์ไฟล์ที่ตรวจไว้แล้ว (กันอ่านไฟล์ผิดตัว)
EXPECTED_PROFILE = dict(rows=999, yes_rows=252, yes_orders=203, tax_ids=182,
                        company_hq=189, personal_sub=60, company_sub_with_code=3)

CUS_RESULT_XPATH = "//ul[@id='select2-memberSearch-results']/li[%d]"
GOOD_CUS_CODE = "C2606251124"
WRONG_BRANCHES = ("00001", "00002", "00009")
HOTEL_LABEL = "(โรงแรมเคปภูดู)"

# ตัวหลอกที่ไม่เกี่ยวกับออเดอร์เลย (รายการขยะที่เจอจริงใน SMCO)
JUNK_ENTRIES = ("Z15-Z15 (Lost Data)", "Z9-Z9 (Lost Data)")


class Case(NamedTuple):
    order: str
    tax: str
    kind: str              # HQ / PERSONAL / BRANCH
    desire: str            # ชื่อที่บอทสร้างและใช้ค้นหา
    core: str              # ชื่อเดียวกันแต่ตัดวงเล็บสาขา/สนญ. ท้ายออก
    code: str              # รหัสประจำสาขาในไฟล์ ('' = ว่าง)
    effective: str         # find_branch(code)
    expected_branch: str   # expected_branch_code(...)
    branch_type: str


class Result(NamedTuple):
    case: Case
    candidates: list
    good_index: int
    picked_index: object   # int หรือ None (None = ไปเส้นทาง Add ใหม่)


CASES = []
RESULTS = []


def _single_line(text):
    """label ใน dropdown ของ SMCO เป็นบรรทัดเดียว (เบราว์เซอร์ยุบ whitespace ให้)"""
    return re.sub(r"\s+", " ", str(text)).strip()


def _bot_customer_name(raw_billing_name):
    """ชื่อลูกค้าที่บอทใช้จริง (translate_fn = identity เพื่อให้เทสออฟไลน์)"""
    built = build_customer_name("SHOPEE", {COL_NAME: str(raw_billing_name)},
                                "", "", lambda t: t)
    return MyApp.tax_name_formatter(types.SimpleNamespace(), built)


def _bot_find_branch(code):
    return MyApp.find_branch(types.SimpleNamespace(), code)


_TRAIL_BRANCH_PAREN = re.compile(r"\s*\(\s*(?:ส[ำํ]นักงานใหญ่|สาขา[^)]*)\s*\)\s*$")


def _core_name(name):
    """ชื่อที่ยังไม่ต่อวงเล็บสาขา เช่น '... จำกัด (สำนักงานใหญ่)' -> '... จำกัด'"""
    return _TRAIL_BRANCH_PAREN.sub("", name).strip()


def load_cases(path):
    """1 เคสต่อ 1 เลขผู้เสียภาษี โดยเอาแถว Yes แถวแรกของเลขนั้น"""
    frame = pd.read_excel(path, dtype=str)
    yes = frame[frame[COL_WANT_TAX].fillna("").str.strip() == "Yes"]
    cases, seen = [], set()
    for _, row in yes.iterrows():
        tax = str(row[COL_TAX_NUM] or "").strip()
        name = _bot_customer_name(row[COL_NAME])
        if not tax or tax in seen or not name:
            continue
        seen.add(tax)
        code = "" if pd.isna(row[COL_BRANCH_CODE]) else str(row[COL_BRANCH_CODE]).strip()
        branch_type = str(row[COL_BRANCH_TYPE] or "").strip()
        effective = _bot_find_branch(code)
        if branch_type == HQ_TYPE:
            kind = "HQ"
        else:
            kind = "BRANCH" if code else "PERSONAL"   # สาขาย่อยที่รหัสว่าง = บุคคล
        cases.append(Case(
            order=str(row[COL_ORDER]), tax=tax, kind=kind, desire=name,
            core=_core_name(name), code=code, effective=effective,
            expected_branch=expected_branch_code(branch_type, effective, code or None),
            branch_type=branch_type))
    return cases


def correct_entry(case):
    """ตัวเลือกที่ถูกในรูปแบบ label ของ SMCO"""
    core = _single_line(case.core)
    if case.kind == "HQ":
        return f"{GOOD_CUS_CODE}-{core} ({HQ_TYPE})"
    if case.kind == "BRANCH":
        return f"{GOOD_CUS_CODE}-{core} (สาขา{case.code})"
    return f"{GOOD_CUS_CODE}-{core}"          # บุคคล: ไม่มีวงเล็บ


def decoy_entries(case):
    """ตัวหลอกที่ต้องไม่ถูกเลือก (ชื่อหลักเดียวกันแต่สาขา/วงเล็บผิด + ชื่อคล้าย + ขยะ)"""
    core = _single_line(case.core)
    wrong = [c for c in WRONG_BRANCHES if c != case.code][:2]
    first_word = core.split()[0] if " " in core else core[:4]
    swapped = (f"C2301010003-{core} สาขาที่ 00003" if case.kind == "HQ"
               else f"C2301010003-{core} ({HQ_TYPE})")
    return [
        f"CX2401010001-{core} (สาขา{wrong[0]})",
        f"cx2401010002-{core} (สาขา{wrong[1]})",
        swapped,
        f"C2999999999-{core} {HOTEL_LABEL}",
        f"Z2208080808-{first_word} พาณิชย์ จำกัด ({HQ_TYPE})",
        JUNK_ENTRIES[0],
        JUNK_ENTRIES[1],
    ]


def simulate(case, seq):
    """เรียกเมธอดจริง: สลับตำแหน่งตัวเลือกที่ถูกทุกเคส (ทั้งก่อนและหลังตัวหลอก)"""
    decoys = decoy_entries(case)
    good_index = seq % (len(decoys) + 1)
    candidates = decoys[:good_index] + [correct_entry(case)] + decoys[good_index:]
    picked = hq._select(
        case.desire, candidates,
        branch_code=case.effective,
        branch_type=HQ_TYPE if case.kind == "HQ" else SUB_TYPE,
        df_branch_code=case.code if case.kind == "BRANCH" else None)
    return Result(case=case, candidates=candidates, good_index=good_index,
                  picked_index=picked)


def setUpModule():
    if not os.path.exists(ORDER_FILE):
        raise unittest.SkipTest(f"ไม่พบไฟล์ออเดอร์: {ORDER_FILE}")
    CASES.extend(load_cases(ORDER_FILE))
    RESULTS.extend(simulate(case, i) for i, case in enumerate(CASES))


def _label(result, index):
    return None if index is None else result.candidates[index]


def _msg(result, picked):
    case = result.case
    return (f"order {case.order} [{case.kind}] สาขา={case.expected_branch or 'บุคคล'} "
            f"\n  ชื่อที่ค้นหา: {case.desire!r}"
            f"\n  ควรคลิก idx={result.good_index} "
            f"xpath={CUS_RESULT_XPATH % (result.good_index + 1)}"
            f"\n  ควรได้: {result.candidates[result.good_index]!r}"
            f"\n  ได้: idx={picked} -> {_label(result, picked)!r}")


class TestOrderFileProfile(unittest.TestCase):
    """กันไฟล์ผิดตัว: ถ้าตัวเลขไม่ตรงโปรไฟล์ที่ตรวจไว้ เทสอื่นก็ไม่มีความหมาย"""

    def test_profile_matches_verified_counts(self):
        if "AUTOPAGE_ORDER_FILE" in os.environ:
            self.skipTest("ใช้ไฟล์อื่นผ่าน AUTOPAGE_ORDER_FILE จึงไม่เทียบโปรไฟล์")
        frame = pd.read_excel(ORDER_FILE, dtype=str)
        yes = frame[frame[COL_WANT_TAX].fillna("").str.strip() == "Yes"]
        code_blank = yes[COL_BRANCH_CODE].fillna("").str.strip() == ""
        got = dict(
            rows=len(frame),
            yes_rows=len(yes),
            yes_orders=yes[COL_ORDER].nunique(),
            tax_ids=yes[COL_TAX_NUM].nunique(),
            company_hq=len(yes[(yes[COL_TAX_TYPE] == "Company")
                               & (yes[COL_BRANCH_TYPE] == HQ_TYPE)]),
            personal_sub=len(yes[(yes[COL_TAX_TYPE] == "Personal")
                                 & (yes[COL_BRANCH_TYPE] == SUB_TYPE)]),
            company_sub_with_code=len(yes[(yes[COL_TAX_TYPE] == "Company")
                                          & (yes[COL_BRANCH_TYPE] == SUB_TYPE)
                                          & ~code_blank]),
        )
        self.assertEqual(got, EXPECTED_PROFILE)

    def test_every_kind_is_covered(self):
        kinds = Counter(c.kind for c in CASES)
        print(f"\n[เคสที่เทส] เลขผู้เสียภาษีทั้งหมด {len(CASES)} -> {dict(kinds)}")
        for kind in ("HQ", "PERSONAL", "BRANCH"):
            self.assertGreater(kinds[kind], 0, f"ไม่มีเคสชนิด {kind}")


class TestSelectFromRealOrders(unittest.TestCase):

    def test_correct_entry_is_clicked_for_every_tax_id(self):
        """คลิกตรง index ของตัวเลือกที่ถูก (ค่าที่คืนมาคือ index ที่ถอดจาก
        xpath //ul[@id='select2-memberSearch-results']/li[index+1] เท่านั้น
        ถ้าคลิก locator อื่น helper จะคืน None)"""
        passed = Counter()
        for result in RESULTS:
            case = result.case
            with self.subTest(order=case.order, kind=case.kind, tax=case.tax):
                self.assertEqual(result.picked_index, result.good_index,
                                 "เลือกผิดช่อง\n" + _msg(result, result.picked_index))
                passed[case.kind] += 1
        print(f"[ผ่าน/ทั้งหมด ต่อชนิด] "
              f"{ {k: f'{passed[k]}/{sum(1 for c in CASES if c.kind == k)}' for k in ('HQ', 'PERSONAL', 'BRANCH')} }")

    def test_personal_row_never_picks_a_bracketed_entry(self):
        """ใบกำกับบุคคล: ตัวเลือกที่ถูกไม่มีวงเล็บ ตัวที่มีวงเล็บ (สาขา/สนญ./โรงแรม)
        ต้องไม่ถูกเลือก (กฎเดียวกับ selected_label_is_ok เมื่อ expected == '')"""
        checked = 0
        for result in RESULTS:
            if result.case.kind != "PERSONAL":
                continue
            with self.subTest(order=result.case.order, tax=result.case.tax):
                picked = _label(result, result.picked_index)
                self.assertNotIn("(", picked or "",
                                 "เลือกรายการที่มีวงเล็บให้ใบกำกับบุคคล\n"
                                 + _msg(result, result.picked_index))
                checked += 1
        print(f"[บุคคล] ไม่เลือกรายการมีวงเล็บ ผ่าน {checked} เคส")

    def test_no_row_picks_a_decoy(self):
        """ไม่มีแถวไหนเลือกตัวหลอก (ไปเส้นทาง Add ใหม่ = None ไม่นับว่าเลือกตัวหลอก)"""
        decoyed = []
        for result in RESULTS:
            picked = _label(result, result.picked_index)
            if picked is not None and picked != result.candidates[result.good_index]:
                decoyed.append(_msg(result, result.picked_index))
        self.assertEqual(decoyed, [], "เลือกตัวหลอก:\n" + "\n".join(decoyed))


if __name__ == "__main__":
    unittest.main()
