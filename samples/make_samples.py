"""Makes the two sample papers in this folder. Every name, number and address in them is invented.
Needs reportlab and openpyxl:  python samples/make_samples.py"""
import os

import openpyxl
from openpyxl.styles import Font, PatternFill
from reportlab.pdfgen import canvas

HERE = os.path.dirname(os.path.abspath(__file__))
GOODS = [("63049249", "COTTON CUSHION COVERS", 2400, 2.1), ("63026090", "COTTON TERRY BATH TOWELS", 3600, 3.25),
         ("63041910", "PRINTED COTTON BED SPREADS", 900, 11.4), ("57050042", "HAND WOVEN COTTON RUGS", 640, 8.75),
         ("63029190", "COTTON TABLE LINEN SETS", 1200, 4.6)]
# name, cartons, length, width, height (cm), gross kg each
CARTONS = [("Cushion covers", 120, 60, 40, 40, 9.5), ("Terry bath towels", 180, 60, 45, 45, 14.2), ("Bed spreads", 90, 75, 50, 45, 16.8),
           ("Cotton rugs", 64, 90, 60, 40, 21.5), ("Table linen sets", 100, 50, 40, 35, 8.4)]
PACKAGES = sum(c[1] for c in CARTONS)
GROSS = sum(c[1] * c[5] for c in CARTONS)


def checklist(path):
    pdf = canvas.Canvas(path, pagesize=(595, 842), invariant=1)
    pdf.setTitle("Sample checklist")
    y = 806

    def row(left, right="", bold=False, size=8.5):
        nonlocal y
        pdf.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        pdf.drawString(28, y, left)
        pdf.drawString(312, y, right)
        y -= 13

    def rule():
        nonlocal y
        pdf.setLineWidth(.6)
        pdf.line(28, y + 6, 567, y + 6)
        y -= 7

    row("SAMPLE CUSTOMS BROKERS", bold=True, size=12)
    row("CHECK LIST - Shipping Bill", bold=True, size=11)
    row("S.B No & Date : 1234567 12/01/2027", "Printed On :12/01/2027")
    rule()
    row("Job No & Date : 501 - 12/01/2027", "File Ref. No : 2701SX042")
    row("Custom House : INMAA1 - CusHouse, Chennai")
    rule()
    for left, right in (
            ("Exporter Details :", "Consignee Details :"), ("0000000001 PAN :AAAAA0000A", "NORTHWIND HOMEWARE GMBH"),
            ("MARIGOLD HOME TEXTILES", "12 BEISPIELSTRASSE,"), ("Branch Sr.No: 0", "20095 HAMBURG"),
            ("18 SAMPLE STREET, EXAMPLE NAGAR,", "GERMANY"), ("KARUR", ""), ("TAMIL NADU 639000", ""),
            ("GSTN Type / ID : GSN / 33AAAAA0000A1Z5", "AD Code : 0000001"), ("Type Of Exporter : [R] - Merchant Exporter", "SEAL Type : Warehouse"),
            ("Port Discharge : HAMBURG-DEHAM", "Total Packages : %d CTN" % PACKAGES), ("Country Discharge : GERMANY-DE", "Loose Packets :"),
            ("Port Final Dest : HAMBURG-DEHAM", "Net Weight : %.3f KGS" % (GROSS * .92)), ("Country Final Dest : GERMANY-DE", "No Of Containers :"),
            ("Gross Weight : %.3f KGS" % GROSS, "NFEI Type :"), ("Marks & Nos : NORTHWIND", "RBI Waiver Date :")):
        row(left, right)
    rule()
    row("INVOICE DETAILS", "No Of Invoices : 1", True)
    row("Invoice No : MHT/042/26-27 Invoice Date : 11/01/2027")
    row("Currency Code : USD")
    row("Exchange Rate : 90.00")
    rule()
    row("ITEMS OF EXPORT", bold=True)
    row("SLNo RITC Description")
    row("Quantity Units Item Rate Per Unit Value (FC)")
    rule()
    for i, (code, name, qty, rate) in enumerate(GOODS, 1):
        row("%d %s %s" % (i, code, name))
        row("%d PCS %.5f 1 PCS %.2f" % (qty, rate, qty * rate))
    rule()
    row("Sample only. Every name, number and address on this page is invented.")
    pdf.save()


def packing_list(path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Packing List"
    ws.append(["PACKING LIST (sample, all details invented)"])
    ws.append([])
    ws.append(["Item name", "No of cartons", "Length cm", "Width cm", "Height cm", "Gross wt per carton"])
    for c in ws[1] + ws[3]:
        c.font = Font(bold=True)
    for c in ws[3]:
        c.fill = PatternFill("solid", start_color="DCE8F2")
    for row in CARTONS:
        ws.append(row)
    for col, width in zip("ABCDEF", (24, 15, 12, 12, 12, 20)):
        ws.column_dimensions[col].width = width
    wb.save(path)


if __name__ == "__main__":
    checklist(os.path.join(HERE, "sample-checklist.pdf"))
    packing_list(os.path.join(HERE, "sample-packing-list.xlsx"))
