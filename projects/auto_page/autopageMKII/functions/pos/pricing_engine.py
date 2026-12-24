"""
Module: functions.pos.pricing_engine
Contains:
  - OrderFinancials: Single Source of Truth (SSOT) for order-level and item-level financial calculations.
  - POSPricingReconciler: Handles price mismatch detection, campaign coupon (CP) matching from Excel,
    overcharge (OC) / discount (DC) adjustments on the SMCO POS cart, and 2-step verification.
"""

from __future__ import annotations

import datetime
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Union

import openpyxl
import pandas as pd
from dateutil import parser
from loguru import logger
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC


def parse_smart_date(val: Any) -> Optional[datetime.date]:
    """
    แปลงค่าวันที่หลากหลายรูปแบบให้กลายเป็น datetime.date มาตรฐานเดียวกัน
    รองรับ:
    - datetime.date, datetime.datetime, pd.Timestamp
    - รูปแบบ ISO (ปี 4 หลักขึ้นหน้า): '2026-09-01', '2026/09/01', '2026-09-01 0:00:00'
    - รูปแบบไทย/สากล (ปี 4 หลักลงท้าย): '7/9/2026', '07/09/2026', '7-9-2026', '30/09/2026'
    - ปี พ.ศ. (พุทธศักราช): '7/9/2569', '2569-09-07' -> แปลงเป็น ค.ศ. (ลบ 543)
    - ค่าว่าง / NaN / NaT -> คืนค่า None
    """
    if val is None or pd.isna(val):
        return None
    if isinstance(val, (datetime.date, datetime.datetime, pd.Timestamp)):
        return val.date() if hasattr(val, 'date') else val
    s = str(val).strip()
    if not s or s.lower() in ['nan', 'nat', 'none', '-']:
        return None
    try:
        match_be = re.search(r'\b(25\d{2})\b', s)
        if match_be:
            be_year = int(match_be.group(1))
            ce_year = be_year - 543
            s = s[:match_be.start(1)] + str(ce_year) + s[match_be.end(1):]
        if re.match(r'^\d{4}[-/.]', s):
            dt = parser.parse(s, yearfirst=True, dayfirst=False)
            return dt.date()
        dt = parser.parse(s, dayfirst=True)
        return dt.date()
    except Exception:
        try:
            p_dt = pd.to_datetime(s, format='mixed', dayfirst=True, errors='coerce')
            if pd.notna(p_dt):
                return p_dt.date()
        except Exception:
            pass
        return None


def parse_smart_datetime(val: Any) -> Optional[Union[datetime.datetime, datetime.date]]:
    """
    แปลงค่าวันที่และเวลาหลากหลายรูปแบบให้กลายเป็น datetime.datetime หรือ datetime.date
    หากมีเวลาระบุชัดเจนหรือเวลาไม่เท่ากับ 00:00:00 จะคืนค่า datetime.datetime
    หากเป็นวันที่ล้วน (ไม่มีเวลาระบุ) จะคืนค่า datetime.date
    """
    if val is None or pd.isna(val):
        return None
    if isinstance(val, (datetime.datetime, pd.Timestamp)):
        if val.hour != 0 or val.minute != 0 or val.second != 0:
            return val.to_pydatetime() if hasattr(val, 'to_pydatetime') else val
        return val.date() if hasattr(val, 'date') else val
    if isinstance(val, datetime.date):
        return val
    s = str(val).strip()
    if not s or s.lower() in ['nan', 'nat', 'none', '-']:
        return None
    try:
        match_be = re.search(r'\b(25\d{2})\b', s)
        if match_be:
            be_year = int(match_be.group(1))
            ce_year = be_year - 543
            s = s[:match_be.start(1)] + str(ce_year) + s[match_be.end(1):]
        
        has_time = bool(re.search(r'\d{1,2}:\d{2}', s))
        if re.match(r'^\d{4}[-/.]', s):
            dt = parser.parse(s, yearfirst=True, dayfirst=False)
        else:
            dt = parser.parse(s, dayfirst=True)
            
        if has_time or (dt.hour != 0 or dt.minute != 0 or dt.second != 0):
            return dt
        return dt.date()
    except Exception:
        try:
            p_dt = pd.to_datetime(s, format='mixed', dayfirst=True, errors='coerce')
            if pd.notna(p_dt):
                if p_dt.hour != 0 or p_dt.minute != 0 or p_dt.second != 0:
                    return p_dt.to_pydatetime() if hasattr(p_dt, 'to_pydatetime') else p_dt
                return p_dt.date() if hasattr(p_dt, 'date') else p_dt
        except Exception:
            pass
    return None



def format_smart_datetime_str(dt: Any) -> str:
    """แปลง datetime/date เป็น string เช่น '17/09/2026 00:00:01' หรือ '17/09/2026'"""
    if not dt:
        return ""
    if isinstance(dt, (datetime.datetime, pd.Timestamp)):
        if dt.hour != 0 or dt.minute != 0 or dt.second != 0:
            return dt.strftime("%d/%m/%Y %H:%M:%S")
        else:
            return dt.strftime("%d/%m/%Y")
    elif isinstance(dt, datetime.date):
        return dt.strftime("%d/%m/%Y")
    elif isinstance(dt, str):
        parsed = parse_smart_datetime(dt)
        if parsed:
            return format_smart_datetime_str(parsed)
        return dt
    return str(dt)


def to_comparable_datetime(val: Any) -> Optional[datetime.datetime]:
    """แปลงค่า date หรือ datetime ให้เป็น datetime.datetime ที่เปรียบเทียบขนาดกันได้ปลอดภัย 100%"""
    if val is None:
        return None
    if isinstance(val, datetime.datetime):
        return val
    if isinstance(val, datetime.date):
        return datetime.datetime.combine(val, datetime.time.min)
    p = parse_smart_datetime(val)
    if isinstance(p, datetime.datetime):
        return p
    if isinstance(p, datetime.date):
        return datetime.datetime.combine(p, datetime.time.min)
    return None


def swap_day_month(d: Any) -> Optional[datetime.date]:
    """สลับวันและเดือนหากเลขวันและเดือนไม่เกิน 12 และไม่เท่ากัน (แก้ปัญหา US Locale MM/DD)"""
    if d is None:
        return None
    try:
        dt = parse_smart_date(d)
        if dt and 1 <= dt.day <= 12 and 1 <= dt.month <= 12 and dt.day != dt.month:
            return datetime.date(dt.year, dt.day, dt.month)
    except Exception:
        pass
    return None


def correct_cp_date_range(start_val: Any, end_val: Any) -> tuple[Optional[datetime.date], Optional[datetime.date]]:
    """
    ตรวจสอบและ Auto-Correct ช่วงวันโปรโมชัน CP
    หากพบว่า start_date > end_date (เกิดจากการที่ Google Sheets หรือ GAS สลับ Day/Month)
    ระบบจะทำการ Auto-Swap วันกับเดือนให้สอดคล้องกับความเป็นจริงอัตโนมัติ
    """
    start_date = parse_smart_date(start_val)
    end_date = parse_smart_date(end_val)

    if start_date and end_date and start_date > end_date:
        end_swapped = swap_day_month(end_date)
        start_swapped = swap_day_month(start_date)

        if end_swapped and start_date <= end_swapped:
            end_date = end_swapped
        elif start_swapped and start_swapped <= end_date:
            start_date = start_swapped
        elif start_swapped and end_swapped and start_swapped <= end_swapped:
            start_date = start_swapped
            end_date = end_swapped

    return start_date, end_date


def extract_coupon_date_range(text: str) -> tuple[Optional[Union[datetime.datetime, datetime.date]], Optional[Union[datetime.datetime, datetime.date]]]:
    """
    ดึงวันเริ่มและวันสิ้นสุดของคูปองจากข้อความ เช่น
    - '(01/09/2026 - 30/09/2026)', '01/09/26 - 30/09/26'
    - 'period 1-31 oct 2026', '10-30 Sep 2026', '1-31 ต.ค. 2026'
    คืนค่า (start_date, end_date)
    """
    if not text:
        return None, None
    s_text = str(text).strip()

    # 1. รูปแบบตัวเลขมาตรฐาน เช่น 01/09/2026 - 30/09/2026
    m = re.search(
        r'\(?\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}(?:\s+\d{1,2}:\d{2}(?::\d{2})?(?:\s*[AaPp][Mm])?)?)\s*(?:-|to|ถึง|~)\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}(?:\s+\d{1,2}:\d{2}(?::\d{2})?(?:\s*[AaPp][Mm])?)?)\s*\)?',
        s_text,
        re.IGNORECASE
    )
    if m:
        s_date = parse_smart_datetime(m.group(1)) or parse_smart_date(m.group(1))
        e_date = parse_smart_datetime(m.group(2)) or parse_smart_date(m.group(2))
        return s_date, e_date

    # 2. รูปแบบชื่อเดือนภาษาอังกฤษหรือไทย เช่น 'period 1-31 oct 2026', '08-15 Sep 2026', '1-31 ต.ค. 2569'
    month_name_map = {
        'jan': 1, 'january': 1, 'ม.ค.': 1, 'มกราคม': 1,
        'feb': 2, 'february': 2, 'ก.พ.': 2, 'กุมภาพันธ์': 2,
        'mar': 3, 'march': 3, 'มี.ค.': 3, 'มีนาคม': 3,
        'apr': 4, 'april': 4, 'เม.ย.': 4, 'เมษายน': 4,
        'may': 5, 'พ.ค.': 5, 'พฤษภาคม': 5,
        'jun': 6, 'june': 6, 'มิ.ย.': 6, 'มิถุนายน': 6,
        'jul': 7, 'july': 7, 'ก.ค.': 7, 'กรกฎาคม': 7,
        'aug': 8, 'august': 8, 'ส.ค.': 8, 'สิงหาคม': 8,
        'sep': 9, 'september': 9, 'ก.ย.': 9, 'กันยายน': 9,
        'oct': 10, 'october': 10, 'ต.ค.': 10, 'ตุลาคม': 10,
        'nov': 11, 'november': 11, 'พ.ย.': 11, 'พฤศจิกายน': 11,
        'dec': 12, 'december': 12, 'ธ.ค.': 12, 'ธันวาคม': 12,
    }

    # 2.1 ช่วงวันในเดือนเดียวกัน เช่น '1-31 oct 2026', '08-15 sep 26'
    m_single_month = re.search(
        r'(?:period\s+|ช่วง\s*)?(\d{1,2})\s*(?:-|to|ถึง|~)\s*(\d{1,2})\s+([A-Za-zก-๙\.]+)\s+(\d{2,4})',
        s_text,
        re.IGNORECASE
    )
    if m_single_month:
        try:
            d1 = int(m_single_month.group(1))
            d2 = int(m_single_month.group(2))
            m_key = m_single_month.group(3).lower().strip()
            mo = month_name_map.get(m_key)
            yr = int(m_single_month.group(4))
            if yr < 100:
                yr += 2000
            elif yr > 2500:
                yr -= 543
            if mo and 1 <= d1 <= 31 and 1 <= d2 <= 31:
                return datetime.date(yr, mo, d1), datetime.date(yr, mo, d2)
        except Exception:
            pass

    # 2.2 ช่วงวันข้ามเดือน เช่น '15 sep - 15 oct 2026'
    m_cross_month = re.search(
        r'(?:period\s+|ช่วง\s*)?(\d{1,2})\s+([A-Za-zก-๙\.]+)\s*(?:-|to|ถึง|~)\s*(\d{1,2})\s+([A-Za-zก-๙\.]+)\s+(\d{2,4})',
        s_text,
        re.IGNORECASE
    )
    if m_cross_month:
        try:
            d1 = int(m_cross_month.group(1))
            m_key1 = m_cross_month.group(2).lower().strip()
            mo1 = month_name_map.get(m_key1)
            d2 = int(m_cross_month.group(3))
            m_key2 = m_cross_month.group(4).lower().strip()
            mo2 = month_name_map.get(m_key2)
            yr = int(m_cross_month.group(5))
            if yr < 100:
                yr += 2000
            elif yr > 2500:
                yr -= 543
            if mo1 and mo2 and 1 <= d1 <= 31 and 1 <= d2 <= 31:
                return datetime.date(yr, mo1, d1), datetime.date(yr, mo2, d2)
        except Exception:
            pass

    return None, None


def extract_target_price_from_text(text: str) -> Optional[float]:
    """
    ดึงราคาเป้าหมายของสินค้า/เซ็ตสินค้าจาก Remark หรือ Description ของคูปอง
    เช่น 'Shp/TT เดือน ก.ย. ราคาเซ็ทละ 1449', 'Dynamic ก.ย. Shp ราคา 9673', 'ราคาชุดละ 1,449.-', 'ราคาคู่ละ 1017'
    """
    if not text:
        return None
    m = re.search(
        r'(?:ราคา(?:\s*(?:ขาย|เป้าหมาย|เซ็ทละ|เซ็ตละ|ชุดละ|แพ็คละ|แพคละ|คู่ละ|ชิ้นละ|กล่องละ|ขวดละ|ตลับละ|เหลือ|พิเศษ|โปร|net|สุทธิ|เซ็ท|เซ็ต|ชุด|คู่|แพ็ค|แพค))?|เซ็ทละ|เซ็ตละ|ชุดละ|แพ็คละ|แพคละ|คู่ละ|เป้าหมาย|จบที่)\s*[:=]?\s*([\d,]+(?:\.\d+)?)\s*(?:\.-|บาท)?',
        str(text),
        re.IGNORECASE
    )
    if m:
        try:
            val = float(m.group(1).replace(',', ''))
            if val > 0:
                return val
        except Exception:
            pass
    return None


_BOT_AUTO_SUGGEST_NOTE_RE = re.compile(
    r'(?:,\s*)?ยิงต่ำกว่า\s*[\d,]+(?:\.\d+)?\s*แล้ว\s*(?:OC|DC)\s*ทันที\s*\(auto-suggest\)',
    re.IGNORECASE
)


def strip_bot_auto_suggest_note(text: Any) -> str:
    """ตัดโน้ตอัตโนมัติของบอท (เช่น 'ยิงต่ำกว่า 19.00 แล้ว OC ทันที (auto-suggest)') ออกจาก remark
    เพื่อไม่ให้โน้ตของ SKU เดียวถูกใช้เป็น remark ของคูปองแล้ว propagation ไปยังแถวอื่นที่ใช้คูปองเดียวกัน"""
    t = str(text or "")
    if "(auto-suggest)" not in t:
        return t
    t = _BOT_AUTO_SUGGEST_NOTE_RE.sub("", t)
    t = re.sub(r'\s*,\s*,\s*', ', ', t)
    t = re.sub(r'^\s*,\s*', '', t)
    t = re.sub(r'\s*,\s*$', '', t)
    return t.strip().strip(',').strip()


def get_coupon_start_and_end_dates(c: dict) -> tuple[Optional[Union[datetime.datetime, datetime.date]], Optional[Union[datetime.datetime, datetime.date]]]:
    """
    ดึง start_date และ end_date ของคูปอง พร้อมรักษาเวลา (Time) ถ้ามี
    หากไม่มีค่าที่สแกนมา ให้ลอง parse จาก desc หรือรหัสคูปอง (fallback)
    """
    s_raw = c.get("start_date") or c.get("startDate") or c.get("usage_start_date") or c.get("suggested_usage_start_date")
    e_raw = c.get("end_date") or c.get("endDate") or c.get("usage_end_date") or c.get("suggested_usage_end_date")

    if isinstance(s_raw, (datetime.datetime, datetime.date)):
        s_date = s_raw
    else:
        s_date = parse_smart_datetime(s_raw) or parse_smart_date(s_raw) if s_raw else None

    if isinstance(e_raw, (datetime.datetime, datetime.date)):
        e_date = e_raw
    else:
        e_date = parse_smart_datetime(e_raw) or parse_smart_date(e_raw) if e_raw else None

    if s_date and e_date:
        return s_date, e_date

    desc = c.get("desc", "") or c.get("couponDesc", "") or c.get("remark", "") or c.get("couponDetailRemark", "")
    if desc:
        s_dt, e_dt = extract_coupon_date_range(desc)
        if s_dt and not s_date:
            s_date = s_dt
        if e_dt and not e_date:
            e_date = e_dt

    # Fallback สุดท้าย (last resort เท่านั้น — ใช้เฉพาะเมื่อไม่มีวันที่จริงจาก
    # response และไม่มีใน desc เลย): เดาวันเริ่มจากรหัสคูปอง SMCO เช่น
    # CP2609100001 -> 2026-09-10 (รหัสคือวันสร้างคูปอง ใช้จัดลำดับความใหม่ได้
    # แต่ไม่ใช่ usage_start_date ที่แม่นยำ — ถ้ามีวันที่จริงจาก response ห้ามมาถึงตรงนี้)
    if not s_date:
        code = str(c.get("code", "") or c.get("couponCode", ""))
        m = re.search(r'\b(?:CP|DC)(\d{2})(\d{2})(\d{2})\d{4}\b', code, re.IGNORECASE)
        if m:
            try:
                y = 2000 + int(m.group(1))
                m_val = int(m.group(2))
                d_val = int(m.group(3))
                s_date = datetime.date(y, m_val, d_val)
            except Exception:
                pass

    return s_date, e_date

def is_coupon_valid_for_order(c_dict: dict, order_date: Any = None) -> bool:
    """
    ตรวจสอบว่าคูปองไม่หมดอายุ และครอบคลุมวันที่สั่งซื้อหรือไม่ (start_date <= order_date <= end_date)
    รองรับทั้งการตรวจสอบช่วงวันจาก desc/remark ที่ระบุแคมเปญเจาะจง (เช่น 'Flash Sale วันที่ 9-12 Oct 26')
    และช่วงวันจากฟิลด์ start_date/end_date โดยตรง
    """
    if c_dict.get("is_expired"):
        return False
    parsed_order_date = parse_smart_date(order_date) if order_date else None
    if parsed_order_date is None:
        return True

    # 1. ตรวจสอบช่วงวันจาก desc หรือ remark ถ้ามีระบุไว้อย่างชัดเจนในข้อความแคมเปญ
    desc_text = f"{c_dict.get('desc', '')} {c_dict.get('remark', '')} {c_dict.get('couponDesc', '')} {c_dict.get('couponDetailRemark', '')}".strip()
    if desc_text:
        s_desc, e_desc = extract_coupon_date_range(desc_text)
        if s_desc and parsed_order_date < s_desc:
            return False
        if e_desc and parsed_order_date > e_desc:
            return False

    # 2. ตรวจสอบช่วงวันจากฟิลด์ start_date และ end_date
    s = c_dict.get("start_date") or c_dict.get("startDate") or c_dict.get("usage_start_date") or c_dict.get("suggested_usage_start_date")
    e = c_dict.get("end_date") or c_dict.get("endDate") or c_dict.get("usage_end_date") or c_dict.get("suggested_usage_end_date")
    if not s and not e and desc_text:
        s, e = extract_coupon_date_range(desc_text)

    s_cmp = parse_smart_date(s)
    e_cmp = parse_smart_date(e)
    if s_cmp and parsed_order_date < s_cmp:
        return False
    if e_cmp and parsed_order_date > e_cmp:
        return False
    return True




def format_cp_excel(file_path: str) -> bool:
    """
    จัดรูปแบบไฟล์ Excel cp_data:
    - freeze row 1 (freeze_panes = "A2")
    - ใส่ auto filter ครอบคลุมทุกคอลัมน์ของข้อมูล
    - ขยาย column 1 (คอลัมน์ A / SKU) ให้มี width 32.0 (~2.5 นิ้ว / ~240 pixels)
    """
    if not file_path or not os.path.exists(file_path):
        return False
    if not str(file_path).lower().endswith(('.xlsx', '.xlsm')):
        return False
    try:
        is_xlsm = str(file_path).lower().endswith('.xlsm')
        wb = openpyxl.load_workbook(file_path, keep_vba=is_xlsm)
        modified = False
        for ws in wb.worksheets:
            if ws.max_row > 0 and ws.max_column > 0:
                # 1. Freeze row 1
                if ws.freeze_panes != "A2":
                    ws.freeze_panes = "A2"
                    modified = True
                # 2. Auto filter
                col_max_letter = openpyxl.utils.get_column_letter(ws.max_column)
                target_filter_ref = f"A1:{col_max_letter}{ws.max_row}"
                if ws.auto_filter.ref != target_filter_ref:
                    ws.auto_filter.ref = target_filter_ref
                    modified = True
                # 3. ขยาย column 1 (A) กว้าง 32.0 (~2.5 นิ้ว)
                col_letter = openpyxl.utils.get_column_letter(1)
                if ws.column_dimensions[col_letter].width != 32.0:
                    ws.column_dimensions[col_letter].width = 32.0
                    modified = True
        if modified:
            wb.save(file_path)
        wb.close()
        return True
    except Exception as e:
        logger.warning(f"[format_cp_excel] Warning formatting {file_path}: {e}")
        return False


def is_valid_adjustment(amount_str: Any) -> bool:
    """ตรวจสอบว่าค่าการปรับราคา (OC/DC) มีตัวเลขที่ถูกต้องและมากกว่า 0 หรือไม่"""
    if not amount_str or str(amount_str).strip() == "" or str(amount_str).strip().upper() == "NONE":
        return False
    if str(amount_str).strip().lower() == "auto":
        return False
    tokens = str(amount_str).split()
    for token in tokens:
        clean = token.replace('-', '').replace('+', '').split('.')[0].strip()
        if clean.isdigit() and int(clean) > 0:
            return True
    return False


def is_auto_adjustment(amount_str: Any) -> bool:
    """ตรวจสอบว่าเป็นคำสั่งคำนวณส่วนต่างอัตโนมัติ (auto) หรือไม่ (เช็คแบบ case-insensitive)"""
    if amount_str is None:
        return False
    return str(amount_str).strip().lower() == "auto"


def has_oc_dc_adjustment(oc_amount: Any, dc_amount: Any) -> bool:
    """แถวมียอด OC หรือ DC ที่ต้องปรับราคาจริง (ตัวเลข หรือ auto) หรือไม่
    ใช้ตัดสินว่าแถว bypass (cp_name = NONE ฯลฯ) ยังต้องปรับราคาด้วย OC/DC ของแถวนั้นหรือไม่"""
    return any(is_valid_adjustment(v) or is_auto_adjustment(v) for v in (oc_amount, dc_amount))


# cp_name ที่หมายถึง "ไม่แตะคูปองบน SMCO" (NONE ฯลฯ) ยังปรับ DC/OC ของแถวได้ถ้ามียอด
BYPASS_CP_MARKERS = ["NONE", "BYPASS", "NO_CP", "NO CP", "PASSTHROUGH"]
# cp_name = "no" (ตรงตัว ไม่สนตัวพิมพ์) หมายถึง "เอาคูปอง/Auto Top-up ออกทั้งหมดบน SMCO" แล้วไม่ปรับ DC/OC ของแถว
CLEAR_ALL_CP_MARKER = "NO"
# token สมมติที่ไม่ตรงกับคูปองใดเลย -> cp_sonic_blow_process จะปลดคูปองที่เลือกอยู่ทั้งหมดและกด OK
CLEAR_ALL_SENTINEL = "__CLEAR_ALL__"


def is_clear_all_cp(cp_name: Any) -> bool:
    """cp_name ตรงกับค่า 'no' (ไม่สนตัวพิมพ์/ช่องว่างหน้าหลัง) หรือไม่ (ไม่รวม NO_CP / NO CP)"""
    return str(cp_name or "").strip().upper() == CLEAR_ALL_CP_MARKER


def is_seller_voucher_desc(desc: Any) -> bool:
    """ตรวจสอบว่าคำอธิบายคูปองมีข้อความบ่งชี้ว่าเป็น Seller Voucher หรือไม่ (รองรับทั้งไทยและอังกฤษ ยืดหยุ่นต่อช่องว่างและตัวพิมพ์)"""
    if not desc or pd.isna(desc):
        return False
    normalized = re.sub(r'[\s_]+', '', str(desc)).lower()
    keywords = [
        "sellervoucher",
        "couponvoucher",
        "ส่วนลดผู้ขาย",
        "คูปองร้านค้า",
        "ส่วนลดร้านค้า",
        "shopvoucher",
        "storevoucher",
    ]
    return any(k in normalized for k in keywords)


def is_topup_coupon_desc(desc: Any) -> bool:
    """ตรวจสอบว่าคำอธิบายหรือ Remark ของคูปองบ่งชี้ว่าเป็น Auto Top-up หรือไม่"""
    if not desc or pd.isna(desc):
        return False
    normalized = str(desc).lower()
    return bool(re.search(r'\btop\s*-?\s*up\b', normalized))


def canonical_cp_pattern(val: Any) -> str:
    """Normalize coupon pattern order-insensitively ('A B' == 'B A') for dedup/compare.

    Display values keep original order; this is for comparison keys only.
    """
    if val is None:
        return ""
    try:
        if pd.isna(val):
            return ""
    except Exception:
        pass
    s = str(val).strip()
    if not s or s.lower() in ("-", "nan", "none", "<na>", "null"):
        return ""
    tokens = [t.strip().upper() for part in s.split(",") for t in re.split(r"\s+", part) if t.strip()]
    tokens = [t for t in tokens if t and t.lower() not in ("nan", "none", "<na>", "null", "-")]
    if not tokens:
        return ""
    return " ".join(sorted(tokens))


def canonical_adj_pattern(val: Any) -> str:
    """Normalize oc/dc amounts order-insensitively ('5 4' == '4 5') for dedup/compare only."""
    if val is None:
        return ""
    try:
        if pd.isna(val):
            return ""
    except Exception:
        pass
    s = str(val).strip()
    if not s or s.lower() in ("-", "nan", "none", "<na>", "null"):
        return ""
    tokens = [t.strip() for t in s.split() if t.strip()]
    normed = []
    for t in tokens:
        if t.endswith(".0") and t[:-2].replace(".", "", 1).isdigit():
            t = t[:-2]
        normed.append(t)
    def _k(x: str):
        try:
            return (0, float(x.replace(",", "")))
        except Exception:
            return (1, x.upper())
    return " ".join(sorted(normed, key=_k))



def get_coupon_recency_score(code: str, desc: str = "") -> int:
    """
    คำนวณคะแนนความใหม่ของคูปอง SMCO เพื่อนำมาจัดเรียงจากใหม่สุดไปเก่าสุด (Latest First)
    รหัสคูปอง SMCO มักอยู่ในรูปแบบ CP/DC + YYMMDD + XXXX เช่น CP2609100001
    """
    if not code:
        return 0
    # ดึงตัวเลขลำดับจากรหัสคูปอง (เช่น CP2609100001 -> 2609100001)
    m = re.search(r'\d{6,10}', str(code))
    if m:
        try:
            return int(m.group(0))
        except Exception:
            pass

    # fallback: ดึงวันที่จากข้อความรายละเอียด (เช่น 10/09/2026)
    m_date = re.search(r'(\d{2})/(\d{2})/(\d{4})', f"{code} {desc}")
    if m_date:
        try:
            d, m_val, y = int(m_date.group(1)), int(m_date.group(2)), int(m_date.group(3))
            return (y % 100) * 100000000 + m_val * 1000000 + d * 10000
        except Exception:
            pass

    return 0




@dataclass #decorator ที่จะทำให้ class เป็น dataclass โดยอัตโนมัติ สร้างparameter ได้โดยไม่ต้องเขียน __init__ เอง เพราะมันเอามาจาก type hint ของ field
class OrderFinancials:
    """
    Single Source of Truth (SSOT) สำหรับการคำนวณราคาและส่วนลดทั้งหมดใน Order
    """
    items: List[Dict[str, Any]]
    shipping_cost: float = 0.0
    seller_voucher: float = 0.0
    marketplace: str = "SHOPEE"
    
    # Computed fields
    aggregated_items: Dict[str, Dict[str, float]] = field(default_factory=dict)
    item_expected_prices: Dict[str, float] = field(default_factory=dict)
    sum_price: float = 0.0
    total_cart_price: float = 0.0
    final_billing_price: float = 0.0

    def __post_init__(self):
        self.recalculate()

    def recalculate(self) -> None:
        """คำนวณตัวเลขทางการเงินทั้งหมดจาก items, shipping_cost, seller_voucher"""
        self.aggregated_items.clear()
        self.item_expected_prices.clear()

        total_net_sum = 0.0
        row_voucher_values: list[float] = []  # ค่า voucher ที่ไม่ใช่ศูนย์ของทุกแถว (ใช้แยกยอดระดับออเดอร์ที่ถูกเขียนซ้ำ)

        for item in self.items:
            sku_key = str(item.get('เลขอ้างอิง SKU (SKU Reference No.)', '')).strip()
            if not sku_key:
                continue

            raw_price = str(item.get('ราคาขายสุทธิ', item.get('ราคาตั้งต้น', 0))).replace(',', '')
            price_val = float(raw_price) if raw_price else 0.0

            raw_qty = str(item.get('จำนวน', 1)).replace(',', '')
            qty_val = float(raw_qty) if raw_qty else 1.0

            raw_discount = str(item.get('ส่วนลดจาก Shopee', 0)).replace(',', '')
            shopee_discount = float(raw_discount) if raw_discount else 0.0

            # ตรวจสอบส่วนลดร้านค้าในระดับแถวสินค้า (ถ้ามี)
            raw_seller_v = str(item.get('โค้ดส่วนลดชำระโดยผู้ขาย', item.get('ส่วนลดจากร้านค้า', 0))).replace(',', '')
            row_seller_voucher = abs(float(raw_seller_v)) if raw_seller_v and raw_seller_v.lower() != 'nan' else 0.0
            if row_seller_voucher:
                row_voucher_values.append(row_seller_voucher)

            if sku_key not in self.aggregated_items:
                self.aggregated_items[sku_key] = {
                    "total_qty": qty_val,
                    "total_price": price_val,
                    "total_discount": shopee_discount,
                    "total_seller_voucher": row_seller_voucher
                }
            else:
                self.aggregated_items[sku_key]["total_qty"] += qty_val
                self.aggregated_items[sku_key]["total_price"] += price_val
                self.aggregated_items[sku_key]["total_discount"] += shopee_discount
                self.aggregated_items[sku_key]["total_seller_voucher"] += row_seller_voucher

            total_net_sum += price_val + shopee_discount

        # หากในระดับแถวสินค้าไม่มี seller voucher ระบุไว้ แต่ระดับออเดอร์มี seller_voucher > 0
        # ค่า voucher เท่ากันทุกแถว (มากกว่า 1 แถว) = ยอดระดับออเดอร์ที่ถูกเขียนซ้ำในทุกแถว -> นับครั้งเดียว
        repeated_order_level = (
            len(row_voucher_values) > 1
            and all(abs(v - row_voucher_values[0]) < 0.005 for v in row_voucher_values)
        )
        if repeated_order_level:
            for d in self.aggregated_items.values():
                d["total_seller_voucher"] = 0.0
            order_voucher = float(row_voucher_values[0])
            total_item_level_voucher = 0.0
        else:
            order_voucher = float(self.seller_voucher)
            total_item_level_voucher = sum(d.get("total_seller_voucher", 0.0) for d in self.aggregated_items.values())

        # voucher ระดับออเดอร์ที่ไม่มีข้อมูลระดับแถว: หักให้ SKU เดียวเท่านั้น
        # หลาย SKU ไม่รู้ว่า voucher เป็นของ SKU ไหน จึงไม่หักเข้า SKU ใด (ยอดนี้ยังหักที่ final_billing_price)
        if total_item_level_voucher == 0.0 and order_voucher > 0 and len(self.aggregated_items) == 1:
            only_sku = next(iter(self.aggregated_items))
            self.aggregated_items[only_sku]["total_seller_voucher"] = order_voucher

        for sku_key, data in self.aggregated_items.items():
            t_qty = data["total_qty"] if data["total_qty"] > 0 else 1.0
            # ราคาเป้าหมายต่อหน่วยหลังหัก Seller Voucher (เพื่อให้จับคู่ CP ใน cp_data.xlsx และตรวจบน POS ถูกต้อง)
            v_amt = data.get("total_seller_voucher", 0.0)
            unit_expected = (data["total_price"] + data["total_discount"] - v_amt) / t_qty
            self.item_expected_prices[sku_key] = round(max(0.0, unit_expected), 2)

        self.sum_price = round(total_net_sum, 2)

        # คำนวณราคายอดรวมตะกร้าบน POS หลังหัก CP/Seller Voucher
        total_cart_items = sum(
            self.item_expected_prices[k] * self.aggregated_items[k]["total_qty"]
            for k in self.item_expected_prices
        )

        if self.marketplace.upper() == "SHOPEE":
            self.total_cart_price = round(total_cart_items + self.shipping_cost, 2)
            self.final_billing_price = max(0.0, round(self.sum_price + self.shipping_cost - self.seller_voucher, 2))
        else:  # LAZADA
            self.total_cart_price = round(total_cart_items, 2)
            self.final_billing_price = max(0.0, round(self.sum_price - self.seller_voucher, 2))


def _write_first_sheet_keep_others(excel_path: str, df: pd.DataFrame) -> None:
    """เขียน df ลงชีตแรกของไฟล์ cp_data โดยคงชีตอื่นไว้ครบ (เช่น conflict_resolver).

    df.to_excel(path) จะเขียนทับทั้งเล่มเหลือชีตเดียว ทำให้ admin_selection ใน conflict_resolver หายทุกครั้งที่บอทอัปเดต cp_data
    """
    try:
        with pd.ExcelFile(excel_path) as xl:
            names = list(xl.sheet_names)
    except Exception:
        names = []
    first = names[0] if names else 'Sheet1'
    others = {}
    for s in names[1:]:
        try:
            others[s] = pd.read_excel(excel_path, sheet_name=s)
        except Exception as e:
            logger.warning(f"[_write_first_sheet_keep_others] อ่านชีต {s} ไม่ได้: {e}")
            raise
    with pd.ExcelWriter(excel_path, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name=first, index=False)
        for s, sdf in others.items():
            sdf.to_excel(writer, sheet_name=s, index=False)


class POSPricingReconciler:
    """
    รับผิดชอบงานตรวจเช็คราคา (Price Reconciliation) และปรับราคาในหน้า POS
    - แมตช์คูปอง CP จาก Excel (cp_data.xlsx)
    - ใส่ส่วนลดสินค้า (smco_set_discount_product) / ปรับราคาขึ้น (smco_set_overcharge_product)
    - เลือกคูปอง (cp_sonic_blow_process)
    - ดำเนินการขั้นตอน verify_all() ทั้ง 2 รอบ
    """

    def __init__(self, bot):
        self.bot = bot
        self.app = getattr(bot, 'app', bot)
        self.driver = getattr(bot, 'driver', None)
        self.wait50 = getattr(bot, 'wait50', None)
        self._last_recorded_order_id: Optional[str] = None
        self.last_expected_prices: Dict[str, float] = {}
        self._applied_adjustments: Dict[str, Set[str]] = {}
        self._applied_amounts: Dict[str, Dict[str, list]] = {}
        self._product_master_cache: Dict[str, list] = {}
        self._session_ctx: Optional[Dict[str, Any]] = None

        # Initialize DualSourceCPLoader for real-time sync with Google Sheet & Local Excel
        gas_url = getattr(self.app, 'cp_gas_url', None)
        excel_path = getattr(self.app, 'cp_table_location', '')
        if not excel_path or not os.path.exists(excel_path):
            base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
            for cand in [
                os.path.join(base_dir, "tables", "cp_data.xlsx"),
                os.path.join(base_dir, "assets", "tables", "cp_data.xlsx")
            ]:
                if os.path.exists(cand):
                    excel_path = cand
                    break
        try:
            from functions.pos.cp_data_loader import DualSourceCPLoader, DEFAULT_GAS_URL
            self._dual_cp_loader = DualSourceCPLoader(
                gas_url=gas_url or DEFAULT_GAS_URL,
                local_excel_path=excel_path if (excel_path and os.path.exists(excel_path)) else None,
                enable_gas_sync=self._is_gas_sync_enabled()
            )
        except Exception:
            self._dual_cp_loader = None

    def _is_gas_sync_enabled(self) -> bool:
        if not hasattr(self, 'app') or self.app is None:
            return False
        var = getattr(self.app, 'is_gas_sync_enabled', None)
        if var is None:
            return False
        return bool(var.get() if hasattr(var, 'get') else var)

    def _sync_dual_loader_gas_flag(self) -> None:
        if hasattr(self, '_dual_cp_loader') and self._dual_cp_loader:
            self._dual_cp_loader.enable_gas_sync = self._is_gas_sync_enabled()

    # ══════════════════════════════════════════════════════════════════════════
    # HELPER UTILITIES
    # ══════════════════════════════════════════════════════════════════════════
    def record_product_master_response(self, sku: str, response_data: Union[list, dict]) -> None:
        """
        บันทึก JSON Response จาก /getProductMasterInfoPOSV3.htm สำหรับ SKU นั้นๆ
        ใช้สำหรับรวมส่วนลดคูปองของสินค้าเซ็ต (Multi-SKU Combo Pack)
        """
        if not sku or not response_data:
            return
        if not hasattr(self, '_product_master_cache') or self._product_master_cache is None:
            self._product_master_cache = {}
        if isinstance(response_data, dict):
            if isinstance(response_data.get('data'), list):
                response_data = response_data['data']
            else:
                response_data = [response_data]
            
        sku_clean = str(sku).strip().upper()
        self._product_master_cache[sku_clean] = response_data
        
        # บันทึกทั้งแบบ standard formatted และ productCode จาก response
        fmt_sku = self.sku_formater(sku_clean).strip().upper()
        if fmt_sku and fmt_sku != sku_clean:
            self._product_master_cache[fmt_sku] = response_data
            
        for rec in response_data:
            if isinstance(rec, dict) and rec.get("productCode"):
                p_code = str(rec.get("productCode")).strip().upper()
                if p_code not in self._product_master_cache:
                    self._product_master_cache[p_code] = response_data
        logger.debug(f"[record_product_master_response] Cached product master info for SKU: {sku_clean} ({len(response_data)} records)")

        # ซิงค์วันที่และข้อมูลคูปองจาก Network Response เข้าสู่ตาราง cp_data ทันที
        try:
            self.sync_product_master_coupon_dates_to_excel(sku_clean, response_data)
        except Exception as sync_ex:
            logger.warning(f"[record_product_master_response] Error syncing coupon dates for {sku_clean}: {sync_ex}")

    def sync_product_master_coupon_dates_to_excel(self, sku: str, response_data: Union[list, dict]) -> None:
        """
        เมื่อดักจับ Response จาก /getProductMasterInfoPOSV3.htm ได้จากการยิง SKU
        ให้สกัดข้อมูล Coupon Details (คูปอง, วันที่เริ่มต้น, วันที่สิ้นสุด, ส่วนลด, Remark)
        และอัปเดตลง cp_df, tables/cp_data.xlsx และ Google Sheets ทันที
        """
        if not sku or not response_data:
            return

        def _scan_coupons(items):
            found = []
            if isinstance(items, list):
                for it in items:
                    found.extend(_scan_coupons(it))
            elif isinstance(items, dict):
                c_c = str(items.get("couponCode") or items.get("code") or "").strip().upper()
                if c_c:
                    found.append(items)
                for k in ["productCouponDetail", "coupons", "couponDetail", "couponDetails", "couponList", "productCoupons", "productCouponList", "listCoupon", "promotions"]:
                    v = items.get(k)
                    if isinstance(v, list):
                        for sub in v:
                            if isinstance(sub, dict):
                                found.append(sub)
            return found

        coupons = _scan_coupons(response_data)
        if not coupons:
            return

        excel_path = getattr(self.app, 'cp_table_location', '')
        if not excel_path or not os.path.exists(excel_path):
            base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
            candidates = [
                os.path.join(base_dir, "tables", "cp_data.xlsx"),
                os.path.join(base_dir, "assets", "tables", "cp_data.xlsx")
            ]
            for c in candidates:
                if os.path.exists(c):
                    excel_path = c
                    break

        if not excel_path or not os.path.exists(excel_path):
            return

        try:
            df = pd.read_excel(excel_path)
            df = df.loc[:, ~df.columns.duplicated(keep='first')]
            df = df.loc[:, [c for c in df.columns if not str(c).lower().startswith('unnamed')]]
            df = df.reset_index(drop=True)
        except Exception as read_err:
            logger.warning(f"[sync_product_master_coupon_dates_to_excel] Error reading excel: {read_err}")
            return

        suggested_cols = [
            'suggested_cp', 'suggested_usage_start_date', 'suggested_usage_end_date', 'suggested_remark',
            'usage_start_date', 'usage_end_date', 'last_updated'
        ]
        for col in suggested_cols:
            if col not in df.columns:
                df[col] = ""
            else:
                df[col] = df[col].astype(object)

        sku_clean = str(sku).strip().upper()
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        updated_any = False
        updated_indices = set()

        curr_expected = None
        if hasattr(self, 'last_expected_prices') and self.last_expected_prices:
            curr_expected = self.last_expected_prices.get(sku_clean)

        session_ctx = self.get_smco_session_context()
        for cp in coupons:
            c_code = str(cp.get("couponCode") or cp.get("code") or "").strip().upper()
            if not c_code or c_code.startswith("IS"):
                continue

            # ตรวจสอบสาขา / Store จาก Session Context (ถ้ามีระบุใน couponBranchs)
            if not self.is_coupon_branch_and_store_match(cp, session_ctx):
                logger.debug(
                    f"[sync_product_master_coupon_dates] Skipping coupon {c_code} due to branch/store mismatch "
                    f"(branch_id={session_ctx.get('branch_id')}, store_id={session_ctx.get('store_id')})"
                )
                continue

            s_raw = cp.get("startDate") or cp.get("start_date")
            e_raw = cp.get("endDate") or cp.get("end_date")
            s_dt = parse_smart_datetime(s_raw) or parse_smart_date(s_raw) if s_raw else None
            e_dt = parse_smart_datetime(e_raw) or parse_smart_date(e_raw) if e_raw else None
            
            s_str = s_dt.strftime("%d/%m/%Y") if s_dt else ""
            e_str = e_dt.strftime("%d/%m/%Y") if e_dt else ""

            rem_raw = str(cp.get("couponDetailRemark") or cp.get("remark") or cp.get("couponDesc") or "").strip()

            sku_mask = (df['sku'].astype(str).str.strip().str.upper() == sku_clean)
            if not sku_mask.any():
                fmt_sku = self.sku_formater(sku_clean).strip().upper()
                if fmt_sku:
                    sku_mask = (df['sku'].astype(str).str.strip().str.upper() == fmt_sku)

            if not sku_mask.any():
                continue

            def _code_in_field(code_to_find: str, field_val: Any) -> bool:
                if pd.isna(field_val):
                    return False
                tokens = [t.strip().upper() for t in str(field_val).replace(',', ' ').split() if t.strip()]
                return code_to_find.upper() in tokens

            cp_match = sku_mask & (
                df['cp_name'].apply(lambda v: _code_in_field(c_code, v)) |
                (df['suggested_cp'].apply(lambda v: _code_in_field(c_code, v)) & ~df['suggested_remark'].astype(str).str.contains('ไม่มี pattern', na=False))
            )

            placeholder_match = sku_mask & (
                (df['cp_name'].isna() | df['cp_name'].astype(str).str.strip().str.lower().isin(['', 'nan', '<na>', 'null', '-', 'none'])) &
                (df['suggested_cp'].isna() | df['suggested_cp'].astype(str).str.strip().str.lower().isin(['', 'nan', '<na>', 'null', '-', 'none'])) &
                (~df['suggested_remark'].astype(str).str.contains('ไม่มี pattern', na=False))
            )

            target_mask = None
            if cp_match.any():
                target_mask = cp_match
            elif placeholder_match.any():
                # อนุญาตให้จับคู่กับแถวว่างเฉพาะกรณีที่ไม่ใช่คูปอง topup และผลลัพธ์ราคา/Remark ตรงกับ sale_price ของแถวนั้นจริง
                is_topup = is_topup_coupon_desc(f"{rem_raw} {cp.get('couponDesc', '')}")
                if not is_topup:
                    cp_cash = float(cp.get("couponDetailCash") or 0.0)
                    cp_disc = float(cp.get("couponDetailDisc") or 0.0)
                    total_c_disc = cp_cash + cp_disc
                    rem_target = extract_target_price_from_text(f"{rem_raw} {cp.get('couponDesc', '')}")
                    base_p = self.get_base_price_for_sku(sku_clean, expected_price=curr_expected)

                    matching_indices = []
                    for idx in df[placeholder_match].index:
                        row_sp = pd.to_numeric(df.loc[idx, 'sale_price'], errors='coerce')
                        if pd.isna(row_sp):
                            continue
                        # 1. ตรงตาม Remark Target Price
                        if rem_target is not None and abs(row_sp - rem_target) <= 0.05:
                            matching_indices.append(idx)
                        # 2. ตรงตาม Base Price - Coupon Discount (ความคลาดเคลื่อน <= 0.05)
                        elif base_p > 0 and total_c_disc > 0 and abs(base_p - total_c_disc - row_sp) <= 0.05:
                            matching_indices.append(idx)
                        # 3. Fallback: ถ้าไม่มีข้อมูลราคา/ส่วนลดเลย (mock test ที่ไม่มีราคา/ส่วนลด) ให้จับคู่เฉพาะเมื่อมีแถวว่างแถวเดียว และไม่ได้ระบุ curr_expected ขัดแย้ง
                        elif curr_expected is None and base_p <= 0 and total_c_disc <= 0 and len(df[placeholder_match]) == 1:
                            matching_indices.append(idx)

                    if matching_indices:
                        target_mask = df.index.isin(matching_indices)

            if target_mask is not None and target_mask.any():
                for idx in df[target_mask].index:
                    cur_cp = str(df.loc[idx, 'cp_name'] or '').strip()
                    has_active_cp = bool(cur_cp and cur_cp.lower() not in ('nan', '<na>', 'none', '-', 'null'))
                    if s_str:
                        if has_active_cp:
                            df.loc[idx, 'usage_start_date'] = s_str
                        df.loc[idx, 'suggested_usage_start_date'] = s_str
                    if e_str:
                        if has_active_cp:
                            df.loc[idx, 'usage_end_date'] = e_str
                        df.loc[idx, 'suggested_usage_end_date'] = e_str
                    
                    cur_sugg = str(df.loc[idx, 'suggested_cp'] or '').strip()
                    if not cur_sugg or cur_sugg.lower() in ('nan', '<na>', 'none', '-'):
                        is_topup = is_topup_coupon_desc(f"{rem_raw} {cp.get('couponDesc', '')}")
                        if not is_topup:
                            df.loc[idx, 'suggested_cp'] = c_code
                    
                    if rem_raw:
                        cur_rem = str(df.loc[idx, 'suggested_remark'] or '').strip()
                        if not cur_rem or cur_rem.lower() in ('nan', '<na>', 'none', '-'):
                            df.loc[idx, 'suggested_remark'] = rem_raw
                    
                    df.loc[idx, 'last_updated'] = now_str
                    updated_any = True
                    updated_indices.add(idx)

                    logger.info(
                        f"🎯 [sync_product_master_coupon_dates] อัปเดตช่วงวันคูปอง {c_code} [{s_str} - {e_str}] "
                        f"สำหรับ SKU {sku_clean} แถวที่ {idx} เรียบร้อยแล้ว"
                    )

        if updated_any:
            try:
                _write_first_sheet_keep_others(excel_path, df)
                format_cp_excel(excel_path)
                if hasattr(self.app, '_cp_last_mtime'):
                    self.app._cp_last_mtime = os.path.getmtime(excel_path)
                if getattr(self.app, 'cp_df', None) is not None:
                    self.app.cp_df = df.copy()
            except Exception as save_err:
                logger.warning(f"[sync_product_master_coupon_dates_to_excel] Error saving excel: {save_err}")

            try:
                if hasattr(self, '_dual_cp_loader') and self._dual_cp_loader:
                    for idx in updated_indices:
                        row_dict = df.loc[idx].to_dict()
                        payload = {k: ("" if pd.isna(v) else str(v)) for k, v in row_dict.items()}
                        self._dual_cp_loader.push_record_to_gas(payload)
            except Exception as gas_e:
                logger.debug(f"[sync_product_master_coupon_dates_to_excel] GAS push error: {gas_e}")

    def fetch_product_master_info(self, sku: str) -> Optional[List[Dict[str, Any]]]:
        """
        ดึงข้อมูล Product Master Info และ Coupon Details ล่าสุดของ SKU จาก SMCO ผ่าน POS API
        /smartcore/smartpos/pointofsales/posmainv3/getProductMasterInfoPOSV3.htm
        โดยรัน JavaScript POST ในเบราว์เซอร์ และแคชผลลัพธ์ลงใน _product_master_cache
        """
        if not sku or not self.driver:
            return None
        sku_clean = str(sku).strip().upper()
        # หากมีข้อมูลในแคชอยู่แล้ว (เช่น ดักจับได้แล้วตอนยิงสินค้าลง POS) ให้ใช้จากแคช ไม่ต้องยิง JS fetch ซ้ำ
        if hasattr(self, '_product_master_cache') and self._product_master_cache and sku_clean in self._product_master_cache:
            logger.debug(f"[fetch_product_master_info] SKU '{sku_clean}' มีข้อมูลใน cache อยู่แล้ว ข้ามการ fetch ซ้ำ")
            return self._product_master_cache.get(sku_clean)
        try:
            js_fetch = """
            var callback = arguments[arguments.length - 1];
            var sku = arguments[0];
            var formData = new URLSearchParams();
            formData.append('activeFlag', 'true');
            formData.append('requestText', sku);
            formData.append('start', '1');
            formData.append('length', '1');
            formData.append('order[0][column]', '0');
            formData.append('order[0][dir]', 'asc');
            formData.append('modeScan', 'Y');
            formData.append('isIgnoreQty', 'false');
            formData.append('onlyProduct', 'false');

            fetch('/smartcore/smartpos/pointofsales/posmainv3/getProductMasterInfoPOSV3.htm', {
                method: 'POST',
                headers: { 'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8' },
                body: formData.toString()
            })
            .then(function(r) { return r.json(); })
            .then(function(d) { callback(d); })
            .catch(function(err) { callback(null); });
            """
            fetched_data = self.driver.execute_async_script(js_fetch, sku_clean)
            if fetched_data:
                self.record_product_master_response(sku_clean, fetched_data)
                logger.info(f"[fetch_product_master_info] Fetched product master info for '{sku_clean}' from SMCO directly")
                return self._product_master_cache.get(sku_clean)
        except Exception as ex_fetch:
            logger.debug(f"[fetch_product_master_info] Error fetching SKU '{sku_clean}': {ex_fetch}")
        return None

    def get_smco_session_context(self) -> Dict[str, Any]:
        """
        ดึงข้อมูลผู้ใช้ สาขา (branch_id) และร้านค้า (store_id) จาก AngularJS scope ของหน้า SMCO
        และ fallback ไปยัง JWT Token (sub) ใน Cookie/Storage หากจำเป็น
        """
        if hasattr(self, '_session_ctx') and self._session_ctx and any(v is not None for v in self._session_ctx.values()):
            return self._session_ctx

        ctx = {"emp_id": None, "branch_id": None, "store_id": None, "store_code": None, "token": None}
        if not self.driver:
            return ctx
        try:
            # สลับไปยังแท็บ SMCO หากจำเป็น
            orig_handle = None
            try:
                if hasattr(self.bot, 'merged_dict') and 'SMCO :: เปิดการขาย' in self.bot.merged_dict:
                    smco_handle = self.bot.merged_dict['SMCO :: เปิดการขาย']
                    if self.driver.current_window_handle != smco_handle:
                        orig_handle = self.driver.current_window_handle
                        self.driver.switch_to.window(smco_handle)
            except Exception:
                pass

            # 1. ดึงข้อมูลตรงจาก AngularJS scope ของ SMCO (แม่นยำที่สุด)
            if hasattr(self.driver, 'execute_script') and callable(self.driver.execute_script):
                try:
                    scope_info = self.driver.execute_script("""
                        try {
                            let el = document.querySelector('[ng-app]') || document.querySelector('body');
                            if (window.angular && el && angular.element(el).scope()) {
                                let sc = angular.element(el).scope();
                                let b_id = sc._branchXId || (sc.storeLogin && sc.storeLogin.branchCustom && sc.storeLogin.branchCustom.id) || (sc.storeCustomLogin && sc.storeCustomLogin.branchCustom && sc.storeCustomLogin.branchCustom.id);
                                let s_id = (sc.storeLogin && sc.storeLogin.id) || (sc.storeCustomLogin && sc.storeCustomLogin.id);
                                let s_code = (sc.storeLogin && sc.storeLogin.storeCode) || (sc.storeCustomLogin && sc.storeCustomLogin.storeCode);
                                let e_id = (sc.empLogin && sc.empLogin[0] && sc.empLogin[0].employeeNo) || (sc._userLogin && sc._userLogin[0] && sc._userLogin[0].empId);
                                return {
                                    branch_id: b_id ? (isNaN(b_id) ? b_id : parseInt(b_id)) : null,
                                    store_id: s_id ? (isNaN(s_id) ? s_id : parseInt(s_id)) : null,
                                    store_code: s_code || null,
                                    emp_id: e_id || null
                                };
                            }
                        } catch (e) {
                            return null;
                        }
                        return null;
                    """)
                    if isinstance(scope_info, dict):
                        if scope_info.get("branch_id") is not None:
                            ctx["branch_id"] = scope_info["branch_id"]
                        if scope_info.get("store_id") is not None:
                            ctx["store_id"] = scope_info["store_id"]
                        if scope_info.get("store_code"):
                            ctx["store_code"] = scope_info["store_code"]
                        if scope_info.get("emp_id"):
                            ctx["emp_id"] = scope_info["emp_id"]
                except Exception as ex_sc:
                    logger.debug(f"[get_smco_session_context] Error reading AngularJS scope: {ex_sc}")

            # 2. Fallback: ดึง JWT Token จาก Cookie/Storage ของ SMCO แล้วแกะ sub -> (emp_id, branch_id, store_id)
            if ctx.get("branch_id") is None or ctx.get("store_id") is None:
                import base64
                import json

                cookies = self.driver.get_cookies() if hasattr(self.driver, 'get_cookies') and callable(self.driver.get_cookies) else []
                token_str = None
                if isinstance(cookies, list):
                    for ck in cookies:
                        if isinstance(ck, dict) and ck.get('name', '').upper() in ['JWT-TOKEN', 'TOKEN', 'AUTHORIZATION', 'ACCESS_TOKEN']:
                            token_str = ck.get('value')
                            break
                if not token_str and hasattr(self.driver, 'execute_script') and callable(self.driver.execute_script):
                    res = self.driver.execute_script("return window.localStorage.getItem('JWT-TOKEN') || window.sessionStorage.getItem('JWT-TOKEN');")
                    if isinstance(res, str):
                        token_str = res

                if isinstance(token_str, str) and token_str:
                    ctx["token"] = token_str
                    parts = token_str.strip().split('.')
                    if len(parts) >= 2:
                        payload_b64 = parts[1] + '=' * (-len(parts[1]) % 4)
                        payload_bytes = base64.urlsafe_b64decode(payload_b64.encode('utf-8'))
                        payload = json.loads(payload_bytes.decode('utf-8'))
                        sub_str = str(payload.get("sub", "")).strip()
                        if sub_str:
                            sub_parts = [p.strip() for p in sub_str.split(',')]
                            if len(sub_parts) >= 3:
                                if ctx.get("emp_id") is None:
                                    ctx["emp_id"] = sub_parts[0]
                                if ctx.get("branch_id") is None:
                                    ctx["branch_id"] = int(sub_parts[1]) if sub_parts[1].isdigit() else sub_parts[1]
                                if ctx.get("store_id") is None:
                                    ctx["store_id"] = int(sub_parts[2]) if sub_parts[2].isdigit() else sub_parts[2]
                            elif len(sub_parts) == 2:
                                if ctx.get("emp_id") is None:
                                    ctx["emp_id"] = sub_parts[0]
                                if ctx.get("branch_id") is None:
                                    ctx["branch_id"] = int(sub_parts[1]) if sub_parts[1].isdigit() else sub_parts[1]
                        if ctx.get("store_id") is None and payload.get("storeId") is not None:
                            ctx["store_id"] = payload.get("storeId")
                        if ctx.get("branch_id") is None and payload.get("branchId") is not None:
                            ctx["branch_id"] = payload.get("branchId")

            if orig_handle:
                try:
                    self.driver.switch_to.window(orig_handle)
                except Exception:
                    pass
        except Exception as ex_jwt:
            logger.debug(f"[get_smco_session_context] Error reading SMCO session context: {ex_jwt}")
            
        if any(v is not None for v in ctx.values()):
            self._session_ctx = ctx
        return ctx

    def is_coupon_branch_and_store_match(self, cp_dict: dict, session_ctx: Optional[dict] = None) -> bool:
        """
        ตรวจสอบว่าคูปองใน cp_dict สามารถใช้งานในสาขา (branch_id) และร้านค้า (store_id) ปัจจุบันได้หรือไม่
        โดยเทียบกับ couponBranchs: [{"couponBranchId": 180, "couponStoreId": 208}, ...]
        หากไม่มีการระบุ couponBranchs หรือค่าว่าง ถือว่าใช้ได้ทุกสาขา/ร้านค้า (True)
        """
        if not isinstance(cp_dict, dict):
            return True

        branches = cp_dict.get("couponBranchs", [])
        if not branches or not isinstance(branches, list):
            return True

        if session_ctx is None:
            session_ctx = self.get_smco_session_context()

        branch_id = session_ctx.get("branch_id")
        store_id = session_ctx.get("store_id")

        if branch_id is None and store_id is None:
            return True

        for b in branches:
            if not isinstance(b, dict):
                continue
            b_br = b.get("couponBranchId") if b.get("couponBranchId") is not None else b.get("branchId")
            b_st = b.get("couponStoreId") if b.get("couponStoreId") is not None else b.get("storeId")

            # ตรวจสอบรหัสสาขา (Branch)
            br_ok = (b_br is None) or (branch_id is None) or (str(b_br).strip() == str(branch_id).strip())

            # ตรวจสอบรหัสร้านค้า (Store)
            st_ok = True
            if store_id is not None and b_st is not None and str(b_st).strip() not in ["", "0", "None"]:
                st_ok = (str(b_st).strip() == str(store_id).strip())

            if br_ok and st_ok:
                return True

        return False

    def get_base_price_for_sku(
        self,
        sku: str,
        actual_price: Optional[float] = None,
        pre_discount: float = 0.0,
        target_discount: float = 0.0,
        expected_price: Optional[float] = None,
        order_date: Any = None
    ) -> float:
        """
        ดึงหรือคำนวณราคาตั้งต้น (Base/Retail Price ก่อนหักคูปอง) ของ SKU
        ตามลำดับความถูกต้อง:
        1. กรณีสินค้าเซ็ต (Multi-SKU Combo Pack เช่น SP1+SP2): รวม base price ของแต่ละ sub-SKU
        2. ดึงจาก _product_master_cache (retailPrice, price, productPrice, normalPrice, sellPrice, unitPrice)
           โดยจับคู่ความตรงของสาขา/ร้านค้า (branchId, storeId), Marketplace (priceCtrlCode), และช่วงวันที่ (startDate-endDate)
        3. หากยังไม่อยู่ในแคช และมี driver: พยายาม fetch_product_master_info สดๆ
        4. ดึงจาก actual_price บน POS Cart (+ pre_discount)
        5. Fallback ไปยัง expected_price + target_discount + pre_discount (ถ้ามี)
        """
        if not sku:
            if actual_price is not None and isinstance(actual_price, (int, float)) and actual_price > 0:
                return round(float(actual_price) + float(pre_discount), 2)
            if expected_price is not None:
                if target_discount > 0:
                    if pre_discount > 0 and target_discount > pre_discount:
                        return round(float(expected_price) + float(target_discount), 2)
                    return round(float(expected_price) + float(target_discount) + float(pre_discount), 2)
                elif pre_discount > 0:
                    return round(float(expected_price) + float(pre_discount), 2)
                return round(float(expected_price), 2)
            return 0.0

        # 1. สินค้าเซ็ต (Combo Pack)
        if isinstance(sku, list) or '+' in str(sku):
            sub_skus = [s.strip().upper() for s in (sku if isinstance(sku, list) else str(sku).split('+')) if s.strip()]
            sub_total = 0.0
            found_all = True
            for sub in sub_skus:
                bp = self.get_base_price_for_sku(sub, order_date=order_date)
                if bp > 0:
                    sub_total += bp
                else:
                    found_all = False
            if found_all and sub_total > 0:
                return round(sub_total, 2)

        sku_clean = str(sku).strip().upper()

        # 2. ดึงจาก _product_master_cache
        if not hasattr(self, '_product_master_cache') or self._product_master_cache is None:
            self._product_master_cache = {}

        def _find_price_in_cache(s_name: str) -> float:
            candidates = [s_name]
            fmt_s = self.sku_formater(s_name).strip().upper()
            if fmt_s and fmt_s != s_name:
                candidates.append(fmt_s)
            for k in list(self._product_master_cache.keys()):
                k_clean = str(k).strip().upper()
                if k_clean == s_name or s_name in k_clean or k_clean in s_name:
                    if k not in candidates:
                        candidates.append(k)

            # ดึง session context (branch_id, store_id) จาก JWT Token / AngularJS
            ctx = self.get_smco_session_context() if hasattr(self, 'get_smco_session_context') else {}
            target_br = ctx.get("branch_id")
            target_st = ctx.get("store_id")

            # Marketplace ปัจจุบัน
            mp_target = ""
            try:
                if hasattr(self, 'app') and hasattr(self.app, 'marketplace_target') and hasattr(self.app.marketplace_target, 'get'):
                    mp_target = str(self.app.marketplace_target.get() or '').strip().upper()
            except Exception:
                mp_target = ""

            # POS คิดราคาตาม price list ที่ active ณ ตอนออกบิล ไม่ใช่ตอนลูกค้าสั่ง
            # (ออเดอร์ 9 ธ.ค. ราคา 7710 หมดอายุ 10 ธ.ค. แต่ POS วันที่ 11 คิด 7560)
            target_dt = datetime.datetime.now()
            scored_prices = []

            def _check_price_item(d: dict):
                if not isinstance(d, dict):
                    return
                price_val = None
                for k in ['retailPrice', 'retail_price', 'price', 'productPrice', 'product_price', 'normalPrice', 'normal_price', 'sellPrice', 'sell_price', 'unitPrice', 'stdPrice']:
                    v = d.get(k)
                    if v is not None and str(v).strip() != '':
                        try:
                            p = float(str(v).replace(',', '').strip())
                            if p > 0:
                                price_val = p
                                break
                        except Exception:
                            pass
                if price_val is None:
                    return

                # ความตรงกับสาขา / ร้านค้า
                b_stores = d.get("dataOfbranchStore") or []
                store_match = 0
                if b_stores and isinstance(b_stores, list) and (target_br is not None or target_st is not None):
                    for bs in b_stores:
                        if isinstance(bs, dict):
                            b_id = bs.get("branchId")
                            s_id = bs.get("storeId")
                            br_ok = (target_br is None) or (b_id is None) or (str(b_id).strip() == str(target_br).strip())
                            st_ok = (target_st is None) or (s_id is None) or (str(s_id).strip() == str(target_st).strip())
                            if br_ok and st_ok:
                                store_match = 2
                                break
                            elif br_ok or st_ok:
                                store_match = 1

                # ความตรงกับ Marketplace
                ctrl_code = str(d.get("priceCtrlCode") or "").strip().upper()
                ctrl_name = str(d.get("ctrlName") or "").strip().upper()
                ctrl_desc = str(d.get("ctrlDesc") or "").strip().upper()
                mp_match = 0
                if mp_target:
                    if mp_target in ctrl_code or mp_target in ctrl_name or mp_target in ctrl_desc:
                        mp_match = 2
                    elif ("SHP" in ctrl_code and "SHOPEE" in mp_target) or ("LAZ" in ctrl_code and "LAZADA" in mp_target) or ("TIK" in ctrl_code and "TIKTOK" in mp_target):
                        mp_match = 2

                # ช่วงวันที่ของราคา
                s_raw = d.get("startDate") or d.get("start_date")
                e_raw = d.get("endDate") or d.get("end_date")
                s_dt = parse_smart_datetime(s_raw) or parse_smart_date(s_raw) if s_raw else None
                e_dt = parse_smart_datetime(e_raw) or parse_smart_date(e_raw) if e_raw else None

                date_score = 0
                if s_dt and e_dt:
                    if s_dt <= target_dt <= e_dt:
                        date_score = 3
                    elif target_dt >= s_dt:
                        date_score = 1
                elif s_dt and target_dt >= s_dt:
                    date_score = 2
                elif not s_dt and not e_dt:
                    date_score = 1

                is_active = 1 if d.get("activeFlag") is True else 0
                is_approved = 1 if str(d.get("statusNameEn", "")).strip().lower() == "approved" else 0
                start_ts = s_dt.timestamp() if s_dt else 0.0

                score = (store_match, mp_match, date_score, is_approved, is_active, start_ts)
                scored_prices.append((score, price_val, d))

            for s_key in candidates:
                records = self._product_master_cache.get(s_key)
                if records:
                    if isinstance(records, dict):
                        records = [records]
                    for r in records:
                        if isinstance(r, dict):
                            _check_price_item(r)
                            for nested_k in ['product', 'data', 'productInfo', 'productMaster', 'priceListDetail', 'priceList', 'prices', 'productPrices']:
                                nested = r.get(nested_k)
                                if isinstance(nested, dict):
                                    nested = [nested]
                                if isinstance(nested, list):
                                    for sub_item in nested:
                                        if isinstance(sub_item, dict):
                                            _check_price_item(sub_item)

            if scored_prices:
                scored_prices.sort(key=lambda x: x[0], reverse=True)
                return scored_prices[0][1]

            return 0.0

        p_cached = _find_price_in_cache(sku_clean)
        if p_cached > 0:
            return round(p_cached, 2)

        # 3. Fetch สดผ่าน driver หากยังไม่มีในแคช
        if getattr(self, 'driver', None):
            try:
                self.fetch_product_master_info(sku_clean)
                p_fetched = _find_price_in_cache(sku_clean)
                if p_fetched > 0:
                    return round(p_fetched, 2)
            except Exception:
                pass

        # 4. Actual price จาก POS Cart (+ pre_discount ของคูปองที่เลือกอยู่แล้ว)
        if actual_price is not None and isinstance(actual_price, (int, float)) and actual_price > 0:
            eff_pre = float(pre_discount) if pre_discount > 0 else 0.0
            if eff_pre <= 0.0:
                raw_pre = getattr(self, 'last_preselected_smco_coupons', None) or []
                scanned_details = getattr(self, 'last_scanned_smco_coupon_details', None) or []
                if raw_pre and scanned_details:
                    code_map = {str(d.get("code", "")).strip().upper(): float(d.get("discount", 0.0)) for d in scanned_details if d.get("code")}
                    eff_pre = sum(code_map.get(str(p).strip().upper(), 0.0) for p in raw_pre)
            return round(float(actual_price) + eff_pre, 2)

        # 5. Fallback จาก expected_price
        if expected_price is not None:
            if target_discount > 0:
                if pre_discount > 0 and target_discount <= pre_discount:
                    return round(float(expected_price) + float(target_discount) + float(pre_discount), 2)
                return round(float(expected_price) + float(target_discount), 2)
            return round(float(expected_price), 2)

        return 0.0

    def get_product_base_price(self, sku: str) -> Optional[float]:
        """Alias สำหรับดึง Base Price ของ SKU จาก get_base_price_for_sku"""
        bp = self.get_base_price_for_sku(sku)
        return bp if bp > 0 else None


    def get_aggregated_combo_coupons(self, sku_input: Union[str, list], order_date: Any = None) -> list[dict]:
        """
        รวบรวมส่วนลดของแต่ละ Coupon Code จากทุก Sub-SKU ในสินค้าเซ็ต (Combo SKU เช่น SP1-001420+SP1-001421+...)
        โดยนำค่า couponDetailCash + couponDetailDisc ของแต่ละ SKU มารวมกัน
        คืนค่าเป็น list ของ coupon dict ที่มีมูลค่าส่วนลดรวมของทั้งเซ็ตตรงตามความเป็นจริง
        """
        if isinstance(sku_input, list):
            sub_skus = [str(s).strip().upper() for s in sku_input if str(s).strip()]
        else:
            sub_skus = [s.strip().upper() for s in str(sku_input).split('+') if s.strip()]

        if not sub_skus:
            return []

        if not hasattr(self, '_product_master_cache') or self._product_master_cache is None:
            self._product_master_cache = {}

        # ตรวจสอบว่า sub_sku ใดที่ยังไม่อยู่ในแคช หากขาดหายไป ให้ดึงสดจาก SMCO ผ่าน driver ทันที
        missing_skus = []
        for s in sub_skus:
            s_clean = s.strip().upper()
            found = (s_clean in self._product_master_cache or
                     self.sku_formater(s_clean).strip().upper() in self._product_master_cache or
                     any(k == s_clean or s_clean in k or k in s_clean for k in self._product_master_cache.keys()))
            if not found:
                missing_skus.append(s)

        if missing_skus and self.driver:
            for ms in missing_skus:
                self.fetch_product_master_info(ms)

        # ดึงข้อมูลจาก _product_master_cache ด้วย flexible matching
        cached_records = {}
        for s in sub_skus:
            s_clean = s.strip().upper()
            if s_clean in self._product_master_cache:
                cached_records[s] = self._product_master_cache[s_clean]
            else:
                formatted_s = self.sku_formater(s_clean).strip().upper()
                if formatted_s in self._product_master_cache:
                    cached_records[s] = self._product_master_cache[formatted_s]
                else:
                    found = False
                    for k, v in self._product_master_cache.items():
                        k_clean = str(k).strip().upper()
                        if k_clean == s_clean or s_clean in k_clean or k_clean in s_clean:
                            cached_records[s] = v
                            found = True
                            break
                    if not found:
                        logger.debug(f"[get_aggregated_combo_coupons] SKU '{s}' not found in _product_master_cache (available: {list(self._product_master_cache.keys())})")
                        return []

        ctx = self.get_smco_session_context()
        branch_id = ctx.get("branch_id")
        store_id = ctx.get("store_id")

        from collections import defaultdict
        coupon_agg = defaultdict(lambda: {
            "total_discount": 0.0,
            "startDate": None,
            "endDate": None,
            "desc": "",
            "remark": "",
            "sku_count": 0
        })

        def _extract_coupons(rec_data: Any) -> list[dict]:
            extracted = []
            if isinstance(rec_data, list):
                for item in rec_data:
                    extracted.extend(_extract_coupons(item))
            elif isinstance(rec_data, dict):
                if "couponCode" in rec_data or "couponId" in rec_data:
                    extracted.append(rec_data)
                for key in ["productCouponDetail", "coupons", "couponDetail", "couponDetails", "couponList", "productCoupons", "productCouponList", "listCoupon", "promotions"]:
                    val = rec_data.get(key)
                    if isinstance(val, list):
                        for item in val:
                            if isinstance(item, dict):
                                extracted.append(item)
            return extracted

        dropped_log = []  # log อย่างเดียว: คูปองที่ถูกกรองทิ้งพร้อมเหตุผล (ไม่กระทบค่าที่คืน)
        for s in sub_skus:
            rec_list = cached_records[s]
            seen_in_sku = set()
            cp_list = _extract_coupons(rec_list)

            for cp in cp_list:
                if not isinstance(cp, dict):
                    continue
                if cp.get("usedFlag") is True:
                    dropped_log.append((str(cp.get("couponCode") or ""), "usedFlag", cp))
                    continue

                code = str(cp.get("couponCode") or "").strip().upper()
                if not code or code in seen_in_sku:
                    continue

                # 🛑 กรองไม่เอาคูปองประเภท Payment / ผ่อนชำระ (เช่น IS2604170001 หรือ couponTypeEn/Th = 'Payment')
                c_type_en = str(cp.get("couponTypeEn") or "").strip().lower()
                c_type_th = str(cp.get("couponTypeTh") or "").strip().lower()
                if code.startswith("IS") or c_type_en == "payment" or c_type_th == "payment":
                    dropped_log.append((code, "payment", cp))
                    logger.debug(f"[get_aggregated_combo_coupons] Skipping Payment/Installment coupon: {code}")
                    continue

                # ✅ ใช้งานเฉพาะ Topup และ Add-on และต้องมี Prefix เป็น CP หรือ DC เท่านั้น
                is_valid_type = (c_type_en in ["topup", "add-on", "addon", ""] or c_type_th in ["topup", "add-on", "addon", ""])
                is_valid_prefix = code.startswith("CP") or code.startswith("DC")
                if not (is_valid_prefix and is_valid_type):
                    dropped_log.append((code, f"prefix/type:{c_type_en}/{c_type_th}", cp))
                    logger.debug(f"[get_aggregated_combo_coupons] Skipping non-CP/DC coupon: {code} (type: {c_type_en}/{c_type_th})")
                    continue

                # ตรวจสอบสาขา / Store จาก Session Context (ถ้ามีระบุใน couponBranchs)
                # ต้องตรงกับสาขาที่ระบบเปิดการขายอยู่จริง มิเช่นนั้นบนเว็บ POS จะมองไม่เห็นคูปองนี้
                if not self.is_coupon_branch_and_store_match(cp, ctx):
                    dropped_log.append((code, "branch/store", cp))
                    logger.debug(f"[get_aggregated_combo_coupons] Skipping coupon {code} due to branch/store mismatch (branch_id={branch_id}, store_id={store_id})")
                    continue

                # ตรวจสอบวันที่สั่งซื้อของลูกค้า (ถ้ามีระบุ) ให้กรองคูปองที่หมดอายุหรือยังไม่ถึงกำหนดออก
                if order_date and not is_coupon_valid_for_order(cp, order_date):
                    dropped_log.append((code, f"date:order={order_date}", cp))
                    logger.debug(f"[get_aggregated_combo_coupons] Skipping expired/invalid coupon {code} for order_date {order_date}")
                    continue

                seen_in_sku.add(code)
                cash_part = float(cp.get("couponDetailCash") or 0.0)
                disc_part = float(cp.get("couponDetailDisc") or 0.0)
                disc = cash_part + disc_part
                if disc <= 0.0:
                    disc = float(cp.get("discountAmt") or cp.get("discount") or cp.get("amount") or cp.get("discAmt") or cp.get("disc") or 0.0)
                    if disc > 0.0:
                        disc_part = disc
                item = coupon_agg[code]
                item["total_discount"] += disc
                item["total_cash"] = item.get("total_cash", 0.0) + cash_part
                item["total_disc_field"] = item.get("total_disc_field", 0.0) + disc_part
                if "couponType" in cp and not item.get("couponType"):
                    item["couponType"] = cp.get("couponType")
                if not item["startDate"]:
                    item["startDate"] = cp.get("startDate")
                if not item["endDate"]:
                    item["endDate"] = cp.get("endDate")
                c_desc = str(cp.get("couponDesc", "") or "").strip()
                c_rem = str(cp.get("couponDetailRemark", "") or cp.get("remark", "") or "").strip()
                if c_desc and (not item["desc"] or ("ราคา" in c_desc and "ราคา" not in str(item["desc"]))):
                    item["desc"] = c_desc
                if c_rem and not item["remark"]:
                    item["remark"] = c_rem
                if not item["remark"] and c_desc:
                    item["remark"] = c_desc
                item["sku_count"] += 1

        if dropped_log:
            logger.info(
                f"[get_aggregated_combo_coupons] SKU {sub_skus}: คูปองถูกกรองทิ้ง {len(dropped_log)} รายการ: "
                + "; ".join(
                    f"{c}({r}) cash={d.get('couponDetailCash')} disc={d.get('couponDetailDisc')} "
                    f"desc={d.get('couponDesc')} remark={d.get('couponDetailRemark')} "
                    f"start={d.get('startDate')} end={d.get('endDate')} type={d.get('couponType')}"
                    for c, r, d in dropped_log
                )
            )

        aggregated_details = []
        for code, data in coupon_agg.items():
            if data["sku_count"] == len(sub_skus):
                s_dt = parse_smart_datetime(data["startDate"]) or parse_smart_date(data["startDate"])
                e_dt = parse_smart_datetime(data["endDate"]) or parse_smart_date(data["endDate"])
                best_rem = data["remark"]
                desc_text = data["desc"]
                if desc_text and (not best_rem or ("ราคา" in desc_text and "ราคา" not in best_rem)):
                    best_rem = desc_text
                aggregated_details.append({
                    "code": code,
                    "discount": round(data["total_discount"], 2),
                    "desc": desc_text or best_rem,
                    "remark": best_rem,
                    "remark_target_price": extract_target_price_from_text(f"{best_rem} {desc_text}"),
                    "raw_discount": f"{data['total_discount']:.2f}.-",
                    "is_selected": False,
                    "start_date": s_dt,
                    "end_date": e_dt,
                    "is_expired": False,
                    "is_aggregated": True,
                    "couponDetailCash": round(data.get("total_cash", 0.0), 2) if data.get("total_cash") else "",
                    "couponDetailDisc": round(data.get("total_disc_field", 0.0), 2) if data.get("total_disc_field") else "",
                    "couponType": data.get("couponType", "")
                })

        logger.debug(f"[get_aggregated_combo_coupons] Aggregated {len(aggregated_details)} coupons across {len(sub_skus)} sub-SKUs: {[a['code'] for a in aggregated_details]}")
        return aggregated_details


    def _track_adjustment(self, sku: str, method: str, amount: Any = None) -> None:
        """บันทึกประวัติการปรับราคาของ SKU (OC, DC, CP) ในรอบการทำงานปัจจุบัน (พร้อมยอดบาทสำหรับ OC/DC)"""
        if not sku:
            return
        sku_clean = str(sku).strip().upper()
        if not hasattr(self, '_applied_adjustments') or self._applied_adjustments is None:
            self._applied_adjustments = {}
        if sku_clean not in self._applied_adjustments:
            self._applied_adjustments[sku_clean] = set()
        self._applied_adjustments[sku_clean].add(str(method).strip().upper())
        # เก็บยอด OC/DC (เช่น 73) เพื่อนำไปเติมลงคอลัมน์ oc_amount/dc_amount ตอนบันทึก cp_data
        # (เดิมเก็บแค่วิธี ทำให้แถวที่เรียนจากการ OC สำเร็จมียอดว่าง แล้วรอบถัดไปแตกแถวซ้ำ)
        m_up = str(method).strip().upper()
        if m_up in ("OC", "DC") and amount is not None:
            try:
                if not hasattr(self, '_applied_amounts') or self._applied_amounts is None:
                    self._applied_amounts = {}
                toks = []
                for t in str(amount).split():
                    t_clean = t.replace(',', '').strip()
                    if not t_clean:
                        continue
                    try:
                        f = float(t_clean)
                        toks.append(str(int(f)) if float(f).is_integer() else str(f))
                    except Exception:
                        toks.append(t_clean)
                if toks:
                    self._applied_amounts.setdefault(sku_clean, {}).setdefault(m_up, []).extend(toks)
            except Exception:
                pass

    def sku_formater(self, sku_input: str) -> str:
        """แปลง SKU ให้อยู่ในฟอร์แมตมาตรฐาน เช่น sp2-1703 -> SP2-001703"""
        prog = re.findall(r'[A-Za-z]{2,}[A-Za-z0-9]?-?\d{1,6}', str(sku_input))
        result = ""
        for item in prog:
            if '-' in item:
                prefix, number = item.split('-', 1)
                uppered_prefix = prefix.upper()
                number_padded = number.zfill(6)
                result += f"{uppered_prefix}-{number_padded} "
            else:
                result += f"{item.upper()} "
        return result.strip()

    def oc_amounts_calculator(self, entered_data: Any) -> Union[int, float, str]:
        """คำนวณยอดเงิน OC / DC ที่อาจเป็น expression เช่น 100+20 หรือ 500-50"""
        entered_data = str(entered_data).replace(',', '')
        if "+" in entered_data:
            operands = [float(x.strip()) for x in entered_data.split("+") if x.strip()]
            return sum(operands)
        elif "-" in entered_data and not entered_data.strip().startswith("-"):
            operands = [float(x.strip()) for x in entered_data.split("-") if x.strip()]
            if operands:
                res = operands[0]
                for op in operands[1:]:
                    res -= op
                return res
        try:
            return float(entered_data.strip())
        except ValueError:
            return entered_data

    # ══════════════════════════════════════════════════════════════════════════
    # EXCEL / GOOGLE SHEET CP LOOKUP & MISSING RECORDING
    # ══════════════════════════════════════════════════════════════════════════
    def reload_cp_if_modified(self) -> None:
        """ตรวจสอบและ reload CP Data อัตโนมัติ (Dual-Source: GAS Web App + Local Excel)"""
        excel_path = getattr(self.app, 'cp_table_location', '')
        gas_url = getattr(self.app, 'cp_gas_url', None)

        if not hasattr(self, '_dual_cp_loader') or self._dual_cp_loader is None:
            try:
                from functions.pos.cp_data_loader import DualSourceCPLoader, DEFAULT_GAS_URL
                self._dual_cp_loader = DualSourceCPLoader(
                    gas_url=gas_url or DEFAULT_GAS_URL,
                    local_excel_path=excel_path if (excel_path and os.path.exists(excel_path)) else None,
                    enable_gas_sync=self._is_gas_sync_enabled()
                )
            except Exception as e:
                self._dual_cp_loader = None

        if self._dual_cp_loader:
            self._sync_dual_loader_gas_flag()
            if excel_path and self._dual_cp_loader.local_excel_path != excel_path:
                self._dual_cp_loader.local_excel_path = excel_path
            df = self._dual_cp_loader.load_cp_df()
            if df is not None and not df.empty:
                self.app.cp_df = df
                return

        if hasattr(self.app, 'reload_cp_df_if_modified'):
            self.app.reload_cp_df_if_modified()
            return

        if not excel_path or not os.path.exists(excel_path):
            return

        try:
            current_mtime = os.path.getmtime(excel_path)
            if getattr(self.app, 'cp_df', None) is None or current_mtime > getattr(self.app, '_cp_last_mtime', 0):
                df = pd.read_excel(excel_path)
                if 'usage_start_date' in df.columns:
                    df['usage_start_date'] = pd.to_datetime(df['usage_start_date'], format='mixed', dayfirst=True, errors='coerce')
                if 'usage_end_date' in df.columns:
                    df['usage_end_date'] = pd.to_datetime(df['usage_end_date'], format='mixed', dayfirst=True, errors='coerce')
                self.app.cp_df = df
                self.app._cp_last_mtime = current_mtime
                print(f"[CP Cache] ตรวจพบการแก้ไขไฟล์ CP Data -> โหลดข้อมูลใหม่สำเร็จ ({len(self.app.cp_df)} รายการ)")
        except PermissionError as e:
            print(f"[CP Cache] ไฟล์ CP Data ถูกเปิดอยู่ในโปรแกรมอื่น: {e}")
        except Exception as e:
            print(f"[CP Cache] เกิดข้อผิดพลาดในการตรวจสอบ/โหลด CP Data: {e}")

    def find_all_cp_candidates_from_excel(self, sku: str, platform_price: float, purchased_date_str: str) -> list:
        """
        ค้นหา CP ทุกชุดที่เป็นไปได้จากไฟล์ cp_data.xlsx (self.app.cp_df) และส่งกลับเป็น list of dict
        """
        # ตรวจสอบและ reload อัตโนมัติหากไฟล์ถูกแก้ไขภายนอก
        self.reload_cp_if_modified()

        if self.app.cp_df is None or self.app.cp_df.empty:
            print("[CP Lookup] No CP data loaded")
            return []

        # 1. Parse purchased date ด้วย Smart Date Parser
        purchased_date = parse_smart_date(purchased_date_str)
        if not purchased_date:
            print(f"[CP Lookup] Date parsing error for '{purchased_date_str}'")
            return []

        # 2. Filter by SKU
        sku_clean = str(sku).strip().upper()
        formatted_skus = [s.strip().upper() for s in self.app.correct_sku_pattern(sku)]

        def sku_match(row_sku) -> bool:
            row_sku_str = str(row_sku).strip().upper()
            return (row_sku_str == sku_clean) or (row_sku_str in formatted_skus)

        sku_mask = self.app.cp_df['sku'].apply(sku_match)
        df_filtered = self.app.cp_df[sku_mask]

        if df_filtered.empty:
            print(f"[CP Lookup] No matching SKU found in CP Data for: {sku}")
            return []

        # 3. Filter by Date Range (เปรียบเทียบ datetime.date มาตรฐานเดียวกันทุกรูปแบบ)
        valid_rows = []
        date_rejected_reasons = []
        for idx, row in df_filtered.iterrows():
            try:
                start_date, end_date = correct_cp_date_range(row.get('usage_start_date'), row.get('usage_end_date'))

                in_range = True
                if start_date and end_date:
                    if not (start_date <= purchased_date <= end_date):
                        in_range = False
                elif start_date:
                    if not (start_date <= purchased_date):
                        in_range = False
                elif end_date:
                    if not (purchased_date <= end_date):
                        in_range = False

                if in_range:
                    valid_rows.append(row)
                else:
                    s_str = start_date.strftime('%d/%m/%Y') if start_date else 'N/A'
                    e_str = end_date.strftime('%d/%m/%Y') if end_date else 'N/A'
                    cp_code = row.get('cp_name', '')
                    price_val = row.get('sale_price', '')
                    date_rejected_reasons.append(f"CP: '{cp_code}' (ราคา {price_val}, ช่วงวัน: {s_str} - {e_str})")
            except Exception as date_err:
                print(f"[CP Lookup] Row date validation error at index {idx}: {date_err}")

        if not valid_rows:
            reasons_str = "; ".join(date_rejected_reasons) if date_rejected_reasons else "ไม่มีช่วงวันระบุ"
            print(f"[CP Lookup] SKU {sku} found, but date {purchased_date} is not within any CP usage range. (รายละเอียดช่วงวัน: {reasons_str})")
            return []

        df_valid = pd.DataFrame(valid_rows)

        # 4. Filter by Price (sale_price == platform_price)
        price_tolerance = 0.05
        sale_prices_num = pd.to_numeric(df_valid['sale_price'], errors='coerce')
        df_price_matched = df_valid[(sale_prices_num - float(platform_price)).abs() <= price_tolerance]

        if df_price_matched.empty:
            print(f"[CP Lookup] SKU {sku} date matched, but no matching sale_price for platform_price={platform_price}. Available prices in valid date range: {df_valid['sale_price'].tolist()}")
            return []

        # 4.1 Filter by Marketplace (หากระบุ marketplace ในตารางและ app มี marketplace_target)
        current_mp = ""
        try:
            if hasattr(self.app, 'marketplace_target') and hasattr(self.app.marketplace_target, 'get'):
                current_mp = str(self.app.marketplace_target.get() or '').strip().upper()
            elif hasattr(self, 'main_app') and hasattr(self.main_app, 'marketplace_target') and hasattr(self.main_app.marketplace_target, 'get'):
                current_mp = str(self.main_app.marketplace_target.get() or '').strip().upper()
        except Exception:
            current_mp = ""

        if current_mp and 'marketplace' in df_price_matched.columns:
            def _mp_match(val):
                if pd.isna(val) or val is None:
                    return True
                s = str(val).strip().upper()
                return not s or s in (current_mp, 'ALL', '-', 'NAN', 'NONE')

            exact_mp = df_price_matched[df_price_matched['marketplace'].astype(str).str.strip().str.upper() == current_mp]
            mp_matched = df_price_matched[df_price_matched['marketplace'].apply(_mp_match)]
            if not exact_mp.empty:
                df_price_matched = exact_mp
            elif not mp_matched.empty:
                df_price_matched = mp_matched

        # 5. เรียงลำดับตาม usage_start_date ล่าสุด
        if len(df_price_matched) > 1:
            df_price_matched = df_price_matched.copy()
            df_price_matched['temp_start_date'] = df_price_matched['usage_start_date'].apply(parse_smart_date)
            df_price_matched = df_price_matched.sort_values(
                by='temp_start_date', ascending=False, na_position='last'
            )

        candidates = []
        for _, row in df_price_matched.iterrows():
            cp_name = row.get('cp_name')
            oc_amount = row.get('oc_amount')
            dc_amount = row.get('dc_amount')
            candidates.append({
                "cp_name": str(cp_name).strip() if pd.notna(cp_name) else "",
                "oc_amount": str(oc_amount).strip() if pd.notna(oc_amount) else "",
                "dc_amount": str(dc_amount).strip() if pd.notna(dc_amount) else "",
                "marketplace": str(row.get('marketplace', '') or '').strip().upper(),
                "sale_price": float(row.get('sale_price')) if pd.notna(row.get('sale_price')) else None,
                "pattern_discount": row.get('pattern_discount'),
                "usage_start_date": row.get('usage_start_date'),
                "usage_end_date": row.get('usage_end_date'),
                "source": "TABLE"
            })

        # หากมีแถว candidate ใน Excel ให้ตัดแถวเปล่าที่ไม่มีข้อมูลใดๆ (ไม่มีทั้ง cp_name, oc_amount, dc_amount) ทิ้งทันที
        active_candidates = [
            c for c in candidates
            if c.get("cp_name") or is_valid_adjustment(c.get("oc_amount")) or is_valid_adjustment(c.get("dc_amount"))
            or is_auto_adjustment(c.get("oc_amount")) or is_auto_adjustment(c.get("dc_amount"))
            or str(c.get("cp_name")).strip().upper() in ["NONE", "BYPASS", "NO_CP", "NO CP", "PASSTHROUGH"]
        ]
        return active_candidates


    def find_cp_from_excel(self, sku: str, platform_price: float, purchased_date_str: str) -> Optional[dict]:
        """
        ค้นหา CP ชุดแรกจากไฟล์ cp_data.xlsx (Backward Compatibility)
        """
        candidates = self.find_all_cp_candidates_from_excel(sku, platform_price, purchased_date_str)
        return candidates[0] if candidates else None

    def get_admin_resolver_override(self, sku: str, platform_price: float) -> str:
        """
        ดึงคำสั่ง Admin จากแท็บ conflict_resolver (คอลัมน์ admin_selection).
        ถ้า Admin ใส่รหัสคูปองไว้ -> ส่งกลับรหัสนั้นทันที โดยไม่สนวันที่/สถานะหมดอายุ.
        กฎ: admin_selection ไม่ว่าง + status ไม่อยู่ในกลุ่มยกเลิก (REJECTED/CANCELLED/VOID/CLOSED)
        ถ้าไม่มีคำสั่ง -> ส่งกลับ "" (ให้ flow ปกติทำงานตามวันที่).
        """
        try:
            loader = getattr(self, '_dual_cp_loader', None)
            if loader is None:
                excel_path = getattr(self.app, 'cp_table_location', '') if hasattr(self, 'app') else ''
                gas_url = getattr(self.app, 'cp_gas_url', None) if hasattr(self, 'app') else None
                try:
                    from functions.pos.cp_data_loader import DualSourceCPLoader, DEFAULT_GAS_URL
                    loader = DualSourceCPLoader(
                        gas_url=gas_url or DEFAULT_GAS_URL,
                        local_excel_path=excel_path if (excel_path and os.path.exists(excel_path)) else None,
                        enable_gas_sync=self._is_gas_sync_enabled()
                    )
                    self._dual_cp_loader = loader
                except Exception:
                    return ""
            else:
                try:
                    excel_path = getattr(self.app, 'cp_table_location', '') if hasattr(self, 'app') else ''
                    if excel_path and os.path.exists(excel_path) and getattr(loader, 'local_excel_path', None) != excel_path:
                        loader.local_excel_path = excel_path
                    self._sync_dual_loader_gas_flag()
                except Exception:
                    pass
            df_conf = loader.load_conflict_resolver_df()
            diag_base = (f"[Admin Lookup] sku={sku} price={platform_price} "
                         f"local={getattr(loader, 'local_excel_path', None)} rows={0 if df_conf is None else len(df_conf)}")
            if df_conf is None or df_conf.empty:
                logger.info(f"{diag_base} -> ไม่มีแถว conflict_resolver ให้อ่าน")
                return ""
            if 'sku' not in df_conf.columns or 'sale_price' not in df_conf.columns:
                logger.info(f"{diag_base} -> ไม่มีคอลัมน์ sku/sale_price")
                return ""
            if 'admin_selection' not in df_conf.columns:
                logger.info(f"{diag_base} -> ไม่มีคอลัมน์ admin_selection")
                return ""
            sku_clean = str(sku).strip().upper()
            try:
                target_price = float(platform_price)
            except Exception:
                logger.info(f"{diag_base} -> ราคาแปลงเป็นตัวเลขไม่ได้")
                return ""
            sku_m = (df_conf['sku'].astype(str).str.strip().str.upper() == sku_clean)
            try:
                price_m = ((pd.to_numeric(df_conf['sale_price'], errors='coerce') - target_price).abs() <= 0.05)
            except Exception:
                logger.info(f"{diag_base} -> เทียบราคาไม่ได้")
                return ""
            matched = df_conf[sku_m & price_m]
            if matched.empty:
                logger.info(f"{diag_base} -> ไม่มีแถว sku+ราคาตรง (sku ในไฟล์={int(sku_m.sum())})")
                return ""

            current_mp = ""
            try:
                if hasattr(self.app, 'marketplace_target') and hasattr(self.app.marketplace_target, 'get'):
                    current_mp = str(self.app.marketplace_target.get() or '').strip().upper()
                elif hasattr(self, 'main_app') and hasattr(self.main_app, 'marketplace_target') and hasattr(self.main_app.marketplace_target, 'get'):
                    current_mp = str(self.main_app.marketplace_target.get() or '').strip().upper()
            except Exception:
                current_mp = ""

            if current_mp and 'marketplace' in matched.columns:
                exact_m = matched[matched['marketplace'].astype(str).str.strip().str.upper() == current_mp]
                if not exact_m.empty:
                    matched = exact_m

            # หลาย source (GAS + Local) อาจมีหลายแถว cho SKU+ราคาเดียวกัน:
            # เลือกแถวแรกที่มี admin_selection ไม่ว่าง (กันแถว GAS เก่าที่ว่างบังแถว Local ที่ Admin เพิ่งกรอก)
            for _, row in matched.iterrows():
                admin_pick = str(row.get('admin_selection', '') or '').strip()
                if not admin_pick or admin_pick.lower() in ('nan', 'none', '<na>', 'null', '-', ''):
                    continue
                status_val = str(row.get('status', '') or '').strip().upper()
                if status_val in ('REJECTED', 'REJECT', 'CANCELLED', 'CANCEL', 'VOID', 'CLOSED', 'DISABLED'):
                    continue
                # Normalize tokens (รองรับคั่นด้วย comma/space) คงลำดับเดิม
                tokens = [t.strip().upper() for part in admin_pick.split(',') for t in part.split() if t.strip()]
                tokens = [t for t in tokens if t and t.lower() not in ('nan', 'none', '-')]
                if tokens:
                    logger.info(f"{diag_base} -> ใช้ admin_selection={' '.join(tokens)}")
                    return " ".join(tokens)
            logger.info(f"{diag_base} -> แถวตรงแต่ admin_selection ว่างหรือสถานะถูกยกเลิก (แถว={len(matched)})")
            return ""
        except Exception as ex:
            logger.error(f"[Admin Override] Error reading conflict_resolver: {ex}")
            return ""

    def _lookup_oc_dc_for_pattern(self, sku: str, platform_price: float, cp_string: str) -> tuple:
        """
        หา oc_amount/dc_amount จาก cp_data.xlsx สำหรับสูตร (SKU + ราคา + ชุดคูปองตรงกันเป๊ะ).
        ใช้ประกอบ Admin Override: pattern ที่ Admin สั่งอาจต้อง OC/DC ด้วย ไม่ใช่แค่คูปอง.
        ไม่เจอแบบตรงกันเป๊ะ -> ส่งกลับ ("", "") (ไม่เดา ไม่หยิบสูตรอื่นมาปน).
        """
        try:
            df = getattr(self.app, 'cp_df', None) if hasattr(self, 'app') else None
            if df is None or df.empty:
                return "", ""
            sku_clean = str(sku).strip().upper()
            try:
                target = float(platform_price)
            except Exception:
                return "", ""
            want = canonical_cp_pattern(cp_string)
            if not want:
                return "", ""
            if 'sku' not in df.columns or 'sale_price' not in df.columns:
                return "", ""
            m = (df['sku'].astype(str).str.strip().str.upper() == sku_clean) & (
                (pd.to_numeric(df['sale_price'], errors='coerce') - target).abs() <= 0.05)
            sub = df[m]
            if sub.empty:
                return "", ""
            for _, row in sub.iterrows():
                hit = False
                for col in ('cp_name', 'suggested_cp'):
                    if col in df.columns:
                        v = canonical_cp_pattern(row.get(col, ''))
                        if v and v == want:
                            hit = True
                            break
                if not hit:
                    continue
                oc = str(row.get('oc_amount', '') or '').strip() if 'oc_amount' in df.columns else ""
                dc = str(row.get('dc_amount', '') or '').strip() if 'dc_amount' in df.columns else ""
                if oc.lower() in ('nan', 'none', '<na>', 'null', '-', ''):
                    oc = ""
                if dc.lower() in ('nan', 'none', '<na>', 'null', '-', ''):
                    dc = ""
                return oc, dc
            return "", ""
        except Exception:
            return "", ""
        except Exception as ex:
            print(f"[Admin Override] Error reading conflict_resolver: {ex}")
            return ""

    def add_missing_cp_to_excel(
        self,
        sku_key: str,
        expected_price: float,
        suggested_cp: str = "",
        start_date: Any = None,
        end_date: Any = None,
        remark: str = "",
        oc_amount: str = "",
        dc_amount: str = "",
        cp_name: str = "",
        pattern_discount: Any = None,
        coupon_cash: Any = None,
        coupon_disc: Any = None,
        suggested_oc_amount: str = "",
        suggested_dc_amount: str = "",
        **kwargs
    ) -> None:
        """
        บันทึก SKU และราคาที่ยังไม่มี CP หรือเป็นสูตร Pattern ใหม่ลงไฟล์ Excel
        โดยแยก Pattern แต่ละสูตร (คูปองต่างกัน หรือ OC/DC ต่างกัน) ออกเป็นคนละแถวอย่างชัดเจน
        ไม่เขียนทับแถวเดิมที่มีคูปองหรือการปรับราคาคนละแบบ และไม่นำค่า oc_amount/dc_amount ของสูตรเดิมมาปนเปื้อน
        หมายเหตุ: sale_price ทุกแถวในรอบ conflict เดียวกันจะเท่ากันโดยออกแบบ (ทุก pattern
        ทำราคาเป้าหมายเดียวกันได้) — ส่วนลดของแต่ละ pattern ดูที่คอลัมน์ pattern_discount /
        couponDetailCash / couponDetailDisc แทน
        """
        # รองรับ caller ที่ส่งผ่าน kwargs (เช่น _record_missing_cp_with_dates)
        if pattern_discount is None and "pattern_discount" in kwargs:
            pattern_discount = kwargs.get("pattern_discount")
        if coupon_cash is None and "coupon_cash" in kwargs:
            coupon_cash = kwargs.get("coupon_cash")
        if coupon_disc is None and "coupon_disc" in kwargs:
            coupon_disc = kwargs.get("coupon_disc")
        if not suggested_oc_amount and "suggested_oc_amount" in kwargs:
            suggested_oc_amount = kwargs.get("suggested_oc_amount") or ""
        if not suggested_dc_amount and "suggested_dc_amount" in kwargs:
            suggested_dc_amount = kwargs.get("suggested_dc_amount") or ""
        if not suggested_oc_amount and "suggested_oc" in kwargs:
            suggested_oc_amount = kwargs.get("suggested_oc") or ""
        if not suggested_dc_amount and "suggested_dc" in kwargs:
            suggested_dc_amount = kwargs.get("suggested_dc") or ""
        # alias จาก dict ของ candidate (find_all_matching_coupons_on_smco)
        if pattern_discount is None and "discount" in kwargs:
            pattern_discount = kwargs.get("discount")
        if coupon_cash is None and "couponDetailCash" in kwargs:
            coupon_cash = kwargs.get("couponDetailCash")
        if coupon_disc is None and "couponDetailDisc" in kwargs:
            coupon_disc = kwargs.get("couponDetailDisc")
        try:
            excel_path = getattr(self.app, 'cp_table_location', '')
            if not excel_path or not os.path.exists(excel_path):
                base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
                for cand in [
                    os.path.join(base_dir, "tables", "cp_data.xlsx"),
                    os.path.join(base_dir, "assets", "tables", "cp_data.xlsx")
                ]:
                    if os.path.exists(cand):
                        excel_path = cand
                        if hasattr(self.app, 'cp_table_location') and not self.app.cp_table_location:
                            self.app.cp_table_location = cand
                        break

            if not excel_path or not os.path.exists(excel_path):
                return

            if not hasattr(self, '_dual_cp_loader') or self._dual_cp_loader is None:
                try:
                    from functions.pos.cp_data_loader import DualSourceCPLoader, DEFAULT_GAS_URL
                    self._dual_cp_loader = DualSourceCPLoader(
                        gas_url=getattr(self.app, 'cp_gas_url', None) or DEFAULT_GAS_URL,
                        local_excel_path=excel_path,
                        enable_gas_sync=self._is_gas_sync_enabled()
                    )
                except Exception:
                    self._dual_cp_loader = None
            elif excel_path and self._dual_cp_loader.local_excel_path != excel_path:
                self._dual_cp_loader.local_excel_path = excel_path

            self._sync_dual_loader_gas_flag()

            try:
                df = pd.read_excel(excel_path)
                df = df.loc[:, ~df.columns.duplicated(keep='first')]
                df = df.loc[:, [c for c in df.columns if not str(c).lower().startswith('unnamed')]]
                df = df.reset_index(drop=True)
            except Exception as read_err:
                print(f"[add_missing_cp_to_excel] Error reading excel: {read_err}")
                return

            suggested_cols = [
                'marketplace',
                'suggested_cp',
                'suggested_usage_start_date',
                'suggested_usage_end_date',
                'suggested_remark',
                'suggested_oc_amount',
                'suggested_dc_amount'
            ]
            for col in suggested_cols:
                if col not in df.columns:
                    df[col] = ""

            for col in ['marketplace', 'oc_amount', 'dc_amount', 'cp_name', 'last_updated']:
                if col not in df.columns:
                    df[col] = ""

            # คอลัมน์ส่วนลดราย pattern (เพิ่มแบบไม่ทำลายไฟล์เก่า — ไฟล์เดิมไม่มีคอลัมน์นี้ก็แค่สร้างใหม่ว่างๆ)
            for col in ['pattern_discount', 'couponDetailCash', 'couponDetailDisc']:
                if col not in df.columns:
                    df[col] = ""

            def _num_or_empty(v: Any) -> Any:
                if v is None:
                    return ""
                try:
                    s = str(v).strip()
                    if not s or s.lower() in ('nan', 'none', '<na>', 'null', '-'):
                        return ""
                    return float(s.replace(',', ''))
                except Exception:
                    return ""

            pat_disc_val = _num_or_empty(pattern_discount)
            pat_cash_val = _num_or_empty(coupon_cash)
            pat_disc_split_val = _num_or_empty(coupon_disc)

            now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            start_str = format_smart_datetime_str(start_date) if start_date else ""
            end_str = format_smart_datetime_str(end_date) if end_date else ""
            remark_str = str(remark or "").strip()

            # Sanitize remark: if remark contains target price contradicting expected_price, discard/clear it
            if remark_str and expected_price is not None:
                if "," in remark_str:
                    parts = [p.strip() for p in remark_str.split(",") if p.strip()]
                    has_match = any(
                        extract_target_price_from_text(p) is not None
                        and abs(extract_target_price_from_text(p) - float(expected_price)) <= 0.05
                        for p in parts
                    )
                    has_any_price = any(extract_target_price_from_text(p) is not None for p in parts)
                    if has_any_price and not has_match:
                        kept = [p for p in parts if extract_target_price_from_text(p) is None or abs(extract_target_price_from_text(p) - float(expected_price)) <= 0.05]
                        remark_str = ", ".join(kept)
                else:
                    rem_price = extract_target_price_from_text(remark_str)
                    if rem_price is not None and abs(rem_price - float(expected_price)) > 1.0:
                        remark_str = ""

            sku_clean = str(sku_key).strip().upper()
            target_cp = str(suggested_cp or cp_name or "").strip().upper()
            target_oc = str(oc_amount or "").strip()
            if target_oc.lower() in ('nan', 'none', '<na>', 'null', '-'):
                target_oc = ""
            target_dc = str(dc_amount or "").strip()
            if target_dc.lower() in ('nan', 'none', '<na>', 'null', '-'):
                target_dc = ""
            target_sugg_oc = str(suggested_oc_amount or "").strip()
            if target_sugg_oc.lower() in ('nan', 'none', '<na>', 'null', '-'):
                target_sugg_oc = ""
            target_sugg_dc = str(suggested_dc_amount or "").strip()
            if target_sugg_dc.lower() in ('nan', 'none', '<na>', 'null', '-'):
                target_sugg_dc = ""

            # ป้องกันกรณีบันทึกแถวที่เป็น suggestion เท่านั้น (cp_name ว่าง)
            # ยอด OC/DC ต้องถูกโอนมาเป็น suggested_oc_amount/suggested_dc_amount และไม่ให้ค้างในช่องจริง
            if not cp_name:
                if target_oc and not target_sugg_oc:
                    target_sugg_oc = target_oc
                    target_oc = ""
                elif target_oc:
                    target_oc = ""
                if target_dc and not target_sugg_dc:
                    target_sugg_dc = target_dc
                    target_dc = ""
                elif target_dc:
                    target_dc = ""

            current_mp = ""
            try:
                if hasattr(self.app, 'marketplace_target') and hasattr(self.app.marketplace_target, 'get'):
                    current_mp = str(self.app.marketplace_target.get() or '').strip().upper()
                elif hasattr(self, 'main_app') and hasattr(self.main_app, 'marketplace_target') and hasattr(self.main_app.marketplace_target, 'get'):
                    current_mp = str(self.main_app.marketplace_target.get() or '').strip().upper()
            except Exception:
                current_mp = ""

            # หาแถวที่ตรงกับ SKU และ Sale Price เดียวกัน (และตรงกับ Marketplace ถ้ามี)
            sku_price_mask = (df['sku'].astype(str).str.strip().str.upper() == sku_clean) & ((pd.to_numeric(df['sale_price'], errors='coerce') - expected_price).abs() <= 0.05)
            if current_mp and 'marketplace' in df.columns:
                mp_mask = (df['marketplace'].astype(str).str.strip().str.upper() == current_mp)
                if (sku_price_mask & mp_mask).any():
                    sku_price_mask = sku_price_mask & mp_mask
            
            # ตรวจสอบว่าในบรรดาแถวที่ตรง SKU และราคา มีแถวใดที่เป็น Recipe Pattern เดียวกันหรือไม่
            pattern_match_idx = None
            if sku_price_mask.any():
                for idx in df[sku_price_mask].index:
                    row = df.loc[idx]
                    r_cp = str(row.get('cp_name', '') or '').strip().upper()
                    if r_cp.lower() in ('nan', 'none', '<na>', 'null', '-'):
                        r_cp = ""
                    r_sugg_cp = str(row.get('suggested_cp', '') or '').strip().upper()
                    if r_sugg_cp.lower() in ('nan', 'none', '<na>', 'null', '-'):
                        r_sugg_cp = ""
                    r_oc = str(row.get('oc_amount', '') or '').strip()
                    if r_oc.lower() in ('nan', 'none', '<na>', 'null', '-'):
                        r_oc = ""
                    if r_oc.endswith('.0') and r_oc[:-2].isdigit():
                        r_oc = r_oc[:-2]
                    r_dc = str(row.get('dc_amount', '') or '').strip()
                    if r_dc.lower() in ('nan', 'none', '<na>', 'null', '-'):
                        r_dc = ""
                    if r_dc.endswith('.0') and r_dc[:-2].isdigit():
                        r_dc = r_dc[:-2]
                    r_sugg_oc = str(row.get('suggested_oc_amount', '') or '').strip() if 'suggested_oc_amount' in df.columns else ""
                    if r_sugg_oc.lower() in ('nan', 'none', '<na>', 'null', '-'):
                        r_sugg_oc = ""
                    r_sugg_dc = str(row.get('suggested_dc_amount', '') or '').strip() if 'suggested_dc_amount' in df.columns else ""
                    if r_sugg_dc.lower() in ('nan', 'none', '<na>', 'null', '-'):
                        r_sugg_dc = ""

                    # กรณีที่ 1: แถวเดิมเป็น Placeholder เปล่า (ไม่มีทั้ง cp_name, suggested_cp, oc_amount, dc_amount)
                    is_placeholder = (not r_cp and not r_sugg_cp and not r_oc and not r_dc and not r_sugg_oc and not r_sugg_dc)

                    # กรณีที่ 2: เป็น Recipe Pattern เดียวกัน (คูปองตรงกันแบบไม่สนลำดับ และการปรับราคา OC/DC ตรงกันแบบไม่สนลำดับ)
                    # 'DC2609280008 CP2610100001' == 'CP2610100001 DC2609280008'
                    is_same_cp = bool(
                        canonical_cp_pattern(target_cp)
                        and (canonical_cp_pattern(r_cp) == canonical_cp_pattern(target_cp)
                             or canonical_cp_pattern(r_sugg_cp) == canonical_cp_pattern(target_cp))
                    )
                    # ถ้าไม่มีคูปองเลย (pure OC/DC suggest) ให้ถือว่า cp ตรงกัน เพื่อเทียบด้วย OC/DC อย่างเดียว
                    if not canonical_cp_pattern(target_cp) and not canonical_cp_pattern(r_cp) and not canonical_cp_pattern(r_sugg_cp):
                        is_same_cp = True
                    is_same_adj = (canonical_adj_pattern(r_oc) == canonical_adj_pattern(target_oc)
                                   and canonical_adj_pattern(r_dc) == canonical_adj_pattern(target_dc)
                                   and canonical_adj_pattern(r_sugg_oc) == canonical_adj_pattern(target_sugg_oc)
                                   and canonical_adj_pattern(r_sugg_dc) == canonical_adj_pattern(target_sugg_dc))

                    # กรณีที่ 3: แถวเดิมเป็นแถวที่แจ้งว่า "ไม่มี pattern" สำหรับราคานี้
                    # และการบันทึกรอบนี้ก็เป็นการแจ้งเตือนว่า "ไม่มี pattern" เหมือนกัน (หรือไม่มีการระบุ suggested_cp)
                    is_no_pattern_match = False
                    if (not target_cp and not target_oc and not target_dc) or ("ไม่มี pattern" in remark_str):
                        row_rem = str(row.get('suggested_remark', '') or '')
                        if "ไม่มี pattern" in row_rem or is_placeholder:
                            is_no_pattern_match = True

                    if is_placeholder or is_no_pattern_match or (is_same_cp and is_same_adj):
                        pattern_match_idx = idx
                        break

            if pattern_match_idx is not None:
                # พบแถวที่เป็น Pattern เดียวกัน: อัปเดตแถวนี้และย้ายไปต่อท้ายสุด (Move to Bottom)
                matched_row = df.loc[[pattern_match_idx]].copy()
                if current_mp and 'marketplace' in matched_row.columns:
                    matched_row['marketplace'] = current_mp
                if "ไม่มี pattern" in remark_str or (not target_cp and not target_oc and not target_dc and not target_sugg_oc and not target_sugg_dc):
                    matched_row['suggested_cp'] = ""
                    matched_row['suggested_usage_start_date'] = ""
                    matched_row['suggested_usage_end_date'] = ""
                else:
                    if suggested_cp:
                        matched_row['suggested_cp'] = suggested_cp
                    if start_str:
                        matched_row['suggested_usage_start_date'] = start_str
                    if end_str:
                        matched_row['suggested_usage_end_date'] = end_str
                
                existing_rem = str(matched_row['suggested_remark'].iloc[0] or "").strip()
                existing_rem_price = extract_target_price_from_text(existing_rem)
                if remark_str:
                    matched_row['suggested_remark'] = remark_str
                elif existing_rem_price is not None and abs(existing_rem_price - float(expected_price)) > 1.0:
                    matched_row['suggested_remark'] = ""
                if pat_disc_val != "":
                    matched_row['pattern_discount'] = pat_disc_val
                if pat_cash_val != "":
                    matched_row['couponDetailCash'] = pat_cash_val
                if pat_disc_split_val != "":
                    matched_row['couponDetailDisc'] = pat_disc_split_val
                if target_sugg_oc:
                    matched_row['suggested_oc_amount'] = target_sugg_oc
                if target_sugg_dc:
                    matched_row['suggested_dc_amount'] = target_sugg_dc
                matched_row['last_updated'] = now_str
                
                df_without_old = df.drop(index=pattern_match_idx)
                df_combined = pd.concat([df_without_old, matched_row], ignore_index=True)
            else:
                # เป็น Recipe Pattern ใหม่ (คนละคูปอง หรือคนละ OC/DC): แยกบันทึกเป็นแถวใหม่ชัดเจน ไม่เขียนทับแถวเดิม
                new_row = {
                    'sku': sku_key,
                    'sale_price': expected_price,
                    'cp_name': cp_name,
                    'suggested_cp': suggested_cp,
                    'suggested_usage_start_date': start_str,
                    'suggested_usage_end_date': end_str,
                    'suggested_remark': remark_str,
                    'oc_amount': target_oc,
                    'dc_amount': target_dc,
                    'suggested_oc_amount': target_sugg_oc,
                    'suggested_dc_amount': target_sugg_dc,
                    'pattern_discount': pat_disc_val,
                    'couponDetailCash': pat_cash_val,
                    'couponDetailDisc': pat_disc_split_val,
                    'last_updated': now_str
                }
                new_df = pd.DataFrame([new_row]).reindex(columns=df.columns, fill_value="")
                df_combined = pd.concat([df, new_df], ignore_index=True)

            _write_first_sheet_keep_others(excel_path, df_combined)
            format_cp_excel(excel_path)

            if os.path.exists(excel_path):
                try:
                    self.app._cp_last_mtime = os.path.getmtime(excel_path)
                except Exception:
                    pass

            date_info = f" [{start_str} - {end_str}]" if (start_str or end_str) else ""
            rem_info = f" (Remark: {remark_str})" if remark_str else ""
            log_sugg = f" (แนะนำ: {suggested_cp}{date_info}{rem_info})" if suggested_cp else ""
            adj_info = f" (OC: {target_oc})" if target_oc else (f" (DC: {target_dc})" if target_dc else "")
            if not adj_info:
                adj_info = f" (แนะนำ OC: {target_sugg_oc})" if target_sugg_oc else (f" (แนะนำ DC: {target_sugg_dc})" if target_sugg_dc else "")
            action_label = "อัปเดต" if pattern_match_idx is not None else "เพิ่ม Pattern ใหม่"
            self.app.update_log(
                f"💾 {action_label} SKU: {sku_key} (ราคาเป้าหมาย: {expected_price}){log_sugg}{adj_info} ใน CP Data เรียบร้อยแล้ว"
            )

            if self.app.cp_df is not None:
                for col in suggested_cols:
                    if col not in self.app.cp_df.columns:
                        self.app.cp_df[col] = ""
                for col in ['oc_amount', 'dc_amount', 'cp_name', 'last_updated', 'pattern_discount', 'couponDetailCash', 'couponDetailDisc']:
                    if col not in self.app.cp_df.columns:
                        self.app.cp_df[col] = ""

                app_sku_price_mask = (self.app.cp_df['sku'].astype(str).str.strip().str.upper() == sku_clean) & ((pd.to_numeric(self.app.cp_df['sale_price'], errors='coerce') - expected_price).abs() <= 0.05)
                app_pattern_match_idx = None
                if app_sku_price_mask.any():
                    for idx in self.app.cp_df[app_sku_price_mask].index:
                        row = self.app.cp_df.loc[idx]
                        r_cp = str(row.get('cp_name', '') or '').strip().upper()
                        if r_cp.lower() in ('nan', 'none', '<na>', 'null', '-'):
                            r_cp = ""
                        r_sugg_cp = str(row.get('suggested_cp', '') or '').strip().upper()
                        if r_sugg_cp.lower() in ('nan', 'none', '<na>', 'null', '-'):
                            r_sugg_cp = ""
                        r_oc = str(row.get('oc_amount', '') or '').strip()
                        if r_oc.lower() in ('nan', 'none', '<na>', 'null', '-'):
                            r_oc = ""
                        if r_oc.endswith('.0') and r_oc[:-2].isdigit():
                            r_oc = r_oc[:-2]
                        r_dc = str(row.get('dc_amount', '') or '').strip()
                        if r_dc.lower() in ('nan', 'none', '<na>', 'null', '-'):
                            r_dc = ""
                        if r_dc.endswith('.0') and r_dc[:-2].isdigit():
                            r_dc = r_dc[:-2]
                        r_sugg_oc = str(row.get('suggested_oc_amount', '') or '').strip() if 'suggested_oc_amount' in self.app.cp_df.columns else ""
                        if r_sugg_oc.lower() in ('nan', 'none', '<na>', 'null', '-'):
                            r_sugg_oc = ""
                        r_sugg_dc = str(row.get('suggested_dc_amount', '') or '').strip() if 'suggested_dc_amount' in self.app.cp_df.columns else ""
                        if r_sugg_dc.lower() in ('nan', 'none', '<na>', 'null', '-'):
                            r_sugg_dc = ""

                        is_placeholder = (not r_cp and not r_sugg_cp and not r_oc and not r_dc and not r_sugg_oc and not r_sugg_dc)
                        is_same_cp = bool(
                            canonical_cp_pattern(target_cp)
                            and (canonical_cp_pattern(r_cp) == canonical_cp_pattern(target_cp)
                                 or canonical_cp_pattern(r_sugg_cp) == canonical_cp_pattern(target_cp))
                        )
                        if not canonical_cp_pattern(target_cp) and not canonical_cp_pattern(r_cp) and not canonical_cp_pattern(r_sugg_cp):
                            is_same_cp = True
                        is_same_adj = (canonical_adj_pattern(r_oc) == canonical_adj_pattern(target_oc)
                                       and canonical_adj_pattern(r_dc) == canonical_adj_pattern(target_dc)
                                       and canonical_adj_pattern(r_sugg_oc) == canonical_adj_pattern(target_sugg_oc)
                                       and canonical_adj_pattern(r_sugg_dc) == canonical_adj_pattern(target_sugg_dc))
                        if is_placeholder or (is_same_cp and is_same_adj):
                            app_pattern_match_idx = idx
                            break

                if app_pattern_match_idx is not None:
                    app_rows = self.app.cp_df.loc[[app_pattern_match_idx]].copy()
                    if suggested_cp:
                        app_rows['suggested_cp'] = suggested_cp
                    if start_str:
                        app_rows['suggested_usage_start_date'] = start_str
                    if end_str:
                        app_rows['suggested_usage_end_date'] = end_str
                    app_existing_rem = str(app_rows['suggested_remark'].iloc[0] or "").strip()
                    app_rem_price = extract_target_price_from_text(app_existing_rem)
                    if remark_str:
                        app_rows['suggested_remark'] = remark_str
                    elif app_rem_price is not None and abs(app_rem_price - float(expected_price)) > 1.0:
                        app_rows['suggested_remark'] = ""
                    if pat_disc_val != "":
                        app_rows['pattern_discount'] = pat_disc_val
                    if pat_cash_val != "":
                        app_rows['couponDetailCash'] = pat_cash_val
                    if pat_disc_split_val != "":
                        app_rows['couponDetailDisc'] = pat_disc_split_val
                    if target_sugg_oc:
                        app_rows['suggested_oc_amount'] = target_sugg_oc
                    if target_sugg_dc:
                        app_rows['suggested_dc_amount'] = target_sugg_dc
                    app_rows['last_updated'] = now_str
                    self.app.cp_df = pd.concat([self.app.cp_df.drop(index=app_pattern_match_idx), app_rows], ignore_index=True)
                else:
                    new_df_copy = pd.DataFrame([{
                        'sku': sku_key,
                        'marketplace': current_mp,
                        'sale_price': expected_price,
                        'cp_name': cp_name,
                        'suggested_cp': suggested_cp,
                        'suggested_usage_start_date': start_str,
                        'suggested_usage_end_date': end_str,
                        'suggested_remark': remark_str,
                        'oc_amount': target_oc,
                        'dc_amount': target_dc,
                        'suggested_oc_amount': target_sugg_oc,
                        'suggested_dc_amount': target_sugg_dc,
                        'pattern_discount': pat_disc_val,
                        'couponDetailCash': pat_cash_val,
                        'couponDetailDisc': pat_disc_split_val,
                        'last_updated': now_str
                    }]).reindex(columns=self.app.cp_df.columns, fill_value="")
                    self.app.cp_df = pd.concat([self.app.cp_df, new_df_copy], ignore_index=True)

            # ส่งข้อมูลขึ้น Google Sheet ในเบื้องหลัง (ถ้าเชื่อมต่อ GAS ไว้)
            try:
                if hasattr(self, '_dual_cp_loader') and self._dual_cp_loader:
                    cur_sugg_cp = str(suggested_cp or "").strip()
                    cur_start = start_str
                    cur_end = end_str
                    cur_rem = remark_str
                    if pattern_match_idx is not None and 'matched_row' in locals():
                        if not cur_sugg_cp and 'suggested_cp' in matched_row.columns:
                            cur_sugg_cp = str(matched_row['suggested_cp'].iloc[0] or "").strip()
                        if not cur_start and 'suggested_usage_start_date' in matched_row.columns and pd.notna(matched_row['suggested_usage_start_date'].iloc[0]):
                            cur_start = str(matched_row['suggested_usage_start_date'].iloc[0]).strip()
                        if not cur_end and 'suggested_usage_end_date' in matched_row.columns and pd.notna(matched_row['suggested_usage_end_date'].iloc[0]):
                            cur_end = str(matched_row['suggested_usage_end_date'].iloc[0]).strip()
                        if 'suggested_remark' in matched_row.columns:
                            cur_rem = str(matched_row['suggested_remark'].iloc[0] or "").strip()

                    gas_remark = cur_rem if cur_rem else "-"
                    payload = {
                        "sku": sku_clean,
                        "marketplace": current_mp,
                        "sale_price": float(expected_price),
                        "expected_price": float(expected_price),
                        "suggested_cp": cur_sugg_cp,
                        "suggested_usage_start_date": cur_start,
                        "suggested_usage_end_date": cur_end,
                        "suggested_remark": gas_remark,
                        "oc_amount": target_oc,
                        "dc_amount": target_dc,
                        "suggested_oc_amount": target_sugg_oc,
                        "suggested_dc_amount": target_sugg_dc,
                        "pattern_discount": pat_disc_val,
                        "couponDetailCash": pat_cash_val,
                        "couponDetailDisc": pat_disc_split_val,
                        "last_updated": now_str
                    }
                    if cp_name:
                        payload["cp_name"] = str(cp_name).strip()

                    if pattern_match_idx is not None and 'matched_row' in locals():
                        old_row = matched_row.iloc[0]
                        for c in ['cp_name', 'usage_start_date', 'usage_end_date', 'addtion_cp', 'couponDetailCash', 'couponDetailDisc', 'last_order_id', 'last_used_cp', 'last_actual_price', 'last_adjustment_method']:
                            if c in old_row and pd.notna(old_row[c]) and str(old_row[c]).strip() and c not in payload:
                                payload[c] = str(old_row[c]).strip()
                    self._dual_cp_loader.push_record_to_gas(payload)
            except Exception as gas_err:
                print(f"[add_missing_cp_to_excel] Optional GAS push skipped: {gas_err}")

        except Exception as err:
            print(f"[add_missing_cp_to_excel] Error appending row: {err}")

    def _record_missing_cp_with_dates(
        self,
        sku_key: str,
        expected_price: float,
        suggested_cp_code: str = "",
        sugg_info: Optional[dict] = None,
        oc_amount: str = "",
        dc_amount: str = "",
        cp_name: str = "",
        start_date: Any = None,
        end_date: Any = None,
        remark: str = "",
        pattern_discount: Any = None,
        coupon_cash: Any = None,
        coupon_disc: Any = None,
        suggested_oc_amount: str = "",
        suggested_dc_amount: str = "",
        order_date: Any = None
    ) -> None:
        """บันทึก SKU ที่ยังไม่มี CP ลงไฟล์ Excel พร้อมวันที่ และ Remark ถ้ามีข้อมูล sugg_info โดยรักษาความถูกต้องของแต่ละ Pattern"""
        kwargs = {"suggested_cp": suggested_cp_code}
        if cp_name:
            kwargs["cp_name"] = cp_name
            if oc_amount:
                kwargs["oc_amount"] = oc_amount
            if dc_amount:
                kwargs["dc_amount"] = dc_amount
        else:
            # หากเป็นการแนะนำ (cp_name ว่าง) ยอดปรับราคา OC/DC ต้องถูกเก็บไว้ที่ช่องแนะนำเสมอ ห้ามลงช่องจริง
            if oc_amount and not suggested_oc_amount:
                suggested_oc_amount = oc_amount
            if dc_amount and not suggested_dc_amount:
                suggested_dc_amount = dc_amount

        if suggested_oc_amount:
            kwargs["suggested_oc_amount"] = suggested_oc_amount
        if suggested_dc_amount:
            kwargs["suggested_dc_amount"] = suggested_dc_amount

        if sugg_info:
            if sugg_info.get("suggested_start_date") or sugg_info.get("start_date"):
                kwargs["start_date"] = sugg_info.get("suggested_start_date") or sugg_info.get("start_date")
            if sugg_info.get("suggested_end_date") or sugg_info.get("end_date"):
                kwargs["end_date"] = sugg_info.get("suggested_end_date") or sugg_info.get("end_date")
            if sugg_info.get("suggested_remark") or sugg_info.get("remark"):
                kwargs["remark"] = sugg_info.get("suggested_remark") or sugg_info.get("remark")
            
            s_oc = sugg_info.get("suggested_oc_amount") or sugg_info.get("suggested_oc")
            s_dc = sugg_info.get("suggested_dc_amount") or sugg_info.get("suggested_dc")
            if not cp_name:
                s_oc = s_oc or sugg_info.get("oc_amount")
                s_dc = s_dc or sugg_info.get("dc_amount")
                if s_oc and "suggested_oc_amount" not in kwargs:
                    kwargs["suggested_oc_amount"] = str(s_oc)
                if s_dc and "suggested_dc_amount" not in kwargs:
                    kwargs["suggested_dc_amount"] = str(s_dc)
            else:
                if sugg_info.get("oc_amount") and not oc_amount:
                    kwargs["oc_amount"] = sugg_info["oc_amount"]
                if sugg_info.get("dc_amount") and not dc_amount:
                    kwargs["dc_amount"] = sugg_info["dc_amount"]
                if s_oc and "suggested_oc_amount" not in kwargs:
                    kwargs["suggested_oc_amount"] = str(s_oc)
                if s_dc and "suggested_dc_amount" not in kwargs:
                    kwargs["suggested_dc_amount"] = str(s_dc)
        if start_date and "start_date" not in kwargs:
            kwargs["start_date"] = start_date
        if end_date and "end_date" not in kwargs:
            kwargs["end_date"] = end_date
        if remark and "remark" not in kwargs:
            kwargs["remark"] = remark
        # ส่งต่อส่วนลดราย pattern (ถ้ามี) เพื่อให้แต่ละแถวเห็นยอดของตัวเอง
        if pattern_discount is not None:
            kwargs["pattern_discount"] = pattern_discount
        elif sugg_info and sugg_info.get("pattern_discount") is not None:
            kwargs["pattern_discount"] = sugg_info.get("pattern_discount")
        elif sugg_info and sugg_info.get("total_discount") is not None:
            kwargs["pattern_discount"] = sugg_info.get("total_discount")
        elif sugg_info and sugg_info.get("discount") is not None:
            kwargs["pattern_discount"] = sugg_info.get("discount")
        if coupon_cash is not None:
            kwargs["coupon_cash"] = coupon_cash
        elif sugg_info and sugg_info.get("couponDetailCash") is not None:
            kwargs["coupon_cash"] = sugg_info.get("couponDetailCash")
        if coupon_disc is not None:
            kwargs["coupon_disc"] = coupon_disc
        elif sugg_info and sugg_info.get("couponDetailDisc") is not None:
            kwargs["coupon_disc"] = sugg_info.get("couponDetailDisc")

        # ถ้าไม่มี remark และไม่พบคูปองที่จับคู่ได้ ให้บันทึก remark แจ้งว่าไม่มี pattern พร้อมระบุจำนวน cp/dc ที่พบบนหน้าจอ
        if not kwargs.get("remark") and not suggested_cp_code:
            cp_dc_count = len([c for c in getattr(self, 'last_scanned_smco_coupon_details', []) if c.get('code') and not str(c['code']).strip().upper().startswith('IS')])
            kwargs["remark"] = f"ไม่มี pattern, cp/dcที่พบ: {cp_dc_count} อัน"

        # Guard คู่ยืม remark: suggested_cp หลายใบ (เช่น "CP2609300041 CP2610070014")
        # ที่อ้าง sale_price จาก remark ของใบเดียว (10430 vs 10238) — เลขจริงคือ
        # base-(discA+discB) ไม่ใช่ราคาของใบเดียว (12300-3872=8428 ไม่ใช่ 10238)
        # แถวคู่แบบนี้เป็นแถวพิษ ห้ามบันทึก ให้แยกบันทึกเฉพาะใบที่ remark ตรงแทน
        # (ใบเดียวพวกนั้นทำราคาเป้าหมายได้จริงตาม remark ของมัน)
        # หมายเหตุ: ใช้เฉพาะขา suggest (cp_name ว่าง, ไม่มี OC/DC) ไม่แตะแถวบันทึก
        # การใช้จริง (AUTO_LEARN ซึ่งมี cp_name/ราคาจริงบน POS เป็นพยาน)
        if suggested_cp_code and not oc_amount and not dc_amount and not cp_name:
            _singles = self._split_borrowed_remark_pair(suggested_cp_code, expected_price)
            if _singles:
                for _s in _singles:
                    _rem, _sdt, _edt = self.resolve_multi_coupon_info(
                        _s, expected_price=expected_price, sku=sku_key
                    )
                    _s_disc = None
                    try:
                        for _d in list(getattr(self, 'last_scanned_smco_coupon_details', []) or []):
                            if isinstance(_d, dict) and str(_d.get('code', '')).strip().upper() == _s:
                                _s_disc = _d.get('discount')
                                break
                    except Exception:
                        pass
                    self.add_missing_cp_to_excel(
                        sku_key, expected_price,
                        suggested_cp=_s,
                        start_date=_sdt, end_date=_edt,
                        remark=_rem or kwargs.get('remark', ''),
                        pattern_discount=_s_disc,
                    )
                try:
                    logger.warning(
                        f"[borrowed-remark guard] SKU {sku_key}: ข้ามบันทึกคู่ '{suggested_cp_code}' "
                        f"ด้วย sale_price {expected_price} (ยืม remark ใบเดียวมาแปะทั้งคู่) "
                        f"-> บันทึกแยกใบเดียวที่ remark ตรงแทน: {_singles}"
                    )
                    self.app.update_log(
                        f"⚠️ ข้ามบันทึกคู่ '{suggested_cp_code}' (ราคา {expected_price} เป็นของใบเดียว ไม่ใช่ทั้งคู่) "
                        f"-> บันทึกแยก {', '.join(_singles)} แทน"
                    )
                except Exception:
                    pass
                return

        # กรองวันที่สั่งซื้อของลูกค้า: หากระบุ order_date และเป็นการแนะนำ (cp_name ว่าง)
        # ตรวจสอบว่าช่วงวันครอบคลุมวันที่สั่งซื้อของลูกค้าหรือไม่ หากหมดอายุแล้วหรือยังไม่ถึงวันเริ่ม ให้ข้ามการบันทึก
        if order_date and not cp_name:
            p_order_d = parse_smart_date(order_date)
            if p_order_d:
                chk_s = parse_smart_date(kwargs.get("start_date") or start_date)
                chk_e = parse_smart_date(kwargs.get("end_date") or end_date)
                if chk_s and p_order_d < chk_s:
                    logger.info(f"⏭️ ข้ามการบันทึก {sku_key} แนะนำ [{suggested_cp_code}] ลง cp_data เพราะยังไม่ถึงวันเริ่ม ({chk_s} > {p_order_d})")
                    return
                if chk_e and p_order_d > chk_e:
                    logger.info(f"⏭️ ข้ามการบันทึก {sku_key} แนะนำ [{suggested_cp_code}] ลง cp_data เพราะหมดอายุแล้ว ({chk_e} < {p_order_d})")
                    return

        self.add_missing_cp_to_excel(sku_key, expected_price, **kwargs)

    def _split_borrowed_remark_pair(self, coupon_str: str, expected_price: Any) -> Optional[List[str]]:
        """
        ตรวจว่า coupon_str หลายใบ เป็นคู่ที่ 'ยืม' ราคา remark ของใบเดียวมาแปะทั้งชุดหรือไม่
        (เช่น A remark 10430 + B remark 10238 แล้วอ้างว่าทั้งคู่ทำ 10238)
        ถ้าใช่ -> คืนลิสต์ใบที่ remark/desc ตรงกับ expected_price (ให้บันทึกแยกใบเดียว)
        ถ้าไม่ใช่ (เช่น combo ส่วนลดล้วน 60+40 ที่รวมกันได้ตรง, หรือหาข้อมูลไม่ครบ) -> คืน None
        """
        try:
            tokens = [t.strip().upper() for t in str(coupon_str or "").replace(',', ' ').split() if t.strip()]
            if len(tokens) < 2 or expected_price is None:
                return None
            try:
                target = float(expected_price)
            except Exception:
                return None
            detail_by_code: Dict[str, dict] = {}
            for d in list(getattr(self, 'last_scanned_smco_coupon_details', []) or []):
                if isinstance(d, dict) and d.get('code'):
                    detail_by_code[str(d['code']).strip().upper()] = d
            matched: List[str] = []
            for tok in tokens:
                d = detail_by_code.get(tok)
                if not isinstance(d, dict):
                    continue
                rp = d.get('remark_target_price')
                if rp is None:
                    try:
                        rp = extract_target_price_from_text(d.get('remark', ''))
                    except Exception:
                        rp = None
                try:
                    dp = extract_target_price_from_text(d.get('desc', ''))
                except Exception:
                    dp = None
                tgt = dp if dp is not None else rp
                if tgt is not None and abs(float(tgt) - target) <= 0.05:
                    matched.append(tok)
            return matched or None
        except Exception:
            return None

    def resolve_multi_coupon_info(
        self,
        coupon_str: str,
        expected_price: Optional[float] = None,
        default_remark: str = "",
        default_start: Any = None,
        default_end: Any = None,
        sku: Optional[str] = None
    ) -> tuple[str, Any, Any]:
        """
        สำหรับกรณี SKU ที่มีค่า CP/DC หลายตัว (เช่น 'CP... DC...' หรือหลายรหัส):
        1. suggested_remark: ดึง remark ของทุก CP/DC ตามลำดับ คั่นด้วย ', '
        2. เวลา: ดูว่าตัวไหนมี suggested_usage_start_date ใหม่กว่า ถ้าเท่ากันให้เอา suggested_usage_end_date ที่สั้นกว่า
        """
        tokens = [t.strip().upper() for t in str(coupon_str or "").replace(',', ' ').split() if t.strip()]
        if not tokens:
            return default_remark, default_start, default_end

        def _scan_pm_coupons(items):
            found = []
            if isinstance(items, list):
                for it in items:
                    found.extend(_scan_pm_coupons(it))
            elif isinstance(items, dict):
                c_c = str(items.get("couponCode") or items.get("code") or "").strip().upper()
                if c_c:
                    found.append(items)
                for k in ["productCouponDetail", "coupons", "couponDetail", "couponDetails", "couponList", "productCoupons", "productCouponList", "listCoupon", "promotions"]:
                    v = items.get(k)
                    if isinstance(v, list):
                        for sub in v:
                            if isinstance(sub, dict):
                                found.append(sub)
            return found

        # ค้นหาข้อมูลคูปองแต่ละตัวจาก:
        # 1. last_scanned_smco_coupon_details (จาก Modal)
        details = list(getattr(self, 'last_scanned_smco_coupon_details', []))
        token_c_map = {}
        for d in details:
            code = str(d.get("code", "")).strip().upper()
            if code and code not in token_c_map:
                token_c_map[code] = d

        # 2. ค้นหาเพิ่มเติมจาก _product_master_cache (JSON API cache)
        if hasattr(self, '_product_master_cache') and self._product_master_cache:
            for sku_k, rec_list in self._product_master_cache.items():
                for cp_dict in _scan_pm_coupons(rec_list):
                    c_code = str(cp_dict.get("couponCode") or cp_dict.get("code") or "").strip().upper()
                    if c_code:
                        if c_code not in token_c_map:
                            token_c_map[c_code] = {
                                "code": c_code,
                                "desc": cp_dict.get("couponDesc") or cp_dict.get("desc") or "",
                                "remark": cp_dict.get("couponDetailRemark") or cp_dict.get("remark") or "",
                                "startDate": cp_dict.get("startDate") or cp_dict.get("start_date"),
                                "endDate": cp_dict.get("endDate") or cp_dict.get("end_date")
                            }
                        else:
                            exist = token_c_map[c_code]
                            if not exist.get("startDate") and (cp_dict.get("startDate") or cp_dict.get("start_date")):
                                exist["startDate"] = cp_dict.get("startDate") or cp_dict.get("start_date")
                            if not exist.get("endDate") and (cp_dict.get("endDate") or cp_dict.get("end_date")):
                                exist["endDate"] = cp_dict.get("endDate") or cp_dict.get("end_date")
                            if not exist.get("remark") and (cp_dict.get("couponDetailRemark") or cp_dict.get("remark")):
                                exist["remark"] = cp_dict.get("couponDetailRemark") or cp_dict.get("remark")

        # หากยังมี token ใดที่ไม่พบใน token_c_map และระบุ sku มา ให้ลองดึงสดจาก SMCO POS API เฉพาะ SKU ที่ยังไม่มีในแคช
        missing_tokens = [t for t in tokens if t not in token_c_map]
        if missing_tokens and sku and self.driver:
            sub_skus = [s.strip().upper() for s in str(sku).split('+') if s.strip()]
            for s in sub_skus:
                if not hasattr(self, '_product_master_cache') or not self._product_master_cache or s not in self._product_master_cache:
                    self.fetch_product_master_info(s)
            if hasattr(self, '_product_master_cache') and self._product_master_cache:
                session_ctx = self.get_smco_session_context()
                for sku_k, rec_list in self._product_master_cache.items():
                    for cp_dict in _scan_pm_coupons(rec_list):
                        if not self.is_coupon_branch_and_store_match(cp_dict, session_ctx):
                            continue
                        c_code = str(cp_dict.get("couponCode") or cp_dict.get("code") or "").strip().upper()
                        if c_code:
                            if c_code not in token_c_map:
                                token_c_map[c_code] = {
                                    "code": c_code,
                                    "desc": cp_dict.get("couponDesc") or cp_dict.get("desc") or "",
                                    "remark": cp_dict.get("couponDetailRemark") or cp_dict.get("remark") or "",
                                    "startDate": cp_dict.get("startDate") or cp_dict.get("start_date"),
                                    "endDate": cp_dict.get("endDate") or cp_dict.get("end_date")
                                }
                            else:
                                exist = token_c_map[c_code]
                                if not exist.get("startDate") and (cp_dict.get("startDate") or cp_dict.get("start_date")):
                                    exist["startDate"] = cp_dict.get("startDate") or cp_dict.get("start_date")
                                if not exist.get("endDate") and (cp_dict.get("endDate") or cp_dict.get("end_date")):
                                    exist["endDate"] = cp_dict.get("endDate") or cp_dict.get("end_date")
                                if not exist.get("remark") and (cp_dict.get("couponDetailRemark") or cp_dict.get("remark")):
                                    exist["remark"] = cp_dict.get("couponDetailRemark") or cp_dict.get("remark")

        # 3. ค้นหาเพิ่มเติมจาก cp_df / local Excel หากยังไม่พบ
        cp_df = getattr(self.app, 'cp_df', None)
        if cp_df is not None and not cp_df.empty:
            for t in tokens:
                    t_masks = []
                    for c_col in ['cp_name', 'suggested_cp', 'last_used_cp']:
                        if c_col in cp_df.columns:
                            t_masks.append(cp_df[c_col].astype(str).str.strip().str.upper() == t)
                    if t_masks:
                        combined_mask = t_masks[0]
                        for m_mask in t_masks[1:]:
                            combined_mask = combined_mask | m_mask
                        if combined_mask.any():
                            if 'suggested_remark' in cp_df.columns:
                                rem_as_str = cp_df['suggested_remark'].astype(str)
                                rem_stripped = cp_df['suggested_remark'].map(strip_bot_auto_suggest_note)
                                # แถวที่ remark มีเนื้อหาจริงหลังตัดโน้ต auto-suggest ของบอทออก (ให้ขึ้นก่อน)
                                # เพื่อไม่ให้แถวที่มีแต่โน้ตบอทถูกหยิบมาเป็น remark ของคูปอง
                                real_rem_mask = (
                                    cp_df['suggested_remark'].notna()
                                    & rem_stripped.str.strip().ne('')
                                    & ~rem_as_str.str.strip().isin(['', '-', 'nan', '<na>'])
                                    & ~rem_as_str.str.contains('ไม่มี pattern', na=False)
                                )
                                any_rem_mask = (
                                    cp_df['suggested_remark'].notna()
                                    & ~rem_as_str.str.strip().isin(['', '-', 'nan', '<na>'])
                                    & ~rem_as_str.str.contains('ไม่มี pattern', na=False)
                                )
                                if (combined_mask & real_rem_mask).any():
                                    target_df = cp_df[combined_mask & real_rem_mask]
                                elif (combined_mask & any_rem_mask).any():
                                    target_df = cp_df[combined_mask & any_rem_mask]
                                else:
                                    target_df = cp_df[combined_mask]
                            else:
                                target_df = cp_df[combined_mask]
                            row = target_df.iloc[0]
                            s_val = row.get('usage_start_date') if 'usage_start_date' in row else row.get('suggested_usage_start_date')
                            e_val = row.get('usage_end_date') if 'usage_end_date' in row else row.get('suggested_usage_end_date')
                            r_val = row.get('suggested_remark') if 'suggested_remark' in row else None
                            if r_val and "ไม่มี pattern" in str(r_val):
                                r_val = ""
                            # ไม่เอาโน้ตอัตโนมัติของบอท (auto-suggest) ของ SKU เดียวมาเป็น remark ของคูปอง
                            # เพราะจะถูก propagation ไปยังทุกแถวที่ใช้คูปองตัวเดียวกัน
                            r_val = strip_bot_auto_suggest_note(r_val)
                            if not str(r_val or "").strip():
                                r_val = ""
                            existing = token_c_map.get(t)
                            if (existing is not None
                                    and str(existing.get("remark") or "").strip()
                                    and not str(r_val or "").strip()):
                                # มี remark จริงจากข้อมูลคูปองอยู่แล้ว -> ห้ามทับด้วยค่าว่าง
                                if not existing.get("startDate") and pd.notna(s_val):
                                    existing["startDate"] = s_val
                                if not existing.get("endDate") and pd.notna(e_val):
                                    existing["endDate"] = e_val
                                continue
                            token_c_map[t] = {
                                "code": t,
                                "desc": str(r_val or "") if (pd.notna(r_val) and str(r_val).strip() != "") else "",
                                "remark": str(r_val or "") if (pd.notna(r_val) and str(r_val).strip() != "") else "",
                                "startDate": s_val if pd.notna(s_val) else None,
                                "endDate": e_val if pd.notna(e_val) else None
                            }

        remarks = []
        found_coupons = []
        for t in tokens:
            c = token_c_map.get(t)
            if not c:
                # 4. Fallback สร้าง dict สำหรับ token เสมอเพื่อให้ parse วันที่เริ่มจากรหัสคูปองได้
                c = {"code": t}
            found_coupons.append(c)
            rem_val = str(c.get("remark", "") or "").strip()
            desc_val = str(c.get("desc", "") or "").strip()
            if "ไม่มี pattern" in rem_val:
                rem_val = ""
            if "ไม่มี pattern" in desc_val:
                desc_val = ""
            chosen = rem_val or desc_val
            if expected_price is not None:
                desc_p = extract_target_price_from_text(desc_val)
                rem_p = extract_target_price_from_text(rem_val)
                if desc_p is not None and abs(desc_p - float(expected_price)) <= 0.05:
                    chosen = desc_val
                elif rem_p is not None and abs(rem_p - float(expected_price)) <= 0.05:
                    chosen = rem_val
                elif rem_p is not None and abs(rem_p - float(expected_price)) > 1.0 and desc_val and extract_target_price_from_text(desc_val) is not None:
                    chosen = desc_val
            if chosen and chosen not in remarks:
                remarks.append(chosen)

        # 1. suggested_remark: รวมตามลำดับ คั่นด้วย ", "
        if remarks:
            final_remark = ", ".join(remarks)
        else:
            final_remark = default_remark

        # 2. เวลา: หาตัวที่มี suggested_usage_start_date ใหม่กว่า ถ้าเท่ากันเอา suggested_usage_end_date ที่สั้นกว่า
        if found_coupons:
            best_c = None
            best_s_cmp = None
            best_e_cmp = None
            for c in found_coupons:
                s_dt, e_dt = get_coupon_start_and_end_dates(c)
                s_cmp = to_comparable_datetime(s_dt)
                e_cmp = to_comparable_datetime(e_dt)
                if best_c is None:
                    best_c = c
                    best_s_cmp = s_cmp
                    best_e_cmp = e_cmp
                else:
                    is_better = False
                    if s_cmp and best_s_cmp:
                        if s_cmp > best_s_cmp:
                            is_better = True
                        elif s_cmp == best_s_cmp:
                            if e_cmp and best_e_cmp:
                                if e_cmp < best_e_cmp:
                                    is_better = True
                            elif e_cmp and not best_e_cmp:
                                is_better = True
                    elif s_cmp and not best_s_cmp:
                        is_better = True
                    elif not s_cmp and not best_s_cmp:
                        if e_cmp and best_e_cmp and e_cmp < best_e_cmp:
                            is_better = True
                        elif e_cmp and not best_e_cmp:
                            is_better = True

                    if is_better:
                        best_c = c
                        best_s_cmp = s_cmp
                        best_e_cmp = e_cmp

            best_s, best_e = get_coupon_start_and_end_dates(best_c)
            final_start = best_s or default_start
            final_end = best_e or default_end
        else:
            final_start = default_start
            final_end = default_end

        return final_remark, final_start, final_end


    def scrape_pos_cart_items(self) -> List[Dict[str, Any]]:
        """
        ดึงข้อมูลรายการสินค้าและคูปองที่ถูกเลือก/ใช้งานจริงในตะกร้าหน้าแรก POS (#bodyOfSku):
        - sku: รหัส SKU สินค้า
        - coupons: รหัสคูปองทั้งหมดที่ถูกใช้กับสินค้านี้ (แยกด้วยเว้นวรรค เช่น 'CP... DC...')
        - total_net: ราคาสุทธิรวมของบรรทัดสินค้านี้บน POS
        - unit_net: ราคาสุทธิเฉลี่ยต่อหน่วย
        - qty: จำนวนสินค้า
        """
        results: List[Dict[str, Any]] = []
        if not self.driver:
            return results

        # วิธีที่ 1: ดึงจาก page_source ผ่าน BeautifulSoup (เร็วมาก และป้องกัน StaleElementReference)
        try:
            from bs4 import BeautifulSoup
            page_src = getattr(self.driver, 'page_source', '')
            if page_src and ("bodyOfSku" in page_src or "dataOfDetail" in page_src):
                soup = BeautifulSoup(page_src, "html.parser")
                panels = soup.select("#bodyOfSku .panel-default, #bodyOfSku div[ng-repeat*='dataOfDetail']")

                # กรองไม่ให้ได้ panel ซ้อนกัน (nested)
                filtered_panels = []
                for p in panels:
                    if p not in filtered_panels and not any(p in other.parents for other in panels):
                        filtered_panels.append(p)

                for p in filtered_panels:
                    # 1. รหัส SKU
                    u_tag = p.select_one("span[ng-click*='productNameChangeChk'] u")
                    sku = u_tag.get_text(strip=True) if u_tag else ""
                    if not sku:
                        wrap = p.select_one(".wrap-text")
                        if wrap:
                            m_sku = re.search(r'\b([A-Za-z0-9]{2,}[A-Za-z0-9]?-?\d{1,6})\b', wrap.get_text())
                            if m_sku:
                                sku = m_sku.group(1)

                    if not sku:
                        continue

                    # 2. คูปองที่ถูกใช้
                    coupons: List[str] = []
                    # 2.1 คูปองที่เลือกใช้งาน (dataOfCoupon)
                    for c_div in p.select("div[ng-repeat*='dataOfCoupon']"):
                        exp_span = c_div.select_one(".font-expired")
                        if exp_span and "Discount Expired" in exp_span.get_text() and "ng-hide" not in exp_span.get("class", []):
                            continue
                        link = c_div.select_one("a[data-toggle='tooltip'], a")
                        if link:
                            c_code = link.get_text(strip=True)
                            if c_code and c_code not in coupons:
                                coupons.append(c_code)

                    # 2.2 คูปองอัตโนมัติ/Bundle Condition (couponauto)
                    for cdt in p.select("div[ng-repeat*='couponauto'] span.font-color-base"):
                        m_cp = re.search(r'\b([A-Z]{2}\d{10})\b', cdt.get_text())
                        if m_cp and m_cp.group(1) not in coupons:
                            coupons.append(m_cp.group(1))

                    # 3. จำนวนสินค้า (Qty)
                    qty = 1.0
                    qty_el = p.select_one("span[style*='font-size:26px']") or p.select_one(".text-center span.ng-binding")
                    if qty_el:
                        try:
                            m_q = re.search(r'\d+', qty_el.get_text())
                            if m_q:
                                qty = float(m_q.group(0))
                        except Exception:
                            pass

                    # 4. ราคาสุทธิ (Total Net)
                    total_net_el = None
                    for row in p.select("div.row"):
                        if "Total Net:" in row.get_text():
                            total_net_el = row.select_one("a[ng-click*='displayPrice']")
                            if total_net_el:
                                break
                    if not total_net_el:
                        price_links = p.select("a[ng-click*='displayPrice']")
                        if price_links:
                            total_net_el = price_links[-1]

                    price_val = 0.0
                    if total_net_el:
                        try:
                            price_val = float(total_net_el.get_text(strip=True).replace(",", ""))
                        except Exception:
                            pass

                    unit_net = round(price_val / qty, 2) if qty > 0 else price_val
                    formatted_sku = self.sku_formater(sku) if hasattr(self, "sku_formater") else sku
                    results.append({
                        "sku": formatted_sku,
                        "coupons": " ".join(coupons),
                        "total_net": price_val,
                        "unit_net": unit_net,
                        "qty": qty
                    })

                if results:
                    return results
        except Exception as soup_err:
            logger.debug(f"[scrape_pos_cart_items] BeautifulSoup scrape failed: {soup_err}")

        # วิธีที่ 2: Selenium Element Fallback
        try:
            panel_els = self.driver.find_elements(
                By.XPATH,
                "//div[@id='bodyOfSku']//div[contains(@class, 'panel-default')] | //div[@id='bodyOfSku']/div[contains(@ng-repeat, 'dataOfDetail')]"
            )
            for p_el in panel_els:
                try:
                    sku_els = p_el.find_elements(By.XPATH, ".//span[contains(@ng-click, 'productNameChangeChk')]//u")
                    if not sku_els:
                        continue
                    sku = sku_els[0].text.strip()
                    if not sku:
                        continue

                    # คูปอง
                    coupons = []
                    c_links = p_el.find_elements(By.XPATH, ".//div[contains(@ng-repeat, 'dataOfCoupon')]//a")
                    for cl in c_links:
                        c_text = cl.text.strip()
                        if c_text and c_text not in coupons:
                            coupons.append(c_text)

                    auto_spans = p_el.find_elements(By.XPATH, ".//div[contains(@ng-repeat, 'couponauto')]//span[contains(@class, 'font-color-base')]")
                    for asp in auto_spans:
                        m_cp = re.search(r'\b([A-Z]{2}\d{10})\b', asp.text)
                        if m_cp and m_cp.group(1) not in coupons:
                            coupons.append(m_cp.group(1))

                    # Qty
                    qty = 1.0
                    qty_spans = p_el.find_elements(By.XPATH, ".//div[contains(@class, 'text-center')]//span[contains(@style, 'font-size:26px')]")
                    if qty_spans:
                        m_q = re.search(r'\d+', qty_spans[0].text)
                        if m_q:
                            qty = float(m_q.group(0))

                    # Net Price
                    price_val = 0.0
                    price_els = p_el.find_elements(By.XPATH, ".//div[contains(., 'Total Net:')]//a[contains(@ng-click, 'displayPrice')] | .//a[contains(@ng-click, 'displayPrice')]")
                    displayed_price_els = [el for el in price_els if el.is_displayed()]
                    if displayed_price_els:
                        raw_p = displayed_price_els[-1].text.strip().replace(",", "")
                        try:
                            price_val = float(raw_p)
                        except Exception:
                            pass

                    unit_net = round(price_val / qty, 2) if qty > 0 else price_val
                    formatted_sku = self.sku_formater(sku) if hasattr(self, "sku_formater") else sku
                    results.append({
                        "sku": formatted_sku,
                        "coupons": " ".join(coupons),
                        "total_net": price_val,
                        "unit_net": unit_net,
                        "qty": qty
                    })
                except Exception as item_err:
                    logger.debug(f"[scrape_pos_cart_items] Error scraping panel element: {item_err}")
        except Exception as sel_err:
            logger.warning(f"[scrape_pos_cart_items] Selenium scrape failed: {sel_err}")

        return results

    def record_pos_cart_summary_to_excel(self, order_id: str = "") -> None:
        """
        บันทึกข้อมูลสรุปการออกบิล (SKU, คูปองที่ใช้จริง, ราคาขายสุทธิต่อหน่วย, รหัสออเดอร์, วันที่)
        ลงในไฟล์ cp_data.xlsx โดยไม่เขียนทับข้อมูลคูปองเดิมใน cp_name
        - last_order_id: รหัสคำสั่งซื้อ
        - last_used_cp: คูปองที่ใช้จริง (เช่น 'CP2609070007 CP2609070008 CP2609100001 DC2410010001')
        - last_actual_price: ราคาขายสุทธิสุทธิ/หน่วยบน POS (Unit Net Price)
        - last_updated: วันที่และเวลาที่บันทึก
        """
        try:
            if not order_id:
                order_id = str(
                    getattr(self.bot, 'cus_order', '') or getattr(self.app, 'cus_order', '')
                ).strip()

            excel_path = getattr(self.app, 'cp_table_location', '')
            if not excel_path or not os.path.exists(excel_path):
                base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
                candidates = [
                    os.path.join(base_dir, "tables", "cp_data.xlsx"),
                    os.path.join(base_dir, "assets", "tables", "cp_data.xlsx")
                ]
                for c in candidates:
                    if os.path.exists(c):
                        excel_path = c
                        break

            if not excel_path or not os.path.exists(excel_path):
                logger.warning("[record_pos_cart_summary_to_excel] ไม่พบไฟล์ cp_data.xlsx สำหรับบันทึกข้อมูล")
                return

            cart_items = self.scrape_pos_cart_items()
            if not cart_items:
                logger.info("[record_pos_cart_summary_to_excel] ไม่พบรายการสินค้าในตะกร้าหน้าแรก POS ข้ามการบันทึก")
                return

            try:
                df = pd.read_excel(excel_path)
                df = df.loc[:, ~df.columns.duplicated(keep='first')]
                df = df.loc[:, [c for c in df.columns if not str(c).lower().startswith('unnamed')]]
                df = df.reset_index(drop=True)
            except Exception as read_err:
                print(f"[record_pos_cart_summary_to_excel] Error reading excel: {read_err}")
                return

            new_cols = [
                'marketplace', 'cp_name', 'usage_start_date', 'usage_end_date', 'suggested_cp',
                'suggested_usage_start_date', 'suggested_usage_end_date', 'suggested_remark',
                'oc_amount', 'dc_amount', 'suggested_oc_amount', 'suggested_dc_amount',
                'last_order_id', 'last_used_cp', 'last_adjustment_method', 'last_actual_price', 'last_updated'
            ]
            for col in new_cols:
                if col not in df.columns:
                    df[col] = ""
                else:
                    df[col] = df[col].astype(object)

            current_mp = ""
            try:
                if hasattr(self.app, 'marketplace_target') and hasattr(self.app.marketplace_target, 'get'):
                    current_mp = str(self.app.marketplace_target.get() or '').strip().upper()
                elif hasattr(self, 'main_app') and hasattr(self.main_app, 'marketplace_target') and hasattr(self.main_app.marketplace_target, 'get'):
                    current_mp = str(self.main_app.marketplace_target.get() or '').strip().upper()
            except Exception:
                current_mp = ""

            now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            # รวบรวมรายการสินค้าที่จะบันทึก โดยอิงตาม Order SKU (self.app.items) เป็นหลัก
            # หากเป็น Combo SKU ให้รวมราคาสุทธิและคูปองของ SKU ย่อยทั้งหมดเข้าด้วยกัน
            order_items = getattr(self.app, 'items', []) or []
            summary_items = []

            if order_items:
                for ord_it in order_items:
                    raw_sku = str(ord_it.get('เลขอ้างอิง SKU (SKU Reference No.)') or ord_it.get('sellerSku') or '').strip()
                    if not raw_sku:
                        continue
                    # ข้าม SKU ค่าจัดส่ง (เช่น SV0-000101) ไม่บันทึกลง cp_data
                    if raw_sku.upper().startswith('SV0-') or raw_sku.upper() == 'SV0-000101':
                        continue

                    # หา SKU ย่อยในชุด
                    if hasattr(self.app, 'correct_sku_pattern') and callable(getattr(self.app, 'correct_sku_pattern', None)):
                        try:
                            pattern_res = self.app.correct_sku_pattern(raw_sku)
                            if isinstance(pattern_res, (list, tuple, set)):
                                sub_skus = [str(s) for s in pattern_res if s]
                            else:
                                sub_skus = [s.strip() for s in raw_sku.replace(' ', '').split('+') if s.strip()]
                        except Exception:
                            sub_skus = [s.strip() for s in raw_sku.replace(' ', '').split('+') if s.strip()]
                    else:
                        sub_skus = [s.strip() for s in raw_sku.replace(' ', '').split('+') if s.strip()]

                    sub_skus_clean = [s.strip().upper() for s in sub_skus]
                    matched_cart = [
                        it for it in cart_items
                        if str(it.get('sku', '')).strip().upper() in sub_skus_clean
                    ]

                    if matched_cart:
                        act_price = sum(float(it.get('unit_net', 0.0)) for it in matched_cart)
                        used_cps = []
                        for it in matched_cart:
                            for cp in str(it.get('coupons', '')).split():
                                cp_str = cp.strip()
                                if cp_str and cp_str not in used_cps:
                                    used_cps.append(cp_str)
                        used_cp = " ".join(used_cps)
                    else:
                        try:
                            act_price = float(str(ord_it.get('ราคาขายสุทธิ') or ord_it.get('ราคาขาย') or 0).replace(',', ''))
                        except Exception:
                            act_price = 0.0
                        used_cp = ""

                    # ราคาต่อหน่วยตามไฟล์ออเดอร์ (ใช้บันทึก sale_price ใน cp_data ตามราคาที่ออเดอร์กำหนด)
                    try:
                        order_unit_price = float(str(ord_it.get('ราคาขาย') or 0).replace(',', ''))
                    except Exception:
                        order_unit_price = 0.0
                    # expected ต่อหน่วย = (ราคาขาย + ส่วนลดจาก Shopee - ส่วนลดผู้ขาย) / จำนวน ตามสูตร OrderFinancials (SSOT)
                    # sale_price ของ cp_data ต้องเป็น expected นี้ ไม่ใช่ราคาขายหลังหัก Shopee
                    expected_unit = 0.0
                    try:
                        fin = getattr(self.app, 'financials', None)
                        exp_map = getattr(fin, 'item_expected_prices', None)
                        if isinstance(exp_map, dict):
                            expected_unit = float(exp_map.get(str(raw_sku).strip().upper(), 0.0) or 0.0)
                    except Exception:
                        expected_unit = 0.0
                    if expected_unit <= 0 and order_unit_price > 0:
                        try:
                            qty_row = float(str(ord_it.get('จำนวน') or 1).replace(',', '')) or 1.0
                            shp_row = abs(float(str(ord_it.get('ส่วนลดจาก Shopee') or 0).replace(',', '')))
                            sv_row = abs(float(str(ord_it.get('โค้ดส่วนลดชำระโดยผู้ขาย') or 0).replace(',', '')))
                            expected_unit = round((order_unit_price + shp_row - sv_row) / qty_row, 2)
                        except Exception:
                            expected_unit = 0.0
                    summary_items.append({
                        "sku": raw_sku,
                        "unit_net": act_price,
                        "order_price": order_unit_price,
                        "expected_price": expected_unit,
                        "coupons": used_cp
                    })
            else:
                # Fallback กรณีไม่มี self.app.items: ใช้ cart_items แต่กรองค่าจัดส่งออก
                for it in cart_items:
                    sku_clean = str(it.get('sku', '')).strip().upper()
                    if sku_clean.startswith('SV0-') or sku_clean == 'SV0-000101':
                        continue
                    summary_items.append(it)

            if not summary_items:
                logger.info("[record_pos_cart_summary_to_excel] ไม่มีรายการสินค้าที่ต้องบันทึก (ข้ามค่าจัดส่งแล้ว)")
                return

            for item in summary_items:
                sku_raw = item.get("sku", "")
                sku_clean = str(sku_raw).strip().upper()
                used_cp = str(item.get("coupons", "")).strip() or "NONE"
                act_price = float(item.get("unit_net", 0.0))
                # sale_price ของ cp_data ใช้ราคาตามออเดอร์ (ไม่ใช้ราคาตะกร้า POS ที่ยังไม่หัก DC/OC)
                rec_price = float(item.get("expected_price") or 0.0) or float(item.get("order_price") or 0.0) or act_price

                # ราคาไม่ถูกต้อง (parse ไม่ได้/เป็น 0) -> ห้ามเขียน record หรือสร้างแถว (กันแถว sale_price=0 ขยะ)
                if not (act_price > 0):
                    logger.warning(
                        f"[record_pos_cart_summary_to_excel] ข้าม {sku_clean}: "
                        f"act_price={act_price} ไม่ถูกต้อง — ไม่เขียน last_*/suggested_* เพื่อไม่ให้ขัดกับ sale_price"
                    )
                    continue

                # ตรวจสอบวิธีการปรับราคา (last_adjustment_method):
                is_auto_inv = False
                try:
                    if hasattr(self.app, 'is_auto_invoice_mode') and hasattr(self.app.is_auto_invoice_mode, 'get'):
                        v = self.app.is_auto_invoice_mode.get()
                        is_auto_inv = bool(v) if isinstance(v, (bool, int)) else False
                    elif hasattr(self, 'main_app') and hasattr(self.main_app, 'is_auto_invoice_mode') and hasattr(self.main_app.is_auto_invoice_mode, 'get'):
                        v = self.main_app.is_auto_invoice_mode.get()
                        is_auto_inv = bool(v) if isinstance(v, (bool, int)) else False
                except Exception:
                    is_auto_inv = False

                bot_methods = set()
                if hasattr(self, '_applied_adjustments') and self._applied_adjustments:
                    bot_methods = self._applied_adjustments.get(sku_clean, set())
                    if not bot_methods:
                        for k, v in self._applied_adjustments.items():
                            if k in sku_clean or sku_clean in k:
                                bot_methods = v
                                break

                # ยอด OC/DC ที่บอทปรับจริงในรอบนี้ (เติมลงคอลัมน์เฉพาะช่องที่ว่าง ไม่ทับค่าที่มีอยู่)
                oc_fill, dc_fill = "", ""
                try:
                    amt_map = getattr(self, '_applied_amounts', None) or {}
                    amt_entry = amt_map.get(sku_clean, {})
                    if not amt_entry:
                        for k, v in amt_map.items():
                            if k in sku_clean or sku_clean in k:
                                amt_entry = v
                                break
                    if isinstance(amt_entry, dict):
                        oc_vals = [str(x) for x in (amt_entry.get("OC") or []) if str(x).strip()]
                        dc_vals = [str(x) for x in (amt_entry.get("DC") or []) if str(x).strip()]
                        oc_fill = " ".join(oc_vals)
                        dc_fill = " ".join(dc_vals)
                except Exception:
                    oc_fill, dc_fill = "", ""

                if bot_methods:
                    has_cp = "CP" in bot_methods
                    has_oc = "OC" in bot_methods
                    has_dc = "DC" in bot_methods
                    if has_cp and has_oc:
                        method_val = "CP + OC"
                    elif has_cp and has_dc:
                        method_val = "CP + DC"
                    elif has_oc:
                        method_val = "OC"
                    elif has_dc:
                        method_val = "DC"
                    elif has_cp:
                        method_val = "CP"
                    else:
                        method_val = "NONE"
                else:
                    # บอทไม่ได้เป็นผู้สั่งปรับราคา:
                    has_any_coupon = bool(used_cp and used_cp.strip() != "" and used_cp.upper() != "NONE")
                    matched_base_prices = df[df['sku'].astype(str).str.strip().str.upper() == sku_clean]['sale_price'].tolist()
                    is_price_changed = False
                    if matched_base_prices:
                        is_price_changed = not any(
                            abs(bp - act_price) <= 0.05
                            for bp in matched_base_prices
                            if isinstance(bp, (int, float)) and not pd.isna(bp)
                        )

                    if is_auto_inv:
                        # ในโหมด Auto Invoice: หากมีคูปองติดมาอัตโนมัติและราคาตรงตั้งแต่แรกให้บันทึกเป็น AUTO_MATCH
                        if has_any_coupon:
                            method_val = "DEFAULT"
                        else:
                            method_val = "NONE"
                    else:
                        # ในโหมด Manual: หากมีคูปองหรือราคาเปลี่ยนให้บันทึกเป็น MANUAL
                        if has_any_coupon or is_price_changed:
                            method_val = "MANUAL"
                        else:
                            method_val = "NONE"

                # สกัดข้อมูลช่วงวันและ Remark ของคูปองที่ติดมา เพื่อเติมลงใน usage_start_date / usage_end_date
                auto_rem, auto_start_dt, auto_end_dt = "", None, None
                if used_cp:
                    auto_rem, auto_start_dt, auto_end_dt = self.resolve_multi_coupon_info(
                        used_cp, expected_price=act_price, sku=sku_clean
                    )
                auto_s_str = format_smart_datetime_str(auto_start_dt) if auto_start_dt else ""
                auto_e_str = format_smart_datetime_str(auto_end_dt) if auto_end_dt else ""

                # จับคู่แถวเดิม: ต้องตรงทั้ง sku และ sale_price ≈ act_price (±0.05) เท่านั้น
                # เหตุผล: แถวใน cp_data คือ "จุดราคา" ของ SKU — ห้ามเขียน last_*/suggested_* ลงแถวราคาอื่น
                # (เดิมมี fallback จับเฉพาะ sku / ราคาใกล้สุด ทำให้ history ข้ามราคา เช่น บิล 6503 ลงแถว 6453)
                # หากไม่เจอแถวตรงราคา -> สร้างแถวใหม่ด้านล่าง (ตรงกับพฤติกรรม GAS backend ที่บังคับ price match)
                sku_price_mask = (df['sku'].astype(str).str.strip().str.upper() == sku_clean) & ((df['sale_price'] - rec_price).abs() <= 0.05)
                if current_mp and 'marketplace' in df.columns:
                    mp_match_mask = (df['marketplace'].astype(str).str.strip().str.upper() == current_mp)
                    if (sku_price_mask & mp_match_mask).any():
                        sku_price_mask = sku_price_mask & mp_match_mask
                mask = sku_price_mask
                if sku_price_mask.any() and used_cp:
                    used_cp_clean = str(used_cp).strip().upper()
                    cp_match_mask = sku_price_mask & (
                        (df['cp_name'].astype(str).str.strip().str.upper() == used_cp_clean) |
                        (df['suggested_cp'].astype(str).str.strip().str.upper() == used_cp_clean)
                    )
                    if cp_match_mask.any():
                        mask = cp_match_mask

                if mask.any():
                    if current_mp and 'marketplace' in df.columns:
                        df.loc[mask, 'marketplace'] = current_mp
                    df.loc[mask, 'last_order_id'] = str(order_id)
                    df.loc[mask, 'last_used_cp'] = used_cp
                    df.loc[mask, 'last_adjustment_method'] = method_val
                    df.loc[mask, 'last_actual_price'] = act_price
                    df.loc[mask, 'last_updated'] = now_str

                    # กฎสำคัญ: บอทห้ามเขียนทับ cp_name หรือ usage_start_date/usage_end_date เด็ดขาด (คอลัมน์จริงสำหรับ User/Admin เท่านั้น)
                    # บอทจะบันทึกประวัติที่ last_used_cp, last_order_id, last_actual_price, last_updated เท่านั้น
                    if auto_s_str:
                        if auto_e_str:
                            df.loc[mask, 'suggested_usage_start_date'] = auto_s_str
                        else:
                            empty_sugg_s = mask & (df['suggested_usage_start_date'].isna() | df['suggested_usage_start_date'].astype(str).str.strip().isin(['', '-', 'nan', '<na>']))
                            df.loc[empty_sugg_s, 'suggested_usage_start_date'] = auto_s_str
                    if auto_e_str:
                        df.loc[mask, 'suggested_usage_end_date'] = auto_e_str
                    if auto_rem:
                        empty_or_stale_rem = mask & (
                            df['suggested_remark'].isna()
                            | df['suggested_remark'].astype(str).str.strip().isin(['', '-', 'nan', '<na>'])
                            | df['suggested_remark'].astype(str).str.contains('ไม่มี pattern', na=False)
                        )
                        df.loc[empty_or_stale_rem, 'suggested_remark'] = auto_rem
                    else:
                        stale_no_pattern = mask & df['suggested_remark'].astype(str).str.contains('ไม่มี pattern', na=False)
                        df.loc[stale_no_pattern, 'suggested_remark'] = ""

                    if oc_fill:
                        if 'suggested_oc_amount' in df.columns:
                            df.loc[mask, 'suggested_oc_amount'] = oc_fill
                        # หมายเหตุ: กรณี OC ให้เก็บไว้ที่ช่องแนะนำ (suggested_oc_amount) เท่านั้น
                        # ไม่เติมลงช่องจริง oc_amount หรือ cp_name เพื่อให้เป็นเพียงค่า suggest ให้ User/Admin ตรวจสอบ
                    if dc_fill:
                        if 'suggested_dc_amount' in df.columns:
                            df.loc[mask, 'suggested_dc_amount'] = dc_fill
                        # เช่นกันสำหรับ DC เก็บที่ช่องแนะนำ ไม่เติมลงช่องจริง dc_amount
                else:
                    new_row = {
                        'sku': sku_raw,
                        'marketplace': current_mp,
                        'sale_price': rec_price,
                        'cp_name': '',
                        'suggested_cp': used_cp if used_cp else '',
                        'usage_start_date': '',
                        'usage_end_date': '',
                        'suggested_usage_start_date': auto_s_str,
                        'suggested_usage_end_date': auto_e_str,
                        'suggested_remark': auto_rem,
                        'oc_amount': '',
                        'dc_amount': '',
                        'suggested_oc_amount': oc_fill,
                        'suggested_dc_amount': dc_fill,
                        'last_order_id': str(order_id),
                        'last_used_cp': used_cp,
                        'last_adjustment_method': method_val,
                        'last_actual_price': act_price,
                        'last_updated': now_str
                    }
                    new_df = pd.DataFrame([new_row])
                    for c in df.columns:
                        if c not in new_df.columns:
                            new_df[c] = ""
                    new_df = new_df[df.columns]
                    df = pd.concat([df, new_df], ignore_index=True)

            # บันทึกลง Excel (คงชีต conflict_resolver ไว้)
            _write_first_sheet_keep_others(excel_path, df)
            format_cp_excel(excel_path)

            if os.path.exists(excel_path):
                try:
                    self.app._cp_last_mtime = os.path.getmtime(excel_path)
                except Exception:
                    pass

            if getattr(self.app, 'cp_df', None) is not None:
                self.app.cp_df = df

            self._last_recorded_order_id = str(order_id)

            self.app.update_log(
                f"📝 [บันทึกประวัติออเดอร์] บันทึกข้อมูลคูปองและราคาขายลงใน CP Data เรียบร้อย ({len(summary_items)} รายการ)"
            )
            for it in summary_items:
                cp_display = it['coupons'] if it['coupons'] else "(ไม่มีคูปอง)"
                sku_clean = str(it.get('sku', '')).strip().upper()
                row_mask = (df['sku'].astype(str).str.strip().str.upper() == sku_clean)
                method_display = ""
                if row_mask.any() and 'last_adjustment_method' in df.columns:
                    method_display = str(df.loc[row_mask, 'last_adjustment_method'].iloc[0])
                method_text = f" | วิธีปรับ: {method_display}" if method_display else ""
                self.app.update_log(
                    f"   • {it['sku']} -> คูปอง: {cp_display}{method_text} | ราคาสุทธิ: {it['unit_net']:,.2f} บาท"
                )

            # ส่งข้อมูลสรุปการออกบิลและคูปองที่สำเร็จขึ้น Google Sheet (Pattern เดียวกับ Local cp_data.xlsx)
            try:
                if not hasattr(self, '_dual_cp_loader') or self._dual_cp_loader is None:
                    try:
                        from functions.pos.cp_data_loader import DualSourceCPLoader, DEFAULT_GAS_URL
                        self._dual_cp_loader = DualSourceCPLoader(
                            gas_url=getattr(self.app, 'cp_gas_url', None) or DEFAULT_GAS_URL,
                            local_excel_path=excel_path,
                            enable_gas_sync=self._is_gas_sync_enabled()
                        )
                    except Exception:
                        self._dual_cp_loader = None
                elif excel_path and self._dual_cp_loader.local_excel_path != excel_path:
                    self._dual_cp_loader.local_excel_path = excel_path

                self._sync_dual_loader_gas_flag()

                if self._dual_cp_loader:
                    for it in summary_items:
                        used_c = it.get('coupons', '').strip()
                        sku_c = str(it.get('sku', '')).strip().upper()
                        act_p = float(it.get('unit_net', 0.0))

                        # ราคาไม่ถูกต้อง -> ไม่ push (กัน GAS สร้างแถว sale_price=0 หรือเขียนลงแถวผิดราคา)
                        if not (act_p > 0):
                            logger.warning(
                                f"[record_pos_cart_summary GAS] ข้าม {sku_c}: "
                                f"act_price={act_p} ไม่ถูกต้อง — ไม่ push record"
                            )
                            continue

                        # sale_price ของแถว cp_data ต้องเป็น expected ของ SKU (ไม่ใช่ราคาจริงของออเดอร์)
                        exp_p = float(it.get('expected_price') or 0.0) or act_p

                        # จับคู่เฉพาะ sku + sale_price ≈ exp_p (±0.05) — ห้าม fallback จับแถว sku เดียวราคาต่าง
                        # (ไม่งั้นค่า cp/oc/suggested_* ของแถวผิดราคาจะถูก prefill ไปสร้างแถวใหม่ใน GAS)
                        row_m = (df['sku'].astype(str).str.strip().str.upper() == sku_c) & ((df['sale_price'] - exp_p).abs() <= 0.05)
                        if row_m.any() and used_c:
                            used_c_clean = str(used_c).strip().upper()
                            row_m_cp = row_m & (
                                (df['cp_name'].astype(str).str.strip().str.upper() == used_c_clean) |
                                (df['suggested_cp'].astype(str).str.strip().str.upper() == used_c_clean)
                            )
                            if row_m_cp.any():
                                row_m = row_m_cp
                        m_val = str(df.loc[row_m, 'last_adjustment_method'].iloc[0]) if (row_m.any() and 'last_adjustment_method' in df.columns) else ""
                        
                        existing_cp_val = str(df.loc[row_m, 'cp_name'].iloc[0] or "") if (row_m.any() and pd.notna(df.loc[row_m, 'cp_name'].iloc[0])) else ""
                        item_rem, item_start_dt, item_end_dt = "", None, None
                        if used_c:
                            item_rem, item_start_dt, item_end_dt = self.resolve_multi_coupon_info(
                                used_c, expected_price=act_p, sku=sku_c
                            )
                        item_s_str = format_smart_datetime_str(item_start_dt) if item_start_dt else ""
                        item_e_str = format_smart_datetime_str(item_end_dt) if item_end_dt else ""

                        item_oc_fill = ""
                        item_dc_fill = ""
                        try:
                            amt_map = getattr(self, '_applied_amounts', None) or {}
                            amt_entry = amt_map.get(sku_c, {})
                            if not amt_entry:
                                for k, v in amt_map.items():
                                    if k in sku_c or sku_c in k:
                                        amt_entry = v
                                        break
                            if isinstance(amt_entry, dict):
                                item_oc_fill = " ".join([str(x) for x in (amt_entry.get("OC") or []) if str(x).strip()])
                                item_dc_fill = " ".join([str(x) for x in (amt_entry.get("DC") or []) if str(x).strip()])
                        except Exception:
                            item_oc_fill, item_dc_fill = "", ""

                        if row_m.any():
                            m_row = df.loc[row_m].iloc[0]
                            if not item_oc_fill:
                                # เลือกค่าแรกที่ไม่ว่างจริง (NaN เป็น truthy ใน Python จึงใช้ or ตรง ๆ ไม่ได้)
                                item_oc_fill = ""
                                for _raw_oc in (m_row.get('suggested_oc_amount'), m_row.get('oc_amount')):
                                    _s = "" if pd.isna(_raw_oc) else str(_raw_oc).strip()
                                    if _s and _s.lower() not in ('nan', '<na>', 'none', '-', 'null'):
                                        item_oc_fill = _s
                                        break
                            if not item_dc_fill:
                                # เลือกค่าแรกที่ไม่ว่างจริง (NaN เป็น truthy ใน Python จึงใช้ or ตรง ๆ ไม่ได้)
                                item_dc_fill = ""
                                for _raw_dc in (m_row.get('suggested_dc_amount'), m_row.get('dc_amount')):
                                    _s = "" if pd.isna(_raw_dc) else str(_raw_dc).strip()
                                    if _s and _s.lower() not in ('nan', '<na>', 'none', '-', 'null'):
                                        item_dc_fill = _s
                                        break
                                # DC ของ pattern นี้ = ราคาจริง − expected ของออเดอร์นี้ (ไม่คัดลอกค่าของแถวอื่น)
                                if item_dc_fill and act_p - exp_p > 0.05:
                                    item_dc_fill = f"{round(act_p - exp_p, 2):g}"

                        payload = {
                            "sku": sku_c,
                            "marketplace": current_mp,
                            "sale_price": exp_p,
                            "expected_price": exp_p,
                            "cp_name": existing_cp_val,
                            "usage_start_date": "",
                            "usage_end_date": "",
                            "suggested_cp": used_c if used_c else "",
                            "suggested_usage_start_date": item_s_str or auto_s_str,
                            "suggested_usage_end_date": item_e_str or auto_e_str,
                            "suggested_remark": item_rem or auto_rem,
                            "oc_amount": str(m_row.get('oc_amount') or '').strip() if (row_m.any() and pd.notna(m_row.get('oc_amount')) and str(m_row.get('oc_amount')).lower() not in ('nan', '<na>', 'none', '-', 'null')) else "",
                            "dc_amount": str(m_row.get('dc_amount') or '').strip() if (row_m.any() and pd.notna(m_row.get('dc_amount')) and str(m_row.get('dc_amount')).lower() not in ('nan', '<na>', 'none', '-', 'null')) else "",
                            "suggested_oc_amount": item_oc_fill,
                            "suggested_dc_amount": item_dc_fill,
                            "last_order_id": str(order_id),
                            "last_used_cp": used_c,
                            "last_adjustment_method": m_val,
                            "last_actual_price": act_p,
                            "last_updated": now_str,
                            "action": "AUTO_LEARN_SUCCESS"
                        }
                        if row_m.any():
                            for col in [
                                'usage_start_date', 'usage_end_date', 'suggested_cp',
                                'suggested_usage_start_date', 'suggested_usage_end_date',
                                'suggested_remark', 'addtion_cp', 'oc_amount', 'dc_amount',
                                'suggested_oc_amount', 'suggested_dc_amount',
                                'couponDetailCash', 'couponDetailDisc'
                            ]:
                                if col in m_row and pd.notna(m_row[col]) and str(m_row[col]).strip() and (col not in payload or not payload[col]):
                                    payload[col] = str(m_row[col]).strip()

                        # ตรวจสอบและ sanitize suggested_remark หากราคาที่ระบุใน remark ขัดแย้งกับราคาขายจริง
                        sugg_rem = payload.get('suggested_remark', '')
                        sugg_rem_price = extract_target_price_from_text(sugg_rem)
                        if sugg_rem_price is not None and abs(sugg_rem_price - exp_p) > 1.0:
                            payload['suggested_remark'] = "-"
                            if row_m.any() and 'suggested_remark' in df.columns:
                                df.loc[row_m, 'suggested_remark'] = ""

                        self._dual_cp_loader.push_record_to_gas(payload, is_async=True)
            except Exception as gas_err:
                logger.debug(f"[record_pos_cart_summary_to_excel] Google Sheet sync skipped: {gas_err}")

        except PermissionError as perm_err:
            self.app.update_log(f"⚠️ ไม่สามารถบันทึก cp_data.xlsx ได้เนื่องจากไฟล์ถูกเปิดใช้งานอยู่: {perm_err}")
        except Exception as err:
            logger.error(f"[record_pos_cart_summary_to_excel] Error: {err}")

    def find_suggested_cp_for_discount(
        self,
        target_discount: float,
        require_seller_voucher: bool = False,
        order_date: Any = None,
        expected_price: Optional[float] = None,
        sku: Optional[str] = None,
        actual_price: Optional[float] = None,
        exclude_seller_voucher: bool = False
    ) -> Optional[dict]:
        """
        คำนวณหาคูปอง (ตัวเดียว หรือคู่ผสม) จากรายการคูปองที่สแกนได้บนหน้าเว็บ SMCO
        ที่มีมูลค่าส่วนลดตรงกับ target_discount หรือมี Remark ระบุราคาเป้าหมายตรงกับ expected_price (สำหรับสินค้า Combo Multi-SKU)
        หาก require_seller_voucher=True จะพิจารณาเฉพาะคูปองที่มีข้อความบ่งชี้ว่าเป็น Seller Voucher เท่านั้น
        โดยจะเปรียบเทียบตามกฎ:
        1. วันที่ของ Order ต้องอยู่ระหว่างวันเริ่มและวันสิ้นสุด (usage_start_date <= order_date <= usage_end_date)
        2. เลือกคูปองที่มีวันเริ่ม (start_date) ล่าสุด/ใหม่ที่สุด
        3. หากวันเริ่มเท่ากัน ให้เลือกอันที่สิ้นสุด (end_date) ไวที่สุด
        4. หากสิ้นสุดเท่ากัน ให้เลือกตาม recency_score ล่าสุด (คูปองที่ตรงตาม Remark ราคาเป้าหมายจะได้แต้มสูงสุด)
        """
        details = list(getattr(self, 'last_scanned_smco_coupon_details', []))
        
        # หาก details ว่างเปล่า หรือระบุ target_sku ให้ดึง/ผสานจาก get_aggregated_combo_coupons ร่วมด้วย
        target_sku = sku or getattr(self, '_current_reconcile_sku', '')
        if target_sku:
            try:
                agg = self.get_aggregated_combo_coupons(target_sku, order_date=order_date)
                if agg:
                    existing_codes = {d.get("code") for d in details}
                    for a in agg:
                        if a.get("code") not in existing_codes:
                            details.append(a)
                        else:
                            for idx_d, d_item in enumerate(details):
                                if d_item.get("code") == a.get("code"):
                                    if float(a.get("discount", 0.0)) > 0:
                                        details[idx_d]["discount"] = a["discount"]
                                        details[idx_d]["raw_discount"] = a["raw_discount"]
                                    if a.get("remark"):
                                        details[idx_d]["remark"] = a["remark"]
                                    if a.get("start_date"):
                                        details[idx_d]["start_date"] = a["start_date"]
                                    if a.get("end_date"):
                                        details[idx_d]["end_date"] = a["end_date"]
                                    for k_copy in ("couponDetailCash", "couponDetailDisc", "couponType", "cash_disc"):
                                        if k_copy in a:
                                            details[idx_d][k_copy] = a[k_copy]
            except Exception as ex_agg:
                logger.debug(f"[find_suggested_cp_for_discount] Error aggregating for {target_sku}: {ex_agg}")

        if not details or (target_discount <= 0 and expected_price is None):
            return None

        parsed_order_date = parse_smart_date(order_date) if order_date else None

        def is_coupon_valid(c_dict: dict) -> bool:
            return is_coupon_valid_for_order(c_dict, parsed_order_date)

        # คูปองทั้งหมดที่พบบนหน้าเว็บ SMCO (ยกเว้น Payment / IS)
        all_cp_dc_coupons = [
            c for c in details
            if c.get("code") and not str(c["code"]).strip().upper().startswith("IS")
        ]
        # ขั้นที่ 1 ของการแนะนำ: หาเฉพาะ CP/DC โดยตัด Seller Voucher ออก (SV เป็นส่วนลดแยกต่างหาก)
        if exclude_seller_voucher:
            all_cp_dc_coupons = [c for c in all_cp_dc_coupons if not is_seller_voucher_desc(c.get("desc", ""))]
        cp_dc_count = len(all_cp_dc_coupons)

        valid_details = [c for c in all_cp_dc_coupons if is_coupon_valid(c)]
        if not valid_details and all_cp_dc_coupons and require_seller_voucher:
            valid_details = list(all_cp_dc_coupons)

        valid_detail_codes = {d.get("code") for d in valid_details if d.get("code")}
        raw_preselected = getattr(self, 'last_preselected_smco_coupons', None) or []
        preselected = [p for p in raw_preselected if p in valid_detail_codes]

        if not preselected:
            for c in valid_details:
                if c.get("is_selected") and c.get("code") and c.get("code") not in preselected:
                    preselected.append(c.get("code"))

        # ตรวจสอบเพิ่มเติมว่ามีคูปอง Auto Top-up ใน valid_details หรือไม่
        if not preselected:
            for c in valid_details:
                c_desc_rem = f"{c.get('desc', '')} {c.get('remark', '')}"
                if is_topup_coupon_desc(c_desc_rem) and c.get("code") and c.get("code") not in preselected:
                    preselected.append(c.get("code"))

        code_disc_map = {str(d.get("code", "")).strip().upper(): float(d.get("discount", 0.0)) for d in valid_details if d.get("code")}
        pre_discount = sum(code_disc_map.get(p.strip().upper(), 0.0) for p in preselected)

        # คำนวณ Base Price และเป้าหมายส่วนลดที่เป็นไปได้
        base_p = self.get_base_price_for_sku(
            target_sku,
            actual_price=actual_price,
            pre_discount=pre_discount,
            target_discount=target_discount,
            expected_price=expected_price,
            order_date=order_date
        )
        possible_req_discounts = set()
        if target_discount > 0:
            possible_req_discounts.add(round(float(target_discount), 2))
            if pre_discount > 0:
                possible_req_discounts.add(round(float(target_discount) + float(pre_discount), 2))

        if expected_price is not None and base_p > 0:
            diff_from_base = round(float(base_p) - float(expected_price), 2)
            if diff_from_base > 0:
                possible_req_discounts.add(diff_from_base)
            if pre_discount > 0 and (diff_from_base - pre_discount) > 0:
                possible_req_discounts.add(round(diff_from_base - pre_discount, 2))

        # ─── ค้นหาความน่าจะเป็นทุกรูปแบบ (Subset Combinations: 1, 2, 3, 4 ใบ) ───
        matching_combos = []
        import itertools

        max_combo_size = min(4, len(valid_details))
        seen_combos = set()

        for k in range(1, max_combo_size + 1):
            for combo_tuple in itertools.combinations(valid_details, k):
                if require_seller_voucher:
                    if not any(is_seller_voucher_desc(c.get("desc", "")) for c in combo_tuple):
                        continue

                sub_disc = sum(float(c.get('discount', 0.0)) for c in combo_tuple)
                if sub_disc <= 0:
                    continue

                sub_disc_round = round(sub_disc, 2)
                is_disc_match = any(abs(sub_disc - rd) <= 0.05 for rd in possible_req_discounts)

                # ตรวจสอบ Remark Target Price (เช่น 'ราคา 3890')
                is_remark_target_match = False
                matched_remark_text = ""
                has_conflicting_remark_price = False
                has_premature_single_target_match = False
                if expected_price is not None:
                    for c in combo_tuple:
                        rem_p = c.get("remark_target_price") or extract_target_price_from_text(c.get("remark", ""))
                        desc_p = extract_target_price_from_text(c.get("desc", ""))
                        c_target = desc_p if desc_p is not None else rem_p
                        if c_target is not None:
                            if abs(c_target - float(expected_price)) <= 0.05:
                                if k == 1:
                                    is_remark_target_match = True
                                    if desc_p is not None and abs(desc_p - float(expected_price)) <= 0.05:
                                        matched_remark_text = str(c.get("desc", "") or c.get("remark", "")).strip()
                                    else:
                                        matched_remark_text = str(c.get("remark", "") or c.get("desc", "")).strip()
                                else:
                                    # หากมีคูปองใน combo ที่ระบุราคาเป้าหมายตรงกับ expected_price อยู่แล้ว
                                    # การนำคูปองใบอื่นมารวมด้วย (k > 1) จะทำให้ราคาส่วนลดเกินและหลุดจากราคาเป้าหมาย
                                    has_premature_single_target_match = True
                            else:
                                has_conflicting_remark_price = True

                if has_conflicting_remark_price or has_premature_single_target_match:
                    continue

                if is_disc_match or is_remark_target_match:
                    c_codes = [c['code'].strip().upper() for c in combo_tuple]
                    new_tokens = [code for code in c_codes if code not in preselected]
                    pre_tokens = [code for code in c_codes if code in preselected]

                    # ถ้ามีคูปองที่ติดอยู่แล้ว (preselected) และเราต้องการลดราคาเพิ่ม (target_discount > 0)
                    # แต่ combo_tuple นี้ประกอบด้วยคูปองที่เลือกอยู่แล้วทั้งหมด (ไม่มีคูปองใหม่เลย)
                    # หากคูปองที่ติดอยู่แล้วลดได้ตรง target_discount พอดี ให้ใช้ได้
                    if preselected and not new_tokens and target_discount > 0 and not is_remark_target_match:
                        if not (abs(sub_disc - target_discount) <= 0.05):
                            continue

                    expanded_codes = list(c_codes)
                    all_combo_items = list(combo_tuple)
                    # ถ้า combo นี้เป็นคูปองใหม่ที่ลดได้ตรง target_discount และมี preselected อยู่บนหน้าจอ
                    if preselected and not pre_tokens and target_discount > 0:
                        should_combine_pre = False
                        if require_seller_voucher:
                            should_combine_pre = True
                        elif not is_remark_target_match:
                            # 1. ถ้า sub_disc เท่ากับ full discount (target_discount + pre_discount) ห้ามพ่วง เพราะ combo นี้ให้ส่วนลดเต็มจำนวนแล้ว
                            if pre_discount > 0 and abs(sub_disc - (target_discount + pre_discount)) <= 0.05:
                                should_combine_pre = False
                            # 2. ถ้า target_discount > pre_discount และมี expected_price แปลว่า target_discount คือส่วนลดเต็มจำนวนที่มากกว่าคูปองเริ่มต้น (แทนที่คูปองเดิม) ห้ามพ่วง
                            elif expected_price is not None and pre_discount > 0 and abs(sub_disc - target_discount) <= 0.05 and target_discount > pre_discount:
                                should_combine_pre = False
                            # 3. ถ้า sub_disc ลดได้ตรงกับ target_discount (ที่เป็นส่วนต่างเพิ่มเติม incremental) ให้พ่วง preselected ที่ติดอยู่เดิม
                            elif abs(sub_disc - target_discount) <= 0.05:
                                should_combine_pre = True

                        if should_combine_pre and expected_price is not None:
                            # ตรวจสอบว่าคูปองใน preselected มีราคาเป้าหมายขัดแย้งกับ expected_price หรือไม่
                            for p in preselected:
                                p_dict = next((d for d in valid_details if str(d.get("code", "")).strip().upper() == p), None)
                                if p_dict:
                                    p_rem = p_dict.get("remark_target_price") or extract_target_price_from_text(p_dict.get("remark", ""))
                                    p_desc = extract_target_price_from_text(p_dict.get("desc", ""))
                                    p_target = p_desc if p_desc is not None else p_rem
                                    if p_target is not None and abs(p_target - float(expected_price)) > 0.05:
                                        should_combine_pre = False
                                        break
                                    if p_target is not None and abs(p_target - float(expected_price)) <= 0.05:
                                        should_combine_pre = False
                                        break

                        if should_combine_pre:
                            expanded_codes = [p for p in preselected if p not in expanded_codes] + expanded_codes
                            for p in preselected:
                                if p not in c_codes:
                                    p_dict = next((d for d in valid_details if str(d.get("code", "")).strip().upper() == p), None)
                                    if p_dict and p_dict not in all_combo_items:
                                        all_combo_items.append(p_dict)

                    detail_code_order = {d['code'].strip().upper(): idx for idx, d in enumerate(valid_details) if d.get('code')}
                    sorted_codes = sorted(expanded_codes, key=lambda x: (0, preselected.index(x)) if x in preselected else (1, detail_code_order.get(x, 999)))
                    # คำนวณราคาขายสุทธิตั้งต้น (Effective Base Price) และตรวจสอบว่าเมื่อหักชุดคูปองนี้แล้วได้ตรงกับ expected_price จริงหรือไม่
                    if expected_price is not None:
                        if not (len(all_combo_items) == 1 and is_remark_target_match):
                            effective_base_price = self.get_base_price_for_sku(
                                target_sku,
                                actual_price=actual_price,
                                pre_discount=pre_discount,
                                target_discount=target_discount,
                                expected_price=expected_price,
                                order_date=order_date
                            )
                            combo_total_disc = 0.0
                            for c in all_combo_items:
                                cd_c = c.get("couponDetailCash")
                                cd_d = c.get("couponDetailDisc")
                                if (cd_c is not None and str(cd_c).strip() != "") or (cd_d is not None and str(cd_d).strip() != ""):
                                    try:
                                        combo_total_disc += float(cd_c or 0.0) + float(cd_d or 0.0)
                                        continue
                                    except Exception:
                                        pass
                                combo_total_disc += float(c.get('discount', 0.0))

                            calc_net_price = round(effective_base_price - combo_total_disc, 2)
                            if abs(calc_net_price - float(expected_price)) > 0.05:
                                continue

                    combo_key = " ".join(sorted_codes)
                    if combo_key in seen_combos:
                        continue
                    seen_combos.add(combo_key)

                    s_dates = [get_coupon_start_and_end_dates(c)[0] for c in all_combo_items]
                    e_dates = [get_coupon_start_and_end_dates(c)[1] for c in all_combo_items]
                    s_cmps = [to_comparable_datetime(sd) for sd in s_dates if sd]
                    e_cmps = [to_comparable_datetime(ed) for ed in e_dates if ed]

                    latest_start = max(s_cmps) if s_cmps else None
                    shortest_end = min(e_cmps) if e_cmps else None

                    s_val = latest_start.timestamp() if latest_start else 0
                    e_val = shortest_end.timestamp() if shortest_end else 9999999999

                    base_score = max(get_coupon_recency_score(c.get('code', ''), c.get('desc', '')) for c in all_combo_items)
                    if is_remark_target_match:
                        base_score += 100000000
                    if len(sorted_codes) == 1:
                        base_score += 10000000
                    elif all(p in sorted_codes for p in preselected) and preselected:
                        base_score += 5000000

                    remarks = [str(c.get("remark", "") or "").strip() for c in all_combo_items if str(c.get("remark", "") or "").strip()]
                    combo_remark = matched_remark_text if matched_remark_text else (", ".join(remarks) if remarks else "")

                    new_code_tokens = [c for c in sorted_codes if c not in preselected]
                    new_code_val = " ".join(new_code_tokens) or combo_key
                    new_code_disc = sum(code_disc_map.get(c, 0.0) for c in new_code_tokens) if new_code_tokens else sub_disc

                    combo_cash = 0.0
                    combo_disc = 0.0
                    combo_has_split = False
                    for c in all_combo_items:
                        if 'couponDetailCash' in c or 'couponDetailDisc' in c:
                            combo_has_split = True
                            try:
                                combo_cash += float(c.get('couponDetailCash') or 0.0)
                            except Exception:
                                pass
                            try:
                                combo_disc += float(c.get('couponDetailDisc') or 0.0)
                            except Exception:
                                pass

                    total_combo_disc = sum(float(c.get('discount', 0.0)) for c in all_combo_items)
                    if total_combo_disc <= 0:
                        total_combo_disc = sub_disc

                    matching_combos.append({
                        "suggested_code": combo_key,
                        "discount": new_code_disc if new_code_tokens else sub_disc,
                        "total_discount": round(total_combo_disc, 2),
                        "type": "single" if len(sorted_codes) == 1 else "combo",
                        "score": base_score,
                        "s_val": s_val,
                        "e_val": e_val,
                        "start_date": latest_start,
                        "end_date": shortest_end,
                        "remark": combo_remark,
                        "new_code": new_code_val,
                        "preselected_in_combo": [p for p in preselected if p in sorted_codes and p not in new_code_tokens],
                        "pattern_discount": round(total_combo_disc, 2),
                        "couponDetailCash": round(combo_cash, 2) if combo_has_split else "",
                        "couponDetailDisc": round(combo_disc, 2) if combo_has_split else "",
                    })

        best = None
        if matching_combos:
            sort_key = lambda x: (-x["score"], len(x["suggested_code"].split()), -x["s_val"], x["e_val"])
            matching_combos.sort(key=sort_key)
            best = matching_combos[0]

        if not best:
            return None

        final_code = best["suggested_code"]
        new_code_val = best.get("new_code", final_code)
        pre_codes_list = [p for p in preselected if p in final_code.split() and p != new_code_val]

        # สำหรับกรณี SKU ที่มีค่า CP/DC หลายตัว (multi-code):
        final_remark, final_start, final_end = self.resolve_multi_coupon_info(
            final_code,
            expected_price=expected_price,
            default_remark=best.get("remark", ""),
            default_start=best.get("start_date"),
            default_end=best.get("end_date"),
            sku=target_sku
        )

        return {
            "suggested_code": final_code,
            "preselected_codes": pre_codes_list,
            "new_code": new_code_val,
            "discount": best["discount"],
            "incremental_discount": best["discount"],
            "total_discount": best.get("total_discount", best["discount"]),
            "pattern_discount": best.get("pattern_discount", best.get("total_discount", best["discount"])),
            "couponDetailCash": best.get("couponDetailCash", ""),
            "couponDetailDisc": best.get("couponDetailDisc", ""),
            "type": best["type"],
            "start_date": final_start,
            "end_date": final_end,
            "remark": final_remark,
            "suggested_start_date": final_start,
            "suggested_end_date": final_end,
            "suggested_remark": final_remark
        }

    def find_all_matching_coupons_on_smco(
        self,
        target_discount: float,
        expected_price: Optional[float] = None,
        order_date: Any = None,
        sku: Optional[str] = None,
        require_seller_voucher: bool = False,
        actual_price: Optional[float] = None
    ) -> list[dict]:
        """
        สแกนหาคูปองทั้งหมด (ทั้งเดี่ยวและคอมโบ CP/DC ทุกรูปแบบ โดยไม่เอา OC/DC ปรับมือ)
        บนหน้าเว็บ SMCO ที่ตรงกับเงื่อนไข:
        1. วันที่ครอบคลุม order_date
        2. มีผลรวมส่วนลดตรงกับส่วนต่างที่ต้องลด หรือมี Remark ระบุราคาเป้าหมายตรงกับ expected_price
        ส่งกลับเป็น list of candidate dict ทุกวิธี เพื่อนำเข้า Conflict Resolver หากมีมากกว่า 1 วิธี
        """
        details = list(getattr(self, 'last_scanned_smco_coupon_details', []))

        target_sku = sku or getattr(self, '_current_reconcile_sku', '')
        if target_sku:
            try:
                agg = self.get_aggregated_combo_coupons(target_sku, order_date=order_date)
                if agg:
                    existing_codes = {d.get("code") for d in details}
                    for a in agg:
                        if a.get("code") not in existing_codes:
                            details.append(a)
                        else:
                            for idx_d, d_item in enumerate(details):
                                if d_item.get("code") == a.get("code"):
                                    if float(a.get("discount", 0.0)) > 0:
                                        details[idx_d]["discount"] = a["discount"]
                                        details[idx_d]["raw_discount"] = a["raw_discount"]
                                    if a.get("remark"):
                                        details[idx_d]["remark"] = a["remark"]
                                    if a.get("start_date"):
                                        details[idx_d]["start_date"] = a["start_date"]
                                    if a.get("end_date"):
                                        details[idx_d]["end_date"] = a["end_date"]
                                    for k_copy in ("couponDetailCash", "couponDetailDisc", "couponType", "cash_disc"):
                                        if k_copy in a:
                                            details[idx_d][k_copy] = a[k_copy]
            except Exception as ex_agg:
                logger.debug(f"[find_all_matching_coupons_on_smco] Error aggregating for {target_sku}: {ex_agg}")

        if not details or (target_discount <= 0 and expected_price is None):
            return []

        parsed_order_date = parse_smart_date(order_date) if order_date else None

        def is_coupon_valid(c_dict: dict) -> bool:
            return is_coupon_valid_for_order(c_dict, parsed_order_date)

        all_cp_dc_coupons = [
            c for c in details
            if c.get("code") and not str(c["code"]).strip().upper().startswith("IS")
        ]
        valid_details = [c for c in all_cp_dc_coupons if is_coupon_valid(c)]

        if require_seller_voucher:
            valid_details = [c for c in valid_details if is_seller_voucher_desc(c.get("desc", ""))]

        valid_detail_codes = {d.get("code") for d in valid_details if d.get("code")}
        raw_preselected = getattr(self, 'last_preselected_smco_coupons', None) or []
        preselected = [p for p in raw_preselected if p in valid_detail_codes]

        if not preselected:
            for c in valid_details:
                if c.get("is_selected") and c.get("code") and c.get("code") not in preselected:
                    preselected.append(c.get("code"))

        # ตรวจสอบเพิ่มเติมว่ามีคูปอง Auto Top-up ใน valid_details หรือไม่
        if not preselected:
            for c in valid_details:
                c_desc_rem = f"{c.get('desc', '')} {c.get('remark', '')}"
                if is_topup_coupon_desc(c_desc_rem) and c.get("code") and c.get("code") not in preselected:
                    preselected.append(c.get("code"))

        code_disc_map = {str(d.get("code", "")).strip().upper(): float(d.get("discount", 0.0)) for d in valid_details if d.get("code")}
        pre_discount = sum(code_disc_map.get(p.strip().upper(), 0.0) for p in preselected)

        base_p = self.get_base_price_for_sku(
            target_sku,
            actual_price=actual_price,
            pre_discount=pre_discount,
            target_discount=target_discount,
            expected_price=expected_price,
            order_date=order_date
        )
        possible_req_discounts = set()
        if target_discount > 0:
            possible_req_discounts.add(round(float(target_discount), 2))
            if pre_discount > 0:
                possible_req_discounts.add(round(float(target_discount) + float(pre_discount), 2))

        if expected_price is not None and base_p > 0:
            diff_from_base = round(float(base_p) - float(expected_price), 2)
            if diff_from_base > 0:
                possible_req_discounts.add(diff_from_base)
            if pre_discount > 0 and (diff_from_base - pre_discount) > 0:
                possible_req_discounts.add(round(diff_from_base - pre_discount, 2))

        results = []
        seen_codes = set()
        import itertools

        max_combo_size = min(4, len(valid_details))
        for k in range(1, max_combo_size + 1):
            for combo_tuple in itertools.combinations(valid_details, k):
                if require_seller_voucher:
                    if not any(is_seller_voucher_desc(c.get("desc", "")) for c in combo_tuple):
                        continue

                sub_disc = sum(float(c.get('discount', 0.0)) for c in combo_tuple)
                if sub_disc <= 0:
                    continue

                is_disc_match = any(abs(sub_disc - rd) <= 0.05 for rd in possible_req_discounts)

                is_remark_target_match = False
                matched_remark_text = ""
                has_conflicting_remark_price = False
                has_premature_single_target_match = False
                if expected_price is not None:
                    for c in combo_tuple:
                        rem_p = c.get("remark_target_price") or extract_target_price_from_text(c.get("remark", ""))
                        desc_p = extract_target_price_from_text(c.get("desc", ""))
                        c_target = desc_p if desc_p is not None else rem_p
                        if c_target is not None:
                            if abs(c_target - float(expected_price)) <= 0.05:
                                if k == 1:
                                    is_remark_target_match = True
                                    if desc_p is not None and abs(desc_p - float(expected_price)) <= 0.05:
                                        matched_remark_text = str(c.get("desc", "") or c.get("remark", "")).strip()
                                    else:
                                        matched_remark_text = str(c.get("remark", "") or c.get("desc", "")).strip()
                                else:
                                    # หากมีคูปองใน combo ที่ระบุราคาเป้าหมายตรงกับ expected_price อยู่แล้ว
                                    # การนำคูปองใบอื่นมารวมด้วย (k > 1) จะทำให้ราคาส่วนลดเกินและหลุดจากราคาเป้าหมาย
                                    has_premature_single_target_match = True
                            else:
                                has_conflicting_remark_price = True

                if has_conflicting_remark_price or has_premature_single_target_match:
                    continue

                if is_disc_match or is_remark_target_match:
                    c_codes = [c['code'].strip().upper() for c in combo_tuple]
                    new_tokens = [code for code in c_codes if code not in preselected]
                    pre_tokens = [code for code in c_codes if code in preselected]

                    # ถ้ามีคูปองที่ติดอยู่แล้ว (preselected) และเราต้องการลดราคาเพิ่ม (target_discount > 0)
                    # แต่ combo_tuple นี้ประกอบด้วยคูปองที่เลือกอยู่แล้วทั้งหมด (ไม่มีคูปองใหม่เลย)
                    # หากคูปองที่ติดอยู่แล้วลดได้ตรง target_discount พอดี ให้ใช้ได้
                    if preselected and not new_tokens and target_discount > 0 and not is_remark_target_match:
                        if not (abs(sub_disc - target_discount) <= 0.05):
                            continue

                    expanded_codes = list(c_codes)
                    all_combo_items = list(combo_tuple)
                    # ถ้า combo นี้เป็นคูปองใหม่ที่ลดได้ตรง target_discount (ที่เป็นส่วนต่างเพิ่มเติม incremental) และมี preselected อยู่บนหน้าจอ
                    if preselected and not pre_tokens and target_discount > 0:
                        should_combine_pre = False
                        if require_seller_voucher:
                            should_combine_pre = True
                        elif not is_remark_target_match:
                            # 1. ถ้า sub_disc เท่ากับ full discount (target_discount + pre_discount) ห้ามพ่วง เพราะ combo นี้ให้ส่วนลดเต็มจำนวนแล้ว
                            if pre_discount > 0 and abs(sub_disc - (target_discount + pre_discount)) <= 0.05:
                                should_combine_pre = False
                            # 2. ถ้า target_discount > pre_discount และมี expected_price แปลว่า target_discount คือส่วนลดเต็มจำนวนที่มากกว่าคูปองเริ่มต้น (แทนที่คูปองเดิม) ห้ามพ่วง
                            elif expected_price is not None and pre_discount > 0 and abs(sub_disc - target_discount) <= 0.05 and target_discount > pre_discount:
                                should_combine_pre = False
                            # 3. ถ้า sub_disc ลดได้ตรงกับ target_discount (ที่เป็นส่วนต่างเพิ่มเติม incremental) ให้พ่วง preselected ที่ติดอยู่เดิม
                            elif abs(sub_disc - target_discount) <= 0.05:
                                should_combine_pre = True

                        if should_combine_pre and expected_price is not None:
                            # ตรวจสอบว่าคูปองใน preselected มีราคาเป้าหมายขัดแย้งกับ expected_price หรือไม่
                            for p in preselected:
                                p_dict = next((d for d in valid_details if str(d.get("code", "")).strip().upper() == p), None)
                                if p_dict:
                                    p_rem = p_dict.get("remark_target_price") or extract_target_price_from_text(p_dict.get("remark", ""))
                                    p_desc = extract_target_price_from_text(p_dict.get("desc", ""))
                                    p_target = p_desc if p_desc is not None else p_rem
                                    if p_target is not None and abs(p_target - float(expected_price)) > 0.05:
                                        should_combine_pre = False
                                        break
                                    if p_target is not None and abs(p_target - float(expected_price)) <= 0.05:
                                        should_combine_pre = False
                                        break

                        if should_combine_pre:
                            expanded_codes = [p for p in preselected if p not in expanded_codes] + expanded_codes
                            for p in preselected:
                                if p not in c_codes:
                                    p_dict = next((d for d in valid_details if str(d.get("code", "")).strip().upper() == p), None)
                                    if p_dict and p_dict not in all_combo_items:
                                        all_combo_items.append(p_dict)

                    detail_code_order = {d['code'].strip().upper(): idx for idx, d in enumerate(valid_details) if d.get('code')}
                    sorted_codes = sorted(expanded_codes, key=lambda x: (0, preselected.index(x)) if x in preselected else (1, detail_code_order.get(x, 999)))
                    # คำนวณราคาขายสุทธิตั้งต้น (Effective Base Price) และตรวจสอบว่าเมื่อหักชุดคูปองนี้แล้วได้ตรงกับ expected_price จริงหรือไม่
                    if expected_price is not None:
                        if not (len(all_combo_items) == 1 and is_remark_target_match):
                            effective_base_price = self.get_base_price_for_sku(
                                target_sku,
                                actual_price=actual_price,
                                pre_discount=pre_discount,
                                target_discount=target_discount,
                                expected_price=expected_price,
                                order_date=order_date
                            )
                            combo_total_disc = 0.0
                            for c in all_combo_items:
                                cd_c = c.get("couponDetailCash")
                                cd_d = c.get("couponDetailDisc")
                                if (cd_c is not None and str(cd_c).strip() != "") or (cd_d is not None and str(cd_d).strip() != ""):
                                    try:
                                        combo_total_disc += float(cd_c or 0.0) + float(cd_d or 0.0)
                                        continue
                                    except Exception:
                                        pass
                                combo_total_disc += float(c.get('discount', 0.0))

                            calc_net_price = round(effective_base_price - combo_total_disc, 2)
                            if abs(calc_net_price - float(expected_price)) > 0.05:
                                continue

                    combo_code = " ".join(sorted_codes)
                    if combo_code in seen_codes:
                        continue
                    seen_codes.add(combo_code)

                    s_dates = [get_coupon_start_and_end_dates(c)[0] for c in all_combo_items]
                    e_dates = [get_coupon_start_and_end_dates(c)[1] for c in all_combo_items]
                    s_cmps = [to_comparable_datetime(sd) for sd in s_dates if sd]
                    e_cmps = [to_comparable_datetime(ed) for ed in e_dates if ed]

                    latest_start = max(s_cmps) if s_cmps else None
                    shortest_end = min(e_cmps) if e_cmps else None

                    remarks = [str(c.get("remark", "") or "").strip() for c in all_combo_items if str(c.get("remark", "") or "").strip()]
                    combo_remark = matched_remark_text if matched_remark_text else (", ".join(remarks) if remarks else "")

                    combo_cash = 0.0
                    combo_disc = 0.0
                    combo_has_split = False
                    for c in all_combo_items:
                        if 'couponDetailCash' in c or 'couponDetailDisc' in c:
                            combo_has_split = True
                            try:
                                combo_cash += float(c.get('couponDetailCash') or 0.0)
                            except Exception:
                                pass
                            try:
                                combo_disc += float(c.get('couponDetailDisc') or 0.0)
                            except Exception:
                                pass

                    total_combo_disc = sum(float(c.get('discount', 0.0)) for c in all_combo_items)
                    if total_combo_disc <= 0:
                        total_combo_disc = sub_disc

                    results.append({
                        "cp_name": combo_code,
                        "oc_amount": "",
                        "dc_amount": "",
                        "start_date": latest_start,
                        "end_date": shortest_end,
                        "remark": combo_remark,
                        "source": "SMCO",
                        # เก็บส่วนลดของ pattern นี้ (cash+disc รวม) เพื่อให้ตอนบันทึก
                        # cp_data แต่ละแถวเห็นส่วนลดของตัวเอง ไม่ใช่แค่ sale_price
                        # เดียวกันทุกแถวแล้วแยกไม่ออกว่าแต่ละ cp ลดเท่าไร
                        "pattern_discount": round(total_combo_disc, 2),
                        "couponDetailCash": round(combo_cash, 2) if combo_has_split else "",
                        "couponDetailDisc": round(combo_disc, 2) if combo_has_split else "",
                    })

        return results




    # ══════════════════════════════════════════════════════════════════════════
    # COUPON SELECTION & ADJUSTMENTS ON POS CART
    # ══════════════════════════════════════════════════════════════════════════
    def cp_sonic_blow_process(self, item_no: int, cp_no: str, mode: str = "auto_inv") -> bool:
        """
        เลือก coupon สำหรับสินค้าที่ระบุ รองรับ 2 รูปแบบการทำงาน:
        1. mode="auto_inv" (Default สำหรับระบบบอทอัตโนมัติ):
           - ทำงานตาม cp_data / candidate target แบบสมบูรณ์
           - คูปองเป้าหมายที่ยังไม่เลือก -> กดเลือก (Select)
           - คูปองที่ไม่ใช่เป้าหมายแต่ถูกระบบ POS ติ๊กไว้ล่วงหน้า (เช่น Auto Top-up) -> กดปลดออก (Deselect)
           - คูปองที่สถานะตรงอยู่แล้วจะไม่กดซ้ำ
        2. mode="manual" (สำหรับปุ่ม Demonic CP ใน GUI):
           - ทำงานแบบ Manual Toggle โดยตรง
           - กดเฉพาะคูปองที่ระบุใน cp_no และไม่แตะต้องคูปองตัวอื่น

        Args:
            item_no (int): เลขลำดับสินค้า (1-indexed)
            cp_no (str): ลำดับคูปอง (ตัวเลข) หรือ รหัสคูปอง (ข้อความ) แยกด้วยเว้นวรรคหรือเครื่องหมายจุลภาค
            mode (str): "auto_inv" หรือ "manual" (default: "auto_inv")
        """
        item_idx = int(item_no) - 1
        raw_tokens = []
        for part in str(cp_no).split(','):
            for token in part.split():
                if token.strip():
                    raw_tokens.append(token.strip())

        if not raw_tokens:
            return False

        # * สำหรับหน้าเลือก coupon เก็บชื่อ coupon ที่เลือกแต่ละตัว เพื่อนำไปใช้กับ SKU ถัดไป
        cp_target_names = []

        cp_name_loc = "//div[@ng-show='posbook.data.cnFormPaymentId===undefined']//span[@class='text-primary price-sku-h1 ng-binding']"
        selected_cp_btn_loc = "//div[@ng-show='posbook.data.cnFormPaymentId===undefined']//button[@ng-click='selectCoupon(oms.currentProductByProcessCoupon,pmt)']"

        demonic_ordered_items_list = self.app.correct_sku_pattern(
            self.app.items[item_idx]['เลขอ้างอิง SKU (SKU Reference No.)']
        )
        logger.debug(f"[cp_sonic_blow_process] mode={mode}, demonic_ordered_items_list: {demonic_ordered_items_list}")
        logger.debug(f"[cp_sonic_blow_process] raw_tokens: {raw_tokens}")

        self.driver.switch_to.window(self.bot.merged_dict['SMCO :: เปิดการขาย'])
        green_agree_btn_xpath = 'button[ng-click="okCoupon()"]'

        any_success = False

        # * Loop ผ่านแต่ละ item ในรายการสินค้า (สำหรับ pattern ที่ 1 รายการมีหลาย SKU เช่น SP2-001610+SP2-001611+...)
        for idx, item in enumerate(demonic_ordered_items_list):
            item_position = idx + 1
            logger.debug(f"[cp_sonic_blow_process] item [{item_position}/{len(demonic_ordered_items_list)}]: {item}")

            # ดึงข้อมูลรายการสินค้าบนหน้าเว็บใหม่ทุกรอบของแต่ละสินค้า เพื่อรองรับความเปลี่ยนแปลงของหน้าเว็บและตำแหน่งที่อาจสลับได้เสมอ!
            try:
                item_texts = self.driver.execute_script("""
                    return Array.from(document.querySelectorAll('.col-sm-12.panel.panel-default.ng-scope')).map(el => el.innerText);
                """)
            except Exception as e:
                logger.debug(f"ไม่สามารถดึงข้อมูลรายการสินค้าจากหน้าเว็บได้: {e}")
                item_texts = []

            # สร้าง dict mapping ระหว่าง SKU -> Index สำหรับรอบนั้นๆ
            sku_to_index = {}
            for pos_idx, text in enumerate(item_texts):
                if item in text:
                    sku_to_index[item] = pos_idx
                    break

            if item not in sku_to_index:
                logger.debug(f"ไม่พบ SKU: {item} ในรายการขายหน้าเว็บ (ข้าม)")
                continue

            target_idx = sku_to_index[item]
            logger.debug(f"เจอสินค้า {item} ที่ตำแหน่ง Index: {target_idx}")

            try:
                # * คลิกปุ่ม coupon เพื่อเปิดหน้ารายการ coupon (มี retry ด้วย Selenium ปกติ)
                modal_opened = False
                for attempt in range(2):
                    try:
                        panels = self.driver.find_elements(By.CSS_SELECTOR, '.col-sm-12.panel.panel-default.ng-scope')
                        target_panel = panels[target_idx] if (0 <= target_idx < len(panels)) else None
                        cp_btn_xpath = None

                        if target_panel is not None:
                            scoped_btns = target_panel.find_elements(
                                By.XPATH, ".//button[contains(@class,'btn-coupon') and contains(@ng-click,'display')]"
                            )
                            if not scoped_btns:
                                scoped_btns = target_panel.find_elements(By.XPATH, ".//button[contains(@class,'btn-coupon')]")
                            if scoped_btns:
                                cp_btn_xpath = scoped_btns[0]

                        # Fallback สำหรับกรณีโครงสร้าง DOM พิเศษ
                        if cp_btn_xpath is None:
                            item_list_cp_btn_elements = self.driver.find_elements(
                                By.XPATH, "//button[contains(@class,'btn-coupon') and contains(@ng-click,'display')]"
                            )
                            if target_idx < len(item_list_cp_btn_elements):
                                cp_btn_xpath = item_list_cp_btn_elements[target_idx]

                        if cp_btn_xpath is None:
                            logger.debug(f"ดึงปุ่ม coupon ของ {item} ไม่สำเร็จ (ไม่พบคอนเทนเนอร์ปุ่ม)")
                            break

                        try:
                            self.driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", cp_btn_xpath)
                        except Exception:
                            pass
                        cp_btn_xpath.click()

                        # ตรวจสอบว่า modal เปิดขึ้นมาจริง
                        for _ in range(8):
                            c_btns = self.driver.find_elements(By.XPATH, selected_cp_btn_loc)
                            if c_btns and any(b.is_displayed() for b in c_btns):
                                modal_opened = True
                                break
                            time.sleep(0.05)

                        if modal_opened:
                            break
                    except Exception:
                        time.sleep(0.05)

                if not modal_opened:
                    logger.debug(f"ไม่สามารถเปิดหน้าต่างคูปองของ {item} ได้")
                    continue

                # ดึงข้อมูลชื่อคูปองและปุ่มบนหน้าจอสดๆ เสมอ
                cp_name_elements = self.driver.find_elements(By.XPATH, cp_name_loc)
                cp_btn_elements = self.driver.find_elements(By.XPATH, selected_cp_btn_loc)

                if not cp_name_elements or not cp_btn_elements:
                    logger.debug("ไม่พบรายการคูปองหรือปุ่มคูปองบนหน้าจอ")
                    continue

                if mode == "manual":
                    # ══════════════════════════════════════════════════════════════════
                    # 1. รูปแบบ MANUAL (TOGGLE): คลิกเฉพาะคูปองที่ผู้ใช้ระบุโดยไม่แตะต้องคูปองอื่น
                    # ══════════════════════════════════════════════════════════════════
                    for token in raw_tokens:
                        target_btn_idx = -1
                        if not token.isdigit():
                            token_clean = token.replace(" ", "").upper()
                            for r_idx in range(min(len(cp_name_elements), len(cp_btn_elements))):
                                row_cp_name = cp_name_elements[r_idx].text.replace(" ", "").upper()
                                if token_clean in row_cp_name:
                                    target_btn_idx = r_idx
                                    break
                        else:
                            original_idx = int(token) - 1
                            if 0 <= original_idx < len(cp_btn_elements):
                                target_btn_idx = original_idx

                        if 0 <= target_btn_idx < len(cp_btn_elements):
                            btn_el = cp_btn_elements[target_btn_idx]
                            row_name = cp_name_elements[target_btn_idx].text if target_btn_idx < len(cp_name_elements) else token
                            logger.info(f"🔘 [Manual Toggle] สลับสถานะคูปอง: [{row_name}] สำหรับ {item}")
                            self.app.update_log(f"🔘 [Manual] สลับคูปอง: [{row_name}] สำหรับ SKU: {item}")
                            try:
                                self.driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", btn_el)
                            except Exception:
                                pass
                            btn_el.click()
                            time.sleep(0.1)
                            any_success = True
                        else:
                            logger.debug(f"[Manual Toggle] ไม่พบคูปอง: {token}")

                else:
                    # ══════════════════════════════════════════════════════════════════
                    # 2. รูปแบบ AUTO_INV: ปรับสถานะตาม cp_data / candidate target 100%
                    #    - เลือกคูปองเป้าหมายที่ยังไม่ถูกเลือก (Select)
                    #    - ปลดคูปองส่วนเกินหรือ Auto Top-up ออก (Deselect)
                    #    - ไม่คลิกซ้ำหากสถานะถูกต้องอยู่แล้ว
                    # ══════════════════════════════════════════════════════════════════
                    desired_target_names = set()
                    for token in raw_tokens:
                        if not token.isdigit():
                            desired_target_names.add(token.replace(" ", "").upper())
                        else:
                            num_idx = int(token) - 1
                            if 0 <= num_idx < len(cp_name_elements):
                                desired_target_names.add(cp_name_elements[num_idx].text.replace(" ", "").upper())

                    logger.debug(f"[{item}] [Auto-Inv] ชุดคูปองเป้าหมายที่ต้องการ: {desired_target_names}")

                    for r_idx in range(min(len(cp_name_elements), len(cp_btn_elements))):
                        name_el = cp_name_elements[r_idx]
                        btn_el = cp_btn_elements[r_idx]
                        row_cp_name = name_el.text.replace(" ", "").upper()

                        btn_class = str(btn_el.get_attribute("class") or "").lower()
                        btn_text = str(btn_el.text or "").strip().lower()
                        is_currently_selected = (
                            "btn-primary" in btn_class
                            or "btn-info" in btn_class
                            or "selected" in btn_text
                            or "เลือกแล้ว" in btn_text
                        )

                        should_be_selected = any(target in row_cp_name for target in desired_target_names)

                        if should_be_selected and not is_currently_selected:
                            logger.info(f"🔘 [Auto-Inv] กดเลือกคูปองเป้าหมาย: [{row_cp_name}] สำหรับ {item}")
                            self.app.update_log(f"🔘 เลือกคูปอง: [{row_cp_name}] สำหรับ SKU: {item}")
                            try:
                                self.driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", btn_el)
                            except Exception:
                                pass
                            btn_el.click()
                            time.sleep(0.1)
                            any_success = True

                        elif not should_be_selected and is_currently_selected:
                            logger.info(f"🔄 [Auto-Inv] ปลดคูปองส่วนเกิน/Auto Top-up ออก: [{row_cp_name}] สำหรับ {item}")
                            self.app.update_log(f"🔄 ปลดคูปองส่วนเกิน/Auto Top-up: [{row_cp_name}] ออกสำหรับ SKU: {item}")
                            try:
                                self.driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", btn_el)
                            except Exception:
                                pass
                            btn_el.click()
                            time.sleep(0.1)
                            any_success = True

                # * กดยืนยัน (ครั้งเดียวหลังจากปรับสถานะครบทุก coupon แล้วสำหรับ SKU นี้)
                logger.debug(f"click OK ในรอบของ: {item}, ชุดคูปองเป้าหมาย: {desired_target_names}")
                try:
                    agree_btns = self.driver.find_elements(By.CSS_SELECTOR, green_agree_btn_xpath)
                    if agree_btns and agree_btns[0].is_displayed():
                        agree_btns[0].click()
                    else:
                        self.driver.find_element(By.CSS_SELECTOR, green_agree_btn_xpath).click()
                except Exception:
                    pass

                # รอให้ modal และ backdrop ปิดสนิท (ไม่หลงเหลือ backdrop ที่บังคลิกรายการถัดไป)
                for _ in range(8):
                    backdrops = self.driver.find_elements(
                        By.CSS_SELECTOR, 'body > div.modal-backdrop, .modal-backdrop, div.modal.in, div.modal.show'
                    )
                    if not any(b.is_displayed() for b in backdrops):
                        break
                    time.sleep(0.05)

            except Exception as err:
                print("Demonic CP Bot inner Exception Error:", err)
                try:
                    agree_btns = self.driver.find_elements(By.CSS_SELECTOR, green_agree_btn_xpath)
                    if agree_btns and agree_btns[0].is_displayed():
                        agree_btns[0].click()
                except Exception:
                    pass
                for _ in range(8):
                    backdrops = self.driver.find_elements(By.CSS_SELECTOR, 'body > div.modal-backdrop, .modal-backdrop')
                    if not any(b.is_displayed() for b in backdrops):
                        break
                    time.sleep(0.05)

        logger.debug(f"[cp_sonic_blow_process] Done selecting coupons: {cp_target_names}")
        if any_success:
            for it in demonic_ordered_items_list:
                self._track_adjustment(it, 'CP')
        return any_success

    def get_existing_panel_coupons(self, item_no_1indexed: int) -> list:
        """ดึงรหัสคูปอง (CP/DC) ที่ปรากฏอยู่บน Item Panel ของสินค้านั้นบนหน้า POS Cart"""
        found_codes = []
        try:
            panels = self.driver.find_elements(By.CSS_SELECTOR, '.col-sm-12.panel.panel-default.ng-scope')
            if 1 <= item_no_1indexed <= len(panels):
                target_panel = panels[item_no_1indexed - 1]
                # 1. จาก tooltip elements
                tooltip_elements = target_panel.find_elements(By.XPATH, ".//a[@data-toggle='tooltip'] | .//*[@data-toggle='tooltip']")
                for el in tooltip_elements:
                    text = el.text or ""
                    title = el.get_attribute("title") or el.get_attribute("data-original-title") or ""
                    combined = f"{text} {title}".upper()
                    matches = re.findall(r'\b((?:CP|DC)\d+)\b', combined)
                    for m in matches:
                        if m not in found_codes:
                            found_codes.append(m)

                # 2. จาก coupon label / badge elements เฉพาะ (ไม่ค้นหาจาก text ทั้ง panel ป้องกันดึงข้อความขยะ/SKU อื่น)
                badge_elements = target_panel.find_elements(
                    By.XPATH,
                    ".//span[contains(@class, 'label')] | .//span[contains(@class, 'badge')] | .//span[contains(@class, 'coupon')] | .//a[contains(@class, 'coupon')]"
                )
                for b_el in badge_elements:
                    b_text = (b_el.text or "").upper()
                    matches = re.findall(r'\b((?:CP|DC)\d+)\b', b_text)
                    for m in matches:
                        if m not in found_codes:
                            found_codes.append(m)
        except Exception as e:
            print(f"[get_existing_panel_coupons] Error: {e}")
        return found_codes

    def get_product_coupon_flags(self, sku: str) -> list:
        """อ่านอย่างเดียว: ค่า couponType/basicFlag/conditionFlag ของทุกคูปองใน productCouponDetail จาก Response ที่แคชไว้ของ SKU นั้น (ใช้สำหรับดูค่าจริงใน log)"""
        out = []
        cache = getattr(self, '_product_master_cache', None) or {}
        keys = {str(sku).strip().upper()}
        try:
            keys.add(str(self.sku_formater(str(sku))).strip().upper())
        except Exception:
            pass
        seen = set()
        for k in keys:
            for rec in (cache.get(k) or []):
                if not isinstance(rec, dict):
                    continue
                for cp_it in rec.get("productCouponDetail") or rec.get("coupons") or []:
                    if not isinstance(cp_it, dict):
                        continue
                    code = str(cp_it.get("couponCode") or cp_it.get("code") or "").strip().upper()
                    if not code or code in seen:
                        continue
                    seen.add(code)
                    out.append({
                        "code": code,
                        "couponType": cp_it.get("couponType"),
                        "basicFlag": cp_it.get("basicFlag"),
                        "conditionFlag": cp_it.get("conditionFlag"),
                    })
        return out

    def scan_matching_cp_candidates_on_smco(self, item_no: int, cp_candidates: list, required_seller_voucher: float = 0.0, order_date: Any = None) -> list:
        """
        สแกนดูคูปองทั้งหมดบนหน้าต่าง Modal ของ SMCO แล้วจับคู่กับ cp_candidates
        ส่งกลับ list ของ candidate ที่พบคูปองบนหน้าเว็บ SMCO จริง (หรือ candidate ที่ไม่จำเป็นต้องใช้ CP)
        หากระบุ required_seller_voucher > 0 จะบังคับว่า candidate นั้นต้องมีคูปอง Seller Voucher ที่มีมูลค่าตรงกันพอดี
        """
        self.last_preselected_smco_coupons = []
        item_idx = int(item_no) - 1
        demonic_ordered_items_list: list = self.app.correct_sku_pattern(self.app.items[item_idx]['เลขอ้างอิง SKU (SKU Reference No.)'])
        self.driver.switch_to.window(self.bot.merged_dict['SMCO :: เปิดการขาย'])

        green_agree_btn_xpath = 'button[ng-click="okCoupon()"]'
        cp_name_loc = "//div[@ng-show='posbook.data.cnFormPaymentId===undefined']//span[@class='text-primary price-sku-h1 ng-binding']"
        target_idx = None

        for idx, item in enumerate(demonic_ordered_items_list):
            try:
                item_texts = self.driver.execute_script("""
                    return Array.from(document.querySelectorAll('.col-sm-12.panel.panel-default.ng-scope')).map(el => el.innerText);
                """)
            except Exception:
                item_texts = []

            for pos_idx, text in enumerate(item_texts):
                if item in text:
                    target_idx = pos_idx
                    break
            if target_idx is not None:
                break

        if target_idx is None:
            return []

        try:
            # ดึงรหัสคูปองเริ่มต้น (Default CP/DC) ที่ติดอยู่บน Item Panel บน POS Cart ก่อนเปิด Modal
            panel_codes = self.get_existing_panel_coupons(item_no)

            panels = self.driver.find_elements(By.CSS_SELECTOR, '.col-sm-12.panel.panel-default.ng-scope')
            target_panel = panels[target_idx] if (0 <= target_idx < len(panels)) else None

            scan_btn = None
            if target_panel is not None:
                scoped_cp_btns = target_panel.find_elements(
                    By.XPATH, ".//button[contains(@class,'btn-coupon') and contains(@ng-click,'display')]"
                )
                if not scoped_cp_btns:
                    scoped_cp_btns = target_panel.find_elements(By.XPATH, ".//button[contains(@class,'btn-coupon')]")
                if scoped_cp_btns:
                    scan_btn = scoped_cp_btns[0]

            if scan_btn is None:
                item_list_cp_btn_elements = self.driver.find_elements(
                    By.XPATH, "//button[contains(@class,'btn-coupon') and contains(@ng-click,'display')]"
                )
                if target_idx < len(item_list_cp_btn_elements):
                    scan_btn = item_list_cp_btn_elements[target_idx]

            if scan_btn is None:
                return []

            #/ เปิด Modal ดูรายการคูปองที่มีบนหน้าเว็บ ###########################################################################################################
            try:
                self.driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", scan_btn)
            except Exception:
                pass
            scan_btn.click()

            # Dynamic Smart Wait สูงสุด 3.0 วินาที (30 * 0.1s) รองรับสินค้าเซ็ตหลาย SKU และ AngularJS render
            for _ in range(30):
                cp_name_elements = self.driver.find_elements(By.XPATH, cp_name_loc)
                if cp_name_elements and any(b.is_displayed() for b in cp_name_elements):
                    break
                modal_items = self.driver.find_elements(By.XPATH, "//div[contains(@class,'list-group-item')]")
                if modal_items and any(m.is_displayed() for m in modal_items):
                    break
                time.sleep(0.1)

            cp_name_elements = self.driver.find_elements(By.XPATH, cp_name_loc)
            smco_coupon_names = [el.text.replace(" ", "").upper() for el in cp_name_elements if el.text.strip()]
            self.last_scanned_smco_coupons = [el.text.strip() for el in cp_name_elements if el.text.strip()]

            # ดึงรายการคูปองพร้อมส่วนลดและคำอธิบายจาก XPath ที่ระบุ
            scanned_details = []
            try:
                list_items = self.driver.find_elements(
                    By.XPATH, "//div[contains(@ng-show, 'posbook.data.cnFormPaymentId===undefined')]/div[contains(@class,'row list-group-item ng-scope')]"
                )
                if not list_items:
                    list_items = self.driver.find_elements(By.XPATH, "//div[contains(@class, 'row list-group-item')]")

                for item_el in list_items:
                    # 1. ค้นหารหัสคูปอง (Coupon Code)
                    name_spans = item_el.find_elements(
                        By.XPATH, ".//span[@class='text-primary price-sku-h1 ng-binding' or contains(@class,'price-sku-h1')]"
                    )
                    c_name = name_spans[0].text.strip() if name_spans else ""
                    item_text_str = str(item_el.text) if hasattr(item_el, 'text') and not isinstance(item_el.text, MagicMock if 'MagicMock' in globals() else type(None)) else ""
                    if not item_text_str and hasattr(item_el, 'text') and isinstance(item_el.text, str):
                        item_text_str = item_el.text

                    if not c_name and item_text_str:
                        m_code = re.search(r'\b(CP\d+|DC\d+)\b', item_text_str)
                        if m_code:
                            c_name = m_code.group(1)

                    # 2. ค้นหาคำอธิบาย, Remark, และช่วงวันที่ (Date Range)
                    c_desc = ""
                    c_remark = ""
                    c_start_date = None
                    c_end_date = None
                    is_expired = False

                    if item_text_str:
                        if "ส่วนลดหมดอายุ" in item_text_str:
                            is_expired = True
                        s_dt, e_dt = extract_coupon_date_range(item_text_str)
                        if s_dt and e_dt:
                            c_start_date, c_end_date = s_dt, e_dt

                    desc_spans = item_el.find_elements(
                        By.XPATH, ".//span[@ng-show='pmt.couponDesc !== undefined' or contains(@class,'font-color-secondary')]"
                    )
                    for ds in desc_spans:
                        t = ds.text.strip() if hasattr(ds, 'text') and isinstance(ds.text, str) else str(getattr(ds, 'text', ''))
                        if not t:
                            continue
                        if not c_start_date or not c_end_date:
                            s_dt, e_dt = extract_coupon_date_range(t)
                            if s_dt and e_dt:
                                c_start_date, c_end_date = s_dt, e_dt
                        if "ส่วนลดหมดอายุ" in t:
                            is_expired = True
                        if not c_desc or is_seller_voucher_desc(t):
                            c_desc = t
                            if is_seller_voucher_desc(t):
                                break

                    # ค้นหา Remark จาก couponDetailRemark หรือ fallback spans
                    fallback_desc_spans = item_el.find_elements(
                        By.XPATH, ".//span[contains(@ng-show, 'couponDetailRemark') or contains(@class, 'font-color')]"
                    )
                    for fb_el in fallback_desc_spans:
                        fb_text = fb_el.text.strip() if hasattr(fb_el, 'text') and isinstance(fb_el.text, str) else str(getattr(fb_el, 'text', ''))
                        if fb_text:
                            if not c_start_date or not c_end_date:
                                s_dt, e_dt = extract_coupon_date_range(fb_text)
                                if s_dt and e_dt:
                                    c_start_date, c_end_date = s_dt, e_dt
                            if "ส่วนลดหมดอายุ" in fb_text:
                                is_expired = True
                            if not c_remark and ("Remark" in fb_text or "ราคา" in fb_text or "Dynamic" in fb_text):
                                c_remark = fb_text
                            if not c_desc or is_seller_voucher_desc(fb_text):
                                c_desc = fb_text

                    # ตรวจสอบเพิ่มเติมจากบรรทัดทั้งหมดใน item_text_str (ดักจับคำว่า coupon voucher / seller voucher / remark)
                    if item_text_str:
                        for line_t in item_text_str.split('\n'):
                            line_clean = line_t.strip()
                            if is_seller_voucher_desc(line_clean) and not is_seller_voucher_desc(c_desc):
                                c_desc = line_clean
                            if ("Remark" in line_clean or "ราคา" in line_clean or "Dynamic" in line_clean) and not c_remark:
                                c_remark = line_clean

                    # สกัดราคาเป้าหมายจาก Remark หรือ Description (เช่น 'Dynamic ก.ย. Shp ราคา 9673')
                    remark_target_price = extract_target_price_from_text(f"{c_remark} {c_desc} {item_text_str}")

                    # 3. ค้นหามูลค่าส่วนลด (Discount Amount)
                    disc_val = 0.0
                    disc_text = ""

                    # วิธีที่ 1: ค้นหาจาก span หรือข้อความที่มีรูปแบบ "ตัวเลข.-" (เช่น 200.-, 400.-) ซึ่งเป็นรูปแบบเฉพาะของส่วนลด SMCO
                    amount_spans = item_el.find_elements(
                        By.XPATH, ".//span[contains(text(), '.-') or contains(@class, 'text-danger')]"
                    )
                    for asp in amount_spans:
                        t = asp.text.strip() if hasattr(asp, 'text') and isinstance(asp.text, str) else str(getattr(asp, 'text', ''))
                        if not c_start_date or not c_end_date:
                            s_dt, e_dt = extract_coupon_date_range(t)
                            if s_dt and e_dt:
                                c_start_date, c_end_date = s_dt, e_dt
                        m_amt = re.search(r'([\d,]+(?:\.\d+)?)\s*\.-', t)
                        if m_amt:
                            disc_text = t
                            disc_val = float(m_amt.group(1).replace(',', ''))
                            break

                    # วิธีที่ 2: ค้นหารูปแบบ "ตัวเลข.-" จาก item_text_str ทั้งหมด
                    if disc_val == 0.0 and item_text_str:
                        m_amt = re.search(r'([\d,]+(?:\.\d+)?)\s*\.-', item_text_str)
                        if m_amt:
                            disc_text = m_amt.group(0)
                            disc_val = float(m_amt.group(1).replace(',', ''))

                    # วิธีที่ 3: fallback สำหรับกรณีไม่มี ".-"
                    if disc_val == 0.0:
                        disc_spans = item_el.find_elements(
                            By.XPATH, ".//div[@class='col-xs-12']/span[@class='ng-binding'] | .//div[contains(@class,'col-xs-12')]/span[contains(@class,'ng-binding')]"
                        )
                        disc_text = disc_spans[0].text.strip() if disc_spans and hasattr(disc_spans[0], 'text') and isinstance(disc_spans[0].text, str) else ""
                        cleaned = disc_text.replace(',', '')
                        m = re.search(r'(\d+(?:\.\d+)?)', cleaned)
                        if m:
                            try:
                                disc_val = float(m.group(1))
                            except Exception:
                                disc_val = 0.0

                    # 4. ตรวจสอบสถานะการเลือกของคูปอง:
                    # - คูปองที่ถูกเลือกแล้ว: ปุ่มสีน้ำเงินเขียนว่า "Selected", หรือมี class "btn-primary", หรือมีคำว่า "เลือกแล้ว"
                    # - คูปองอัตโนมัติ (Default/Auto): แสดงคำว่า "Auto" หรือ "อัตโนมัติ" (อาจไม่มีแท็ก button)
                    # - คูปองที่ยังไม่ถูกเลือก: ปุ่มสีขาวเขียนว่า "Un select" (หรือมี class btn-default)
                    is_sel = False
                    try:
                        # 4.1 ตรวจสอบว่าตรงกับคูปองที่ติดอยู่บน Item Panel ของสินค้าหรือไม่
                        if c_name and c_name in panel_codes:
                            is_sel = True

                        # 4.2 ตรวจสอบ class btn-primary โดยตรง
                        if not is_sel:
                            primary_btns = item_el.find_elements(
                                By.XPATH, ".//button[contains(@class, 'btn-primary')]"
                            )
                            if primary_btns and any(b.is_displayed() for b in primary_btns):
                                is_sel = True
                            elif primary_btns:
                                is_sel = True

                        # 4.3 ตรวจสอบสถานะ Auto (คูปองระบบคำนวณให้อัตโนมัติตั้งแต่ต้น)
                        if not is_sel:
                            item_raw_text = item_el.text if hasattr(item_el, 'text') and isinstance(item_el.text, str) else ""
                            auto_elements = item_el.find_elements(
                                By.XPATH, ".//*[contains(text(), 'Auto') or contains(text(), 'auto') or contains(text(), 'อัตโนมัติ')]"
                            )
                            if auto_elements and any(a.is_displayed() for a in auto_elements):
                                is_sel = True
                            elif re.search(r'\bAuto\b', item_raw_text, re.IGNORECASE) or is_topup_coupon_desc(f"{item_raw_text} {c_desc} {c_remark}"):
                                is_sel = True

                        # 4.4 ตรวจสอบปุ่มในแถว
                        if not is_sel:
                            btn_elements = item_el.find_elements(By.XPATH, ".//button")
                            for btn in btn_elements:
                                b_text = btn.text.strip() if hasattr(btn, 'text') and isinstance(btn.text, str) else ""
                                b_class = btn.get_attribute("class") or ""

                                # หากเป็น Un select แปลว่ายังไม่ถูกเลือก
                                if "un select" in b_text.lower() or "unselect" in b_text.lower():
                                    is_sel = False
                                    break

                                # หากเป็น Selected หรือ class btn-primary หรือมีคำว่าเลือกแล้ว
                                if "selected" in b_text.lower() or "เลือกแล้ว" in b_text.lower() or "btn-primary" in b_class:
                                    is_sel = True
                                    break

                        # 4.5 Fallback จากข้อความในแถว (บรรทัดแรกๆ เช่น "Selected", "Auto")
                        if not is_sel and item_raw_text:
                            first_lines = item_raw_text.split('\n')[:3]
                            for line in first_lines:
                                line_clean = line.strip().lower()
                                if "un select" in line_clean or "unselect" in line_clean:
                                    is_sel = False
                                    break
                                if line_clean == "selected" or line_clean.startswith("selected") or line_clean == "auto":
                                    is_sel = True
                                    break
                                
                    except Exception as ex_sel:
                        print(f"[scan_matching_cp_candidates_on_smco] Error checking is_selected: {ex_sel}")

                    if c_name:
                        c_name = c_name.strip().upper()
                        # 🛑 กรองไม่เอาคูปอง Payment / IS ผ่อนชำระ (รับเฉพาะ CP/DC เท่านั้น)
                        if c_name.startswith("IS") or not (c_name.startswith("CP") or c_name.startswith("DC")):
                            logger.debug(f"[scan_matching_cp_candidates_on_smco] Skipping non-CP/DC coupon: {c_name}")
                            continue
                        if "payment" in str(c_desc).lower() or "payment" in str(c_remark).lower() or "ผ่อน" in str(c_desc) or "ผ่อน" in str(c_remark):
                            logger.debug(f"[scan_matching_cp_candidates_on_smco] Skipping Payment/Installment coupon: {c_name}")
                            continue

                        scanned_details.append({
                            "code": c_name,
                            "discount": disc_val,
                            "desc": c_desc,
                            "remark": c_remark,
                            "remark_target_price": remark_target_price,
                            "raw_discount": disc_text,
                            "is_selected": is_sel,
                            "start_date": c_start_date,
                            "end_date": c_end_date,
                            "is_expired": is_expired
                        })
            except Exception as e:
                print(f"[scan_matching_cp_candidates_on_smco] Error scraping coupon details: {e}")

            # ผสานข้อมูลส่วนลดรวมของคูปองข้าม Sub-SKU (Aggregated Combo Coupons) จาก Network Response
            try:
                raw_sku_ref = ""
                if hasattr(self.app, 'items') and self.app.items and 0 <= item_idx < len(self.app.items):
                    item_dict = self.app.items[item_idx]
                    raw_sku_ref = (
                        item_dict.get('เลขอ้างอิง SKU (SKU Reference No.)')
                        or item_dict.get('เลขอ้างอิง SKU')
                        or item_dict.get('sku')
                        or ""
                    )
                if not raw_sku_ref and demonic_ordered_items_list:
                    raw_sku_ref = "+".join([str(s) for s in demonic_ordered_items_list])

                # ตรวจสอบและ fetch ข้อมูล product master info สำหรับ SKU นี้สดๆ หากยังไม่มีในแคช
                if raw_sku_ref and (not hasattr(self, '_product_master_cache') or not self._product_master_cache or raw_sku_ref.strip().upper() not in self._product_master_cache):
                    self.fetch_product_master_info(raw_sku_ref)

                agg_coupons = self.get_aggregated_combo_coupons(raw_sku_ref or demonic_ordered_items_list, order_date=order_date)
                if agg_coupons:
                    logger.info(f"[scan_matching_cp_candidates_on_smco] Merging {len(agg_coupons)} aggregated combo coupons for {raw_sku_ref}: {[c.get('code') for c in agg_coupons]}")
                    agg_map = {c["code"]: c for c in agg_coupons}
                    for sc in scanned_details:
                        code = sc.get("code")
                        if code in agg_map:
                            agg_d = float(agg_map[code].get("discount", 0.0))
                            if agg_d > 0:
                                sc["discount"] = agg_d
                                sc["raw_discount"] = agg_map[code]["raw_discount"]
                            sc["is_aggregated"] = True
                            if agg_map[code].get("remark"):
                                sc["remark"] = agg_map[code]["remark"]
                            if agg_map[code].get("remark_target_price"):
                                sc["remark_target_price"] = agg_map[code]["remark_target_price"]
                            if agg_map[code].get("start_date"):
                                sc["start_date"] = agg_map[code]["start_date"]
                            if agg_map[code].get("end_date"):
                                sc["end_date"] = agg_map[code]["end_date"]

                    sc_codes = {sc.get("code") for sc in scanned_details}
                    for code, agg_c in agg_map.items():
                        if code not in sc_codes:
                            scanned_details.append(agg_c)

                # ดึง startDate, endDate, remark จาก _product_master_cache ตรงสำหรับทุกคูปองที่สแกนเจอ เพื่อป้องกันวันหมดอายุตกหล่น
                if hasattr(self, '_product_master_cache') and self._product_master_cache:
                    for sku_k, rec_list in self._product_master_cache.items():
                        if isinstance(rec_list, list):
                            for rec in rec_list:
                                if isinstance(rec, dict):
                                    for cp_it in rec.get("productCouponDetail") or rec.get("coupons") or []:
                                        if isinstance(cp_it, dict):
                                            c_code = str(cp_it.get("couponCode") or cp_it.get("code") or "").strip().upper()
                                            if c_code:
                                                s_raw = cp_it.get("startDate") or cp_it.get("start_date")
                                                e_raw = cp_it.get("endDate") or cp_it.get("end_date")
                                                s_dt = parse_smart_datetime(s_raw) or parse_smart_date(s_raw) if s_raw else None
                                                e_dt = parse_smart_datetime(e_raw) or parse_smart_date(e_raw) if e_raw else None
                                                for sc in scanned_details:
                                                    if sc.get("code") == c_code:
                                                        # วันที่จาก Network Response (getProductMasterInfoPOSV3)
                                                        # คือ authoritative — ต้องทับวันที่จาก tooltip/modal
                                                        # เสมอ (เดิมทับเฉพาะกรณีว่าง ทำให้ค่าเก่าเช่น
                                                        # 01/10 จาก period-text ค้างทั้งที่ response คือ 09/10)
                                                        if s_dt:
                                                            sc["start_date"] = s_dt
                                                        if e_dt:
                                                            sc["end_date"] = e_dt
                                                        if cp_it.get("couponDetailRemark") and (not sc.get("remark") or sc.get("remark") == sc.get("desc")):
                                                            sc["remark"] = cp_it.get("couponDetailRemark")
            except Exception as ex_merge:
                logger.debug(f"[scan_matching_cp_candidates_on_smco] Error merging aggregated combo coupons: {ex_merge}")

            self.last_scanned_smco_coupon_details = scanned_details
            if scanned_details:
                logger.debug(f"[scan_matching_cp_candidates_on_smco] Scanned {len(scanned_details)} coupons on SMCO: {[c.get('code') for c in scanned_details]}")
            preselected = []
            for sc in scanned_details:
                if sc.get("is_selected") and sc.get("code") and sc.get("code") not in preselected:
                    preselected.append(sc.get("code"))

            # รวมคูปองเริ่มต้น (Default CP/DC) ที่ติดอยู่บน Item Panel ของสินค้าบนหน้า POS Cart (ต้องมีอยู่จริงใน scanned_details)
            scanned_code_set = {sc.get("code") for sc in scanned_details if sc.get("code")}
            for pc in panel_codes:
                if pc and pc in scanned_code_set and pc not in preselected:
                    preselected.append(pc)

            self.last_preselected_smco_coupons = preselected

            # [ตรวจสอบ] บันทึกค่า couponType/basicFlag/conditionFlag จาก Response ของ SKU นี้ (ยังไม่ใช้ตัดสินใจ)
            try:
                flags = self.get_product_coupon_flags(item)
                logger.info(f"[coupon-flags] SKU {item}: {flags}")
            except Exception as ex_flags:
                logger.debug(f"[coupon-flags] skip: {ex_flags}")

            # ปิด Modal ชั่วคราว (ยังไม่เลือก)
            try:
                agree_btns = self.driver.find_elements(By.CSS_SELECTOR, green_agree_btn_xpath)
                if agree_btns and agree_btns[0].is_displayed():
                    agree_btns[0].click()
            except Exception:
                pass

            for _ in range(8):
                backdrops = self.driver.find_elements(By.CSS_SELECTOR, 'body > div.modal-backdrop, .modal-backdrop')
                if not any(b.is_displayed() for b in backdrops):
                    break
                time.sleep(0.05)

            # ตรวจสอบ Candidate แต่ละชุดว่ามีคูปองอยู่บนหน้าเว็บ SMCO จริงไหม
            matched_candidates = []
            for cand in cp_candidates:
                cp_name = cand.get("cp_name", "")
                # 'no' ไม่ใช่ชื่อคูปอง จึงนับเป็นชุดไม่มีคูปอง (กันการจับคู่แบบ substring กับคูปองบน SMCO)
                is_bypass = str(cp_name).strip().upper() in BYPASS_CP_MARKERS or is_clear_all_cp(cp_name)
                has_oc = is_valid_adjustment(cand.get("oc_amount", "")) or is_auto_adjustment(cand.get("oc_amount", ""))
                has_dc = is_valid_adjustment(cand.get("dc_amount", "")) or is_auto_adjustment(cand.get("dc_amount", ""))
                has_cp = bool(cp_name and not is_bypass and str(cp_name).strip() != "")

                # หากไม่มีทั้ง CP, OC, DC และไม่ใช่ Bypass (แถวว่างเปล่าทั้งหมด) -> ข้ามทันที
                if not (has_cp or is_bypass or has_oc or has_dc):
                    continue

                # หากมีการบังคับ Seller Voucher (required_seller_voucher > 0)
                # candidate จะต้องมีคูปอง (has_cp ต้องเป็นจริง ไม่ใช่ bypass หรือ oc/dc ล้วน)
                if required_seller_voucher > 0 and (not has_cp or is_bypass):
                    continue

                if not cp_name or is_bypass or str(cp_name).strip() == "":
                    # ชุดที่ไม่มีคูปอง (มีแต่ OC/DC หรือ bypass) ถือว่า match ได้
                    if order_date and not is_coupon_valid_for_order(cand, order_date):
                        logger.debug(f"[scan_matching_cp_candidates_on_smco] Candidate without CP skipped: invalid for order_date {order_date}")
                        continue
                    matched_candidates.append(cand)
                else:
                    raw_tokens = [t.strip().upper() for part in str(cp_name).split(',') for t in part.split() if t.strip()]
                    all_tokens_in_smco = True
                    has_matching_seller_voucher_token = False

                    for token in raw_tokens:
                        token_clean = token.replace(" ", "")
                        found = False
                        token_is_matching_sv = False

                        if token.isdigit():
                            target_i = int(token) - 1
                            if 0 <= target_i < len(smco_coupon_names):
                                found = True
                                if 0 <= target_i < len(scanned_details):
                                    sc_item = scanned_details[target_i]
                                    if is_seller_voucher_desc(sc_item.get("desc", "")) and abs(sc_item.get("discount", 0.0) - required_seller_voucher) <= 0.05:
                                        token_is_matching_sv = True
                        else:
                            for idx_el, elem_name in enumerate(smco_coupon_names):
                                if token_clean in elem_name:
                                    found = True
                                    if idx_el < len(scanned_details):
                                        sc_item = scanned_details[idx_el]
                                        if is_seller_voucher_desc(sc_item.get("desc", "")) and abs(sc_item.get("discount", 0.0) - required_seller_voucher) <= 0.05:
                                            token_is_matching_sv = True
                                    break

                        if not found:
                            all_tokens_in_smco = False
                            break

                        if token_is_matching_sv:
                            has_matching_seller_voucher_token = True

                    # หากต้องการ Seller Voucher แต่ไม่มี token ไหนเป็น Seller Voucher ที่มูลค่าตรง -> ไม่ผ่าน
                    if required_seller_voucher > 0 and not has_matching_seller_voucher_token:
                        all_tokens_in_smco = False

                    if all_tokens_in_smco:
                        if order_date and not is_coupon_valid_for_order(cand, order_date):
                            logger.info(f"[scan_matching_cp_candidates_on_smco] Candidate {cand.get('cp_name')} skipped: invalid for order_date {order_date}")
                            continue
                        matched_candidates.append(cand)

            return matched_candidates

        except Exception as err:
            print("[scan_matching_cp_candidates_on_smco] Error:", err)
            try:
                agree_btns = self.driver.find_elements(By.CSS_SELECTOR, green_agree_btn_xpath)
                if agree_btns and agree_btns[0].is_displayed():
                    agree_btns[0].click()
            except Exception:
                pass
            return []

    def find_and_apply_seller_voucher_on_smco(self, item_no: int, required_seller_voucher: float, cp_candidates: list = None, require_candidate_match: bool = True) -> tuple[bool, str, Optional[dict]]:
        """
        [Phase 1: Seller Voucher]
        สแกนคูปองบนหน้าเว็บ SMCO และค้นหาคูปองที่มีคำว่า 'Seller Voucher' และมีส่วนลดตรงกับ required_seller_voucher พอดี
        - หากพบตรงเงื่อนไข:
          1. ตรวจสอบว่าใน cp_candidates มีการระบุรหัสคูปองตัวใดไว้ใน cp_name หรือไม่ -> ถ้ามี ให้เลือกรหัสนั้นและสั่งเลือกใช้งาน
          2. หากไม่มีใน cp_candidates:
             - หาก require_candidate_match=True: จะไม่เลือกใช้งานสุ่มสี่สุ่มห้า และส่งคืน status="UNCONFIGURED" เพื่อให้หยุดแนะนำให้ผู้ใช้ตรวจสอบก่อน
             - หาก require_candidate_match=False: เลือกตัวที่ใหม่ที่สุด (Latest First) จากคะแนน recency score

        Returns:
            (success: bool, status: str, coupon_info: Optional[dict])
            status สามารถเป็น: 'APPLIED', 'NOT_FOUND', 'UNCONFIGURED', 'ERROR'
        """
        try:
            details = getattr(self, 'last_scanned_smco_coupon_details', [])
            if not details:
                self.scan_matching_cp_candidates_on_smco(item_no, [], required_seller_voucher=0.0)
                details = getattr(self, 'last_scanned_smco_coupon_details', [])
            print(f"[find_and_apply_seller_voucher_on_smco] Scanned {len(details)} coupons: {details}")

            matching_sv = []
            for d in details:
                if is_seller_voucher_desc(d.get("desc", "")) and abs(d.get("discount", 0.0) - required_seller_voucher) <= 0.05:
                    matching_sv.append(d)

            # เรียงลำดับให้คูปองที่ใหม่ที่สุดขึ้นมาก่อนเสมอ
            matching_sv.sort(
                key=lambda x: get_coupon_recency_score(x.get('code', ''), x.get('desc', '')),
                reverse=True
            )

            if len(matching_sv) == 0:
                print(f"[find_and_apply_seller_voucher_on_smco] No matching seller voucher found for amount {required_seller_voucher}. Available details: {details}")
                return False, "NOT_FOUND", None

            # ตรวจสอบว่าใน cp_candidates มีการระบุคูปองตัวใดตัวหนึ่งใน matching_sv ไว้แล้วหรือไม่
            chosen = None
            codes_to_press = ""
            if cp_candidates:
                for cand in cp_candidates:
                    cp_str = str(cand.get("cp_name", "")).upper()
                    cand_tokens = [tok.strip() for part in cp_str.split(',') for tok in part.split() if tok.strip()]
                    for sv in matching_sv:
                        if sv.get("code", "").upper() in cand_tokens:
                            chosen = sv
                            # แถวเดียวใน cp_data = สูตรชัดเจน กดทั้งชุดเพื่อไม่ให้ top-up ในสูตรถูกปลดแล้วต้องกดกลับ
                            # หลายแถว = ยังไม่รู้ว่าใช้แถวไหน จึงกดเฉพาะ SV แล้วให้ Phase 2 ตัดสินตามเดิม
                            if len(cp_candidates) == 1:
                                codes_to_press = " ".join(cand_tokens)
                            print(f"[find_and_apply_seller_voucher_on_smco] Matched Seller Voucher from cp_candidates: {chosen['code']}")
                            break
                    if chosen:
                        break

            # หากไม่พบที่ระบุใน cp_candidates
            if not chosen:
                chosen = matching_sv[0]
                if require_candidate_match:
                    print(f"[find_and_apply_seller_voucher_on_smco] Seller voucher {chosen['code']} found on SMCO but NOT configured in cp_candidates. Halting for user verification.")
                    return False, "UNCONFIGURED", chosen

                if len(matching_sv) > 1:
                    print(f"[find_and_apply_seller_voucher_on_smco] Multiple matching vouchers ({[m['code'] for m in matching_sv]}), auto-selecting newest: {chosen['code']}")

            cp_code = chosen.get("code", "")
            ok = self.cp_sonic_blow_process(item_no, codes_to_press or cp_code)
            if ok:
                return True, "APPLIED", chosen
            else:
                return False, "ERROR", chosen
        except Exception as e:
            print(f"[find_and_apply_seller_voucher_on_smco] Error: {e}")
            return False, "ERROR", None

    def smco_set_overcharge_product(self, items_user_input: str = None, oc_amounts_input: str = None) -> None:
        """ปรับราคาขึ้น (Overcharge) สำหรับ SKU ที่ต้องการ"""
        if items_user_input is None or oc_amounts_input is None:
            return

        formatted_items_to_oc = self.sku_formater(items_user_input).split(" ")
        oc_amounts_list_prog = str(oc_amounts_input).split()
        oc_amounts_list = [float(self.oc_amounts_calculator(a)) for a in oc_amounts_list_prog]
        items_list_element = self.driver.find_elements(By.CSS_SELECTOR, '.col-sm-12.panel.panel-default.ng-scope')

        for idx, item in enumerate(formatted_items_to_oc):
            oc_amount = oc_amounts_list[0]
            if len(oc_amounts_list) > 1 and idx < len(oc_amounts_list):
                oc_amount = oc_amounts_list[idx]

            if oc_amount > 0:
                sku_variants = [item]
                try:
                    sku_variants = self.app.correct_sku_pattern(item)
                except Exception:
                    pass

                found_panel = False
                for idx2, div in enumerate(items_list_element):
                    try:
                        div_text = div.text
                        if any(variant in div_text for variant in sku_variants):
                            found_panel = True
                            li_loc = idx2 + 1
                            srp_btn_css = f'.col-sm-12.panel.panel-default.ng-scope:nth-child({li_loc}) div.panel-body:nth-child(1) div.row.col-sm-6:nth-child(2) > div:nth-child(1) div:nth-child(1) div a:nth-child(1)'
                            self.driver.find_element(By.CSS_SELECTOR, srp_btn_css).click()
                            time.sleep(0.5)

                            # รอให้ Modal เปลี่ยนราคาเปิดและช่องกรอกราคาแสดงขึ้นมา
                            change_price_input = self.wait50.until(
                                EC.visibility_of_element_located((By.XPATH, "//input[@ng-keyup='onPistive(oms)']"))
                            )
                            time.sleep(0.3)
                            based_price = self.driver.execute_script("return angular.element(arguments[0]).val();", change_price_input)
                            new_price = float(str(based_price).replace(",", "")) + float(oc_amount)

                            self.driver.execute_script(
                                "angular.element(arguments[0]).val(arguments[1]).triggerHandler('input')",
                                change_price_input, 0)
                            self.driver.execute_script(
                                "angular.element(arguments[0]).val(arguments[1]).triggerHandler('input')",
                                change_price_input, new_price)

                            # รอช่องกรอก User ID
                            user_id_input = self.wait50.until(
                                EC.visibility_of_element_located((By.XPATH, "//div[@id='modalChageProductPrice']//input[@ng-model='oms.currentApprUser'] | //input[@ng-model='oms.currentApprUser' and @title]"))
                            )
                            self.bot.js_input_value(user_id_input, self.app.user_id.get())

                            # รอช่องกรอก Password
                            user_pw_input = self.wait50.until(
                                EC.visibility_of_element_located((By.XPATH, "//div[@id='modalChageProductPrice']//input[@ng-model='oms.currentApprPassword' and @type='password']"))
                            )
                            self.bot.js_input_value(user_pw_input, self.app.user_pw.get())

                            # รอช่องกรอก Note
                            note_textarea = self.wait50.until(
                                EC.visibility_of_element_located((By.XPATH, "//div[@id='modalChageProductPrice']//textarea"))
                            )
                            self.bot.js_input_value(note_textarea, "Online")

                            # รอและกดปุ่มยืนยัน
                            green_submit_btn = self.wait50.until(
                                EC.element_to_be_clickable((By.XPATH, "//a[@class='btn btn-success text-center' and @ng-click='okChagePriceProduct()']"))
                            )
                            time.sleep(0.3)
                            self.driver.execute_script("arguments[0].click();", green_submit_btn)

                            try:
                                self.wait50.until(EC.invisibility_of_element_located(
                                    (By.XPATH, "//a[@class='btn btn-success text-center' and @ng-click='okChagePriceProduct()']")))
                            except Exception:
                                time.sleep(1)
                            self._track_adjustment(item, 'OC', oc_amount)
                            break
                    except Exception as err:
                        err_msg = f"การปรับราคาขึ้น (Overcharge) สำหรับ SKU: {item} ผิดพลาด: {err}"
                        logger.error(f"Order: {self.bot.cus_order}: {err_msg}")
                        self.app.update_log(f"❌ {err_msg}")
                        raise ValueError(err_msg)

                if not found_panel:
                    err_msg = f"การปรับราคาขึ้น (Overcharge) ผิดพลาด: ไม่พบสินค้า SKU: {item} บนหน้าเว็บ SMCO"
                    logger.error(f"Order: {self.bot.cus_order}: {err_msg}")
                    self.app.update_log(f"❌ {err_msg}")
                    raise ValueError(err_msg)

    def smco_set_discount_product(self, items_user_input: str = None, dc_amounts_input: str = None, qty: Any = ["1"]) -> None:
        """ปรับราคาลด (Discount) สำหรับ SKU ที่ต้องการ"""
        if items_user_input is None or dc_amounts_input is None:
            return

        formatted_items_to_dc = self.sku_formater(items_user_input).split(" ")
        dc_amounts_list_prog = str(dc_amounts_input).split()
        dc_amounts_list = [float(self.oc_amounts_calculator(a)) for a in dc_amounts_list_prog]
        item_elements = self.driver.find_elements(By.CSS_SELECTOR, '.col-sm-12.panel.panel-default.ng-scope')

        for idx, item in enumerate(formatted_items_to_dc):
            dc_amount = dc_amounts_list[0]
            if len(dc_amounts_list) > 1 and idx < len(dc_amounts_list):
                dc_amount = dc_amounts_list[idx]

            qty_val = 1.0
            if qty is not None:
                try:
                    if isinstance(qty, list):
                        qty_val = float(qty[idx] if idx < len(qty) else qty[0])
                    else:
                        qty_val = float(qty)
                except Exception:
                    qty_val = 1.0

            if dc_amount > 0:
                for idx2, div in enumerate(item_elements):
                    try:
                        if div.text.find(item) != -1:
                            li_loc = idx2 + 1
                            total_net_btn_css = f'#bodyOfSku > div:nth-child({li_loc}) > div > div:nth-child(2) > div:nth-child(1) > div:nth-child(9) > a:nth-child(3)'
                            self.driver.find_element(By.CSS_SELECTOR, total_net_btn_css).click()
                            time.sleep(0.5)

                            manual_dc_input = self.driver.find_element(
                                By.CSS_SELECTOR,
                                '#mdseScroll > div.panel.panel-default > div.panel-body > div:nth-child(1) > div > div:nth-child(1) > input'
                            )
                            sum_dc_amount = dc_amount * qty_val
                            self.driver.execute_script(
                                "angular.element(arguments[0]).val(arguments[1]).triggerHandler('input')",
                                manual_dc_input, sum_dc_amount
                            )

                            note_textarea = self.driver.find_element(
                                By.CSS_SELECTOR,
                                '#mdseScroll > div.panel.panel-default > div.panel-body > div:nth-child(2) > div > div > textarea'
                            )
                            self.driver.execute_script("""
                                arguments[0].value = arguments[1];
                                arguments[0].dispatchEvent(new Event('input'));
                                arguments[0].dispatchEvent(new Event('change'));
                            """, note_textarea, "Online")

                            user_id_input = self.driver.find_element(
                                By.CSS_SELECTOR,
                                '#mdseScroll > div.panel.panel-default > div.panel-body > div:nth-child(3) > div > div:nth-child(1) > input'
                            )
                            self.driver.execute_script("""
                                arguments[0].value = arguments[1];
                                arguments[0].dispatchEvent(new Event('input'));
                                arguments[0].dispatchEvent(new Event('change'));
                            """, user_id_input, self.app.user_id.get())

                            user_pw_input = self.driver.find_element(
                                By.CSS_SELECTOR,
                                '#mdseScroll > div.panel.panel-default > div.panel-body > div:nth-child(3) > div > div:nth-child(2) > input'
                            )
                            self.driver.execute_script("""
                                arguments[0].value = arguments[1];
                                arguments[0].dispatchEvent(new Event('input'));
                                arguments[0].dispatchEvent(new Event('change'));
                            """, user_pw_input, self.app.user_pw.get())

                            green_btn_submit = self.driver.find_element(
                                By.CSS_SELECTOR,
                                '.row.row-space div.text-center a.btn.btn-success.text-center#saveCustomerBtn[ng-click="okChagePrice()"]'
                            )
                            self.driver.execute_script("arguments[0].click();", green_btn_submit)

                            try:
                                self.wait50.until(EC.invisibility_of_element_located(
                                    (By.CSS_SELECTOR, '.row.row-space div.text-center a.btn.btn-success.text-center#saveCustomerBtn[ng-click="okChagePrice()"]')))
                            except Exception:
                                time.sleep(1)
                            self._track_adjustment(item, 'DC', dc_amount)
                            break
                    except Exception as err:
                        logger.error(f"Order: {self.bot.cus_order}: smco_set_discount error: {err}")

    def clear_all_cp_on_smco(self, item_no_1indexed: int, sku_key: str) -> bool:
        """cp_name = 'no': ปลดคูปองและ Auto Top-up ทั้งหมดของ SKU บน SMCO (ใช้ token สมมติที่ไม่ตรงคูปองใด)"""
        self.app.update_log(f"🧹 cp_name = no: เอาคูปอง/Auto Top-up ทั้งหมดออกจาก SKU: {sku_key}")
        return self.cp_sonic_blow_process(item_no_1indexed, CLEAR_ALL_SENTINEL)

    def apply_candidate_coupons_if_missing(self, item_no_1indexed: int, sku_key: str, cp_name: str) -> bool:
        """ตรวจสอบคูปองที่ถูกเลือกไว้แล้วบนหน้าเว็บ SMCO และเลือกเฉพาะคูปองที่ยังขาดอยู่ตาม cp_name"""
        if not cp_name or str(cp_name).strip().upper() in ["NONE", "BYPASS", "NO_CP", "NO CP", "PASSTHROUGH"]:
            return True

        sku_variants = [sku_key]
        try:
            sku_variants = self.app.correct_sku_pattern(sku_key)
        except Exception:
            pass

        panels = self.driver.find_elements(By.CSS_SELECTOR, '.col-sm-12.panel.panel-default.ng-scope')
        target_panel = None
        for panel in panels:
            panel_text = panel.text
            if any(variant in panel_text for variant in sku_variants):
                target_panel = panel
                break

        existing_cps = []
        if target_panel:
            tooltip_elements = target_panel.find_elements(By.XPATH, ".//a[@data-toggle='tooltip']")
            for el in tooltip_elements:
                text = el.text or ""
                title = el.get_attribute("title") or ""
                combined = (text + " " + title).replace(" ", "").upper()
                existing_cps.append(combined)

        target_tokens = []
        for part in str(cp_name).split(','):
            for token in part.split():
                tok = token.strip().upper()
                if tok:
                    target_tokens.append(tok)

        # ตรวจสอบว่าคูปองที่มีอยู่บนแผงสินค้าตรงกับสูตรเป้าหมายพอดีเป๊ะหรือไม่ (ไม่มีคูปองขาด และไม่มีคูปองส่วนเกิน)
        all_targets_present = all(any(tok in ext for ext in existing_cps) for tok in target_tokens)
        no_unwanted_coupons = (len(existing_cps) == len(target_tokens))

        if all_targets_present and no_unwanted_coupons:
            self.app.update_log(f"✨ คูปอง [{cp_name}] สำหรับ SKU: {sku_key} ถูกเลือกไว้ตรงตามเป้าหมายแล้ว ข้ามการเลือกซ้ำ")
            return True

        self.app.update_log(f"🔧 ปรับปรุงคูปองสำหรับ SKU: {sku_key} ให้เป็น [{cp_name}] (ปลดคูปองส่วนเกิน/Auto และเลือกคูปองที่ต้องการ)...")
        return self.cp_sonic_blow_process(item_no_1indexed, cp_name)

    # ══════════════════════════════════════════════════════════════════════════
    # PRICE MISMATCH RESOLUTION PIPELINE
    # ══════════════════════════════════════════════════════════════════════════
    def process_price_mismatches(self, verification_result: dict) -> None:
        """
        ตรวจสอบความแตกต่างของราคาสินค้าแต่ละ SKU และเรียกใช้คูปองหรือปรับราคาหากมีส่วนต่าง
        """
        price_result = verification_result.get("price", {})

        def is_valid_adjustment(amount_str: Any) -> bool:
            if not amount_str or str(amount_str).strip() == "" or str(amount_str).strip().upper() == "NONE":
                return False
            if str(amount_str).strip().lower() == "auto":
                return False
            tokens = str(amount_str).split()
            for token in tokens:
                clean = token.replace('-', '').replace('+', '').split('.')[0].strip()
                if clean.isdigit() and int(clean) > 0:
                    return True
            return False

        def is_auto_adjustment(amount_str: Any) -> bool:
            if amount_str is None:
                return False
            return str(amount_str).strip().lower() == "auto"

        # ตรวจสอบสถานะโหมด Auto Invoice และยอด Seller Voucher ของออเดอร์
        is_auto_inv = False
        try:
            if hasattr(self.app, 'is_auto_invoice_mode') and hasattr(self.app.is_auto_invoice_mode, 'get'):
                v = self.app.is_auto_invoice_mode.get()
                is_auto_inv = bool(v) if isinstance(v, (bool, int)) else False
            elif hasattr(self, 'main_app') and hasattr(self.main_app, 'is_auto_invoice_mode') and hasattr(self.main_app.is_auto_invoice_mode, 'get'):
                v = self.main_app.is_auto_invoice_mode.get()
                is_auto_inv = bool(v) if isinstance(v, (bool, int)) else False
        except Exception:
            is_auto_inv = False

        seller_voucher = 0.0
        try:
            if hasattr(self.app, 'financials') and hasattr(self.app.financials, 'seller_voucher'):
                sv = self.app.financials.seller_voucher
                if isinstance(sv, (int, float)) and not isinstance(sv, bool):
                    seller_voucher = float(sv)
                elif isinstance(sv, str) and sv.strip() and sv.strip().replace('.', '', 1).isdigit():
                    seller_voucher = float(sv.strip())

            if seller_voucher == 0.0 and hasattr(self.app, 'cus_seller_voucher') and hasattr(self.app.cus_seller_voucher, 'get'):
                sv = self.app.cus_seller_voucher.get()
                if isinstance(sv, (int, float)) and not isinstance(sv, bool):
                    seller_voucher = float(sv)
                elif isinstance(sv, str) and sv.strip() and sv.strip().replace('.', '', 1).isdigit():
                    seller_voucher = float(sv.strip())
        except Exception:
            seller_voucher = 0.0

        # Multi-SKU Guard: หากมีหลาย SKU และมี Seller Voucher > 0 -> ข้ามเพื่อให้ทำแบบ Manual
        if is_auto_inv and seller_voucher > 0:
            unique_skus = set()
            for it in (self.app.items or []):
                sk = str(it.get('เลขอ้างอิง SKU (SKU Reference No.)', '')).strip()
                if sk:
                    unique_skus.add(sk)
            if len(unique_skus) > 1:
                err_msg = f"ออเดอร์มีหลาย SKU ({len(unique_skus)} รายการ) และมี Seller Voucher ({seller_voucher:,.2f} บาท) -> ข้ามเพื่อให้ทำแบบ Manual"
                self.app.update_log(f"⚠️ {err_msg}")
                logger.warning(f"Order {getattr(self.bot, 'cus_order', '')}: {err_msg}")
                raise ValueError(err_msg)

        processed_skus = set()
        for i, item in enumerate(self.app.items):
            sku_key = item.get('เลขอ้างอิง SKU (SKU Reference No.)')
            if not sku_key or sku_key in processed_skus:
                continue
            processed_skus.add(sku_key)
            self._current_reconcile_sku = sku_key

            if sku_key in price_result:
                item_price_info = price_result[sku_key]
                if not item_price_info.get("ok", True):
                    diff_val = item_price_info.get("diff", 0)
                    expected_price = item_price_info.get("expected", 0)
                    actual_price = item_price_info.get("actual", 0)
                    item_no_1indexed = i + 1
                    purchased_date = self.app.cus_purchase_time.get()

                    if actual_price == "NOT_FOUND":
                        error_msg = f"ไม่มีสินค้าให้ตรวจสอบและปรับราคา สำหรับ SKU: {sku_key} (วันที่: {purchased_date}, ราคาที่ต้องออกบิล: {expected_price})"
                        self.app.update_log(f"❌ {error_msg}")
                        raise ValueError(error_msg)

                    # ดึง Candidate CP/DC ทั้งหมดที่เป็นไปได้สำหรับ SKU และราคานี้
                    cp_candidates = self.find_all_cp_candidates_from_excel(sku_key, expected_price, purchased_date)

                    if not isinstance(diff_val, (int, float)):
                        continue

                    # ─── ADMIN OVERRIDE (conflict_resolver): ถ้า Admin ใส่ admin_selection ไว้ ให้ทำตามทันที ไม่สนวันที่ ───
                    # กฎ: pattern = คูปอง + OC/DC (ดึง OC/DC จากแถว cp_data ที่ชุดคูปองตรงกันเป๊ะ) ทำครบแล้วค่อยให้ Round 2 เทียบ
                    admin_override_cp = self.get_admin_resolver_override(sku_key, expected_price)
                    if admin_override_cp:
                        self.app.update_log(
                            f"🎯 [Admin Override] conflict_resolver สั่ง [{admin_override_cp}] สำหรับ SKU: {sku_key} ราคา {expected_price} -> ข้าม date check และใช้ตามสั่งทันที"
                        )
                        logger.info(f"[Admin Override] SKU {sku_key} price {expected_price}: applying [{admin_override_cp}] (bypass date check)")
                        oc_admin, dc_admin = self._lookup_oc_dc_for_pattern(sku_key, expected_price, admin_override_cp)
                        admin_cand = {
                            "cp_name": admin_override_cp,
                            "oc_amount": oc_admin,
                            "dc_amount": dc_admin,
                            "source": "ADMIN"
                        }
                        try:
                            self.apply_chosen_pricing_candidate(item, sku_key, item_no_1indexed, admin_cand, expected_price, purchased_date)
                        except Exception as ex_admin:
                            print(f"[Admin Override] Error applying admin candidate: {ex_admin}")
                            raise
                        time.sleep(0.5)
                        continue

                    # ══════════════════════════════════════════════════════════
                    # ขั้นตอนที่ 1 (Phase 1): เติมคูปอง Seller Voucher ก่อน
                    # ══════════════════════════════════════════════════════════
                    if is_auto_inv and seller_voucher > 0:
                        self.app.update_log(
                            f"🔍 [Phase 1: Seller Voucher] ค้นหาและตรวจสอบคูปอง Seller Voucher ({seller_voucher:,.2f} บาท) บน SMCO ให้กับ SKU: {sku_key} "
                        )
                        sv_ok, sv_status, sv_chosen = self.find_and_apply_seller_voucher_on_smco(
                            item_no_1indexed, seller_voucher, cp_candidates=cp_candidates, require_candidate_match=True
                        )

                        if not sv_ok:
                            # ขั้นที่ 1 (SV ไม่พบบน SMCO): หา CP/DC อย่างเดียว โดยไม่สนใจ SV
                            # ราคาก่อนหัก SV = ราคาเป้าหมาย + SV, ส่วนลดที่ต้องการ = ราคาปัจจุบัน - ราคาก่อนหัก SV
                            cp_step_found = False
                            cp_only_info = None
                            if sv_status == "NOT_FOUND" and actual_price and seller_voucher > 0:
                                try:
                                    pre_sv_target = round(float(expected_price) + float(seller_voucher), 2)
                                    need_disc = round(float(actual_price) - pre_sv_target, 2)
                                except Exception:
                                    need_disc = 0.0
                                if need_disc > 0:
                                    cp_only_info = self.find_suggested_cp_for_discount(
                                        need_disc, require_seller_voucher=False, order_date=purchased_date,
                                        expected_price=pre_sv_target, sku=sku_key, actual_price=actual_price,
                                        exclude_seller_voucher=True
                                    )
                                    cp_step_found = bool(cp_only_info and cp_only_info.get("suggested_code"))
                            if cp_step_found:
                                sugg_info = cp_only_info
                            else:
                                sugg_info = self.find_suggested_cp_for_discount(
                                    seller_voucher, require_seller_voucher=True, order_date=purchased_date, expected_price=expected_price, sku=sku_key,
                                    actual_price=actual_price
                                )
                            suggested_cp_code = sugg_info["suggested_code"] if sugg_info else ((sv_chosen.get("code") if sv_chosen else ""))
                            if not sugg_info and sv_chosen:
                                sv_s_date, sv_e_date = get_coupon_start_and_end_dates(sv_chosen)
                                sugg_info = {
                                    "suggested_code": sv_chosen.get("code", ""),
                                    "suggested_start_date": sv_s_date,
                                    "suggested_end_date": sv_e_date,
                                    "suggested_remark": sv_chosen.get("remark") or sv_chosen.get("desc") or ""
                                }
                            # เติม DC top-up ที่ติดอยู่บนหน้า POS (รหัสขึ้นต้น DC) เข้าคำแนะนำด้วย
                            # เพื่อให้ cp_data บันทึกสูตรครบ (Seller Voucher + DC top-up) ไม่ใช่แค่ CP เดียว
                            if suggested_cp_code:
                                sugg_codes = str(suggested_cp_code).split()
                                for tc in (getattr(self, 'last_preselected_smco_coupons', None) or []):
                                    tc = str(tc).strip()
                                    if tc.upper().startswith("DC") and tc not in sugg_codes:
                                        sugg_codes.append(tc)
                                suggested_cp_code = " ".join(sugg_codes)
                                if sugg_info:
                                    sugg_info["suggested_code"] = suggested_cp_code
                            # คำนวณ OC ที่ควรใส่: (ราคาเป้าหมาย + SV) - ราคาก่อนใส่ SV (ราคานี้รวม DC top-up ที่ติดอยู่แล้ว)
                            # บันทึกเป็นคำแนะนำเท่านั้น ไม่ใส่ OC จริงในรอบนี้
                            if sv_status == "UNCONFIGURED" and actual_price and seller_voucher > 0:
                                try:
                                    s_oc_val = round(float(expected_price) + float(seller_voucher) - float(actual_price), 2)
                                except Exception:
                                    s_oc_val = 0.0
                                if s_oc_val > 0:
                                    if sugg_info is None:
                                        sugg_info = {}
                                    sugg_info["suggested_oc_amount"] = f"{s_oc_val:g}"
                                    self.app.update_log(
                                        f"🧮 คำนวณ OC แนะนำสำหรับ SKU: {sku_key} = {expected_price:,.2f} + SV {seller_voucher:,.2f} - ราคาก่อนใส่ SV {actual_price:,.2f} = {s_oc_val:g} บาท"
                                    )
                            has_entry = len(cp_candidates) > 0
                            self._record_missing_cp_with_dates(sku_key, expected_price, suggested_cp_code, sugg_info, order_date=purchased_date)

                            if sv_status == "NOT_FOUND" and cp_step_found:
                                log_msg = (
                                    f"❌ มี CP/DC [{suggested_cp_code}] ที่ทำให้ราคาก่อนหัก SV ตรงเป้า แต่ไม่มี Seller Voucher "
                                    f"({seller_voucher:,.2f} บาท) บน SMCO สำหรับ SKU: {sku_key} -> ยกเลิก/ข้ามออเดอร์ทันที"
                                )
                            elif sv_status == "NOT_FOUND":
                                log_msg = (
                                    f"❌ มี Seller Voucher ({seller_voucher:,.2f} บาท) แต่ไม่พบคูปอง Seller Voucher "
                                    f"ที่มีมูลค่าส่วนลดตรงกันบน SMCO และไม่พบ CP/DC ที่ทำให้ราคาตรงเป้า สำหรับ SKU: {sku_key} -> ยกเลิก/ข้ามออเดอร์ทันที"
                                )
                            elif sv_status == "UNCONFIGURED":
                                log_msg = (
                                    f"⚠️ พบคูปอง Seller Voucher บน SMCO แต่ยังไม่ได้ระบุใน cp_data.xlsx สำหรับ SKU: {sku_key} "
                                    f"-> แนะนำ: [{suggested_cp_code}] (บันทึกใส่คอลัมน์ suggested_cp แล้ว) หยุดเพื่อให้ตรวจสอบก่อน"
                                )
                            else:
                                log_msg = f"❌ ไม่สามารถกดเลือกคูปอง Seller Voucher บนหน้าเว็บ SMCO ได้สำหรับ SKU: {sku_key}"

                            logger.warning(log_msg)
                            self.app.update_log(log_msg)
                            self._raise_missing_cp_guide(
                                item, sku_key, actual_price, expected_price, purchased_date,
                                has_entry=has_entry, cp_candidates=cp_candidates, suggested_cp_info=sugg_info
                            )

                        self.app.update_log(
                            f"🎫 [Phase 1 สำเร็จ] ใส่คูปอง Seller Voucher [{sv_chosen['code']}] ให้กับ SKU: {sku_key} เรียบร้อยแล้ว"
                        )
                        time.sleep(0.5)

                        # ตรวจสอบราคาบน POS อีกครั้งหลังใส่ Seller Voucher
                        new_price_res = self.bot.ProductManager.verify_item_price()
                        if sku_key in new_price_res:
                            item_price_info = new_price_res[sku_key]
                            diff_val = item_price_info.get("diff", 0)
                            actual_price = item_price_info.get("actual", 0)
                        else:
                            diff_val = 0

                        if item_price_info.get("ok", False) or abs(diff_val) <= 0.05:
                            self.app.update_log(
                                f"✅ ราคา SKU: {sku_key} หลังใส่ Seller Voucher ตรงกับราคาเป้าหมายแล้ว ({actual_price:,.2f} บาท)"
                            )
                            continue

                        self.app.update_log(
                            f"🔄 [Phase 2: Pattern CP เดิม] หลังใส่ Seller Voucher ราคายังมีส่วนต่าง ({diff_val:+,.2f} บาท) เข้าสู่ขั้นตอนปรับราคาตาม Pattern เดิม..."
                        )

                    # ══════════════════════════════════════════════════════════
                    # ══════════════════════════════════════════════════════════
                    # ขั้นตอนที่ 2 (Phase 2): ปรับราคาตาม Pattern เดิมใน cp_data.xlsx หรือ SMCO
                    # ══════════════════════════════════════════════════════════
                    # กรณีที่ 1: marketplace_item_price > smco_item_price? (diff > 0)
                    # ถ้าราคาขายบน SMCO ต่ำกว่าราคาที่ลูกค้าซื้อ อาจเกิดจากมี Auto Top-up ติดอยู่
                    # ตรวจสอบว่ามีคูปอง CP/DC หรือ Remark ราคาที่ตรงกับ expected_price ก่อนปรับราคาขึ้น (Overcharge)
                    if diff_val > 0:
                        bypassed = False
                        oc_amount_to_apply = None
                        matched_cand = None
                        pure_cp_cand = None

                        if cp_candidates:
                            for cand in cp_candidates:
                                cp_signal = str(cand.get("cp_name", "")).strip().upper()
                                cand_has_oc = is_valid_adjustment(cand.get("oc_amount", "")) or is_auto_adjustment(cand.get("oc_amount", ""))
                                if is_clear_all_cp(cand.get("cp_name")):
                                    # no = เอาคูปอง/Auto Top-up ออกทั้งหมดบน SMCO แล้วข้ามการปรับราคาขึ้น
                                    self.clear_all_cp_on_smco(item_no_1indexed, sku_key)
                                    bypassed = True
                                    break
                                elif cp_signal in BYPASS_CP_MARKERS and not cand_has_oc:
                                    self.app.update_log(f"⏩ ข้ามการปรับราคาสำหรับ SKU: {sku_key} (กำหนดเป็น {cand.get('cp_name')})")
                                    bypassed = True
                                    break
                                elif cand_has_oc:
                                    # NONE + oc_amount ต้องปรับ OC ของแถวตามค่าที่ระบุ (ไม่ถูกข้าม)
                                    oc_amount_to_apply = str(cand.get("oc_amount", "")).strip()
                                    matched_cand = cand
                                    self.app.update_log(f"⚡ ปรับราคาขึ้น (Overcharge) จากข้อมูลแคมเปญ: {oc_amount_to_apply} บาท")
                                    break
                                elif cand.get("cp_name") and str(cand.get("cp_name", "")).strip():
                                    cand_cp_str = str(cand.get("cp_name", "")).strip()
                                    if cand_cp_str.upper() not in ["NONE", "BYPASS", "NO_CP", "NO CP", "PASSTHROUGH"] and "ไม่มี" not in cand_cp_str:
                                        pure_cp_cand = cand

                        if not bypassed:
                            # 1.1 ถ้าในตารางมี candidate ที่ระบุคูปอง (cp_name) โดยไม่มีการระบุ oc_amount
                            # แสดงว่าราคานี้ใช้คูปองตัวนี้และต้องปลด Auto Top-up ออก -> ให้ใส่คูปองก่อน ห้าม Overcharge ซ้อน
                            if pure_cp_cand is not None and oc_amount_to_apply is None:
                                cand_cp_name = str(pure_cp_cand.get("cp_name", "")).strip()
                                self.app.update_log(
                                    f"🔍 พบสูตรคูปอง [{cand_cp_name}] ในตารางสำหรับราคา {expected_price} (ราคาบน SMCO ต่ำกว่าอาจเกิดจาก Auto Top-up) -> ทำการเลือกคูปองและปลด Auto Top-up ออกแทนการ Overcharge..."
                                )
                                try:
                                    self.apply_candidate_coupons_if_missing(item_no_1indexed, sku_key, cand_cp_name)
                                except Exception as ex_cp:
                                    print(f"Error applying pure cp candidate in diff > 0: {ex_cp}")
                                time.sleep(0.5)

                                # 1.1b กรณีคูปองครบอยู่แล้วแต่ราคายังต่ำ (เช่น log ขึ้น "ข้ามการเลือกซ้ำ" แล้ว Round 2 ยังต่าง):
                                # แปลว่าคูปองอธิบายราคาไม่ได้ (base drift/ส่วนลดคูปองเปลี่ยน) ไม่ใช่ Auto Top-up เกินมา
                                # ถ้าตรวจซ้ำแล้วส่วนต่างเท่าเดิมเป๊ะ (ราคาไม่ขยับเลย) ให้ Overcharge ส่วนต่างที่เหลือ
                                # (เคารพกฎเดียวกับ 1.3: มี seller voucher ห้าม auto-OC) แล้วปล่อยให้ Round 2 เป็นผู้ตัดสิน
                                try:
                                    re_res = self.bot.ProductManager.verify_item_price()
                                    re_info = (re_res or {}).get(sku_key, {}) if isinstance(re_res, dict) else {}
                                    re_diff = re_info.get("diff", 0) if isinstance(re_info, dict) else 0
                                    if isinstance(re_diff, (int, float)) and not isinstance(re_diff, bool):
                                        if re_diff > 0 and abs(float(re_diff) - float(diff_val)) <= 0.05:
                                            if seller_voucher > 0:
                                                self.app.update_log(
                                                    f"ℹ️ คูปอง [{cand_cp_name}] ครบแล้วแต่ราคายังต่ำกว่า {float(re_diff):,.2f} บาท "
                                                    f"ออเดอร์มี Seller Voucher -> ไม่ Overcharge อัตโนมัติ เพื่อความปลอดภัย"
                                                )
                                            else:
                                                self.app.update_log(
                                                    f"⚡ คูปอง [{cand_cp_name}] ครบแล้วแต่ราคายังต่ำกว่า {float(re_diff):,.2f} บาท "
                                                    f"(คูปองขยับราคาไม่ได้) -> Overcharge ส่วนต่างที่เหลือ {float(re_diff):,.2f} บาท"
                                                )
                                                logger.info(f"[diff>0 residual] SKU {sku_key}: coupons exact but still low by {re_diff}, OC remainder")
                                                self.smco_set_overcharge_product(sku_key, str(re_diff))
                                                time.sleep(0.5)
                                                # บันทึก suggested OC (ยิงต่ำกว่าแล้ว OC ทันที) เพื่อให้รอบหน้าไม่ต้องเดา:
                                                # เก็บเป็น suggest (ยังไม่ยืนยัน) — admin ย้ายไป oc_amount เมื่อตรวจแล้ว
                                                try:
                                                    self._record_missing_cp_with_dates(
                                                        sku_key, expected_price,
                                                        suggested_cp_code=cand_cp_name,
                                                        remark=f"ยิงต่ำกว่า {float(re_diff):,.2f} แล้ว OC ทันที (auto-suggest)",
                                                        suggested_oc_amount=str(re_diff),
                                                    )
                                                except Exception as _e_sugg_oc:
                                                    print(f"[suggest-oc] skip: {_e_sugg_oc}")
                                except Exception as ex_re:
                                    print(f"[diff>0 residual] re-verify skipped: {ex_re}")

                            # 1.2 ถ้า candidate มีการระบุ oc_amount ชัดเจนในตาราง -> ปรับราคาขึ้นตาม oc_amount และใส่คูปอง (ถ้ามี)
                            elif oc_amount_to_apply is not None:
                                cand_to_run = matched_cand or {"oc_amount": oc_amount_to_apply}
                                self.apply_chosen_pricing_candidate(item, sku_key, item_no_1indexed, cand_to_run, expected_price, purchased_date)

                            # 1.3 ถ้าไม่มี candidate ในตารางเลย
                            # เมื่อราคาที่ได้จาก response / POS ต่ำกว่าราคาที่ต้องออกบิล (diff_val > 0)
                            # คูปองส่วนลดทั่วไปไม่สามารถเพิ่มราคาได้ (เว้นแต่คูปองระบุ Remark ราคาเป้าหมายตรงๆ)
                            # ถ้าไม่มีคูปองระบุ Remark ตรงราคา ให้ถือเป็นเคส Overcharge ทันที
                            else:
                                direct_smco_cands = self.find_all_matching_coupons_on_smco(
                                    0, expected_price=expected_price, order_date=purchased_date, sku=sku_key,
                                    actual_price=actual_price
                                )
                                sugg_info = self.find_suggested_cp_for_discount(
                                    0, expected_price=expected_price, order_date=purchased_date, sku=sku_key,
                                    actual_price=actual_price
                                )

                                # ตรวจสอบว่าพบคูปองที่ Remark ระบุราคาเป้าหมายตรงกับ expected_price จริงๆ หรือไม่
                                remark_match_cand = None
                                if direct_smco_cands:
                                    for c in direct_smco_cands:
                                        if c.get("is_remark_target_match"):
                                            remark_match_cand = c
                                            break
                                if not remark_match_cand and sugg_info and sugg_info.get("score", 0) >= 100000000:
                                    remark_match_cand = sugg_info

                                if remark_match_cand:
                                    suggested_cp_code = remark_match_cand.get("suggested_code") or remark_match_cand.get("code") or ""
                                    self._record_missing_cp_with_dates(sku_key, expected_price, suggested_cp_code, remark_match_cand, order_date=purchased_date)
                                    log_msg = (
                                        f"ℹ️ พบคูปองแนะนำ [{suggested_cp_code}] บน SMCO ที่ระบุราคาตรงกับ {expected_price} สำหรับ SKU: {sku_key} "
                                        f"-> หยุดเพื่อให้ตรวจสอบก่อนทำการ Overcharge"
                                    )
                                    logger.info(log_msg)
                                    self.app.update_log(log_msg)
                                    self._raise_missing_cp_guide(
                                        item, sku_key, actual_price, expected_price, purchased_date,
                                        has_entry=False, suggested_cp_info=remark_match_cand
                                    )
                                elif seller_voucher > 0:
                                    self.app.update_log(
                                        f"ℹ️ ออเดอร์มี Seller Voucher แต่ไม่มีการระบุ oc_amount ใน cp_data.xlsx สำหรับ SKU: {sku_key} (ส่วนต่าง: +{diff_val:,.2f} บาท) -> ไม่ทำการ Overcharge อัตโนมัติ เพื่อความปลอดภัย"
                                    )
                                else:
                                    # ราคาที่ได้จาก response / POS ต่ำกว่า expected_price -> ปรับราคาขึ้น (Overcharge) ได้เลยทันที
                                    raw_pre = getattr(self, 'last_preselected_smco_coupons', None) or []
                                    topup_code = " ".join(raw_pre) if raw_pre else ""

                                    self.app.update_log(
                                        f"⚡ ราคาต้นบน POS ({actual_price:,.2f}) ต่ำกว่าราคาที่ต้องออกบิล ({expected_price:,.2f}) "
                                        f"-> ปรับราคาขึ้น (Overcharge) สำหรับ SKU: {sku_key} จำนวน {diff_val:,.2f} บาท ทันที"
                                        + (f" (มีคูปอง Top-up: {topup_code})" if topup_code else "")
                                    )
                                    self.smco_set_overcharge_product(sku_key, str(diff_val))
                                    time.sleep(0.5)

                                    # บันทึก suggested OC พร้อมคูปอง Top-up ลงตาราง cp_data เพื่อให้ออเดอร์ถัดไปมีข้อมูลพร้อม
                                    try:
                                        self._record_missing_cp_with_dates(
                                            sku_key, expected_price,
                                            suggested_cp_code=topup_code,
                                            remark=f"ยิงต่ำกว่า {float(diff_val):,.2f} แล้ว OC ทันที (auto-suggest)",
                                            suggested_oc_amount=str(diff_val),
                                        )
                                    except Exception as _e_sugg_oc2:
                                        print(f"[suggest-oc] skip: {_e_sugg_oc2}")

                    # กรณีที่ 2: marketplace_item_price < smco_item_price? (diff < 0)
                    elif diff_val < 0:
                        self.app.update_log(f"🔍 กำลังหาคูปองลดราคาสำหรับ SKU: {sku_key} (พบ {len(cp_candidates)} รูปแบบใน CP Data)")

                        # สแกนดูว่าในบรรดา candidates จากตาราง มีกี่ชุดที่พบคูปองบนหน้าเว็บ SMCO จริง
                        available_candidates = self.scan_matching_cp_candidates_on_smco(
                            item_no_1indexed, cp_candidates or [], required_seller_voucher=0.0,
                            order_date=purchased_date
                        )

                        target_discount = abs(float(diff_val))
                        sugg_info = self.find_suggested_cp_for_discount(
                            target_discount, require_seller_voucher=False, order_date=purchased_date, expected_price=expected_price, sku=sku_key,
                            actual_price=actual_price
                        )
                        suggested_cp_code = sugg_info["suggested_code"] if sugg_info else ""

                        # สแกนหาคูปองตรงทั้งหมดที่ปรากฏบน SMCO ขณะนี้ (Realtime SMCO candidate discovery)
                        direct_smco_candidates = self.find_all_matching_coupons_on_smco(
                            target_discount, expected_price=expected_price, order_date=purchased_date, sku=sku_key, require_seller_voucher=False,
                            actual_price=actual_price
                        )

                        # รวมชุดตัวเลือกทั้งหมด (จากตาราง CP Data + คูปองใหม่ที่พบสดๆ บน SMCO)
                        unified_candidates = list(available_candidates)

                        def candidate_matches_direct(table_cand: dict, direct_cand: dict) -> bool:
                            t_cp = str(table_cand.get("cp_name", "")).strip().upper()
                            d_cp = str(direct_cand.get("cp_name", "")).strip().upper()
                            t_tokens = set(t_cp.split())
                            d_tokens = set(d_cp.split())
                            has_adj = (is_valid_adjustment(table_cand.get("oc_amount")) or is_valid_adjustment(table_cand.get("dc_amount"))
                                       or is_auto_adjustment(table_cand.get("oc_amount")) or is_auto_adjustment(table_cand.get("dc_amount")))
                            # ถ้าตารางมีปรับราคา OC/DC ร่วมด้วย ถือว่าเป็นคนละสูตรกับคูปองลดตรงๆ บน SMCO
                            if has_adj:
                                return False
                            return t_tokens == d_tokens

                        for dc in direct_smco_candidates:
                            already_in_table = any(candidate_matches_direct(tc, dc) for tc in available_candidates)
                            if not already_in_table:
                                unified_candidates.append(dc)

                        # ─── CASE 0: ไม่พบชุดใดที่ใช้ได้บน SMCO เลย ───
                        if len(unified_candidates) == 0:
                            has_entry = len(cp_candidates) > 0
                            self._record_missing_cp_with_dates(sku_key, expected_price, suggested_cp_code, sugg_info, order_date=purchased_date)
                            log_msg = f"❌ ไม่พบชุด CP/DC ใดที่ตรงกับในระบบ SMCO สำหรับ SKU: {sku_key} (วันที่: {purchased_date}, ราคาที่ต้องออก: {expected_price}) -> หยุดปรับราคาและสร้างคำถาม"

                            logger.warning(log_msg)
                            self.app.update_log(log_msg)
                            self._raise_missing_cp_guide(item, sku_key, actual_price, expected_price, purchased_date, has_entry=has_entry, cp_candidates=cp_candidates, suggested_cp_info=sugg_info)

                        # ─── CASE 1: พบชุดที่ตรงบน SMCO พอดี 1 ชุด ───
                        elif len(unified_candidates) == 1:
                            # หาก 1 ชุดนี้เป็นคูปองใหม่ที่พบเฉพาะบน SMCO แต่ยังไม่เคยระบุในตาราง cp_data.xlsx
                            if unified_candidates[0].get("source") == "SMCO" and len(available_candidates) == 0:
                                self._record_missing_cp_with_dates(sku_key, expected_price, suggested_cp_code, sugg_info, order_date=purchased_date)
                                log_msg = f"ℹ️ พบคูปองแนะนำ [{suggested_cp_code}] บน SMCO สำหรับ SKU: {sku_key} แต่ยังไม่ได้บันทึกใน cp_data.xlsx -> หยุดเพื่อให้ตรวจสอบก่อน"
                                logger.info(log_msg)
                                self.app.update_log(log_msg)
                                self._raise_missing_cp_guide(item, sku_key, actual_price, expected_price, purchased_date, has_entry=False, suggested_cp_info=sugg_info)

                            chosen_cand = unified_candidates[0]
                            cp_name = chosen_cand.get("cp_name", "")
                            oc_amount_str = chosen_cand.get("oc_amount", "")
                            dc_amount_str = chosen_cand.get("dc_amount", "")
                            is_bypass_signal = str(cp_name).strip().upper() in ["NONE", "BYPASS", "NO_CP", "NO CP", "PASSTHROUGH"]

                            if is_bypass_signal and not has_oc_dc_adjustment(oc_amount_str, dc_amount_str):
                                self.app.update_log(f"⏩ ข้ามการปรับราคาสำหรับ SKU: {sku_key} (กำหนดเป็น {cp_name})")
                                continue

                            has_valid_cp = bool(cp_name and not is_bypass_signal and cp_name.strip() != "")
                            has_valid_oc = is_valid_adjustment(oc_amount_str) or is_auto_adjustment(oc_amount_str)
                            has_valid_dc = is_valid_adjustment(dc_amount_str) or is_auto_adjustment(dc_amount_str)

                            if not (has_valid_cp or has_valid_oc or has_valid_dc):
                                self._record_missing_cp_with_dates(sku_key, expected_price, suggested_cp_code, sugg_info, order_date=purchased_date)
                                self._raise_missing_cp_guide(item, sku_key, actual_price, expected_price, purchased_date, has_entry=True, suggested_cp_info=sugg_info)

                            self.apply_chosen_pricing_candidate(item, sku_key, item_no_1indexed, chosen_cand, expected_price, purchased_date)

                        # ─── CASE 2: พบชุดที่ตรงบน SMCO มากกว่า 1 ชุด (Ambiguity Detected -> Conflict Resolver) ───
                        else:
                            ambiguous_details = []
                            for idx_a, ac in enumerate(unified_candidates, start=1):
                                src = " (คูปองใหม่บน SMCO)" if ac.get("source") == "SMCO" else " (จากตาราง CP Data)"
                                _pd = ac.get("pattern_discount", ac.get("discount"))
                                try:
                                    _pd_txt = f"{float(_pd):,.2f}" if _pd not in (None, "") else "-"
                                except Exception:
                                    _pd_txt = "-"
                                desc = f"ชุดที่ {idx_a}: CP='{ac.get('cp_name')}', OC='{ac.get('oc_amount') or '-'}', DC='{ac.get('dc_amount') or '-'}', ส่วนลด={_pd_txt}{src}"
                                ambiguous_details.append(desc)

                            ambiguity_str = "\n".join(f"  • {d}" for d in ambiguous_details)
                            log_warn = (
                                f"⚠️ [Conflict Resolver] พบชุด CP/DC ที่ตรงเงื่อนไขบนหน้าเว็บ SMCO มากกว่า 1 ชุด ({len(unified_candidates)} ชุด) สำหรับ SKU: {sku_key}\n"
                                f"{ambiguity_str}"
                            )
                            logger.info(log_warn)
                            self.app.update_log(log_warn)

                            # 1. ตรวจสอบว่าในแท็บ conflict_resolver มีการอนุมัติ (Admin Selection) หรือยัง
                            #    กฎใหม่: admin_selection ไม่ว่าง + status ไม่ใช่กลุ่มยกเลิก -> ชนะทันที ไม่สนวันที่
                            #    (รองรับทั้งตัวที่อยู่ใน unified_candidates และตัวที่ Admin พิมพ์เองนอกลิสต์)
                            admin_cand = None
                            try:
                                admin_pick_raw = self.get_admin_resolver_override(sku_key, expected_price)
                                if admin_pick_raw:
                                    for uc in unified_candidates:
                                        c_name_u = str(uc.get('cp_name', '') or '').strip().upper()
                                        # Order-insensitive match: same token set counts as same pattern
                                        if (canonical_cp_pattern(c_name_u) == canonical_cp_pattern(admin_pick_raw)
                                                or c_name_u == admin_pick_raw or admin_pick_raw in c_name_u or c_name_u in admin_pick_raw):
                                            admin_cand = uc
                                            break
                                    if admin_cand is None:
                                        oc_lu, dc_lu = self._lookup_oc_dc_for_pattern(sku_key, expected_price, admin_pick_raw)
                                        admin_cand = {"cp_name": admin_pick_raw, "oc_amount": oc_lu, "dc_amount": dc_lu, "source": "ADMIN"}
                            except Exception as ex_conf:
                                print(f"[Conflict Resolver] Error checking admin selection: {ex_conf}")

                            # 2. บันทึกทุก Pattern ที่พบลงใน cp_data เพื่อเก็บเป็นประวัติและทางเลือก
                            def calc_candidate_net_price(c_item):
                                """คำนวณราคาสุทธิที่แท้จริงของ Candidate จาก base price, ส่วนลดคูปอง และยอดปรับมือ OC/DC"""
                                sp = c_item.get("sale_price")
                                if sp is not None:
                                    try:
                                        return round(float(sp), 2)
                                    except Exception:
                                        pass

                                base_p = self.get_base_price_for_sku(
                                    sku_key,
                                    actual_price=actual_price if isinstance(actual_price, (int, float)) and actual_price > 0 else None,
                                    expected_price=expected_price,
                                    order_date=purchased_date
                                )
                                if base_p <= 0:
                                    try:
                                        base_p = float(actual_price) if isinstance(actual_price, (int, float)) else (float(expected_price) - float(diff_val))
                                    except Exception:
                                        base_p = float(expected_price)

                                disc = 0.0
                                cd_cash = c_item.get("couponDetailCash")
                                cd_disc = c_item.get("couponDetailDisc")
                                if (cd_cash is not None and str(cd_cash).strip() != "") or (cd_disc is not None and str(cd_disc).strip() != ""):
                                    try:
                                        disc = float(cd_cash or 0.0) + float(cd_disc or 0.0)
                                    except Exception:
                                        pass
                                if disc <= 0:
                                    for k in ["pattern_discount", "discount"]:
                                        val = c_item.get(k)
                                        if val is not None and str(val).strip() != "":
                                            try:
                                                disc = float(val)
                                                break
                                            except Exception:
                                                pass

                                def _parse_adj(val):
                                    if not is_valid_adjustment(val):
                                        return 0.0
                                    try:
                                        return sum(float(x) for x in str(val).split() if x.replace('.', '', 1).isdigit() or (x.startswith('-') and x[1:].replace('.', '', 1).isdigit()))
                                    except Exception:
                                        return 0.0

                                oc = _parse_adj(c_item.get("oc_amount"))
                                dc = _parse_adj(c_item.get("dc_amount"))
                                return round(base_p - disc + oc - dc, 2)

                            for cand in unified_candidates:
                                # ข้าม candidate ที่มาจากตาราง cp_data อยู่แล้ว (source != "SMCO") ห้ามบันทึกซ้ำลงไปอีกเด็ดขาด!
                                if cand.get("source") != "SMCO":
                                    continue

                                # กรองวันที่สั่งซื้อของลูกค้า: ตรวจสอบว่า candidate นี้ครอบคลุมวันที่สั่งซื้อหรือไม่
                                if purchased_date and not is_coupon_valid_for_order(cand, purchased_date):
                                    logger.info(f"⏭️ ข้ามการบันทึก pattern [{cand.get('cp_name')}] ลง cp_data เนื่องจากไม่อยู่ในช่วงวันที่สั่งซื้อ ({purchased_date})")
                                    continue

                                c_cp = str(cand.get("cp_name", "") or "").strip()
                                c_oc = str(cand.get("oc_amount", "") or "").strip()
                                c_dc = str(cand.get("dc_amount", "") or "").strip()
                                # DC ของ pattern ที่มี DC ต้องเท่ากับส่วนต่างของออเดอร์นี้ (ราคาจริง − expected)
                                # ไม่คัดลอกค่า DC ของแถวอื่นที่ราคาเดียวกัน เพราะออเดอร์ราคาอื่นของ SKU เดียวกันจะได้ DC ผิด
                                if c_dc and isinstance(actual_price, (int, float)) and float(actual_price) - float(expected_price) > 0.05:
                                    c_dc = f"{round(float(actual_price) - float(expected_price), 2):g}"
                                c_src = cand.get("source", "")
                                cand_sugg_info = sugg_info if (sugg_info and sugg_info.get("suggested_code") == c_cp) else None
                                cand_rem = cand.get("remark", "")
                                cand_start = cand.get("start_date") or cand.get("usage_start_date") or cand.get("suggested_usage_start_date")
                                cand_end = cand.get("end_date") or cand.get("usage_end_date") or cand.get("suggested_usage_end_date")

                                # คำนวณราคาจริงของ Pattern นี้ เพื่อไม่ให้ลงราคา sale_price ผิด (ป้องกัน Bug บันทึกเนียนราคาผิด)
                                # sale_price ของ cp_data ต้องเป็น expected ของ SKU เสมอ (ไม่ใช่ราคาที่คำนวณจาก candidate
                                # หรือราคาจริงของออเดอร์) มิฉะนั้น suggest จะถูกบันทึกลงแถวราคาอื่นของ SKU เดียวกัน
                                target_rec_price = float(expected_price)

                                resolved_rem, resolved_start, resolved_end = self.resolve_multi_coupon_info(
                                    c_cp,
                                    expected_price=target_rec_price,
                                    default_remark=cand_rem,
                                    default_start=cand_start,
                                    default_end=cand_end,
                                    sku=sku_key
                                )

                                # ตรวจสอบเพิ่มเติมกับ resolved_start และ resolved_end ว่าครอบคลุมวันที่สั่งซื้อหรือไม่
                                parsed_p_date = parse_smart_date(purchased_date)
                                if parsed_p_date:
                                    r_s = parse_smart_date(resolved_start)
                                    r_e = parse_smart_date(resolved_end)
                                    if (r_s and parsed_p_date < r_s) or (r_e and parsed_p_date > r_e):
                                        logger.info(
                                            f"⏭️ ข้ามการบันทึก pattern [{c_cp}] ลง cp_data เนื่องจากช่วงวัน "
                                            f"[{resolved_start} - {resolved_end}] ไม่ครอบคลุมวันที่สั่งซื้อ ({purchased_date})"
                                        )
                                        continue

                                self._record_missing_cp_with_dates(
                                    sku_key=sku_key,
                                    expected_price=target_rec_price,
                                    suggested_cp_code=c_cp,
                                    sugg_info=cand_sugg_info,
                                    oc_amount="",
                                    dc_amount="",
                                    suggested_oc_amount=c_oc,
                                    suggested_dc_amount=c_dc,
                                    cp_name="",  # บันทึกเฉพาะฝั่ง suggest ก่อน ไม่แตะช่องใช้จริง (cp_name, oc_amount, dc_amount) จนกว่าจะมีการยิงผ่านจริง
                                    start_date=resolved_start,
                                    end_date=resolved_end,
                                    remark=resolved_rem,
                                    pattern_discount=cand.get("pattern_discount", cand.get("discount")),
                                    coupon_cash=cand.get("couponDetailCash"),
                                    coupon_disc=cand.get("couponDetailDisc"),
                                    order_date=purchased_date
                                )

                            # 3. เลือกตัวที่จะนำไปใช้งาน: หากมี Admin Selection ให้ใช้ตาม Admin; หากยังไม่มี ให้ใช้ Smart Suggested Winner
                            if admin_cand is not None:
                                chosen_cand = admin_cand
                                self.app.update_log(f"🎯 [Conflict Resolver] ใช้สูตรตามที่ Admin อนุมัติ: [{chosen_cand.get('cp_name')}] สำหรับ SKU: {sku_key}")
                            else:
                                # Smart Tie-Breaker: คัดเลือกตัวที่ดีที่สุด โดยยึด "ความถูกต้องของราคาสุทธิ" เป็นเงื่อนไขสูงสุด (Hard Constraint)
                                def score_candidate(c_item):
                                    sc = 0
                                    # ─── เกณฑ์ที่ 1: ความถูกต้องของราคา (Price Accuracy) ───
                                    c_net = calc_candidate_net_price(c_item)
                                    price_diff = abs(c_net - float(expected_price)) if c_net is not None else 9999.0
                                    if price_diff <= 0.05:
                                        sc += 2000  # ราคาตรงเป๊ะ ชนะขาด
                                    elif price_diff <= 1.0:
                                        sc += 800   # ปัดเศษเล็กน้อย
                                    else:
                                        sc -= 5000  # ราคาไม่ตรงเป้าหมาย ตัดแต้มทันที ห้ามเป็นผู้ชนะ

                                    # ─── เกณฑ์ที่ 2: วันที่และระยะเวลาโปรโมชัน ───
                                    c_st = parse_smart_date(c_item.get("start_date") or c_item.get("usage_start_date") or c_item.get("suggested_usage_start_date"))
                                    c_en = parse_smart_date(c_item.get("end_date") or c_item.get("usage_end_date") or c_item.get("suggested_usage_end_date"))
                                    ord_d = parse_smart_date(purchased_date)
                                    if c_item.get("is_expired"):
                                        sc -= 100
                                    if ord_d and c_st and c_en:
                                        if c_st <= ord_d <= c_en:
                                            sc += 50
                                        elif ord_d > c_en:
                                            sc -= 80

                                    # ─── เกณฑ์ที่ 2.5: ความสอดคล้องกับ Marketplace (Platform Alignment) ───
                                    current_mp = ""
                                    try:
                                        if hasattr(self.app, 'marketplace_target') and hasattr(self.app.marketplace_target, 'get'):
                                            current_mp = str(self.app.marketplace_target.get() or '').strip().upper()
                                    except Exception:
                                        current_mp = ""

                                    if current_mp:
                                        PLATFORM_KEYWORDS = {
                                            'SHOPEE': ['SHP', 'SHOPEE', 'SP'],
                                            'TIKTOK': ['TT', 'TIKTOK', 'TIK TOK'],
                                            'LAZADA': ['LZD', 'LAZADA', 'LAZ']
                                        }
                                        c_desc_all = f"{c_item.get('desc', '')} {c_item.get('remark', '')}".upper()
                                        for other_mp, kws in PLATFORM_KEYWORDS.items():
                                            if other_mp != current_mp and any(kw in c_desc_all for kw in kws):
                                                sc -= 10000  # ตัดสิทธิ์คูปองของแพลตฟอร์มอื่นทันที
                                        if current_mp in PLATFORM_KEYWORDS and any(kw in c_desc_all for kw in PLATFORM_KEYWORDS[current_mp]):
                                            sc += 1500  # ให้คะแนนพิเศษสำหรับคูปองที่ระบุแพลตฟอร์มตรง

                                    # ─── เกณฑ์ที่ 3: ความเรียบง่ายของสูตร (เฉพาะเมื่อราคาถูกต้องเท่านั้น) ───
                                    if price_diff <= 0.05:
                                        if not is_valid_adjustment(c_item.get("oc_amount")) and not is_valid_adjustment(c_item.get("dc_amount")):
                                            sc += 20
                                        cp_count = len(str(c_item.get("cp_name") or "").split())
                                        sc -= (cp_count * 5)

                                    if c_st:
                                        try:
                                            sc += (c_st - datetime.date(2026, 1, 1)).days * 0.1
                                        except Exception:
                                            pass
                                    return sc

                                sorted_candidates = sorted(unified_candidates, key=score_candidate, reverse=True)
                                chosen_cand = sorted_candidates[0]
                                suggested_winner_code = str(chosen_cand.get("cp_name") or "").strip()

                                # สร้าง Conflict Record ส่งขึ้นแท็บ conflict_resolver (รองรับ candidates ไม่จำกัดจำนวน)
                                cand_desc_list = []
                                for idx_c, c in enumerate(unified_candidates, start=1):
                                    c_name = c.get("cp_name") or "-"
                                    c_rem = f" ({c.get('remark')})" if c.get('remark') else ""
                                    cand_desc_list.append(f"{c_name}{c_rem}")

                                candidates_multiline = "\n".join(cand_desc_list)
                                chosen_net = calc_candidate_net_price(chosen_cand)
                                if chosen_net is not None and abs(chosen_net - float(expected_price)) <= 0.05:
                                    reason_str = f"ระบบแนะนำ {suggested_winner_code} เพราะคำนวณราคาสุทธิได้ {chosen_net:,.2f} บาท ตรงกับราคาขายจริง และช่วงวันที่เหมาะสม"
                                else:
                                    reason_str = f"ระบบแนะนำ {suggested_winner_code} เพราะวันที่ตรงกับช่วงโปรโมชันและสูตรเหมาะสมที่สุด"
                                existing_admin_sel = ""
                                existing_status = "PENDING"
                                try:
                                    existing_pick = self.get_admin_resolver_override(sku_key, expected_price)
                                    if existing_pick:
                                        existing_admin_sel = existing_pick
                                        existing_status = "APPROVED"
                                except Exception:
                                    pass

                                current_mp = ""
                                try:
                                    if hasattr(self.app, 'marketplace_target') and hasattr(self.app.marketplace_target, 'get'):
                                        current_mp = str(self.app.marketplace_target.get() or '').strip().upper()
                                except Exception:
                                    current_mp = ""

                                conflict_payload = {
                                    "sku": str(sku_key).strip().upper(),
                                    "marketplace": current_mp,
                                    "sale_price": float(expected_price),
                                    "candidates": candidates_multiline,
                                    "candidates_count": len(unified_candidates),
                                    # Legacy fallback columns สำหรับชีตเวอร์ชันเก่า
                                    "candidate_1": cand_desc_list[0] if len(cand_desc_list) > 0 else "",
                                    "candidate_2": cand_desc_list[1] if len(cand_desc_list) > 1 else "",
                                    "candidate_3": cand_desc_list[2] if len(cand_desc_list) > 2 else "",
                                    "suggested_winner": suggested_winner_code,
                                    "reason": reason_str,
                                    "admin_selection": existing_admin_sel,
                                    "status": existing_status,
                                    "last_updated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                }
                                if hasattr(self, '_dual_cp_loader') and self._dual_cp_loader:
                                    self._dual_cp_loader.push_conflict_record(conflict_payload)
                                    # Local-first: เขียนลงแท็บ conflict_resolver ในไฟล์ local ด้วย
                                    # (เครื่องที่ไม่มี GAS / offline จะได้มีแถวให้ admin มากรอก)
                                    try:
                                        self._dual_cp_loader.save_conflict_record_local(conflict_payload)
                                    except Exception as _e_local_conf:
                                        print(f"[conflict-local] skip: {_e_local_conf}")

                                self.app.update_log(
                                    f"💡 [Conflict Resolver] บันทึกข้อขัดแย้งเข้าแท็บ conflict_resolver เรียบร้อยแล้ว -> สูตรที่ระบบแนะนำ: [{suggested_winner_code}]"
                                )

                            # 4. ดำเนินการออกบิลต่อด้วย chosen_cand
                            cp_name = chosen_cand.get("cp_name", "")
                            is_bypass_signal = str(cp_name).strip().upper() in ["NONE", "BYPASS", "NO_CP", "NO CP", "PASSTHROUGH"]

                            if is_bypass_signal and not has_oc_dc_adjustment(chosen_cand.get("oc_amount"), chosen_cand.get("dc_amount")):
                                self.app.update_log(f"⏩ ข้ามการปรับราคาสำหรับ SKU: {sku_key} (กำหนดเป็น {cp_name})")
                                continue

                            # 🛑 บอทห้ามกดเลือกคูปองเองเมื่อสูตรที่ชนะยังไม่ได้ยืนยันในตาราง cp_data
                            # (พบสดๆ บน SMCO / cp_name ยังว่าง) -> หยุดให้ Admin ยืนยันเหมือน CASE 1
                            # ยกเว้น Admin อนุมัติผ่าน conflict_resolver แล้ว (admin_cand is not None)
                            if admin_cand is None and chosen_cand.get("source") == "SMCO":
                                log_msg = (
                                    f"⚠️ พบคูปองแนะนำ [{cp_name}] บน SMCO สำหรับ SKU: {sku_key} "
                                    f"แต่ยังไม่ได้ยืนยันใน cp_data.xlsx (cp_name ยังว่าง) "
                                    f"-> หยุดเพื่อให้ตรวจสอบก่อน (บันทึกลง suggested_cp แล้ว)"
                                )
                                logger.warning(log_msg)
                                self.app.update_log(log_msg)
                                self._raise_missing_cp_guide(
                                    item, sku_key, actual_price, expected_price, purchased_date,
                                    has_entry=len(cp_candidates) > 0, cp_candidates=cp_candidates,
                                    suggested_cp_info=sugg_info,
                                )

                            self.apply_chosen_pricing_candidate(item, sku_key, item_no_1indexed, chosen_cand, expected_price, purchased_date)

    def apply_chosen_pricing_candidate(
        self,
        item: dict,
        sku_key: str,
        item_no_1indexed: int,
        chosen_cand: dict,
        expected_price: float,
        purchased_date: str
    ) -> bool:
        """
        ดำเนินการเลือกคูปองและปรับราคา OC/DC ตาม Candidate ที่เลือก
        รองรับการคำนวณส่วนต่างอัตโนมัติ (คำว่า 'auto' ในช่อง oc_amount หรือ dc_amount)
        โดยคำนวณส่วนต่างต่อ 1 หน่วย (Qty=1) เสมอ เพื่อป้องกันส่วนลดทวีคูณตามจำนวนชิ้น
        พร้อมทั้งอัปเดตบันทึกค่าจริงแทนที่ 'auto' ใน cp_data.xlsx และ Google Sheet (GAS)
        """
        cp_name = str(chosen_cand.get("cp_name", "") or "").strip()
        oc_amount_str = str(chosen_cand.get("oc_amount", "") or "").strip()
        dc_amount_str = str(chosen_cand.get("dc_amount", "") or "").strip()
        if is_clear_all_cp(cp_name):
            # no = เอาคูปองออกทั้งหมดบน SMCO แล้วไม่ปรับ DC/OC ของแถว
            self.clear_all_cp_on_smco(item_no_1indexed, sku_key)
            self.app.update_log(f"⏩ cp_name = no: ไม่ปรับ DC/OC ของแถวสำหรับ SKU: {sku_key}")
            return True

        is_bypass_signal = cp_name.upper() in BYPASS_CP_MARKERS

        if is_bypass_signal:
            # NONE/BYPASS หมายถึงไม่เลือกคูปอง แต่ถ้าแถวยังมี OC/DC ต้องปรับราคาตามยอดนั้น
            if not has_oc_dc_adjustment(oc_amount_str, dc_amount_str):
                self.app.update_log(f"⏩ ข้ามการปรับราคาสำหรับ SKU: {sku_key} (กำหนดเป็น {cp_name})")
                return True
            self.app.update_log(f"⏩ ไม่เลือกคูปอง ({cp_name}) แต่ปรับราคาตาม OC/DC ของแถวสำหรับ SKU: {sku_key}")

        has_valid_cp = bool(cp_name and not is_bypass_signal)
        is_auto_oc = is_auto_adjustment(oc_amount_str)
        is_auto_dc = is_auto_adjustment(dc_amount_str)
        has_numeric_oc = is_valid_adjustment(oc_amount_str)
        has_numeric_dc = is_valid_adjustment(dc_amount_str)

        try:
            item_qty = int(item.get('จำนวน', 1))
            if item_qty <= 0:
                item_qty = 1
        except Exception:
            item_qty = 1

        # 1. กดเลือกคูปองบนหน้า POS Cart หากระบุไว้
        if has_valid_cp:
            self.app.update_log(f"🔍 ตรวจสอบและเลือกคูปอง [{cp_name}] สำหรับ SKU: {sku_key}...")
            try:
                cp_ok = self.apply_candidate_coupons_if_missing(item_no_1indexed, sku_key, cp_name)
                if not cp_ok:
                    cp_ok = self.cp_sonic_blow_process(item_no_1indexed, cp_name)
                time.sleep(0.5)
            except Exception as check_err:
                print(f"Error checking and applying candidate coupon [{cp_name}]: {check_err}")
                self.cp_sonic_blow_process(item_no_1indexed, cp_name)
                time.sleep(0.5)

        # 2. ปรับราคาขึ้น (Overcharge) กรณีระบุยอดคงที่
        if has_numeric_oc:
            self.app.update_log(f"⚡ ปรับราคาขึ้น (Overcharge) จากข้อมูลแคมเปญ: {oc_amount_str} บาท")
            self.smco_set_overcharge_product(sku_key, str(oc_amount_str))
            time.sleep(0.5)

        # 3. ปรับราคาขึ้นอัตโนมัติ (Auto Overcharge) เมื่อระบุ "auto"
        if is_auto_oc:
            time.sleep(0.5)
            re_res = self.bot.ProductManager.verify_item_price()
            pos_info = (re_res or {}).get(sku_key, {}) if isinstance(re_res, dict) else {}
            actual_unit_price = pos_info.get("actual")

            if actual_unit_price == "NOT_FOUND" or not isinstance(actual_unit_price, (int, float)):
                err_msg = f"❌ [Auto OC Error] ไม่สามารถอ่านราคาปัจจุบันบน POS สำหรับ SKU: {sku_key} เพื่อคำนวณส่วนต่างได้"
                self.app.update_log(err_msg)
                raise ValueError(err_msg)

            actual_unit_price = float(actual_unit_price)
            # คำนวณส่วนต่างต่อ 1 หน่วย (Qty=1) เสมอ (expected - actual: ค่าบวกแปลว่าราคาบน POS ยังต่ำกว่าเป้าหมาย ต้องปรับขึ้น)
            rem_diff = round(float(expected_price) - actual_unit_price, 2)
            self.app.update_log(
                f"🔍 [Auto OC] ตรวจสอบราคาต่อหน่วย (Qty=1): POS={actual_unit_price:,.2f}, เป้าหมาย={float(expected_price):,.2f} -> ส่วนต่าง={rem_diff:+,.2f} บาท"
            )

            if rem_diff > 0.05:
                oc_val_str = f"{rem_diff:g}"
                self.app.update_log(f"⚡ [Auto OC] ปรับราคาขึ้น (Overcharge): {oc_val_str} บาท/ชิ้น")
                self.smco_set_overcharge_product(sku_key, oc_val_str)
                time.sleep(0.5)
                self.update_auto_adjustment_in_cp_data(sku_key, expected_price, cp_name, resolved_oc=oc_val_str)
                chosen_cand["oc_amount"] = oc_val_str
            elif abs(rem_diff) <= 0.05:
                self.app.update_log("✅ [Auto OC] ราคาบน POS ตรงกับเป้าหมายแล้ว ไม่ต้องปรับราคาขึ้น")
                self.update_auto_adjustment_in_cp_data(sku_key, expected_price, cp_name, resolved_oc="")
                chosen_cand["oc_amount"] = ""
            else:
                err_msg = (
                    f"❌ [Auto OC Error] ราคาบน POS ({actual_unit_price:,.2f} บาท) "
                    f"สูงกว่าราคาเป้าหมาย ({float(expected_price):,.2f} บาท) สำหรับ SKU: {sku_key} "
                    f"(ส่วนต่าง: {-rem_diff:+,.2f} บาท/ชิ้น) -> ไม่สามารถปรับราคาขึ้นได้"
                )
                self.app.update_log(err_msg)
                logger.error(err_msg)
                raise ValueError(err_msg)

        # 4. ปรับราคาลด (Discount) กรณีระบุยอดคงที่
        if has_numeric_dc:
            total_dc = float(dc_amount_str) * item_qty
            self.app.update_log(f"📉 ปรับราคาลด (Discount): {dc_amount_str} x {item_qty} = {total_dc:,.2f} บาท")
            self.smco_set_discount_product(sku_key, str(dc_amount_str), qty=item_qty)
            time.sleep(0.5)

        # 5. ปรับราคาลดอัตโนมัติ (Auto Discount) เมื่อระบุ "auto"
        if is_auto_dc:
            time.sleep(0.5)
            re_res = self.bot.ProductManager.verify_item_price()
            pos_info = (re_res or {}).get(sku_key, {}) if isinstance(re_res, dict) else {}
            actual_unit_price = pos_info.get("actual")

            if actual_unit_price == "NOT_FOUND" or not isinstance(actual_unit_price, (int, float)):
                err_msg = f"❌ [Auto DC Error] ไม่สามารถอ่านราคาปัจจุบันบน POS สำหรับ SKU: {sku_key} เพื่อคำนวณส่วนต่างได้"
                self.app.update_log(err_msg)
                raise ValueError(err_msg)

            actual_unit_price = float(actual_unit_price)
            # คำนวณส่วนต่างต่อ 1 หน่วย (Qty=1) เสมอ (actual - expected: ค่าบวกแปลว่าราคาบน POS ยังแพงกว่าเป้าหมาย ต้องลดเพิ่ม)
            rem_diff = round(actual_unit_price - float(expected_price), 2)
            self.app.update_log(
                f"🔍 [Auto DC] ตรวจสอบราคาต่อหน่วย (Qty=1): POS={actual_unit_price:,.2f}, เป้าหมาย={float(expected_price):,.2f} -> ส่วนต่าง={rem_diff:+,.2f} บาท"
            )

            if rem_diff > 0.05:
                dc_val_str = f"{rem_diff:g}"
                total_dc = rem_diff * item_qty
                self.app.update_log(f"📉 [Auto DC] ปรับราคาลด (Discount): {dc_val_str} x {item_qty} = {total_dc:,.2f} บาท")
                self.smco_set_discount_product(sku_key, dc_val_str, qty=item_qty)
                time.sleep(0.5)
                self.update_auto_adjustment_in_cp_data(sku_key, expected_price, cp_name, resolved_dc=dc_val_str)
                chosen_cand["dc_amount"] = dc_val_str
            elif abs(rem_diff) <= 0.05:
                self.app.update_log("✅ [Auto DC] ราคาบน POS ตรงกับเป้าหมายแล้วหลังใส่คูปอง ไม่ต้องลดเพิ่ม")
                self.update_auto_adjustment_in_cp_data(sku_key, expected_price, cp_name, resolved_dc="")
                chosen_cand["dc_amount"] = ""
            else:
                err_msg = (
                    f"❌ [Auto DC Error] ราคาบน POS หลังใส่คูปอง ({actual_unit_price:,.2f} บาท) "
                    f"ต่ำกว่าราคาเป้าหมาย ({float(expected_price):,.2f} บาท) สำหรับ SKU: {sku_key} "
                    f"(ส่วนต่างเกิน: {abs(rem_diff):,.2f} บาท/ชิ้น) -> คูปองลดเกิน ไม่สามารถใส่ส่วนลดเพิ่มได้"
                )
                self.app.update_log(err_msg)
                logger.error(err_msg)
                raise ValueError(err_msg)

        self.app.update_log(f"✅ ใช้ชุด CP/DC สำหรับ SKU: {sku_key} สำเร็จ")
        return True

    def update_auto_adjustment_in_cp_data(
        self,
        sku_key: str,
        expected_price: float,
        cp_name: str = "",
        resolved_oc: Optional[str] = None,
        resolved_dc: Optional[str] = None
    ) -> None:
        """
        อัปเดตบันทึกค่า oc_amount หรือ dc_amount ที่คำนวณได้อัตโนมัติ (แทนที่คำว่า 'auto')
        ลงใน self.app.cp_df, บันทึกลงไฟล์ Excel (cp_data.xlsx) และซิงก์ขึ้น Google Sheet (GAS)
        """
        sku_clean = str(sku_key).strip().upper()
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # 1. อัปเดตในหน่วยความจำ self.app.cp_df
        matched_idx = None
        if getattr(self.app, 'cp_df', None) is not None and not self.app.cp_df.empty:
            df = self.app.cp_df
            sku_mask = df['sku'].astype(str).str.strip().str.upper() == sku_clean
            price_mask = (pd.to_numeric(df['sale_price'], errors='coerce') - float(expected_price)).abs() <= 0.05
            matching_rows = df[sku_mask & price_mask]

            for idx in matching_rows.index:
                row = df.loc[idx]
                r_cp = str(row.get('cp_name', '') or '').strip()
                r_oc = str(row.get('oc_amount', '') or '').strip().lower()
                r_dc = str(row.get('dc_amount', '') or '').strip().lower()

                # เปรียบเทียบ cp_name แบบไม่สนลำดับ
                cp_match = (canonical_cp_pattern(r_cp) == canonical_cp_pattern(cp_name)) or (not r_cp and not cp_name)
                auto_match = (resolved_oc is not None and r_oc == "auto") or (resolved_dc is not None and r_dc == "auto")
                if cp_match and auto_match:
                    matched_idx = idx
                    break

            if matched_idx is not None:
                if resolved_oc is not None:
                    self.app.cp_df.loc[matched_idx, 'oc_amount'] = resolved_oc
                if resolved_dc is not None:
                    self.app.cp_df.loc[matched_idx, 'dc_amount'] = resolved_dc
                if 'last_updated' in self.app.cp_df.columns:
                    self.app.cp_df.loc[matched_idx, 'last_updated'] = now_str
                self.app.update_log(
                    f"💾 [Auto Override] อัปเดตค่าที่คำนวณได้ลงใน Memory: SKU={sku_key}, ราคา={expected_price}, "
                    f"OC={resolved_oc if resolved_oc is not None else '-'}, DC={resolved_dc if resolved_dc is not None else '-'}"
                )

        # 2. บันทึกลงไฟล์ Excel (cp_data.xlsx)
        excel_path = getattr(self.app, 'cp_table_location', '')
        if not excel_path or not os.path.exists(excel_path):
            base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
            for cand in [
                os.path.join(base_dir, "tables", "cp_data.xlsx"),
                os.path.join(base_dir, "assets", "tables", "cp_data.xlsx")
            ]:
                if os.path.exists(cand):
                    excel_path = cand
                    break

        if excel_path and os.path.exists(excel_path):
            try:
                if hasattr(self, '_dual_cp_loader') and self._dual_cp_loader and getattr(self.app, 'cp_df', None) is not None:
                    self._dual_cp_loader.sync_to_local_excel(self.app.cp_df)
                else:
                    df_excel = pd.read_excel(excel_path)
                    s_mask = df_excel['sku'].astype(str).str.strip().str.upper() == sku_clean
                    p_mask = (pd.to_numeric(df_excel['sale_price'], errors='coerce') - float(expected_price)).abs() <= 0.05
                    for idx in df_excel[s_mask & p_mask].index:
                        r_cp = str(df_excel.loc[idx, 'cp_name'] or '').strip()
                        r_oc = str(df_excel.loc[idx, 'oc_amount'] or '').strip().lower()
                        r_dc = str(df_excel.loc[idx, 'dc_amount'] or '').strip().lower()
                        cp_match = (canonical_cp_pattern(r_cp) == canonical_cp_pattern(cp_name)) or (not r_cp and not cp_name)
                        auto_match = (resolved_oc is not None and r_oc == "auto") or (resolved_dc is not None and r_dc == "auto")
                        if cp_match and auto_match:
                            if resolved_oc is not None:
                                df_excel.loc[idx, 'oc_amount'] = resolved_oc
                            if resolved_dc is not None:
                                df_excel.loc[idx, 'dc_amount'] = resolved_dc
                            if 'last_updated' in df_excel.columns:
                                df_excel.loc[idx, 'last_updated'] = now_str
                            break
                    _write_first_sheet_keep_others(excel_path, df_excel)
                    format_cp_excel(excel_path)

                if os.path.exists(excel_path):
                    self.app._cp_last_mtime = os.path.getmtime(excel_path)
                self.app.update_log(f"💾 [Auto Override] เซฟทับค่า 'auto' ลงไฟล์ {os.path.basename(excel_path)} เรียบร้อย")
            except Exception as ex_save:
                logger.warning(f"[update_auto_adjustment_in_cp_data] Error saving to Excel: {ex_save}")

        # 3. ซิงก์ขึ้น Google Sheet ผ่าน GAS
        try:
            if hasattr(self, '_dual_cp_loader') and self._dual_cp_loader:
                current_mp = ""
                try:
                    if hasattr(self.app, 'marketplace_target') and hasattr(self.app.marketplace_target, 'get'):
                        current_mp = str(self.app.marketplace_target.get() or '').strip().upper()
                except Exception:
                    current_mp = ""

                gas_record = {
                    "sku": sku_key,
                    "marketplace": current_mp,
                    "sale_price": float(expected_price),
                    "cp_name": cp_name,
                    "last_updated": now_str
                }
                if resolved_oc is not None:
                    gas_record["oc_amount"] = resolved_oc
                if resolved_dc is not None:
                    gas_record["dc_amount"] = resolved_dc

                # หากมี start_date / end_date ในแถวเดิม ให้นำติดไปด้วย
                if matched_idx is not None and getattr(self.app, 'cp_df', None) is not None:
                    r_orig = self.app.cp_df.loc[matched_idx]
                    s_d = r_orig.get('usage_start_date') or r_orig.get('suggested_usage_start_date')
                    e_d = r_orig.get('usage_end_date') or r_orig.get('suggested_usage_end_date')
                    if pd.notna(s_d):
                        gas_record["usage_start_date"] = str(s_d)
                    if pd.notna(e_d):
                        gas_record["usage_end_date"] = str(e_d)

                self._dual_cp_loader.push_record_to_gas(gas_record, is_async=True)
                self.app.update_log(f"☁️ [Auto Override] ส่งคำขออัปเดตขึ้น Google Sheet (GAS) เรียบร้อย")
        except Exception as ex_gas:
            logger.warning(f"[update_auto_adjustment_in_cp_data] Error syncing to GAS: {ex_gas}")

    def _raise_ambiguous_cp_guide(self, item: dict, sku_key: str, actual_price: Any, expected_price: Any, purchased_date: str, candidate_list: list, suggested_cp_info: Optional[dict] = None) -> None:
        """แจ้งเตือนและจัดรูปแบบข้อความขอวิธีปรับราคาเมื่อพบคูปองที่ตรงเงื่อนไขซ้ำซ้อนกันมากกว่า 1 ชุด"""
        marketplace = self.app.marketplace_target.get()
        purchase_time = self.app.cus_purchase_time.get()
        product_name = str(item.get('ชื่อสินค้า', '')).strip()
        if product_name.lower() == 'nan':
            product_name = ''

        try:
            actual_formatted = f"{float(actual_price):,.2f}"
        except Exception:
            actual_formatted = str(actual_price)
        try:
            expected_formatted = f"{float(expected_price):,.2f}"
        except Exception:
            expected_formatted = str(expected_price)

        cand_lines = []
        for idx, c in enumerate(candidate_list, start=1):
            cp = c.get('cp_name') or '-'
            oc = c.get('oc_amount') or '-'
            dc = c.get('dc_amount') or '-'
            src = " (พบคูปองใหม่บน SMCO)" if c.get("source") == "SMCO" else " (จากตาราง CP Data)"
            rem = f" [Remark: {c.get('remark')}]" if c.get('remark') else ""
            cand_lines.append(f"  {idx}) CP: {cp} | OC: {oc} | DC: {dc}{src}{rem}")

        cand_str = "\n".join(cand_lines)

        sugg_str = ""
        if suggested_cp_info:
            s_code = suggested_cp_info.get("suggested_code", "")
            s_disc = suggested_cp_info.get("discount", 0.0)
            sugg_str = (
                f"\n💡 [ระบบคำนวณแนะนำ] พบคูปองบน SMCO ที่ลดแล้วได้ราคา {expected_formatted} บาท พอดีเป๊ะ:\n"
                f"   • แนะนำ: '{s_code}' (ส่วนลด {s_disc:,.2f} บาท)\n"
                f"   • บันทึกใส่คอลัมน์ 'suggested_cp' ใน cp_data.xlsx เรียบร้อยแล้ว (เปิดตรวจสอบและคัดลอกได้)\n"
            )

        # ดึงมูลค่า Seller Voucher ของ SKU นี้ (ถ้ามี)
        seller_voucher_val = 0.0
        try:
            if hasattr(self.app, 'financials') and self.app.financials:
                aggr = getattr(self.app.financials, 'aggregated_items', {})
                if sku_key in aggr:
                    seller_voucher_val = float(aggr[sku_key].get("total_seller_voucher", 0.0) or 0.0)
                if seller_voucher_val <= 0.0:
                    seller_voucher_val = float(getattr(self.app.financials, 'seller_voucher', 0.0) or 0.0)
            elif hasattr(self, 'seller_voucher'):
                seller_voucher_val = float(self.seller_voucher or 0.0)
        except Exception:
            seller_voucher_val = 0.0

        sv_suffix = f" (seller voucher {seller_voucher_val:,.2f} บาท)" if seller_voucher_val > 0 else ""

        pattern_msg = (
            f"\n{marketplace} เวลาสั่งซื้อ {purchase_time}\n"
            f"{sku_key} {product_name}\n"
            f"ยิงขายขึ้น {actual_formatted} บาท\n"
            f"ลูกค้าซื้อราคา {expected_formatted} บาท{sv_suffix}\n"
            f"ขอวิธีปรับราคาครับ (พบคูปอง/ส่วนลดที่เข้าเงื่อนไข {len(candidate_list)} ชุดบน SMCO):\n"
            f"{cand_str}"
            f"{sugg_str}"
        )
        self.app.update_log(pattern_msg)
        error_msg = f"Order skipped, multiple ambiguous CP/DC options found for SKU: {sku_key} (วันที่: {purchased_date}, ราคาที่ต้องออกบิล: {expected_price})\n{pattern_msg}"
        self.app.update_log(f"❌ {error_msg}")
        logger.warning(f"Order: {self.bot.cus_order}: {error_msg}")
        raise ValueError(error_msg)

    def _raise_missing_cp_guide(self, item: dict, sku_key: str, actual_price: Any, expected_price: Any, purchased_date: str, has_entry: bool, cp_candidates: list = None, suggested_cp_info: Optional[dict] = None) -> None:
        """แจ้งเตือนและจัดรูปแบบข้อความขอวิธีปรับราคาเมื่อไม่พบคูปอง"""
        marketplace = self.app.marketplace_target.get()
        purchase_time = self.app.cus_purchase_time.get()
        product_name = str(item.get('ชื่อสินค้า', '')).strip()
        if product_name.lower() == 'nan':
            product_name = ''

        try:
            actual_formatted = f"{float(actual_price):,.2f}"
        except Exception:
            actual_formatted = str(actual_price)
        try:
            expected_formatted = f"{float(expected_price):,.2f}"
        except Exception:
            expected_formatted = str(expected_price)

        # ดึงมูลค่า Seller Voucher ของ SKU นี้ (ถ้ามี)
        seller_voucher_val = 0.0
        try:
            if hasattr(self.app, 'financials') and self.app.financials:
                aggr = getattr(self.app.financials, 'aggregated_items', {})
                if sku_key in aggr:
                    seller_voucher_val = float(aggr[sku_key].get("total_seller_voucher", 0.0) or 0.0)
                if seller_voucher_val <= 0.0:
                    seller_voucher_val = float(getattr(self.app.financials, 'seller_voucher', 0.0) or 0.0)
            elif hasattr(self, 'seller_voucher'):
                seller_voucher_val = float(self.seller_voucher or 0.0)
        except Exception:
            seller_voucher_val = 0.0

        sv_suffix = f" (seller voucher {seller_voucher_val:,.2f} บาท)" if seller_voucher_val > 0 else ""

        excel_cp_names = [str(c.get('cp_name', '')).strip() for c in (cp_candidates or []) if str(c.get('cp_name', '')).strip()]
        smco_scanned = getattr(self, 'last_scanned_smco_coupons', [])

        if has_entry:
            if excel_cp_names:
                excel_str = ", ".join(excel_cp_names)
                smco_str = ", ".join(smco_scanned) if smco_scanned else "ไม่พบปุ่ม CP หรือไม่มีคูปองบนหน้า SMCO"
                extra_note = f"\n(มี SKU ใน CP_data แล้ว แต่ CP ใน Excel กับหน้า SMCO ไม่ตรงกัน:\n  • ใน cp_data.xlsx ระบุ: {excel_str}\n  • บนหน้า SMCO มี: {smco_str})"
            else:
                extra_note = "\n(มี SKU ใน cp_data.xlsx แล้ว แต่ยังไม่ได้ระบุรหัส CP หรือ Overcharge)"
        else:
            extra_note = ""

        sugg_str = ""
        if suggested_cp_info:
            s_code = suggested_cp_info.get("suggested_code", "")
            s_disc = suggested_cp_info.get("discount", 0.0)
            pre_codes = suggested_cp_info.get("preselected_codes", [])
            new_code = suggested_cp_info.get("new_code", "")
            if pre_codes and new_code:
                pre_str = " ".join(pre_codes)
                sugg_str = (
                    f"\n💡 [ระบบคำนวณแนะนำ] พบคูปองบน SMCO ที่ลดแล้วได้ราคา {expected_formatted} บาท พอดีเป๊ะ:\n"
                    f"   • คูปองเริ่มต้นที่ติดมากับสินค้า: '{pre_str}'\n"
                    f"   • คูปองที่ต้องเลือกเพิ่ม: '{new_code}'\n"
                    f"   • รหัสรวมที่แนะนำ: '{s_code}' (ส่วนลด {s_disc:,.2f} บาท)\n"
                    f"   • บันทึกใส่คอลัมน์ 'suggested_cp' ใน cp_data.xlsx เรียบร้อยแล้ว (เปิดตรวจสอบและคัดลอกได้)\n"
                )
            else:
                sugg_str = (
                    f"\n💡 [ระบบคำนวณแนะนำ] พบคูปองบน SMCO ที่ลดแล้วได้ราคา {expected_formatted} บาท พอดีเป๊ะ:\n"
                    f"   • แนะนำ: '{s_code}' (ส่วนลด {s_disc:,.2f} บาท)\n"
                    f"   • บันทึกใส่คอลัมน์ 'suggested_cp' ใน cp_data.xlsx เรียบร้อยแล้ว (เปิดตรวจสอบและคัดลอกได้)\n"
                )

        pattern_msg = (
            f"\n{marketplace} เวลาสั่งซื้อ {purchase_time}\n"
            f"{sku_key} {product_name}\n"
            f"ยิงขายขึ้น {actual_formatted} บาท\n"
            f"ลูกค้าซื้อราคา {expected_formatted} บาท{sv_suffix}\n"
            f"ขอวิธีปรับราคาครับ"
            f"{extra_note}"
            f"{sugg_str}"
        )
        self.app.update_log(pattern_msg)
        error_msg = f"Order skipped, CP/DC not set for SKU: {sku_key} (วันที่: {purchased_date}, ราคาที่ต้องออกบิล: {expected_price})\n{pattern_msg}"
        self.app.update_log(f"❌ {error_msg}")
        raise ValueError(error_msg)

    # ══════════════════════════════════════════════════════════════════════════
    # FULL RECONCILIATION & VERIFICATION PIPELINE
    # ══════════════════════════════════════════════════════════════════════════
    def reconcile_and_verify(self) -> None:
        """
        ดำเนินการยิงสินค้าลง POS, ตรวจสอบรอบที่ 1, ปรับราคา mismatch, และตรวจสอบรอบที่ 2
        """
        try:
            if hasattr(self, '_applied_adjustments') and self._applied_adjustments is not None:
                self._applied_adjustments.clear()
            if hasattr(self, '_applied_amounts') and self._applied_amounts is not None:
                self._applied_amounts.clear()
            self.last_scanned_smco_coupons = []
            self.last_scanned_smco_coupon_details = []
            self.last_preselected_smco_coupons = []
            if hasattr(self, 'app') and self.app:
                self.app.last_pricing_status = ""
                self.app.last_pricing_detail = ""
            # ──────────────────────────────────────────────────────────────────
            # GUARD: ตรวจสอบคำสั่งซื้อที่มี Seller Voucher (> 0)
            # เงื่อนไขการบล็อกในโหมด Auto Invoice:
            # 1. มี SKU ใดก็ตามที่มียอดสั่ง (Qty) > 1 ชิ้น
            # 2. มีหลาย SKU (> 1 SKU) ในคำสั่งซื้อเดียวกัน
            # ──────────────────────────────────────────────────────────────────
            is_auto_inv = False
            try:
                if hasattr(self.app, 'is_auto_invoice_mode') and hasattr(self.app.is_auto_invoice_mode, 'get'):
                    v = self.app.is_auto_invoice_mode.get()
                    is_auto_inv = bool(v) if isinstance(v, (bool, int)) else False
                elif hasattr(self, 'main_app') and hasattr(self.main_app, 'is_auto_invoice_mode') and hasattr(self.main_app.is_auto_invoice_mode, 'get'):
                    v = self.main_app.is_auto_invoice_mode.get()
                    is_auto_inv = bool(v) if isinstance(v, (bool, int)) else False
            except Exception:
                is_auto_inv = False

            seller_voucher = 0.0
            try:
                if hasattr(self.app, 'financials') and hasattr(self.app.financials, 'seller_voucher'):
                    sv = self.app.financials.seller_voucher
                    if isinstance(sv, (int, float)) and not isinstance(sv, bool):
                        seller_voucher = float(sv)
                    elif isinstance(sv, str) and sv.strip() and sv.strip().replace('.', '', 1).isdigit():
                        seller_voucher = float(sv.strip())

                if seller_voucher == 0.0 and hasattr(self.app, 'cus_seller_voucher') and hasattr(self.app.cus_seller_voucher, 'get'):
                    sv = self.app.cus_seller_voucher.get()
                    if isinstance(sv, (int, float)) and not isinstance(sv, bool):
                        seller_voucher = float(sv)
                    elif isinstance(sv, str) and sv.strip() and sv.strip().replace('.', '', 1).isdigit():
                        seller_voucher = float(sv.strip())
            except Exception:
                seller_voucher = 0.0

            if is_auto_inv and seller_voucher > 0:
                sku_qtys: Dict[str, int] = {}
                current_order_str = str(getattr(self.app, 'order', '') or getattr(self.bot, 'cus_order', '')).strip()

                if (hasattr(self.app, 'data_frame') and self.app.data_frame is not None and not self.app.data_frame.empty
                        and 'หมายเลขคำสั่งซื้อ' in self.app.data_frame.columns
                        and 'เลขอ้างอิง SKU (SKU Reference No.)' in self.app.data_frame.columns):
                    match_df = self.app.data_frame[self.app.data_frame['หมายเลขคำสั่งซื้อ'].astype(str).str.strip() == current_order_str]
                    if not match_df.empty:
                        for _, row in match_df.iterrows():
                            sk = str(row.get('เลขอ้างอิง SKU (SKU Reference No.)', '')).strip()
                            if not sk or sk.upper().startswith('SV0-'):
                                continue
                            q_val = row.get('จำนวน', 1)
                            try:
                                q_int = int(float(str(q_val).replace(',', '')))
                            except Exception:
                                q_int = 1
                            sku_qtys[sk] = sku_qtys.get(sk, 0) + q_int

                if not sku_qtys and hasattr(self.app, 'items') and self.app.items:
                    for it in self.app.items:
                        sk = str(it.get('เลขอ้างอิง SKU (SKU Reference No.)', '')).strip()
                        if not sk or sk.upper().startswith('SV0-'):
                            continue
                        q_val = it.get('จำนวน', 1)
                        try:
                            q_int = int(float(str(q_val).replace(',', '')))
                        except Exception:
                            q_int = 1
                        sku_qtys[sk] = sku_qtys.get(sk, 0) + q_int

                for sk, q_total in sku_qtys.items():
                    if q_total > 1:
                        err_msg = (
                            f"ไม่สามารถ auto_inv ได้ เนื่องจากเป็น order seller voucher ที่มีจำนวนมากกว่า 1 ต่อ SKU "
                            f"({sk}: จำนวน {q_total} ชิ้น, seller voucher: {seller_voucher:,.2f} บาท)"
                        )
                        self.app.update_log(f"❌ {err_msg}")
                        if hasattr(self.app, 'last_pricing_status'):
                            self.app.last_pricing_status = f"FAILED (Seller Voucher SKU {sk} qty > 1)"
                        logger.warning(f"Order {current_order_str}: {err_msg}")
                        raise ValueError(err_msg)

                if len(sku_qtys) > 1:
                    err_msg = (
                        f"ไม่สามารถ auto_inv ได้ เนื่องจากเป็น order seller voucher ที่มีหลาย SKU "
                        f"({len(sku_qtys)} รายการ, seller voucher: {seller_voucher:,.2f} บาท)"
                    )
                    self.app.update_log(f"⚠️ {err_msg}")
                    if hasattr(self.app, 'last_pricing_status'):
                        self.app.last_pricing_status = "FAILED (Seller Voucher Multi-SKU)"
                    logger.warning(f"Order {current_order_str}: {err_msg}")
                    raise ValueError(err_msg)

            self.bot.ProductManager.auto_add_all_items()
            self.bot.current_checkpoint = "กรอกสินค้าลง POS สำเร็จ"

            # รอบที่ 1: ตรวจสอบราคาและจำนวน
            verification_result = self.bot.ProductManager.verify_all()
            print("verification_result (Round 1): ", verification_result)
            self.bot.current_checkpoint = "ตรวจสอบราคาและจำนวนสำเร็จ"

            if isinstance(verification_result.get("price"), dict):
                self.last_expected_prices = {
                    str(k).strip().upper(): v.get("expected")
                    for k, v in verification_result.get("price", {}).items()
                    if isinstance(v.get("expected"), (int, float))
                }

            # เช็คจำนวนสินค้า (ขาด SN, ยิงไม่ติด, หรือมีสินค้าตกค้าง) -> fail order ทันที
            qty_shortage_lines = []
            for sku, info in verification_result.get("qty", {}).items():
                if not info.get("ok", True):
                    exp = info.get('expected')
                    act = info.get('actual')
                    if exp == 0:
                        qty_shortage_lines.append(
                            f"  • {sku}: ตรวจพบสินค้าแปลกปลอม/ตกค้างบน POS (ในคำสั่งซื้อนี้ไม่มีสินค้านี้ แต่พบบน POS {act} ชิ้น)"
                        )
                    elif exp == "FOUND_IN_MARKETPLACE":
                        qty_shortage_lines.append(
                            f"  • {sku}: ไม่พบคำสั่งซื้อนี้ในไฟล์นำเข้า Marketplace (Fatal Mismatch)"
                        )
                    elif act == "NOT_FOUND":
                        qty_shortage_lines.append(
                            f"  • {sku}: ไม่พบสินค้านี้บน POS (ลูกค้าสั่ง {exp} ชิ้น)"
                        )
                    else:
                        qty_shortage_lines.append(
                            f"  • {sku}: ลูกค้าสั่ง {exp} แต่ลง POS ได้ {act}"
                        )
            if qty_shortage_lines:
                err_msg = "รายการหรือจำนวนสินค้าบน POS ไม่ตรงกับคำสั่งซื้อ:\n" + "\n".join(qty_shortage_lines)
                self.app.update_log(f"❌ {err_msg}")
                raise ValueError(err_msg)

            # ดำเนินการปรับราคาและใส่คูปอง
            self.process_price_mismatches(verification_result)
            self.bot.current_checkpoint = "ปรับราคา/ใส่คูปองสำเร็จ (จบ process ปรับราคา)"

            # รอบที่ 2: ตรวจสอบซ้ำเฉพาะกรณีที่รอบแรกไม่ผ่าน
            if verification_result.get("all_ok"):
                self.app.update_log("ราคาตรงทั้งหมดตั้งแต่แรก ไม่ต้องตรวจสอบซ้ำ")
                post_verification = verification_result
                self.app.last_pricing_status = "TEST_SUCCESS (ราคาตรงตั้งแต่แรก/All OK)"
            else:
                self.app.update_log("🔍 กำลังตรวจสอบราคาและจำนวนสินค้าอีกครั้งหลังปรับราคา...")
                post_verification = self.bot.ProductManager.verify_all()
                print("post_verification_result (Round 2): ", post_verification)
                if post_verification.get("all_ok"):
                    self.app.last_pricing_status = "TEST_SUCCESS (ปรับราคาและใส่คูปองสำเร็จ/All OK)"
                else:
                    self.app.last_pricing_status = "TEST_FAILED (ตรวจสอบราคาไม่ผ่านหลังปรับ)"

            self.app.last_pricing_detail = self._format_pricing_detail(post_verification)

            if post_verification.get("all_ok"):
                self._log_price_verification_summary(post_verification)
                try:
                    order_id = str(getattr(self.bot, 'cus_order', '') or getattr(self.app, 'cus_order', '')).strip()
                    self.record_pos_cart_summary_to_excel(order_id)
                except Exception as rec_err:
                    logger.warning(f"[reconcile_and_verify] บันทึกสรุปรายการสินค้า/คูปองลง Excel ไม่สำเร็จ: {rec_err}")

                if self.app.is_testing:
                    self.app.update_log("🧪 TEST MODE: กรอกของและตรวจสอบสินค้า/ราคาผ่านแล้ว (All OK). หยุดก่อนกด finish_order()")
                    self.bot.current_checkpoint = "TEST MODE: ตรวจสินค้าผ่าน หยุดก่อน finish_order()"
                else:
                    self.app.update_log("✅ ตรวจสอบราคาสำเร็จและถูกต้อง (All OK). กำลังดำเนินการออกบิล...")
                    self.app.finish_order()
                    self.bot.current_checkpoint = "กรอก Skus ลง POS"

                # ตรวจสอบ Popup แจ้งเตือนขาด Serial
                if self.app.is_accel_mode.get() and self.app.is_auto_invoice_mode.get():
                    self._check_missing_serial_popups()
            else:
                self._handle_post_verification_failures(post_verification, initial_verification=verification_result)

        except Exception as err:
            err_str = str(err).lower()
            if any(k in err_str for k in ["connection refused", "target machine actively refused it", "max retries exceeded", "winerror 10061"]):
                logger.error(f"Connection lost during items verification: {err}")
                self.app.update_log("⚠️ Session lost while adding items. Attempting to reconnect...")
                self.bot.reconnect_driver()
                self.app.update_log("⚠️ Reconnected. Please check the items manually.")
            else:
                logger.error(f"Error occurred while verifying items: {err}")
                raise err

    def _check_missing_serial_popups(self) -> None:
        """ตรวจสอบ Warning Popup และปุ่มสีแดง ng-redalert ในกรณีขาด Serial Number"""
        time.sleep(1.5)
        warning_popups = self.driver.find_elements(
            By.XPATH,
            "//div[contains(@class, 'swal2-icon') and contains(@class, 'swal2-warning') and contains(@class, 'pulse-warning')]"
        )
        has_warning = any(
            "display: block" in (p.get_attribute("style") or "") or "display:block" in (p.get_attribute("style") or "")
            for p in warning_popups
        )

        if has_warning:
            err_msg = "พบป๊อปอัปแจ้งเตือน แต่ไม่พบข้อความผิดพลาด"
            for content in self.driver.find_elements(By.XPATH, "//div[contains(@class, 'swal2-content')]"):
                c_style = content.get_attribute("style") or ""
                if "display: block" in c_style or "display:block" in c_style:
                    err_msg = content.text
                    break

            if any(kw in err_msg.lower() for kw in ["please input serial", "กรุณาใส่ข้อมูลซีเรียล"]):
                pm = getattr(self.bot, "ProductManager", None)
                if pm:
                    qty_res = pm.verify_item_qty()
                    missing_lines = []
                    for sku, info in qty_res.items():
                        expected = int(info.get("expected", 0))
                        actual = info.get("actual", "NOT_FOUND")
                        if actual == "NOT_FOUND":
                            missing_lines.append(f"  • {sku}: ต้องการ {expected} ชิ้น แต่ไม่พบบน POS (ขาด SN)")
                        elif actual != expected:
                            missing_lines.append(f"  • {sku}: ต้องการ {expected} ชิ้น แต่ลงได้ {actual} (ขาด {expected - actual})")
                    if missing_lines:
                        err_msg += "\n\n📋 Item ที่น่าจะขาด SN:\n" + "\n".join(missing_lines)
                    else:
                        red_buttons = self.driver.find_elements(
                            By.XPATH, "//button[contains(@class, 'btn-serial') and contains(@class, 'ng-redalert')]"
                        )
                        sku_elems = self.driver.find_elements(
                            By.XPATH, "//span[(contains(@ng-click, 'productNameChangeChk(x)')) and not(contains(@class, 'ng-hide'))]//u"
                        )
                        red_alert_skus = []
                        for btn in red_buttons:
                            matched_sku = None
                            try:
                                panel = btn.find_element(By.XPATH, "./ancestor::div[contains(@class, 'panel')][1]")
                                sku_panel = panel.find_elements(By.XPATH, ".//span[contains(@ng-click, 'productNameChangeChk(x)')]//u")
                                if sku_panel:
                                    matched_sku = sku_panel[0].text.strip()
                            except Exception:
                                pass
                            if not matched_sku:
                                try:
                                    idx = red_buttons.index(btn)
                                    if idx < len(sku_elems):
                                        matched_sku = sku_elems[idx].text.strip()
                                except Exception:
                                    pass
                            red_alert_skus.append(matched_sku or "<ไม่ทราบ SKU>")

                        if red_alert_skus:
                            err_msg += "\n\n🔴 SKU ที่ยังค้างปุ่ม serial สีแดง:\n" + "\n".join(f"  • {s}" for s in red_alert_skus)

            try:
                swal_ok = self.driver.find_element(
                    By.XPATH, "//button[contains(@class, 'swal2-confirm') and (text()='OK' or text()='ตกลง')]"
                )
                if swal_ok.is_displayed():
                    self.driver.execute_script("arguments[0].click();", swal_ok)
            except Exception:
                pass

            self.app.update_log(f"❌ พบข้อผิดพลาดจากป๊อปอัป: {err_msg}")
            raise ValueError(err_msg)

    def _log_price_verification_summary(self, verification_res: dict) -> None:
        """พิมพ์สรุปรายงานผลการตรวจสอบราคาสินค้าแต่ละ SKU และยอดรวมทั้งหมดลง Log"""
        price_lines = []
        for sku, pinfo in verification_res.get("price", {}).items():
            expected = pinfo.get('expected', 0)
            actual = pinfo.get('actual', 0)
            is_ok = pinfo.get('ok', False)
            status_icon = "✅" if is_ok else "❌"
            
            try:
                exp_str = f"{float(expected):,.2f}"
            except Exception:
                exp_str = str(expected)
            try:
                act_str = f"{float(actual):,.2f}" if actual != "NOT_FOUND" else "ไม่พบสินค้าบน POS"
            except Exception:
                act_str = str(actual)

            price_lines.append(f"  • {sku}: บน POS = {act_str} บาท | ราคาที่ต้องออกบิล = {exp_str} บาท [{status_icon}]")

        total_info = verification_res.get("total", {})
        t_exp = total_info.get("expected", 0)
        t_act = total_info.get("actual", 0)
        t_ok = total_info.get("ok", False)
        t_icon = "✅" if t_ok else "❌"
        try:
            t_exp_str = f"{float(t_exp):,.2f}"
        except Exception:
            t_exp_str = str(t_exp)
        try:
            t_act_str = f"{float(t_act):,.2f}" if t_act != "NOT_FOUND" else "N/A"
        except Exception:
            t_act_str = str(t_act)

        summary_msg = (
            "📊 รายงานผลการตรวจสอบราคาสินค้าบน SMCO POS:\n" +
            "\n".join(price_lines) +
            f"\n  • ยอดรวมตระกร้าทั้งหมด (Grand Total): บน POS = {t_act_str} บาท | เป้าหมาย = {t_exp_str} บาท [{t_icon}]"
        )
        self.app.update_log(summary_msg)

    def _handle_post_verification_failures(self, post_verification: dict, initial_verification: dict = None) -> None:
        """รวบรวม Error และแจ้งเตือนเมื่อการตรวจสอบรอบ 2 ยังไม่ผ่าน โดยจัดรูปแบบราคา mismatch เป็น Pattern ขอวิธีปรับราคา (ราคาก่อนปรับ)"""
        self._log_price_verification_summary(post_verification)
        qty_errors = [
            f"จำนวนไม่พอ: {sku} (expected {info.get('expected')}, actual {info.get('actual')})"
            for sku, info in post_verification.get("qty", {}).items() if not info.get("ok", True)
        ]
        
        mismatch_patterns = []
        marketplace = self.app.marketplace_target.get()
        purchase_time = self.app.cus_purchase_time.get()
        purchased_date = purchase_time

        price_errors = []
        for sku, info in post_verification.get("price", {}).items():
            if not info.get("ok", True):
                price_errors.append(
                    f"SKU Price mismatch: {sku} (expected {info.get('expected')}, actual {info.get('actual')}, diff {info.get('diff')})"
                )
                product_name = ""
                for item in self.app.items:
                    if item.get('เลเลขsku') == sku or item.get('เลขอ้างอิง SKU (SKU Reference No.)') == sku:
                        product_name = str(item.get('ชื่อสินค้า', '')).strip()
                        if product_name.lower() == 'nan':
                            product_name = ''
                        break

                expected_price = info.get('expected', 0)
                # ดึงราคาจริงตั้งต้นก่อนปรับจาก initial_verification (Round 1)
                init_pinfo = (initial_verification or {}).get("price", {}).get(sku, {})
                actual_price = init_pinfo.get('actual', info.get('actual', 0))

                try:
                    actual_formatted = f"{float(actual_price):,.2f}"
                except Exception:
                    actual_formatted = str(actual_price)
                try:
                    expected_formatted = f"{float(expected_price):,.2f}"
                except Exception:
                    expected_formatted = str(expected_price)

                seller_voucher_val = 0.0
                try:
                    if hasattr(self.app, 'financials') and self.app.financials:
                        aggr = getattr(self.app.financials, 'aggregated_items', {})
                        if sku in aggr:
                            seller_voucher_val = float(aggr[sku].get("total_seller_voucher", 0.0) or 0.0)
                        if seller_voucher_val <= 0.0:
                            seller_voucher_val = float(getattr(self.app.financials, 'seller_voucher', 0.0) or 0.0)
                    elif hasattr(self, 'seller_voucher'):
                        seller_voucher_val = float(self.seller_voucher or 0.0)
                except Exception:
                    seller_voucher_val = 0.0

                sv_suffix = f" (seller voucher {seller_voucher_val:,.2f} บาท)" if seller_voucher_val > 0 else ""

                pattern_msg = (
                    f"\n{marketplace} เวลาสั่งซื้อ {purchase_time}\n"
                    f"{sku} {product_name}\n"
                    f"ยิงขายขึ้น {actual_formatted} บาท\n"
                    f"ลูกค้าซื้อราคา {expected_formatted} บาท{sv_suffix}\n"
                    f"ขอวิธีปรับราคาครับ"
                )
                self.app.update_log(pattern_msg)
                mismatch_patterns.append(pattern_msg)

        total_res = post_verification.get("total", {})
        total_errors = (
            [f"Total Price mismatch (expected {total_res.get('expected')}, actual {total_res.get('actual')})"]
            if not total_res.get("ok", True) else []
        )

        if mismatch_patterns:
            error_msg = f"Order skipped, ราคาหลังปรับไม่ตรงตามเป้าหมายสำหรับ SKU:\n" + "\n".join(mismatch_patterns)
        else:
            all_errors = qty_errors + price_errors + total_errors
            error_msg = f"ราคา/จำนวนไม่ตรงหลังปรับราคา: " + " | ".join(all_errors)

        self.app.update_log(f"❌ {error_msg}")
        raise ValueError(error_msg)

    def _format_pricing_detail(self, verification_res: dict) -> str:
        """สร้างข้อความสรุปผลการปรับราคาแต่ละ SKU และผลลัพธ์ว่าตรงหรือไม่ตรง"""
        parts = []
        for sku, pinfo in verification_res.get("price", {}).items():
            expected = pinfo.get('expected', 0)
            actual = pinfo.get('actual', 0)
            is_ok = pinfo.get('ok', False)
            match_str = "ตรง ✅" if is_ok else f"ต่าง {pinfo.get('diff', 0):+,.2f} ❌"
            try:
                act_str = f"{float(actual):,.2f}" if actual != "NOT_FOUND" else "NOT_FOUND"
            except Exception:
                act_str = str(actual)
            try:
                exp_str = f"{float(expected):,.2f}"
            except Exception:
                exp_str = str(expected)
            parts.append(f"{sku}: POS={act_str}/เป้า={exp_str} [{match_str}]")

        total_info = verification_res.get("total", {})
        t_exp = total_info.get("expected", 0)
        t_act = total_info.get("actual", 0)
        t_ok = total_info.get("ok", False)
        t_match_str = "ตรง ✅" if t_ok else f"ต่าง {total_info.get('diff', 0):+,.2f} ❌"
        try:
            t_act_str = f"{float(t_act):,.2f}" if t_act != "NOT_FOUND" else "N/A"
        except Exception:
            t_act_str = str(t_act)
        try:
            t_exp_str = f"{float(t_exp):,.2f}"
        except Exception:
            t_exp_str = str(t_exp)

        parts.append(f"Total: POS={t_act_str}/เป้า={t_exp_str} [{t_match_str}]")
        return " | ".join(parts)

