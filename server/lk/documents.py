"""Fills the office's Excel formats. Every value cell is cleared before writing, so whatever someone types into a
template, nothing belonging to one customer can appear on another's document."""
import io
import os
import re
from copy import copy

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .db import default_gst, number

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATES = os.path.join(ROOT, "templates")
UNITS = ["", "ONE", "TWO", "THREE", "FOUR", "FIVE", "SIX", "SEVEN", "EIGHT", "NINE", "TEN", "ELEVEN", "TWELVE", "THIRTEEN",
         "FOURTEEN", "FIFTEEN", "SIXTEEN", "SEVENTEEN", "EIGHTEEN", "NINETEEN"]
TENS = ["", "", "TWENTY", "THIRTY", "FORTY", "FIFTY", "SIXTY", "SEVENTY", "EIGHTY", "NINETY"]


def words(n):
    n = int(n)
    if n < 20:
        return UNITS[n] or "ZERO"
    if n < 100:
        return TENS[n // 10] + (" " + UNITS[n % 10] if n % 10 else "")
    for size, name in ((10 ** 9, "BILLION"), (10 ** 6, "MILLION"), (1000, "THOUSAND"), (100, "HUNDRED")):
        if n >= size:
            rest = n % size
            return words(n // size) + " " + name + ((" AND " if rest < 100 else " ") + words(rest) if rest else "")


def money_words(amount):
    cents = round(amount * 100)
    return "SAY USD " + words(cents // 100) + (" AND CENTS " + words(cents % 100) if cents % 100 else "") + " ONLY"


def lines_of(text):
    return [x.strip() for x in str(text or "").split("\n") if x.strip()]


def wrap(text, limit):
    out = []
    for line in lines_of(text):
        cur = ""
        for w in line.split():
            if cur and len(cur) + 1 + len(w) > limit:
                out.append(cur)
                cur = w
            else:
                cur = (cur + " " + w).strip()
        out.append(cur)
    return out


def weight(text):
    """'8,991.14 KGS' -> 8991.14, anything unreadable stays as typed"""
    m = re.fullmatch(r"\s*([\d,]+\.?\d*)\s*(?:kgs?|kilos?)?\.?\s*", str(text or ""), re.I)
    return float(m.group(1).replace(",", "")) if m else (str(text).strip() or None if text else None)


def cbm_of(job):
    return round(sum(number(c.get("cbm")) for c in job["containers"]), 3) or weight(re.sub(r"(?i)\s*cbm\s*$", "", job["cbm"]))


def packages(job):
    m = re.match(r"\s*([\d,]+)\s*(.*)", job["total_pkgs"])
    return (int(m.group(1).replace(",", "")), m.group(2).strip().upper() or "PACKAGES") if m else (None, job["total_pkgs"])


def open_template(name, sheet=None):
    wb = openpyxl.load_workbook(os.path.join(TEMPLATES, name + ".xlsx"))
    ws = wb[sheet] if sheet else wb.worksheets[0]
    for other in wb.worksheets:
        if other is not ws:
            wb.remove(other)
    for row in ws.iter_rows():  # links are kept apart from the text, so emptying a cell would leave them behind
        for cell in row:
            if cell.hyperlink:
                cell.value, cell.hyperlink = None, None
    ws._hyperlinks = []
    return wb, ws


def clear(ws, *areas):
    merged = {c for m in ws.merged_cells.ranges for row in list(m.cells) for c in [row] if row != (m.min_row, m.min_col)}
    for area in areas:
        cells = ws[area]
        for row in cells if isinstance(cells, tuple) else ((cells,),):
            for cell in row:
                if (cell.row, cell.column) not in merged:
                    cell.value = None


def block(ws, cell, text, rows):
    """Write lines downwards. When there are too many, the shortest neighbours share a row, so nothing is lost."""
    items = lines_of(text)
    while len(items) > rows:
        i = min(range(1 if rows > 1 else 0, len(items) - 1), key=lambda i: len(items[i]) + len(items[i + 1]))
        items[i:i + 2] = [items[i].rstrip(",") + ", " + items[i + 1]]
    top = ws[cell]
    for i in range(rows):
        ws.cell(top.row + i, top.column).value = items[i] if i < len(items) else None


def fit(ws, first, last, rows=1, align=None):
    """Give each line its whole box (columns first..last) and shrink it when it is still too long, so nothing is cut off."""
    top = ws[first]
    right = ws[last + "1"].column
    for row in range(top.row, top.row + rows):
        for m in [m for m in ws.merged_cells.ranges if m.min_row <= row <= m.max_row and m.min_col <= right and m.max_col >= top.column]:
            ws.unmerge_cells(str(m))
        cell = ws.cell(row, top.column)
        if right > top.column:
            ws.merge_cells(start_row=row, end_row=row, start_column=top.column, end_column=right)
        cell.alignment = Alignment(horizontal=align or cell.alignment.horizontal, vertical=cell.alignment.vertical, shrink_to_fit=True)


def copy_style(src, dst):
    if src.has_style:
        dst.font, dst.border, dst.fill = copy(src.font), copy(src.border), copy(src.fill)
        dst.alignment, dst.number_format = copy(src.alignment), src.number_format


def resize_rows(ws, first, have, want):
    """Grow or shrink a table, taking merged cells and row heights below it along (openpyxl does not)."""
    delta = want - have
    if not delta:
        return
    end = first + have
    below = [m for m in list(ws.merged_cells.ranges) if m.min_row >= end]
    heights = {r: ws.row_dimensions[r].height for r in range(end, ws.max_row + 1)}
    for m in below:
        ws.unmerge_cells(str(m))
    if delta > 0:
        ws.insert_rows(end, delta)
        for r in range(end, end + delta):
            ws.row_dimensions[r].height = ws.row_dimensions[end - 1].height
            for c in range(1, ws.max_column + 1):
                copy_style(ws.cell(end - 1, c), ws.cell(r, c))
    else:
        ws.delete_rows(end + delta, -delta)
    for r, h in heights.items():
        ws.row_dimensions[r + delta].height = h
    for m in below:
        ws.merge_cells(start_row=m.min_row + delta, end_row=m.max_row + delta, start_column=m.min_col, end_column=m.max_col)
    if ws.print_area:
        a = ws.print_area.replace("$", "").split("!")[-1]
        head, tail = a.split(":")
        ws.print_area = head + ":" + re.sub(r"\d+", lambda x: str(int(x.group()) + delta), tail)


def save(wb):
    ws = wb.active
    ws.sheet_view.showGridLines = True
    ws.page_setup.paperSize, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 9, 1, int(ws.max_row < 75)
    ws.sheet_properties.pageSetUpPr = openpyxl.worksheet.properties.PageSetupProperties(fitToPage=True)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ---- BL instructions -----------------------------------------------------------------------------------------------

BL_LAYOUTS = {
    "cotton": dict(
        clear=("A6:I14", "A16:I20", "A22:D26", "E21:I26", "A28:I28", "A31:I31", "A35:I62", "J1:O62"),
        shipper=("A6", 9), consignee=("A16", 5), notify=("A22", 5), also=("E21", 6),
        voyage="A28", pol="C28", pod="A31", dest="C31", pk="B35", unit="B36", body=35, tail=52,
        gross=("H35", "H36"), net=("H40", "H42", "H43"), cbm=("I35", "I36"), marks=(37, 13), boxes=51),
    "pemi": dict(
        clear=("A6:H12", "A14:H20", "A22:H28", "A30:H30", "A33:H33", "A37:H60", "I1:M60"),
        shipper=("A6", 7), consignee=("A14", 7), notify=("A22", 7), also=None,
        voyage="A30", pol="C30", pod="A33", dest="C33", pk="B37", unit="B38", body=37, tail=52,
        gross=("E37", "E38"), net=None, cbm=("F37", "F38"), marks=(37, 10), boxes=48),
    "sakthi": dict(
        clear=("A6:K15", "A17:K24", "A26:K33", "A35:K35", "A38:K38", "A42:K66"),
        shipper=("A6", 9), consignee=("A17", 8), notify=("A26", 8), also=None,
        voyage="A35", pol="C35", pod="A38", dest="C38", pk="B42", unit="B43", body=42, tail=55,
        gross=("F42", "F43"), net=None, cbm=("G42", "G43"), marks=(42, 8), boxes=51),
}


def bl_layout(job):
    choice = job.get("bl_template") or "auto"
    if choice in BL_LAYOUTS or choice == "standard":
        return choice
    name = job["shipper"].upper().split("\n")[0]
    for word, key in (("COTTON HOME", "cotton"), ("PEMI", "pemi"), ("SAKTHI", "sakthi")):
        if word in name:
            return key
    return "standard"


def load_text(job):
    """1 X 40'HC + 2 X 20'GP FCL / FCL"""
    sizes = {}
    for c in job["containers"]:
        size = c.get("size") or "FCL"
        sizes[size] = sizes.get(size, 0) + 1
    if not sizes:
        return ""
    text = " + ".join("%d X %s" % (n, s) for s, n in sizes.items())
    return text if "FCL" in text else text + " FCL / FCL"


def freight(job):
    return '"FREIGHT %s"' % (job["payment_mode"].upper() or "COLLECT")


def bl_instructions(job):
    key = bl_layout(job)
    return _bl_standard(job) if key == "standard" else _bl_customer(job, BL_LAYOUTS[key])


def container_table(ws, row, job, col=1):
    bold = Font(name="Arial", size=9, bold=True)
    thin = Side(style="thin")
    for i, h in enumerate(("Container no.", "Size", "Seal no.", "Packages", "Net kgs", "Gross kgs", "CBM")):
        c = ws.cell(row, col + i, h)
        c.font, c.border = bold, Border(bottom=thin)
    for r, box in enumerate(job["containers"], row + 1):
        for i, k in enumerate(("container_no", "size", "seal_no", "pkgs", "net_wt", "gross_wt", "cbm")):
            c = ws.cell(r, col + i, box.get(k) or None)
            c.font = Font(name="Arial", size=9)


def _bl_customer(job, L):
    wb, ws = open_template({"A28": "bl_cotton", "A30": "bl_pemi", "A35": "bl_sakthi"}[L["voyage"]])
    clear(ws, *L["clear"])
    for row in ws.iter_rows(min_row=L["body"] + 1, max_row=L["body"] + 14, min_col=3, max_col=6):
        for cell in row:
            cell.border = Border()  # one template boxed its own list of goods
    block(ws, L["shipper"][0], job["shipper"], L["shipper"][1])
    block(ws, L["consignee"][0], job["consignee"], L["consignee"][1])
    notify = job["notify"]
    also = job["also_notify"]
    if also and not L["also"]:
        notify += "\nALSO NOTIFY: " + also
    block(ws, L["notify"][0], notify, L["notify"][1])
    if L["also"] and also:
        block(ws, L["also"][0], "ALSO NOTIFY:- " + also, L["also"][1])
    for cell, field in (("voyage", "vessel_voyage"), ("pol", "port_of_loading"), ("pod", "port_of_discharge"), ("dest", "final_destination")):
        ws[L[cell]] = job[field] or None

    count, unit = packages(job)
    ws[L["pk"]], ws[L["unit"]] = count, unit
    ws[L["gross"][0]], ws[L["gross"][1]] = weight(job["gross_weight"]), "KGS"
    volume = cbm_of(job)
    ws[L["cbm"][0]], ws[L["cbm"][1]] = volume, "CBM" if volume else None
    net = weight(job["net_weight"])
    if L["net"] and net:
        ws[L["net"][0]], ws[L["net"][1]], ws[L["net"][2]] = "Net Weight", net, "KGS"

    # description column: load, count in words, goods, HS codes ... then references near the foot
    body = [load_text(job), ""]
    if count:
        body += ["[%s %s ONLY]" % (words(count), unit), ""]
    body += wrap(job["cargo_desc"], 65)
    if job["hs_code"]:
        body += [""] + wrap("HS CODE : " + job["hs_code"], 65)
    tail = []
    if job["invoice_no_date"]:
        tail += wrap("INV NO: " + job["invoice_no_date"], 65)
    if job["sb_no_date"]:
        tail += ["S.B.NO: " + job["sb_no_date"]]
    if net and not L["net"]:
        tail += ["NET WEIGHT: %s KGS" % (("%.3f" % net) if isinstance(net, float) else net)]
    tail += wrap(job["special_instructions"], 65) + ["", freight(job)]
    row = L["body"]
    for text in body:
        ws.cell(row, 3).value = text or None
        row += 1
    row = max(row + 1, L["tail"])
    for text in tail:
        ws.cell(row, 3).value = text or None
        row += 1

    # left column: marks, package numbers, containers and seals
    marks = lines_of(job["marks_nos"])
    if count and not re.search(r"\bTO\s+\d", job["marks_nos"], re.I):
        marks += ["%s NOS:" % ("CTN" if "C" in unit[:1] else "PKG"), "1 TO %d" % count]
    start, room = L["marks"]
    first_free = start + min(room, max(len(marks), 1))
    block(ws, "A%d" % start, "\n".join(marks), min(room, max(len(marks), 1)))
    at = max(first_free + 1, L["boxes"])
    boxes = job["containers"]
    if 0 < len(boxes) <= 2:
        cells = ["CONTAINER NO"] + [b["container_no"] + ("/" + b["size"] if b["size"] else "") for b in boxes] + \
                ["", "SEAL NO"] + [b["seal_no"] for b in boxes]
        for i, text in enumerate(cells):
            ws.cell(at + i, 1).value = text or None
        row = max(row, at + len(cells))
    elif boxes:
        ws.cell(at, 1).value = "CONTAINERS: %d" % len(boxes)
        ws.cell(at + 1, 1).value = "LIST BELOW"
        container_table(ws, max(row, at + 2) + 1, job)
        row = max(row, at + 2) + 1 + len(boxes)
    if ws.print_area:
        ws.print_area = "A1:%s%d" % (get_column_letter(ws.max_column), row + 2)
    return save(wb)


def _bl_standard(job):
    wb, ws = open_template("bl_standard", "Table 1")
    clear(ws, "A8:F16", "A20:F23")
    for cell, head, field in (
            ("A2", "SHIPPER:\n", "shipper"), ("D2", "CHA\n", "cha"), ("A3", "CONSIGNEE: (Complete Address and Fax#)\n", "consignee"),
            ("D3", "FORWARDING AGENT ADDRESS:\n", "forwarding_agent"), ("A4", "NOTIFY: (Complete Address and Fax#)\n", "notify"),
            ("D4", "ALSO NOTIFY (Complete Address and Fax#)\n", "also_notify"), ("A5", "VESSEL AND VOYAGE NO :  ", "vessel_voyage"),
            ("D5", "PORT OF LOADING: ", "port_of_loading"), ("A6", "PORT OF DISCHARGE: ", "port_of_discharge"),
            ("D6", "FINAL DESTINATION: ", "final_destination")):
        ws[cell] = head + job[field]
        ws[cell].alignment = Alignment(wrap_text=True, vertical="top")
    count, unit = packages(job)
    ws["A8"], ws["B8"] = job["marks_nos"] or None, "%s\n%s" % (count, unit) if count else (unit or None)
    if job["type_of_packing"]:
        ws["A10"] = job["type_of_packing"]
    ws["C8"] = "\n".join(x for x in (load_text(job), "SAID TO CONTAIN", "TOTAL: " + job["total_pkgs"]) if x)
    ws["C9"] = job["cargo_desc"] or None
    if job["invoice_no_date"]:
        ws["C11"], ws["C12"] = "INV NOS :", "  " + job["invoice_no_date"]
    if job["hs_code"]:
        ws["C14"] = "HS CODE : " + job["hs_code"]
    ws["C13"] = job["special_instructions"] or None
    ws["C15"] = freight(job)
    ws.merge_cells("C15:D15")
    if job["sb_no_date"]:
        ws["C16"] = "SB NO : " + job["sb_no_date"]
    ws["E8"] = job["gross_weight"] or None
    if job["net_weight"]:
        ws["E10"], ws["E11"] = "NET. WT.", job["net_weight"]
    volume = cbm_of(job)
    ws["F8"] = "%.3f CBM" % volume if isinstance(volume, float) else volume
    for cell in ("A8", "B8", "C8", "C9", "C12", "C13", "C14", "F8", "A10", "C15"):
        ws[cell].alignment = Alignment(wrap_text=True, vertical="top")
    # tall enough for wrapped text
    for r, cells in ((2, "AD"), (3, "AD"), (4, "AD"), (5, "AD"), (6, "AD"), (8, "AC"), (9, "C"), (12, "C"), (13, "C"), (14, "C"), (15, "C")):
        need = max(len(wrap(ws[c + str(r)].value, 50 if r > 7 and c == "C" else 30 if r > 7 else 62)) for c in cells)
        ws.row_dimensions[r].height = max(13.5 * need + 6, 15)
    boxes = job["containers"]
    resize_rows(ws, 20, 4, max(4, len(boxes)))
    for r, b in enumerate(boxes, 20):
        size = "/" + b["size"] if b["size"] else ""
        for c, v in enumerate((b["container_no"] + size, b["seal_no"], b["pkgs"], b["net_wt"], b["gross_wt"], b["cbm"]), 1):
            ws.cell(r, c).value = v or None
            if c > 3:
                ws.cell(r, c).number_format = "0.000" if c == 6 else "#,##0.00"
    return save(wb)


# ---- AWB instructions ----------------------------------------------------------------------------------------------

def awb_instructions(job):
    wb, ws = open_template("awb")
    for col, w in zip("ABCDEFGH", (13, 13, 13, 13, 13, 22, 26, 20)):
        ws.column_dimensions[col].width = w
    mode = "COLLECT" if "COLL" in job["payment_mode"].upper() else "PREPAID"
    ws["B6"], ws["H6"], ws["G8"] = job["final_destination"], mode, mode
    for cell, field, rows in (("B8", "shipper", 5), ("B13", "consignee", 5), ("B18", "notify", 5), ("B23", "buyer_if_other", 4)):
        block(ws, cell, job[field], rows)
        fit(ws, cell, "E", rows, "left")
    ws["B28"] = job["invoice_no_date"]
    ws["G10"] = " / ".join(n + ": " + job[f] for n, f in (("MAWB", "mawb_no_date"), ("HAWB", "hawb_no_date")) if job[f]) or None
    count, unit = packages(job)
    ws["G12"], ws["H12"] = count, job["type_of_packing"] or unit or None
    ws["G13"], ws["G14"], ws["G15"] = job["ad_code"] or None, job["iec_no"] or None, weight(job["gross_weight"])
    if job["chargeable_weight"]:
        ws["F16"], ws["G16"] = "Chargeable Weight:", weight(job["chargeable_weight"])
    block(ws, "G19", job["dimensions"], 2)
    ws["G21"] = job["sb_no_date"] or None
    block(ws, "G24", "\n".join(wrap(job["marks_nos"], 38)), 3)
    goods = job["cargo_desc"] + ("\nHS CODE: " + job["hs_code"] if job["hs_code"] else "")
    block(ws, "G28", "\n".join(wrap(goods, 42)), 5)
    extra = [("FLIGHT: " + job["vessel_voyage"]) if job["vessel_voyage"] else "", ("AIRLINE: " + job["carrier"]) if job["carrier"] else "",
             job["special_instructions"]]
    block(ws, "G34", "\n".join(wrap("\n".join(extra), 42)), 5)
    block(ws, "B34", job["bank_ac_drawback"], 2)
    value = sum(number(i["qty"]) * number(i["rate"]) for i in job["cargo_items"])
    text = ["USD %.2f" % value] if value else []
    if job["exchange_rate"]:
        text.append("Exchange Rate: " + job["exchange_rate"])
    ws["B36"] = "  ".join(text) or None
    return save(wb)


# ---- Billing sheet -------------------------------------------------------------------------------------------------

def billing_totals(charges, tds_percent=2):
    rows, taxable, tax = [], 0.0, 0.0
    for c in charges:
        amount = round(number(c["amount"]), 2)
        rate = number(c["gst"]) if c.get("gst") not in (None, "") else default_gst(c["description"])
        half = round(amount * rate / 200 + 1e-9, 2)
        rows.append((c["description"], amount, round(half * 2, 2), round(amount + half * 2, 2)))
        taxable, tax = taxable + amount, tax + half
    taxable, tax = round(taxable, 2), round(tax, 2)
    grand = round(taxable + tax * 2, 2)
    tds = round(taxable * tds_percent / 100 + 1e-9, 2)
    return {"rows": rows, "taxable": taxable, "cgst": tax, "sgst": tax, "grand": grand, "tds": tds, "payable": round(grand - tds, 2)}


def billing_sheet(job, tds_percent=2):
    wb, ws = open_template("billing")
    volume = cbm_of(job)
    strip_date = lambda t: re.split(r"\s+dt\b", t, flags=re.I)[0].strip()
    values = [job["job_no"], job["booking_ref"] or strip_date(job["buyer_order_no_date"]), job["mbl_no"] or job["mawb_no_date"],
              job["final_destination"], job["total_pkgs"], job["gross_weight"], job["chargeable_weight"],
              (lines_of(job["cargo_desc"]) or [""])[0], job["invoice_no_date"], job["carrier"], job["sb_no_date"], "",
              job["vessel_voyage"], ", ".join(c["container_no"] + ("/" + c["size"] if c["size"] else "") for c in job["containers"]),
              volume, job["remarks"]]
    ws["E2"] = (lines_of(job["shipper"] if job["type"].endswith("export") else job["consignee"]) or [""])[0]
    for i, v in enumerate(values):
        ws.cell(4 + i, 5).value = v or None
        fit(ws, "E%d" % (4 + i), "G", align="left")
    fit(ws, "E2", "G", align="left")
    t = billing_totals(job["billing_charges"], tds_percent)
    rows = t["rows"] or [("", 0, 0, 0)]
    clear(ws, "C21:G35")
    resize_rows(ws, 21, 15, len(rows))
    for i, row in enumerate(rows):
        for c, v in enumerate((i + 1,) + row, 3):
            ws.cell(21 + i, c).value = v
            if c > 4:
                ws.cell(21 + i, c).number_format = "#,##0.00"
        fit(ws, "D%d" % (21 + i), "D")
    foot = 21 + len(rows)
    for i, k in enumerate(("taxable", "cgst", "sgst", "grand", "tds", "payable")):
        ws.cell(foot + i, 7).value = t[k]
        ws.cell(foot + i, 7).number_format = "#,##0.00"
    ws.cell(foot + 4, 3).value = "TDS @ %g%%" % tds_percent
    return save(wb)


# ---- Invoice and packing list --------------------------------------------------------------------------------------

def _trade_head(ws, job, row, goods):
    """The boxes both forms share; `row` is the row of the first shipping value (one row lower on the invoice)."""
    clear(ws, "B3:F6", "G3:K4", "G6:K7", "H8:K8", "B8:E13" if row == 15 else "B8:E12", "G10:K12",
          "B%d:K%d" % (row, row), "B%d:K%d" % (row + 2, row + 2), "G%d:K%d" % (row + 3, row + 3), "B%d:K%d" % (row + 4, row + 4),
          "B%d:K%d" % (goods - 2, goods + 15))
    block(ws, "B3", job["shipper"], 4)
    ws["G3"], ws["G6"], ws["I8"] = job["invoice_no_date"], job["buyer_order_no_date"], job["other_ref"]
    block(ws, "B8", job["consignee"], 6 if row == 15 else 5)
    block(ws, "G10", job["buyer_if_other"], 3)
    for cell, field in (("B%d" % row, "pre_carriage"), ("D%d" % row, "place_of_receipt"), ("G%d" % row, "country_of_origin"),
                        ("J%d" % row, "country_of_dest"), ("B%d" % (row + 2), "vessel_voyage"), ("D%d" % (row + 2), "port_of_loading"),
                        ("B%d" % (row + 4), "port_of_discharge"), ("D%d" % (row + 4), "final_destination")):
        ws[cell] = job[field] or None
        fit(ws, cell, {"B": "C", "D": "F", "G": "I", "J": "K"}[cell[0]], align="left")
    block(ws, "G%d" % (row + 2), job["terms_delivery_payment"], 3)
    for cell, last, rows in (("B3", "F", 4), ("B8", "F", 6 if row == 15 else 5), ("G3", "K", 1), ("G6", "K", 1), ("I8", "K", 1),
                             ("G10", "K", 3), ("G%d" % (row + 2), "K", 3)):
        fit(ws, cell, last, rows, "left")


def _find(ws, col, text):
    return next((r for r in range(20, ws.max_row + 1) if str(ws.cell(r, col).value or "").strip().upper().startswith(text)), None)


def trade_document(job, packing):
    wb, ws = open_template("packing" if packing else "invoice")
    goods, room, desc_col = (23, 16, 4) if packing else (24, 16, 3)
    if packing:
        ws["G9"] = "Buyer (if other than consignee)"
    _trade_head(ws, job, 14 if packing else 15, goods)
    items = job["cargo_items"] or [{"description": x, "hs_code": "", "qty": 0, "unit": "", "rate": 0, "net_wt": 0, "gross_wt": 0}
                                   for x in lines_of(job["cargo_desc"])]
    texts = [wrap(it["description"] + ("  (HS %s)" % it["hs_code"] if it["hs_code"] else ""), 50) or [""] for it in items]
    resize_rows(ws, goods, room, max(room, sum(map(len, texts))))
    marks = lines_of(job["marks_nos"]) + ([job["total_pkgs"]] if job["total_pkgs"] else [])
    for i, text in enumerate(marks[:room]):
        ws.cell(goods - 1 + i, 2).value = text
    totals = [0.0, 0.0, 0.0]
    after = goods
    for it, text in zip(items, texts):
        r, after = after, after + len(text)
        for i, line in enumerate(text):
            ws.cell(r + i, desc_col).value = line
            fit(ws, ws.cell(r + i, desc_col).coordinate, "H", align="left")
        amount = round(number(it["qty"]) * number(it["rate"]), 2)
        cells = (it["qty"], it["net_wt"], it["gross_wt"]) if packing else (it["qty"], it["rate"], amount)
        for i, v in enumerate(cells):
            ws.cell(r, 9 + i).value = v or None
            ws.cell(r, 9 + i).alignment = Alignment(horizontal="right", shrink_to_fit=True)
            totals[i] += number(v)
            if i:
                ws.cell(r, 9 + i).number_format = "#,##0.000" if packing else "#,##0.00"
    units = {i["unit"] for i in items if i["unit"]}
    ws.cell(goods - 3, 9).value = units.pop() if len(units) == 1 else "UNITS"
    if (r := _find(ws, 8, "TOTAL")):
        ws.cell(r, 9).value = round(totals[0], 3) or None
        ws.cell(r, 10).value = (round(totals[1], 3) or weight(job["net_weight"])) if packing else None
        ws.cell(r, 11).value = (round(totals[2], 3) or weight(job["gross_weight"])) if packing else round(totals[2], 2)
        ws.cell(r, 11).number_format = "#,##0.000" if packing else "#,##0.00"
    if (r := _find(ws, 2, "DIMENSIONS")):
        ws.cell(r, 5).value = job["dimensions"] or None
    if not packing:
        if (r := _find(ws, 2, "GROSS WEIGHT")):
            ws.cell(r, 5).value = job["gross_weight"] or None
        if (r := _find(ws, 2, "(AMOUNT IN WORDS)")):
            ws.cell(r + 1, 2).value = money_words(totals[2])
    return save(wb)


def _slug(text):
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_")[:40]


def build(job, kind, settings, opts=None):
    """-> (file name, bytes)"""
    ref = _slug(re.split(r"\s+dt\b", job["invoice_no_date"], flags=re.I)[0]) or _slug(job["job_no"])
    who = _slug((lines_of(job["shipper"]) or ["CLIENT"])[0])[:24].strip("_")
    if kind == "notice":
        from . import notices
        payer = _slug((lines_of(job["bill_to"] or job["shipper" if job["type"].endswith("export") else "consignee"]) or ["CLIENT"])[0])[:24].strip("_")
        return "%s_Notice_%s_%s.xlsx" % ("Departure" if job["type"].endswith("export") else "Arrival", payer, _slug(job["job_no"])), notices.notice(job, settings, opts or {})
    if kind == "bl":
        return "BL_Instruction_%s_%s.xlsx" % (who, ref), bl_instructions(job)
    if kind == "awb":
        return "AWB_Instruction_%s_%s.xlsx" % (who, ref), awb_instructions(job)
    if kind == "billing":
        return "%s_JOB_NO_%s.xlsx" % (who, _slug(job["job_no"])), billing_sheet(job, number(settings["tds_percent"]))
    if kind in ("invoice", "packing"):
        return "%s_%s_%s.xlsx" % ("Invoice" if kind == "invoice" else "Packing_List", who, ref), trade_document(job, kind == "packing")
    raise ValueError("Unknown document")


# ---- Quotation and stuffing report ---------------------------------------------------------------------------------

THIN = Border(*[Side(style="thin", color="94A3B8")] * 4)


def _put(ws, r, c, text, bold=False, color="000000", fill=None, align="center", size=10):
    cell = ws.cell(r, c, text)
    if isinstance(text, str) and text.startswith("="):
        cell.data_type = "s"
    cell.font = Font(name="Calibri", size=size, bold=bold, color=color.lstrip("#"))
    cell.alignment = Alignment(horizontal=align, vertical="center", wrap_text=True)
    if fill:
        cell.fill = PatternFill("solid", start_color=fill.lstrip("#"))
    cell.border = THIN
    return cell


def quote_sheet(q):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Quotation"
    cols = [c for c in q.get("columns", []) if c.get("show", True)]
    keep = [i for i, c in enumerate(q.get("columns", [])) if c.get("show", True)]
    n = len(cols) + 1
    accent = "7D0C12" if q.get("kind") == "import" else "C12026"
    for r, (text, size) in enumerate(((q.get("subject", ""), 15), ("Ref: %s    %s" % (q.get("ref", ""), q.get("validity", "")), 10)), 1):
        ws.merge_cells(start_row=r, end_row=r, start_column=1, end_column=max(n, 2))
        _put(ws, r, 1, text, True, "FFFFFF", accent, size=size)
        ws.row_dimensions[r].height = 28 if r == 1 else 18
    r = 3
    for label, key in (("To", "customer"), ("Attention", "attention"), ("Date", "date")):
        if q.get(key):
            ws.cell(r, 1, "%s: %s" % (label, q[key])).font = Font(name="Calibri", size=11, bold=key == "customer")
            r += 1
    if q.get("note"):
        ws.cell(r + 1, 1, q["note"]).font = Font(name="Calibri", size=11, italic=True)
        r += 2
    r += 1
    _put(ws, r, 1, "Particulars", True, "FFFFFF", accent, "left")
    for i, c in enumerate(cols, 2):
        blue = c.get("color") == "blue"
        _put(ws, r, i, c["name"], True, "1565C0" if blue else "2E7D32", "DDEBF7" if blue else "E2F0D9")
    for row in q.get("rows", []):
        if not row.get("show", True):
            continue
        r += 1
        color = ("4F46E5" if q.get("kind") == "import" else "1565C0") if row.get("color") == "blue" else "000000"
        _put(ws, r, 1, row.get("name", ""), True, color, align="left")
        for i, k in enumerate(keep, 2):
            _put(ws, r, i, (row.get("cells", []) + [""] * 99)[k], False, color)
    if q.get("footer"):
        ws.cell(r + 2, 1, q["footer"]).font = Font(name="Calibri", size=10, italic=True, color="64748B")
    ws.column_dimensions["A"].width = 38
    for i in range(2, n + 1):
        ws.column_dimensions[get_column_letter(i)].width = 24
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr = openpyxl.worksheet.properties.PageSetupProperties(fitToPage=True)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def report_sheet(d):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Stuffing report"
    r = 1
    for key in ("greeting", "sub_greeting", "intro"):
        for line in lines_of(d.get(key)):
            ws.cell(r, 1, line).font = Font(name="Calibri", size=11)
            r += 1
    r += 1
    ws.merge_cells(start_row=r, end_row=r, start_column=1, end_column=5)
    _put(ws, r, 1, d.get("title") or "STUFFING REPORT WITH TENTATIVE VESSEL SCHEDULE", True, "FFFFFF", "C12026", size=13)
    r += 1
    for a, b, text in ((1, 2, "SHIPMENT DETAILS"), (3, 4, "TENTATIVE VESSEL SCHEDULE"), (5, 5, "REMARKS")):
        for c in range(a, b + 1):
            _put(ws, r, c, text if c == a else None, True, "C12026", "FBE3E3")
        if b > a:
            ws.merge_cells(start_row=r, end_row=r, start_column=a, end_column=b)
    top = r + 1
    for row in d.get("rows", []):
        if not row.get("show", True):
            continue
        r += 1
        for a, k, v, blue in ((1, "k1", "v1", "blue1"), (3, "k2", "v2", "blue2")):
            color = "1B4E8C" if row.get(blue) else "000000"
            _put(ws, r, a, row.get(k, ""), True, color, align="left")
            _put(ws, r, a + 1, row.get(v, ""), False, color, align="left")
            if row.get(k) and not row.get(v):
                ws.merge_cells(start_row=r, end_row=r, start_column=a, end_column=a + 1)
        _put(ws, r, 5, None)
    if r >= top:
        _put(ws, top, 5, d.get("remarks", ""), align="left")
        if r > top:
            ws.merge_cells(start_row=top, end_row=r, start_column=5, end_column=5)
    for c, w in zip("ABCDE", (24, 32, 26, 28, 34)):
        ws.column_dimensions[c].width = w
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr = openpyxl.worksheet.properties.PageSetupProperties(fitToPage=True)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
