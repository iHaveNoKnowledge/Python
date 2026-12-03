import os
import re
import shutil
import tempfile
import threading
import time
import datetime
import functools
import zipfile
from tkinter import filedialog
from typing import Any, Dict, List, Optional, Union

import pandas as pd
from loguru import logger
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from pypdf import PdfReader
from selenium.webdriver.common.by import By


def classify_failed_reason(reason: str) -> str:
    """วิเคราะห์และจัดหมวดหมู่ Failed Reason เป็นหมวดหมู่มาตรฐาน

    หมวดหมู่:
        - SN_SHORTAGE: ปัญหาเกี่ยวกับ Serial Number (SN ไม่พอ / ขาด SN)
        - PRICE_MISMATCH: ปัญหาราคา / ส่วนลด / ขอวิธีปรับราคา
        - TRACKING_ERROR: ปัญหา Tracking Number หรือ Package Card
        - POSTAL_NOT_FOUND: ปัญหารหัสไปรษณีย์ / Dropdown ที่อยู่
        - ORDER_NOT_FOUND: ค้นหาคำสั่งซื้อไม่พบในระบบ
        - OTHER: ข้อผิดพลาดอื่นๆ
    """
    if not reason or pd.isna(reason):
        return "OTHER"

    r = str(reason).lower()

    # 1. SN_SHORTAGE
    sn_keywords = [
        "จำนวน sn ไม่พอ",
        "sn ใน accel file",
        "sn_shortage",
        "ไม่มี sn",
        "sn ไม่พอ",
        "ขาด sn",
        "ยิง sn ไม่สำเร็จ",
        "input serial",
        "please input serial",
        "btn-serial",
    ]
    if any(k in r for k in sn_keywords):
        return "SN_SHORTAGE"
    if ("sn" in r or "serial" in r) and any(w in r for w in ["ไม่พอ", "ขาด", "ไม่มี", "shortage", "missing"]):
        return "SN_SHORTAGE"

    # 2. PRICE_MISMATCH
    price_keywords = [
        "ขอวิธีปรับราคา",
        "ราคาไม่ตรง",
        "ราคา/จำนวนไม่ตรง",
        "price mismatch",
        "ไม่มีสินค้าให้ตรวจสอบและปรับราคา",
        "ปรับราคา",
        "ส่วนลด",
        "คูปอง",
        "cp_data",
        "seller voucher",
        "seller_voucher",
        "voucher",
    ]
    if any(k in r for k in price_keywords):
        return "PRICE_MISMATCH"

    # 3. TRACKING_ERROR
    tracking_keywords = [
        "tracking",
        "package card",
        "นัดรับ",
        "ได้เลขไม่ครบจำนวนรายการ",
    ]
    if any(k in r for k in tracking_keywords):
        return "TRACKING_ERROR"

    # 4. POSTAL_NOT_FOUND
    postal_keywords = [
        "postal code",
        "รหัสไปรษณีย์",
        "cannot be found in dropdown",
        "dropdown",
        "ตำบล",
        "อำเภอ",
    ]
    if any(k in r for k in postal_keywords):
        return "POSTAL_NOT_FOUND"

    # 5. ORDER_NOT_FOUND
    order_not_found_keywords = [
        "ไม่พบออเดอร์",
        "order not found",
        "ไม่พบคำสั่งซื้อ",
        "order_search",
        "ไม่มีข้อมูลใน accel",
        "ค้นหาออเดอร์ใหม่ไม่พบ",
    ]
    if any(k in r for k in order_not_found_keywords):
        return "ORDER_NOT_FOUND"

    return "OTHER"



_ACCEL_FILE_LOCK = threading.RLock()


def _serialized_accel_access(func):
    """ทำ read-modify-write บนไฟล์ Accel ให้เป็นคิวเดียวกัน (กันเขียนทับกันและกัน)"""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        with _ACCEL_FILE_LOCK:
            return func(*args, **kwargs)
    return wrapper


def is_valid_xlsx(path: str) -> bool:
    """ตรวจว่าไฟล์เป็น .xlsx (zip) ที่สมบูรณ์ ก่อนเปิดด้วย openpyxl/pandas"""
    try:
        return bool(path) and os.path.exists(path) and zipfile.is_zipfile(path)
    except OSError:
        return False


def accel_backup_path(path: str) -> str:
    """ไฟล์สำรองก่อนการบันทึกล่าสุดของไฟล์ Accel (ชื่อเดิม + .bak)"""
    return path + ".bak"


def restore_accel_backup_if_corrupt(path: str, min_age_s: float = 0.0) -> bool:
    """ถ้าไฟล์ Accel เสีย (เช่น copy ค้างกลางทางตอนโปรแกรมถูกปิด) และมี .bak ที่สมบูรณ์
    ให้คืนค่าจาก .bak คืน True เมื่อมีการคืนค่า

    min_age_s: ต้องไม่มีการแก้ไขไฟล์มานานอย่างน้อยเท่านี้ (วินาที) จึงจะคืนค่า
    ใช้กันกรณีไฟล์กำลังถูกโปรแกรมอื่นเขียนอยู่ (ไม่ใช่ไฟล์เสียจากการปิดโปรแกรมกลางคัน)
    """
    if not path or not os.path.exists(path) or is_valid_xlsx(path):
        return False
    if min_age_s and (time.time() - os.path.getmtime(path)) < min_age_s:
        logger.warning(f"ไฟล์ Accel ยังไม่สมบูรณ์และเพิ่งถูกแก้ไข (อาจกำลังเขียนอยู่) ข้ามการคืนค่า: {path}")
        return False
    backup = accel_backup_path(path)
    if not is_valid_xlsx(backup):
        return False
    shutil.copyfile(backup, path)
    logger.warning(f"ไฟล์ Accel เสียหาย คืนค่าจากสำรอง .bak แล้ว: {path}")
    return True


class AccelMode:
    def __init__(self, main_app):
        self.main_app = main_app
        self.accel_file_dir = ""
        self.accel_df_state = {}
        self.accel_file_columns = []
        self.obj_data_from_accel_file = {}
        self.accel_orders_list = []
        self.CP_list = []
        self.accel_orders_count = 0
        self.excel_save_failed = False
        self._save_fail_notified = False
        # callback(path) ที่หน้าหลักตั้งให้ เพื่อแจ้งผู้ใช้ครั้งเดียวต่อการล้มเหลวหนึ่งช่วง
        self.on_save_failed = None
        self.used_serials = []
        self.sn_shortage = []
        self._accel_last_mtime = 0
        self._last_failed_record = (None, 0)

    def select_accel_file(self):
        self.accel_file_dir = filedialog.askopenfilename(
            title="Select Accel File")
        if self.accel_file_dir:
            self.main_app.accl_dir_namedisplay_on_btn.configure(
                text=f"{os.path.basename(self.accel_file_dir)}")
            if hasattr(self.main_app, 'account_manager') and self.main_app.account_manager:
                self.main_app.account_manager.save_session_paths(accel_file_dir=self.accel_file_dir)
        else:
            self.main_app.accl_dir_namedisplay_on_btn.configure(
                text=f"ยังไม่เลือก Accel File")

        self._read_accel_file_to_state(self.accel_file_dir)

    def _normalize_orders_col(self, df):
        """ตัดช่องว่างรอบเลข order โดยคงค่า missing ไว้เป็น pd.NA
        (ห้ามใช้ .astype(str).str.strip() ตรงๆ เพราะ NaN จะกลายเป็น string 'nan' แล้วถูกเขียนลง excel เป็นคำว่า nan)
        """
        if 'orders' not in df.columns:
            return
        orders = df['orders']
        missing = orders.isna() | orders.astype(str).str.strip(
        ).str.lower().isin(['nan', 'none', '<na>', 'null'])
        df.loc[:, 'orders'] = orders.astype(str).str.strip()
        df.loc[missing, 'orders'] = pd.NA

    def _get_main_sheet_name(self, excel_path=None):
        """ระบุชื่อชีตหลักสำหรับข้อมูล orders/SKU โดยไม่ไปอ่านชีต Failed_Orders หรือ Completed_Orders"""
        path = excel_path or self.accel_file_dir
        if not path or not os.path.exists(path):
            return 0
        try:
            wb = load_workbook(path, read_only=True)
            sheet_names = wb.sheetnames
            wb.close()
            valid_sheets = [s for s in sheet_names if s not in ['Failed_Orders', 'Completed_Orders', 'Processed_Logs', 'Price_Mismatch_Summary']]
            if valid_sheets:
                for s in valid_sheets:
                    if s.lower() == 'sheet1':
                        return s
                return valid_sheets[0]
            return sheet_names[0]
        except Exception:
            return 0

    def _read_accel_file_to_state(self, accel_file_dir):
        self.accel_file_dir = accel_file_dir
        try:
            restore_accel_backup_if_corrupt(accel_file_dir, min_age_s=5.0)
        except Exception as e:
            logger.warning(f"คืนค่าไฟล์ Accel จาก .bak ไม่สำเร็จ: {e}")
        self.main_sheet_name = self._get_main_sheet_name(self.accel_file_dir)
        self.accel_df_state = pd.read_excel(self.accel_file_dir, sheet_name=self.main_sheet_name, dtype=str)
        self.accel_df_state.columns = self.accel_df_state.columns.astype(str).str.strip()
        if 'orders' in self.accel_df_state.columns:
            self._normalize_orders_col(self.accel_df_state)
        elif 'order' in self.accel_df_state.columns:
            self.accel_df_state.rename(columns={'order': 'orders'}, inplace=True)
            self._normalize_orders_col(self.accel_df_state)

        print("before self.accel_df_state: ", self.accel_df_state)
        if 'orders' in self.accel_df_state.columns:
            self.accel_df_state.loc[self.accel_df_state.duplicated(
                subset=['orders']), 'orders'] = pd.NA
        print("after self.accel_df_state: ", self.accel_df_state)

        self.accel_file_columns = self.accel_df_state.columns.dropna().tolist()
        self.obj_data_from_accel_file = {
            col: [str(x).strip() for x in self.accel_df_state[col].dropna(
            ).tolist() if str(x).strip() != 'nan']
            for col in self.accel_file_columns}

        self.accel_orders_list = self.accel_df_state['orders'].dropna().tolist() if 'orders' in self.accel_df_state.columns else []
        self.CP_list = self.accel_df_state['cp'].dropna().tolist() if 'cp' in self.accel_df_state.columns else []
        if os.path.exists(self.accel_file_dir):
            try:
                self._apply_excel_formatting(self.accel_file_dir)
                self._accel_last_mtime = os.path.getmtime(self.accel_file_dir)
            except Exception:
                self._accel_last_mtime = 0
        print(self.accel_orders_list)
        print('self.obj_data_from_accel_file: ', self.obj_data_from_accel_file)
        print(self.CP_list)

    @_serialized_accel_access
    def reload_accel_file_if_modified(self):
        """ตรวจสอบว่าไฟล์ Accel Excel มีการแก้ไขหรือบันทึกใหม่หรือไม่ ถ้ามีจะ reload DataFrame ทันที"""
        if not self.accel_file_dir or not os.path.exists(self.accel_file_dir):
            return
        if getattr(self, 'excel_save_failed', False):
            logger.warning(
                "ตรวจพบการบันทึก Excel ล้มเหลวก่อนหน้า จะใช้ข้อมูลในหน่วยความจำล่าสุดแทนการโหลดใหม่จากไฟล์ดิสก์")
            return
        try:
            current_mtime = os.path.getmtime(self.accel_file_dir)
            if current_mtime > getattr(self, '_accel_last_mtime', 0):
                logger.info(
                    f"ตรวจพบการแก้ไขไฟล์ Accel Excel ({os.path.basename(self.accel_file_dir)}) -> กำลังโหลดข้อมูลใหม่...")
                self.main_sheet_name = getattr(self, 'main_sheet_name', None) or self._get_main_sheet_name(self.accel_file_dir)
                df = pd.read_excel(self.accel_file_dir, sheet_name=self.main_sheet_name, dtype=str)
                df.columns = df.columns.astype(str).str.strip()
                if 'orders' in df.columns:
                    self._normalize_orders_col(df)
                elif 'order' in df.columns:
                    df.rename(columns={'order': 'orders'}, inplace=True)
                    self._normalize_orders_col(df)
                self.accel_df_state = df
                self.accel_file_columns = self.accel_df_state.columns.dropna().tolist()
                self.obj_data_from_accel_file = {
                    col: [str(x).strip() for x in self.accel_df_state[col].dropna(
                    ).tolist() if str(x).strip() != 'nan']
                    for col in self.accel_file_columns}
                self.accel_orders_list = self.accel_df_state['orders'].dropna().tolist() if 'orders' in self.accel_df_state.columns else []
                self.CP_list = self.accel_df_state['cp'].dropna().tolist() if 'cp' in self.accel_df_state.columns else []
                self._accel_last_mtime = current_mtime
        except PermissionError as e:
            logger.warning(f"ไฟล์ Accel Excel ถูกเปิดอยู่ในโปรแกรมอื่น: {e}")
        except Exception as e:
            logger.error(f"เกิดข้อผิดพลาดในการตรวจสอบ/โหลดไฟล์ Accel Excel: {e}")

    @_serialized_accel_access
    def deduct_accel_file_data(self, order, sku_serials=[], remove_order=True, update_memory=True):
        if hasattr(order, 'get'):
            order = order.get()
        order = str(order).strip()
        df = self.accel_df_state
        if not isinstance(df, pd.DataFrame) or df.empty or not self.accel_file_dir:
            return

        # print("deduct_accel_file_data df มีมาก่อนเหรอ: ", df)
        # print("deduct_accel_file_data order: ", order)

        if remove_order and 'orders' in df.columns:
            mask_order = df['orders'].astype(str).str.strip() == order
            has_order = df.loc[mask_order, 'orders']
            if not has_order.empty:
                print(f'remove {order} from state df')
                df.loc[mask_order, 'orders'] = pd.NA

        # print("deduct_accel_file_data sku_serials: ", sku_serials)
        if sku_serials:
            for sn in sku_serials:
                target_sku = str(sn.get('sku', '')).strip()
                target_sn = str(sn.get('sn', '')).strip()
                if not target_sku or not target_sn:
                    continue

                # ค้นหา column ที่ตรงกับ target_sku
                matched_col = None
                for col in df.columns:
                    col_str = str(col).strip()
                    if col_str.lower() == target_sku.lower() or target_sku.lower() in col_str.lower():
                        matched_col = col
                        break

                if matched_col is not None:
                    print(f"ตัด SN: {target_sn} ออกจากคอลัมน์ {matched_col}")
                    mask_sn = df[matched_col].astype(str).str.strip() == target_sn
                    df.loc[mask_sn, matched_col] = pd.NA
                else:
                    print(f"Warning: ไม่พบ คอลัมน์ SKU {target_sku} ใน DataFrame ของ Excel")

        # print("form state df to new excel")
        # print(f"Check if accel file is accesible {os.access(self.accel_file_dir, os.W_OK)}")

        try:
            main_sheet = getattr(self, 'main_sheet_name', None) or self._get_main_sheet_name(self.accel_file_dir)
            self.main_sheet_name = main_sheet
            if not self._save_df_to_excel(df, main_sheet):
                self.excel_save_failed = True
                if update_memory:
                    self.accel_df_state = df
                    self.obj_data_from_accel_file = {
                        col: [str(x).strip() for x in self.accel_df_state[col].dropna().tolist()
                              if str(x).strip() != 'nan'] for col in self.accel_file_columns}
                return
            print(f"Successfully updated {self.accel_file_dir}")
            self.excel_save_failed = False
            if os.path.exists(self.accel_file_dir):
                try:
                    self._accel_last_mtime = os.path.getmtime(self.accel_file_dir)
                except Exception:
                    pass

            if update_memory:
                # อ่าน dataframe ใหม่หลังจากอัปเดต Excel file
                self.accel_df_state = pd.read_excel(
                    self.accel_file_dir, sheet_name=main_sheet, dtype=str)
                self.accel_df_state.columns = self.accel_df_state.columns.astype(str).str.strip()
                if 'orders' in self.accel_df_state.columns:
                    self._normalize_orders_col(self.accel_df_state)
                elif 'order' in self.accel_df_state.columns:
                    self.accel_df_state.rename(columns={'order': 'orders'}, inplace=True)
                    self._normalize_orders_col(self.accel_df_state)
                self.accel_orders_list = self.accel_df_state['orders'].dropna().tolist() if 'orders' in self.accel_df_state.columns else []
                self.CP_list = self.accel_df_state['cp'].dropna().tolist() if 'cp' in self.accel_df_state.columns else []
                self.obj_data_from_accel_file = {
                    col: [str(x).strip() for x in self.accel_df_state[col].dropna().tolist()
                          if str(x).strip() != 'nan'] for col in self.accel_file_columns}
        except PermissionError as e:
            print(f"Permission denied: {e}")
            logger.warning(
                f"ไฟล์ Excel ถูกเปิดอยู่ในโปรแกรมอื่น บันทึกไม่สำเร็จ จะใช้ข้อมูลในหน่วยความจำแทน: {e}")
            self.excel_save_failed = True
            if update_memory:
                # ใช้ข้อมูลในหน่วยความจำแทน ไม่อัปเดตไฟล์
                self.accel_df_state = df
                self.obj_data_from_accel_file = {
                    col: [str(x).strip() for x in self.accel_df_state[col].dropna().tolist()
                          if str(x).strip() != 'nan'] for col in self.accel_file_columns}
        except Exception as e:
            print(f"Error updating Excel file: {e}")
            self.excel_save_failed = True
            if update_memory:
                # ใช้ข้อมูลในหน่วยความจำแทน
                self.accel_df_state = df
                self.obj_data_from_accel_file = {
                    col: [str(x).strip() for x in self.accel_df_state[col].dropna().tolist()
                          if str(x).strip() != 'nan'] for col in self.accel_file_columns}

    def extract_sn_btn(self, accel_file_dir):
        if not accel_file_dir:
            print("select accel file first!!")
            return

        target_dirs = filedialog.askopenfilenames(title="Select SN PDF files")
        if len(target_dirs) != 0:
            for target_dir in target_dirs:
                self.sn_extractor(accel_file_dir, target_dir)
        else:
            print("You have not selected any transfer file, Extraction ends!!")
        main_sheet = getattr(self, 'main_sheet_name', None) or self._get_main_sheet_name(self.accel_file_dir)
        self.accel_df_state = pd.read_excel(self.accel_file_dir, sheet_name=main_sheet, dtype=str)
        self.accel_df_state.columns = self.accel_df_state.columns.astype(str).str.strip()
        if 'orders' in self.accel_df_state.columns:
            self._normalize_orders_col(self.accel_df_state)
        elif 'order' in self.accel_df_state.columns:
            self.accel_df_state.rename(columns={'order': 'orders'}, inplace=True)
            self._normalize_orders_col(self.accel_df_state)

        self._read_accel_file_to_state(self.accel_file_dir)

    def sn_extractor(self, output_excel, target_dir):
        extracted_txt = self._extract_text_from_pdf(target_dir)
        extracted_txt = self._clean_text(extracted_txt)

        product_codes = self._extract_skus(extracted_txt)
        serial_numbers = self._extract_serial_numbers(extracted_txt)

        cleaned_serial_numbers = self._clean_serial_numbers(serial_numbers)
        serial_numbers_grouped = self._group_serial_numbers(
            cleaned_serial_numbers)

        self._print_debug_info(
            product_codes, cleaned_serial_numbers, serial_numbers_grouped)
        self._write_to_excel(output_excel, product_codes,
                             serial_numbers_grouped)

    def _extract_text_from_pdf(self, target_dir):
        reader = PdfReader(target_dir)
        extracted_txt = ""
        for page in reader.pages:
            extracted_txt += page.extract_text()
        return extracted_txt

    def _clean_text(self, text):
        pattern = r'^.*?(?=No\. Product Code Barcode Product Name Transfer No\. Order Ship Status)'
        text = re.sub(pattern, '', text, flags=re.DOTALL).lstrip()

        pattern2 = r'ผู้ส่งสินค้า.*?(?:No\. Product Code Barcode Product Name Transfer No\. Order Ship Status|วันที่ _ _ _ / _ _ _ / _ _ _)'
        text = re.sub(pattern2, '', text, flags=re.DOTALL)

        text = re.sub(r'Serial\s:', '', text, flags=re.DOTALL)
        text = re.sub(
            r'\d+\s{0,}(?=([A-Z0-9]{3}-[0-9]{6}))', '', text, flags=re.DOTALL)

        return text

    def _extract_skus(self, text):
        sku_pattern = r'([A-Z0-9]{3}-[0-9]{6})'
        return re.findall(sku_pattern, text)

    def _extract_serial_numbers(self, text):
        serial_pattern = r'(?:Shipped|Confirm)\s*([\w, \n, \/]+)(?=(?:[A-Z0-9]{3}-[0-9]{6}|\nผู้ส่งสินค้า|$))'
        return re.findall(serial_pattern, text, re.DOTALL)

    def _clean_serial_numbers(self, serial_numbers):
        cleaned = []
        for serial in serial_numbers:
            serial = re.sub(r'\n', '', serial).strip()
            cleaned.append(serial)
        return cleaned

    def _group_serial_numbers(self, cleaned_serial_numbers):
        return [serial.replace(" ", "").split(",") for serial in cleaned_serial_numbers]

    def _print_debug_info(self, product_codes, cleaned_serial_numbers, serial_numbers_grouped):
        print("Product Codes:")
        for i, code in enumerate(product_codes, 1):
            print(i, code)

        print("\nSerial Numbers:")
        for i, serial in enumerate(cleaned_serial_numbers, 1):
            serial_list = serial.replace(" ", "").split(",")
            print(f"{i} {len(serial_list)} [{serial}]")

        print("SKU Matches:", len(product_codes), product_codes)
        print("Serial Numbers Grouped:", len(
            serial_numbers_grouped), serial_numbers_grouped)

    def _write_to_excel(self, output_excel, product_codes, serial_numbers_grouped):
        try:
            book = load_workbook(output_excel)

            # Target 'Sheet1' (case-insensitive) instead of active sheet, fallback to first sheet if not found
            sheet_names_lower = [s.lower() for s in book.sheetnames]
            if 'sheet1' in sheet_names_lower:
                idx = sheet_names_lower.index('sheet1')
                sheet = book[book.sheetnames[idx]]
            else:
                sheet = book.worksheets[0]

            # * Map existing SKUs to their columns to avoid duplicates
            existing_skus = {}
            for col in range(1, sheet.max_column + 1):
                sku = sheet.cell(row=1, column=col).value
                if sku:
                    existing_skus[sku] = col

            # * Add new SKUs and their serial numbers, avoiding duplicates
            # *the incoming new data from PDF
            for sku, serials in zip(product_codes, serial_numbers_grouped):
                if sku in existing_skus:
                    col = existing_skus[sku]

                    existing_serials = []
                    for row in range(2, sheet.max_row + 1):
                        val = sheet.cell(row=row, column=col).value
                        if val:
                            existing_serials.append(val)

                    merged_serials = existing_serials.copy()
                    for s in serials:
                        if s not in merged_serials:
                            existing_serials.append(s)

                else:
                    # * ถ้าเป็น SKU ใหม่ ให้เพิ่มคอลัมน์ใหม่ แล้วใส่ serials ลงไปเรื่อยๆจนหมด
                    col = sheet.max_column + 1
                    sheet.cell(row=1, column=col, value=sku)
                    for row, serial in enumerate(serials, start=2):
                        sheet.cell(row=row, column=col, value=serial)
                    existing_skus[sku] = col

            # Re-apply AutoFilter and Freeze Panes (Row 1) on all worksheets
            for ws in book.worksheets:
                if ws.max_row > 0 and ws.max_column > 0:
                    ws.auto_filter.ref = ws.dimensions
                    ws.freeze_panes = "A2"

            book.save(output_excel)
            print(f"ข้อมูลถูกเพิ่ม/อัปเดตลงใน {output_excel} เรียบร้อยแล้ว")

        except PermissionError as e:
            print(f"Permission denied: {e}")
            print("ไฟล์ Excel อาจถูกเปิดอยู่ในโปรแกรมอื่น กรุณาปิดไฟล์แล้วลองใหม่")
        except Exception as e:
            import traceback
            print(f"เกิดข้อผิดพลาด: {e}")
            traceback.print_exc()

    # * start searching orders from accel file to check if order needed to be processed
    def accel_search(self):
        self.main_app.is_accel_mode_activated.set(True)
        # * run_id กัน cycle accel รอบเก่า (ที่ยังมี callback ตกค้าง) แย่งทำงานตอนเริ่มรอบใหม่
        self._accel_run_id = getattr(self, '_accel_run_id', 0) + 1
        my_run_id = self._accel_run_id

        # Reload Excel file state to get the latest status, orders, and SNs
        if self.accel_file_dir:
            try:
                self._read_accel_file_to_state(self.accel_file_dir)
            except Exception as e:
                logger.error(
                    f"เกิดข้อผิดพลาดในการโหลดไฟล์ Excel ที่เริ่มต้นค้นหา: {e}")

        self.accel_orders_count = len(self.accel_orders_list)
        if self.accel_orders_count == 0:
            logger.warning("ไม่มีออเดอร์ในไฟล์ Excel ให้ดำเนินการ")
            self.main_app.is_accel_mode_activated.set(False)
            return

        # ชุดเก็บ Order ที่ถูกเริ่มดำเนินการไปแล้วในรอบนี้ เพื่อป้องกันการวนซ้ำออเดอร์เดิมเมื่อเกิด Error / ข้าม
        # และช่วยแก้ปัญหา Index shifting เมื่อออเดอร์ที่ทำเสร็จถูกลบออกจาก Excel
        processed_orders = set()

        def get_next_unprocessed_order():
            self.reload_accel_file_if_modified()
            for o in self.accel_orders_list:
                o_str = str(o).strip()
                if o_str and o_str not in processed_orders:
                    return o_str
            return None

        def start_next_cycle():
            # * ถ้ารอบนี้ไม่ใช่รอบปัจจุบันอีกต่อไป (user กด Stop แล้วเริ่มใหม่ / กด Stop) ให้หยุดทันที
            if not (self.main_app.is_accel_mode_activated.get() and
                    getattr(self, '_accel_run_id', None) == my_run_id):
                logger.info("Accel mode cycle is stale or stopped, not continuing.")
                return

            next_order = get_next_unprocessed_order()
            if next_order is not None:
                if (self.main_app.is_accel_mode_activated.get() and
                        getattr(self, '_accel_run_id', None) == my_run_id):
                    processed_orders.add(next_order)
                    logger.info(f"Accel Mode กำลังเริ่มออเดอร์ถัดไป: {next_order}")
                    self.main_app.search_order(next_order, lambda: start_next_cycle())
                else:
                    logger.info("Accel mode has been stopped by user.")
            else:
                logger.info("ดำเนินการออเดอร์ใน Accel Mode ครบทั้งหมดแล้ว")
                self.main_app.is_accel_mode_activated.set(False)
                if hasattr(self.main_app, 'display_bot_status_label'):
                    self.main_app.display_bot_status_label.configure(
                        text="Bot Status: ˶ᵔ ᵕ ᵔ˶ จบการทำงาน (ครบทุกออเดอร์)", fg_color="#d9f2ff", text_color="#000")

        first_order = get_next_unprocessed_order()
        if first_order is not None:
            processed_orders.add(first_order)
            logger.info(f"Accel Mode เริ่มต้นออเดอร์แรก: {first_order}")
            self.main_app.search_order(first_order, lambda: start_next_cycle())
        else:
            logger.warning("ไม่มีออเดอร์ในไฟล์ Excel ให้ดำเนินการ")
            self.main_app.is_accel_mode_activated.set(False)

    # * ดึงรายการ SN ที่พร้อมใช้งานในสต็อกของ SMCO ทั้งหมดสำหรับ SKU นี้
    def get_available_sns_from_smco(self, driver, sku):
        """
        ดึงรายการ SN ที่พร้อมใช้งานในสต็อกของ SMCO ทั้งหมดสำหรับ SKU นี้
        """
        try:
            import re

            from loguru import logger

            # 1. เตรียม Cookies และ Origin จาก Browser
            cookies = self.main_app.bot.get_cookies_from_driver()
            current_url = driver.current_url
            matched_str = re.search(r'\/[A-z].*', current_url).group()
            origin = current_url.replace(matched_str, '')

            # 2. ค้นหา Product ID จาก SKU
            resp_prod = self.main_app.smco_api.get_product_info(
                origin, sku, cookies)
            product_data = resp_prod.json()

            if not product_data or len(product_data) == 0:
                logger.warning(f"ไม่พบข้อมูลสินค้าสำหรับ SKU: {sku}")
                return []

            product_id = product_data[0].get(
                'productId') or product_data[0].get('id')
            master_id = 180
            parent_id = 441

            if not product_id:
                return []

            # 3. ค้นหา Serial List จาก Product ID
            resp_sn = self.main_app.smco_api.get_serial_list(
                origin, product_id, master_id, parent_id, cookies
            )
            sn_list_data = resp_sn.json().get('data', [])

            # ดึงเฉพาะ serialNo ของตัวที่พร้อมใช้งาน
            found_sns = [str(item.get('serialNo')).strip()
                         for item in sn_list_data if item.get('serialNo')]
            logger.debug(
                f"SMCO API ส่งกลับมารวม {len(found_sns)} รายการสำหรับ product {product_id}")
            return found_sns

        except Exception as e:
            from loguru import logger
            logger.error(f"Error while fetching available SNs via API: {e}")
            return "API_ERROR"

    # * ตรวจสอบว่า SN นั้นมีอยู่ในระบบ SMCO จริงหรือไม่ (รักษา signature เดิมไว้เผื่อใช้ร่วมกับส่วนอื่น)
    def is_sn_in_smco(self, driver, sku, sn_to_check):
        """
        ตรวจสอบ SN ผ่าน API ว่ามีในสต็อกของ SMCO จริงไหม
        """
        res = self.get_available_sns_from_smco(driver, sku)
        if res == "API_ERROR":
            return "API_ERROR"
        return sn_to_check in res

    def _filter_invalid_sns(self, driver, current_sku):
        logger.info(
            f"จำนวนครั้งที่ใช้งานไม่ได้ของ SKU {current_sku} เกิน 2 ครั้ง (> 2) จะดึงข้อมูลสต็อกของ SKU นี้จาก SMCO...")
        available_smco_sns = self.get_available_sns_from_smco(driver, current_sku)
        if available_smco_sns != "API_ERROR":
            logger.info(f"ดึงข้อมูลสำเร็จ: พบ SN ที่ใช้งานได้ใน SMCO ทั้งหมด {len(available_smco_sns)} รายการ")
            current_candidate_sns = self.obj_data_from_accel_file.get(current_sku, [])
            sns_to_remove = [sn for sn in current_candidate_sns if sn not in available_smco_sns]

            if sns_to_remove:
                logger.info(
                    f"พบ SN ใน Excel ที่ไม่มีในสต็อกของ SMCO {len(sns_to_remove)} ตัว: {sns_to_remove} จะทำการตัดออก...")
                self.deduct_accel_file_data(
                    self.main_app.cus_order,
                    [{'sku': current_sku, 'sn': sn} for sn in sns_to_remove],
                    remove_order=False,
                    update_memory=True
                )
                logger.info(
                    f"อัปเดต Excel และสถานะความทรงจำเรียบร้อยแล้ว คงเหลือ SN ในระบบ: {self.obj_data_from_accel_file.get(current_sku, [])}")
            else:
                logger.info(
                    "SN ทั้งหมดใน Excel สอดคล้องกับสต็อกของ SMCO ไม่มีตัวต้องตัดออก")
        else:
            logger.warning(
                "ไม่สามารถดึงข้อมูลสต็อก SN จาก SMCO API ได้ (API_ERROR)")

    # * ──────────────────────────────────────────────────────────────────────────
    # * Aggregation & Rollback Helpers สำหรับ Accel Mode
    # * ──────────────────────────────────────────────────────────────────────────
    def _aggregate_order_skus(self, items) -> Dict[str, Any]:
        """รวม QTY ของแต่ละ SKU ใน items ทั้งออเดอร์ (รวมถึงการแตกเครื่องหมาย + ในคอมโบ)"""
        correct_func = getattr(self.main_app, 'correct_sku_pattern', None)
        aggregated = {}
        for row in items:
            raw_sku = str(row.get('เลขอ้างอิง SKU (SKU Reference No.)') or row.get('sellerSku') or '').strip()
            try:
                qty = int(row.get('จำนวน', 1))
            except (ValueError, TypeError):
                qty = 1
            item_name = str(row.get('ชื่อสินค้า', '')).strip()

            if correct_func:
                sub_skus = correct_func(raw_sku)
            else:
                sub_skus = [s.strip() for s in raw_sku.replace(" ", "").split("+") if s.strip()]

            if not sub_skus:
                sub_skus = [raw_sku]

            for s in sub_skus:
                s_clean = str(s).strip()
                if not s_clean:
                    continue
                if s_clean not in aggregated:
                    aggregated[s_clean] = {
                        'qty': 0,
                        'item_name': item_name,
                        'original_skus': set()
                    }
                aggregated[s_clean]['qty'] += qty
                aggregated[s_clean]['original_skus'].add(raw_sku)
        return aggregated

    def restore_uncommitted_serials(self):
        """คืน SN ที่ผ่านการ verify ในรอบที่พัง/abort กลับเข้า obj_data_from_accel_file เพื่อไม่ให้เสีย SN ไปฟรี"""
        from loguru import logger
        if hasattr(self, 'used_serials') and self.used_serials:
            for item in self.used_serials:
                sku = item.get('sku')
                sn = item.get('sn')
                if sku and sn and sku in self.obj_data_from_accel_file:
                    if sn not in self.obj_data_from_accel_file[sku]:
                        self.obj_data_from_accel_file[sku].insert(0, sn)
                        logger.info(f"คืน SN {sn} (SKU: {sku}) กลับเข้าหน่วยความจำเนื่องจากคำสั่งซื้อยังไม่เสร็จสมบูรณ์")
            self.used_serials = []

    def _safe_close_modal(self, driver):
        """ปิด Modal การกรอก SN บนหน้าเว็บ SMCO อย่างปลอดภัย"""
        from selenium.webdriver.common.by import By
        try:
            close_btns = driver.find_elements(
                By.XPATH,
                "//button[@class='btn smco-btn-cancel-pos' and @ng-click='exitInsertSerial()']"
            )
            if not close_btns:
                close_btns = driver.find_elements(
                    By.XPATH,
                    "//button[@ng-click='exitInsertSerial()' or @data-dismiss='modal' or @class='close' or text()='ยกเลิก']"
                )
            for cb in close_btns:
                if cb.is_displayed():
                    driver.execute_script("arguments[0].click();", cb)
                    time.sleep(0.5)
                    break
        except Exception as close_err:
            print(f"Error closing modal: {close_err}")

    def _adjust_qty_down(self, driver, sku, target_qty, operation_thread):
        """ปรับลดจำนวนสินค้า SKU บนหน้าเว็บ SMCO ให้เท่ากับ target_qty"""
        from selenium.webdriver.common.by import By
        print(f"กำลังตรวจสอบและปรับลดจำนวนสินค้า SKU: {sku} ให้เท่ากับ {target_qty}")
        for attempt in range(10):
            if operation_thread.is_set():
                break
            try:
                sku_elements = driver.find_elements(
                    By.XPATH,
                    "//span[(contains(@ng-click, 'productNameChangeChk(x)')) and not(contains(@class, 'ng-hide'))]//u")
                target_idx = None
                for idx, elem in enumerate(sku_elements):
                    if elem.text.strip().lower() == sku.strip().lower() or sku.strip().lower() in elem.text.strip().lower():
                        target_idx = idx
                        break

                if target_idx is None:
                    break

                current_qty_elements = driver.find_elements(
                    By.XPATH, "//span[@class='col-sm-4 ng-binding' and not(contains(@class, 'ng-hide'))]"
                )
                if target_idx >= len(current_qty_elements):
                    break

                current_qty = int(current_qty_elements[target_idx].text.strip())
                if current_qty <= target_qty:
                    break

                decrease_buttons = driver.find_elements(
                    By.XPATH, "//button[@ng-click='incrementMainQty(false, x)' and not(contains(@class, 'ng-hide'))]"
                )
                if target_idx >= len(decrease_buttons):
                    break

                driver.execute_script("arguments[0].click();", decrease_buttons[target_idx])
                time.sleep(0.5)
            except Exception as e:
                print(f"เกิดข้อผิดพลาดระหว่างปรับลดจำนวน: {e}")
                time.sleep(0.5)

    # * ──────────────────────────────────────────────────────────────────────────
    # * FLOW 1: ยิง SN ผ่านช่องค้นหาบน (Inline Flow) สำหรับ QTY == 1
    # * ──────────────────────────────────────────────────────────────────────────
    def _fill_single_sku_inline(self, driver, operation_thread, target_sku, matched_col, item_name, sku_input_selectors):
        from loguru import logger
        from selenium.webdriver.common.by import By
        from selenium.webdriver.common.keys import Keys

        sku_fail_count = 0
        while not operation_thread.is_set():
            candidates = self.obj_data_from_accel_file.get(matched_col, [])
            if not candidates:
                logger.warning(f"ไม่มี SN เหลือใน Excel สำหรับ SKU: {target_sku} ({matched_col})")
                if self.main_app.is_auto_invoice_mode.get():
                    self.sn_shortage.append({
                        'sku': target_sku,
                        'item_name': item_name,
                        'ordered': 1,
                        'got': 0,
                        'short': 1,
                    })
                    return False
                else:
                    msg = f"⚠️ [Manual Mode] จำนวน SN ในไฟล์ Excel ไม่พอสำหรับ SKU: {target_sku} (ต้องการ 1 ขาด 1) กรุณากรอกต่อในหน้าจอ"
                    logger.warning(msg)
                    self.main_app.update_log(msg)
                    if hasattr(self.main_app, 'display_bot_status_label'):
                        self.main_app.display_bot_status_label.configure(
                            text="Bot Status: Your Turn", fg_color="#21ff29", text_color="#000")
                    return False

            candidate_sn = candidates[0]
            logger.info(f"ลองใช้งาน SN จาก Excel: {candidate_sn} สำหรับ SKU: {target_sku}")

            skuInput = None
            while not operation_thread.is_set():
                for sel in sku_input_selectors:
                    try:
                        el = driver.find_element(By.XPATH, sel)
                        if el.is_displayed():
                            skuInput = el
                            break
                    except Exception:
                        pass
                if skuInput is not None:
                    break
                time.sleep(0.5)

            if skuInput is None:
                logger.error(f"ไม่พบช่อง Input SKU บนหน้าเว็บ SMCO")
                return False

            skuInput.clear()
            attempts = 10
            while attempts > 0:
                try:
                    skuInput.send_keys(candidate_sn)
                    break
                except Exception:
                    time.sleep(0.5)
                    attempts -= 1
            else:
                logger.error('sku input in smco cannot be interacted with')
                if hasattr(self.main_app, 'is_auto_invoice_mode') and self.main_app.is_auto_invoice_mode.get():
                    raise ValueError('sku input in smco cannot be interacted with')
                else:
                    self.main_app.update_log(
                        "⚠️ ไม่สามารถพิมพ์ลงช่อง Input SKU บนหน้าเว็บ SMCO ได้ (ให้จัดการเอง)")
                    return False

            skuInput.send_keys(Keys.ENTER)

            sku_elem_xpath = f"//span[@ng-click='productNameChangeChk(x)']/a/u[text()='{target_sku}']"
            check_btn_xpath = "//i[contains(@class, 'fa-check-square-o') or contains(@class, 'fa-check-square')]"

            wait_timeout = 30
            start_wait = time.time()
            check_btn = None
            found_mode = None
            target_red_btn = None

            while (time.time() - start_wait) < wait_timeout and not operation_thread.is_set():
                try:
                    check_btn = driver.find_element(By.XPATH, check_btn_xpath)
                    if check_btn.is_displayed():
                        found_mode = 'inline_check'
                        break
                except Exception:
                    pass

                elapsed = time.time() - start_wait
                if elapsed > 15:
                    try:
                        sku_elems = driver.find_elements(
                            By.XPATH,
                            "//span[(contains(@ng-click, 'productNameChangeChk(x)')) and not(contains(@class, 'ng-hide'))]//u"
                        )
                        serial_btns = driver.find_elements(
                            By.XPATH,
                            "//button[contains(@class, 'btn-serial btn btn-sm btn-outline')]"
                        )
                        for idx, s_el in enumerate(sku_elems):
                            s_text = s_el.text.strip().lower()
                            if target_sku.lower() in s_text or s_text in target_sku.lower():
                                if idx < len(serial_btns):
                                    btn = serial_btns[idx]
                                    btn_class = btn.get_attribute('class') or ''
                                    if 'ng-redalert' in btn_class or 'btn-danger' in btn_class:
                                        target_red_btn = btn
                                        found_mode = 'redalert_modal'
                                        break
                    except Exception:
                        pass
                time.sleep(0.5)

            if found_mode == 'redalert_modal' and target_red_btn:
                return self._fill_multi_sku_modal(driver, operation_thread, target_sku, matched_col, 1, item_name, sku_input_selectors)

            if found_mode != 'inline_check' or not check_btn:
                logger.error(f"หมดเวลารอปุ่มยืนยัน SN สำหรับ {candidate_sn}")
                self.deduct_accel_file_data(
                    self.main_app.cus_order, [{'sku': matched_col, 'sn': candidate_sn}],
                    remove_order=False, update_memory=False)
                if candidate_sn in self.obj_data_from_accel_file[matched_col]:
                    self.obj_data_from_accel_file[matched_col].remove(candidate_sn)
                sku_fail_count += 1
                if sku_fail_count > 2:
                    self._filter_invalid_sns(driver, matched_col)
                continue

            try:
                self.main_app.bot.network_capture.clear_logs()
            except Exception:
                pass

            try:
                driver.execute_script("arguments[0].click();", check_btn)
            except Exception:
                check_btn.click()

            response = self.main_app.bot.network_capture.capture_response(
                'verifySerialFullBill.htm', max_attempts=40, wait_interval=0.5
            )

            is_invalid = False
            reasons = []
            if response is not None:
                if isinstance(response, list):
                    for item in response:
                        if isinstance(item, dict) and ('reasonNameEn' in item or 'reasonNameTh' in item):
                            is_invalid = True
                            reasons.append(item.get('reasonNameEn') or item.get('reasonNameTh') or 'Unknown Reason')
                elif isinstance(response, dict) and ('reasonNameEn' in response or 'reasonNameTh' in response):
                    is_invalid = True
                    reasons.append(response.get('reasonNameEn') or response.get('reasonNameTh') or 'Unknown Reason')

            button_disappeared = False
            for _ in range(10):
                try:
                    btn = driver.find_element(By.XPATH, check_btn_xpath)
                    if not btn.is_displayed():
                        button_disappeared = True
                        break
                except Exception:
                    button_disappeared = True
                    break
                time.sleep(0.5)

            if is_invalid or not button_disappeared:
                logger.warning(f"SN {candidate_sn} ใช้งานไม่ได้! ({reasons if is_invalid else 'ปุ่มไม่หายไป'})")
                try:
                    swal_ok = driver.find_element(By.XPATH, "//button[@class='swal2-confirm styled' and (text()='OK' or text()='ตกลง')]")
                    if swal_ok.is_displayed():
                        swal_ok.click()
                except Exception:
                    pass
                try:
                    alert = driver.switch_to.alert
                    alert.accept()
                except Exception:
                    pass

                # ลบรายการที่พังออกจากตะกร้า
                try:
                    sku_elements = driver.find_elements(
                        By.XPATH,
                        "//span[(contains(@ng-click, 'productNameChangeChk(x)')) and not(contains(@class, 'ng-hide'))]//u"
                    )
                    t_idx = None
                    for idx, elem in enumerate(sku_elements):
                        t_text = elem.text.strip().lower()
                        if target_sku.lower() in t_text or t_text in target_sku.lower():
                            t_idx = idx
                            break
                    delete_buttons = driver.find_elements(By.XPATH, "//button[@class='btn btn-danger btn-sm ng-scope']")
                    if t_idx is not None and t_idx < len(delete_buttons):
                        driver.execute_script("arguments[0].click();", delete_buttons[t_idx])
                except Exception as del_e:
                    logger.warning(f"ลบรายการสินค้าที่พังล้มเหลว: {del_e}")

                self.deduct_accel_file_data(
                    self.main_app.cus_order, [{'sku': matched_col, 'sn': candidate_sn}],
                    remove_order=False, update_memory=False
                )
                if candidate_sn in self.obj_data_from_accel_file[matched_col]:
                    self.obj_data_from_accel_file[matched_col].remove(candidate_sn)
                sku_fail_count += 1
                if sku_fail_count > 2:
                    self._filter_invalid_sns(driver, matched_col)
                time.sleep(1.0)
            else:
                logger.info(f"SN {candidate_sn} ใช้งานได้สำเร็จ!")
                self.used_serials.append({'sku': matched_col, 'sn': candidate_sn})
                if candidate_sn in self.obj_data_from_accel_file[matched_col]:
                    self.obj_data_from_accel_file[matched_col].remove(candidate_sn)
                time.sleep(1.0)
                return True
        return False

    # * ──────────────────────────────────────────────────────────────────────────
    # * FLOW 2: จัดการผ่านปุ่ม Serial แดงและ Modal สำหรับ QTY > 1
    # * ──────────────────────────────────────────────────────────────────────────
    def _fill_multi_sku_modal(self, driver, operation_thread, target_sku, matched_col, target_qty, item_name, sku_input_selectors):
        from loguru import logger
        from selenium.webdriver.common.by import By
        from selenium.webdriver.common.keys import Keys

        logger.info(f"เริ่มกระบวนการ Modal สำหรับ SKU: {target_sku} จำนวน: {target_qty}")

        # 1. ตรวจสอบว่าสินค้าอยู่ในตะกร้าแล้วหรือไม่ หากยังไม่มีให้แอดด้วย target_qty
        sku_elements = driver.find_elements(
            By.XPATH,
            "//span[(contains(@ng-click, 'productNameChangeChk(x)')) and not(contains(@class, 'ng-hide'))]//u"
        )
        already_in_cart = False
        for el in sku_elements:
            t_text = str(getattr(el, 'text', '') or '').strip().lower()
            if target_sku.lower() in t_text or t_text in target_sku.lower():
                already_in_cart = True
                break

        if not already_in_cart:
            logger.info(f"แอดสินค้า {target_sku} จำนวน {target_qty} ชิ้น เข้าสู่ตะกร้า POS...")
            if hasattr(self.main_app, 'bot') and hasattr(self.main_app.bot, 'AutoAddProduct'):
                self.main_app.bot.AutoAddProduct.auto_add_product([target_sku], qty=target_qty)
            else:
                sku_qty_elements = driver.find_elements(
                    By.XPATH, "//input[@style='text-align:center;' and @ng-model='modelAddOn.productQty']")
                if sku_qty_elements:
                    driver.execute_script(
                        "angular.element(arguments[0]).val(arguments[1]).triggerHandler('input')",
                        sku_qty_elements[0], target_qty)
                sku_inp = None
                for sel in sku_input_selectors:
                    try:
                        el = driver.find_element(By.XPATH, sel)
                        if el.is_displayed():
                            sku_inp = el
                            break
                    except Exception:
                        pass
                if sku_inp:
                    sku_inp.clear()
                    time.sleep(0.2)
                    sku_inp.send_keys(target_sku)
                    sku_inp.send_keys(Keys.ENTER)
            time.sleep(1.0)

        # 2. รอแถวสินค้าและปุ่ม Serial (หน่วงเวลารอให้สถานะปุ่มสีแดง ng-redalert พร้อมใช้งาน)
        start_find = time.time()
        target_serial_btn = None
        while (time.time() - start_find) < 15 and not operation_thread.is_set():
            sku_elems = driver.find_elements(
                By.XPATH,
                "//span[(contains(@ng-click, 'productNameChangeChk(x)')) and not(contains(@class, 'ng-hide'))]//u"
            )
            for idx, s_el in enumerate(sku_elems):
                s_text = str(getattr(s_el, 'text', '') or '').strip().lower()
                if target_sku.lower() in s_text or s_text in target_sku.lower():
                    # วิธีที่ 1: หาปุ่ม Serial ใน panel แถวเดียวกันของ SKU นี้โดยตรง (แม่นยำที่สุด)
                    try:
                        panel = s_el.find_element(
                            By.XPATH,
                            "./ancestor::div[contains(@class, 'panel')][1]"
                        )
                        p_btns = panel.find_elements(
                            By.XPATH,
                            "//button[contains(@class, 'btn-serial') and contains(@class, 'ng-redalert')]"
                        )
                        if p_btns:
                            target_serial_btn = p_btns[0]
                            break
                    except Exception:
                        pass

                    # วิธีที่ 2 (Fallback): ค้นหาปุ่ม serial ทั้งหมดแล้ว map ตาม index แถว
                    all_serial_btns = driver.find_elements(
                        By.XPATH,
                        "//button[contains(@class, 'btn-serial') and contains(@class, 'ng-redalert')]"
                    )
                    if idx < len(all_serial_btns):
                        target_serial_btn = all_serial_btns[idx]
                        break

            if target_serial_btn is not None:
                # ตรวจสอบว่าปุ่มเป็นสีแดง (ng-redalert) หรือหน่วงเวลารอจนพร้อม
                try:
                    btn_class = target_serial_btn.get_attribute("class") or ""
                except Exception:
                    # element stale -> ค้นปุ่มใหม่ในรอบถัดไป
                    target_serial_btn = None
                    time.sleep(0.5)
                    continue
                if "ng-redalert" in btn_class or (time.time() - start_find) > 2.0:
                    break
            time.sleep(0.5)

        if target_serial_btn is None:
            logger.error(f"ไม่พบปุ่ม Serial สำหรับ SKU {target_sku} บนหน้าเว็บ SMCO")
            return False

        # หน่วงเวลาเล็กน้อยให้ Angular settle สถานะปุ่มให้สมบูรณ์และเลื่อนจอมาที่ปุ่ม
        time.sleep(0.6)
        try:
            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", target_serial_btn)
        except Exception:
            pass
        time.sleep(0.2)

        # 3. คลิกปุ่ม Serial เพื่อเปิด Modal พร้อมระบบ Retry หาก Modal ยังไม่แสดงจริงบนหน้าจอ
        logger.info(f"คลิกปุ่ม Serial เพื่อเปิด Modal สำหรับ SKU {target_sku}...")
        modal_opened = False
        m_wait = time.time()
        while (time.time() - m_wait) < 15 and not operation_thread.is_set():
            # ตรวจสอบว่า Modal เปิดอยู่จริงบนหน้าจอ (is_displayed == True)
            try:
                modal_inputs = driver.find_elements(By.XPATH, "//input[contains(@ng-model, 'element.serialNo')]")
                v_btns = driver.find_elements(By.XPATH, "//button[@id='_verifyInsertSerial']")
                is_visible_inputs = any(inp.is_displayed() for inp in modal_inputs) if modal_inputs else False
                is_visible_verify = any(btn.is_displayed() for btn in v_btns) if v_btns else False
            except Exception:
                # element stale ระหว่าง render -> ตรวจใหม่ในรอบถัดไป
                is_visible_inputs = False
                is_visible_verify = False

            if is_visible_inputs or is_visible_verify:
                modal_opened = True
                logger.info(f"Modal กรอก SN สำหรับ SKU {target_sku} เปิดแสดงผลสำเร็จแล้ว")
                break

            # หาก Modal ยังไม่แสดง ให้ลองคลิกปุ่ม Serial ซ้ำ (Selenium click / JS click)
            try:
                target_serial_btn.click()
            except Exception:
                try:
                    driver.execute_script("arguments[0].click();", target_serial_btn)
                except Exception:
                    pass

            time.sleep(0.8)

        if not modal_opened:
            logger.error(f"ไม่สามารถเปิด Modal กรอก SN สำหรับ SKU {target_sku} ได้")
            return False

        modal_filled_sns = []
        sku_fail_count = 0

        while not operation_thread.is_set():
            # * ══════════════════════════════════════════════════════════
            # * [LOOP 1] ลูปการกรอก: กรอก SN ทีละช่องจนครบตามจำนวน QTY (target_qty)
            # * ══════════════════════════════════════════════════════════
            while len(modal_filled_sns) < target_qty and not operation_thread.is_set():
                candidates = self.obj_data_from_accel_file.get(matched_col, [])
                avail_candidates = [s for s in candidates if s not in modal_filled_sns]
                needed_count = target_qty - len(modal_filled_sns)

                if len(avail_candidates) < needed_count:
                    logger.warning(
                        f"ไม่มี SN ใน Excel พอสำหรับ SKU: {target_sku} (ต้องการ {needed_count} แต่เหลือ {len(avail_candidates)})"
                    )
                    if self.main_app.is_auto_invoice_mode.get():
                        self._safe_close_modal(driver)
                        self.sn_shortage.append({
                            'sku': target_sku,
                            'item_name': item_name,
                            'ordered': target_qty,
                            'got': len(modal_filled_sns),
                            'short': needed_count
                        })
                        return False
                    else:
                        self._safe_close_modal(driver)
                        msg = f"⚠️ [Manual Mode] จำนวน SN ในไฟล์ไม่พอสำหรับ SKU: {target_sku} (ต้องการ {target_qty} ขาด {needed_count}) กรุณากรอกต่อในหน้าจอ"
                        logger.warning(msg)
                        self.main_app.update_log(msg)
                        if hasattr(self.main_app, 'display_bot_status_label'):
                            self.main_app.display_bot_status_label.configure(
                                text="Your Turn", text_color="#F39C12")
                        if operation_thread:
                            operation_thread.set()
                        return False

                # ค้นหาช่อง input ว่าง (ng-empty) บน Modal
                empty_inputs = []
                for _ in range(12):  # รอสูงสุดประมาณ 3.5 วินาที เผื่อ Angular กำลัง render แถวใหม่
                    try:
                        empty_inputs = driver.find_elements(
                            By.XPATH,
                            "//input[contains(@ng-model, 'element.serialNo') and contains(@class, 'ng-empty')]"
                        )
                        empty_inputs = [inp for inp in empty_inputs if inp.is_displayed()]
                    except Exception:
                        # element stale ระหว่าง render -> ค้นใหม่ในรอบถัดไป
                        empty_inputs = []
                    if empty_inputs:
                        break
                    time.sleep(0.3)

                if not empty_inputs:
                    logger.warning(f"ไม่พบช่อง input ว่างสำหรับกรอก SN ลำดับที่ {len(modal_filled_sns) + 1}/{target_qty} บน Modal")
                    break

                # กรอก SN ช่องปัจจุบัน
                inp = empty_inputs[0]
                next_sn = avail_candidates[0]
                try:
                    inp.clear()
                    inp.send_keys(next_sn)
                    inp.send_keys(Keys.ENTER)
                    modal_filled_sns.append(next_sn)
                    logger.info(f"กรอก SN [{next_sn}] ช่องที่ {len(modal_filled_sns)}/{target_qty} สำเร็จ")
                    time.sleep(0.4)  # รอให้ Angular ประมวลผลและสร้างแถวถัดไป
                except Exception as inp_err:
                    logger.warning(f"ข้อผิดพลาดขณะกรอก SN {next_sn}: {inp_err}")
                    time.sleep(0.5)

            if len(modal_filled_sns) < target_qty:
                if operation_thread.is_set():
                    break
                logger.warning(f"กรอก SN ได้เพียง {len(modal_filled_sns)}/{target_qty} ตัว ไม่ครบตามจำนวนที่ต้องการ วนค้นหาช่องกรอกใหม่...")
                # หาก Modal ไม่ได้เปิดอยู่บนหน้าจอจริง ให้ลองคลิกเปิดใหม่
                try:
                    modal_inps = driver.find_elements(By.XPATH, "//input[contains(@ng-model, 'element.serialNo')]")
                    modal_visible = any(inp.is_displayed() for inp in modal_inps) if modal_inps else False
                except Exception:
                    modal_visible = False
                if not modal_visible:
                    logger.warning(f"Modal กรอก SN ไม่ได้แสดงผลบนหน้าจอ พยายามคลิกปุ่ม Serial ใหม่...")
                    try:
                        target_serial_btn.click()
                    except Exception:
                        try:
                            driver.execute_script("arguments[0].click();", target_serial_btn)
                        except Exception:
                            pass
                    time.sleep(1.0)
                continue

            logger.info(f"กรอก SN ครบตามจำนวน QTY ({len(modal_filled_sns)}/{target_qty}) เรียบร้อยแล้ว -> เข้าสู่ Loop ตรวจสอบยืนยัน")

            # * ══════════════════════════════════════════════════════════
            # * [LOOP 2] ลูปการตรวจสอบ: ตรวจสอบยืนยัน หรือ Reject/Void
            # * ══════════════════════════════════════════════════════════
            # 1. รอจนกว่าปุ่ม Verify (_verifyInsertSerial) จะปลดล็อค disabled แล้วกดคลิก
            v_wait_start = time.time()
            verify_ready = False
            while (time.time() - v_wait_start) < 10 and not operation_thread.is_set():
                try:
                    v_btns = driver.find_elements(By.XPATH, "//button[@id='_verifyInsertSerial']")
                    if v_btns and v_btns[0].is_displayed():
                        v_dis = v_btns[0].get_attribute("disabled")
                        if (v_dis is None or v_dis not in ["true", "disabled"]) and v_btns[0].is_enabled():
                            verify_ready = True
                            break
                except Exception:
                    # element stale ระหว่าง Angular re-render -> ค้น element ใหม่ในรอบถัดไป
                    pass
                time.sleep(0.3)

            logger.info("กำลังกดปุ่มยืนยัน SN ใน Modal (_verifyInsertSerial)...")
            try:
                verify_btn = driver.find_element(By.XPATH, "//button[@id='_verifyInsertSerial']")
                driver.execute_script("arguments[0].click();", verify_btn)
            except Exception as v_err:
                logger.warning(f"กดปุ่ม _verifyInsertSerial ล้มเหลว: {v_err}")

            # 2. รอตรวจสอบผลลัพธ์หลัง Verify (แยก 2 ทางเลือก: OK ปลดล็อค หรือ มีแถวสีแดง)
            #    แถวสีแดงต้องคงอยู่ต่อเนื่อง red_stable_seconds วินาที จึงจะถือว่า fail จริง
            #    (กัน Angular วาดแถวสีแดงชั่วคราวหลังกด Verify แย่งเส้นทางไปจากปุ่ม OK)
            start_v_wait = time.time()
            v_timeout = 20
            red_stable_seconds = 3.0
            is_ok_ready = False
            has_red_rows = False
            red_since = None

            while (time.time() - start_v_wait) < v_timeout and not operation_thread.is_set():
                time.sleep(0.5)
                try:
                    ok_btns = driver.find_elements(
                        By.XPATH,
                        "//button[contains(@class, 'btn-success') and @id='_okInsertSerial']"
                    )
                    if ok_btns and ok_btns[0].is_displayed():
                        btn_dis = ok_btns[0].get_attribute("disabled")
                        if (btn_dis is None or btn_dis not in ["true", "disabled"]) and ok_btns[0].is_enabled():
                            is_ok_ready = True
                            break
                except Exception:
                    # element stale -> ค้นใหม่ในรอบถัดไป
                    pass

                try:
                    red_rows = driver.find_elements(
                        By.XPATH,
                        "//tr[contains(@class, 'ng-scope') and (contains(@class, 'font-color-secondary-red') or .//p[contains(@class, 'font-color-secondary-red') and normalize-space()!=''])]"
                    )
                except Exception:
                    red_rows = []

                if red_rows:
                    if red_since is None:
                        red_since = time.time()
                    elif (time.time() - red_since) >= red_stable_seconds:
                        has_red_rows = True
                        break
                else:
                    red_since = None

            # Buffer sleep เพื่อให้ DOM และสถานะปุ่มเสถียร
            time.sleep(1.0)

            # ทางเลือกที่ 1: ผ่านทั้งหมด ปุ่ม OK ปลดล็อค
            if is_ok_ready:
                logger.info(f"ปุ่ม OK พร้อมใช้งาน ยืนยัน SN ทั้ง {len(modal_filled_sns)} ตัวสำเร็จ!")
                ok_clicked = False
                for ok_attempt in range(3):
                    try:
                        ok_btn = driver.find_element(
                            By.XPATH,
                            "//button[contains(@class, 'btn-success') and @id='_okInsertSerial']"
                        )
                        driver.execute_script("arguments[0].click();", ok_btn)
                        ok_clicked = True
                        break
                    except Exception as ok_err:
                        logger.warning(f"กดปุ่ม _okInsertSerial ล้มเหลว (รอบ {ok_attempt + 1}/3): {ok_err}")
                        time.sleep(0.5)
                if not ok_clicked:
                    # ค้น element ใหม่ไม่สำเร็จ -> วนลูปไปรอและกด OK ใหม่ ห้าม raise ทิ้งไว้
                    continue
                time.sleep(1.0)

                for passed_sn in modal_filled_sns:
                    self.used_serials.append({'sku': matched_col, 'sn': passed_sn})
                    if passed_sn in self.obj_data_from_accel_file.get(matched_col, []):
                        self.obj_data_from_accel_file[matched_col].remove(passed_sn)
                return True

            # ทางเลือกที่ 2: มีแถวไม่ผ่าน (font-color-secondary-red) ปุ่ม OK ยัง disabled
            else:
                red_row_xpath = (
                    "//tr[contains(@class, 'ng-scope') and "
                    "(contains(@class, 'font-color-secondary-red') or "
                    ".//p[contains(@class, 'font-color-secondary-red') and normalize-space()!=''])]"
                )
                try:
                    failed_rows = driver.find_elements(By.XPATH, red_row_xpath)
                except Exception:
                    failed_rows = []

                if not failed_rows:
                    logger.warning("ไม่พบแถวที่เป็น font-color-secondary-red และปุ่ม OK ยังไม่พร้อม วนตรวจสอบใหม่...")
                    continue

                logger.warning(f"พบแถวที่เช็ค SN ไม่ผ่านจำนวน {len(failed_rows)} แถว")
                failed_sns_to_remove = []
                failed_row_count = len(failed_rows)

                # วนตาม index แล้วค้นแถวใหม่ทุกครั้ง: Angular re-render หลังติ๊ก checkbox
                # ทำให้ element เดิม stale (StaleElementReferenceException) ห้ามถือ ref ข้ามรอบ
                for row_idx in range(failed_row_count):
                    if operation_thread.is_set():
                        break
                    sn_val = ""
                    row_handled = False
                    for row_attempt in range(3):
                        try:
                            fresh_rows = driver.find_elements(By.XPATH, red_row_xpath)
                            if row_idx >= len(fresh_rows):
                                break
                            r = fresh_rows[row_idx]

                            # 1. อ่านค่า SN จากแถวที่ไม่ผ่านโดยตรง
                            p_sn = r.find_elements(
                                By.XPATH,
                                ".//td[.//input[contains(@ng-model, 'element.serialNo')]]//p[normalize-space()!='']"
                            )
                            if p_sn:
                                sn_val = p_sn[0].text.strip()
                            else:
                                inp_sn = r.find_elements(
                                    By.XPATH, ".//input[contains(@ng-model, 'element.serialNo')]")
                                if inp_sn:
                                    sn_val = (inp_sn[0].get_attribute("value") or "").strip()

                            # 2. ติ๊ก Checkbox เฉพาะแถวนี้ (ค้น element ใหม่ก่อนคลิกเสมอ)
                            cb_elems = r.find_elements(By.XPATH, ".//input[@ng-model='element.checkBox']")
                            if cb_elems:
                                cb = cb_elems[0]
                                if not cb.is_selected():
                                    driver.execute_script("arguments[0].click();", cb)
                                    time.sleep(0.2)
                            row_handled = True
                            break
                        except Exception as cb_err:
                            logger.warning(
                                f"ติ๊ก Checkbox แถวสีแดงผิดพลาด (แถว {row_idx + 1}/{failed_row_count}, "
                                f"รอบ {row_attempt + 1}/3): {cb_err}")
                            time.sleep(0.4)

                    if not row_handled:
                        # ห้ามตัด SN ออกจาก Excel ถ้ายังติ๊ก checkbox ไม่สำเร็จ
                        # (ไม่งั้นแถวแดงค้างใน Modal แต่ SN หายจากไฟล์ -> วนไม่จบ)
                        logger.warning(f"ข้ามแถวสีแดง {row_idx + 1}/{failed_row_count} ไปก่อน (element ยังไม่เสถียร)")
                        continue

                    if sn_val:
                        failed_sns_to_remove.append(sn_val)
                        logger.warning(f"แถวสีแดงไม่ผ่าน ตรวจพบ SN: '{sn_val}'")

                # 3. ลบ SN เสียออกจาก Excel และหน่วยความจำ
                for failed_sn in failed_sns_to_remove:
                    logger.info(f"ลบ SN {failed_sn} ออกจาก Excel และหน่วยความจำ...")
                    self.deduct_accel_file_data(
                        self.main_app.cus_order,
                        [{'sku': matched_col, 'sn': failed_sn}],
                        remove_order=False,
                        update_memory=False
                    )
                    if failed_sn in self.obj_data_from_accel_file.get(matched_col, []):
                        self.obj_data_from_accel_file[matched_col].remove(failed_sn)
                    if failed_sn in modal_filled_sns:
                        modal_filled_sns.remove(failed_sn)

                # 4. กดปุ่มลบรายการ SN ที่ไม่ผ่าน (_deleteInsertSerial) ผ่าน //div[@class='pull-right']
                logger.info("กำลังกดปุ่มลบรายการ SN ที่ไม่ผ่าน (_deleteInsertSerial)...")
                try:
                    del_btns = driver.find_elements(
                        By.XPATH,
                        "//div[@class='pull-right']/button[@id='_deleteInsertSerial']"
                    )
                    if not del_btns:
                        del_btns = driver.find_elements(
                            By.XPATH,
                            "//div[contains(@class, 'pull-right')]//button[@id='_deleteInsertSerial']"
                        )
                    if not del_btns:
                        del_btns = driver.find_elements(By.XPATH, "//button[@id='_deleteInsertSerial']")

                    del_clicked = False
                    for d_btn in del_btns:
                        if d_btn.is_displayed():
                            span_elems = d_btn.find_elements(By.XPATH, ".//span")
                            if span_elems:
                                driver.execute_script("arguments[0].click();", span_elems[0])
                            else:
                                driver.execute_script("arguments[0].click();", d_btn)
                            del_clicked = True
                            break

                    if not del_clicked and del_btns:
                        driver.execute_script("arguments[0].click();", del_btns[0])
                except Exception as del_err:
                    logger.warning(f"ไม่สามารถคลิกปุ่ม _deleteInsertSerial ได้: {del_err}")

                time.sleep(1.0)

                sku_fail_count += len(failed_rows)
                if sku_fail_count > 2:
                    self._filter_invalid_sns(driver, matched_col)

        return False

    # * ──────────────────────────────────────────────────────────────────────────
    # * EARLY SN PRE-CHECK: check_sn_sufficiency
    # * ──────────────────────────────────────────────────────────────────────────
    def check_sn_sufficiency(self, ordered_items=None, raise_error=True):
        """
        ตรวจสอบความเพียงพอของ SN ล่วงหน้า (Early Pre-Check) สำหรับรายการสินค้าในออเดอร์
        หากพบว่ามี SKU ใดที่จำนวน SN ใน accel_file น้อยกว่าที่ลูกค้าสั่ง จะคืนค่ารายการที่ขาด
        และหาก raise_error=True จะบันทึก Failed Order และ raise ValueError ทันที เพื่อตัดข้ามออเดอร์ตั้งแต่ต้นทาง
        """
        from loguru import logger

        # ซิงค์ obj_data_from_accel_file จาก accel_df_state ล่าสุดเสมอ
        if hasattr(self, 'accel_df_state') and isinstance(self.accel_df_state, pd.DataFrame) and not self.accel_df_state.empty:
            self.obj_data_from_accel_file = {
                col: [str(x).strip() for x in self.accel_df_state[col].dropna().tolist() if str(x).strip() not in ('nan', '<NA>', 'None', '')]
                for col in self.accel_df_state.columns if pd.notna(col)
            }

        accel_available_skus_list = list(self.obj_data_from_accel_file.keys())
        items = ordered_items if ordered_items is not None else getattr(self.main_app, 'items', [])
        if not items:
            return None

        aggregated_skus = self._aggregate_order_skus(items)
        shortages = []

        for target_sku_key, info in aggregated_skus.items():
            matched_col = None
            for col in accel_available_skus_list:
                if str(col).lower() in target_sku_key.lower() or target_sku_key.lower() in str(col).lower():
                    matched_col = col
                    break

            if not matched_col:
                continue

            available_sns = self.obj_data_from_accel_file.get(matched_col, [])
            available_count = len(available_sns)
            required_qty = info['qty']

            if available_count < required_qty:
                shortages.append({
                    'sku': target_sku_key,
                    'item_name': info.get('item_name', ''),
                    'ordered': required_qty,
                    'got': available_count,
                    'short': required_qty - available_count
                })

        if shortages:
            shortage_lines = []
            for s in shortages:
                label = s['sku']
                item_name = s['item_name']
                if item_name and str(item_name).lower() != 'nan':
                    label += f" ({item_name})"
                shortage_lines.append(
                    f"  • {label}: ลูกค้าสั่ง {s['ordered']} แต่มี SN เหลือ {s['got']} (ขาด {s['short']})")
            
            err_msg = "จำนวน SN ไม่พอ (SN ใน accel file น้อยกว่าจำนวนที่ลูกค้าสั่ง):\n" + "\n".join(shortage_lines)
            
            # บันทึกลง Failed Orders ใน accel file ทันที
            try:
                cur_order = getattr(self.main_app, 'cus_order', '')
                if cur_order:
                    self.record_failed_order(cur_order, err_msg, category="SN_SHORTAGE")
            except Exception as rec_err:
                logger.warning(f"Error recording SN shortage failed order: {rec_err}")

            if raise_error:
                self.main_app.update_log(f"❌ {err_msg}")
                raise ValueError(err_msg)
            return shortages

        return None

    # * ──────────────────────────────────────────────────────────────────────────
    # * MAIN ENTRY POINT: accel_fill_sku
    # * ──────────────────────────────────────────────────────────────────────────
    def accel_fill_sku(self, driver, operation_thread):
        from loguru import logger

        # ซิงค์ obj_data_from_accel_file จาก accel_df_state ล่าสุดเสมอ เพื่อป้องกัน SN หายกรณีรอบก่อนหน้า abort/fail
        if hasattr(self, 'accel_df_state') and isinstance(self.accel_df_state, pd.DataFrame) and not self.accel_df_state.empty:
            self.obj_data_from_accel_file: Dict[str, Any] = {
                col: [str(x).strip() for x in self.accel_df_state[col].dropna().tolist() if str(x).strip() not in ('nan', '<NA>', 'None', '')]
                for col in self.accel_df_state.columns if pd.notna(col)
            }

        accel_available_skus_list = list(self.obj_data_from_accel_file.keys())
        self.used_serials = []
        self.sn_shortage = []

        ordered_product_data_rows = getattr(self.main_app, 'items', [])
        logger.info(f"accel_fill_sku() ตรวจสอบ items = {ordered_product_data_rows}")

        if not ordered_product_data_rows:
            logger.info("No items, return!!")
            return

        # ตรวจสอบความเพียงพอของ SN ล่วงหน้าก่อนเริ่มยิงบน POS
        if hasattr(self.main_app, 'is_auto_invoice_mode') and self.main_app.is_auto_invoice_mode.get():
            self.check_sn_sufficiency(ordered_product_data_rows, raise_error=True)

        # รวม QTY ของแต่ละ SKU ทั้งออเดอร์ (แตกคอมโบ +)
        aggregated_skus = self._aggregate_order_skus(ordered_product_data_rows)
        logger.info(f"accel_fill_sku() ยอดรวม SKU ทั้งออเดอร์ = {aggregated_skus}")

        sku_input_selectors = [
            "//span[contains(@class, 'arFilterBox-')]//input[@name='svalue' and contains(@class, 'arFilterBox-search')]",
            "//input[@name='svalue' and contains(@class, 'arFilterBox-search')]",
            "//input[contains(@class, 'arFilterBox-search')]",
            "//input[@name='svalue']"
        ]

        #/ วน loop ตามจำนวนรายการ sku โดยรวม qty ไว้แล้ว มันคือการ aggregate sku นั่นเอง
        for target_sku_key, info in aggregated_skus.items():
            if operation_thread.is_set():
                break

            matched_col = None
            for col in accel_available_skus_list:
                if str(col).lower() in target_sku_key.lower() or target_sku_key.lower() in str(col).lower():
                    matched_col = col
                    break

            if not matched_col:
                logger.info(f"SKU {target_sku_key} ไม่มีใน accel_file (ไม่ใช่สินค้าที่มี SN ในไฟล์ ข้ามไปให้ ProductManager จัดการ)")
                if hasattr(self.main_app, 'is_auto_invoice_mode') and not self.main_app.is_auto_invoice_mode.get():
                    self.main_app.update_log(
                        f"ℹ️ SKU {target_sku_key} ไม่มีในไฟล์ Accel ข้ามไป")
                continue

            target_qty = info['qty']
            item_name = info['item_name']
            logger.info(f"กำลังจัดการ SKU {target_sku_key} (คอลัมน์ใน Excel: {matched_col}) ต้องการ QTY = {target_qty}")

            if target_qty == 1:
                # ยิงช่องบน inline ตามเดิม
                self._fill_single_sku_inline(
                    driver, operation_thread, target_sku_key, matched_col, item_name, sku_input_selectors
                )
            else:
                # QTY > 1 ใช้ปุ่ม Serial แดงและ Modal
                self._fill_multi_sku_modal(
                    driver, operation_thread, target_sku_key, matched_col, target_qty, item_name, sku_input_selectors
                )

        # ตรวจสอบการ fail เมื่อ SN ไม่พอในโหมด auto_inv
        if self.sn_shortage and self.main_app.is_auto_invoice_mode.get() and not operation_thread.is_set():
            # คืน SN ที่ผ่านแล้วกลับเข้าหน่วยความจำเพื่อไม่ให้สูญหาย
            self.restore_uncommitted_serials()
            shortage_lines = []
            for s in self.sn_shortage:
                label = s['sku']
                item_name = s['item_name']
                if item_name and item_name.lower() != 'nan':
                    label += f" ({item_name})"
                shortage_lines.append(
                    f"  • {label}: ลูกค้าสั่ง {s['ordered']} แต่ยิง SN ได้ {s['got']} (ขาด {s['short']})")
            err_msg = "จำนวน SN ไม่พอ (SN ใน accel file น้อยกว่าจำนวนที่ลูกค้าสั่ง):\n" + "\n".join(shortage_lines)
            self.main_app.update_log(f"❌ {err_msg}")
            raise ValueError(err_msg)

    def _apply_excel_formatting(self, file_path):
        """กำหนด AutoFilter, Freeze Row 1 + Column 'orders' (เช่น D2) และปรับความกว้างคอลัมน์ให้พอดีกับข้อมูลทุก sheet"""
        if not file_path or not os.path.exists(file_path) or not is_valid_xlsx(file_path):
            return
        wb = None
        try:
            wb = load_workbook(file_path)
            for ws in wb.worksheets:
                if ws.max_row > 0 and ws.max_column > 0:
                    ws.auto_filter.ref = ws.dimensions

                    #/ ค้นหาคอลัมน์ 'orders' เพื่อทำการ Freeze panes ที่คอลัมน์ orders
                    #/ ถ้าพบคอลัมน์ 'orders' ในแถวที่ 1 ให้ freeze ไว้ที่คอลัมน์ถัดไป (เช่น orders อยู่ Col C (3) -> Freeze D2)
                    orders_col_idx = None
                    for col_idx in range(1, ws.max_column + 1):
                        val = str(ws.cell(row=1, column=col_idx).value or '').strip().lower()
                        if val == 'orders':
                            orders_col_idx = col_idx
                            break
                    
                    if orders_col_idx is not None and orders_col_idx < ws.max_column:
                        freeze_col_letter = get_column_letter(orders_col_idx + 1)
                        ws.freeze_panes = f"{freeze_col_letter}2"
                    else:
                        ws.freeze_panes = "A2"

                    #/ ปรับความกว้างคอลัมน์ให้อ่านง่ายพอดีข้อความ
                    for col in ws.columns:
                        col_cell = col[0]
                        if not col_cell or col_cell.column is None:
                            continue
                        col_letter = get_column_letter(col_cell.column)
                        header_val = str(col_cell.value or '').strip().lower()

                        max_len = 0
                        for cell in col:
                            if cell.value is not None:
                                cell_lines = str(cell.value).split('\n')
                                line_max = max(len(l) for l in cell_lines) if cell_lines else 0
                                if line_max > max_len:
                                    max_len = line_max

                        if header_val == 'orders':
                            target_width = max(max_len + 4, 24)
                        elif header_val == 'timestamp':
                            target_width = max(max_len + 3, 20)
                        elif header_val in ('status', 'bill_no', 'price', 'expected_price'):
                            target_width = max(max_len + 4, 15)
                        elif header_val in ('failed_category', 'error_category'):
                            target_width = max(max_len + 4, 18)
                        elif header_val in ('failed_reason', 'remark', 'pricing_detail'):
                            target_width = min(max(max_len + 4, 25), 70)
                        elif header_val in ('tracking', 'sn'):
                            target_width = max(max_len + 4, 20)
                        elif header_val == 'sku_pattern':
                            target_width = max(max_len + 4, 32)
                        elif header_val == 'remaining_failed_count':
                            target_width = max(max_len + 4, 24)
                        else:
                            target_width = min(max(max_len + 3, 12), 50)

                        ws.column_dimensions[col_letter].width = target_width
                    
                    #/ ถ้าเป็นชีต Processed_Logs ให้ซ่อนแถวที่อยู่นอกเหนือจากวันที่ปัจจุบัน (datetime.datetime.now().strftime("%Y-%m-%d"))
                    if ws.title == 'Processed_Logs':
                        today_str = datetime.datetime.now().strftime("%Y-%m-%d")
                        ts_col_idx = None
                        for col_idx in range(1, ws.max_column + 1):
                            val = str(ws.cell(row=1, column=col_idx).value or '').strip().lower()
                            if val == 'timestamp':
                                ts_col_idx = col_idx
                                break

                        if ts_col_idx is not None:
                            for r_idx in range(2, ws.max_row + 1):
                                cell_val = str(ws.cell(row=r_idx, column=ts_col_idx).value or '').strip()
                                # ซ่อนแถวที่ timestamp มีค่าแต่ไม่ตรงกับวันปัจจุบัน
                                if cell_val and not cell_val.startswith(today_str):
                                    ws.row_dimensions[r_idx].hidden = True
                                else:
                                    ws.row_dimensions[r_idx].hidden = False

            self._save_workbook_atomic(wb, file_path)
        except Exception as e:
            print(f"Error applying excel formatting (auto_filter/freeze_panes): {e}")
            logger.error(f"Error applying excel formatting (auto_filter/freeze_panes): {e}")
        finally:
            if wb is not None:
                try:
                    wb.close()
                except Exception:
                    pass

    @staticmethod
    def _new_temp_workbook_path(path: str) -> str:
        fd, tmp_path = tempfile.mkstemp(
            prefix=".~accel_", suffix=".xlsx", dir=os.path.dirname(os.path.abspath(path)) or ".")
        os.close(fd)
        return tmp_path

    @staticmethod
    def _remove_quietly(path: str) -> None:
        try:
            if path and os.path.exists(path):
                os.remove(path)
        except OSError:
            pass

    @staticmethod
    def _replace_with_retry(src: str, dst: str, attempts: int = 3, delay: float = 0.05) -> None:
        """os.replace พร้อม retry สั้นๆ รองรับกรณีมีโปรแกรม/thread อื่นเปิดไฟล์อ่านอยู่ชั่วครู่

        ถ้าไฟล์ถูกเปิดค้างถาวร (LibreOffice/Excel) จะใช้เวลาไม่เกิน ~150ms แล้วค่อย fallback
        ไปเขียนทับโดยตรง แทนที่จะรอ retry นานๆ ทุกครั้งที่บันทึก
        """
        last_error = None
        for _ in range(attempts):
            try:
                os.replace(src, dst)
                return
            except PermissionError as e:
                last_error = e
                time.sleep(delay)
        raise last_error

    def _commit_temp_file(self, tmp_path: str, path: str) -> None:
        """เอาไฟล์ชั่วคราวไปแทนที่ไฟล์จริง

        ลำดับ: os.replace (atomic) ก่อน เพราะผู้อ่านจะไม่มีทางเห็นไฟล์ครึ่งเดียว
        แต่ถ้ามีโปรแกรมอื่น (เช่น LibreOffice) เปิดไฟล์ค้างไว้ Windows จะไม่อนุญาต
        ให้ rename ทับ ทั้งที่ยังเปิดให้เขียนทับได้ -> จึง fallback ไปเขียนทับโดยตรง
        (ตรงกับพฤติกรรมเดิมที่ใช้ได้ตอนเปิดไฟล์ค้าง)
        """
        try:
            self._replace_with_retry(tmp_path, path)
        except PermissionError as e:
            logger.warning(
                f"rename ทับไฟล์ไม่ได้ (ไฟล์ถูกเปิดอยู่ในโปรแกรมอื่น) -> เขียนทับโดยตรง: {e}")
            shutil.copyfile(tmp_path, path)

    def _commit_with_backup(self, tmp_path: str, path: str) -> None:
        """สำรองไฟล์เดิมเป็น .bak ก่อนแทนที่ แล้วตรวจไฟล์หลังบันทึก

        ถ้าผลลัพธ์ไม่ใช่ .xlsx ที่สมบูรณ์ (เช่น copy ขาดกลางทาง) จะคืนค่าจาก .bak แล้วโยน OSError
        เพื่อให้ caller ถือว่าการบันทึกล้มเหลว (excel_save_failed)
        fallback copyfile ยังคงอยู่สำหรับกรณี LibreOffice เปิดไฟล์ค้างไว้
        """
        backup = accel_backup_path(path)
        # ข้ามการสำรองเมื่อปลายทางเป็นไฟล์ temp ภายในเอง (เช่น _apply_excel_formatting บนไฟล์ชั่วคราว)
        is_temp_target = os.path.basename(path).startswith(".~accel_")
        # ไฟล์เดิมต้องสมบูรณ์เท่านั้นจึงจะทับ .bak ได้ มิฉะนั้น .bak ที่ดีตัวสุดท้ายจะหาย
        if os.path.exists(path) and not is_temp_target and is_valid_xlsx(path):
            shutil.copy2(path, backup)
        self._commit_temp_file(tmp_path, path)
        if not is_valid_xlsx(path):
            if is_valid_xlsx(backup):
                shutil.copyfile(backup, path)
            raise OSError(f"ไฟล์ Accel ไม่ผ่านการตรวจสอบหลังบันทึก คืนค่าจาก .bak แล้ว: {path}")

    def _notify_save_failed(self, path: str) -> None:
        """แจ้งผู้ใช้ผ่าน callback ครั้งเดียวต่อการล้มเหลวหนึ่งช่วง (กันป๊อปอัปซ้ำทุกแถว)"""
        if self._save_fail_notified:
            return
        self._save_fail_notified = True
        callback = self.on_save_failed
        if callback:
            try:
                callback(path)
            except Exception as e:
                logger.warning(f"แจ้งเตือนการบันทึก Accel ไม่สำเร็จ: {e}")

    def _save_workbook_atomic(self, workbook, path: str) -> None:
        """บันทึก workbook ลงไฟล์ชั่วคราวในโฟลเดอร์เดียวกันแล้วแทนที่ไฟล์จริง

        ทำให้ผู้อ่านไฟล์ (pandas/openpyxl จาก thread อื่นหรือโปรแกรมอื่น)
        ไม่มีทางเห็นไฟล์ที่เขียนค้างอยู่ครึ่งเดียว -> ไม่เกิด 'File is not a zip file'
        """
        tmp_path = self._new_temp_workbook_path(path)
        try:
            workbook.save(tmp_path)
            self._commit_with_backup(tmp_path, path)
        finally:
            self._remove_quietly(tmp_path)

    @staticmethod
    def _cell_text(value):
        if value is None:
            return None
        try:
            if pd.isna(value):
                return None
        except (TypeError, ValueError):
            pass
        return str(value)

    def _write_sheet_with_openpyxl(self, path: str, target_df, sheet_name: str) -> None:
        """เขียนเฉพาะชีตที่กำหนดด้วย openpyxl โดยคงชีตอื่นและลำดับชีตเดิมไว้"""
        book = load_workbook(path)
        try:
            if sheet_name in book.sheetnames:
                sheet_index = book.sheetnames.index(sheet_name)
                book.remove(book[sheet_name])
            else:
                sheet_index = len(book.sheetnames)
            ws = book.create_sheet(title=sheet_name, index=sheet_index)
            ws.append([str(col) for col in target_df.columns])
            for row in target_df.itertuples(index=False):
                ws.append([self._cell_text(val) for val in row])
            book.save(path)
        finally:
            book.close()

    def _save_df_to_excel(self, target_df, sheet_name) -> bool:
        """บันทึก DataFrame ลงในชีตที่กำหนด โดยไม่เขียนทับชีตอื่นๆ ในไฟล์เด็ดขาด

        เขียนลงไฟล์ชั่วคราวแล้ว replace ทับไฟล์จริง (atomic) เพื่อกันไฟล์เสียหาย
        คืนค่า True เมื่อสำเร็จ, False เมื่อล้มเหลว (ไฟล์เดิมยังอยู่ครบ)
        """
        if not self.accel_file_dir:
            return False

        path = os.path.abspath(self.accel_file_dir)
        with _ACCEL_FILE_LOCK:
            try:
                if not os.path.exists(path):
                    target_df.to_excel(path, sheet_name=sheet_name, index=False)
                    self._apply_excel_formatting(path)
                    self.excel_save_failed = False
                    self._save_fail_notified = False
                    return True

                if not is_valid_xlsx(path):
                    message = (
                        f"ไฟล์ Accel ไม่ใช่ .xlsx ที่สมบูรณ์ (File is not a zip file) จึงยกเลิกการบันทึกชีต "
                        f"'{sheet_name}' เพื่อไม่ให้ข้อมูลเดิมเสียหาย: {path}"
                    )
                    print(message)
                    logger.error(message)
                    self.excel_save_failed = True
                    return False

                tmp_path = self._new_temp_workbook_path(path)
                try:
                    shutil.copy2(path, tmp_path)
                    try:
                        with pd.ExcelWriter(tmp_path, engine='openpyxl', mode='a',
                                            if_sheet_exists='replace') as writer:
                            target_df.to_excel(writer, sheet_name=sheet_name, index=False)
                    except Exception as primary_error:
                        print(
                            f"ExcelWriter failed for sheet '{sheet_name}' "
                            f"({type(primary_error).__name__}: {primary_error}) -> using openpyxl fallback")
                        logger.warning(
                            f"ExcelWriter failed for sheet '{sheet_name}' "
                            f"({type(primary_error).__name__}: {primary_error}) -> using openpyxl fallback")
                        self._write_sheet_with_openpyxl(tmp_path, target_df, sheet_name)
                    self._apply_excel_formatting(tmp_path)
                    self._commit_with_backup(tmp_path, path)
                finally:
                    self._remove_quietly(tmp_path)

                self.excel_save_failed = False
                self._save_fail_notified = False
                return True
            except PermissionError as e:
                print(f"Permission denied while saving '{sheet_name}': {e}")
                logger.warning(
                    f"ไฟล์ Excel ถูกเปิดอยู่ในโปรแกรมอื่น บันทึกชีต '{sheet_name}' ไม่สำเร็จ: {e}")
                self.excel_save_failed = True
                self._notify_save_failed(path)
                return False
            except Exception as e:
                print(f"Error updating sheet '{sheet_name}' in Excel file: {e}")
                logger.error(f"Error updating sheet '{sheet_name}' in Excel file: {e}")
                self.excel_save_failed = True
                self._notify_save_failed(path)
                return False

    @_serialized_accel_access
    def _record_to_processed_logs(self, rows_data, order_str):
        """บันทึกลงชีต Processed_Logs (ตารางผลลัพธ์รวม Completed และ Failed แบบ Single Source of Truth)

        โครงสร้าง 9 คอลัมน์มาตรฐาน:
        [timestamp, tracking, orders, bill_no, price, sn, status, error_category, remark]
        """
        if not self.accel_file_dir or not os.path.exists(self.accel_file_dir):
            return

        unified_cols = ['timestamp', 'tracking', 'orders', 'bill_no', 'price', 'sn', 'status', 'error_category', 'remark']
        processed_df = pd.DataFrame(columns=unified_cols)

        try:
            try:
                processed_df = pd.read_excel(
                    self.accel_file_dir, sheet_name='Processed_Logs', dtype=str)
            except Exception:
                print("Processed_Logs sheet does not exist yet. Creating a new one.")

            for c in unified_cols:
                if c not in processed_df.columns:
                    processed_df[c] = ""
            processed_df = processed_df[unified_cols]

            # ลบแถวเดิมของ order_str ออกก่อนเสมอ เพื่ออัปเดตสถานะล่าสุด (เช่น Retry จาก Failed -> Completed)
            processed_df = processed_df[processed_df['orders'].astype(str).str.strip() != order_str]

            new_df = pd.DataFrame(rows_data)
            for c in unified_cols:
                if c not in new_df.columns:
                    new_df[c] = ""
            new_df = new_df[unified_cols]

            processed_df = pd.concat([processed_df, new_df], ignore_index=True)
            processed_df = processed_df[unified_cols]

            if not self._save_df_to_excel(processed_df, 'Processed_Logs'):
                print(f"Failed to record order {order_str} to Processed_Logs sheet.")
                return
            print(f"Successfully recorded order {order_str} to Processed_Logs sheet.")
        except Exception as e:
            print(f"Error recording to Processed_Logs sheet: {e}")
            logger.error(f"Error recording to Processed_Logs sheet: {e}")

    def _format_price_for_excel(self, price_val):
        """จัดรูปแบบราคาสำหรับบันทึกลง Excel ให้อยู่ในรูปแบบที่ตรงกันระหว่างชีต"""
        if price_val is None or str(price_val).strip() == "" or str(price_val).strip().lower() == "nan":
            return ""
        try:
            f = float(str(price_val).replace(',', '').strip())
            return f"{f:g}" if f.is_integer() else f"{f:.2f}"
        except (ValueError, TypeError):
            return str(price_val).strip()

    def _resolve_expected_price_for_sku(self, sku_key, item_dict=None, app_obj=None):
        """ค้นหาหรือคำนวณ expected_price สำหรับ SKU ที่กำหนด"""
        app = app_obj or getattr(self, 'main_app', None) or getattr(self, 'app', None)
        if app and hasattr(app, 'financials') and app.financials:
            if hasattr(app.financials, 'item_expected_prices') and isinstance(app.financials.item_expected_prices, dict):
                if sku_key in app.financials.item_expected_prices:
                    try:
                        return round(float(app.financials.item_expected_prices[sku_key]), 2)
                    except (ValueError, TypeError):
                        pass
            if hasattr(app.financials, 'total_amount') and app.financials.total_amount:
                try:
                    return round(float(app.financials.total_amount), 2)
                except (ValueError, TypeError):
                    pass

        if item_dict:
            try:
                price_val = float(str(item_dict.get('ราคาขายสุทธิ', item_dict.get('ราคาขาย', item_dict.get('unitPrice', 0)))).replace(',', ''))
                qty_val = float(str(item_dict.get('จำนวน', item_dict.get('QTY', 1))).replace(',', ''))
                discount = float(str(item_dict.get('ส่วนลดจาก Shopee', item_dict.get('ส่วนลด', 0))).replace(',', ''))
                if qty_val <= 0:
                    qty_val = 1.0
                return round((price_val + discount) / qty_val, 2)
            except Exception:
                pass

        if app:
            for attr in ['final_price', 'cus_total_payment', 'final_payment']:
                if hasattr(app, attr):
                    val = getattr(app, attr)
                    if hasattr(val, 'get'):
                        val = val.get()
                    try:
                        clean_v = float(str(val).replace(',', '').strip())
                        if clean_v > 0:
                            return round(clean_v, 2)
                    except (ValueError, TypeError):
                        pass

        return 0.0

    def _extract_price_mismatch_items(self, reason, explicit_sku=None, explicit_price=None, explicit_items=None):
        """สกัดรายการ SKU Pattern และ expected_price สำหรับเคส PRICE_MISMATCH

        Returns:
            list of dict: [{'sku_pattern': str, 'expected_price': Any}]
        """
        if explicit_items:
            res = []
            for it in explicit_items:
                if isinstance(it, dict) and 'sku_pattern' in it:
                    res.append(it)
                elif isinstance(it, (list, tuple)) and len(it) >= 2:
                    res.append({'sku_pattern': str(it[0]).strip(), 'expected_price': it[1]})
            if res:
                return res

        if explicit_sku:
            p_val = explicit_price if explicit_price is not None else self._resolve_expected_price_for_sku(str(explicit_sku).strip())
            return [{'sku_pattern': str(explicit_sku).strip(), 'expected_price': p_val}]

        # 1. ตรวจสอบ pattern [SKU: ...] ใน reason
        sku_in_reason = re.findall(r'\[SKU:\s*([^\]]+)\]', str(reason))
        if sku_in_reason:
            raw_sku = sku_in_reason[0].strip()
            exp_price = self._resolve_expected_price_for_sku(raw_sku)
            return [{'sku_pattern': raw_sku, 'expected_price': exp_price}]

        # 2. ดึงจาก items ของคำสั่งซื้อปัจจุบันใน main_app
        app_obj = getattr(self, 'main_app', None) or getattr(self, 'app', None)
        if app_obj:
            order_items = getattr(app_obj, 'items', []) or []
            if order_items:
                valid_items = []
                for it in order_items:
                    raw_sku = str(it.get('เลขอ้างอิง SKU (SKU Reference No.)') or it.get('sellerSku') or it.get('sku') or '').strip()
                    if not raw_sku:
                        continue
                    # ข้าม SKU ค่าจัดส่ง (เช่น SV0-000101)
                    if raw_sku.upper().startswith('SV0-') or raw_sku.upper() == 'SV0-000101':
                        continue
                    exp_price = self._resolve_expected_price_for_sku(raw_sku, item_dict=it, app_obj=app_obj)
                    valid_items.append({'sku_pattern': raw_sku, 'expected_price': exp_price})

                # ถ้า reason มีการระบุ SKU เจาะจง ให้คัดเฉพาะ SKU นั้น
                if len(valid_items) > 1:
                    matched_specific = [v for v in valid_items if v['sku_pattern'] in str(reason)]
                    if matched_specific:
                        return matched_specific

                if valid_items:
                    return valid_items

        return []

    @_serialized_accel_access
    def _update_price_mismatch_summary(self, items_to_record):
        """บันทึกหรืออัปเดตชีต Price_Mismatch_Summary ในไฟล์ Accel
        พร้อมใส่สูตร COUNTIFS เชื่อมกับชีต Processed_Logs เพื่อคำนวณยอดคงค้างอัตโนมัติ

        Columns: [sku_pattern, expected_price, remaining_failed_count]
        """
        if not self.accel_file_dir or not os.path.exists(self.accel_file_dir):
            return

        sheet_name = 'Price_Mismatch_Summary'
        if not is_valid_xlsx(self.accel_file_dir):
            logger.error(
                f"ไฟล์ Accel ไม่ใช่ .xlsx ที่สมบูรณ์ (File is not a zip file) จึงข้ามการอัปเดตชีต "
                f"'{sheet_name}': {self.accel_file_dir}")
            return
        try:
            wb = load_workbook(self.accel_file_dir)
            if sheet_name not in wb.sheetnames:
                ws = wb.create_sheet(title=sheet_name)
                ws.append(['sku_pattern', 'expected_price', 'remaining_failed_count'])
            else:
                ws = wb[sheet_name]

            # ตรวจสอบรายการ (sku_pattern, expected_price) เดิมที่มีอยู่แล้วในชีต
            existing_pairs = set()
            for r_idx in range(2, ws.max_row + 1):
                s_val = str(ws.cell(row=r_idx, column=1).value or '').strip()
                p_val = ws.cell(row=r_idx, column=2).value
                if s_val and p_val is not None:
                    p_fmt = self._format_price_for_excel(p_val)
                    existing_pairs.add((s_val, p_fmt))

            has_new = False
            for it in items_to_record:
                sku_pat = str(it.get('sku_pattern', '')).strip()
                exp_p = it.get('expected_price')
                if not sku_pat or exp_p is None:
                    continue
                p_fmt = self._format_price_for_excel(exp_p)
                pair_key = (sku_pat, p_fmt)
                if pair_key not in existing_pairs:
                    next_row = ws.max_row + 1
                    # สูตร COUNTIFS เชื่อมกับ Processed_Logs
                    # Processed_Logs: G=status, H=error_category, I=remark, E=price
                    formula = (
                        f'=COUNTIFS(Processed_Logs!G:G, "Failed", '
                        f'Processed_Logs!H:H, "PRICE_MISMATCH", '
                        f'Processed_Logs!I:I, "*[SKU: " & A{next_row} & "]*", '
                        f'Processed_Logs!E:E, B{next_row})'
                    )
                    ws.cell(row=next_row, column=1, value=sku_pat)
                    ws.cell(row=next_row, column=2, value=p_fmt)
                    ws.cell(row=next_row, column=3, value=formula)
                    existing_pairs.add(pair_key)
                    has_new = True

            self._save_workbook_atomic(wb, self.accel_file_dir)
            wb.close()

            if has_new:
                self._apply_excel_formatting(self.accel_file_dir)
                print(f"Updated Price_Mismatch_Summary in {self.accel_file_dir}")
        except Exception as e:
            print(f"Error updating Price_Mismatch_Summary: {e}")
            logger.error(f"Error updating Price_Mismatch_Summary: {e}")

    @_serialized_accel_access
    def record_failed_order(self, order, reason, category=None, sku_pattern=None, price=None, mismatched_items=None):
        """Record failed order into Processed_Logs, Failed_Orders, and Price_Mismatch_Summary sheet in Accel Excel file.

        Args:
            order: order object or string
            reason: reason string
            category: optional explicit category name. If None, classified automatically via classify_failed_reason.
            sku_pattern: optional explicit SKU pattern string
            price: optional explicit price value
            mismatched_items: optional explicit list of dicts [{'sku_pattern': str, 'expected_price': Any}]
        """
        if hasattr(order, 'get'):
            order_str = order.get()
        else:
            order_str = str(order)

        now_ts = time.time()
        last_order, last_time = getattr(self, '_last_failed_record', (None, 0))
        if last_order == order_str and (now_ts - last_time) < 4.0:
            print(f"Skipping duplicate record_failed_order for {order_str} (recorded {now_ts - last_time:.2f}s ago)")
            logger.info(f"Skipping duplicate record_failed_order for {order_str} within debounce interval")
            return
        self._last_failed_record = (order_str, now_ts)

        print(f"Recording failed order: {order_str} due to: {reason}")

        if not self.accel_file_dir:
            print("No accel file selected, cannot record failed order.")
            return

        # สกัด Tracking ถ้ามีใน main_app
        tracking_val = ""
        if hasattr(self, 'main_app') and self.main_app:
            if hasattr(self.main_app, 'tracking_from_data') and self.main_app.tracking_from_data:
                trks = [str(t).strip() for t in self.main_app.tracking_from_data if str(t).strip() and str(t).strip().lower() != 'nan']
                if trks:
                    tracking_val = trks[0]

        actual_category = str(category).strip() if category else classify_failed_reason(reason)

        items_to_record = []
        if actual_category == "PRICE_MISMATCH":
            items_to_record = self._extract_price_mismatch_items(
                reason, explicit_sku=sku_pattern, explicit_price=price, explicit_items=mismatched_items
            )

        now_ts_str = time.strftime("%Y-%m-%d %H:%M:%S")

        # 1. บันทึกลง Processed_Logs (Single Source of Truth)
        if actual_category == "PRICE_MISMATCH" and items_to_record:
            unified_failed_rows = []
            for it in items_to_record:
                s_pat = it['sku_pattern']
                exp_p = it.get('expected_price')
                rem_txt = str(reason)
                if f"[SKU: {s_pat}]" not in rem_txt:
                    rem_txt = f"[SKU: {s_pat}] {rem_txt}"

                unified_failed_rows.append({
                    'timestamp': now_ts_str,
                    'tracking': tracking_val,
                    'orders': order_str,
                    'status': "Failed",
                    'bill_no': "",
                    'price': self._format_price_for_excel(exp_p),
                    'sn': "",
                    'error_category': actual_category,
                    'remark': rem_txt
                })
        else:
            unified_failed_rows = [{
                'timestamp': now_ts_str,
                'tracking': tracking_val,
                'orders': order_str,
                'status': "Failed",
                'bill_no': "",
                'price': self._format_price_for_excel(price) if price is not None else "",
                'sn': "",
                'error_category': actual_category,
                'remark': str(reason)
            }]

        self._record_to_processed_logs(unified_failed_rows, order_str)

        # อัปเดตชีต Price_Mismatch_Summary เมื่อเป็น PRICE_MISMATCH
        if actual_category == "PRICE_MISMATCH" and items_to_record:
            self._update_price_mismatch_summary(items_to_record)

        # 2. บันทึกลง Failed_Orders เดิม (Backward Compatibility)
        try:
            if not os.path.exists(self.accel_file_dir):
                print(
                    f"Accel file {self.accel_file_dir} does not exist, cannot record failed order.")
                return

            failed_df = pd.DataFrame(
                columns=['timestamp', 'failed_category', 'orders', 'failed_reason'])

            try:
                failed_df = pd.read_excel(
                    self.accel_file_dir, sheet_name='Failed_Orders', dtype=str)
            except Exception:
                print("Failed_Orders sheet does not exist yet. Creating a new one.")

            # Backward compatibility: ถ้าชีตเดิมไม่มี failed_category ให้คำนวณย้อนหลังจาก failed_reason
            if 'failed_category' not in failed_df.columns:
                if 'failed_reason' in failed_df.columns:
                    failed_df.loc[:, 'failed_category'] = failed_df['failed_reason'].apply(classify_failed_reason)
                else:
                    failed_df.loc[:, 'failed_category'] = 'OTHER'

            if 'timestamp' not in failed_df.columns:
                failed_df['timestamp'] = ''
            if 'orders' not in failed_df.columns:
                failed_df['orders'] = ''
            if 'failed_reason' not in failed_df.columns:
                failed_df['failed_reason'] = ''

            # จัดเรียงคอลัมน์เดิมให้ตรงโครงสร้างใหม่ [timestamp, failed_category, orders, failed_reason]
            failed_df = failed_df[['timestamp', 'failed_category', 'orders', 'failed_reason']]

            new_rows = []
            if actual_category == "PRICE_MISMATCH" and items_to_record:
                for it in items_to_record:
                    s_pat = it['sku_pattern']
                    rem_txt = str(reason)
                    if f"[SKU: {s_pat}]" not in rem_txt:
                        rem_txt = f"[SKU: {s_pat}] {rem_txt}"
                    new_rows.append({
                        'timestamp': now_ts_str,
                        'failed_category': actual_category,
                        'orders': order_str,
                        'failed_reason': rem_txt
                    })
            else:
                new_rows.append({
                    'timestamp': now_ts_str,
                    'failed_category': actual_category,
                    'orders': order_str,
                    'failed_reason': str(reason)
                })

            # บันทึกเป็น Append-Only Log ใน Failed_Orders เพื่อเก็บประวัติทุกรอบที่เกิดข้อผิดพลาด
            failed_df = pd.concat([failed_df, pd.DataFrame(new_rows)], ignore_index=True)
            failed_df = failed_df[['timestamp', 'failed_category', 'orders', 'failed_reason']]

            if not self._save_df_to_excel(failed_df, 'Failed_Orders'):
                print(f"Failed to record failed order {order_str} to Failed_Orders sheet.")
                return
            print(
                f"Successfully recorded failed order {order_str} [{actual_category}] to Failed_Orders sheet.")
            self.used_serials = []
            self.sn_shortage = []
        except PermissionError as e:
            print(f"Permission denied while recording failed order: {e}")
            logger.warning(
                f"ไฟล์ Excel ถูกเปิดอยู่ในโปรแกรมอื่น บันทึก Failed Order ไม่สำเร็จ: {e}")
        except Exception as e:
            print(f"Error recording failed order to Excel: {e}")
            logger.error(f"Error recording failed order to Excel: {e}")

    @_serialized_accel_access
    def record_completed_order(
            self, order, tracking="", bill_no="", status="Completed", price="", serials=None, sn=None, pricing_detail=""):
        """Record completed order into Completed_Orders sheet in Accel Excel file.
        รองรับการแยกหลาย Rows ตามจำนวน Tracking โดยจับคู่ SKU และ SN ของแต่ละ Tracking อัตโนมัติ

        Args:
            order: order object or string
            tracking: tracking number string or list
            bill_no: bill/receipt number string
            status: completion status string (e.g. Completed, TEST_SUCCESS)
            price: ราคาออกบิลหน้าท้าย (final_price) ที่คำนวณได้ตอนยิงของ
            serials: รายการ SN (list/str/dict) ที่ใช้ (ถ้าไม่ระบุ จะดึงจาก self.used_serials อัตโนมัติ)
            sn: alias ของ serials (เผื่อเรียกด้วย keyword sn=...)
            pricing_detail: รายละเอียดการตรวจสอบราคาแต่ละ SKU และยอดรวม (ตรง/ไม่ตรง)
        """
        if hasattr(order, 'get'):
            order_str = str(order.get()).strip()
        else:
            order_str = str(order).strip()

        # 1. จัดการและสกัดข้อมูล SN ทั้งหมดที่ใช้ในออเดอร์นี้
        # * ถ้าเป็น Order ที่ถูกยกเลิก/ข้าม/Failed จะต้องไม่มีค่า SN โดยเด็ดขาด
        is_cancelled_or_skipped = any(
            kw in str(status).lower() for kw in ['ยกเลิก', 'ข้าม', 'cancel', 'failed', 'forbid', 'ยังไม่ชำระ', 'shortage']
        )
        if is_cancelled_or_skipped:
            target_serials = []
        else:
            target_serials = serials if serials is not None else (
                sn if sn is not None else getattr(self, 'used_serials', []))

        parsed_serials = []
        if isinstance(target_serials, (list, tuple, set)):
            for item in target_serials:
                if isinstance(item, dict):
                    sn_val = item.get('sn') or item.get('serial') or item.get('serial_no') or ''
                    sku_val = item.get('sku') or item.get('item') or item.get('sku_code') or ''
                    if sn_val and str(sn_val).strip().lower() != 'nan':
                        parsed_serials.append({'sku': str(sku_val).strip().replace(' ', ''), 'sn': str(sn_val).strip()})
                elif isinstance(item, (list, tuple)) and len(item) > 1:
                    sku_val = str(item[0]).strip().replace(' ', '')
                    sn_val = str(item[1]).strip()
                    if sn_val and sn_val.lower() != 'nan':
                        parsed_serials.append({'sku': sku_val, 'sn': sn_val})
                elif item:
                    sn_val = str(item).strip()
                    if sn_val and sn_val.lower() != 'nan':
                        parsed_serials.append({'sku': '', 'sn': sn_val})
        elif target_serials:
            raw_s = str(target_serials).strip()
            if raw_s and raw_s.lower() != 'nan':
                for s in raw_s.split(','):
                    s = s.strip()
                    if s and s.lower() != 'nan':
                        parsed_serials.append({'sku': '', 'sn': s})

        # 2. สกัด Tracking numbers จาก parameter และ App state
        tracking_list = []
        if isinstance(tracking, (list, tuple, set)):
            tracking_list = [str(t).strip() for t in tracking if str(t).strip() and str(t).strip().lower() != 'nan']
        elif tracking:
            tracking_list = [t.strip() for t in re.split(r'[,;\n]+', str(tracking)) if t.strip() and t.strip().lower() != 'nan']

        # ถ้า tracking_list ยังว่าง ให้ลองดึงจาก main_app
        if not tracking_list and hasattr(self, 'main_app') and self.main_app:
            if hasattr(self.main_app, 'tracking_from_data') and self.main_app.tracking_from_data:
                tracking_list = [str(t).strip() for t in self.main_app.tracking_from_data if str(t).strip() and str(t).strip().lower() != 'nan']

        # 3. ดึงข้อมูล Order Data (filter_data หรือ data_frame) เพื่อหาความสัมพันธ์ระหว่าง Tracking กับ SKU
        filter_df = None
        if hasattr(self, 'main_app') and self.main_app:
            if hasattr(self.main_app, 'filter_data') and self.main_app.filter_data is not None:
                try:
                    if not self.main_app.filter_data.empty:
                        if 'หมายเลขคำสั่งซื้อ' in self.main_app.filter_data.columns:
                            match_df = self.main_app.filter_data[self.main_app.filter_data['หมายเลขคำสั่งซื้อ'].astype(str).str.strip() == order_str]
                            if not match_df.empty:
                                filter_df = match_df
                        if filter_df is None:
                            filter_df = self.main_app.filter_data
                except Exception:
                    pass
            if filter_df is None and hasattr(self.main_app, 'data_frame') and self.main_app.data_frame is not None:
                try:
                    if not self.main_app.data_frame.empty and 'หมายเลขคำสั่งซื้อ' in self.main_app.data_frame.columns:
                        match_df = self.main_app.data_frame[self.main_app.data_frame['หมายเลขคำสั่งซื้อ'].astype(str).str.strip() == order_str]
                        if not match_df.empty:
                            filter_df = match_df
                except Exception:
                    pass

        # หาชื่อ column tracking และ SKU ใน filter_df
        tracking_col = None
        sku_col = None
        track_to_skus = {}
        order_trackings_from_file = []

        if filter_df is not None:
            for c in ['*หมายเลขติดตามพัสดุ', 'หมายเลขติดตามพัสดุ', 'Tracking Number', 'Tracking No.', 'Tracking No', 'Tracking']:
                if c in filter_df.columns:
                    tracking_col = c
                    break
            for c in ['เลขอ้างอิง SKU (SKU Reference No.)', 'เลขอ้างอิง SKU', 'SKU Reference No.', 'Seller SKU', 'SKU']:
                if c in filter_df.columns:
                    sku_col = c
                    break

            if sku_col is not None:
                for _, r in filter_df.iterrows():
                    r_sku = str(r[sku_col]).strip().replace(' ', '')
                    r_track = str(r[tracking_col]).strip() if (tracking_col and pd.notna(r[tracking_col])) else ""
                    if r_track and r_track.lower() not in ('nan', 'none', ''):
                        if r_track not in order_trackings_from_file:
                            order_trackings_from_file.append(r_track)
                        track_to_skus.setdefault(r_track, []).append(r_sku)

        if not tracking_list and order_trackings_from_file:
            tracking_list = order_trackings_from_file

        # Deduplicate tracking_list โดยยังคงลำดับเดิมไว้
        tracking_list = list(dict.fromkeys(tracking_list))

        # 4. สร้างแถว (Rows) เพื่อบันทึกลง Completed_Orders
        now_ts = time.strftime("%Y-%m-%d %H:%M:%S")
        new_rows_data = []

        if len(tracking_list) > 1:
            # กรณีมีหลาย Tracking: แยก 1 Row ต่อ 1 Tracking
            assigned_sns_mask = [False] * len(parsed_serials)

            for idx, trk in enumerate(tracking_list):
                matched_sns = []
                skus_for_this_track = track_to_skus.get(trk, [])

                if skus_for_this_track:
                    # หา SN ที่ SKU ตรงกับ tracking นี้
                    for s_idx, p_sn in enumerate(parsed_serials):
                        if not assigned_sns_mask[s_idx] and p_sn.get('sku') in skus_for_this_track:
                            matched_sns.append(p_sn['sn'])
                            assigned_sns_mask[s_idx] = True

                # Fallback: ถ้ายังไม่มี SN และจำนวน tracking ตรงกับจำนวน SN -> map 1-to-1 ตามลำดับ
                if not matched_sns and idx < len(parsed_serials) and not assigned_sns_mask[idx]:
                    matched_sns.append(parsed_serials[idx]['sn'])
                    assigned_sns_mask[idx] = True

                sn_cell_val = ", ".join(matched_sns)
                new_rows_data.append({
                    'timestamp': now_ts,
                    'tracking': str(trk),
                    'orders': order_str,
                    'bill_no': str(bill_no),
                    'price': str(price),
                    'pricing_detail': str(pricing_detail),
                    'status': str(status),
                    'sn': sn_cell_val
                })

            # เผื่อมี SN หลงเหลือที่ยังไม่ได้ assign ให้ใส่ในแถวแรก
            unassigned = [p['sn'] for i, p in enumerate(parsed_serials) if not assigned_sns_mask[i]]
            if unassigned and new_rows_data:
                existing_sn = new_rows_data[0]['sn']
                combined_sn = ", ".join([s for s in [existing_sn, ", ".join(unassigned)] if s])
                new_rows_data[0]['sn'] = combined_sn

        else:
            # กรณีมี 1 Tracking หรือไม่มีเลย: บันทึก 1 Row ตามปกติ
            trk_val = tracking_list[0] if tracking_list else ""
            sn_val = ", ".join([p['sn'] for p in parsed_serials if p.get('sn')])
            new_rows_data.append({
                'timestamp': now_ts,
                'tracking': str(trk_val),
                'orders': order_str,
                'bill_no': str(bill_no),
                'price': str(price),
                'pricing_detail': str(pricing_detail),
                'status': str(status),
                'sn': sn_val
            })

        print(f"Recording completed order: {order_str} (Status: {status}, Rows: {len(new_rows_data)})")

        if not self.accel_file_dir:
            print("No accel file selected, cannot record completed order.")
            return

        try:
            if not os.path.exists(self.accel_file_dir):
                print(
                    f"Accel file {self.accel_file_dir} does not exist, cannot record completed order.")
                return

            # 1. บันทึกลง Processed_Logs (ตารางผลลัพธ์รวม Single Source of Truth)
            unified_completed_rows = []
            for r in new_rows_data:
                unified_completed_rows.append({
                    'timestamp': r.get('timestamp', now_ts),
                    'tracking': r.get('tracking', ''),
                    'orders': r.get('orders', order_str),
                    'status': r.get('status', 'Completed'),
                    'bill_no': r.get('bill_no', ''),
                    'price': r.get('price', ''),
                    'sn': r.get('sn', ''),
                    'error_category': '',
                    'remark': r.get('pricing_detail', '')
                })
            self._record_to_processed_logs(unified_completed_rows, order_str)

            # 2. บันทึกลงชีต Completed_Orders (Lean Execution / Audit Summary: timestamp, orders, status)
            _col_order = ['timestamp', 'orders', 'status']
            completed_df = pd.DataFrame(columns=_col_order)

            try:
                completed_df = pd.read_excel(
                    self.accel_file_dir, sheet_name='Completed_Orders', dtype=str)
            except Exception:
                print("Completed_Orders sheet does not exist yet. Creating a new one.")

            # จัดลำดับ column ให้เป็นแบบใหม่เสมอ (align ด้วยชื่อ column)
            for _col in _col_order:
                if _col not in completed_df.columns:
                    completed_df[_col] = ""
            completed_df = completed_df[_col_order]

            # ลบแถวเก่าของ order นี้ออก (ป้องกันการซ้ำซ้อน) แล้วเพิ่มแถวใหม่ (1 แถวต่อ 1 Order)
            completed_df = completed_df[completed_df['orders'].astype(str).str.strip() != order_str]
            new_comp_entry = [{'timestamp': now_ts, 'orders': order_str, 'status': str(status)}]
            completed_df = pd.concat(
                [completed_df, pd.DataFrame(new_comp_entry)], ignore_index=True)
            completed_df = completed_df[_col_order]

            if not self._save_df_to_excel(completed_df, 'Completed_Orders'):
                print(f"Failed to record completed order {order_str} to Completed_Orders sheet.")
                return
            print(
                f"Successfully recorded completed order {order_str} to Completed_Orders sheet.")
            # ล้าง used_serials เมื่อจบการบันทึก order เพื่อไม่ให้ค้างไปปนกับ order ถัดไป
            self.used_serials = []
            self.sn_shortage = []
        except PermissionError as e:
            print(f"Permission denied while recording completed order: {e}")
            logger.warning(
                f"ไฟล์ Excel ถูกเปิดอยู่ในโปรแกรมอื่น บันทึก Completed Order ไม่สำเร็จ: {e}")
        except Exception as e:
            print(f"Error recording completed order to Excel: {e}")
            logger.error(f"Error recording completed order to Excel: {e}")
