"""The office server: web pages, API, live updates and discovery, in one process."""
import asyncio
import json
import logging
import os
import re
import secrets
import socket
import time
from urllib.parse import quote, urlsplit

from aiohttp import ClientSession, ClientTimeout, web

from . import accounts, backup, documents, hscodes, legacy, mail, parsers, trips, workflows as wf
from .db import DB, DEFAULT_SETTINGS, Conflict, Invalid, Missing, number

VERSION = "1.2.1"
PORT, DISCOVERY_PORT = 8420, 8421
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = next(p for p in (os.path.join(ROOT, "web"), os.path.join(ROOT, "..", "web")) if os.path.isdir(p))
MIME = {".js": "text/javascript", ".css": "text/css", ".html": "text/html", ".svg": "image/svg+xml", ".ico": "image/x-icon", ".png": "image/png"}
KINDS = {"checklist", "bl", "awb", "billing", "notice", "invoice", "packing", "plan", "other"}
log = logging.getLogger("leadking")
routes = web.RouteTableDef()


class Hub:
    """Everyone connected right now, and which shipment each of them has open for editing."""
    def __init__(self):
        self.queues = {}

    def send(self, **event):
        for q in list(self.queues):
            if q.qsize() < 500:
                q.put_nowait(event)

    def people(self):
        seen = {}
        for info in self.queues.values():
            p = seen.setdefault(info["user_id"], {"name": info["name"], "editing": []})
            if info.get("editing"):
                p["editing"].append(info["editing"])
        return sorted(seen.values(), key=lambda p: p["name"])


def reply(data=None, status=200):
    return web.json_response({} if data is None else data, status=status, headers={"Cache-Control": "no-store"})


async def body(req):
    try:
        b = await req.json()
    except (ValueError, UnicodeDecodeError):
        b = None
    if not isinstance(b, dict):
        raise Invalid("The request could not be read.")
    return b


def work(fn, *a):
    """Database and document work happens off the network thread, so one slow PDF never freezes the others."""
    return asyncio.get_running_loop().run_in_executor(None, fn, *a)


def is_local(req):
    return req.remote in ("127.0.0.1", "::1")


@web.middleware
async def guard(req, handler):
    try:
        if req.path.startswith("/api/"):
            if req.method != "GET":
                # A page on another site cannot set this header, nor match the host it is posting to.
                origin = req.headers.get("Origin")
                if req.headers.get("X-LK") != "1" or (origin and urlsplit(origin).netloc != req.host):
                    return reply({"error": "Request refused."}, 403)
            open_to_all = req.path in ("/api/boot", "/api/login", "/api/setup", "/api/takeover") or req.method == "GET" and req.path.startswith("/api/mail/")
            user = await work(req.app["db"].session_user, req.cookies.get("lk"))
            if not user and not open_to_all:
                return reply({"error": "Please sign in.", "signin": True}, 401)
            if user and user["must_change"] and not open_to_all and req.path not in ("/api/password", "/api/logout"):
                return reply({"error": "Choose a new password first."}, 403)
            if req.path.startswith("/api/admin/") and user["role"] != "Admin":
                return reply({"error": "Only an administrator can do this."}, 403)
            req["user"] = user
        resp = await handler(req)
        return resp
    except web.HTTPException:
        raise
    except Conflict as e:
        return reply({"error": "Someone else saved this first.", "conflict": e.current}, 409)
    except Missing:
        return reply({"error": "This no longer exists. It may have been deleted on another PC."}, 404)
    except (Invalid, ValueError) as e:
        return reply({"error": str(e) or "That could not be processed."}, 400)
    except (ConnectionResetError, asyncio.CancelledError):
        raise
    except Exception:
        log.exception("%s %s", req.method, req.path)
        return reply({"error": "Something went wrong on the main PC. The details are in its log file."}, 500)


async def add_headers(req, resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    resp.headers.setdefault("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
                            "worker-src 'self' blob:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'self'")


# ---- signing in ----------------------------------------------------------------------------------------------------

def with_session(token, data=None):
    r = reply(data or {"ok": True})
    r.set_cookie("lk", token, httponly=True, samesite="Strict", max_age=30 * 86400)
    return r


@routes.get("/api/boot")
async def boot(req):
    db = req.app["db"]
    if await work(db.needs_setup):
        return reply({"setup": True, "local": is_local(req), "version": VERSION})
    if not req["user"]:
        return reply({"user": None, "version": VERSION})
    s = await work(db.settings)
    return reply({"user": req["user"], "version": VERSION, "company": s["company"], "tds_percent": s["tds_percent"], "gstin": s["gstin"], "mail_sign": s["mail_sign"], "steps": s["steps"],
                  "people": req.app["hub"].people(), "staff": await work(db.all, "SELECT id,name FROM users ORDER BY name"), "addresses": addresses(), "port": req.app["port"]})


@routes.post("/api/setup")
async def setup(req):
    db, b = req.app["db"], await body(req)
    if not is_local(req):
        raise Invalid("Set up the app on the main PC first.")

    def go():
        with db.tx():
            if not db.needs_setup():
                raise Invalid("The app is already set up.")
            db.add_user(b.get("username", ""), b.get("name", ""), "Admin", b.get("password", ""))
            for d in b.get("staff") or []:
                db.add_user(d.get("username", ""), d.get("name", ""), "Staff", d.get("password", ""), must_change=True)
        return db.login(b["username"], b["password"])
    return with_session(await work(go))


@routes.post("/api/takeover")
async def takeover(req):
    """A new main PC continues from the old one's data. Only before anything is set up, and only on this PC."""
    db, b = req.app["db"], await body(req)
    if not is_local(req) or not await work(db.needs_setup):
        raise Invalid("This is only possible while setting up a new main PC.")
    await work(backup.take_over, db, str(b.get("folder", "")).strip().strip('"'))
    return reply()


@routes.post("/api/login")
async def login(req):
    db, b, tries = req.app["db"], await body(req), req.app["tries"]
    key, t = (req.remote, str(b.get("username", "")).lower()), time.monotonic()
    recent = [x for x in tries.get(key, []) if t - x < 60]
    if len(recent) >= 8:
        return reply({"error": "Too many attempts. Wait a minute and try again."}, 429)
    token = await work(db.login, str(b.get("username", "")), str(b.get("password", "")))
    if not token:
        tries[key] = recent + [t]
        return reply({"error": "That username and password do not match."}, 400)
    tries.pop(key, None)
    return with_session(token)


@routes.post("/api/logout")
async def logout(req):
    await work(req.app["db"].end_session, req.cookies.get("lk"))
    r = reply({"ok": True})
    r.del_cookie("lk")
    return r


@routes.post("/api/password")
async def password(req):
    db, b, u = req.app["db"], await body(req), req["user"]

    def go():
        token = db.login(u["username"], str(b.get("old", "")))
        if not token:
            raise Invalid("The current password is not right.")
        new = str(b.get("new", ""))
        if new.lower() == u["username"].lower() or new == b.get("old"):
            raise Invalid("Choose a password that differs from your username and your old password.")
        db.set_password(u["id"], new)
        return db.login(u["username"], new)
    return with_session(await work(go))


# ---- live updates --------------------------------------------------------------------------------------------------

@routes.get("/api/events")
async def events(req):
    hub, q = req.app["hub"], asyncio.Queue()
    resp = web.StreamResponse(headers={"Content-Type": "text/event-stream", "Cache-Control": "no-store", "X-Accel-Buffering": "no"})
    await resp.prepare(req)
    cid = secrets.token_hex(8)
    hub.queues[q] = {"cid": cid, "user_id": req["user"]["id"], "name": req["user"]["name"], "editing": None}
    try:
        await resp.write(("data: %s\n\n" % json.dumps({"t": "hello", "cid": cid, "version": VERSION})).encode())
        hub.send(t="people", people=hub.people())
        while not req.app["stopping"].is_set():
            try:
                event = await asyncio.wait_for(q.get(), 15)
                await resp.write(("data: %s\n\n" % json.dumps(event)).encode())
            except asyncio.TimeoutError:
                if not await work(req.app["db"].session_user, req.cookies.get("lk")):
                    break
                await resp.write(b": still here\n\n")
    except (ConnectionResetError, asyncio.CancelledError):
        pass
    finally:
        hub.queues.pop(q, None)
        hub.send(t="people", people=hub.people())
    return resp


@routes.post("/api/presence")
async def presence(req):
    b, hub = await body(req), req.app["hub"]
    for info in hub.queues.values():
        if info["cid"] == b.get("cid") and info["user_id"] == req["user"]["id"]:
            info["editing"] = b.get("job") if isinstance(b.get("job"), int) else None
    hub.send(t="people", people=hub.people())
    return reply()


# ---- shipments -----------------------------------------------------------------------------------------------------

def changed(req, jid=None, what="job", **more):
    req.app["hub"].send(t=what, id=jid, by=req["user"]["name"], **more)


@routes.get("/api/overview")
async def overview(req):
    return reply(await work(req.app["db"].overview))


@routes.get("/api/jobs")
async def jobs(req):
    q = req.query
    return reply(await work(lambda: req.app["db"].list_jobs(
        q.get("type"), q.get("status"), q.get("q", "")[:200], q.get("archived") == "1", q.get("flagged") == "1",
        min(int(q.get("limit", 100)), 1000), max(int(q.get("offset", 0)), 0), q.get("assigned"))))


@routes.post("/api/jobs")
async def job_create(req):
    b = await body(req)
    j = await work(req.app["db"].create_job, b.get("info") or {}, req["user"]["name"], b.get("files") or ())
    changed(req, j["id"])
    return reply(j)


@routes.get(r"/api/jobs/{id:\d+}")
async def job_get(req):
    return reply(await work(req.app["db"].job, int(req.match_info["id"])))


@routes.put(r"/api/jobs/{id:\d+}")
async def job_put(req):
    b, jid = await body(req), int(req.match_info["id"])
    j = await work(req.app["db"].update_job, jid, b.get("info") or {}, b.get("rev"), req["user"]["name"], b.get("files") or ())
    changed(req, jid)
    return reply(j)


@routes.post(r"/api/jobs/{id:\d+}/{act:archive|restore}")
async def job_archive(req):
    jid = int(req.match_info["id"])
    await work(req.app["db"].archive_job, jid, req.match_info["act"] == "archive", req["user"]["name"])
    changed(req, jid)
    return reply()


@routes.post(r"/api/jobs/{id:\d+}/steps/{sid:\d+}")
async def job_step(req):
    b, jid = await body(req), int(req.match_info["id"])
    j = await work(req.app["db"].set_step, jid, int(req.match_info["sid"]), b.get("status"), req["user"]["name"], b.get("closing"))
    changed(req, jid)
    return reply(j)


@routes.post(r"/api/jobs/{id:\d+}/{what:assign|paper|deadline|bill|payment|payment-remove}")
async def job_part(req):
    b, jid, db, user = await body(req), int(req.match_info["id"]), req.app["db"], req["user"]["name"]
    j = await work({
        "assign": lambda: db.assign(jid, b.get("user"), user),
        "paper": lambda: db.set_paper(jid, b.get("name"), b.get("state"), user),
        "deadline": lambda: db.tick_deadline(jid, b.get("name"), bool(b.get("done")), user),
        "bill": lambda: accounts.set_bill(db, jid, b, user),
        "payment": lambda: accounts.add_payment(db, jid, b, user),
        "payment-remove": lambda: accounts.drop_payment(db, jid, b.get("id"), user),
    }[req.match_info["what"]])
    changed(req, jid)
    return reply(j)


# ---- tracking, sailings and flights --------------------------------------------------------------------------------

@routes.get("/api/moving")
async def moving(req):
    return reply({"jobs": await work(trips.moving, req.app["db"])})


@routes.get("/api/trips")
async def trips_find(req):
    q = req.query
    return reply(await work(trips.find, req.app["db"], q.get("mode", "sea"), q.get("from", ""), q.get("to", ""), q.get("since", "")))


@routes.post("/api/trips")
async def trips_add(req):
    b = await body(req)
    r = await work(trips.add, req.app["db"], b.get("mode"), b.get("rows"), req["user"]["name"])
    changed(req, None, "trip")
    return reply(r)


# ---- accounts ------------------------------------------------------------------------------------------------------

@routes.get("/api/owed")
async def owed(req):
    return reply(await work(accounts.owed, req.app["db"]))


@routes.get("/api/month")
async def month(req):
    db = req.app["db"]
    m = await work(accounts.month, db, req.query.get("month", ""))
    if "excel" not in req.query:
        return reply({k: m[k] for k in ("month", "depts", "customers")})
    data = await work(accounts.month_sheet, m, (await work(db.settings))["company"])
    return web.Response(body=data, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ---- email ---------------------------------------------------------------------------------------------------------

@routes.post("/api/mail")
async def mail_new(req):
    b, db = await body(req), req.app["db"]
    token, m = await work(mail.leave, req.app["mail"], db, b)
    name = str(b.get("remember") or "").strip()[:200]

    def go():
        with db.tx():
            if name and m["to"]:
                db.con.execute("INSERT INTO parties(name,address,updated_at,email) VALUES(?,?,datetime(),?) ON CONFLICT(name) DO UPDATE SET email=excluded.email",
                               (name, name, m["to"]))
            if b.get("job_id"):
                db.log(req["user"]["name"], "Prepared an email: %s" % m["subject"], b["job_id"])
    await work(go)
    if name:
        changed(req, None, "party")
    return reply({"token": token, "id": m["id"]})


@routes.get("/api/mail/{token}")
async def mail_take(req):
    """For the desktop app, which has no sign-in. The token is long, random and good for one collection within minutes."""
    m = mail.take(req.app["mail"], req.match_info["token"])
    if not m or m["taken"]:
        raise Missing()
    m["taken"] = True
    req.app["hub"].send(t="mail", id=m["id"])
    return web.Response(text=mail.as_xml(m), content_type="application/xml", headers={"Cache-Control": "no-store"})


@routes.get(r"/api/mail/{token}/{n:\d+}")
async def mail_file(req):
    m, n = mail.take(req.app["mail"], req.match_info["token"]), int(req.match_info["n"])
    if not m or n >= len(m["files"]) or not os.path.isfile(m["files"][n]["path"]):
        raise Missing()
    return web.FileResponse(m["files"][n]["path"], headers={"Content-Type": "application/octet-stream", "Cache-Control": "no-store"})


@routes.post(r"/api/jobs/{id:\d+}/generate")
async def job_generate(req):
    b, jid, db, user = await body(req), int(req.match_info["id"]), req.app["db"], req["user"]["name"]

    def go():
        job, settings = db.job(jid), db.settings()
        for kind in b.get("kinds") or []:
            name, data = documents.build(job, kind, settings, b.get("notice") if isinstance(b.get("notice"), dict) else None)
            db.add_file(data, name, kind, user, jid, job["rev"])
            with db.tx():
                db.log(user, "Made %s" % name, jid)
        return db.job(jid)
    j = await work(go)
    changed(req, jid)
    return reply(j)


@routes.get(r"/api/jobs/{id:\d+}/billing")
async def job_billing(req):
    db = req.app["db"]
    j = await work(db.job, int(req.match_info["id"]))
    return reply(documents.billing_totals(j["billing_charges"], number((await work(db.settings))["tds_percent"])))


# ---- files ---------------------------------------------------------------------------------------------------------

async def upload(req):
    name, content, extra = "file", None, {}
    async for part in await req.multipart():
        if part.name == "file":
            name = re.sub(r'[\x00-\x1f<>:"/\\|?*]', "_", os.path.basename(part.filename or "file"))[-150:]
            content = bytes(await part.read(decode=True))
        else:
            extra[part.name] = (await part.text())[:100]
    if not content:
        raise Invalid("That file is empty.")
    return name, content, extra


@routes.post("/api/parse")
async def parse(req):
    name, content, _ = await upload(req)

    def go():
        try:
            kind, info = parsers.parse_file(content, name)
        except ValueError:
            raise
        except Exception:
            log.exception("reading %s", name)
            raise Invalid("This file could not be read. It may be damaged or password protected.")
        return {"info": info, "kind": kind, "file": {"id": req.app["db"].add_file(content, name, kind, req["user"]["name"]), "name": name}}
    return reply(await work(go))


@routes.post("/api/cartons")
async def cartons(req):
    name, content, _ = await upload(req)

    def go():
        try:
            return parsers.parse_cartons(content, name)
        except ValueError:
            raise
        except Exception:
            raise Invalid("This file could not be read as an Excel workbook.")
    return reply({"items": await work(go)})


@routes.post(r"/api/jobs/{id:\d+}/files")
async def file_add(req):
    jid, db = int(req.match_info["id"]), req.app["db"]
    name, content, extra = await upload(req)
    kind = extra.get("kind") if extra.get("kind") in KINDS else "other"

    def go():
        db.job(jid)
        db.add_file(content, name, kind, req["user"]["name"], jid)
        with db.tx():
            db.log(req["user"]["name"], "Added file %s" % name, jid)
        return db.job(jid)
    j = await work(go)
    changed(req, jid)
    return reply(j)


@routes.get(r"/api/files/{id:\d+}")
async def file_get(req):
    db = req.app["db"]
    f = await work(db.one, "SELECT * FROM files WHERE id=?", int(req.match_info["id"]))
    path = f and os.path.join(db.files_dir, f["stored"])
    if not f or not os.path.isfile(path):
        raise Missing()
    ext = os.path.splitext(f["name"])[1].lower()
    show = ext in (".pdf", ".png", ".jpg", ".jpeg") and "download" not in req.query
    return web.FileResponse(path, headers={
        "Content-Type": {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}.get(ext, "application/octet-stream"),
        "Content-Disposition": "%s; filename*=UTF-8''%s" % ("inline" if show else "attachment", quote(f["name"])),
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; frame-ancestors 'self'", "Cache-Control": "no-store"})


@routes.delete(r"/api/files/{id:\d+}")
async def file_delete(req):
    f = await work(req.app["db"].delete_file, int(req.match_info["id"]), req["user"]["name"])
    changed(req, f["job_id"])
    return reply()


# ---- quotes, plans, reports, address book --------------------------------------------------------------------------

@routes.get("/api/records")
async def records(req):
    return reply({"records": await work(req.app["db"].list_records, req.query.get("kind", "quote"), req.query.get("q", ""))})


@routes.get("/api/next-ref")
async def next_ref(req):
    return reply({"ref": await work(req.app["db"].next_ref, "EQI" if req.query.get("kind") == "import" else "EQ")})


@routes.post("/api/records")
async def record_new(req):
    r = await work(req.app["db"].save_record, None, await body(req), req["user"]["name"])
    changed(req, r["id"], "record", kind=r["kind"], job=r["job_id"])
    return reply(r)


@routes.get(r"/api/records/{id:\d+}")
async def record_get(req):
    return reply(await work(req.app["db"].record, int(req.match_info["id"])))


@routes.put(r"/api/records/{id:\d+}")
async def record_put(req):
    r = await work(req.app["db"].save_record, int(req.match_info["id"]), await body(req), req["user"]["name"])
    changed(req, r["id"], "record", kind=r["kind"], job=r["job_id"])
    return reply(r)


@routes.post(r"/api/records/{id:\d+}/link")
async def record_link(req):
    b, rid = await body(req), int(req.match_info["id"])
    r = await work(req.app["db"].link_record, rid, b.get("job_id"), req["user"]["name"])
    changed(req, rid, "record", kind=r["kind"], job=r["job_id"])
    return reply(r)


@routes.delete(r"/api/records/{id:\d+}")
async def record_delete(req):
    r = await work(req.app["db"].delete_record, int(req.match_info["id"]), req["user"]["name"])
    changed(req, r["id"], "record", kind=r["kind"], job=r["job_id"], deleted=True)
    return reply()


@routes.post("/api/export/{what:quote|report}")
async def export(req):
    b = await body(req)
    data = await work(documents.quote_sheet if req.match_info["what"] == "quote" else documents.report_sheet, b)
    return web.Response(body=data, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@routes.get("/api/parties")
async def parties(req):
    return reply({"parties": await work(req.app["db"].all, "SELECT id,name,address,email FROM parties ORDER BY name")})


@routes.post("/api/parties")
async def party_save(req):
    b, db = await body(req), req.app["db"]
    text = str(b.get("address", "")).strip()
    if not text:
        raise Invalid("Enter the name and address.")
    name = text.split("\n")[0].strip()
    email = mail.addresses(b.get("email"))

    def go():
        with db.tx():
            if b.get("id"):
                clash = db.one("SELECT id FROM parties WHERE name=? AND id<>?", name, b["id"])
                if clash:
                    raise Invalid("“%s” is already in the address book." % name)
                db.con.execute("UPDATE parties SET name=?,address=?,email=? WHERE id=?", (name, text, email, b["id"]))
            else:
                db.con.execute("INSERT INTO parties(name,address,updated_at,email) VALUES(?,?,datetime(),?) "
                               "ON CONFLICT(name) DO UPDATE SET address=excluded.address,email=excluded.email", (name, text, email))
    await work(go)
    changed(req, None, "party")
    return reply()


@routes.delete(r"/api/parties/{id:\d+}")
async def party_delete(req):
    db = req.app["db"]

    def go():
        with db.tx():
            db.con.execute("DELETE FROM parties WHERE id=?", (int(req.match_info["id"]),))
    await work(go)
    changed(req, None, "party")
    return reply()


@routes.get("/api/usd")
async def usd(req):
    """Only when someone presses the button. Everything else works without internet."""
    try:
        async with ClientSession(timeout=ClientTimeout(total=8), trust_env=True) as s:
            async with s.get("https://open.er-api.com/v6/latest/USD") as r:
                return reply({"rate": round(float((await r.json())["rates"]["INR"]), 2)})
    except Exception:
        raise Invalid("The live rate could not be fetched. The main PC may not have internet; type the rate in.")


# ---- HS codes ------------------------------------------------------------------------------------------------------

@routes.get("/api/hs/search")
async def hs_search(req):
    q = req.query.get("q", "").strip()[:300]
    t = await work(hscodes.tariff)
    return reply({"rows": await work(t.search, q) if len(q) > 1 else [], "total": len(t.lines)})


@routes.post("/api/hs/check")
async def hs_check(req):
    """Which of these 8-digit codes are not in the present tariff."""
    t = await work(hscodes.tariff)
    codes = re.findall(r"(?<!\d)\d{8}(?!\d)", str((await body(req)).get("text") or "")[:20000])
    return reply({"unknown": [c for c in dict.fromkeys(codes) if c not in t.text]})


@routes.post("/api/hs/find")
async def hs_find(req):
    b, db = await body(req), req.app["db"]
    product, details = (re.sub(r"\s+", " ", str(b.get(k) or "")).strip() for k in ("product", "details"))
    if len(product) < 3:
        raise Invalid("Describe the product first.")
    if len(product) + len(details) > 2000:
        raise Invalid("The description is too long. Keep to what the goods are, what they are made of and what they are for.")
    t, key, seen = await work(hscodes.tariff), (await work(db.settings)).get("hs_key"), req.app["hs_seen"]
    out = {"choices": [], "ask": [], "online": False, "note": "", "before": await work(hscodes.used_before, db, product)}
    if not key:
        out["note"] = "The online service is not set up, so these come from a word search only. An administrator can enter a Gemini key under Administration, Settings."
    elif (product.lower(), details.lower()) in seen:
        out.update(seen[product.lower(), details.lower()], online=True)
    else:
        try:
            got = await hscodes.find(key, product, details)
            out.update(got, online=True)
            if not got["light"]:  # the same question again costs nothing
                seen[product.lower(), details.lower()] = got
                if len(seen) > 500:
                    del seen[next(iter(seen))]
        except Invalid as e:
            out["note"] = "%s These come from a word search only." % e
    if not out["online"]:
        out["words"] = (await work(t.search, product + " " + details))[:12]
    return reply(out)


# ---- administration ------------------------------------------------------------------------------------------------

def shown(settings):
    """The key goes in and never comes out again, not even to an administrator's screen."""
    return {**{k: v for k, v in settings.items() if k != "hs_key"}, "hs_key_set": bool(settings.get("hs_key"))}


@routes.get("/api/admin")
async def admin_home(req):
    db = req.app["db"]
    if req["user"]["role"] != "Admin":
        return reply({"error": "Only an administrator can do this."}, 403)
    return reply({"users": await work(db.users), "settings": shown(await work(db.settings)), "backups": await work(backup.listing, db),
                  "data_dir": db.dir, "local": is_local(req), "backup_problem": req.app["backup_problem"]})


@routes.post("/api/admin/users")
async def admin_user(req):
    b, db = await body(req), req.app["db"]
    role = "Admin" if b.get("role") == "Admin" else "Staff"
    if b.get("id"):
        await work(db.update_user, b["id"], b.get("name", ""), role, b.get("password") or None)
    else:
        await work(lambda: db.add_user(b.get("username", ""), b.get("name", ""), role, b.get("password", ""), must_change=True))
    changed(req, None, "settings")
    return reply({"users": await work(db.users)})


@routes.delete(r"/api/admin/users/{id:\d+}")
async def admin_user_delete(req):
    uid, db = int(req.match_info["id"]), req.app["db"]
    if uid == req["user"]["id"]:
        raise Invalid("You cannot remove your own account while signed in to it.")
    await work(db.delete_user, uid)
    changed(req, None, "settings")
    return reply({"users": await work(db.users)})


@routes.post("/api/admin/settings")
async def admin_settings(req):
    b, db, out = await body(req), req.app["db"], {}
    if "company" in b:
        out["company"] = str(b["company"]).strip() or DEFAULT_SETTINGS["company"]
    if "gstin" in b:
        out["gstin"] = re.sub(r"\s", "", str(b["gstin"])).upper()
        if out["gstin"] and not re.fullmatch(r"\d\d[A-Z]{5}\d{4}[A-Z][A-Z\d]Z[A-Z\d]", out["gstin"]):
            raise Invalid("That GST number is not complete. It has 15 letters and digits.")
    if "mail_sign" in b:
        out["mail_sign"] = str(b["mail_sign"]).replace("\r\n", "\n").strip()[:1000]
    if "tds_percent" in b:
        out["tds_percent"] = min(max(number(b["tds_percent"]), 0), 100)
    if "backup_folder" in b:
        folder = str(b["backup_folder"]).strip()
        if folder and not os.path.isdir(folder):
            raise Invalid("The main PC cannot open %s. Use a USB drive or a folder directly on a drive, not one inside Desktop or Documents." % folder)
        out["backup_folder"] = folder
    if "steps" in b:
        out["steps"] = {t: wf.clean_steps(b["steps"].get(t) or wf.DEFAULT_STEPS[t]) for t in wf.TYPES}
    if "papers" in b:
        out["papers"] = {t: list(dict.fromkeys(" ".join(str(n).split())[:120] for n in b["papers"].get(t) or [] if str(n).strip())) for t in wf.TYPES}
    if "hs_key" in b:
        out["hs_key"] = str(b["hs_key"] or "").strip()
        if out["hs_key"]:
            if not re.fullmatch(r"[\x21-\x7e]{20,300}", out["hs_key"]):
                raise Invalid("That does not look like a Gemini key. Copy it again from Google AI Studio.")
            await hscodes.try_key(out["hs_key"])
    await work(db.save_settings, out)
    changed(req, None, "settings")
    return reply(shown(await work(db.settings)))


@routes.get("/api/admin/logs")
async def admin_logs(req):
    before = int(req.query.get("before", 2 ** 60))
    return reply({"logs": await work(req.app["db"].all, """SELECT l.id,l.user,l.message,l.at,l.job_id,j.job_no FROM logs l
        LEFT JOIN jobs j ON j.id=l.job_id WHERE l.id<? ORDER BY l.id DESC LIMIT 200""", before)})


@routes.post("/api/admin/backup")
async def admin_backup(req):
    _, req.app["backup_problem"] = await work(backup.run, req.app["db"])
    if req.app["backup_problem"]:
        raise Invalid("Backed up on this PC, but: " + req.app["backup_problem"])
    return reply({"backups": await work(backup.listing, req.app["db"])})


@routes.post("/api/admin/restore")
async def admin_restore(req):
    await work(backup.restore, req.app["db"], str((await body(req)).get("name", "")))
    changed(req, None, "reload")
    return reply()


@routes.post("/api/admin/import-old")
async def admin_import(req):
    if not is_local(req):
        raise Invalid("Do this on the main PC, because the old folder is read from its own disk.")
    folder = str((await body(req)).get("folder", "")).strip().strip('"')
    await work(backup.run, req.app["db"], "before_import")
    done = await work(legacy.import_folder, req.app["db"], folder, req["user"]["name"])
    changed(req)
    return reply(done)


@routes.route("*", "/api/{rest:.*}")
async def no_api(req):
    return reply({"error": "Unknown request."}, 404)


# ---- pages ---------------------------------------------------------------------------------------------------------

@routes.get("/{path:.*}")
async def page(req):
    rel = req.match_info["path"] or "index.html"
    path = os.path.realpath(os.path.join(WEB, rel))
    if not path.startswith(os.path.realpath(WEB) + os.sep) or not os.path.isfile(path):
        raise web.HTTPNotFound()
    ext = os.path.splitext(path)[1]
    # no-cache = ask each time, answered by a tiny "not modified": updates reach every PC at once
    return web.FileResponse(path, headers={"Content-Type": MIME.get(ext, "application/octet-stream") + ("; charset=utf-8" if ext in (".js", ".css", ".html") else ""),
                                           "Cache-Control": "no-cache"})


# ---- running -------------------------------------------------------------------------------------------------------

def addresses():
    found = []
    try:
        found = [i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except OSError:
        pass
    return [a for a in dict.fromkeys(found) if not a.startswith(("127.", "169.254."))]


class Discovery(asyncio.DatagramProtocol):
    """Answers workstations that ask the network where the main PC is."""
    def __init__(self, port):
        self.port = port

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        if data.strip() == b"LEADKING?":
            self.transport.sendto(("LEADKING|%d|%s" % (self.port, socket.gethostname())).encode(), addr)


async def nightly(app):
    while True:
        try:
            if await work(backup.due, app["db"]):
                _, app["backup_problem"] = await work(backup.run, app["db"])
            await work(app["db"].drop_stray_uploads)
        except Exception:
            log.exception("backup")
            app["backup_problem"] = "The automatic backup failed. See the log file on the main PC."
        await asyncio.sleep(1800)


def make_app(data_dir, port=PORT):
    app = web.Application(middlewares=[guard], client_max_size=64 * 2 ** 20)
    app["db"], app["hub"], app["port"], app["tries"], app["backup_problem"] = DB(data_dir), Hub(), port, {}, None
    app["stopping"], app["hs_seen"], app["mail"] = asyncio.Event(), {}, {}
    app.on_response_prepare.append(add_headers)
    app.add_routes(routes)

    async def background(app):
        tasks = [asyncio.create_task(nightly(app))]
        yield
        for t in tasks:
            t.cancel()

    async def stopping(app):
        app["stopping"].set()
        app["hub"].send(t="bye")
    app.cleanup_ctx.append(background)
    app.on_shutdown.append(stopping)
    return app


async def serve(data_dir, port=PORT, discovery=DISCOVERY_PORT, host="0.0.0.0", pid_file=None):
    app = make_app(data_dir, port)
    runner = web.AppRunner(app, access_log=None, shutdown_timeout=3)
    await runner.setup()
    await web.TCPSite(runner, host, port, reuse_address=False).start()
    if pid_file:  # only once the port is ours, so a second copy cannot hide the first
        with open(pid_file, "w") as f:
            f.write(str(os.getpid()))
    if discovery:
        try:
            await asyncio.get_running_loop().create_datagram_endpoint(lambda: Discovery(port), local_addr=(host, discovery))
        except OSError as e:
            log.warning("discovery is off: %s", e)
    log.info("Leadking Suite %s on port %s, data in %s", VERSION, port, app["db"].dir)
    try:
        await asyncio.Event().wait()
    finally:
        await runner.cleanup()
