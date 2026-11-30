"""
ProductManager
==============
จัดการการ Add สินค้าลง POS และตรวจสอบจำนวน/ราคาหลัง add
ใช้แทน logic ที่เคยอยู่ใน Bot_POS.fn() โดยตรง

Roadmap:
  [x]  auto_add_all_items  — ใส่ของอัตโนมัติ (ย้ายมาจาก Bot_POS)
  [!]  verify_item_qty     — เช็คจำนวนบน POS ตรงกับ input data ไหม
  [!]  verify_item_price   — เช็คราคาขายบน POS ตรงกับ input data ไหม
  [!]  verify_total_price  — เช็คยอดรวมทั้งหมดบน POS
"""

import re
import time

from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


class ProductManager:
    """
    จัดการการ add สินค้า และตรวจสอบสินค้าบน POS หลัง add เสร็จ

    Parameters
    ----------
    driver      : Selenium WebDriver
    wait        : WebDriverWait instance (ใช้ wait เดียวกับ bot หลัก)
    app         : MyApp instance  (เข้าถึง self.app.items, self.app.correct_sku_pattern ฯลฯ)
    bot         : Bot_POS instance (เพื่อเข้าถึง self.bot.AutoAddProduct)
    """

    # ─── XPaths (ปรับตามหน้า POS จริง) ────────────────────────────────────────
    # SKU text ที่แสดงในแต่ละแถวสินค้า
    XPATH_SKU_TEXTS = (
        "//span[(contains(@ng-click, 'productNameChangeChk(x)'))"
        " and not(contains(@class, 'ng-hide'))]//u"
    )
    # จำนวนที่แสดงในแต่ละแถวสินค้า  (ปรับ selector ตามหน้าจริง)
    XPATH_QTY_DISPLAY = (
        "//span[@class='col-sm-4 ng-binding'"
        " and not(contains(@class, 'ng-hide'))]"
    )
    # ราคาขาย (ปรับ selector ตามหน้าจริง)
    XPATH_UNIT_PRICE = (
        "//div[@class='row'][9]//a[@ng-click='displayPrice(x, $index)']"
    )
    # ยอดรวมทั้งหมด (ปรับ selector ตามหน้าจริง)
    XPATH_TOTAL_PRICE = "//span[@class='col-xs-6 font-base font-color-base text-right ng-binding']"

    # Column names ใน input data (ปรับชื่อ column ตามไฟล์จริง)
    COL_SKU = "เลขอ้างอิง SKU (SKU Reference No.)"
    COL_QTY = "จำนวน"
    COL_PRICE = "ราคาขาย"  # * ปรับแล้ว # TODO: ปรับชื่อ column
    COL_SUBTOTAL = "ราคาขายสุทธิ"  # * ปรับแล้ว  # TODO: ปรับชื่อ column

    def __init__(self, driver, wait, app, bot):
        self.driver = driver
        self.wait = wait
        self.app = app
        self.bot = bot
        self.shipping_dict = {}

    @staticmethod
    def _parse_money(value):
        """Parse a displayed POS amount without losing decimal precision."""
        match = re.search(r"-?\d[\d,]*(?:\.\d+)?", str(value or ""))
        if not match:
            return None
        try:
            return float(match.group(0).replace(",", ""))
        except (TypeError, ValueError):
            return None

    def _get_current_order_shipping_cost(self):
        """Read shipping from the filtered row(s) for the order currently being processed."""
        marketplace = getattr(self.app, "marketplace_target", None)
        try:
            marketplace_name = str(marketplace.get()).strip().upper() if marketplace else ""
            # POS shipping product SV0-000101 is intentionally added for Shopee only.
            if marketplace_name and marketplace_name != "SHOPEE":
                return 0.0
        except Exception:
            pass

        order_df = getattr(self.app, "filter_data", None)
        if order_df is not None:
            try:
                order_col = "หมายเลขคำสั่งซื้อ"
                shipping_col = "ค่าจัดส่งที่ชำระโดยผู้ซื้อ"
                current_order = str(getattr(self.app, "order", "")).strip()
                if order_df.empty or order_col not in order_df.columns or shipping_col not in order_df.columns:
                    return None
                dataframe_orders = {
                    str(value).strip()
                    for value in order_df[order_col].dropna().tolist()
                    if str(value).strip()
                }
                if not current_order or dataframe_orders != {current_order}:
                    return None

                values = set()
                for value in order_df[shipping_col].dropna().tolist():
                    amount = self._parse_money(value)
                    if amount is not None:
                        values.add(round(amount, 2))
                if len(values) > 1:
                    print(f"[ProductManager] Conflicting shipping amounts for order {current_order}: {values}")
                    return None
                return next(iter(values), 0.0)
            except Exception as e:
                print(f"[ProductManager] Cannot read shipping from active order DataFrame: {e}")
                return None

        # Compatibility for callers that do not have a filtered order DataFrame.
        try:
            raw_ship = self.app.cus_ship_cost.get()
            return self._parse_money(raw_ship) if raw_ship else 0.0
        except Exception:
            return 0.0

    def _get_pos_shipping_line(self, sku_elements=None):
        """Return (quantity, amount) for SV0-000101 currently shown on the POS."""
        shipping_qty = 0
        shipping_amount = 0.0
        amount_found = False
        shipping_code = "SV0-000101"

        # Product cards expose the same SKU and price elements used by add_shipping_cost().
        try:
            item_elements = self.driver.find_elements(
                By.CSS_SELECTOR, ".col-sm-12.panel.panel-default.ng-scope"
            )
            for item_element in item_elements:
                try:
                    sku_element = item_element.find_element(By.CSS_SELECTOR, "u.ng-binding")
                    sku_text = (sku_element.get_attribute("textContent") or sku_element.text or "").strip()
                    if sku_text.upper() != shipping_code:
                        continue

                    shipping_qty += 1
                    price_element = item_element.find_element(
                        By.XPATH, ".//span[@class='font-color-base ng-binding']"
                    )
                    raw_price = price_element.get_attribute("textContent") or price_element.text
                    amount = self._parse_money(raw_price)
                    if amount is not None:
                        shipping_amount += amount
                        amount_found = True
                except Exception:
                    continue
        except Exception as e:
            print(f"[ProductManager] Cannot inspect POS shipping cards: {e}")

        # Fallback to the parallel SKU/price lists when card markup differs.
        if not amount_found and sku_elements:
            try:
                price_elements = self.driver.find_elements(By.XPATH, self.XPATH_UNIT_PRICE)
                for sku_element, price_element in zip(sku_elements, price_elements):
                    sku_text = (
                        sku_element.get_attribute("textContent") or sku_element.text or ""
                    ).strip()
                    if sku_text.upper() != shipping_code:
                        continue
                    raw_price = price_element.get_attribute("textContent") or price_element.text
                    amount = self._parse_money(raw_price)
                    if amount is not None:
                        shipping_amount += amount
                        amount_found = True
            except Exception as e:
                print(f"[ProductManager] Cannot read POS shipping amount from price list: {e}")

        return shipping_qty, (shipping_amount if amount_found else None)

    # ══════════════════════════════════════════════════════════════════════════
    # [x]  AUTO ADD ALL ITEMS  (ย้ายมาจาก Bot_POS.fn())
    # ══════════════════════════════════════════════════════════════════════════
    def auto_add_all_items(self):
        """
        วน loop ใส่สินค้าทุกรายการจาก self.app.items ลงบน POS
        เทียบเท่า logic เดิมที่อยู่ใน Bot_POS ตรง is_auto_invoice_mode block
        """
        if not self.app.is_auto_invoice_mode.get():
            print("[ProductManager] auto_invoice_mode ปิดอยู่ — ข้ามการ add สินค้า")
            return

        print("[ProductManager] Auto Invoice Mode is activated — เริ่ม add สินค้า")

        # เตรียมตรวจสอบ accel file (เช็คว่ามีข้อมูล SN ในไฟล์ accel หรือไม่ แม้ไม่ได้เปิด toggle accel_mode)
        has_accel_data = False
        available_sn_skus_list = []
        try:
            if hasattr(self.app, 'accel_mode') and hasattr(self.app.accel_mode, 'obj_data_from_accel_file'):
                available_sn_skus_list = list(self.app.accel_mode.obj_data_from_accel_file.keys())
                if len(available_sn_skus_list) > 0:
                    has_accel_data = True
        except Exception as e:
            print(f"[ProductManager] accel_mode check error: {e}")

        for i, item in enumerate(self.app.items):
            print(f"[ProductManager] Item {i}: {item}")

            qty = item[self.COL_QTY]
            # แตก SKU กรณีคอมโบ (+) เพื่อเช็คแยกรายตัว
            sub_skus = self.app.correct_sku_pattern(item[self.COL_SKU])
            skus_to_add = []
            for s in sub_skus:
                s_str = str(s).strip()
                if has_accel_data and any(str(key).lower() in s_str.lower() or s_str.lower() in str(key).lower() for key in available_sn_skus_list):
                    print(
                        f"[ProductManager] ⏩ Skip sub-sku {s_str} จาก Item {i} เพราะมีอยู่ใน accel_file (accel_mode หรือ accel_fill_sku จัดการ)")
                    continue
                skus_to_add.append(s_str)

            if skus_to_add:
                self.bot.AutoAddProduct.auto_add_product(skus_to_add, qty)
                time.sleep(0.5)  # หน่วงเวลาระหว่างรายการสินค้าในคำสั่งซื้อ

    # ══════════════════════════════════════════════════════════════════════════
    # [!]  VERIFY ITEM QTY  — เช็คจำนวนบน POS vs input data
    # ══════════════════════════════════════════════════════════════════════════
    def verify_item_qty(self) -> dict[str, dict]:
        """
        เปรียบเทียบจำนวนสินค้าที่แสดงบน POS กับจำนวนที่ส่งมาใน input data

        Returns
        -------
        dict  —  { sku: { "expected": int, "actual": int/"NOT_FOUND", "ok": bool } }

        ตัวอย่าง
        --------
        {
          "PR2-000123": {"expected": 2, "actual": 2,           "ok": True },
          "PR2-000456": {"expected": 1, "actual": "NOT_FOUND", "ok": False},
        }
        """
        time.sleep(0.8)  # รอ DOM settle หลัง add

        # * 1) ดึง SKU ทั้งหมดที่แสดงบนหน้า POS
        sku_elements = self.driver.find_elements(By.XPATH, self.XPATH_SKU_TEXTS)
        qty_elements = self.driver.find_elements(By.XPATH, self.XPATH_QTY_DISPLAY)
        if not sku_elements:
            # Fallback สำหรับกรณีอยู่หน้าท้าย (Payment Page) ที่ตารางสินค้าหน้าแรกติด ng-hide
            sku_elements = self.driver.find_elements(
                By.XPATH, "//span[contains(@ng-click, 'productNameChangeChk')]//u"
            )
            qty_elements = self.driver.find_elements(
                By.XPATH, "//span[contains(@class, 'col-sm-4') and contains(@class, 'ng-binding')]"
            )

        pos_data: dict[str, int] = {}
        for sku_el, qty_el in zip(sku_elements, qty_elements):
            try:
                sku_text = (sku_el.get_attribute("textContent") or sku_el.text or "").strip()
                qty_text = (qty_el.get_attribute("textContent") or qty_el.text or "").strip()
                if not sku_text:
                    continue
                pos_data[sku_text] = pos_data.get(sku_text, 0) + int(qty_text or 0)
            except Exception as e:
                print(f"[ProductManager.verify_item_qty] parse error: {e}")

        # * 2) เปรียบเทียบกับ input data
        result: dict[str, dict] = {}

        # ⚠️ [SELF-VERIFICATION GUARD 1] ตรวจสอบความถูกต้องกับตาราง Marketplace โดยตรง
        current_order = str(getattr(self.app, 'order', '')).strip()
        if hasattr(self.app, 'data_frame') and self.app.data_frame is not None and not self.app.data_frame.empty:
            if current_order and 'หมายเลขคำสั่งซื้อ' in self.app.data_frame.columns:
                match_df = self.app.data_frame[self.app.data_frame['หมายเลขคำสั่งซื้อ'].astype(str).str.strip() == current_order]
                if match_df.empty:
                    err_msg = f"[Self-Verification] Fatal: Order {current_order} ไม่พบในตาราง Marketplace DataFrame!"
                    print(f"❌ {err_msg}")
                    result[f"UNKNOWN_ORDER_{current_order}"] = {
                        "expected": "FOUND_IN_MARKETPLACE",
                        "actual": "NOT_FOUND",
                        "ok": False
                    }
                    return result

        # * รวมค่าขนส่งที่อาจจะมีอยู่ใน input data ด้วย (ถ้ามี) เพราะในหน้าย pos มันยิงค่าขนส่งลงไปด้วยต้องเทียบหมดอยู่ละ
        ship_cost_val = self._get_current_order_shipping_cost()
        if ship_cost_val is None:
            ship_cost_val = 0.0

        self.shipping_dict = {
            self.COL_SKU: 'SV0-000101',
            self.COL_QTY: 1,
            self.COL_PRICE: ship_cost_val,
        } if ship_cost_val > 0 else {}
        # * คำนวณราคาขายสุทธิ (subtotal) สำหรับค่าขนส่งด้วย (ถ้ามี) เพื่อใช้ใน verify_total_price ต่อไป
        self.shipping_dict[self.COL_SUBTOTAL] = self.shipping_dict[self.COL_PRICE] * \
            self.shipping_dict[self.COL_QTY] if self.shipping_dict else 0

        print("self.shipping_dict: ", self.shipping_dict)
        all_items = self.app.items + [self.shipping_dict] if ship_cost_val > 0 else self.app.items
        
        # Aggregate expected quantities by SKU code
        expected_qtys = {}
        for item in all_items:
            skus = self.app.correct_sku_pattern(item[self.COL_SKU])
            expected = int(item[self.COL_QTY])
            for sku in skus:
                expected_qtys[sku] = expected_qtys.get(sku, 0) + expected

        for sku, expected in expected_qtys.items():
            actual = pos_data.get(sku, "NOT_FOUND")
            ok = (actual == expected)
            result[sku] = {"expected": expected, "actual": actual, "ok": ok}
            status_icon = "✅" if ok else "❌"
            print(
                f"[ProductManager.verify_item_qty] {status_icon} "
                f"SKU={sku}  expected={expected}  actual={actual}"
            )

        # SV0-000101 is a shipping charge code. Its presence and amount must match
        # the shipping fee in this order's filtered DataFrame row(s).
        shipping_sku = "SV0-000101"
        shipping_expected_key = next(
            (sku for sku in expected_qtys if str(sku).strip().upper() == shipping_sku),
            None,
        )
        if ship_cost_val > 0 and shipping_expected_key is not None:
            pos_shipping_qty, pos_shipping_amount = self._get_pos_shipping_line(sku_elements)
            expected_shipping_qty = expected_qtys[shipping_expected_key]
            actual_shipping_qty = sum(
                qty for sku, qty in pos_data.items()
                if str(sku).strip().upper() == shipping_sku
            )
            if actual_shipping_qty == 0 and pos_shipping_qty > 0:
                actual_shipping_qty = pos_shipping_qty
            if actual_shipping_qty == 0:
                actual_shipping_qty = "NOT_FOUND"
            qty_ok = actual_shipping_qty == expected_shipping_qty
            amount_ok = (
                pos_shipping_amount is not None
                and abs(pos_shipping_amount - ship_cost_val) < 0.01
            )
            result[shipping_expected_key] = {
                "expected": expected_shipping_qty,
                "actual": actual_shipping_qty,
                "ok": qty_ok and amount_ok,
                "expected_price": round(ship_cost_val, 2),
                "actual_price": pos_shipping_amount if pos_shipping_amount is not None else "NOT_FOUND",
                "is_shipping_charge": True,
            }
            if not result[shipping_expected_key]["ok"]:
                print(
                    f"[ProductManager.verify_item_qty] ❌ Shipping order={current_order} "
                    f"expected={ship_cost_val:.2f} POS={pos_shipping_amount} "
                    f"qty={actual_shipping_qty}"
                )

        # ⚠️ [SELF-VERIFICATION GUARD 2] ตรวจจับสินค้าส่วนเกิน/ตกค้างบน POS (Bidirectional Check)
        for pos_sku, actual_qty in pos_data.items():
            is_expected_shipping = (
                ship_cost_val > 0
                and str(pos_sku).strip().upper() == "SV0-000101"
                and shipping_expected_key is not None
            )
            if pos_sku not in expected_qtys and not is_expected_shipping:
                print(
                    f"❌ [Self-Verification] ตรวจพบสินค้าแปลกปลอม/ตกค้างบน POS: {pos_sku} "
                    f"(จำนวน: {actual_qty}) ซึ่งไม่อยู่ในรายการคำสั่งซื้อของ Order {self.app.order}!"
                )
                result[pos_sku] = {
                    "expected": 0,
                    "actual": actual_qty,
                    "ok": False
                }

        return result

    # ══════════════════════════════════════════════════════════════════════════
    # [!]  VERIFY ITEM PRICE  — เช็คราคาขายบน POS vs input data
    # ══════════════════════════════════════════════════════════════════════════
    @staticmethod
    def _read_text(el) -> str:
        """
        อ่านข้อความของ element
        ใช้ .text ก่อน (เหมือนเดิม) ถ้าว่าง (เช่น element ถูกซ่อนด้วย ng-hide ตอนอยู่หน้า Payment)
        จึง fallback ไปอ่าน textContent ซึ่งไม่ขึ้นกับการแสดงผล
        """
        text = (el.text or "").strip()
        if not text:
            text = (el.get_attribute("textContent") or "").strip()
        return text

    def verify_item_price(self) -> dict[str, dict]:
        """
        เปรียบเทียบราคาขายบน POS กับ input data

        Returns
        -------
        dict  —  { sku: { "expected": float, "actual": float/"NOT_FOUND", "ok": bool } }

        TODO: ปรับ XPATH_UNIT_PRICE และ COL_PRICE ให้ตรงกับหน้า POS จริง
        """
        time.sleep(0.5)

        sku_elements = self.driver.find_elements(By.XPATH, self.XPATH_SKU_TEXTS)
        price_elements = self.driver.find_elements(By.XPATH, self.XPATH_UNIT_PRICE)
        qty_elements = self.driver.find_elements(By.XPATH, self.XPATH_QTY_DISPLAY)

        pos_prices: dict[str, float] = {}
        # print("zip(sku_elements, price_elements, qty_elements): ",
        #       list(zip(sku_elements, price_elements, qty_elements)))
        for sku_el, price_el, qty_el in zip(sku_elements, price_elements, qty_elements):
            try:
                sku_text = self._read_text(sku_el)
                qty_text = float(self._read_text(qty_el))
                price_text = self._read_text(price_el)

                # ลบ comma และ symbol ก่อน parse  เช่น "1,500.00" → 1500.0
                before_decimal = price_text.split('.')[0]
                price_val = float(re.sub(r'[^0-9]', '', before_decimal))
                price_val = price_val / qty_text if qty_text != 0 else 1.0  # ป้องกันหารด้วยศูนย์
                pos_prices[sku_text] = float(price_val)
            except Exception as e:
                print(f"[ProductManager.verify_item_price] parse error: {e}")

        print("pos_prices: ", pos_prices)

        result: dict[str, dict] = {}
        all_items = self.app.items + [self.shipping_dict] if self.app.cus_ship_cost.get() else self.app.items
        
        # Group items by the raw SKU pattern to calculate aggregated expected prices
        aggregated_items = {}
        for item in all_items:
            sku_key = item.get(self.COL_SKU)
            if not sku_key:
                continue
            price_val = float(str(item.get(self.COL_PRICE, 0)).replace(",", ""))
            qty_val = float(str(item.get(self.COL_QTY, 1)).replace(",", ""))
            shopee_discount = float(str(item.get("ส่วนลดจาก Shopee", 0)).replace(",", ""))
            
            if sku_key not in aggregated_items:
                aggregated_items[sku_key] = {
                    "total_qty": qty_val,
                    "total_price": price_val * qty_val,
                    "total_discount": shopee_discount
                }
            else:
                aggregated_items[sku_key]["total_qty"] += qty_val
                aggregated_items[sku_key]["total_price"] += price_val * qty_val
                aggregated_items[sku_key]["total_discount"] += shopee_discount

        for sku_key, data in aggregated_items.items():
            total_qty = data["total_qty"]
            if total_qty == 0:
                total_qty = 1.0

            # อิงราคาเป้าหมายจาก Single Source of Truth (OrderFinancials) ที่รวม Seller Voucher แล้ว
            if hasattr(self.app, 'financials') and self.app.financials and sku_key in self.app.financials.item_expected_prices:
                expected = self.app.financials.item_expected_prices[sku_key]
            else:
                expected = (data["total_price"] + data["total_discount"]) / total_qty
            
            skus = self.app.correct_sku_pattern(sku_key)
            actual = 0.0
            for sku in skus:
                val = pos_prices.get(sku, "NOT_FOUND")
                if val == "NOT_FOUND":
                    actual = "NOT_FOUND"
                    break
                actual += float(val)
            
            ok = (actual == expected) if actual != "NOT_FOUND" else False
            diff = expected - actual if actual != "NOT_FOUND" else "NOT_FOUND"
            # qty ใช้คำนวณยอดรวมบน POS = actual (ราคาต่อหน่วย) x qty จากชุดข้อมูลเดียวกัน
            result[sku_key] = {"expected": expected, "actual": actual, "diff": diff, "ok": ok,
                               "qty": total_qty}
            status_icon = "[OK]" if ok else "[FAIL]"
            try:
                print(
                    f"[ProductManager.verify_item_price] {status_icon} "
                    f"SKU={sku_key}  expected={expected}  actual={actual}"
                )
            except Exception:
                pass

        return result

    # ══════════════════════════════════════════════════════════════════════════
    # [!]  VERIFY TOTAL PRICE  — เช็คยอดรวมทั้งหมด
    # ══════════════════════════════════════════════════════════════════════════
    def verify_total_price(self) -> dict:
        """
        เปรียบเทียบ Grand Total ที่แสดงบน POS กับผลรวมที่คำนวณจาก input data

        Returns
        -------
        dict  —  { "expected": float, "actual": float/"NOT_FOUND", "ok": bool }

        TODO: ปรับ XPATH_TOTAL_PRICE ให้ตรงกับหน้า POS จริง และปรับ COL_SUBTOTAL / COL_PRICE ให้ถูกต้อง
        """
        # คำนวณ expected จาก input data (อิง Single Source of Truth จาก self.app.financials ที่คำนวณยอดตะกร้าหลังหัก CP)
        if hasattr(self.app, 'financials') and self.app.financials and getattr(self.app.financials, 'total_cart_price', 0) > 0:
            expected_total = float(self.app.financials.total_cart_price)
        else:
            expected_total = 0.0
            all_items = self.app.items + [self.shipping_dict] if self.app.cus_ship_cost.get() else self.app.items
            print("all_items: ", all_items)
            for item in all_items:
                try:
                    subtotal = float(str(item.get(self.COL_SUBTOTAL, 0)).replace(",", ""))
                    shopee_discount = float(str(item.get("ส่วนลดจาก Shopee", 0)).replace(",", ""))
                    expected_total += (subtotal + shopee_discount)
                except Exception as e:
                    print(f"[ProductManager.verify_total_price] calc error: {e}")

        # ดึง grand total จากหน้า POS
        actual_total: float | str = "NOT_FOUND"
        try:
            total_el = self.driver.find_element(By.XPATH, self.XPATH_TOTAL_PRICE)
            total_text = total_el.text.strip()
            total_text = total_el.text.split('.')[0]
            actual_total = float(total_text.replace(",", "").replace("฿", "").strip())
        except Exception as e:
            print(f"[ProductManager.verify_total_price] cannot read total: {e}")

        ok = (actual_total == expected_total) if actual_total != "NOT_FOUND" else False

        status_icon = "✅" if ok else "❌"
        print(
            f"[ProductManager.verify_total_price] {status_icon} "
            f"expected={expected_total}  actual={actual_total}"
        )

        return {"expected": expected_total, "actual": actual_total, "ok": ok}

    # ══════════════════════════════════════════════════════════════════════════
    # Convenience: รัน verify ทั้งหมดพร้อมกัน
    # ══════════════════════════════════════════════════════════════════════════
    def verify_all(self) -> dict:
        """
        รัน verify_item_qty, verify_item_price, verify_total_price พร้อมกัน
        แล้ว return ผลรวม

        Returns
        -------
        {
          "qty"   : { sku: {...} },
          "price" : { sku: {...} },
          "total" : { ... },
          "all_ok": bool
        }
        """
        qty_result = self.verify_item_qty()
        price_result = self.verify_item_price()
        total_result = self.verify_total_price()

        all_ok = (
            all(v["ok"] for v in qty_result.values())
            and all(v["ok"] for v in price_result.values())
            and total_result["ok"]
        )

        return {
            "qty": qty_result,
            "price": price_result,
            "total": total_result,
            "all_ok": all_ok,
        }
