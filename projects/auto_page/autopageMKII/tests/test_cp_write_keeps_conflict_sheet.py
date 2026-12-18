import os
import tempfile
import unittest

import pandas as pd

from functions.pos.pricing_engine import _write_first_sheet_keep_others


class TestCpWriteKeepsConflictSheet(unittest.TestCase):
    """การเขียน cp_data ต้องไม่ทำให้ชีต conflict_resolver (admin_selection) หาย"""

    def _make_workbook(self, path):
        cp = pd.DataFrame([{"sku": "MNL-002548", "sale_price": 3000, "cp_name": ""}])
        conf = pd.DataFrame([{
            "sku": "MNL-002548", "marketplace": "SHOPEE", "sale_price": 3000,
            "suggested_winner": "CP2612010054", "admin_selection": "CP2612030009 CP2612020023",
            "status": "APPROVED",
        }])
        with pd.ExcelWriter(path, engine="openpyxl") as w:
            cp.to_excel(w, sheet_name="Sheet1", index=False)
            conf.to_excel(w, sheet_name="conflict_resolver", index=False)

    def test_write_first_sheet_keeps_admin_selection_and_updates_cp_rows(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "cp_data.xlsx")
            self._make_workbook(path)

            new_cp = pd.DataFrame([
                {"sku": "MNL-002548", "sale_price": 3000, "cp_name": ""},
                {"sku": "PR5-000631", "sale_price": 1659, "cp_name": ""},
            ])
            _write_first_sheet_keep_others(path, new_cp)

            with pd.ExcelFile(path) as xl:
                self.assertEqual(xl.sheet_names, ["Sheet1", "conflict_resolver"])

            conf = pd.read_excel(path, sheet_name="conflict_resolver", dtype=str, keep_default_na=False)
            self.assertEqual(len(conf), 1)
            self.assertEqual(conf.iloc[0]["admin_selection"], "CP2612030009 CP2612020023")
            self.assertEqual(conf.iloc[0]["status"], "APPROVED")

            cp = pd.read_excel(path, sheet_name="Sheet1")
            self.assertEqual(len(cp), 2)
            self.assertIn("PR5-000631", set(cp["sku"].astype(str)))

    def test_write_creates_file_when_missing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "new_cp.xlsx")
            df = pd.DataFrame([{"sku": "MNL-002548", "sale_price": 3000}])
            _write_first_sheet_keep_others(path, df)
            with pd.ExcelFile(path) as xl:
                self.assertEqual(xl.sheet_names, ["Sheet1"])
            self.assertEqual(len(pd.read_excel(path)), 1)


if __name__ == "__main__":
    unittest.main()
