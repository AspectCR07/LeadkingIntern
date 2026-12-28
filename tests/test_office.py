"""Deadlines, papers, who handles what, bills and payments, the monthly report, and handing messages to Outlook."""
import datetime
import io
import os
import sqlite3
import unittest
import xml.etree.ElementTree as ET

import openpyxl

from test_server import H, Base
from lk import mail
from lk.db import DB

TODAY = datetime.date.today()


class Office(Base):
    async def part(self, jid, what, data, status=200, pc=None):
        return await self.ok(pc or self.desk, "post", "/api/jobs/%d/%s" % (jid, what), data, status)

    async def test_deadlines(self):
        j = await self.job("D1", deadlines=[{"name": "SI cut-off", "due": "2027-01-06T17:00"}, {"name": "", "due": "2027-01-01"}, {"name": "No date", "due": ""}])
        self.assertEqual([d["name"] for d in j["deadlines"]], ["SI cut-off"])
        ticked = await self.part(j["id"], "deadline", {"name": "SI cut-off", "done": True})
        self.assertEqual((ticked["deadlines"][0]["done"], ticked["rev"]), ("Desk 1", j["rev"]))
        # a form opened before the tick must not undo it, and a new date starts afresh
        k = await self.ok(self.admin, "put", "/api/jobs/%d" % j["id"], {"rev": j["rev"], "info": {"deadlines": [{"name": "SI cut-off", "due": "2027-01-06T17:00", "done": ""}, {"name": "Gate closing", "due": "2027-01-07"}]}})
        self.assertEqual([d["done"] for d in k["deadlines"]], ["Desk 1", ""])
        o = await self.ok(self.desk, "get", "/api/overview")
        self.assertEqual([d["name"] for d in o["active"][0]["deadlines"]], ["Gate closing"])
        await self.part(j["id"], "deadline", {"name": "Gone", "done": True}, 400)

    async def test_papers_and_people(self):
        await self.ok(self.admin, "post", "/api/admin/settings", {"papers": {"sea_export": ["Invoice", " Invoice ", "Packing  list", ""], "air_import": ["X"]}})
        j = await self.job("P1")
        self.assertEqual([p["name"] for p in j["papers"]], ["Invoice", "Packing list"])
        await self.part(j["id"], "paper", {"name": "invoice", "state": "received"})
        j = await self.part(j["id"], "paper", {"name": "Certificate of origin", "state": ""})
        self.assertEqual([(p["name"], p["state"], p["by"]) for p in j["papers"]], [("Invoice", "received", "Desk 1"), ("Packing list", "", ""), ("Certificate of origin", "", "")])
        await self.part(j["id"], "paper", {"name": "x", "state": "odd"}, 400)
        self.assertEqual((await self.ok(self.desk, "get", "/api/jobs"))["jobs"][0]["missing"], ["Packing list", "Certificate of origin"])
        staff = {u["name"]: u["id"] for u in (await self.ok(self.desk, "get", "/api/boot"))["staff"]}
        await self.job("P2")
        await self.part(j["id"], "assign", {"user": staff["Desk 1"]})
        mine = lambda who: self.ok(self.desk, "get", "/api/jobs?status=Active&assigned=%s" % who)
        self.assertEqual([x["job_no"] for x in (await mine(staff["Desk 1"]))["jobs"]], ["P1"])
        self.assertEqual([x["job_no"] for x in (await mine(""))["jobs"]], ["P2"])
        await self.ok(self.admin, "delete", "/api/admin/users/%d" % staff["Desk 1"])
        r = await self.ok(self.admin, "get", "/api/jobs?assigned=")
        self.assertEqual(r["total"], 2)  # someone who left leaves their shipments to nobody, not in limbo

    async def test_payments_and_month(self):
        old = (TODAY - datetime.timedelta(days=95)).isoformat()
        j = await self.job("B1", shipper="=ACME Exports\nStreet", containers=[{"container_no": "A", "size": "20'GP"}, {"container_no": "B", "size": "40'HC"}], closing_bill_no="COPIED", closing_bill_amount="9")
        jid = j["id"]
        self.assertEqual(j["closing_bill_no"], "")
        await self.part(jid, "payment", {"date": old, "amount": 5}, 400)  # no bill yet
        bill = {"bill_no": "L/7", "bill_date": old, "bill_amount": "1,180", "sgst": 90, "cgst": 90}
        await self.part(jid, "bill", {**bill, "bill_date": "x"}, 400)
        await self.part(jid, "bill", {**bill, "bill_amount": 0}, 400)
        await self.part(jid, "bill", bill)
        b = (await self.ok(self.desk, "get", "/api/owed"))["bills"][0]
        self.assertEqual((b["customer"], b["left"], b["days"], b["gst"]), ("=ACME Exports", 1180, 95, 180))
        j = await self.part(jid, "payment", {"date": TODAY.isoformat(), "amount": 500, "tds": 20, "note": "NEFT"})
        await self.part(jid, "payment", {"date": TODAY.isoformat(), "amount": 700}, 400)  # more than is left
        await self.part(jid, "payment", {"date": TODAY.isoformat(), "amount": -5}, 400)
        self.assertEqual((await self.ok(self.desk, "get", "/api/owed"))["bills"][0]["left"], 660)
        for month, billed, got in ((old[:7], 1180, 0), (TODAY.isoformat()[:7], 0, 500)):
            m = await self.ok(self.desk, "get", "/api/month?month=" + month)
            self.assertEqual((m["depts"]["sea_export"]["billed"], sum(c["received"] for c in m["customers"])), (billed, got))
        self.assertEqual([(d["shipments"], d["c20"], d["c40"]) for d in [m["depts"]["sea_export"]]], [(1, 1, 1)])
        r = await self.desk.get("/api/month?excel=1&month=" + TODAY.isoformat()[:7], headers=H)
        wb = openpyxl.load_workbook(io.BytesIO(await r.read()))
        self.assertEqual(wb.sheetnames, ["Summary", "Shipments", "Bills", "Payments"])
        cell = wb["Shipments"]["D2"]
        self.assertEqual((cell.value, cell.data_type), ("=ACME Exports", "s"))  # a name is never run as a formula
        self.assertEqual([c.value for c in wb["Payments"][2]][4:], [500, 20, "NEFT"])
        await self.ok(self.desk, "get", "/api/month?month=2027-13", status=400)
        await self.part(jid, "payment", {"date": TODAY.isoformat(), "amount": 660})
        self.assertEqual((await self.ok(self.desk, "get", "/api/owed"))["bills"], [])
        await self.part(jid, "payment-remove", {"id": j["payments"][0]["id"]})
        await self.part(jid, "payment-remove", {"id": j["payments"][0]["id"]}, 400)
        self.assertEqual((await self.ok(self.desk, "get", "/api/owed"))["bills"][0]["left"], 520)

    async def test_close_with_bill(self):
        j = await self.job("C1")
        last = j["steps"][-1]["id"]
        await self.part(j["id"], "steps/%d" % last, {"status": "Completed"}, 400)
        await self.part(j["id"], "steps/%d" % last, {"status": "Completed", "closing": {"bill_no": "9", "bill_amount": 100, "bill_date": TODAY.isoformat(), "bill_to": "Payer Ltd"}})
        self.assertEqual((await self.ok(self.desk, "get", "/api/owed"))["bills"][0]["customer"], "Payer Ltd")
        k = await self.part(j["id"], "steps/%d" % last, {"status": "Pending"})
        self.assertEqual((k["status"], k["closing_bill_no"]), ("Active", "9"))
        old = await self.job("C2")
        await self.part(old["id"], "steps/%d" % old["steps"][-1]["id"], {"status": "Completed", "closing": {"bill_no": "1", "bill_amount": 5}})
        self.assertEqual((await self.ok(self.desk, "get", "/api/owed"))["undated"], 1)

    async def test_quote_to_shipment(self):
        q = await self.ok(self.desk, "post", "/api/records", {"kind": "quote", "title": "Acme", "data": {"kind": "export"}})
        j = await self.job("Q1")
        await self.ok(self.desk, "post", "/api/records/%d/link" % q["id"], {"job_id": j["id"]})
        await self.ok(self.desk, "put", "/api/records/%d" % q["id"], {"rev": q["rev"], "title": "Acme 2", "data": {}})  # saving the quotation keeps the link
        self.assertEqual((await self.ok(self.desk, "get", "/api/records?kind=quote"))["records"][0]["job_no"], "Q1")
        await self.ok(self.desk, "post", "/api/records/%d/link" % q["id"], {"job_id": 999}, 404)

    async def test_mail(self):
        j = await self.job("M1")
        fid = self.app["db"].add_file(b"hello", "BL & invoice.pdf", "other", "x", j["id"])
        other = self.app["db"].add_file(b"secret", "other.pdf", "other", "x", (await self.job("M2"))["id"])
        msg = {"to": "a@b.com, c@d.co.in", "subject": "Hi\r\nBcc: x@y.z", "text": "Dear <Sir>\n₹5 \x0b", "files": [fid], "job_id": j["id"], "remember": "Acme"}
        t = (await self.ok(self.desk, "post", "/api/mail", msg))["token"]
        stranger = self.pc()  # the desktop app has no sign-in, only the token
        r = await stranger.get("/api/mail/" + t)
        m = ET.fromstring(await r.text())
        self.assertEqual((m.findtext("to"), m.findtext("subject"), m.findtext("text"), m.find("file").get("name")), ("a@b.com; c@d.co.in", "Hi Bcc: x@y.z", "Dear <Sir>\n₹5 ", "BL & invoice.pdf"))
        self.assertEqual(await (await stranger.get("/api/mail/%s/0" % t)).read(), b"hello")
        for path in ("/api/mail/" + t, "/api/mail/%s/1" % t, "/api/mail/nope", "/api/mail/nope/0"):
            self.assertEqual((await stranger.get(path)).status, 404, path)
        await self.ok(stranger, "post", "/api/mail", msg, 401)
        await self.ok(self.desk, "post", "/api/mail", {**msg, "files": [other]}, 400)
        await self.ok(self.desk, "post", "/api/mail", {**msg, "to": "not an address"}, 400)
        self.assertEqual([(p["name"], p["email"]) for p in (await self.ok(self.desk, "get", "/api/parties"))["parties"]], [("Acme", "a@b.com; c@d.co.in")])
        await self.job("M3", shipper="ACME\n1 Street")  # the address arrives later and the email stays
        self.assertEqual([(p["address"], p["email"]) for p in (await self.ok(self.desk, "get", "/api/parties"))["parties"]], [("ACME\n1 Street", "a@b.com; c@d.co.in")])
        for box in (self.app["mail"],):
            for x in box.values():
                x["until"] = 0
            self.assertIsNone(mail.take(box, t))
        await stranger.close()


class Upgrade(unittest.TestCase):
    def test_older_database(self):
        import tempfile
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            db = DB(d)
            db.add_user("a", "A", "Admin", "secret")
            jid = db.create_job({"job_no": "OLD", "type": "sea_import"}, "A")["id"]
            db.con.execute("UPDATE jobs SET data=json_remove(data,'$.papers')")
            db.con.execute("ALTER TABLE parties DROP COLUMN email")
            db.con.execute("PRAGMA user_version=1")
            db.con.close()
            db = DB(d)
            self.assertEqual(db.all("SELECT email FROM parties"), [])
            self.assertEqual(len(db.job(jid)["papers"]), 5)
            self.assertEqual(db.set_paper(jid, "Packing list", "received", "A")["papers"][1]["state"], "received")
            db.con.close()
            self.assertEqual(sqlite3.connect(os.path.join(d, "leadking.db")).execute("PRAGMA user_version").fetchone()[0], 2)


if __name__ == "__main__":
    unittest.main()
