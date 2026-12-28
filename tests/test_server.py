"""The running server as the office PCs see it: several signed-in people, live updates, clashes, backup, migration."""
import asyncio
import hashlib
import json
import os
import sys
import tempfile
import unittest
import warnings

warnings.simplefilter("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "server"))
from aiohttp import CookieJar, FormData  # noqa: E402
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402
from lk import server  # noqa: E402

H = {"X-LK": "1"}


class Base(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.app = server.make_app(self.tmp.name)
        self.srv = TestServer(self.app)
        await self.srv.start_server()
        self.admin, self.desk = self.pc(), self.pc()
        r = await self.admin.post("/api/setup", headers=H, json={"username": "boss", "name": "Boss", "password": "secret1", "staff": [
            {"username": "desk1", "name": "Desk 1", "password": "desk1"}]})
        self.assertEqual(r.status, 200, await r.text())
        await self.ok(self.desk, "post", "/api/login", {"username": "DESK1", "password": "desk1"})
        await self.ok(self.desk, "post", "/api/password", {"old": "desk1", "new": "better1"})

    def pc(self):
        return TestClient(self.srv, cookie_jar=CookieJar(unsafe=True))

    async def asyncTearDown(self):
        await self.admin.close()
        await self.desk.close()
        self.app["db"].con.close()
        self.tmp.cleanup()

    async def ok(self, pc, method, path, data=None, status=200):
        r = await getattr(pc, method)(path, headers=H, **({"json": data} if data is not None else {}))
        text = await r.text()
        self.assertEqual(r.status, status, path + " " + text[:300])
        return json.loads(text)

    async def job(self, no="J1", **info):
        return await self.ok(self.admin, "post", "/api/jobs", {"info": {"job_no": no, "type": "sea_export", **info}})


class Access(Base):
    async def test_doors(self):
        stranger = self.pc()
        for path in ("/api/overview", "/api/jobs", "/api/admin", "/api/files/1", "/api/events"):
            await self.ok(stranger, "get", path, status=401)
        await self.ok(self.desk, "get", "/api/admin", status=403)
        await self.ok(self.desk, "post", "/api/admin/settings", {"company": "x"}, status=403)
        self.assertEqual((await self.admin.post("/api/jobs", json={})).status, 403)  # no app header
        self.assertEqual((await self.admin.post("/api/jobs", json={}, headers={**H, "Origin": "http://evil.test"})).status, 403)
        await self.ok(stranger, "post", "/api/setup", {"username": "x", "name": "x", "password": "xxxxx"}, status=400)
        for path in ("/..%2fserver/main.py", "/../server/main.py", "/%2e%2e/server/main.py", "/js/../../server/main.py"):
            self.assertNotEqual((await stranger.get(path)).status, 200)
        for i in range(8):
            await self.ok(stranger, "post", "/api/login", {"username": "boss", "password": "no"}, status=400)
        await self.ok(stranger, "post", "/api/login", {"username": "boss", "password": "secret1"}, status=429)
        await stranger.close()

    async def test_forced_password(self):
        await self.ok(self.admin, "post", "/api/admin/users", {"username": "desk2", "name": "Two", "password": "desk2"})
        pc = self.pc()
        await self.ok(pc, "post", "/api/login", {"username": "desk2", "password": "desk2"})
        await self.ok(pc, "get", "/api/jobs", status=403)
        await self.ok(pc, "post", "/api/password", {"old": "desk2", "new": "desk2"}, status=400)
        await self.ok(pc, "post", "/api/password", {"old": "desk2", "new": "four"})
        await self.ok(pc, "get", "/api/jobs")
        await pc.close()


class Sync(Base):
    async def test_two_pcs(self):
        ev = await self.desk.get("/api/events")

        async def until(kind):
            while True:
                line = (await asyncio.wait_for(ev.content.readline(), 5)).decode()
                if line.startswith("data:"):
                    e = json.loads(line[5:])
                    if e["t"] == kind:
                        return e
        cid = (await until("hello"))["cid"]
        j = await self.job(shipper="ACME\nStreet", eta="2026-01-01")
        e = await until("job")
        self.assertEqual((e["id"], e["by"]), (j["id"], "Boss"))
        await self.ok(self.desk, "post", "/api/presence", {"cid": cid, "job": j["id"]})
        while not any(j["id"] in p["editing"] for p in (await until("people"))["people"]):
            pass
        url = "/api/jobs/%d" % j["id"]
        a = await self.ok(self.admin, "put", url, {"rev": j["rev"], "info": {"eta": "2026-02-02"}})
        clash = await self.ok(self.desk, "put", url, {"rev": j["rev"], "info": {"etd": "2026-03-03"}}, status=409)
        self.assertEqual(clash["conflict"]["eta"], "2026-02-02")
        b = await self.ok(self.desk, "put", url, {"rev": a["rev"], "info": {"etd": "2026-03-03"}})
        self.assertEqual((b["eta"], b["etd"], b["shipper"]), ("2026-02-02", "2026-03-03", "ACME\nStreet"))
        ev.close()

    async def test_racing_saves(self):
        j = await self.job()
        url = "/api/jobs/%d" % j["id"]
        res = await asyncio.gather(*[(self.admin if i % 2 else self.desk).put(url, headers=H, json={"rev": 1, "info": {"remarks": str(i)}}) for i in range(12)])
        self.assertEqual(sorted(r.status for r in res), [200] + [409] * 11)
        res = await asyncio.gather(*[self.admin.post("/api/jobs", headers=H, json={"info": {"job_no": "same", "type": "sea_export"}}) for _ in range(6)])
        self.assertEqual(sorted(r.status for r in res), [200] + [400] * 5)
        refs = await asyncio.gather(*[self.ok(self.desk, "post", "/api/records", {"kind": "quote", "title": "Q", "data": {"kind": "export"}}) for _ in range(8)])
        self.assertEqual(len({r["ref"] for r in refs}), 8)


class Shipments(Base):
    async def test_life_of_a_job(self):
        j = await self.job("2606SX124", shipper="ACME LTD\nROAD", billing_charges=[{"description": "O/F USD 20", "amount": 1000}, {"description": "BL", "amount": 100}])
        self.assertEqual([c["gst"] for c in j["billing_charges"]], [5, 18])
        self.assertEqual((j["steps"][0]["status"], len(j["steps"])), ("Completed", 19))
        url = "/api/jobs/%d" % j["id"]
        j = await self.ok(self.desk, "post", url + "/generate", {"kinds": ["bl", "billing", "invoice", "packing"]})
        self.assertEqual({f["kind"] for f in j["files"]}, {"bl", "billing", "invoice", "packing"})
        self.assertEqual(next(s for s in j["steps"] if s["name"].startswith("BL Inst"))["status"], "Completed")
        j = await self.ok(self.desk, "post", url + "/generate", {"kinds": ["bl"]})
        self.assertEqual(len(j["files"]), 4)
        r = await self.desk.get("/api/files/%d" % j["files"][0]["id"])
        self.assertEqual((r.status, (await r.read())[:2]), (200, b"PK"))
        self.assertEqual((await self.ok(self.admin, "get", url + "/billing"))["payable"], 1168 - 22)
        last = j["steps"][-1]["id"]
        await self.ok(self.desk, "post", url + "/steps/%d" % last, {"status": "Completed"}, status=400)
        j = await self.ok(self.desk, "post", url + "/steps/%d" % last, {"status": "Completed", "closing": {"bill_no": "B1", "bill_amount": 5}})
        self.assertEqual((j["status"], j["closing_bill_no"]), ("Closed", "B1"))
        j = await self.ok(self.desk, "post", url + "/steps/%d" % last, {"status": "Pending"})
        self.assertEqual((j["status"], j["closing_bill_no"]), ("Active", "B1"))
        await self.ok(self.desk, "post", url + "/archive", {})
        self.assertEqual((await self.ok(self.desk, "get", "/api/jobs"))["total"], 0)
        self.assertEqual((await self.ok(self.desk, "get", "/api/jobs?archived=1&q=acme"))["total"], 1)
        await self.ok(self.desk, "post", url + "/restore", {})
        self.assertEqual((await self.ok(self.desk, "get", "/api/overview"))["counts"]["sea_export"]["active"], 1)

    async def test_parse_then_save_keeps_file(self):
        path = os.path.join(HERE, "..", "samples", "sample-checklist.pdf")
        form = FormData()
        with open(path, "rb") as f:
            form.add_field("file", f.read(), filename=os.path.basename(path))
        r = await (await self.desk.post("/api/parse", data=form, headers=H)).json()
        j = await self.ok(self.desk, "post", "/api/jobs", {"info": r["info"], "files": [r["file"]["id"]]})
        self.assertEqual((j["job_no"], len(j["files"])), ("2701SX042", 1))
        self.assertEqual(next(s for s in j["steps"] if s["name"] == "Prepared Checklist")["status"], "Completed")
        form = FormData()
        form.add_field("file", b"not a pdf", filename="x.pdf")
        self.assertEqual((await self.desk.post("/api/parse", data=form, headers=H)).status, 400)


class Care(Base):
    async def test_backup_and_restore(self):
        await self.job("KEEP")
        name = (await self.ok(self.admin, "post", "/api/admin/backup", {}))["backups"][0]["name"]
        await self.job("LATER")
        await self.ok(self.admin, "post", "/api/admin/restore", {"name": "..\\x.db"}, status=400)
        await self.ok(self.admin, "post", "/api/admin/restore", {"name": name})
        self.assertEqual([j["job_no"] for j in (await self.ok(self.admin, "get", "/api/jobs"))["jobs"]], ["KEEP"])
        await self.job("AFTER")
        self.assertTrue(any("before_restore" in b["name"] for b in (await self.ok(self.admin, "get", "/api/admin"))["backups"]))
        mirror = os.path.join(self.tmp.name, "usb")
        os.mkdir(mirror)
        await self.ok(self.admin, "post", "/api/admin/settings", {"backup_folder": mirror})
        await self.ok(self.admin, "post", "/api/admin/backup", {})
        await self.ok(self.admin, "post", "/api/takeover", {"folder": mirror}, status=400)  # already set up
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as new:
            app = server.make_app(new)
            srv = TestServer(app)
            await srv.start_server()
            pc = TestClient(srv, cookie_jar=CookieJar(unsafe=True))
            for wrong in ("", new, self.tmp.name + "\\nothing"):
                await self.ok(pc, "post", "/api/takeover", {"folder": wrong}, status=400)
            await self.ok(pc, "post", "/api/takeover", {"folder": mirror})
            await self.ok(pc, "post", "/api/login", {"username": "boss", "password": "secret1"})
            self.assertEqual({j["job_no"] for j in (await self.ok(pc, "get", "/api/jobs"))["jobs"]}, {"KEEP", "AFTER"})
            await pc.close()
            app["db"].con.close()

    async def test_old_dashboard(self):
        import bcrypt
        old = os.path.join(self.tmp.name, "old")
        os.makedirs(os.path.join(old, "uploads"))
        with open(os.path.join(old, "uploads", "a.pdf"), "wb") as f:
            f.write(b"%PDF")
        pw = bcrypt.hashpw(hashlib.sha256(b"admin").hexdigest().encode(), bcrypt.gensalt(4)).decode()
        with open(os.path.join(old, "db.json"), "w") as f:
            json.dump({"jobs": [{"id": 7, "job_no": "OLD1", "type": "sea_import", "status": "Completed", "shipper": "S", "created_at": "2026-05-01T00:00:00Z"}],
                       "containers": [{"job_id": 7, "container_no": "MSMU7225160", "net_wt": "12"}], "cargo_items": [], "billing_charges": [],
                       "workflow_steps": [{"id": 1, "job_id": 7, "name": "Job Created", "status": "Completed", "updated_by": "Desk 1"},
                                          {"id": 2, "job_id": 7, "name": "Filling of BL", "status": "N/A"}],
                       "history_logs": [{"job_id": 7, "user": "Desk 1", "message": "hello", "created_at": "2026-05-01T00:00:00Z"}],
                       "documents": [{"job_id": 7, "name": "A", "download_url": "/uploads/a.pdf"}],
                       "users": [{"username": "admin", "name": "Old admin", "role": "Admin", "passwordHash": pw}]}, f)
        for want in ({"jobs": 1, "skipped": 0, "files": 1, "users": 1}, {"jobs": 0, "skipped": 1, "files": 0, "users": 0}):
            self.assertEqual(await self.ok(self.admin, "post", "/api/admin/import-old", {"folder": old}), want)
        j = await self.ok(self.admin, "get", "/api/jobs/1")
        self.assertEqual((j["status"], j["steps"][1]["name"], j["containers"][0]["net_wt"], len(j["files"])), ("Closed", "Filing of BL", 12, 1))
        pc = self.pc()
        await self.ok(pc, "post", "/api/login", {"username": "admin", "password": "admin"})
        u = (await self.ok(pc, "get", "/api/boot"))["user"]
        self.assertEqual((u["must_change"], u["role"]), (1, "Staff"))
        await pc.close()


if __name__ == "__main__":
    unittest.main()
