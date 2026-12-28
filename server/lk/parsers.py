"""Reads checklists, invoices and packing lists (PDF or Excel) to pre-fill a shipment."""
import io
import os
import re

CONTAINER = re.compile(r"\b([A-Z]{3}[UJZ])[- ]?(\d{6})[- ]?(\d)\b(?:\s*/\s*(\d\d'?\s?[A-Z]{2}))?")
DATE = r"(\d{1,2}[./-]\d{1,2}[./-]\d{2,4})"
DASHES = re.compile(r"^[-\s.]*$")


def parse_file(content, filename):
    """Returns (kind, info). kind is one of checklist, invoice, packing."""
    ext = os.path.splitext(filename)[1].lower()
    if ext == ".pdf":
        return parse_pdf(content, filename)
    if ext in (".xlsx", ".xlsm", ".xltx", ".xls", ".xlt"):
        return parse_excel(content, filename)
    raise ValueError("Only PDF and Excel files can be read.")


def _num(text):
    m = re.search(r"\d[\d,]*\.?\d*", str(text or ""))
    return float(m.group().replace(",", "")) if m else 0.0


def _tidy(v):
    if isinstance(v, float) and v == int(v):
        v = int(v)
    return " ".join(str(v if v is not None else "").replace("\xa0", " ").split())


def find_containers(text):
    out = {}
    for m in CONTAINER.finditer(text):
        no = "".join(m.group(1, 2, 3))
        out[no] = out.get(no) or _size(m.group(4))
    return out


def _size(text):
    """40HC and 40' HC both become 40'HC"""
    t = re.sub(r"[^0-9A-Z]", "", (text or "").upper())
    return t[:2] + "'" + t[2:] if t else ""


def summarise(items):
    """A short cargo description out of possibly hundreds of checklist lines."""
    lines = list(dict.fromkeys(i["description"] for i in items if i["description"]))
    if len(lines) > 6:
        lines = list(dict.fromkeys(re.split(r"\s+-\s+", x)[0].strip() for x in lines))
    if len(lines) > 12:
        lines = [", ".join(lines)]
    return "\n".join(lines)


def finish(info, text, filename):
    info.setdefault("notify", "SAME AS CONSIGNEE")
    if info.get("cargo_items"):
        info.setdefault("cargo_desc", summarise(info["cargo_items"]))
        codes = list(dict.fromkeys(i["hs_code"] for i in info["cargo_items"] if i.get("hs_code")))
        if codes:
            info.setdefault("hs_code", ", ".join(codes))
    if not info.get("containers"):
        found = find_containers(filename.upper().replace("_", " ") + "\n" + text)
        info["containers"] = [{"container_no": c, "size": s} for c, s in found.items()]
        if len(found) == 1:
            info["containers"][0].update(pkgs=info.get("total_pkgs", ""), net_wt=_num(info.get("net_weight")),
                                         gross_wt=_num(info.get("gross_weight")), cbm=_num(info.get("cbm")))
    return {k: v for k, v in info.items() if v not in ("", None, [])}


# ---- PDF -----------------------------------------------------------------------------------------------------------

def parse_pdf(content, filename):
    import pdfplumber
    with pdfplumber.open(io.BytesIO(content)) as pdf:
        first = pdf.pages[0]
        text = "\n".join(p.extract_text() or "" for p in pdf.pages)
        if not text.strip():
            raise ValueError("This PDF is a scanned picture, so there is no text to read. Fill the form in by hand.")
        if "CHECK LIST" in text.upper():
            left = first.crop((0, 0, first.width / 2, first.height)).extract_text() or ""
            right = first.crop((first.width / 2, 0, first.width, first.height)).extract_text() or ""
            return "checklist", finish(_checklist(text, left, right), text, filename)
        info = _trade_document(first, text)
    kind = "packing" if "PACKING LIST" in text.upper()[:400] else "invoice"
    return kind, finish(info, text, filename)


def _checklist(text, left, right):
    d = {"country_of_origin": "INDIA"}

    def field(label, stop=""):
        m = re.search(label + r"\s*:[ \t]*([^\n]*)", text, re.I)
        val = m.group(1) if m else ""
        return re.split(stop, val, flags=re.I)[0].strip() if stop else val.strip()

    m = re.search(r"Exporter Details\s*:\s*(.*?)(?=GSTN Type|Type Of Exporter|Port Discharge)", left, re.S | re.I)
    if m:
        body = m.group(1)
        pan, iec = re.search(r"PAN\s*:\s*(\w+)", body), re.search(r"^\s*(\w{10})\b", body)
        gst = re.search(r"GSTN\s*Type\s*/\s*ID\s*:\s*(?:\w+\s*/)?\s*(\w{15})", text, re.I)
        lines = [x.strip() for x in body.split("\n")]
        lines = [x for x in lines if x and not re.search(r"PAN\s*:|Branch Sr|^\w{10}$", x)]
        for label, hit in (("IEC NO: ", iec), ("PAN NO: ", pan), ("GST NO: ", gst)):
            if hit:
                lines.append(label + hit.group(1))
        d["shipper"], d["iec_no"] = "\n".join(lines), iec.group(1) if iec else ""
    m = re.search(r"Consignee Details\s*:\s*(.*?)(?=AD Code|SEAL Type|Total Packages)", right, re.S | re.I)
    if m:
        d["consignee"] = "\n".join(x.strip() for x in m.group(1).split("\n") if not DASHES.match(x))

    m = re.search(r"S\.B\s*No\s*&\s*Date\s*:\s*(\d+)\s+" + DATE, text, re.I)
    if m:
        d["sb_no_date"] = "%s DT. %s" % m.groups()
    # The office's own number is the File Ref; the broker's job number is kept as the reference.
    d["job_no"] = field(r"File\s*Ref\.?\s*No")
    broker = re.sub(r"\s*-\s*" + DATE + "$", "", field(r"Job\s*No\s*&\s*Date", "File Ref"))
    d["file_ref_no"] = "CHA job " + broker if broker else ""
    d["cha"] = field(r"CHA\s*:[^\n:]*Name")
    place = lambda label, stop: re.sub(r"\s*-\s*[A-Z0-9]{2,5}$", "", field(label, stop))
    d["port_of_discharge"] = place(r"Port\s*Discharge", "Total Packages")
    d["final_destination"] = place(r"Port\s*Final\s*Dest", "Net Weight")
    d["country_of_dest"] = place(r"Country\s*Final\s*Dest", "No Of Containers")
    d["mawb_no_date"] = field(r"Mawb\s*No\s*&\s*Date", "Total Drawback")
    d["hawb_no_date"] = field(r"Hawb\s*No\s*&\s*Date", "Total RODTEP")
    d["marks_nos"] = field(r"Marks\s*&\s*Nos", "RBI Waiver")
    d["ad_code"] = field(r"AD\s*Code").split(" ")[0]
    d["exchange_rate"] = field(r"Exchange\s*Rate")
    d["bank_ac_drawback"] = field(r"Dbk\s*Bank\s*A/C\s*No", r"FOB\s*Value")
    for key, label in (("net_weight", r"Net\s*Weight"), ("gross_weight", r"Gross\s*Weight"),
                       ("chargeable_weight", r"Chargeable\s*Weight")):
        m = re.match(r"[\d.,]+", field(label))
        d[key] = m.group() + " KGS" if m else ""
    m = re.match(r"(\d[\d,]*)\s*([A-Z]*)", field(r"Total\s*Packages"), re.I)
    if m:
        d["total_pkgs"] = "%s %s" % (m.group(1), {"CTN": "CARTONS", "PKG": "PACKAGES", "": "PACKAGES", "BAG": "BAGS"}
                                     .get(m.group(2).upper(), m.group(2).upper()))
    inv = [("%s DT. %s" % x) for x in re.findall(r"Invoice\s*No\s*:\s*(\S+)\s+Invoice\s*Date\s*:\s*" + DATE, text, re.I)]
    d["invoice_no_date"] = ", ".join(dict.fromkeys(inv))
    custom_house = field(r"Custom\s*House").upper()
    air = "ACC" in custom_house or "AIR" in custom_house or bool(d["mawb_no_date"])
    d["type"] = ("air" if air else "sea") + ("_import" if re.search(r"bill of entry", text, re.I) else "_export")
    if not air and "CHENNAI" in custom_house:
        d["port_of_loading"] = "CHENNAI / INDIA"

    items, lines = [], text.split("\n")
    for i, line in enumerate(lines[:-1]):
        m = re.match(r"^\s*(\d+)\s+(\d{8})\s+(\S.*)", line)
        if not m:
            continue
        q = re.match(r"^\s*([\d.,]+)\s+([A-Z]+)\s+([\d.,]+)", lines[i + 1])
        items.append({"hs_code": m.group(2), "description": m.group(3).strip(), "qty": _num(q.group(1)) if q else 0,
                      "unit": q.group(2) if q else "", "rate": _num(q.group(3)) if q else 0})
    d["cargo_items"] = items
    return d


# Printed boxes on the office's invoice / packing list. Each is (label words, field)
BOXES = [
    ("Exporter", "shipper"), ("Shipper", "shipper"), ("Invoice No", "invoice_no_date"), ("Exporter's Ref", None),
    ("Buyer's Order", "buyer_order_no_date"), ("Consignee", "consignee"), ("Notify", "notify"), ("Other Reference", "other_ref"),
    ("Buyer (if", "buyer_if_other"), ("Pre-Carriage", "pre_carriage"), ("Place of Receipt", "place_of_receipt"),
    ("Country of Origin", "country_of_origin"), ("Country of Final", "country_of_dest"), ("Vessel /", "vessel_voyage"),
    ("Vessel and", "vessel_voyage"), ("Port of Loading", "port_of_loading"), ("Terms of Delivery", "terms_delivery_payment"),
    ("Port of Discharge", "port_of_discharge"), ("Final Destination", "final_destination"),
    ("Place of Delivery", "final_destination"), ("Marks &", None), ("Description of", None),
]


def _trade_document(page, text):
    words = page.extract_words(keep_blank_chars=False, use_text_flow=False)
    found = []
    for label, field in BOXES:
        parts = label.lower().split()
        for i in range(len(words) - len(parts) + 1):
            run = words[i:i + len(parts)]
            if all(w["text"].lower().startswith(p) if j == len(parts) - 1 else w["text"].lower() == p
                   for j, (w, p) in enumerate(zip(run, parts))) and run[-1]["top"] - run[0]["top"] < 3:
                found.append((label, field, run[0]["x0"], run[0]["top"], run[0]["bottom"]))
                break
    d = {}
    right_col = next((f[2] for f in found if f[0] == "Invoice No"), page.width * .52)
    bottom = min([f[3] for f in found if f[1] is None and f[0] != "Exporter's Ref"] or [page.height])
    for label, field, x0, top, base in found:
        if not field or top >= bottom:
            continue
        same_row = [f[2] for f in found if abs(f[3] - top) < 4 and f[2] > x0 + 5]
        x1 = min(same_row + ([right_col] if x0 < right_col - 5 else []) + [page.width])
        y1 = min([f[3] for f in found if f[3] > top + 4 and x0 - 5 <= f[2] < x1 - 5] + [bottom])
        rows = {}
        for w in words:
            if base - 1 < w["top"] < y1 - 2 and x0 - 4 <= w["x0"] < x1 - 2:
                rows.setdefault(round(w["top"] / 3), []).append(w)
        lines = [" ".join(w["text"] for w in sorted(r, key=lambda w: w["x0"])) for _, r in sorted(rows.items())]
        lines = [x for x in lines if not DASHES.match(x)]
        value = "\n".join(lines) if field in ("shipper", "consignee", "notify", "buyer_if_other", "terms_delivery_payment") \
            else " ".join(lines)
        if value and value.upper() not in ("N.A.", "NA"):
            d.setdefault(field, value)
    d["country_of_dest"] = re.sub(r"\s*Payment$", "", d.get("country_of_dest", ""))
    if re.match(r"GST|ARN|IEC|consignee\)", d.get("buyer_order_no_date", "")):
        d.pop("buyer_order_no_date")
    if not d.get("shipper"):
        raise ValueError("The layout of this PDF was not recognised. Fill the form in by hand.")
    m = re.search(r"(\S+)\s+DT[:.]?\s*" + DATE, d.get("invoice_no_date", ""), re.I)
    if m:
        d["invoice_no_date"] = "%s DT. %s" % m.groups()
    ref = " ".join(x for x in re.findall(r"(?:IEC|GST) NO\s*:\s*\w+", text))
    m = re.search(r"IEC NO\s*:\s*(\w+)", ref)
    if m:
        d["iec_no"] = m.group(1)
        d["shipper"] += "\nIEC NO: " + m.group(1)
    m = re.search(r"GST NO\s*:\s*(\w+)", ref)
    if m and "GST NO" not in d["shipper"]:
        d["shipper"] += "\nGST NO: " + m.group(1)

    m = re.search(r"PKGS\s*:\s*(\d[\d,]*)", text, re.I)
    d["total_pkgs"] = m.group(1) + " PACKAGES" if m else ""
    for key, pat in (("net_weight", r"(?:NT\.?\s*WT|Net\s*Weight)"), ("gross_weight", r"(?:GR\.?\s*WT|Gross\s*Weight)")):
        m = re.search(pat + r"[^\d\n]*([\d,]+\.?\d*)", text, re.I)
        d[key] = m.group(1) + " KGS" if m else ""

    # Goods table: keep only what is printed to the right of the marks column
    kind_col = next((w for w in words if w["text"].startswith("No.&")), None)
    body = page.crop((max(0, kind_col["x0"] - 2), kind_col["bottom"], page.width, page.height)).extract_text() if kind_col else ""
    items, loose, carry = [], [], ""
    for line in body.split("\n"):
        line = re.sub(r"^\d+\s+(?=[A-Z(])", "", line.strip())
        if re.match(r"TOTAL|\(?Amount|USD:|DESCRIPTION OF GOODS|PER TOTAL|C\.NOS", line, re.I):
            break
        if not line or "Description of Goods" in line or re.match(r"^[\d\s]*(KGS|USD|PKGS|NOS)\b|^(Rate|Amount|Quantity)|C & F|^\d+$", line):
            continue
        m = re.match(r"^(.*?)\s*([\d,]+\.\d+)\s+([\d,]+\.\d+)\s+([\d,]+\.\d+)$", line)
        if m:
            items.append({"description": (carry + " " + m.group(1)).strip(), "hs_code": "", "unit": "KGS",
                          "qty": _num(m.group(2)), "rate": _num(m.group(3))})
            carry = ""
        else:
            loose.append(line)
            carry = (carry + " " + line).strip()
    d["cargo_items"] = items
    if not items and loose:
        d["cargo_desc"] = "\n".join(loose)
    return d


# ---- Excel ---------------------------------------------------------------------------------------------------------

def load_grids(content, filename):
    """[(sheet name, rows)] for .xls and .xlsx alike."""
    if content[:4] == b"\xd0\xcf\x11\xe0":
        import xlrd
        wb = xlrd.open_workbook(file_contents=content)
        return [(s.name, [s.row_values(r) for r in range(s.nrows)]) for s in wb.sheets()]
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=False)
    return [(ws.title, [list(r) for r in ws.iter_rows(max_row=min(ws.max_row, 3000), max_col=min(ws.max_column, 60),
                                                     values_only=True)]) for ws in wb.worksheets]


XL_LABELS = {
    "shipper": ("shipper", "exporter"), "consignee": ("consignee",), "notify": ("notify",), "also_notify": ("also notify",),
    "invoice_no_date": ("invoice no", "inv no", "inv. no"), "buyer_order_no_date": ("buyer's order", "purchase order"),
    "other_ref": ("other reference",), "buyer_if_other": ("buyer (if",), "pre_carriage": ("pre-carriage",),
    "place_of_receipt": ("place of receipt",), "country_of_origin": ("country of origin",), "country_of_dest": ("country of final",),
    "vessel_voyage": ("vessel",), "port_of_loading": ("port of loading",), "terms_delivery_payment": ("terms of",),
    "port_of_discharge": ("port of discharge",), "final_destination": ("final destination", "place of delivery"),
    "dimensions": ("dimensions",), "gross_weight": ("gross weight:",), "net_weight": ("net weight:",), "hs_code": ("hs code", "h.s. code"),
    "sb_no_date": ("s.b.no", "sb no", "shipping bill"), "_stop": ("marks",),
}
XL_BLOCKS = ("shipper", "consignee", "notify", "also_notify", "buyer_if_other", "terms_delivery_payment")


def _label(value):
    v = _tidy(str(value if value is not None else "").strip().split("\n")[0]).lower()
    if len(v) > 60:
        return None
    return next((k for k, names in XL_LABELS.items() if v.startswith(names)), None)


def parse_excel(content, filename):
    grids = load_grids(content, filename)
    name, rows = next(((n, r) for n, r in grids if "invoice" in n.lower() and r), next(((n, r) for n, r in grids if r), ("", [])))
    if not rows:
        raise ValueError("This workbook is empty.")
    labels = [(r, c, k) for r, row in enumerate(rows) for c, v in enumerate(row) if (k := _label(v))]
    d = {}
    for r, c, key in labels:
        if key in d or key == "_stop":
            continue
        own = _tidy(rows[r][c])
        raw = [_tidy(x) for x in str(rows[r][c]).strip().split("\n") if _tidy(x)]
        inline = raw[0].split(":", 1)[1].strip(" -") if ":" in raw[0] else ""
        if len(raw) > 1:
            inline = "\n".join(raw[1:] if inline in ("", "(Complete Address and fax#)") or "Address" in inline else [inline] + raw[1:])
        next_c = min([c2 for r2, c2, _ in labels if r2 == r and c2 > c] + [len(rows[r])])
        side = next((_tidy(v) for v in rows[r][c + 1:next_c if ":" in own else min(next_c, c + 3)] if _tidy(v)), "")
        end = min([r2 for r2, c2, _ in labels if r2 > r and c <= c2 < next_c] + [min(len(rows), r + 12)])
        below = [t for row in rows[r + 1:end] if (t := next((_tidy(v) for v in row[c:next_c] if _tidy(v)), ""))]
        if key in XL_BLOCKS:
            below = [x for x in below[:3] if x not in ("PCS", "USD", "NOS", "KGS")] if key == "terms_delivery_payment" else [x for x in below if not re.match("pre-carr", x, re.I)]
            value = "\n".join(([inline] if inline else []) + ([] if len(raw) > 1 else below or ([side] if side else [])))
        else:
            value = inline or side or (below[0] if below else "")
        first = value.split("\n")[0]
        if not value or first.upper() in ("NA", "N.A.") or re.search(r":$|^\d{1,2}$|^\(|^& ?DATE|BUYER OTHER|One Cover|^Airway Bill", first, re.I) \
                or (key.endswith("_date") and "KGS" in first):
            continue
        d[key] = value

    # goods table
    head = next((i for i, row in enumerate(rows) if any("description of goods" in _tidy(v).lower() for v in row)), None)
    if head is not None:
        cols = {}
        for c, v in enumerate(rows[head]):
            t = _tidy(v).lower()
            for key, names in (("qty", ("quantity", "qty")), ("rate", ("rate",)), ("net_wt", ("net w",)), ("gross_wt", ("gross w",))):
                if t.startswith(names):
                    cols.setdefault(key, c)
        first_num = min(list(cols.values()) + [99])
        items = []
        for row in rows[head + 2:]:
            cells = [_tidy(v) for v in row]
            if any(x.upper().startswith(("TOTAL", "(AMOUNT", "DECLARATION", "DIMENSIONS")) for x in cells):
                break
            desc = " ".join(x for x in cells[2:first_num] if x)
            nums = {k: _num(cells[c]) if c < len(cells) else 0 for k, c in cols.items()}
            if desc and "qty" in cols and nums["qty"]:
                items.append({"description": desc, "hs_code": "", "unit": "", **nums})
        d["cargo_items"] = items

    # container rows: number, seal, packages, net, gross, cbm
    boxes, everything = {}, []
    for _, grid in grids:
        for row in grid:
            cells = [_tidy(v) for v in row]
            everything.append(" ".join(cells))
            for c, v in enumerate(cells):
                m = CONTAINER.fullmatch(v) if len(v) < 24 else None
                if m and "".join(m.group(1, 2, 3)) not in boxes:
                    after = (cells[c + 1:c + 6] + [""] * 5)[:5]
                    if not _num(after[3]):
                        after = [""] * 5
                    boxes["".join(m.group(1, 2, 3))] = {
                        "container_no": "".join(m.group(1, 2, 3)), "size": _size(m.group(4)), "seal_no": after[0],
                        "pkgs": after[1], "net_wt": _num(after[2]), "gross_wt": _num(after[3]), "cbm": _num(after[4])}
    d["containers"] = list(boxes.values())
    cartons = _cartons(grids)
    if cartons:
        n, kg = sum(i["qty"] for i in cartons), sum(i["qty"] * i["weight"] for i in cartons)
        cbm = sum(i["qty"] * i["length"] * i["width"] * i["height"] for i in cartons) / 1e6
        d.setdefault("total_pkgs", "%d CARTONS" % n)
        d.setdefault("cbm", "%.3f" % cbm)
        if kg:
            d.setdefault("gross_weight", "%.2f KGS" % kg)
    for k in ("gross_weight", "net_weight"):
        if d.get(k) and not _num(d[k]):
            d.pop(k)
    if not (d.get("shipper") or d.get("cargo_items") or boxes or cartons):
        raise ValueError("Nothing in this workbook looked like an invoice or a packing list.")
    return ("packing" if "pack" in name.lower() or "pack" in filename.lower() else "invoice"), \
        finish(d, "\n".join(everything), filename)


def parse_cartons(content, filename):
    items = _cartons(load_grids(content, filename))
    if not items:
        raise ValueError("No table with carton length, width and height was found in this workbook.")
    return items


def _cartons(grids):
    """Carton sizes from a packing list: finds the header row by its words, and works out the unit from the numbers."""
    best = []
    for _, rows in grids:
        for i in range(len(rows)):
            cells = [_tidy(v).lower() for v in rows[i]]
            col = {}
            for c, t in enumerate(cells):
                if not t or len(t) > 60:
                    continue
                if re.search(r"\blength\b|^l$", t): col.setdefault("length", c)
                elif re.search(r"\bwidth\b|\bbreadth\b|^[wb]$", t): col.setdefault("width", c)
                elif re.search(r"\bheight\b|^h$", t): col.setdefault("height", c)
                elif re.search(r"(ctns|cartons|boxes|pkgs|packages|bags)\b", t) and not re.search(r"nos?\.?$|ctn no|per|/", t): col.setdefault("qty", c)
                elif re.search(r"(gross|gr\.?) *(wt|weight)", t):
                    col.setdefault("weight" if re.search(r"per|/|each", t) else "total_weight", c)
                elif re.search(r"description|item name|product", t): col.setdefault("name", c)
            if not {"length", "width", "height"} <= set(col):
                continue
            out = []
            get = lambda row, k: row[col[k]] if k in col and col[k] < len(row) else None
            for row in rows[i + 1:]:
                dims = [_num(get(row, k)) for k in ("length", "width", "height")]
                qty = int(_num(get(row, "qty"))) if "qty" in col else 1
                if not all(dims) or qty < 1:
                    continue
                weight = _num(get(row, "weight")) or _num(get(row, "total_weight")) / qty
                label = _tidy(get(row, "name")) or next((_tidy(v) for v in row if re.search("[A-Za-z]", _tidy(v))), "") or "Carton"
                out.append({"name": label[:80], "length": dims[0], "width": dims[1], "height": dims[2], "qty": qty,
                            "weight": round(weight, 3)})
            if out:
                biggest = max(max(o["length"], o["width"], o["height"]) for o in out)
                scale = 100 if biggest < 5 else .1 if biggest > 700 else 1  # metres, millimetres, or centimetres
                merged = {}
                for o in out:
                    for k in ("length", "width", "height"):
                        o[k] = round(o[k] * scale, 2)
                    key = (o["name"], o["length"], o["width"], o["height"], o["weight"])
                    if key in merged:
                        merged[key]["qty"] += o["qty"]
                    else:
                        merged[key] = o
                if len(merged) > len(best):
                    best = list(merged.values())
            break
    return best
