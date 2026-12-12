"""แยก ตำบล/อำเภอ/จังหวัด ออกจากที่อยู่ก้อนเดียว ที่ Lazada ไม่ได้แยกช่องมาให้

ปัญหาที่แก้: export ของ Lazada บางออเดอร์ส่ง billingAddr3 (จังหวัด) และ billingAddr4
(อำเภอ) มาเป็นค่าว่าง เหลือแต่ที่อยู่ก้อนเดียวกับรหัสไปรษณีย์ ทำให้บอทกรองตารางตำบล
ด้วยอำเภอที่ว่างแล้วไม่เหลือตัวเลือก และต้องไปเดาตำบลจาก Google

โมดูลนี้เทียบที่อยู่กับตาราง Addresscleaner_TambonData (มีชื่อทั้งไทยและอังกฤษ)
โดยกรองด้วยรหัสไปรษณีย์ก่อน แล้วคืนชื่อไทยทั้งสามระดับ พร้อม street
(ที่อยู่ส่วนที่เหลือหลังตัดชื่อตำบล/อำเภอ/จังหวัด/รหัสไปรษณีย์ออก)

หมายเหตุ:
- ไม่ import Tk / Selenium และไม่เรียก network เพื่อให้ทดสอบได้ตรงๆ ไม่ต้องมี GUI
- ตารางส่งเข้ามาจากข้างนอก (DataFrame หรือ list ของ dict) และอ่านอย่างเดียว
- กำกวมหรือไม่พบ คืน None เพื่อให้ผู้เรียกคงพฤติกรรมเดิม (Google + popup เตือน)
"""

import re

from functions.lazada_data import normalize_postcode

# * ชื่อคอลัมน์ในตาราง Addresscleaner_TambonData.xlsx
COL_TAMBON_TH = 'TambonThaiShort'
COL_TAMBON_EN = 'TambonEngShort'
COL_DISTRICT_TH = 'DistrictThaiShort'
COL_DISTRICT_EN = 'DistrictEngShort'
COL_PROVINCE_TH = 'ProvinceThai'
COL_PROVINCE_EN = 'ProvinceEng'
COL_POSTCODE = 'PostCodeMain'

REQUIRED_COLUMNS = (
    COL_TAMBON_TH, COL_TAMBON_EN,
    COL_DISTRICT_TH, COL_DISTRICT_EN,
    COL_PROVINCE_TH, COL_PROVINCE_EN,
    COL_POSTCODE,
)

# * คำนำหน้าแต่ละระดับ ใช้ทั้งตอนเช็คว่าชื่อนั้นถูกระบุชัดเจน และตอนตัดออกจาก street
TAMBON_PREFIX = r'(?:ตำบล|ต\.|แขวง|tambon|khwaeng|sub[-\s]?district|t\.)\s*'
DISTRICT_PREFIX = r'(?:อำเภอ|อ\.|เขต|amphoe|amphur|district|a\.)\s*'
PROVINCE_PREFIX = r'(?:จังหวัด|จ\.|province|changwat)\s*'

# * คำนำหน้าที่ลอยอยู่เดี่ยวๆ หลังชื่อข้างหลังถูกตัดออกไปแล้ว
ORPHAN_PREFIX = r'(?:ตำบล|ต\.|แขวง|อำเภอ|อ\.|เขต|จังหวัด|จ\.)(?=\s|$)'

# * ชื่อเรียกกรุงเทพที่ลูกค้าพิมพ์มาจริง ตารางเก็บไว้แบบเดียวคือ "กรุงเทพมหานคร"
BANGKOK_ALIASES = (
    'กรุงเทพมหานคร', 'กรุงเทพฯ', 'กรุงเทพ', 'กทม.', 'กทม',
    'Bangkok', 'Krung Thep Maha Nakhon', 'Krung Thep',
)

# * คำที่ถ้าอยู่ข้างหน้าชื่อ แปลว่าชื่อนั้นเป็นส่วนของถนน/ซอย ไม่ใช่ตำบล เช่น "ถนนบางขุนเทียน-ชายทะเล"
_ROAD_KEYWORD_TAIL = re.compile(
    r'(?:ถนน|ถ\.|ซอย|ซ\.|แยก|road|rd\.|soi)$', re.IGNORECASE)

_NON_NAME_CHARS = re.compile(r'[^0-9a-z฀-๿]+')

# * ตัวอักษร (ไทย/อังกฤษ) ที่ติดอยู่หน้าชื่อโดยไม่เว้นวรรค แปลว่าชื่อนั้นเป็นส่วนของคำอื่น
_GLUED_LETTER = re.compile(r'[A-Za-z฀-๿]$')
# * ส่วนท้ายที่อยู่ที่เหลือแค่ตัวเลข/เครื่องหมาย เช่น ', 20150' หรือ '1114'
_TAIL_ONLY = re.compile(r'^[\s\d,.\-()]*$')


def _compact(value) -> str:
    """ย่อข้อความให้เหลือแต่ตัวอักษร/ตัวเลข ตัวพิมพ์เล็ก

    ใช้เทียบชื่อข้ามรูปแบบการเว้นวรรค เช่น 'Banglamung' กับ 'Bang Lamung'
    """
    return _NON_NAME_CHARS.sub('', str(value or '').lower())


def _flex_pattern(name) -> str:
    """สร้าง regex ของชื่อที่ยอมให้เว้นวรรคระหว่างคำกี่ช่องก็ได้ หรือไม่เว้นเลย"""
    tokens = [re.escape(token) for token in str(name or '').split() if token]
    if not tokens:
        return ''
    return r'\s*'.join(tokens)


def _mueang_short(name) -> str:
    """คำนำหน้าอำเภอเมืองแบบที่ลูกค้าเขียน เช่น 'เมืองสุราษฎร์ธานี' -> 'เมือง'"""
    text = str(name or '').strip()
    if text.startswith('เมือง') and len(text) > len('เมือง'):
        return 'เมือง'
    head = text.split()[0] if text.split() else ''
    if head.lower() in ('mueang', 'muang') and len(text) > len(head):
        return head
    return ''


def _mueang_remainder(name) -> str:
    """ชื่อจังหวัดที่ติดมากับอำเภอเมือง เช่น 'เมืองสุราษฎร์ธานี' -> 'สุราษฎร์ธานี'"""
    text = str(name or '').strip()
    short = _mueang_short(text)
    if not short:
        return ''
    return text[len(short):].strip()


def _dedupe(names) -> list:
    """เก็บชื่อที่ไม่ว่างและไม่ซ้ำ (เทียบแบบย่อ) เรียงยาวไปสั้นเพื่อให้ตัดชื่อยาวก่อน"""
    seen = set()
    kept = []
    for name in names:
        text = str(name or '').strip()
        key = _compact(text)
        if not key or key in seen:
            continue
        seen.add(key)
        kept.append(text)
    kept.sort(key=len, reverse=True)
    return kept


def _province_names(province_th, province_en) -> list:
    names = [province_th, province_en]
    if _compact(province_en) == 'bangkok' or _compact(province_th) == _compact('กรุงเทพมหานคร'):
        names.extend(BANGKOK_ALIASES)
    return _dedupe(names)


def _district_names(district_th, district_en) -> list:
    """ชื่ออำเภอที่ใช้เทียบในที่อยู่ รวมรูปที่ตัดคำว่า 'เมือง' ออกแล้ว"""
    return _dedupe([
        district_th, district_en,
        _mueang_remainder(district_th), _mueang_remainder(district_en),
    ])


def _has_prefix(address: str, name, prefix_pattern: str) -> bool:
    pattern = _flex_pattern(name)
    if not pattern:
        return False
    return bool(re.search(prefix_pattern + pattern, address, flags=re.IGNORECASE))


def _as_records(address_df) -> list:
    """รับทั้ง DataFrame และ list ของ dict โดยไม่ต้อง import pandas"""
    if address_df is None:
        return []
    if hasattr(address_df, 'to_dict'):
        if getattr(address_df, 'empty', False):
            return []
        return address_df.to_dict('records')
    return list(address_df)


def _hint_matches(hint: str, names: list) -> bool:
    """hint จากช่อง Excel ตรงกับชื่อในตารางหรือไม่ (ยอมรับ 'เมือง' เดี่ยวๆ ด้วย)"""
    hint_key = _compact(hint)
    if not hint_key:
        return True
    for name in names:
        name_key = _compact(name)
        if not name_key:
            continue
        if hint_key == name_key or hint_key in name_key or name_key in hint_key:
            return True
    return False


def _candidate_rows(address_df, postcode: str, district_hint: str, province_hint: str) -> list:
    """กรองแถวในตารางด้วยรหัสไปรษณีย์ แล้วกรองเพิ่มด้วยอำเภอ/จังหวัดที่มีมาให้"""
    records = _as_records(address_df)
    if not records:
        return []
    if any(column not in records[0] for column in REQUIRED_COLUMNS):
        return []

    if postcode:
        records = [row for row in records
                   if normalize_postcode(row.get(COL_POSTCODE)) == postcode]
    if not records:
        return []

    for hint, columns in ((district_hint, (COL_DISTRICT_TH, COL_DISTRICT_EN)),
                          (province_hint, (COL_PROVINCE_TH, COL_PROVINCE_EN))):
        if not str(hint or '').strip():
            continue
        narrowed = [row for row in records
                    if _hint_matches(hint, _dedupe([row.get(columns[0]), row.get(columns[1]),
                                                    _mueang_remainder(row.get(columns[0]))]))]
        # * hint ที่ไม่ตรงกับตารางเลย (สะกดผิด) ไม่ควรทำให้ไม่เหลือตัวเลือก
        if narrowed:
            records = narrowed

    if not postcode and not str(district_hint or '').strip() and not str(province_hint or '').strip():
        # * ไม่มีอะไรกรองเลย เทียบกับทั้งประเทศแล้วกำกวมแน่ ไม่เดา
        return []
    return records


def _build_candidate(row: dict, address: str, compact_address: str):
    """เทียบชื่อตำบลของแถวนี้กับที่อยู่ คืนข้อมูลการจับคู่ หรือ None ถ้าไม่เข้าเงื่อนไข"""
    tambon_th = str(row.get(COL_TAMBON_TH) or '').strip()
    tambon_en = str(row.get(COL_TAMBON_EN) or '').strip()
    district_th = str(row.get(COL_DISTRICT_TH) or '').strip()
    district_en = str(row.get(COL_DISTRICT_EN) or '').strip()
    province_th = str(row.get(COL_PROVINCE_TH) or '').strip()
    province_en = str(row.get(COL_PROVINCE_EN) or '').strip()
    if not tambon_th or not district_th or not province_th:
        return None

    matched_key = ''
    has_prefix = False
    occurrences = 0
    for name in (tambon_th, tambon_en):
        key = _compact(name)
        if not key or key not in compact_address:
            continue
        if len(key) > len(matched_key):
            matched_key = key
        has_prefix = has_prefix or _has_prefix(address, name, TAMBON_PREFIX)
        occurrences = max(occurrences, compact_address.count(key))
    if not matched_key:
        return None

    # * กติกาเดิม: ชื่อตำบลที่ซ้ำกับชื่ออำเภอ ใช้ได้ต่อเมื่อมีคำนำหน้า หรือปรากฏ >= 2 ครั้ง
    same_as_district = (_compact(tambon_th) == _compact(district_th)
                        or (bool(tambon_en) and _compact(tambon_en) == _compact(district_en)))
    if same_as_district and not has_prefix and occurrences < 2:
        return None

    district_names = _district_names(district_th, district_en)
    district_hit = any(_compact(name) in compact_address for name in district_names)

    return {
        'tambon_th': tambon_th,
        'tambon_en': tambon_en,
        'district_th': district_th,
        'district_en': district_en,
        'province_th': province_th,
        'province_en': province_en,
        'postcode': normalize_postcode(row.get(COL_POSTCODE)),
        'matched_key': matched_key,
        'has_prefix': has_prefix,
        'district_hit': district_hit,
    }


def _drop_substring_matches(candidates: list) -> list:
    """ตัดตัวที่ชื่อเป็นส่วนย่อยของชื่ออีกตัวที่ยาวกว่า เช่น 'โป่ง' ที่อยู่ใน 'หนองโป่ง'"""
    keys = [candidate['matched_key'] for candidate in candidates]
    kept = []
    for candidate in candidates:
        key = candidate['matched_key']
        if any(key != other and key in other for other in keys):
            continue
        kept.append(candidate)
    return kept


def _score(candidate: dict) -> tuple:
    return (candidate['has_prefix'], candidate['district_hit'], len(candidate['matched_key']))


def _remove_unprefixed(text: str, pattern: str) -> str:
    """ตัดชื่อที่ไม่มีคำนำหน้าออก ยกเว้นชื่อที่เป็นส่วนของถนน/ซอย"""
    pieces = []
    cursor = 0
    for match in re.finditer(pattern, text, flags=re.IGNORECASE):
        if match.start() < cursor:
            continue
        if _ROAD_KEYWORD_TAIL.search(text[:match.start()].rstrip()):
            continue
        # * ชื่อที่ติดกับคำข้างหน้าและยังมีที่อยู่ต่อท้าย เป็นส่วนของชื่ออาคาร/สถานที่
        # * เช่น 'สำนักงานสรรพากรพื้นที่กรุงเทพมหานคร 3 ถนนพระราม 1' ห้ามตัด
        # * ถ้าอยู่ท้ายสุด (เหลือแค่รหัส/เครื่องหมาย) ยังตัดได้ เช่น 'ปทุมวันกรุงเทพมหานคร1114'
        if (_GLUED_LETTER.search(text[:match.start()])
                and not _TAIL_ONLY.match(text[match.end():])):
            continue
        pieces.append(text[cursor:match.start()])
        pieces.append(' ')
        cursor = match.end()
    pieces.append(text[cursor:])
    return ''.join(pieces)


def _strip_level(text: str, free_names: list, prefix_only_names: list, prefix_pattern: str) -> str:
    """ตัดชื่อระดับหนึ่งออกจากที่อยู่ รอบแรกแบบมีคำนำหน้า รอบสองแบบไม่มี"""
    for name in _dedupe(list(free_names) + list(prefix_only_names)):
        pattern = _flex_pattern(name)
        if pattern:
            text = re.sub(prefix_pattern + pattern, ' ', text, flags=re.IGNORECASE)
    for name in free_names:
        pattern = _flex_pattern(name)
        if pattern:
            text = _remove_unprefixed(text, pattern)
    return text


def _street(address: str, candidate: dict, postcode: str) -> str:
    """ที่อยู่ส่วนที่เหลือหลังตัดตำบล/อำเภอ/จังหวัด/รหัสไปรษณีย์ออก"""
    text = address.replace('​', '')

    text = _strip_level(
        text, _dedupe([candidate['tambon_th'], candidate['tambon_en']]), [], TAMBON_PREFIX)
    # * ชื่อที่เหลือหลังตัดคำว่า 'เมือง' คือชื่อจังหวัด ตัดได้เฉพาะตอนมีคำนำหน้าอำเภอ
    # * ไม่งั้นจะไปกินชื่อจังหวัดใน 'จ.สุราษฎร์ธานี' แล้วเหลือ 'จ.' ค้างไว้
    district_prefix_only = _dedupe([
        _mueang_short(candidate['district_th']), _mueang_short(candidate['district_en']),
        _mueang_remainder(candidate['district_th']), _mueang_remainder(candidate['district_en']),
    ])
    text = _strip_level(text, _dedupe([candidate['district_th'], candidate['district_en']]),
                        district_prefix_only, DISTRICT_PREFIX)
    text = _strip_level(
        text, _province_names(candidate['province_th'], candidate['province_en']), [], PROVINCE_PREFIX)

    if postcode:
        text = re.sub(r'(?<!\d)' + re.escape(postcode) + r'(?!\d)', ' ', text)
    # * รหัสไปรษณีย์ที่ลูกค้าพิมพ์ผิดแต่ยังติดท้ายที่อยู่ เช่น 'กรุงเทพมหานคร11140'
    text = re.sub(r'(?<!\d)\d{5}\s*$', ' ', text)

    # * คำนำหน้าที่ชื่อข้างหลังถูกตัดไปแล้ว เช่น 'ต.บางละมุง อ.บางละมุง' เหลือ 'อ.' ลอยอยู่
    text = re.sub(ORPHAN_PREFIX, ' ', text)

    text = text.replace(',', ' ').replace('·', ' ')
    text = re.sub(r'\(\s*\)', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    # * '/' ที่ค้างหลังตัดชื่อแบบ 'บางปะกอก/ Bang Pa Kok' (ไม่แตะ '/' กลางเลขที่บ้าน เช่น 8/282)
    return re.sub(r'^[\s,\-/]+|[\s,\-/]+$', '', text)


def resolve_address_parts(full_address, postcode, address_df,
                          district_hint='', province_hint=''):
    """หาตำบล/อำเภอ/จังหวัด (ชื่อไทย) จากที่อยู่ก้อนเดียว

    Args:
        full_address: ที่อยู่เต็มจาก Excel (billingAddr / ที่อยู่สำหรับออกใบกำกับภาษีแบบเต็มรูป)
            ต้องเป็นข้อความที่ยังไม่ถูกตัดคำว่า ตำบล/อำเภอ/จังหวัด ออก
        postcode: รหัสไปรษณีย์ของออเดอร์ (ว่างได้ แต่จะกำกวมง่าย)
        address_df: ตาราง Addresscleaner_TambonData (DataFrame หรือ list ของ dict) อ่านอย่างเดียว
        district_hint: อำเภอจากช่อง Excel ถ้ามี ใช้กรองเพิ่ม
        province_hint: จังหวัดจากช่อง Excel ถ้ามี ใช้กรองเพิ่ม

    Returns:
        dict ที่มี tambon_th, district_th, province_th, postcode, street
        หรือ None เมื่อไม่พบ หรือได้มากกว่าหนึ่งคำตอบที่ดีเท่ากัน
    """
    address = re.sub(r'\s+', ' ', str(full_address or '')).strip()
    if not address:
        return None

    normalized_postcode = normalize_postcode(postcode)
    district_hint = str(district_hint or '').strip()
    province_hint = str(province_hint or '').strip()

    rows = _candidate_rows(address_df, normalized_postcode, district_hint, province_hint)
    if not rows:
        return None

    compact_address = _compact(address)
    candidates = {}
    for row in rows:
        candidate = _build_candidate(row, address, compact_address)
        if candidate is None:
            continue
        key = (candidate['tambon_th'], candidate['district_th'], candidate['province_th'])
        existing = candidates.get(key)
        if existing is None or _score(candidate) > _score(existing):
            candidates[key] = candidate
    if not candidates:
        return None

    short_listed = _drop_substring_matches(list(candidates.values()))
    if not short_listed:
        return None

    best_score = max(_score(candidate) for candidate in short_listed)
    winners = [candidate for candidate in short_listed if _score(candidate) == best_score]
    if len(winners) != 1:
        # * กำกวม ไม่เดา ให้ผู้เรียกไปทางเดิม
        return None

    winner = winners[0]
    result_postcode = normalized_postcode or winner['postcode']
    return {
        'tambon_th': winner['tambon_th'],
        'district_th': winner['district_th'],
        'province_th': winner['province_th'],
        'postcode': result_postcode,
        'street': _street(address, winner, result_postcode),
    }
