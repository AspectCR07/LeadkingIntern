"""SQLite storage. One connection, one lock: the server is the only process touching the file."""
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
from datetime import datetime, timedelta, timezone

from . import workflows as wf

SCHEMA = """
CREATE TABLE users(id INTEGER PRIMARY KEY, username TEXT UNIQUE COLLATE NOCASE NOT NULL, name TEXT NOT NULL,
  role TEXT NOT NULL, pw TEXT NOT NULL, must_change INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
CREATE TABLE sessions(token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  last_seen TEXT NOT NULL);
CREATE TABLE jobs(id INTEGER PRIMARY KEY, job_no TEXT UNIQUE COLLATE NOCASE NOT NULL, type TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'Active', flagged INTEGER NOT NULL DEFAULT 0, data TEXT NOT NULL, search TEXT NOT NULL,
  rev INTEGER NOT NULL DEFAULT 1, archived INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  updated_by TEXT);
CREATE INDEX jobs_list ON jobs(archived, type, status, updated_at);
CREATE TABLE steps(id INTEGER PRIMARY KEY, job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
  pos INTEGER NOT NULL, name TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Pending', by TEXT, at TEXT);
CREATE INDEX steps_job ON steps(job_id, pos);
CREATE TABLE files(id INTEGER PRIMARY KEY, job_id INTEGER REFERENCES jobs(id) ON DELETE CASCADE, kind TEXT NOT NULL,
  name TEXT NOT NULL, stored TEXT NOT NULL, size INTEGER NOT NULL, job_rev INTEGER, by TEXT, at TEXT NOT NULL);
CREATE INDEX files_job ON files(job_id);
CREATE TABLE logs(id INTEGER PRIMARY KEY, job_id INTEGER, user TEXT NOT NULL, message TEXT NOT NULL, at TEXT NOT NULL);
CREATE INDEX logs_job ON logs(job_id, id);
CREATE TABLE records(id INTEGER PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL, ref TEXT NOT NULL DEFAULT '',
  job_id INTEGER REFERENCES jobs(id) ON DELETE SET NULL, data TEXT NOT NULL, rev INTEGER NOT NULL DEFAULT 1,
  created_by TEXT, updated_by TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE INDEX records_kind ON records(kind, updated_at);
CREATE TABLE parties(id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE, address TEXT NOT NULL,
  updated_at TEXT NOT NULL, UNIQUE(name));
CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""
SCHEMA_VERSION = 2
# What each later version adds to a database made by the one before
UPGRADES = {2: "ALTER TABLE parties ADD COLUMN email TEXT NOT NULL DEFAULT '';"}

TEXT_FIELDS = """file_ref_no hbl_no sb_no_date invoice_no_date buyer_order_no_date booking_ref mbl_no mawb_no_date hawb_no_date
pre_carriage place_of_receipt vessel_voyage carrier port_of_loading port_of_discharge final_destination country_of_origin
country_of_dest hs_code payment_mode eta etd shipper consignee notify also_notify cha forwarding_agent buyer_if_other
cargo_desc marks_nos dimensions total_pkgs gross_weight net_weight chargeable_weight cbm type_of_packing exchange_rate
bank_ac_drawback ad_code iec_no other_ref terms_delivery_payment special_instructions remarks flag_remarks bl_template
closing_bill_no closing_bill_amount closing_sgst closing_cgst bill_date bill_to assigned""".split()
ROW_FIELDS = {
    "cargo_items": (("description", "hs_code", "unit"), ("qty", "rate", "net_wt", "gross_wt")),
    "containers": (("container_no", "size", "seal_no", "pkgs"), ("net_wt", "gross_wt", "cbm")),
    "billing_charges": (("description",), ("usd", "amount", "gst")),
    "deadlines": (("name", "due", "done"), ()),
}
SEARCH_FIELDS = """file_ref_no hbl_no sb_no_date invoice_no_date booking_ref mbl_no mawb_no_date hawb_no_date vessel_voyage carrier
port_of_discharge final_destination shipper consignee""".split()

DEFAULT_SETTINGS = {
    "company": "LEADKING AIR SERVICES PVT. LTD", "tds_percent": 2, "gstin": "",
    "mail_sign": "LEADKING AIR SERVICES PVT. LTD.\nPragati Towers, New No.261, IV Floor, Linghi Chetty St, Chennai - 600 001\nPh: 044 - 6672 8394\ninfo@leadking.in, www.leadking.in", "backup_folder": "", "steps": wf.DEFAULT_STEPS, "papers": wf.DEFAULT_PAPERS,
}


class Conflict(Exception):
    """Someone else saved first. Carries the current version."""
    def __init__(self, current):
        super().__init__("changed by someone else")
        self.current = current


class Invalid(Exception):
    pass


class Missing(Exception):
    pass


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def number(v):
    try:
        n = float(str(v).replace(",", "").strip() or 0)
        return n if n == n and abs(n) < 1e15 else 0.0
    except ValueError:
        return 0.0



def default_gst(desc):
    return 5.0 if desc.strip().lower().startswith(("o/f", "of ", "of-")) or desc.strip().lower() == "of" \
        or "ocean freight" in desc.lower() else 18.0


# ---- passwords -----------------------------------------------------------------------------------------------------

def hash_pw(pw):
    salt = secrets.token_bytes(16)
    return "scrypt$%s$%s" % (salt.hex(), hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 14, r=8, p=1).hex())


def check_pw(pw, stored):
    kind, _, rest = stored.partition("$")
    if kind == "scrypt":
        salt, _, digest = rest.partition("$")
        got = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1).hex()
        return hmac.compare_digest(got, digest)
    if kind == "old":  # carried over from the previous dashboard: bcrypt(sha256(password))
        import bcrypt
        return bcrypt.checkpw(hashlib.sha256(pw.encode()).hexdigest().encode(), rest.encode())
    return False


class DB:
    def __init__(self, data_dir):
        self.dir = os.path.abspath(data_dir)
        self.files_dir = os.path.join(self.dir, "files")
        self.backup_dir = os.path.join(self.dir, "backups")
        for d in (self.dir, self.files_dir, self.backup_dir):
            os.makedirs(d, exist_ok=True)
        self.path = os.path.join(self.dir, "leadking.db")
        self.lock = threading.RLock()
        self.con = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA journal_mode=WAL")
        self.con.execute("PRAGMA synchronous=FULL")  # survive a power cut without losing the last save
        self.con.execute("PRAGMA foreign_keys=ON")
        if self.con.execute("PRAGMA user_version").fetchone()[0] == 0:
            self.con.executescript("BEGIN;" + SCHEMA + "PRAGMA user_version=1; COMMIT;")
        self.upgrade()

    def upgrade(self):
        """Also needed after an older backup is restored."""
        with self.lock:
            for v in range(self.con.execute("PRAGMA user_version").fetchone()[0] + 1, SCHEMA_VERSION + 1):
                self.con.executescript("BEGIN;%s PRAGMA user_version=%d; COMMIT;" % (UPGRADES[v], v))

    # -- plumbing --
    def all(self, sql, *a):
        with self.lock:
            return [dict(r) for r in self.con.execute(sql, a)]

    def one(self, sql, *a):
        with self.lock:
            r = self.con.execute(sql, a).fetchone()
            return dict(r) if r else None

    def tx(self):
        return _Tx(self)

    def log(self, user, message, job_id=None):
        self.con.execute("INSERT INTO logs(job_id,user,message,at) VALUES(?,?,?,?)", (job_id, user, message, now()))

    # -- settings --
    def settings(self):
        out = json.loads(json.dumps(DEFAULT_SETTINGS))
        for r in self.all("SELECT key,value FROM settings"):
            out[r["key"]] = json.loads(r["value"])
        return out

    def save_settings(self, values):
        with self.tx():
            for k, v in values.items():
                self.con.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                                 (k, json.dumps(v)))

    # -- users & sessions --
    def needs_setup(self):
        return not self.one("SELECT 1 FROM users WHERE role='Admin'")

    def users(self):
        return self.all("SELECT id,username,name,role,must_change FROM users ORDER BY name")

    def add_user(self, username, name, role, pw, must_change=False, hashed=False):
        username, name = username.strip(), name.strip()
        if not username or not name or not pw:
            raise Invalid("Fill in the username, name and password.")
        if not hashed and len(pw) < 4:
            raise Invalid("Use a password with at least 4 characters.")
        try:
            with self.tx():
                self.con.execute("INSERT INTO users(username,name,role,pw,must_change,created_at) VALUES(?,?,?,?,?,?)",
                                 (username, name, role, pw if hashed else hash_pw(pw), int(must_change), now()))
        except sqlite3.IntegrityError:
            raise Invalid("The username “%s” is already taken." % username)

    def update_user(self, uid, name, role, pw=None):
        with self.tx():
            u = self.one("SELECT * FROM users WHERE id=?", uid)
            if not u:
                raise Missing()
            if u["role"] == "Admin" and role != "Admin":
                self._keep_one_admin(uid)
            self.con.execute("UPDATE users SET name=?,role=? WHERE id=?", (name.strip() or u["name"], role, uid))
            if pw:
                self.set_password(uid, pw, must_change=True)

    def _keep_one_admin(self, uid):
        if not self.one("SELECT 1 FROM users WHERE role='Admin' AND id<>?", uid):
            raise Invalid("There must be at least one administrator.")

    def delete_user(self, uid):
        with self.tx():
            self._keep_one_admin(uid)
            self.con.execute("DELETE FROM users WHERE id=?", (uid,))
            self.con.execute("UPDATE jobs SET data=json_set(data,'$.assigned','') WHERE json_extract(data,'$.assigned')=?", (str(uid),))

    def set_password(self, uid, pw, must_change=False):
        if len(pw) < 4:
            raise Invalid("Use a password with at least 4 characters.")
        with self.tx():
            self.con.execute("UPDATE users SET pw=?,must_change=? WHERE id=?", (hash_pw(pw), int(must_change), uid))
            self.con.execute("DELETE FROM sessions WHERE user_id=?", (uid,))

    def login(self, username, pw):
        u = self.one("SELECT * FROM users WHERE username=?", username.strip())
        if not u or not check_pw(pw, u["pw"]):
            return None
        with self.tx():
            if u["pw"].startswith("old$"):
                self.con.execute("UPDATE users SET pw=? WHERE id=?", (hash_pw(pw), u["id"]))
        return self.new_session(u["id"])

    def new_session(self, uid):
        token = secrets.token_urlsafe(32)
        with self.tx():
            self.con.execute("INSERT INTO sessions VALUES(?,?,?)", (_digest(token), uid, now()))
        return token

    def session_user(self, token):
        if not token:
            return None
        u = self.one("""SELECT u.id,u.username,u.name,u.role,u.must_change,s.last_seen FROM sessions s
                        JOIN users u ON u.id=s.user_id WHERE s.token=?""", _digest(token))
        if not u:
            return None
        age = datetime.now(timezone.utc) - datetime.fromisoformat(u.pop("last_seen"))
        if age > timedelta(days=30):
            self.end_session(token)
            return None
        if age > timedelta(hours=1):
            with self.tx():
                self.con.execute("UPDATE sessions SET last_seen=? WHERE token=?", (now(), _digest(token)))
        return u

    def end_session(self, token):
        with self.tx():
            self.con.execute("DELETE FROM sessions WHERE token=?", (_digest(token or ""),))

    # -- jobs --
    @staticmethod
    def clean_job(info):
        """Keep only known fields, in known shapes. Fields absent from `info` stay absent."""
        out = {k: str(info[k] if info[k] is not None else "").replace("\r\n", "\n").strip()[:20000]
               for k in TEXT_FIELDS if k in info}
        for key, (texts, nums) in ROW_FIELDS.items():
            if key not in info:
                continue
            rows = []
            for r in info[key] or []:
                row = {t: str(r.get(t) or "").strip() for t in texts}
                for n in nums:
                    row[n] = number(r.get(n))
                if key == "billing_charges" and r.get("gst") in (None, ""):
                    row["gst"] = default_gst(row["description"])
                if key == "deadlines" and not (row["name"] and row["due"]):
                    continue
                if row[texts[0]] or any(row[n] for n in nums if n != "gst"):
                    rows.append(row)
            out[key] = rows
        return out

    @staticmethod
    def _search(job_no, data):
        return " ".join([job_no] + [data.get(k, "") for k in SEARCH_FIELDS] +
                        [c["container_no"] for c in data.get("containers", [])]).lower()

    def create_job(self, info, user, file_ids=()):
        job_no = " ".join(str(info.get("job_no") or "").split())
        if not job_no:
            raise Invalid("Enter a job number.")
        jtype = info.get("type")
        if jtype not in wf.TYPES:
            raise Invalid("Choose a department for this shipment.")
        data, t = self.clean_job(info), now()
        data["papers"] = [{"name": n, "state": "", "by": "", "at": ""} for n in self.settings()["papers"][jtype]]
        for k in ("closing_bill_no", "closing_bill_amount", "closing_sgst", "closing_cgst", "bill_date", "bill_to"):
            data.pop(k, None)  # a bill is entered on its own, never copied along
        with self.tx():
            clash = self.one("SELECT archived FROM jobs WHERE job_no=?", job_no)
            if clash:
                raise Invalid("Job number %s already exists%s." % (job_no, " in the archive" if clash["archived"] else ""))
            jid = self.con.execute(
                "INSERT INTO jobs(job_no,type,flagged,data,search,created_at,updated_at,updated_by) VALUES(?,?,?,?,?,?,?,?)",
                (job_no, jtype, int(bool(info.get("is_flagged"))), json.dumps(data), self._search(job_no, data), t, t, user)).lastrowid
            for i, name in enumerate(self.settings()["steps"][jtype]):
                done = name == wf.FIRST
                self.con.execute("INSERT INTO steps(job_id,pos,name,status,by,at) VALUES(?,?,?,?,?,?)",
                                 (jid, i, name, "Completed" if done else "Pending", user if done else None, t if done else None))
            self.log(user, "Created shipment %s" % job_no, jid)
            self.attach(jid, file_ids, user)
            self._learn_parties(data)
        return self.job(jid)

    def attach(self, jid, file_ids, user):
        for fid in file_ids or ():
            f = self.one("SELECT * FROM files WHERE id=? AND job_id IS NULL", int(fid))
            if f:
                self.con.execute("UPDATE files SET job_id=? WHERE id=?", (jid, f["id"]))
                self.log(user, "Added file %s" % f["name"], jid)
                self.auto_tick(jid, f["kind"], user)

    def auto_tick(self, jid, kind, user):
        for s in self.all("SELECT * FROM steps WHERE job_id=? AND status='Pending'", jid):
            if s["name"] in wf.AUTO_TICK.get(kind, ()):
                self.con.execute("UPDATE steps SET status='Completed',by=?,at=? WHERE id=?", (user, now(), s["id"]))
                self.log(user, "Completed “%s” automatically" % s["name"], jid)

    def _learn_parties(self, data):
        for k in ("shipper", "consignee", "notify", "also_notify", "cha", "forwarding_agent"):
            text = data.get(k, "")
            name = text.split("\n")[0].strip()
            if "\n" in text and len(name) > 2 and not name.upper().startswith("SAME AS"):
                self.con.execute("""INSERT INTO parties(name,address,updated_at) VALUES(?,?,?)
                                    ON CONFLICT(name) DO UPDATE SET address=excluded.address WHERE parties.address=parties.name""", (name, text, now()))

    def job(self, jid):
        with self.lock:
            j = self.one("SELECT * FROM jobs WHERE id=?", jid)
            if not j:
                raise Missing()
            out = {k: "" for k in TEXT_FIELDS}
            out.update({k: [] for k in ROW_FIELDS})
            out.update(payments=[], papers=[{"name": n, "state": "", "by": "", "at": ""} for n in self.settings()["papers"][j["type"]]])
            out.update(json.loads(j.pop("data")))
            j.pop("search")
            out.update(j)
            out["is_flagged"] = bool(out.pop("flagged"))
            out["steps"] = self.all("SELECT id,name,status,by,at FROM steps WHERE job_id=? ORDER BY pos", jid)
            out["files"] = self.all("SELECT id,kind,name,size,job_rev,by,at FROM files WHERE job_id=? ORDER BY id DESC", jid)
            out["logs"] = self.all("SELECT user,message,at FROM logs WHERE job_id=? ORDER BY id DESC LIMIT 200", jid)
            out["records"] = self.all("SELECT id,kind,title,ref,updated_at FROM records WHERE job_id=? ORDER BY id DESC", jid)
            return out

    def update_job(self, jid, info, rev, user, file_ids=()):
        """Partial update: only the fields present in `info` change. `rev` must match what the user was looking at."""
        with self.tx():
            cur = self.one("SELECT * FROM jobs WHERE id=?", jid)
            if not cur:
                raise Missing()
            if rev != cur["rev"]:
                raise Conflict(self.job(jid))
            data = json.loads(cur["data"])
            before = dict(data)
            data.update(self.clean_job(info))
            if "deadlines" in info:  # someone may have ticked one while this form was open
                done = {(d["name"], d["due"]): d["done"] for d in before.get("deadlines", []) if d["done"]}
                for d in data["deadlines"]:
                    d["done"] = d["done"] or done.get((d["name"], d["due"]), "")
            job_no = " ".join(str(info.get("job_no") or cur["job_no"]).split())
            if self.one("SELECT 1 FROM jobs WHERE job_no=? AND id<>?", job_no, jid):
                raise Invalid("Job number %s already exists." % job_no)
            flagged = int(bool(info["is_flagged"])) if "is_flagged" in info else cur["flagged"]
            changed = [k.replace("_", " ") for k in data if data[k] != before.get(k, [] if k in ROW_FIELDS else "")]
            if job_no != cur["job_no"]:
                changed.insert(0, "job no (was %s)" % cur["job_no"])
            if flagged != cur["flagged"]:
                self.log(user, ("Marked as delayed: %s" % (data.get("flag_remarks") or "no reason given")) if flagged
                         else "Cleared the delay", jid)
                changed = [c for c in changed if c != "flag remarks"]
            if changed:
                self.log(user, "Changed " + ", ".join(changed[:8]) + (" and %d more" % (len(changed) - 8) if len(changed) > 8 else ""), jid)
            self.con.execute("UPDATE jobs SET job_no=?,flagged=?,data=?,search=?,rev=rev+1,updated_at=?,updated_by=? WHERE id=?",
                             (job_no, flagged, json.dumps(data), self._search(job_no, data), now(), user, jid))
            self.attach(jid, file_ids, user)
            self._learn_parties(data)
        return self.job(jid)

    def edit_job(self, jid, change, user):
        """For parts that are kept beside the form (papers, bill, payments, who handles it). `change` edits the data and
        says what it did. The revision stays, so documents already made do not count as out of date."""
        with self.tx():
            j = self.one("SELECT type,data FROM jobs WHERE id=?", jid)
            if not j:
                raise Missing()
            data = json.loads(j["data"])
            data["type"] = j["type"]
            if "papers" not in data:
                data["papers"] = [{"name": n, "state": "", "by": "", "at": ""} for n in self.settings()["papers"][j["type"]]]
            message = change(data)
            del data["type"]
            self.con.execute("UPDATE jobs SET data=?,updated_at=?,updated_by=? WHERE id=?", (json.dumps(data), now(), user, jid))
            if message:
                self.log(user, message, jid)
        return self.job(jid)

    def assign(self, jid, uid, user):
        who = self.one("SELECT id,name FROM users WHERE id=?", uid) if uid else None

        def change(d):
            d["assigned"] = str(who["id"]) if who else ""
            return "Gave the shipment to %s" % who["name"] if who else "Nobody handles the shipment now"
        return self.edit_job(jid, change, user)

    def set_paper(self, jid, name, state, user):
        name = " ".join(str(name or "").split())[:120]
        if not name or state not in ("", "received", "na", "remove"):
            raise Invalid("Enter the name of the paper.")

        def change(d):
            p = next((p for p in d["papers"] if p["name"].lower() == name.lower()), None)
            if state == "remove":
                d["papers"] = [x for x in d["papers"] if x is not p]
                return "Removed “%s” from the papers to collect" % name
            if not p:
                p = {"name": name}
                d["papers"].append(p)
            p.update(state=state, by=user if state else "", at=now() if state else "")
            return {"": "Waiting for “%s”", "received": "Received “%s”", "na": "“%s” is not needed"}[state] % p["name"]
        return self.edit_job(jid, change, user)

    def tick_deadline(self, jid, name, done, user):
        def change(d):
            hit = [x for x in d.get("deadlines", []) if x["name"] == name]
            if not hit:
                raise Invalid("That deadline was changed on another PC.")
            hit[0]["done"] = user if done else ""
            return ("Met the deadline “%s”" if done else "Reopened the deadline “%s”") % name
        return self.edit_job(jid, change, user)

    def link_record(self, rid, jid, user):
        with self.tx():
            r = self.record(rid)
            if not self.one("SELECT 1 FROM jobs WHERE id=?", jid):
                raise Missing()
            self.con.execute("UPDATE records SET job_id=? WHERE id=?", (jid, rid))
            self.log(user, "Started from quotation %s" % r["ref"], jid)
        return self.record(rid)

    def archive_job(self, jid, archived, user):
        with self.tx():
            if not self.con.execute("UPDATE jobs SET archived=?,updated_at=? WHERE id=?", (int(archived), now(), jid)).rowcount:
                raise Missing()
            self.log(user, "Archived the shipment" if archived else "Restored the shipment from the archive", jid)

    def set_step(self, jid, sid, status, user, closing=None):
        if status not in ("Pending", "Completed", "N/A"):
            raise Invalid("Unknown status.")
        with self.tx():
            s = self.one("SELECT * FROM steps WHERE id=? AND job_id=?", sid, jid)
            if not s:
                raise Missing()
            t = now()
            if s["name"] == wf.LAST:
                if status == "N/A":
                    raise Invalid("The last step can only be completed or reopened.")
                data = json.loads(self.one("SELECT data FROM jobs WHERE id=?", jid)["data"])
                closing = closing or {}
                if status == "Completed" and not str(closing.get("bill_no") or data.get("closing_bill_no") or "").strip():
                    raise Invalid("Enter the bill number to close this job.")
                if status == "Completed" and closing:  # reopening keeps the bill, because payments may hang on it
                    for field, key in (("closing_bill_no", "bill_no"), ("closing_bill_amount", "bill_amount"), ("closing_sgst", "sgst"),
                                       ("closing_cgst", "cgst"), ("bill_date", "bill_date"), ("bill_to", "bill_to")):
                        if key in closing:
                            data[field] = str(closing[key] or "").strip()[:200]
                self.con.execute("UPDATE jobs SET status=?,data=?,rev=rev+1 WHERE id=?",
                                 ("Closed" if status == "Completed" else "Active", json.dumps(data), jid))
            self.con.execute("UPDATE steps SET status=?,by=?,at=? WHERE id=?",
                             (status, None if status == "Pending" else user, None if status == "Pending" else t, sid))
            self.con.execute("UPDATE jobs SET updated_at=?,updated_by=? WHERE id=?", (t, user, jid))
            verb = {"Completed": "Completed", "Pending": "Reopened", "N/A": "Marked not applicable:"}[status]
            self.log(user, "%s “%s”" % (verb, s["name"]), jid)
        return self.job(jid)

    def list_jobs(self, jtype=None, status=None, q="", archived=False, flagged=False, limit=100, offset=0, assigned=None):
        where, args = ["archived=?"], [int(archived)]
        if jtype:
            where.append("type=?"); args.append(jtype)
        if status:
            where.append("status=?"); args.append(status)
        if flagged:
            where.append("flagged=1")
        if assigned is not None:
            where.append("coalesce(json_extract(data,'$.assigned'),'')=?"); args.append(assigned)
        for word in q.lower().split():
            where.append("instr(search,?)>0"); args.append(word)
        w = " AND ".join(where)
        with self.lock:
            total = self.one("SELECT count(*) n FROM jobs WHERE " + w, *args)["n"]
            rows = self.all("SELECT * FROM jobs WHERE " + w + " ORDER BY updated_at DESC LIMIT ? OFFSET ?", *args, limit, offset)
            steps = {}
            if rows:
                marks = ",".join("?" * len(rows))
                for s in self.all("SELECT job_id,name,status FROM steps WHERE job_id IN (%s) ORDER BY job_id,pos" % marks,
                                  *[r["id"] for r in rows]):
                    steps.setdefault(s["job_id"], []).append(s)
        out = []
        for r in rows:
            d, st = json.loads(r["data"]), steps.get(r["id"], [])
            used = [s for s in st if s["status"] != "N/A"]
            out.append({
                "id": r["id"], "job_no": r["job_no"], "type": r["type"], "status": r["status"], "is_flagged": bool(r["flagged"]),
                "updated_at": r["updated_at"], "updated_by": r["updated_by"], "created_at": r["created_at"],
                "shipper": d.get("shipper", "").split("\n")[0], "consignee": d.get("consignee", "").split("\n")[0],
                **{k: d.get(k, "") for k in ("file_ref_no", "vessel_voyage", "carrier", "port_of_loading", "port_of_discharge",
                                             "final_destination", "eta", "etd", "flag_remarks", "assigned")},
                "deadlines": [x for x in d.get("deadlines", []) if not x["done"]],
                "missing": [p["name"] for p in d.get("papers", []) if not p["state"]],
                "done": sum(s["status"] == "Completed" for s in used), "steps": len(used),
                "next": next((s["name"] for s in st if s["status"] == "Pending"), None)})
        return {"total": total, "jobs": out}

    # -- files --
    def add_file(self, content, name, kind, user, job_id=None, job_rev=None):
        ext = os.path.splitext(name)[1].lower()[:10]
        stored = secrets.token_hex(12) + "".join(c for c in ext if c.isalnum() or c == ".")
        with open(os.path.join(self.files_dir, stored), "wb") as f:
            f.write(content)
        with self.tx():
            if job_id and job_rev is not None:  # a regenerated document replaces the previous one
                for old in self.all("SELECT * FROM files WHERE job_id=? AND kind=? AND job_rev IS NOT NULL", job_id, kind):
                    self.con.execute("DELETE FROM files WHERE id=?", (old["id"],))
                    self._unlink(old["stored"])
            fid = self.con.execute("INSERT INTO files(job_id,kind,name,stored,size,job_rev,by,at) VALUES(?,?,?,?,?,?,?,?)",
                                   (job_id, kind, name, stored, len(content), job_rev, user, now())).lastrowid
            if job_id:
                self.auto_tick(job_id, kind, user)
        return fid

    def _unlink(self, stored):
        try:
            os.remove(os.path.join(self.files_dir, stored))
        except OSError:
            pass

    def delete_file(self, fid, user):
        with self.tx():
            f = self.one("SELECT * FROM files WHERE id=?", fid)
            if not f:
                raise Missing()
            self.con.execute("DELETE FROM files WHERE id=?", (fid,))
            self.log(user, "Removed file %s" % f["name"], f["job_id"])
            self._unlink(f["stored"])
        return f

    def drop_stray_uploads(self):
        """Checklists that were read for autofill but whose form was never saved."""
        cutoff = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        for f in self.all("SELECT * FROM files WHERE job_id IS NULL AND at<?", cutoff):
            with self.tx():
                self.con.execute("DELETE FROM files WHERE id=?", (f["id"],))
            self._unlink(f["stored"])

    # -- quotes, load plans, stuffing reports --
    def next_ref(self, kind_prefix):
        year = datetime.now().year
        head = "%s/%d/" % (kind_prefix, year)
        top = 0
        for r in self.all("SELECT ref FROM records WHERE kind='quote' AND ref LIKE ?", head + "%"):
            tail = r["ref"][len(head):]
            if tail.isdigit():
                top = max(top, int(tail))
        return "%s%04d" % (head, top + 1)

    def list_records(self, kind, q=""):
        args, where = [kind], "kind=?"
        for word in q.lower().split():
            where += " AND instr(lower(title||' '||ref),?)>0"; args.append(word)
        return self.all("""SELECT r.id,r.kind,r.title,r.ref,r.job_id,r.rev,r.updated_by,r.updated_at,j.job_no FROM records r
                           LEFT JOIN jobs j ON j.id=r.job_id WHERE """ + where + " ORDER BY r.updated_at DESC LIMIT 300", *args)

    def record(self, rid):
        r = self.one("SELECT * FROM records WHERE id=?", rid)
        if not r:
            raise Missing()
        r["data"] = json.loads(r["data"])
        return r

    def save_record(self, rid, body, user):
        title = str(body.get("title") or "").strip()[:200] or "Untitled"
        ref, data, t = str(body.get("ref") or "").strip()[:60], json.dumps(body.get("data") or {}), now()
        job_id = body.get("job_id") or None
        with self.tx():
            if rid is not None and "job_id" not in body:
                job_id = self.record(rid)["job_id"]
            if job_id and not self.one("SELECT 1 FROM jobs WHERE id=?", job_id):
                job_id = None
            if rid is None:
                kind = body.get("kind")
                if kind not in ("quote", "plan", "report"):
                    raise Invalid("Unknown record type.")
                if kind == "quote" and (not ref or self.one("SELECT 1 FROM records WHERE kind='quote' AND ref=?", ref)):
                    ref = self.next_ref("EQI" if (body.get("data") or {}).get("kind") == "import" else "EQ")
                    data = json.dumps({**(body.get("data") or {}), "ref": ref})
                rid = self.con.execute("""INSERT INTO records(kind,title,ref,job_id,data,created_by,updated_by,created_at,updated_at)
                                          VALUES(?,?,?,?,?,?,?,?,?)""", (kind, title, ref, job_id, data, user, user, t, t)).lastrowid
            else:
                cur = self.record(rid)
                if body.get("rev") != cur["rev"]:
                    raise Conflict(cur)
                self.con.execute("UPDATE records SET title=?,ref=?,job_id=?,data=?,rev=rev+1,updated_by=?,updated_at=? WHERE id=?",
                                 (title, ref, job_id, data, user, t, rid))
            names = {"quote": "quotation", "plan": "loading plan", "report": "stuffing report"}
            rec = self.record(rid)
            self.log(user, "Saved %s %s" % (names[rec["kind"]], ref or title), job_id)
        return rec

    def delete_record(self, rid, user):
        with self.tx():
            r = self.record(rid)
            self.con.execute("DELETE FROM records WHERE id=?", (rid,))
            self.log(user, "Deleted %s %s" % (r["kind"], r["ref"] or r["title"]), r["job_id"])
        return r

    # -- home --
    def overview(self):
        with self.lock:
            counts = {t: {"active": 0, "delayed": 0, "closed": 0} for t in wf.TYPES}
            for r in self.all("SELECT type,status,flagged,count(*) n FROM jobs WHERE archived=0 GROUP BY 1,2,3"):
                c = counts[r["type"]]
                c["active" if r["status"] == "Active" else "closed"] += r["n"]
                if r["flagged"] and r["status"] == "Active":
                    c["delayed"] += r["n"]
            return {"counts": counts, "active": self.list_jobs(status="Active", limit=1000)["jobs"],
                    "recent": self.all("""SELECT l.user,l.message,l.at,l.job_id,j.job_no FROM logs l LEFT JOIN jobs j ON j.id=l.job_id
                                          ORDER BY l.id DESC LIMIT 25""")}


class _Tx:
    """Nested-safe write transaction."""
    def __init__(self, db):
        self.db = db

    def __enter__(self):
        self.db.lock.acquire()
        self.outer = not self.db.con.in_transaction
        if self.outer:
            self.db.con.execute("BEGIN IMMEDIATE")

    def __exit__(self, exc, *_):
        try:
            if self.outer:
                self.db.con.execute("ROLLBACK" if exc else "COMMIT")
        finally:
            self.db.lock.release()


def _digest(token):
    return hashlib.sha256(token.encode()).hexdigest()
