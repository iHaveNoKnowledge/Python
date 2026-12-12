"""
สร้างชื่อลูกค้าสำหรับออกใบกำกับภาษี แยกตาม marketplace

- SHOPEE (template กลาง): ใช้ 'ชื่อ' ผ่าน translate; ถ้าพังให้ต่อ
  'ชื่อผู้ใช้ (ผู้ซื้อ)' + ชื่อผู้รับที่ mask + เบอร์ (พฤติกรรมเดิมทุกประการ)
- LAZADA: ใช้เฉพาะ 'ชื่อ' (ไทย/สากล) ไม่แปลภาษา และไม่ fallback ไป 'ชื่อผู้ใช้ (ผู้ซื้อ)'
  เพราะโปรเจกต์มี NLP แยกชื่อไทยเพื่อเลือกลูกค้าใน SMCO ได้แม่นขึ้นแล้ว

หมายเหตุ: โมดูลนี้ไม่ import Tk หรือ pandas เพื่อให้ทดสอบได้ตรงๆ
"""

import re

_ZERO_WIDTH = '​'


def _normalize(text: str) -> str:
    """ตัดช่องว่างหัวท้าย, ลบ zero-width space, ยุบช่องว่างซ้ำให้เหลือ 1"""
    return re.sub(r'\s{2,}', " ", text.strip().replace(_ZERO_WIDTH, ''))


def _shopee_name(data, masked_name, masked_tel, translate_fn) -> str:
    try:
        return translate_fn(_normalize(data['ชื่อ']))
    except Exception:
        return re.sub(
            r"[\(\)]", "",
            data['ชื่อผู้ใช้ (ผู้ซื้อ)'] + " " + masked_name + " " + masked_tel)


def _lazada_name(data) -> str:
    value = data.get('ชื่อ')
    if not isinstance(value, str):
        return ""
    return _normalize(value)


def build_customer_name(marketplace: str, data, masked_name: str,
                        masked_tel: str, translate_fn) -> str:
    """คืนชื่อลูกค้าที่จะใช้ออกใบกำกับ

    marketplace: 'SHOPEE' หรือ 'LAZADA' (ค่าอื่นใช้เส้นทาง SHOPEE)
    data: dict ของแถวออเดอร์ (nondistortedData)
    translate_fn: ฟังก์ชันแปลชื่อ ใช้เฉพาะ SHOPEE
    """
    if marketplace == 'LAZADA':
        return _lazada_name(data)
    return _shopee_name(data, masked_name, masked_tel, translate_fn)


def skip_translation_for(marketplace: str) -> bool:
    """LAZADA ไม่ต้องผ่านการแปลภาษาทั้งในขั้นสร้างชื่อและขั้นทำความสะอาดชื่อ"""
    return marketplace == 'LAZADA'


# ---------------------------------------------------------------------------
# การเลือกลูกค้าใน dropdown ของ SMCO (เส้นทางใบกำกับ HQ / ไม่แยกสาขา)
# ---------------------------------------------------------------------------
# รหัสลูกค้าต้องอยู่หน้าสุดและมีตัวเลขอย่างน้อยหนึ่งตัว ขีดในชื่อ (เช่น ดับเบิ้ลยู-เวลเนส) จึงไม่ถูกตัด
_CODE_SPLIT_RE = re.compile(r'^\s*\W*[A-Za-z][A-Za-z0-9]*\d[A-Za-z0-9]*-(.*)')
_PREFIX_RE = re.compile(r'^(บริษัท|บจก\.?|หจก\.?|หสม\.?|บมจ\.?|ห้างหุ้นส่วนจำกัด|ห้างหุ้นส่วนสามัญ|บจ\.?|บ\.)\s*')
_BRANCH_MARK_RE = re.compile(r'สาขา\s*(ที่)?\s*\d')
_TRAIL_BRANCH_RE = re.compile(r'(\s*\([^()]*\))?\s*(สาขา\s*(ที่)?\s*\d+)?\s*$')
_SUFFIX_RE = re.compile(r'จำกัด(\s*มหาชน)?\s*$')
_HQ_WORDS = ('สำนักงานใหญ่', 'สํานักงานใหญ่')


def _body(text: str) -> str:
    """ตัดรหัสลูกค้า (ก่อน '-') ออก คืนชื่อส่วนที่เหลือ"""
    m = _CODE_SPLIT_RE.search(text or '')
    return (m.group(1) if m else (text or '')).strip()


def customer_core_key(text: str) -> str:
    """ชื่อหลักของลูกค้า: ตัดรหัส คำนำหน้า วงเล็บ/สาขา และคำว่า จำกัด ออก แล้วตัดช่องว่างทั้งหมด

    ลำดับสำคัญ: ต้องลอกวงเล็บท้ายชื่อ "ทุกชั้น" ก่อน (สาขา / สำนักงานใหญ่ / มหาชน)
    แล้วจึงตัดคำลงท้ายนิติบุคคล (จำกัด / จำกัด มหาชน) ไม่ใช่สลับกัน
    ถ้าตัด จำกัด ก่อน ชื่อ บมจ. จะได้คีย์ไม่ตรงกัน เช่น
      'บริษัท ปูนซิเมนต์ไทย จำกัด (มหาชน) (สำนักงานใหญ่)' -> 'ปูนซิเมนต์ไทยจำกัด'
      'บริษัท ปูนซิเมนต์ไทย จำกัด (มหาชน)'                 -> 'ปูนซิเมนต์ไทย'
    ซึ่งทำให้ is_hq_customer_match จับคู่ไม่ติดและบอทไป Add ลูกค้าใหม่ซ้ำ
    """
    name = _PREFIX_RE.sub('', _body(text)).strip()
    # * ลอกวงเล็บ/เลขสาขาท้ายชื่อซ้ำจนไม่เหลือ (รองรับ '... จำกัด (มหาชน) (สำนักงานใหญ่)')
    while True:
        stripped = _TRAIL_BRANCH_RE.sub('', name).strip()
        if stripped == name:
            break
        name = stripped
    name = _SUFFIX_RE.sub('', name).strip()
    name = _TRAIL_BRANCH_RE.sub('', name)
    return re.sub(r'\s+', '', name).replace('(', '').replace(')', '')


def is_hq_candidate(text: str) -> bool:
    """รายการนี้เป็นสำนักงานใหญ่หรือไม่: ไม่มีเลขสาขา และถ้ามีวงเล็บกำกับ วงเล็บต้องเป็นสำนักงานใหญ่"""
    body = _body(text)
    if _BRANCH_MARK_RE.search(body):
        return False
    labels = re.findall(r'\(([^()]*)\)', body)
    if not labels:
        return True
    label = re.sub(r'\s+', '', labels[-1])
    return any(word in label for word in _HQ_WORDS)


def is_hq_customer_match(candidate: str, desire: str) -> bool:
    """ชื่อหลักตรงกันเป๊ะ และรายการเป็นสำนักงานใหญ่ (ไม่ใช่โรงแรม/สาขาที่ชื่อคล้ายกัน)"""
    key = customer_core_key(desire)
    return bool(key) and key == customer_core_key(candidate) and is_hq_candidate(candidate)


# ---------------------------------------------------------------------------
# ตรวจข้อมูลลูกค้าหลังเลือกใน SMCO (ยังไม่เขียนข้อมูล แค่คำนวณว่าต้องแก้อะไร)
# ---------------------------------------------------------------------------
_BRANCH_PAREN_RE = re.compile(r'\(([^()]*)\)')
_HQ_BRANCH_CODE = '00000'
_BRANCH_LABEL_WORDS = ('สำนักงานใหญ่', 'สํานักงานใหญ่', 'สาขา')


def _is_blank_code(value) -> bool:
    if value is None:
        return True
    text = str(value).strip()
    return not text or text.lower() in ('nan', 'none')


def expected_branch_code(branch_type: str, effective_branch, shopee_branch_code=None) -> str:
    """รหัสสาขาที่ควรเป็นใน SMCO

    - สาขาย่อยที่คอลัมน์ รหัสประจำสาขา ว่าง = ลูกค้าบุคคล (Personal) -> '' (ไม่ตรวจ/ไม่เขียน branchCode)
    - สำนักงานใหญ่ -> 00000
    - ค่า effective_branch เป็นเลข 5 หลัก -> เลขนั้น
    - อื่นๆ -> '' (ไม่ตรวจ)
    effective_branch มาจาก tax_branch_num (อาจมาจากหมายเหตุลูกค้าที่กรอกล่าสุด)
    """
    if branch_type == 'สาขาย่อย' and _is_blank_code(shopee_branch_code):
        return ''
    if branch_type == 'สำนักงานใหญ่' or effective_branch in ('สำนักงานใหญ่', 'สํานักงานใหญ่'):
        return _HQ_BRANCH_CODE
    if _is_blank_code(effective_branch):
        return ''
    text = str(effective_branch).strip()
    if text.isdigit():
        return text.zfill(5)
    return ''


def fix_branch_label_spacing(name: str) -> str:
    """ลบช่องว่างทั้งหมดในวงเล็บที่เป็นชื่อสาขา เช่น '( สำนักงาน ใหญ่)' -> '(สำนักงานใหญ่)'
    วงเล็บอื่น (เช่นชื่อโรงแรม) ไม่แตะ"""
    def _fix(m):
        inner = m.group(1)
        if any(w in inner for w in _BRANCH_LABEL_WORDS) or re.search(r'สาขา|ใหญ่', inner):
            return '(' + re.sub(r'\s+', '', inner) + ')'
        return m.group(0)
    return _BRANCH_PAREN_RE.sub(_fix, name or '')


def branch_label_has_inner_space(name: str) -> bool:
    """วงเล็บสาขาในชื่อมีช่องว่างแทรกอยู่หรือไม่"""
    return fix_branch_label_spacing(name) != (name or '')


def fix_branch_number_in_name(name: str, expected_branch: str) -> str:
    """เปลี่ยนเลขสาขาในวงเล็บที่มีคำว่า สาขา ให้ตรงกับรหัสสาขาจาก Shopee

    ใช้เฉพาะสาขาย่อยที่มีรหัส 5 หลักและไม่ใช่ 00000 เช่น '(สาขา00001)' + '00006' -> '(สาขา00006)'
    ไม่แตะชื่อสำนักงานใหญ่ และไม่แตะวงเล็บที่ไม่มีคำว่า สาขา (เช่นชื่อโรงแรม)
    """
    if not expected_branch or expected_branch == _HQ_BRANCH_CODE or not re.fullmatch(r'\d{5}', expected_branch):
        return name or ''

    def _fix(m):
        inner = m.group(1)
        if 'สาขา' not in inner:
            return m.group(0)
        new_inner = re.sub(r'(สาขา(?:ที่)?)\s*\d+', lambda k: k.group(1) + expected_branch, inner)
        return '(' + new_inner + ')'
    return _BRANCH_PAREN_RE.sub(_fix, name or '')


def plan_customer_record_fix(name_th: str, name_en: str, branch_code: str, expected_branch: str) -> dict:
    """คำนวณค่าที่ต้องแก้ในหน้าข้อมูลลูกค้า (ไม่เขียนอะไร)

    กฎ: ชื่อ TH แก้วงเล็บสาขาให้ไม่มีช่องว่าง, ชื่อ EN ต้องเท่ากับ TH เสมอ,
    branchCode ต้องเท่ากับรหัสที่คาดไว้ (ถ้ามีค่าที่คาดไว้)
    คืน dict เฉพาะคีย์ที่ต้องเปลี่ยน ถ้าไม่ต้องแก้คืน {}
    """
    changes = {}
    new_th = fix_branch_number_in_name(fix_branch_label_spacing(name_th or ''), expected_branch)
    if new_th != (name_th or ''):
        changes['name_th'] = new_th
    if (name_en or '') != new_th:
        changes['name_en'] = new_th
    if expected_branch and (branch_code or '').strip() != expected_branch:
        changes['branch_code'] = expected_branch
    return changes


def selected_label_is_ok(label: str, desired_name: str, branch_type: str,
                         effective_branch, shopee_branch_code=None) -> bool:
    """label ที่ dropdown ลูกค้าแสดงหลังเลือก (เช่น 'C2606251124-บริษัท ... (สำนักงานใหญ่)')
    คืน True เมื่อชื่อหลักตรงและวงเล็บสาขาตรงกับออเดอร์ ถึงจะข้ามการเปิดหน้าลูกค้าได้
    branchCode ไม่ได้ถูกตรวจในเส้นทางนี้ (ตามการตัดสินใจของผู้ใช้)"""
    text = re.sub(r'^\s*\W*[A-Za-z][A-Za-z0-9]*-', '', str(label or '')).strip()
    if not text or customer_core_key(text) != customer_core_key(desired_name or ''):
        return False
    expected = expected_branch_code(branch_type, effective_branch, shopee_branch_code)
    if expected == '':
        return '(' not in text
    if expected == '00000':
        return is_hq_candidate(text)
    return f"สาขา{expected}" in text


def customer_code_from_label(label: str):
    """รหัสลูกค้าจาก textContent ของ select2 ลูกค้า
    ข้อความเริ่มด้วยเครื่องหมายลบ '×' (select2-selection__clear) ถ้าเลือกแล้ว เช่น '×C2606251124-บริษัท ...'
    คืน None ถ้าอ่านรหัสไม่ได้"""
    m = re.search(r'^\s*\W*([A-Za-z][A-Za-z0-9]*)-', str(label or ''))
    return m.group(1) if m else None

