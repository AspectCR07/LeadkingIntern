"""The office's own list of sailings and flights: what someone looked up once, everyone finds again.

A sailing is kept as a record of kind "trip". Past shipments on the same route are read from the shipments themselves."""
import json
import re

from .db import Invalid, now

TEXTS = ("from", "to", "carrier", "vessel", "etd", "eta", "cutoff", "note")
DATE = re.compile(r"\d{4}-\d\d-\d\d(T\d\d:\d\d)?$")


def place(text):
    """"Chennai (MAA)", "CHENNAI / INDIA" and "chennai, india" are the same place."""
    return " ".join(re.sub(r"\(.*?\)", " ", re.split(r"[/,\n]", str(text or ""))[0]).upper().split())


def same_place(a, b):
    a, b = place(a), place(b)
    return bool(a and b) and (a == b or a.startswith(b + " ") or b.startswith(a + " "))


def clean(row, mode):
    r = {k: " ".join(str(row.get(k) or "").split())[:200] for k in TEXTS}
    if not (place(r["from"]) and place(r["to"])):
        raise Invalid("Enter where it starts and where it goes.")
    what = "flight" if mode == "air" else "ship"
    if not (r["vessel"] or r["carrier"]):
        raise Invalid("Enter the %s or the %s." % (what, "airline" if mode == "air" else "shipping line"))
    if not DATE.match(r["etd"]):
        raise Invalid("Enter the leaving date of %s." % (r["vessel"] or r["carrier"]))
    for k, name in (("eta", "arrival"), ("cutoff", "cut-off")):
        if r[k] and not DATE.match(r[k]):
            raise Invalid("The %s date of %s cannot be read." % (name, r["vessel"] or r["carrier"]))
    if r["eta"] and r["eta"][:10] < r["etd"][:10]:
        raise Invalid("%s would arrive before it leaves. Check the dates." % (r["vessel"] or r["carrier"]))
    r["etd"], r["eta"] = r["etd"][:10], r["eta"][:10]
    return {"mode": mode, **r}


def _all(db):
    return [{"id": r["id"], "by": r["updated_by"], "at": r["updated_at"], **json.loads(r["data"])}
            for r in db.all("SELECT id,data,updated_by,updated_at FROM records WHERE kind='trip'")]


def add(db, mode, rows, user):
    """Saves a list. A sailing that is already there gets the newer dates instead of a second line."""
    if mode not in ("sea", "air"):
        raise Invalid("Choose sea or air.")
    rows = [clean(r, mode) for r in rows or []][:500]
    if not rows:
        raise Invalid("Nothing was entered.")
    key = lambda r: (r["mode"], place(r["from"]), place(r["to"]), (r["vessel"] or r["carrier"]).upper(), r["etd"] if mode == "air" or not re.search(r"\d", r["vessel"]) else "")
    with db.tx():
        # The same ship and voyage is one sailing even when its date moves. A flight number, or a ship
        # without its voyage number, comes back, so there the date counts too.
        have, t, new = {key(r): r["id"] for r in _all(db)}, now(), 0
        for r in rows:
            title, data, old = "%s to %s" % (r["from"], r["to"]), json.dumps(r), have.get(key(r))
            if old:
                db.con.execute("UPDATE records SET title=?,data=?,rev=rev+1,updated_by=?,updated_at=? WHERE id=?", (title, data, user, t, old))
            else:
                have[key(r)] = db.con.execute("""INSERT INTO records(kind,title,ref,data,created_by,updated_by,created_at,updated_at)
                                                 VALUES('trip',?,'',?,?,?,?,?)""", (title, data, user, user, t, t)).lastrowid
                new += 1
        one = "flight" if mode == "air" else "sailing"
        db.log(user, "Entered %d %s%s from %s to %s" % (len(rows), one, "" if len(rows) == 1 else "s", rows[0]["from"], rows[0]["to"]))
    return {"added": new, "updated": len(rows) - new}


def find(db, mode, start, end, since):
    """-> what is planned from `since` on, and the ships or flights the office used on this route before."""
    trips = sorted((r for r in _all(db) if r["mode"] == mode and r["etd"] >= since and (not start or same_place(r["from"], start))
                    and (not end or same_place(r["to"], end))), key=lambda r: (r["etd"], r["eta"] or "9"))[:300]
    past = []
    if start and end:
        for r in db.all("SELECT id,job_no,data FROM jobs WHERE type LIKE ? ORDER BY id DESC LIMIT 5000", mode + "%"):
            d = json.loads(r["data"])
            if (d.get("vessel_voyage") or d.get("carrier")) and same_place(d.get("port_of_loading"), start) \
                    and (same_place(d.get("port_of_discharge"), end) or same_place(d.get("final_destination"), end)):
                past.append({"job_id": r["id"], "job_no": r["job_no"], **{k: d.get(k, "") for k in ("carrier", "vessel_voyage", "etd", "eta")}})
                if len(past) == 30:
                    break
    return {"trips": trips, "past": past}


def moving(db):
    """Open shipments with everything a tracking page asks for."""
    out = []
    for r in db.all("SELECT id,job_no,type,data FROM jobs WHERE archived=0 AND status='Active' ORDER BY id DESC"):
        d = json.loads(r["data"])
        out.append({"id": r["id"], "job_no": r["job_no"], "type": r["type"], "containers": [{"container_no": c["container_no"]} for c in d.get("containers", []) if c.get("container_no")],
                    "shipper": d.get("shipper", "").split("\n")[0], "consignee": d.get("consignee", "").split("\n")[0],
                    **{k: d.get(k, "") for k in ("mbl_no", "mawb_no_date", "vessel_voyage", "carrier", "port_of_loading", "port_of_discharge", "final_destination", "etd", "eta")}})
    return out
