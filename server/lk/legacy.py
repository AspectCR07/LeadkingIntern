"""Brings shipments over from the previous dashboard's folder (db.json and its uploads)."""
import json
import os

from . import workflows as wf
from .db import TEXT_FIELDS, Invalid, now


def import_folder(db, folder, user):
    path = next((p for p in (os.path.join(folder, "db.json"), folder) if os.path.isfile(p) and p.lower().endswith(".json")), None)
    if not path:
        raise Invalid("No db.json could be read there. If the folder is inside Desktop, Documents or Downloads, copy it to C:\\ first and enter that.")
    try:
        with open(path, encoding="utf-8") as f:
            old = json.load(f)
        jobs = old["jobs"]
    except (ValueError, KeyError, TypeError):
        raise Invalid("That db.json could not be read as data from the old dashboard.")
    root, by_job = os.path.dirname(path), {}
    for table in ("cargo_items", "containers", "billing_charges", "documents", "history_logs", "workflow_steps"):
        for row in old.get(table) or []:
            by_job.setdefault((table, row.get("job_id")), []).append(row)
    done = {"jobs": 0, "skipped": 0, "files": 0, "users": 0}

    for u in old.get("users") or []:
        if u.get("passwordHash") and not db.one("SELECT 1 FROM users WHERE username=?", u.get("username", "")):
            # Always as staff: the old admin password was public. An administrator can promote people afterwards.
            # Old passwords equalled the usernames, so everyone picks a new one at first sign-in.
            db.add_user(u["username"], u.get("name") or u["username"], "Staff", "old$" + u["passwordHash"], True, hashed=True)
            done["users"] += 1

    for j in jobs:
        rows = lambda table: by_job.get((table, j.get("id")), [])
        if j.get("type") not in wf.TYPES or not j.get("job_no") or db.one("SELECT 1 FROM jobs WHERE job_no=?", str(j["job_no"]).strip()):
            done["skipped"] += 1
            continue
        info = {k: j[k] for k in TEXT_FIELDS if k in j}
        info.update({k: j[k] for k in ("job_no", "type", "is_flagged") if k in j})
        info.update({t: rows(t) for t in ("cargo_items", "containers", "billing_charges")})
        with db.tx():
            jid = db.create_job(info, user)["id"]
            steps = rows("workflow_steps")
            if steps:
                db.con.execute("DELETE FROM steps WHERE job_id=?", (jid,))
                for i, s in enumerate(sorted(steps, key=lambda s: s.get("id") or 0)):
                    name = wf.LEGACY_NAMES.get(s["name"], s["name"])
                    status = s.get("status") if s.get("status") in ("Completed", "N/A") else "Pending"
                    db.con.execute("INSERT INTO steps(job_id,pos,name,status,by,at) VALUES(?,?,?,?,?,?)",
                                   (jid, i, name, status, s.get("updated_by"), s.get("updated_at")))
            db.con.execute("DELETE FROM logs WHERE job_id=?", (jid,))
            for h in rows("history_logs"):
                db.con.execute("INSERT INTO logs(job_id,user,message,at) VALUES(?,?,?,?)", (
                    jid, str(h.get("user") or h.get("username") or "Old dashboard"), str(h.get("message") or h.get("action") or ""),
                    str(h.get("timestamp") or h.get("created_at") or now())))
            db.log(user, "Brought over from the old dashboard", jid)
            status = "Active" if j.get("status", "Active") == "Active" else "Closed"
            db.con.execute("UPDATE jobs SET status=?,created_at=?,updated_at=? WHERE id=?",
                           (status, j.get("created_at") or now(), j.get("updated_at") or now(), jid))
        done["jobs"] += 1
        for d in rows("documents"):
            name = os.path.basename(str(d.get("download_url") or "").replace("\\", "/"))
            hit = next((os.path.join(root, sub, name) for sub in ("uploads", "downloads", "public/uploads", "public/downloads", "Generated")
                        if name and os.path.isfile(os.path.join(root, sub, name))), None)
            if hit:
                with open(hit, "rb") as f:
                    db.add_file(f.read(), d.get("name") or name if os.path.splitext(d.get("name") or "")[1] else name, "other", user, jid)
                done["files"] += 1
    return done
