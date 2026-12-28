"""Bills, payments and the monthly report. A bill lives on its shipment: number, date, customer, amount, and what came in."""
import io
import json
import re
import secrets
from datetime import date, datetime

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .db import Invalid, number

DEPTS = {"sea_export": "Sea export", "sea_import": "Sea import", "air_export": "Air export", "air_import": "Air import"}


def a_date(text, what):
    try:
        return date.fromisoformat(str(text or "")[:10]).isoformat()
    except ValueError:
        raise Invalid("Enter the %s date." % what)


def customer_of(job):
    first = lambda k: str(job.get(k) or "").strip().split("\n")[0].strip()
    return first("bill_to") or first("shipper" if job["type"].endswith("export") else "consignee") or "No customer entered"


def money_of(job):
    """-> amount billed, received, TDS kept back, still to come"""
    paid = job.get("payments") or []
    amount, got, tds = number(job.get("closing_bill_amount")), sum(number(p["amount"]) for p in paid), sum(number(p["tds"]) for p in paid)
    return round(amount, 2), round(got, 2), round(tds, 2), round(amount - got - tds, 2)


def set_bill(db, jid, b, user):
    no = str(b.get("bill_no") or "").strip()[:60]
    amount = number(b.get("bill_amount"))
    if not no or amount <= 0:
        raise Invalid("Enter the bill number and amount.")
    when = a_date(b.get("bill_date"), "bill")

    def change(job):
        job.update(closing_bill_no=no, closing_bill_amount=str(b.get("bill_amount")).strip(), closing_sgst=str(b.get("sgst") or "").strip(),
                   closing_cgst=str(b.get("cgst") or "").strip(), bill_date=when, bill_to=" ".join(str(b.get("bill_to") or "").split())[:200])
        return "Entered bill %s, Rs. %.2f" % (no, amount)
    return db.edit_job(jid, change, user)


def add_payment(db, jid, b, user):
    p = {"id": secrets.token_hex(6), "date": a_date(b.get("date"), "payment"), "amount": round(number(b.get("amount")), 2),
         "tds": round(number(b.get("tds")), 2), "note": str(b.get("note") or "").strip()[:200], "by": user}
    if p["amount"] < 0 or p["tds"] < 0 or p["amount"] + p["tds"] <= 0:
        raise Invalid("Enter the amount received.")

    def change(job):
        left = money_of(job)[3]
        if not number(job.get("closing_bill_amount")):
            raise Invalid("Enter the bill first.")
        if p["amount"] + p["tds"] > left + 1:
            raise Invalid("Only Rs. %.2f is still to come on this bill." % max(left, 0))
        job["payments"] = (job.get("payments") or []) + [p]
        return "Recorded a payment of Rs. %.2f%s" % (p["amount"], ", TDS Rs. %.2f" % p["tds"] if p["tds"] else "")
    return db.edit_job(jid, change, user)


def drop_payment(db, jid, pid, user):
    def change(job):
        gone = [p for p in job.get("payments") or [] if p["id"] == pid]
        if not gone:
            raise Invalid("That payment was already removed.")
        job["payments"] = [p for p in job["payments"] if p["id"] != pid]
        return "Removed the payment of Rs. %.2f" % gone[0]["amount"]
    return db.edit_job(jid, change, user)


def _jobs(db):
    for r in db.all("SELECT id,job_no,type,status,archived,created_at,data FROM jobs"):
        yield {**json.loads(r.pop("data")), **r}


def owed(db):
    """Every bill with money still to come. Bills from before this was kept have no date, so they are only counted."""
    today, bills, undated = date.today(), [], 0
    for j in _jobs(db):
        amount, got, tds, left = money_of(j)
        if amount <= 0 or left < 1:
            continue
        try:
            days = (today - date.fromisoformat(j.get("bill_date") or "")).days
        except ValueError:
            undated += 1
            continue
        bills.append({"job_id": j["id"], "job_no": j["job_no"], "type": j["type"], "customer": customer_of(j), "bill_no": j.get("closing_bill_no", ""),
                      "bill_date": j["bill_date"], "amount": amount, "received": got, "tds": tds, "left": left, "days": days,
                      "gst": round(number(j.get("closing_sgst")) + number(j.get("closing_cgst")), 2)})
    return {"bills": sorted(bills, key=lambda b: -b["days"]), "undated": undated}


def containers_of(job):
    n = {"20": 0, "40": 0, "other": 0}
    for c in job.get("containers") or []:
        m = re.match(r"\s*(20|40|45)", c.get("size") or "")
        n["other" if not m else "20" if m.group(1) == "20" else "40"] += 1
    return n


def month(db, text):
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", text or ""):
        raise Invalid("Choose a month.")
    out = {"month": text, "depts": {t: {"shipments": 0, "c20": 0, "c40": 0, "billed": 0.0, "gst": 0.0} for t in DEPTS}, "customers": {},
           "shipments": [], "bills": [], "payments": []}

    def customer(j):
        name = customer_of(j)
        return out["customers"].setdefault(name.upper(), {"name": name, "shipments": 0, "c20": 0, "c40": 0, "billed": 0.0, "received": 0.0, "tds": 0.0, "left": 0.0})
    for j in _jobs(db):
        d, (amount, got, tds, left) = out["depts"][j["type"]], money_of(j)
        began = datetime.fromisoformat(j["created_at"].replace("Z", "+00:00")).astimezone().date().isoformat()
        if began.startswith(text):
            n, c = containers_of(j), customer(j)
            for x in (d, c):
                x["shipments"] += 1
                x["c20"] += n["20"]
                x["c40"] += n["40"]
            out["shipments"].append([j["job_no"], DEPTS[j["type"]], began, customer_of(j), (j.get("consignee" if j["type"].endswith("export") else "shipper") or "").split("\n")[0],
                                     j.get("final_destination") or j.get("port_of_discharge") or "", n["20"], n["40"], j["status"]])
        if (j.get("bill_date") or "").startswith(text) and amount:
            gst, c = number(j.get("closing_sgst")) + number(j.get("closing_cgst")), customer(j)
            d["billed"] += amount
            d["gst"] += gst
            c["billed"] += amount
            c["left"] += max(left, 0)
            out["bills"].append([j["bill_date"], j.get("closing_bill_no", ""), j["job_no"], customer_of(j), round(amount - gst, 2), round(gst, 2), amount, got, tds, left])
        for p in j.get("payments") or []:
            if p["date"].startswith(text):
                c = customer(j)
                c["received"] += p["amount"]
                c["tds"] += p["tds"]
                out["payments"].append([p["date"], customer_of(j), j.get("closing_bill_no", ""), j["job_no"], p["amount"], p["tds"], p["note"]])
    out["customers"] = sorted(out["customers"].values(), key=lambda c: (-c["billed"], -c["shipments"], c["name"]))
    for k in ("shipments", "bills", "payments"):
        out[k].sort(key=lambda r: [str(x) for x in r[:4]])
    return out


def month_sheet(m, company):
    wb = openpyxl.Workbook()
    title = datetime.strptime(m["month"], "%Y-%m").strftime("%B %Y")

    def table(ws, top, heads, rows, totals=()):
        for c, t in enumerate(heads, 1):
            x = ws.cell(top, c, t)
            x.font, x.fill = Font(name="Calibri", bold=True, color="FFFFFF"), PatternFill("solid", start_color="C12026")
            x.alignment = Alignment(wrap_text=True, vertical="center")
        for r, row in enumerate(rows, top + 1):
            for c, v in enumerate(row, 1):
                if isinstance(v, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", v):
                    v = date.fromisoformat(v)
                x = ws.cell(r, c)
                x.value = v
                if isinstance(v, str):
                    x.data_type = "s"  # a name that begins with = is still a name
                x.number_format = "dd-mm-yyyy" if isinstance(v, date) else "#,##0.00" if isinstance(v, float) else "General"
        end = top + len(rows)
        if rows and totals:
            ws.cell(end + 1, 1, "Total").font = Font(name="Calibri", bold=True)
            for c in totals:
                x = ws.cell(end + 1, c)
                x.value = round(sum(row[c - 1] for row in rows), 2)  # a plain number, so mail previews show it too
                x.font, x.number_format = Font(name="Calibri", bold=True), ws.cell(end, c).number_format
        for c, t in enumerate(heads, 1):
            wide = max([len(str(t)) if len(rows) else 0, 10] + [len(str(row[c - 1])) for row in rows])
            col = ws.column_dimensions[get_column_letter(c)]
            col.width = max(col.width if col.customWidth else 0, min(wide + 3, 46))
        return end + 2 + bool(rows and totals)

    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = company
    ws["A1"].font = Font(name="Calibri", bold=True, size=15)
    ws["A2"] = "Monthly report, " + title
    f = lambda x: round(float(x), 2)
    end = table(ws, 4, ["Department", "New shipments", "20 ft containers", "40 ft containers", "Billed with GST", "GST in that"],
                [[DEPTS[t], d["shipments"], d["c20"], d["c40"], f(d["billed"]), f(d["gst"])] for t, d in m["depts"].items()], (2, 3, 4, 5, 6))
    table(ws, end + 1, ["Customer", "New shipments", "20 ft containers", "40 ft containers", "Billed with GST", "Received", "TDS kept back", "Still to come on these bills"],
          [[c["name"], c["shipments"], c["c20"], c["c40"], f(c["billed"]), f(c["received"]), f(c["tds"]), f(c["left"])] for c in m["customers"]], (2, 3, 4, 5, 6, 7, 8))
    for name, heads, rows, totals in (
            ("Shipments", ["Job number", "Department", "Started", "Customer", "Other party", "Going to", "20 ft", "40 ft", "Status"], m["shipments"], (7, 8)),
            ("Bills", ["Date", "Bill number", "Job number", "Customer", "Taxable", "GST", "Total", "Received so far", "TDS", "Still to come"], m["bills"], (5, 6, 7, 8, 9, 10)),
            ("Payments", ["Date", "Customer", "Bill number", "Job number", "Received", "TDS", "Note"], m["payments"], (5, 6))):
        ws = wb.create_sheet(name)
        money = {i for i in totals if heads[i - 1] not in ("20 ft", "40 ft")}
        table(ws, 1, heads, [[f(v) if i in money else v for i, v in enumerate(r, 1)] for r in rows], totals)
        ws.freeze_panes = "A2"
    for ws in wb:
        ws.page_setup.orientation, ws.page_setup.paperSize = "landscape", 9
        ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
        ws.sheet_properties.pageSetUpPr = openpyxl.worksheet.properties.PageSetupProperties(fitToPage=True)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
