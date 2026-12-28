"""Parsers and Excel generators, checked against the invented papers in samples/. Run: python -m unittest discover tests"""
import glob
import io
import os
import re
import sys
import tempfile
import unittest
import warnings
import zipfile

warnings.simplefilter("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "server"))
import openpyxl  # noqa: E402
from lk import documents as doc, parsers  # noqa: E402
from lk.db import DB, ROW_FIELDS, TEXT_FIELDS  # noqa: E402

SAMPLES = os.path.join(HERE, "..", "samples")


def job(**kw):
    j = {k: "" for k in TEXT_FIELDS}
    j.update({k: [] for k in ROW_FIELDS}, job_no="J1", type="sea_export")
    kw = {**kw, **DB.clean_job(kw)}
    j.update(kw)
    return j


def text_of(data):
    ws = openpyxl.load_workbook(io.BytesIO(data)).worksheets[0]
    return "\n".join(str(c.value) for row in ws.iter_rows() for c in row if c.value is not None)


def sample(name):
    path = glob.glob(os.path.join(SAMPLES, name))[0]
    with open(path, "rb") as f:
        return parsers.parse_file(f.read(), os.path.basename(path))


CHARGES = [("O/F  - USD20  x Ex.rate Rs.98.50", 1970), ("FUEL SURCHARGE USD65 x Rs.98.50", 6403), ("BL CHARGES", 4500), ("surrender BL", 3500),
           ("SEAL", 1250), ("SSR", 1500), ("TRANSPORT", 9500), ("LOADING", 1000), ("CFS", 5782), ("SURVEY", 650), ("DOCS", 500),
           ("EIR", 250), ("HANDLING", 4000), ("TRANSHIPMENT", 750), ("SERVICE CHARGES", 1620)]


class Billing(unittest.TestCase):
    def test_totals(self):
        t = doc.billing_totals([{"description": d, "amount": a, "gst": ""} for d, a in CHARGES])
        self.assertEqual([t[k] for k in ("taxable", "cgst", "sgst", "grand", "tds", "payable")],
                         [43175, 3757.7, 3757.7, 50690.4, 863.5, 49826.9])

    def test_row_counts(self):
        for n in (0, 1, 3, 15, 22):
            rows = [{"description": "CHARGE %d" % i, "amount": 100, "gst": 18} for i in range(n)]
            ws = openpyxl.load_workbook(io.BytesIO(doc.billing_sheet(job(billing_charges=rows, shipper="ACME\nX")))).active
            r = next(r for r in range(20, 60) if ws.cell(r, 3).value == "Total Payable Amount")
            self.assertEqual(ws.cell(r, 7).value, 116 * n)
            self.assertIn("C%d:F%d" % (r, r), [str(m) for m in ws.merged_cells.ranges])


class Leaks(unittest.TestCase):
    """A document must hold nothing from any other customer."""
    PRIVATE = r"mailto:|@(?!lead)[\w-]+\.\w+|tel:|\b\d\d[A-Z]{5}\d{4}[A-Z]\w{3}\b|\b[A-Z]{5}\d{4}[A-Z]\b|\b[A-Z]{3}U-?\d{7}\b"

    def test_templates_are_blank(self):
        for path in glob.glob(os.path.join(doc.TEMPLATES, "*.xlsx")):
            with self.subTest(path=os.path.basename(path)), zipfile.ZipFile(path) as z:
                parts = {n: z.read(n).decode("utf8", "ignore") for n in z.namelist()}
                self.assertEqual(re.findall(self.PRIVATE, " ".join(v for n, v in parts.items() if "styles" not in n and "theme" not in n)), [])
                self.assertFalse(any("<hyperlink" in v for v in parts.values()))

    def test_old_values_and_links_are_cleared(self):
        """Even if somebody saves a filled-in template, the next document starts empty."""
        plan = {"bl_cotton": "A7 A17 E22 C40 A52", "bl_pemi": "A7 A15 C42 A49", "bl_sakthi": "A7 A22 C48 A52", "bl_standard": "A2 A3 C9 A20",
                "billing": "E2 E7 D22", "invoice": "B4 B12 G3 C24 E40", "packing": "B4 B9 G3 D24"}
        home = doc.TEMPLATES
        with tempfile.TemporaryDirectory() as d:
            for path in glob.glob(os.path.join(home, "*.xlsx")):
                name = os.path.basename(path)[:-5]
                wb = openpyxl.load_workbook(path)
                for cell in plan.get(name, "").split():
                    wb.active[cell] = "SOMEONE ELSE"
                    wb.active[cell].hyperlink = "mailto:someone@else.test"
                wb.save(os.path.join(d, name + ".xlsx"))
            doc.TEMPLATES = d
            try:
                for kind in ("bl", "awb", "billing", "invoice", "packing"):
                    for layout in ("cotton", "pemi", "sakthi", "standard") if kind == "bl" else ("",):
                        with self.subTest(kind=kind, layout=layout):
                            _, data = doc.build(job(bl_template=layout, shipper="ZED LTD", consignee="YAK INC"), kind, {"tds_percent": 2})
                            with zipfile.ZipFile(io.BytesIO(data)) as z:
                                self.assertNotRegex(" ".join(z.read(n).decode("utf8", "ignore") for n in z.namelist()), r"(?i)someone")
            finally:
                doc.TEMPLATES = home


class Bl(unittest.TestCase):
    def test_everything_lands(self):
        boxes = [{"container_no": "MSMU72251%02d" % i, "size": "40'HC", "seal_no": "SEAL%d" % i, "pkgs": "10", "gross_wt": 5, "cbm": 1.5} for i in range(7)]
        for n in (0, 1, 2, 3, 7):
            for layout in ("cotton", "pemi", "sakthi", "standard"):
                with self.subTest(n=n, layout=layout):
                    j = job(bl_template=layout, shipper="\n".join("SHIP LINE %d" % i for i in range(12)), consignee="CONS",
                            notify="NOTI", also_notify="ALSO ME", cargo_desc="\n".join("GOODS %d" % i for i in range(20)),
                            total_pkgs="70 CARTONS", gross_weight="8,000.50 KGS", net_weight="7000 KGS", hs_code="12345678",
                            invoice_no_date="INV9 DT. 1.1.26", sb_no_date="777", containers=boxes[:n], payment_mode="PREPAID",
                            special_instructions="TEN FREE DAYS", marks_nos="M1\nM2")
                    t = text_of(doc.bl_instructions(j))
                    for want in ["SHIP LINE 11", "GOODS 19", "ALSO ME", "12345678", "INV9", "777", "FREIGHT PREPAID", "TEN FREE DAYS", "M2", "7000"] + \
                            [b[k] for b in boxes[:n] for k in ("container_no", "seal_no")]:
                        self.assertIn(want, t)


class Invoice(unittest.TestCase):
    def test_totals_and_many_rows(self):
        for n in (1, 6, 40):
            items = [{"description": "ITEM %d" % i, "qty": 1000, "rate": 12.5, "net_wt": 2, "gross_wt": 3} for i in range(n)]
            t = text_of(doc.trade_document(job(cargo_items=items), False))
            self.assertIn("ITEM %d" % (n - 1), t)
            self.assertIn(str(12500 * n), t)
            self.assertIn(doc.money_words(12500.0 * n), t)
            self.assertIn("ITEM %d" % (n - 1), text_of(doc.trade_document(job(cargo_items=items), True)))

    def test_long_lines_fit(self):
        """A long line may not run under the next box: it has its whole box and shrinks."""
        long = "118 VERY LONG SAMPLE ROAD, SECOND EXAMPLE NAGAR, SOMEWHERE POST, TAMIL NADU 600000, INDIA"
        j = job(shipper=long, consignee=long, port_of_discharge="DALLAS FORT WORTH REGIONAL", payment_mode="COLLECT",
                billing_charges=[{"description": long, "amount": 5}])
        for kind in ("invoice", "packing", "awb", "billing"):
            ws = openpyxl.load_workbook(io.BytesIO(doc.build(j, kind, {"tds_percent": 2})[1])).active
            cells = [c for row in ws.iter_rows() for c in row if c.value in (long, "DALLAS FORT WORTH REGIONAL")]
            self.assertTrue(cells, kind)
            for c in cells:
                self.assertTrue(c.alignment.shrink_to_fit and not c.alignment.wrap_text, (kind, c.coordinate))
        ws = openpyxl.load_workbook(io.BytesIO(doc.build(j, "bl", {"tds_percent": 2})[1])).active
        self.assertIn("C15:D15", [str(m) for m in ws.merged_cells.ranges])

    def test_words(self):
        self.assertEqual(doc.money_words(9291.90), "SAY USD NINE THOUSAND TWO HUNDRED AND NINETY ONE AND CENTS NINETY ONLY")
        self.assertEqual(doc.money_words(500000), "SAY USD FIVE HUNDRED THOUSAND ONLY")
        self.assertEqual(doc.money_words(0), "SAY USD ZERO ONLY")


class Parsing(unittest.TestCase):
    def test_checklist(self):
        kind, d = sample("sample-checklist.pdf")
        self.assertEqual((kind, d["type"], d["job_no"], d["total_pkgs"], d["port_of_discharge"], len(d["cargo_items"])),
                         ("checklist", "sea_export", "2701SX042", "554 CARTONS", "HAMBURG", 5))
        self.assertEqual((d["shipper"].split("\n")[0], d["consignee"].split("\n")[-1]), ("MARIGOLD HOME TEXTILES", "GERMANY"))
        self.assertEqual(sum(i["qty"] * i["rate"] for i in d["cargo_items"]), 38120)

    def test_cartons(self):
        with open(os.path.join(SAMPLES, "sample-packing-list.xlsx"), "rb") as f:
            c = parsers.parse_cartons(f.read(), "sample-packing-list.xlsx")
        self.assertEqual(sum(i["qty"] for i in c), 554)
        self.assertAlmostEqual(sum(i["qty"] * i["length"] * i["width"] * i["height"] for i in c) / 1e6, 69.4015)


if __name__ == "__main__":
    unittest.main()
