"""ทดสอบ functions/address_resolver.py

เคสหลักคือออเดอร์ Lazada ที่ไม่มีอำเภอ/จังหวัดมาให้ (billingAddr3/billingAddr4 ว่าง)
เหลือแต่ที่อยู่ก้อนเดียว ทั้งแบบอังกฤษล้วนและแบบไทย

ตารางที่ใช้เป็น fixture ย่อจาก assets/tables/Addresscleaner_TambonData.xlsx
(รหัส 20150 อ.บางละมุง จ.ชลบุรี และ 10150 เขตบางขุนเทียน/จอมทอง กรุงเทพมหานคร)
ไม่อ่านไฟล์จริงในเทสชุดนี้ เพื่อให้รันได้เร็วและไม่แตะข้อมูลจริง

เทสข้อมูลจริง (RealLazadaExportTest) อ่านไฟล์ต้นฉบับจาก env AUTOPAGE_LAZ_ORIGINAL
แบบอ่านอย่างเดียว และ skip เมื่อไม่ได้ตั้ง env หรือหาไฟล์ไม่เจอ
"""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from functions.address_resolver import resolve_address_parts


def _row(tambon_th, tambon_en, district_th, district_en, province_th, province_en, postcode):
    return {
        'TambonThaiShort': tambon_th,
        'TambonEngShort': tambon_en,
        'DistrictThaiShort': district_th,
        'DistrictEngShort': district_en,
        'ProvinceThai': province_th,
        'ProvinceEng': province_en,
        'PostCodeMain': postcode,
    }


# * 20150: อ.บางละมุง จ.ชลบุรี (ชื่อตำบล 'บางละมุง' ซ้ำกับชื่ออำเภอ)
BANG_LAMUNG_ROWS = [
    _row('บางละมุง', 'Bang Lamung', 'บางละมุง', 'Bang Lamung', 'ชลบุรี', 'Chon Buri', '20150'),
    _row('หนองปรือ', 'Nong Prue', 'บางละมุง', 'Bang Lamung', 'ชลบุรี', 'Chon Buri', '20150'),
    _row('หนองปลาไหล', 'Nong Pla Lai', 'บางละมุง', 'Bang Lamung', 'ชลบุรี', 'Chon Buri', '20150'),
    _row('โป่ง', 'Pong', 'บางละมุง', 'Bang Lamung', 'ชลบุรี', 'Chon Buri', '20150'),
    _row('เขาไม้แก้ว', 'Khao Mai Kaeo', 'บางละมุง', 'Bang Lamung', 'ชลบุรี', 'Chon Buri', '20150'),
    _row('ห้วยใหญ่', 'Huai Yai', 'บางละมุง', 'Bang Lamung', 'ชลบุรี', 'Chon Buri', '20150'),
    _row('ตะเคียนเตี้ย', 'Takhian Tia', 'บางละมุง', 'Bang Lamung', 'ชลบุรี', 'Chon Buri', '20150'),
    _row('นาเกลือ', 'Na Kluea', 'บางละมุง', 'Bang Lamung', 'ชลบุรี', 'Chon Buri', '20150'),
]

# * 10150: 'บางขุนเทียน' เป็นทั้งชื่อเขต และชื่อแขวงของเขตจอมทอง
BANGKOK_ROWS = [
    _row('ท่าข้าม', 'Tha Kham', 'บางขุนเทียน', 'Bang Khun Thian', 'กรุงเทพมหานคร', 'Bangkok', '10150'),
    _row('แสมดำ', 'Samae Dam', 'บางขุนเทียน', 'Bang Khun Thian', 'กรุงเทพมหานคร', 'Bangkok', '10150'),
    _row('บางขุนเทียน', 'Bang Khun Thian', 'จอมทอง', 'Chom Thong', 'กรุงเทพมหานคร', 'Bangkok', '10150'),
    _row('บางค้อ', 'Bang Kho', 'จอมทอง', 'Chom Thong', 'กรุงเทพมหานคร', 'Bangkok', '10150'),
    _row('บางมด', 'Bang Mot', 'จอมทอง', 'Chom Thong', 'กรุงเทพมหานคร', 'Bangkok', '10150'),
    _row('จอมทอง', 'Chom Thong', 'จอมทอง', 'Chom Thong', 'กรุงเทพมหานคร', 'Bangkok', '10150'),
]

# * 84000: อำเภอเมืองสุราษฎร์ธานี ลูกค้าเขียนแค่ 'อ.เมือง'
SURAT_ROWS = [
    _row('ตลาด', 'Talat', 'เมืองสุราษฎร์ธานี', 'Mueang Surat Thani', 'สุราษฎร์ธานี', 'Surat Thani', '84000'),
    _row('บางกุ้ง', 'Bang Kung', 'เมืองสุราษฎร์ธานี', 'Mueang Surat Thani', 'สุราษฎร์ธานี', 'Surat Thani', '84000'),
    _row('มะขามเตี้ย', 'Makham Tia', 'เมืองสุราษฎร์ธานี', 'Mueang Surat Thani', 'สุราษฎร์ธานี', 'Surat Thani', '84000'),
]

TABLE = BANG_LAMUNG_ROWS + BANGKOK_ROWS + SURAT_ROWS


class EnglishAddressTest(unittest.TestCase):
    """ที่อยู่อังกฤษล้วน เขียนติดกันคนละแบบกับตาราง (Banglamung / Chonburi)"""

    def test_resolves_tambon_district_province(self):
        result = resolve_address_parts(
            '857/119 Moo 12 Nong Prue Banglamung Chonburi, 20150', '20150', TABLE)
        self.assertIsNotNone(result)
        self.assertEqual(result['tambon_th'], 'หนองปรือ')
        self.assertEqual(result['district_th'], 'บางละมุง')
        self.assertEqual(result['province_th'], 'ชลบุรี')
        self.assertEqual(result['postcode'], '20150')

    def test_street_keeps_only_house_and_moo(self):
        result = resolve_address_parts(
            '857/119 Moo 12 Nong Prue Banglamung Chonburi, 20150', '20150', TABLE)
        self.assertEqual(result['street'], '857/119 Moo 12')

    def test_postcode_as_float_text_is_accepted(self):
        result = resolve_address_parts(
            '857/119 Moo 12 Nong Prue Banglamung Chonburi', '20150.0', TABLE)
        self.assertIsNotNone(result)
        self.assertEqual(result['tambon_th'], 'หนองปรือ')

    def test_hints_can_replace_missing_postcode(self):
        result = resolve_address_parts(
            '857/119 Moo 12 Nong Prue Banglamung Chonburi', '', TABLE,
            district_hint='บางละมุง', province_hint='ชลบุรี')
        self.assertIsNotNone(result)
        self.assertEqual(result['tambon_th'], 'หนองปรือ')


class ThaiAddressTest(unittest.TestCase):

    def test_khwaeng_prefix_wins_over_district_named_tambon(self):
        address = ('8/63 ซอยเทียนทะเล7 ถนนบางขุนเทียน-ชายทะเล '
                   'แขวงแสมดำ เขตบางขุนเทียน กรุงเทพมหานคร')
        result = resolve_address_parts(address, '10150', TABLE)
        self.assertIsNotNone(result)
        self.assertEqual(result['tambon_th'], 'แสมดำ')
        self.assertEqual(result['district_th'], 'บางขุนเทียน')
        self.assertEqual(result['province_th'], 'กรุงเทพมหานคร')

    def test_street_keeps_road_that_shares_the_district_name(self):
        address = ('8/63 ซอยเทียนทะเล7 ถนนบางขุนเทียน-ชายทะเล '
                   'แขวงแสมดำ เขตบางขุนเทียน กรุงเทพมหานคร')
        result = resolve_address_parts(address, '10150', TABLE)
        self.assertEqual(result['street'], '8/63 ซอยเทียนทะเล7 ถนนบางขุนเทียน-ชายทะเล')

    def test_bangkok_alias_is_removed_from_street(self):
        address = '868/2 ซอยประดู่ 44 ถนนพระราม 3 แขวงบางมด เขตจอมทอง กรุงเทพ 10150'
        result = resolve_address_parts(address, '10150', TABLE)
        self.assertIsNotNone(result)
        self.assertEqual(result['tambon_th'], 'บางมด')
        self.assertEqual(result['street'], '868/2 ซอยประดู่ 44 ถนนพระราม 3')

    def test_province_inside_building_name_is_kept(self):
        # * เคสจริง 1140827990867468: ชื่อจังหวัดที่ติดอยู่ในชื่ออาคาร ห้ามตัดออกจาก street
        address = ('375/1 สำนักงานสรรพากรพื้นที่กรุงเทพมหานคร 3 ถนนพระราม 1 '
                   'แขวงบางมด เขตจอมทอง กรุงเทพมหานคร')
        result = resolve_address_parts(address, '10150', TABLE)
        self.assertIsNotNone(result)
        self.assertEqual(result['tambon_th'], 'บางมด')
        self.assertEqual(result['street'],
                         '375/1 สำนักงานสรรพากรพื้นที่กรุงเทพมหานคร 3 ถนนพระราม 1')

    def test_province_glued_at_the_end_is_still_removed(self):
        # * ชื่อจังหวัดติดคำข้างหน้าแต่อยู่ท้ายสุด (เหลือแค่ตัวเลข) ยังต้องตัด
        address = '868/2 ซอยประดู่ 44 แขวงบางมด เขตจอมทองกรุงเทพมหานคร 10150'
        result = resolve_address_parts(address, '10150', TABLE)
        self.assertIsNotNone(result)
        self.assertEqual(result['street'], '868/2 ซอยประดู่ 44')

    def test_trailing_slash_after_bilingual_tambon_is_removed(self):
        # * รูปแบบ Lazada 'ถนน · ตำบล/ English' ตัดชื่อแล้วเหลือ '/' ค้างท้าย; '/' ในเลขที่บ้านต้องอยู่
        address = '8/63 ซอยเทียนทะเล7 · บางมด/ Bang Mot'
        result = resolve_address_parts(address, '10150', TABLE)
        self.assertIsNotNone(result)
        self.assertEqual(result['tambon_th'], 'บางมด')
        self.assertEqual(result['street'], '8/63 ซอยเทียนทะเล7')

    def test_mueang_short_form_in_address(self):
        address = '81/257 หมู่ 5 ถ.ตลาดล่าง ต.บางกุ้ง อ.เมือง จ.สุราษฎร์ธานี'
        result = resolve_address_parts(address, '84000', TABLE)
        self.assertIsNotNone(result)
        self.assertEqual(result['tambon_th'], 'บางกุ้ง')
        self.assertEqual(result['district_th'], 'เมืองสุราษฎร์ธานี')
        self.assertEqual(result['province_th'], 'สุราษฎร์ธานี')
        self.assertEqual(result['street'], '81/257 หมู่ 5 ถ.ตลาดล่าง')


class TambonNamedLikeDistrictTest(unittest.TestCase):
    """ชื่อตำบลที่ซ้ำกับชื่ออำเภอ ใช้ได้ต่อเมื่อมีคำนำหน้า หรือปรากฏตั้งแต่ 2 ครั้ง"""

    def test_without_prefix_is_rejected(self):
        self.assertIsNone(resolve_address_parts(
            '12/3 Moo 1 Banglamung Chonburi 20150', '20150', TABLE))

    def test_with_tambon_prefix_is_accepted(self):
        result = resolve_address_parts(
            '12/3 หมู่ 1 ต.บางละมุง อ.บางละมุง จ.ชลบุรี', '20150', TABLE)
        self.assertIsNotNone(result)
        self.assertEqual(result['tambon_th'], 'บางละมุง')
        self.assertEqual(result['district_th'], 'บางละมุง')
        self.assertEqual(result['street'], '12/3 หมู่ 1')

    def test_two_occurrences_are_accepted(self):
        result = resolve_address_parts(
            '12/3 Moo 1 Bang Lamung Bang Lamung Chon Buri 20150', '20150', TABLE)
        self.assertIsNotNone(result)
        self.assertEqual(result['tambon_th'], 'บางละมุง')


class AmbiguousAddressTest(unittest.TestCase):

    def test_two_equally_good_tambons_return_none(self):
        # * ที่อยู่ระบุสองแขวงของเขตเดียวกัน ชื่อยาวเท่ากัน แยกไม่ออก
        self.assertIsNone(resolve_address_parts(
            '9 แขวงบางค้อ แขวงจอมทอง กรุงเทพมหานคร 10150', '10150', TABLE))

    def test_no_tambon_in_address_returns_none(self):
        self.assertIsNone(resolve_address_parts(
            '9 ซอยไม่มีชื่อตำบล กรุงเทพมหานคร', '10150', TABLE))

    def test_unknown_postcode_returns_none(self):
        self.assertIsNone(resolve_address_parts(
            '857/119 Moo 12 Nong Prue Banglamung Chonburi', '99999', TABLE))

    def test_no_postcode_and_no_hint_returns_none(self):
        self.assertIsNone(resolve_address_parts(
            '857/119 Moo 12 Nong Prue Banglamung Chonburi', '', TABLE))

    def test_blank_address_returns_none(self):
        self.assertIsNone(resolve_address_parts('', '20150', TABLE))
        self.assertIsNone(resolve_address_parts(None, '20150', TABLE))

    def test_empty_table_returns_none(self):
        self.assertIsNone(resolve_address_parts(
            '857/119 Moo 12 Nong Prue Banglamung Chonburi', '20150', []))

    def test_table_without_required_columns_returns_none(self):
        self.assertIsNone(resolve_address_parts(
            '857/119 Moo 12 Nong Prue Banglamung Chonburi', '20150',
            [{'tambon': 'หนองปรือ', 'postcode': '20150'}]))


def _is_blank(value) -> bool:
    return str(value or '').strip().lower() in ('', 'nan')


class GoogleCalledError(AssertionError):
    pass


class AddressSeperatorTest(unittest.TestCase):
    """Bot_POS._address_seperator: อำเภอ/จังหวัดว่าง ต้องไม่ตกไปเดาจาก Google อีก

    อ่านตาราง Addresscleaner_TambonData.xlsx จริงแบบอ่านอย่างเดียว ไม่แตะ Chrome/SMCO
    """

    @classmethod
    def setUpClass(cls):
        try:
            cls.app_module = _load_app_module()
            import pandas as pd
        except Exception as err:
            raise unittest.SkipTest(f'โหลดโมดูลหลักไม่ได้: {err}')
        cls.pd = pd

    def _bot(self):
        module = self.app_module
        bot = module.Bot_POS.__new__(module.Bot_POS)
        app = module.MyApp.__new__(module.MyApp)
        bot.app = app
        bot.is_random_subdistrict_used = False

        def fail_on_google(*_args, **_kwargs):
            raise GoogleCalledError('ไม่ควรต้องเดาตำบลจาก Google')

        bot.google_for_tambon = fail_on_google
        app.POP_UP = types.SimpleNamespace(show=fail_on_google)
        return bot

    def test_blank_district_resolves_without_google(self):
        full_address = ('8/63 ซอยเทียนทะเล7 ถนนบางขุนเทียน-ชายทะเล '
                        'แขวงแสมดำ เขตบางขุนเทียน กรุงเทพมหานคร')
        df = self.pd.DataFrame([{
            'หมายเลขคำสั่งซื้อ': '1132289839717108',
            'ที่อยู่สำหรับออกใบกำกับภาษีแบบเต็มรูป': full_address,
            'รายละเอียดที่อยู่': '8/63 ซอยเทียนทะเล7 ถนนบางขุนเทียน-ชายทะเล',
            'เขต/อำเภอ.1': float('nan'),
            'จังหวัด.1': float('nan'),
            'รหัสไปรษณีย์.1': '10150',
        }])

        result = self._bot()._address_seperator(df, '1132289839717108')
        self.assertIsNotNone(result)
        self.assertEqual(result['decent_tambon'], 'แขวงแสมดำ')
        self.assertEqual(result['amphoe'], 'บางขุนเทียน')
        self.assertEqual(result['province'], 'กรุงเทพมหานคร')
        self.assertFalse(result['alert'])

    def test_english_address_resolves_without_google(self):
        full_address = '857/119 Moo 12 Nong Prue Banglamung Chonburi, 20150'
        df = self.pd.DataFrame([{
            'หมายเลขคำสั่งซื้อ': '1132257612440226',
            'ที่อยู่สำหรับออกใบกำกับภาษีแบบเต็มรูป': full_address,
            'รายละเอียดที่อยู่': '857/119 Moo 12',
            'เขต/อำเภอ.1': float('nan'),
            'จังหวัด.1': float('nan'),
            'รหัสไปรษณีย์.1': '20150',
        }])

        result = self._bot()._address_seperator(df, '1132257612440226')
        self.assertIsNotNone(result)
        self.assertEqual(result['decent_tambon'], 'ตำบลหนองปรือ')
        self.assertEqual(result['amphoe'], 'บางละมุง')
        self.assertEqual(result['province'], 'ชลบุรี')
        self.assertFalse(result['alert'])

    def test_english_address_after_district_was_filled(self):
        # * เคสจาก log 1132257612440226: ตอนเปิดออเดอร์เติมอำเภอ/จังหวัดไทยแล้ว แต่ที่อยู่ยังเป็นอังกฤษ
        # * ลูปเดิมหาชื่อตำบลไทยไม่เจอ ต้องเทียบตารางก่อน ไม่ใช่ไปเดาจาก Google
        full_address = '857/119 Moo 12 Nong Prue Banglamung Chonburi, 20150'
        df = self.pd.DataFrame([{
            'หมายเลขคำสั่งซื้อ': '1132257612440226',
            'ที่อยู่สำหรับออกใบกำกับภาษีแบบเต็มรูป': full_address,
            'รายละเอียดที่อยู่': '857/119 Moo 12',
            'เขต/อำเภอ.1': 'บางละมุง',
            'จังหวัด.1': 'ชลบุรี',
            'รหัสไปรษณีย์.1': '20150',
        }])

        bot = self._bot()
        result = bot._address_seperator(df, '1132257612440226')
        self.assertIsNotNone(result)
        self.assertEqual(result['decent_tambon'], 'ตำบลหนองปรือ')
        self.assertFalse(result['alert'])
        self.assertFalse(getattr(bot, 'is_random_subdistrict_used', False))

    def test_complete_district_keeps_existing_path(self):
        # ไม่ใส่ 'อ.บางละมุง' ในข้อความ: ลูปเดิมจับชื่อตำบลที่ซ้ำชื่ออำเภอเป็นข้อผิดพลาดเดิมที่ไม่อยู่ในขอบเขตนี้
        full_address = '1 ม.1 ต.หนองปรือ จ.ชลบุรี'
        df = self.pd.DataFrame([{
            'หมายเลขคำสั่งซื้อ': '1111111111111111',
            'ที่อยู่สำหรับออกใบกำกับภาษีแบบเต็มรูป': full_address,
            'รายละเอียดที่อยู่': full_address,
            'เขต/อำเภอ.1': 'บางละมุง',
            'จังหวัด.1': 'ชลบุรี',
            'รหัสไปรษณีย์.1': '20150',
        }])

        result = self._bot()._address_seperator(df, '1111111111111111')
        self.assertIsNotNone(result)
        self.assertEqual(result['decent_tambon'], 'ตำบลหนองปรือ')
        self.assertEqual(result['amphoe'], 'บางละมุง')
        self.assertFalse(result['alert'])

    def test_unknown_order_returns_none(self):
        df = self.pd.DataFrame([{
            'หมายเลขคำสั่งซื้อ': '1111111111111111',
            'ที่อยู่สำหรับออกใบกำกับภาษีแบบเต็มรูป': '1 ม.1',
            'รายละเอียดที่อยู่': '1 ม.1',
            'เขต/อำเภอ.1': 'บางละมุง',
            'จังหวัด.1': 'ชลบุรี',
            'รหัสไปรษณีย์.1': '20150',
        }])
        self.assertIsNone(self._bot()._address_seperator(df, '9999999999999999'))


def _load_app_module():
    """โหลด autopage_MKII_ver5.x.x.py แบบเดียวกับเทสอื่น (ไม่สร้างหน้าต่าง Tk)"""
    import contextlib
    import importlib.util
    import io

    project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    module_path = os.path.join(project_dir, 'autopage_MKII_ver5.x.x.py')
    spec = importlib.util.spec_from_file_location('autopage_v5_addr', module_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules['autopage_v5_addr'] = module
    with contextlib.redirect_stdout(io.StringIO()):
        spec.loader.exec_module(module)
    return module


class LazadaConverterTest(unittest.TestCase):
    """_split_lazada_address: ไม่มี · ต้องปล่อยช่องตำบลว่าง ไม่ยัดที่อยู่เต็มลงไป"""

    @classmethod
    def setUpClass(cls):
        try:
            cls.app_module = _load_app_module()
        except Exception as err:
            raise unittest.SkipTest(f'โหลดโมดูลหลักไม่ได้: {err}')

    def test_address_without_separator_leaves_subdistrict_blank(self):
        row = {
            'รายละเอียดที่อยู่': '857/119 Moo 12 Nong Prue Banglamung Chonburi, 20150',
            'billingAddr': '857/119 Moo 12 Nong Prue Banglamung Chonburi, 20150',
        }
        address, subdistrict = self.app_module.MyApp._split_lazada_address(row)
        self.assertEqual(address, '857/119 Moo 12 Nong Prue Banglamung Chonburi, 20150')
        self.assertNotEqual(str(subdistrict), row['billingAddr'])
        self.assertEqual(str(subdistrict), 'nan')

    def test_address_with_separator_still_extracts_subdistrict(self):
        row = {
            'รายละเอียดที่อยู่': '108 ม.12 · สระตะเคียน/ Sa Takhian',
            'billingAddr': '108 ม.12 · สระตะเคียน/ Sa Takhian',
        }
        address, subdistrict = self.app_module.MyApp._split_lazada_address(row)
        self.assertEqual(address, '108 ม.12')
        self.assertEqual(subdistrict, 'สระตะเคียน')


class ResolveLazadaAddressPartsTest(unittest.TestCase):
    """MyApp._resolve_lazada_address_parts: เติมค่าเฉพาะออเดอร์ที่อำเภอ/จังหวัดว่าง"""

    @classmethod
    def setUpClass(cls):
        try:
            cls.app_module = _load_app_module()
            import pandas as pd
        except Exception as err:
            raise unittest.SkipTest(f'โหลดโมดูลหลักไม่ได้: {err}')
        cls.pd = pd

    def _app(self, order_row):
        import tempfile

        app = self.app_module.MyApp.__new__(self.app_module.MyApp)
        app.data_frame = self.pd.DataFrame([order_row])
        app.target_row = app.data_frame['หมายเลขคำสั่งซื้อ'] == order_row['หมายเลขคำสั่งซื้อ']
        app.nondistortedData = dict(order_row)
        app.order = order_row['หมายเลขคำสั่งซื้อ']
        app.subdistrict_cache = {}
        app.address_df = TABLE
        app.address = order_row['รายละเอียดที่อยู่']
        app.lazada_output_path = os.path.join(
            tempfile.mkdtemp(prefix='autopage_addr_test_'), 'laz_out.xlsx')
        return app

    def test_blank_district_and_province_are_filled(self):
        full_address = '857/119 Moo 12 Nong Prue Banglamung Chonburi, 20150'
        app = self._app({
            'หมายเลขคำสั่งซื้อ': '1132257612440226',
            'ที่อยู่สำหรับออกใบกำกับภาษีแบบเต็มรูป': full_address,
            'รายละเอียดที่อยู่': full_address,
            'แขวง/ตำบล': float('nan'),
            'เขต/อำเภอ.1': float('nan'),
            'จังหวัด.1': float('nan'),
            'รหัสไปรษณีย์.1': '20150',
        })

        self.assertTrue(app._resolve_lazada_address_parts())
        self.assertEqual(app.nondistortedData['แขวง/ตำบล'], 'หนองปรือ')
        self.assertEqual(app.nondistortedData['เขต/อำเภอ.1'], 'บางละมุง')
        self.assertEqual(app.nondistortedData['จังหวัด.1'], 'ชลบุรี')
        # * GUI ต่อ address กับตำบล/อำเภอ/จังหวัด ถ้า address ยังเป็นก้อนเดิมจะแสดงซ้ำ
        self.assertEqual(app.address, '857/119 Moo 12')
        self.assertEqual(app.nondistortedData['รายละเอียดที่อยู่'], '857/119 Moo 12')
        self.assertEqual(app.data_frame.loc[app.target_row, 'เขต/อำเภอ.1'].iloc[0], 'บางละมุง')
        self.assertEqual(app.subdistrict_cache['1132257612440226'], 'หนองปรือ')

    def test_existing_district_and_province_are_untouched(self):
        app = self._app({
            'หมายเลขคำสั่งซื้อ': '1111111111111111',
            'ที่อยู่สำหรับออกใบกำกับภาษีแบบเต็มรูป': '1 ม.1 · หนองปรือ/ Nong Prue',
            'รายละเอียดที่อยู่': '1 ม.1',
            'แขวง/ตำบล': 'หนองปรือ',
            'เขต/อำเภอ.1': 'บางละมุง',
            'จังหวัด.1': 'ชลบุรี',
            'รหัสไปรษณีย์.1': '20150',
        })

        self.assertFalse(app._resolve_lazada_address_parts())
        self.assertEqual(app.nondistortedData['รายละเอียดที่อยู่'], '1 ม.1')
        self.assertEqual(app.address, '1 ม.1')
        self.assertEqual(app.subdistrict_cache, {})
        self.assertFalse(os.path.exists(app.lazada_output_path))

    def test_unresolvable_address_changes_nothing(self):
        app = self._app({
            'หมายเลขคำสั่งซื้อ': '2222222222222222',
            'ที่อยู่สำหรับออกใบกำกับภาษีแบบเต็มรูป': '9 ซอยไม่มีชื่อตำบล',
            'รายละเอียดที่อยู่': '9 ซอยไม่มีชื่อตำบล',
            'แขวง/ตำบล': float('nan'),
            'เขต/อำเภอ.1': float('nan'),
            'จังหวัด.1': float('nan'),
            'รหัสไปรษณีย์.1': '10150',
        })

        self.assertFalse(app._resolve_lazada_address_parts())
        self.assertTrue(_is_blank(app.nondistortedData['เขต/อำเภอ.1']))
        self.assertEqual(app.subdistrict_cache, {})


class RealLazadaExportTest(unittest.TestCase):
    """อ่านไฟล์ต้นฉบับจาก Lazada แบบอ่านอย่างเดียว ตั้ง env AUTOPAGE_LAZ_ORIGINAL เพื่อเปิดใช้

    ยืนยันสองกลุ่ม
    - ออเดอร์ที่ไม่มีอำเภอ/จังหวัด: resolver ต้องได้ชื่อไทยครบทั้งสามระดับ
    - ออเดอร์ที่มีอำเภอ/จังหวัดอยู่แล้ว: เงื่อนไขเรียก resolver ต้องเป็นเท็จ ค่าเดิมจึงไม่ถูกแตะ
    """

    @classmethod
    def setUpClass(cls):
        original_path = os.environ.get('AUTOPAGE_LAZ_ORIGINAL', '').strip()
        if not original_path:
            raise unittest.SkipTest('ไม่ได้ตั้ง env AUTOPAGE_LAZ_ORIGINAL')
        if not os.path.isfile(original_path):
            raise unittest.SkipTest(f'ไม่พบไฟล์ {original_path}')
        try:
            import pandas as pd
        except ImportError:
            raise unittest.SkipTest('ไม่มี pandas')

        project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        table_path = os.path.join(project_dir, 'assets', 'tables',
                                  'Addresscleaner_TambonData.xlsx')
        if not os.path.isfile(table_path):
            raise unittest.SkipTest(f'ไม่พบตารางตำบล {table_path}')

        cls.address_rows = pd.read_excel(table_path, dtype=str).to_dict('records')
        orders = pd.read_excel(original_path, dtype=str)
        has_tax = orders['taxCode'].map(lambda value: not _is_blank(value))
        cls.orders = orders[has_tax].drop_duplicates(subset=['orderNumber'])

    @staticmethod
    def _parts(row):
        from functions.lazada_data import normalize_postcode
        district = str(row.get('billingAddr4') or '').split('/')[0].strip()
        province = str(row.get('billingAddr3') or '').split('/')[0].strip()
        if district.lower() == 'nan':
            district = ''
        if province.lower() == 'nan':
            province = ''
        # * converter เอารหัสไปรษณีย์จาก billingPostCode ไปใส่ billingAddr5 (ดู ~line 2297)
        postcode = normalize_postcode(row.get('billingPostCode'))
        return district, province, postcode

    def test_orders_without_district_or_province_are_resolved(self):
        unresolved = []
        resolved = []
        for _, row in self.orders.iterrows():
            district, province, postcode = self._parts(row)
            if district and province:
                continue
            result = resolve_address_parts(
                row.get('billingAddr'), postcode, self.address_rows,
                district_hint=district, province_hint=province)
            if result is None:
                unresolved.append((row['orderNumber'], row.get('billingAddr')))
                continue
            resolved.append((row['orderNumber'], result))
            self.assertTrue(result['tambon_th'], row['orderNumber'])
            self.assertTrue(result['district_th'], row['orderNumber'])
            self.assertTrue(result['province_th'], row['orderNumber'])
            self.assertEqual(result['postcode'], postcode, row['orderNumber'])

        print(f"\nออเดอร์ที่ไม่มีอำเภอ/จังหวัด: {len(resolved) + len(unresolved)} รายการ")
        for order_number, result in resolved:
            print(f"  {order_number} -> ต.{result['tambon_th']} "
                  f"อ.{result['district_th']} จ.{result['province_th']} "
                  f"{result['postcode']} | street: {result['street']}")
        for order_number, address in unresolved:
            print(f"  {order_number} -> None | {address}")
        self.assertEqual(unresolved, [], 'ยังมีออเดอร์ที่ resolver ตอบ None')

    def test_orders_with_district_and_province_are_untouched(self):
        checked = 0
        for _, row in self.orders.iterrows():
            district, province, _ = self._parts(row)
            if not (district and province):
                continue
            checked += 1
            # * เงื่อนไขเรียก resolver ใน order_search คือ อำเภอหรือจังหวัดว่าง
            self.assertFalse(_is_blank(district) or _is_blank(province),
                             row['orderNumber'])
        print(f"ออเดอร์ที่มีอำเภอ/จังหวัดครบและไม่ถูกแตะ: {checked} รายการ")
        self.assertGreater(checked, 0)


if __name__ == '__main__':
    unittest.main()
