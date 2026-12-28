"""The office's cargo arrival notice cum invoice, for sea and air. Shipments that leave get the same form as a departure notice."""
import io
import os
import re
from datetime import date

import openpyxl
from openpyxl.drawing.image import Image
from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
from openpyxl.drawing.xdr import XDRPositiveSize2D
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils.units import pixels_to_EMU

from .db import Invalid, default_gst, number
from .documents import ROOT, cbm_of, lines_of, packages, weight, words

LOGO = os.path.join(os.path.dirname(ROOT), "web", "logo.png")
MONEY = r"[>=10000000]##\,##\,##\,##0.00;[>=100000]##\,##\,##0.00;#,##0.00"
WIDTHS = (27, 7, 8, 9, 11, 13, 7, 9, 7, 16, 6)
HEADS = ("PARTICULARS", "CTNS", "UNIT", "BASIS", "RATE", "AMT", "CUR", "R.O.E", "CUR", "AMOUNT", "VAT")
OFFICE = ("Pragati Towers, New No. 261,", "4th Floor, Linghi Chetty Street,", "Chennai - 600 001.", "P: 044 6672 8394, 2524 6920 / 21", "F: 044 6672 8399",
          "E: info@leadking.in | W: www.leadking.in")
RED, BLACK, GREY = "E4131B", Side(style="medium"), PatternFill("solid", start_color="D9D9D9")


def heading(jtype):
    return "CARGO %s NOTICE CUM INVOICE" % ("DEPARTURE" if jtype.endswith("export") else "ARRIVAL")


def rupee_words(n):
    """382779 -> THREE LAKHS EIGHTY TWO THOUSAND SEVEN HUNDRED AND SEVENTY NINE"""
    out, n = [], int(n)
    for size, one, many in ((10 ** 7, "CRORE", "CRORES"), (10 ** 5, "LAKH", "LAKHS")):
        if n >= size:
            top, n = divmod(n, size)
            out.append((rupee_words(top) if top > 99 else words(top)) + " " + (one if top == 1 else many))
    if n or not out:
        out.append(("AND " if out and n < 100 else "") + words(n))
    return " ".join(out)


def day(text):
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)", text or "")
    return "%s.%s.%s" % m.groups()[::-1] if m else text or ""


def is_freight(name):
    return bool(re.match(r"\s*[oa][/ ]?f\b|\s*freight\b", name, re.I) or re.search(r"\b(ocean|sea|air)\s*freight", name, re.I))


def per_unit(job, amount):
    """How the freight was charged, but only where quantity x rate gives exactly the amount -> unit, quantity, rate"""
    boxes = job["containers"]
    sizes = {c.get("size") for c in boxes}
    if job["type"].startswith("air"):
        unit, n = "KGS", weight(job["chargeable_weight"])
    elif "LCL" in " ".join(str(s) for s in sizes).upper():
        unit, n = "CBM", cbm_of(job)
    elif boxes:
        unit, n = (" ".join(re.sub(r"[^A-Za-z0-9]+", " ", sizes.pop() or "FCL").split()) if len(sizes) == 1 else "FCL"), len(boxes)
    else:
        return "", 1, amount
    if isinstance(n, (int, float)) and n > 0:
        rate = round(amount / n, 2)
        if abs(round(rate * n, 2) - amount) < 0.005:
            return unit, n, rate
    return unit if unit not in ("KGS", "CBM") else "", 1, amount


def charge_rows(job):
    """-> name, unit, basis, rate, amount, currency, rate of exchange, rupees, GST %, freight or not"""
    rows = []
    for c in job["billing_charges"]:
        name = re.sub(r"\s*[-x]*\s*USD.*$", "", c["description"], flags=re.I).strip() or c["description"]
        rupees, usd = round(number(c["amount"]), 2), number(c.get("usd"))
        if not rupees:
            raise Invalid("Enter the amount for “%s” under Billing, or remove that charge." % name)
        main = is_freight(name)
        name = {"O": "OCEAN FREIGHT", "A": "AIR FREIGHT"}[name.strip()[0].upper()] if re.fullmatch(r"\s*[oa][/ ]?f\s*", name, re.I) else name.upper()
        amount, roe = (usd, number(job["exchange_rate"])) if usd else (rupees, 1)
        if usd and abs(usd * roe - rupees) > 1:
            roe = round(rupees / usd, 4)
        unit, n, rate = per_unit(job, amount) if main else ("", 1, amount)
        gst = number(c["gst"]) if c.get("gst") not in (None, "") else default_gst(c["description"])
        rows.append((name, unit, n, rate, amount, "USD" if usd else "INR", roe, rupees, gst, main))
    if not rows:
        raise Invalid("Enter the charges under Billing first. The notice is also the invoice.")
    return sorted(rows, key=lambda r: not r[-1])


def notice(job, settings, opts):
    air, away = job["type"].startswith("air"), job["type"].endswith("export")
    mode, way = "AIR" if air else "OCEAN", "EXPORT" if away else "IMPORT"
    rows = charge_rows(job)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Notice"
    for i, w in enumerate(WIDTHS):
        ws.column_dimensions["ABCDEFGHIJK"[i]].width = w

    def put(cell, value, last=None, bold=False, size=10, align="left", color="000000", font="Cambria", shrink=True):
        c = ws[cell]
        c.value = value if value not in ("", None) else None
        if isinstance(value, str):
            c.data_type = "s"  # a text that starts with = is not a formula
        c.font = Font(name=font, size=size, bold=bold, color=color)
        c.alignment = Alignment(horizontal=align, vertical="center", shrink_to_fit=shrink)
        if last:
            ws.merge_cells("%s:%s%d" % (cell, last, c.row))
        return c

    if os.path.isfile(LOGO):
        img = Image(LOGO)
        size = XDRPositiveSize2D(pixels_to_EMU(150), pixels_to_EMU(87))
        img.anchor = OneCellAnchor(_from=AnchorMarker(col=0, colOff=pixels_to_EMU(6), row=0, rowOff=pixels_to_EMU(6)), ext=size)  # clear of the frame
        ws.add_image(img)
    for r in range(1, 6):
        ws.row_dimensions[r].height = 15
    put("C6", str(opts.get("heading") or "").strip()[:80].upper() or heading(job["type"]), "H", True, 14, "center").fill = GREY
    ws.row_dimensions[6].height = 20

    first = lambda t: (lines_of(t) or [""])[0]
    own = job["shipper"] if away else job["consignee"]
    payer = job["bill_to"].strip()
    to = lines_of(own) if not payer or payer.upper() == first(own).upper() else [payer]
    put("A8", "To", size=11)
    put("F8", "Date", "G", size=11)
    put("H8", ": " + (day(str(opts.get("date") or "")) or date.today().strftime("%d.%m.%Y")), "K", size=11)
    if len(to) > 6:
        to[5:] = [", ".join(x.rstrip(",") for x in to[5:])]
    for i, line in enumerate(to):
        put("A%d" % (9 + i), line, "E")
    refs = ([("MAWB NO", job["mawb_no_date"]), ("HAWB NO", job["hawb_no_date"])] if air else [("MBL NO", job["mbl_no"]), ("HBL NO", job["hbl_no"])]) + \
        [("CONSIGNEE", first(job["consignee"])), ("JOB NO", job["job_no"])] + ([("INVOICE NO", job["closing_bill_no"])] if job["closing_bill_no"] else [])
    for i, (k, v) in enumerate(refs, 10):
        put("F%d" % i, k, "G")
        put("H%d" % i, ": " + v, "K")

    count, unit = packages(job)
    volume = cbm_of(job)
    kilos = lambda t: "%s KGS" % (("%.3f" % w).rstrip("0").rstrip(".") if isinstance(w, float) else w) if (w := weight(t)) else ""
    boxes = ", ".join(c["container_no"] + (" / " + c["size"] if c["size"] else "") for c in job["containers"] if c["container_no"])
    facts = [("SHIPPER", first(job["shipper"]), None, None), None,
             ("ORIGIN", job["port_of_loading"], "ETD", day(job["etd"])),
             ("DESTINATION", job["final_destination"] or job["port_of_discharge"], "ETA", day(job["eta"])),
             ("NO. OF PKGS", "%d %s" % (count, unit) if count else unit, "COMMODITY", first(job["cargo_desc"])),
             ("GROSS WEIGHT", kilos(job["gross_weight"]), "CHARGEABLE WT" if air else "VOLUME",
              kilos(job["chargeable_weight"]) if air else "%s CBM" % (("%g" % volume) if isinstance(volume, float) else volume) if volume else ""),
             ("CARRIER", job["carrier"], "FLIGHT" if air else "VESSEL", job["vessel_voyage"])]
    if boxes:
        facts.append(("CONTAINER", boxes, None, None))
    r = 16
    for f in facts:
        if f:
            put("A%d" % r, f[0])
            put("B%d" % r, ": " + f[1], "E" if f[2] else "K")
            if f[2]:
                put("F%d" % r, f[2], "G")
                put("H%d" % r, ": " + f[3], "K")
        r += 1

    r += 1
    for i, text in enumerate(HEADS):
        c = put("%s%d" % ("ABCDEFGHIJK"[i], r), text, align="center")
        c.fill, c.border = GREY, Border(left=Side(style="thin"), right=Side(style="thin"), top=BLACK, bottom=BLACK)
    r += 1
    for name, unit, n, rate, amount, cur, roe, rupees, gst, main in rows:
        for col, v in zip("ABCDEFGHIJK", (name, None, unit, n, rate, amount, cur, roe, "INR", rupees, "A")):
            c = put("%s%d" % (col, r), v, align="left" if col == "A" else "center" if col in "CGIK" else "right")
            c.number_format = MONEY if col in "EFJ" else "0.00##" if col == "H" and roe != 1 else "General"
        r += 1

    def total(text, value, bold=False, at="A"):
        nonlocal r
        put("%s%d" % (at, r), text, "H", bold)
        put("I%d" % r, value, "J", bold, align="right").number_format = MONEY
        r += 1

    r += 1
    paid = "PREPAID" if "PRE" in job["payment_mode"].upper() or away and not job["payment_mode"].strip() else "COLLECT"
    sums = [round(sum(x[7] for x in rows if x[9] is main), 2) for main in (True, False)]
    if any(x[9] for x in rows):
        total("TOTAL %s %s FREIGHT %s" % (mode, way, paid), sums[0], True)
    if not all(x[9] for x in rows):
        total("TOTAL %s CHARGES" % ("ORIGIN" if away else "DESTINATION"), sums[1], True)
    r += 1
    grand, said = sum(sums), []
    for main in (True, False):
        for gst in sorted({x[8] for x in rows if x[9] is main}):
            base = sum(x[7] for x in rows if x[9] is main and x[8] == gst)
            what = "%s FREIGHT" % mode if main else "OTHER CHARGES"
            said.append("%g%% ON %s" % (gst, what))
            for tax, share in (("CGST", gst / 2), ("SGST", gst / 2)) if opts.get("tax") == "split" else (("IGST", gst),):
                value = round(base * share / 100 + 1e-9, 2)
                grand += value
                total("GST ON %s   %g%% %s" % (what, share, tax), value)
    r += 1
    grand = int(grand + 0.5 + 1e-9)
    if grand < 0:
        raise Invalid("The charges add up to less than zero.")
    total("TOTAL AMOUNT", grand, True, "F")
    put("A%d" % r, "AMOUNT IN WORDS : %s ONLY" % rupee_words(grand), "K", True)
    for c in ws[r]:
        c.border = Border(top=BLACK)
    r += 2

    put("A%d" % r, "REMARKS :", "K", True)
    gstin = settings.get("gstin") or ""
    for text in ("Payment is due upon presentation. Interest will be charged at 2% per month on delayed payments.",
                 '1. Cheques should be drawn in favour of "Leadking Air Services Pvt. Ltd.," and payable at the location of the invoicing branch.',
                 "2. Cash up to Rs.10,000 may be paid at the office of the invoicing branch against appropriate receipt issued by the company.",
                 ("GST : %s - " % gstin if gstin else "") + "GST " + " AND ".join(said)):
        r += 1
        put("A%d" % r, text, "K", size=8, font="Calibri", bold=text.startswith("GST"))
    r += 2
    put("A%d" % r, "This is a computer generated invoice and does not require a signature", "K", size=8, align="center")
    r += 1
    for i, text in enumerate(OFFICE):
        r += 1
        put("A%d" % r, "   " + text, "D", size=8, color=RED, font="Calibri")
        if i == 2:
            put("F%d" % r, "ORIGINAL COPY", "J", True, 14, "center")
    for row in ws.iter_rows(min_row=1, max_row=r, max_col=11):
        for c in row:
            b = c.border
            red = c.column == 1 and c.row > r - len(OFFICE)
            c.border = Border(left=Side(style="thick", color=RED) if red else BLACK if c.column == 1 else b.left, right=BLACK if c.column == 11 else b.right,
                              top=BLACK if c.row == 1 else b.top, bottom=BLACK if c.row == r else b.bottom)
    ws.sheet_view.showGridLines = False
    ws.print_area = "A1:K%d" % r
    ws.print_options.horizontalCentered = True
    ws.page_setup.paperSize, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 9, 1, int(len(rows) < 30)
    ws.sheet_properties.pageSetUpPr = openpyxl.worksheet.properties.PageSetupProperties(fitToPage=True)
    for side in ("left", "right", "top", "bottom"):
        setattr(ws.page_margins, side, 0.4)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
