"""หน้าต่างดูข้อมูลในไฟล์ Accel (อ่านอย่างเดียว) เลือกชีตได้ทุกชีต

- ไม่เขียนไฟล์ อ่านด้วย pandas เท่านั้น จึงไม่มีความเสี่ยงไฟล์เสียจากหน้านี้
- ชีตเริ่มต้นคือ Processed_Logs (ถ้ามี) เปลี่ยนชีตได้จากตัวเลือกด้านบน
- โหลดใหม่อัตโนมัติเมื่อ mtime/ขนาดไฟล์เปลี่ยน (บอทบันทึกใหม่)
- ค้นหาได้ทุกคอลัมน์ และเรียงลำดับโดยคลิกหัวคอลัมน์
- ลากเส้นคั่นหัวคอลัมน์เพื่อปรับความกว้างได้ (ค่าเต็มแสดงได้เมื่อขยาย)
- คลิกเซลล์แล้ว Ctrl+C คัดลอกเฉพาะค่าในเซลล์นั้น (ถ้าแถวนั้นยังถูกเลือกอยู่)
- Ctrl+Shift+C คัดลอกทั้งแถวที่เลือก เป็นข้อความแยกด้วย tab (วางใน Excel แยกช่องได้)
- หน้าต่างไม่ใช้ grab_set / topmost เพื่อให้ใช้หน้าหลักได้ตามปกติ
"""
import os
import tkinter as tk
from tkinter import font as tkfont
from tkinter import messagebox, ttk

import customtkinter as ctk
import pandas as pd

SHEET_NAME = "Processed_Logs"
COLUMNS = ["timestamp", "tracking", "orders", "bill_no", "price",
           "sn", "status", "error_category", "remark"]
POLL_MS = 1500
MAX_COL_PX = 420      # ความกว้างเริ่มต้นสูงสุดของคอลัมน์ (ผู้ใช้ลากขยายได้เอง)
WIDTH_SAMPLE = 300    # จำนวนแถวที่ใช้คำนวณความกว้างเริ่มต้น

BG = "#ffffff"
ERR_FG = "#b00020"
VK_C = 67  # keycode ของปุ่ม C บน Windows (ใช้ได้กับ layout ไทยด้วย)
VK_A = 65  # keycode ของปุ่ม A บน Windows


# ---------- ฟังก์ชันล้วน (ทดสอบได้โดยไม่ต้องเปิด GUI) ----------

def _cell(value) -> str:
    return "" if value is None else str(value)


def list_sheets(path: str) -> list:
    """ชื่อชีตทั้งหมดในไฟล์ตามลำดับในไฟล์"""
    with pd.ExcelFile(path) as xls:
        return list(xls.sheet_names)


def read_sheet(path: str, sheet: str):
    """อ่านชีตคืน (headers, rows): headers = ชื่อคอลัมน์ (ว่างจะตั้งชื่อ Column N), rows = list[list[str]]
    ค่าว่างใน Excel เป็น '' (ไม่ใช่ 'nan') และเก็บเลข 0 นำหน้าไว้เป็นข้อความ"""
    df = pd.read_excel(path, sheet_name=sheet, dtype=str, keep_default_na=False)
    headers = []
    for i, c in enumerate(df.columns):
        name = str(c).strip()
        # หัวว่างใน Excel pandas ตั้งเป็น "Unnamed: N" ให้แสดงเป็น Column N แทน
        unnamed = not name or name.startswith("Unnamed: ")
        headers.append(f"Column {i + 1}" if unnamed else name)
    rows = [[_cell(v) for v in rec] for rec in df.itertuples(index=False, name=None)]
    return headers, rows


def load_processed_logs(path: str):
    """อ่านชีต Processed_Logs คืน list ของแถว (list[str]) ตามลำดับ COLUMNS
    คอลัมน์ที่ไม่มีในไฟล์จะเป็นค่าว่าง"""
    headers, rows = read_sheet(path, SHEET_NAME)
    idx = [headers.index(c) if c in headers else None for c in COLUMNS]
    return [[(r[i] if i is not None and i < len(r) else "") for i in idx] for r in rows]


def filter_rows(rows, query: str):
    """กรองแถวที่มี substring ของ query ในค่าคอลัมน์ใดก็ได้ (ไม่สนตัวพิมพ์)"""
    q = (query or "").strip().lower()
    if not q:
        return list(rows)
    return [r for r in rows if any(q in c.lower() for c in r)]


def _sort_key(text: str):
    s = text.strip()
    try:
        return (0, float(s.replace(",", "")), "")
    except ValueError:
        return (1, 0.0, s.lower())


def sort_rows(rows, col: int, asc: bool = True):
    """เรียงตามคอลัมน์ col; ค่าว่างอยู่ท้ายเสมอ; ตัวเลขเรียงเป็นตัวเลข"""
    filled = [r for r in rows if r[col].strip()]
    empty = [r for r in rows if not r[col].strip()]
    filled.sort(key=lambda r: _sort_key(r[col]), reverse=not asc)
    return filled + empty


def _tsv_clean(text: str) -> str:
    return text.replace("\t", " ").replace("\r", " ").replace("\n", " ")


def cells_to_tsv(rows, r0: int, r1: int, c0: int, c1: int) -> str:
    """ข้อความของช่วงสี่เหลี่ยม (แถว r0..r1, คอลัมน์ c0..c1 รวมทั้งสองปลาย) แยกด้วย tab/ขึ้นบรรทัดใหม่"""
    return "\n".join(
        "\t".join(_tsv_clean(rows[r][c]) for c in range(c0, c1 + 1))
        for r in range(r0, r1 + 1))


def default_sheet(sheets) -> str:
    if SHEET_NAME in sheets:
        return SHEET_NAME
    return sheets[0] if sheets else ""


# ---------- หน้าต่าง ----------

_window = None  # singleton: เปิดซ้ำจะยกหน้าต่างเดิมขึ้นมา
_STYLE = "AccelView.Treeview"


def _alive(win) -> bool:
    try:
        return bool(win.winfo_exists())
    except tk.TclError:
        return False


def _resolve_path(app) -> str:
    accel = getattr(app, "accel_mode", None)
    return getattr(accel, "accel_file_dir", "") or ""


def _save_failed(app) -> bool:
    accel = getattr(app, "accel_mode", None)
    return bool(getattr(accel, "excel_save_failed", False))


def _file_key(path: str):
    try:
        st = os.stat(path)
        return (st.st_mtime, st.st_size)
    except OSError:
        return None


def _setup_style(win, font, bold):
    style = ttk.Style(win)
    style.configure(_STYLE, font=font, rowheight=22, background=BG,
                    fieldbackground=BG, borderwidth=0)
    style.configure(f"{_STYLE}.Heading", font=bold, padding=(4, 3))
    style.map(_STYLE, background=[("selected", "#cce5ff")],
              foreground=[("selected", "#000000")])
    return _STYLE


def _estimate_width(font, header: str, sample_values) -> int:
    px = font.measure(header) + 28  # เผื่อที่ลูกศรเรียงลำดับ
    for v in sample_values:
        px = max(px, font.measure(v) + 16)
    return min(px, MAX_COL_PX)


def open_accel_viewer_window(app):
    global _window
    if _window is not None and _alive(_window):
        _window.lift()
        return

    path = _resolve_path(app)
    if not path:
        messagebox.showwarning("Accel", "ยังไม่ได้เลือกไฟล์ Accel")
        return
    if not os.path.exists(path):
        messagebox.showerror("Accel", f"ไม่พบไฟล์ Accel: {path}")
        return
    try:
        sheets = list_sheets(path)
        sheet = default_sheet(sheets)
        headers, rows = read_sheet(path, sheet)
    except Exception as e:
        messagebox.showerror("Accel", f"อ่านไฟล์ Accel ไม่ได้ (อาจกำลังถูกเขียนหรือเปิดค้าง): {e}")
        return

    win = ctk.CTkToplevel(app.root if hasattr(app, "root") else app)
    win.geometry("1180x600")
    win.configure(fg_color=BG)
    _window = win

    state = {
        "sheet": sheet,
        "headers": headers,
        "all_rows": rows,
        "view": [],
        "sort_col": None,
        "asc": True,
        "mtime_key": None,
        "status": "",
        "after_id": None,
        "cell": None,  # (iid, ลำดับคอลัมน์) ของเซลล์ที่คลิกล่าสุด
    }
    state["mtime_key"] = _file_key(path)

    top = ctk.CTkFrame(win, fg_color=BG)
    top.pack(fill="x", padx=10, pady=(6, 0))
    ctk.CTkLabel(top, text="ชีต:").pack(side="left", padx=(0, 6))
    sheet_var = tk.StringVar(master=win, value=sheet)
    sheet_box = ttk.Combobox(top, textvariable=sheet_var, values=sheets,
                             state="readonly", width=32)
    sheet_box.pack(side="left")

    banner = ctk.CTkLabel(win, text="", text_color=ERR_FG, font=("tahoma", 11, "bold"), anchor="w")
    banner.pack(fill="x", padx=10, pady=(6, 0))

    search_var = tk.StringVar(master=win)
    search_entry = ctk.CTkEntry(win, textvariable=search_var, placeholder_text="ค้นหาทุกคอลัมน์…")
    search_entry.pack(fill="x", padx=10, pady=6)

    font = tkfont.Font(family="Consolas", size=10)
    bold = tkfont.Font(family="Consolas", size=10, weight="bold")
    style_name = _setup_style(win, font, bold)

    body = tk.Frame(win, bg=BG)
    body.pack(fill="both", expand=True, padx=10)
    yscroll = ttk.Scrollbar(body, orient="vertical")
    xscroll = ttk.Scrollbar(body, orient="horizontal")
    tree = ttk.Treeview(body, show="headings", selectmode="extended", style=style_name,
                        yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
    yscroll.config(command=tree.yview)
    xscroll.config(command=tree.xview)
    yscroll.pack(side="right", fill="y")
    xscroll.pack(side="bottom", fill="x")
    tree.pack(side="left", fill="both", expand=True)

    footer = ctk.CTkLabel(win, text="", text_color="#444444", font=("tahoma", 10), anchor="w")
    footer.pack(fill="x", padx=10, pady=4)

    def _set_title():
        win.title(f"Accel - {state['sheet']} (ดูอย่างเดียว)")

    def _ncols():
        return len(state["headers"])

    def _configure_columns():
        """ตั้งคอลัมน์ตามหัวของชีตปัจจุบัน (เรียกเมื่อเปลี่ยนชีตเท่านั้น เพื่อให้ความกว้างที่ผู้ใช้ลากไว้คงอยู่ตอนค้นหา/เรียง)"""
        ids = [f"c{i}" for i in range(_ncols())]
        tree.config(columns=ids)
        sample = [r for r in state["all_rows"][:WIDTH_SAMPLE]]
        for i, name in enumerate(state["headers"]):
            col_vals = [r[i] if i < len(r) else "" for r in sample]
            tree.heading(f"c{i}", text=name, anchor="w",
                         command=lambda c=i: _on_sort(c))
            tree.column(f"c{i}", width=_estimate_width(font, name, col_vals),
                        minwidth=40, stretch=False, anchor="w")

    def _render():
        filtered = filter_rows(state["all_rows"], search_var.get())
        if state["sort_col"] is not None:
            filtered = sort_rows(filtered, state["sort_col"], state["asc"])
        state["view"] = filtered

        for i, name in enumerate(state["headers"]):
            label = name
            if state["sort_col"] == i:
                label += " ▲" if state["asc"] else " ▼"
            tree.heading(f"c{i}", text=label)

        tree.delete(*tree.get_children())
        for r in filtered:
            tree.insert("", "end", values=list(r))

        banner.configure(text=(
            "⚠ ข้อมูลล่าสุดยังไม่ถูกบันทึกลงไฟล์ (ปิดไฟล์ Accel ใน Excel แล้วระบบจะบันทึกรอบถัดไป)"
            if _save_failed(app) else ""))
        _update_footer()

    def _update_footer():
        footer.configure(text=(
            f"แสดง {len(state['view'])}/{len(state['all_rows'])} แถว  |  {state['status']}  |  "
            f"{os.path.basename(_resolve_path(app))}"))

    def _on_sort(col):
        if state["sort_col"] == col:
            state["asc"] = not state["asc"]
        else:
            state["sort_col"], state["asc"] = col, True
        _render()

    def _switch_sheet(name):
        try:
            headers, rows = read_sheet(_resolve_path(app), name)
        except Exception as e:
            state["status"] = f"เปิดชีต {name} ไม่ได้ ({e.__class__.__name__})"
            sheet_var.set(state["sheet"])
            _update_footer()
            return
        state.update(sheet=name, headers=headers, all_rows=rows,
                     sort_col=None, asc=True, status="")
        sheet_var.set(name)
        _set_title()
        _configure_columns()
        _render()

    def _on_sheet_selected(_event=None):
        _switch_sheet(sheet_var.get())

    def _on_click(event):
        # จำเซลล์ที่คลิก เพื่อให้ Ctrl+C คัดลอกค่าเฉพาะเซลล์นั้น
        if tree.identify_region(event.x, event.y) != "cell":
            state["cell"] = None
            return
        iid = tree.identify_row(event.y)
        state["cell"] = None
        if not iid:
            return
        # หาคอลัมน์จากขอบเขตที่วาดจริง (bbox) เพราะ identify_column คลาดเคลื่อนที่รอยต่อคอลัมน์
        for i in range(_ncols()):
            box = tree.bbox(iid, f"#{i + 1}")
            if box and box[0] <= event.x < box[0] + box[2]:
                state["cell"] = (iid, i)
                return

    def _copy_cell(n, col):
        text = cells_to_tsv(state["view"], n, n, col, col)
        win.clipboard_clear()
        win.clipboard_append(text)
        state["status"] = f"คัดลอกเซลล์แล้ว (แถว {n + 1}, คอลัมน์ {col + 1})"
        _update_footer()
        return "break"

    def _copy_selection(_event=None, whole_row=False):
        items = tree.selection()
        if not items:
            return "break"
        # ลำดับแถวตามที่แสดงอยู่ในตาราง
        order = {iid: n for n, iid in enumerate(tree.get_children())}
        cell = state.get("cell")
        if not whole_row and cell and cell[0] in items and cell[0] in order \
                and 0 <= cell[1] < _ncols():
            return _copy_cell(order[cell[0]], cell[1])
        idxs = sorted(order[iid] for iid in items)
        # คัดลอกเฉพาะแถวที่เลือก (ค่าเต็ม) เรียงตามที่แสดงในตาราง
        tsv = "\n".join(cells_to_tsv(state["view"], n, n, 0, _ncols() - 1) for n in idxs)
        win.clipboard_clear()
        win.clipboard_append(tsv)
        state["status"] = f"คัดลอกแล้ว {len(idxs)} แถว"
        _update_footer()
        return "break"

    def _select_all(_event=None):
        tree.selection_set(tree.get_children())
        return "break"

    def _on_key(event):
        # ใช้ keycode แทน keysym เพื่อให้ Ctrl+C / Ctrl+A ทำงานกับ layout ไทยด้วย
        if event.keycode == VK_C:
            shift = bool(event.state & 0x0001)
            return _copy_selection(whole_row=shift)
        if event.keycode == VK_A:
            return _select_all()
        return None

    def _reload_if_changed():
        if not win.winfo_exists():
            return
        current = _resolve_path(app)
        key = _file_key(current)
        if key is not None and key != state["mtime_key"]:
            try:
                state["mtime_key"] = key
                headers, rows = read_sheet(current, state["sheet"])
                state["all_rows"] = rows
                if headers != state["headers"]:
                    state["headers"] = headers
                    _configure_columns()
                state["status"] = "โหลดข้อมูลใหม่แล้ว"
                _render()
            except Exception as e:
                state["status"] = f"อ่านข้อมูลใหม่ไม่ได้ ใช้ข้อมูลเดิม ({e.__class__.__name__})"
                _update_footer()
        else:
            # อัปเดตแถบเตือนการบันทึกแม้ไฟล์ไม่เปลี่ยน
            banner.configure(text=(
                "⚠ ข้อมูลล่าสุดยังไม่ถูกบันทึกลงไฟล์ (ปิดไฟล์ Accel ใน Excel แล้วระบบจะบันทึกรอบถัดไป)"
                if _save_failed(app) else ""))
        state["after_id"] = win.after(POLL_MS, _reload_if_changed)

    def _close():
        global _window
        _window = None
        if state.get("after_id"):
            win.after_cancel(state["after_id"])
        win.destroy()

    sheet_box.bind("<<ComboboxSelected>>", _on_sheet_selected)
    tree.bind("<Button-1>", _on_click, add="+")
    tree.bind("<Control-KeyPress>", _on_key)
    search_var.trace_add("write", lambda *_: _render())
    win.protocol("WM_DELETE_WINDOW", _close)

    _set_title()
    _configure_columns()
    _render()
    state["after_id"] = win.after(POLL_MS, _reload_if_changed)
    tree.focus_set()
