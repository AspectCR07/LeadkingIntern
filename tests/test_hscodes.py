"""The HS code finder: the tariff list, the online part against a pretend Google, and what happens when it fails."""
import json
import unittest

from aiohttp import web
from aiohttp.test_utils import TestServer

from test_server import Base
from lk import hscodes

KEY = "test-key-not-real-0123456789"


class List(unittest.TestCase):
    def test_the_list(self):
        t = hscodes.tariff()
        self.assertGreater(len(t.lines), 12500)
        for c in "85171300 63026090 61091000 94049000 70181010 09103030 85414300 85076000".split():
            self.assertIn(c, t.text)
        for c in t.lines:
            self.assertRegex(c, r"^\d{8}$")
            self.assertTrue(t.text.get(c[:4]) and t.text.get(c[:6]) and t.text.get(c[:2]), c)
        for c in ("10063020", "10063090", "63079090"):  # replaced by finer lines
            self.assertNotIn(c, t.text)
        self.assertEqual(t.text["10063092"], "Not parboiled: Basmati Rice")
        self.assertTrue(t.row("94049000")["unsettled"])
        self.assertFalse(t.row("85171300")["unsettled"])

    def test_search(self):
        t = hscodes.tariff()
        self.assertEqual(t.search("smartphones")[0]["code"], "85171300")
        self.assertTrue(all(r["code"].startswith("6302") for r in t.search("63.02")))
        self.assertEqual([r["code"] for r in t.search("6109 10 00")], ["61091000"])
        self.assertEqual((t.search("zzzz"), t.search("the of")), ([], []))
        some = t.shortlist(["6302", "9999"], "cotton towel")
        self.assertIn("63026090", some)
        self.assertLessEqual(len(t.shortlist(list(t.by_heading)[:300], "cotton")), hscodes.MAX_LINES)
        self.assertIn("63026090", t.outline(some))


class Finder(Base):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.calls, self.fail, self.keys = [], {}, set()
        self.first = {"product": "Towels", "headings": ["6302", "nonsense"], "words": ["towel"]}
        self.second = {"choices": [{"code": "6302 60 90", "sure": "high", "reason": "Terry towels."}, {"code": "63029999", "sure": "high", "reason": "made up"},
                                   {"code": "63026090", "sure": "low", "reason": "twice"}, {"code": "63026010", "sure": "odd", "reason": ""}], "ask": ["Handloom?"]}

        async def google(req):
            model, b = req.match_info["m"].split(":")[0], await req.json()
            self.calls.append((model, b))
            self.keys.add(req.headers.get("x-goog-api-key"))
            self.assertNotIn("key", req.query)
            if model in self.fail:
                status, message, more = self.fail[model]
                return web.json_response({"error": {"message": message, "details": more}}, status=status)
            step = self.second if "choices" in b["generationConfig"]["responseJsonSchema"]["properties"] else self.first
            return web.json_response({"candidates": [{"content": {"parts": [{"text": "thinking", "thought": True}, {"text": json.dumps(step)}]}}]})
        app = web.Application()
        app.router.add_post("/{m}", google)
        self.google = TestServer(app)
        await self.google.start_server()
        self.old, hscodes.API = hscodes.API, str(self.google.make_url("/")) + "%s:generateContent"

    async def asyncTearDown(self):
        hscodes.API = self.old
        await self.google.close()
        await super().asyncTearDown()

    async def switch_on(self):
        return await self.ok(self.admin, "post", "/api/admin/settings", {"hs_key": KEY})

    async def find(self, product="Cotton terry towels", **more):
        return await self.ok(self.desk, "post", "/api/hs/find", {"product": product, **more})

    async def test_only_real_codes(self):
        await self.switch_on()
        self.calls.clear()
        r = await self.find(details="powerloom")
        self.assertEqual([(c["code"], c["sure"]) for c in r["choices"]], [("63026090", "high"), ("63026010", "low")])
        self.assertEqual((r["online"], r["light"], r["ask"], r["note"]), (True, False, ["Handloom?"], ""))
        self.assertEqual([m for m, _ in self.calls], [hscodes.LIGHT[0], hscodes.STRONG[0]])
        self.assertEqual(self.keys, {KEY})
        self.assertIn("63026090", self.calls[1][1]["contents"][0]["parts"][0]["text"])
        await self.find("cotton  TERRY towels", details="powerloom")  # the same question is not asked twice
        self.assertEqual(len(self.calls), 2)
        self.second = {"choices": [{"code": "12345678", "sure": "high", "reason": "x"}], "ask": []}
        r = await self.find("Something else")
        self.assertEqual((r["online"], r["choices"]), (False, []))

    async def test_key_never_comes_back(self):
        r = await self.switch_on()
        self.assertTrue(r["hs_key_set"])
        for pc in (self.admin, self.desk):
            for path in ("/api/boot", "/api/admin", "/api/overview", "/api/admin/logs"):
                self.assertNotIn(KEY, await (await pc.get(path)).text())
        self.assertNotIn(KEY, json.dumps(r))
        await self.ok(self.desk, "post", "/api/admin/settings", {"hs_key": ""}, status=403)
        r = await self.ok(self.admin, "post", "/api/admin/settings", {"company": "X"})
        self.assertTrue(r["hs_key_set"])  # saving something else keeps it
        self.fail[hscodes.LIGHT[0]] = (400, "API key not valid.", [])
        e = await self.ok(self.admin, "post", "/api/admin/settings", {"hs_key": "another-wrong-key-123456"}, status=400)
        self.assertIn("did not accept", e["error"])
        await self.ok(self.admin, "post", "/api/admin/settings", {"hs_key": "short"}, status=400)
        self.assertFalse((await self.ok(self.admin, "post", "/api/admin/settings", {"hs_key": ""}))["hs_key_set"])

    async def test_busy_models(self):
        await self.switch_on()
        day = [{"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}]
        self.fail = {hscodes.LIGHT[0]: (503, "high demand", []), hscodes.STRONG[0]: (429, "quota", day), hscodes.STRONG[1]: (404, "gone", [])}
        r = await self.find()
        self.assertEqual((r["choices"][0]["code"], r["light"]), ("63026090", False))
        self.fail.update({m: (429, "quota", day) for m in hscodes.STRONG})
        self.assertTrue((await self.find("Other cotton towels"))["light"])
        self.fail.update({m: (429, "quota", day) for m in hscodes.LIGHT})
        r = await self.find("Third cotton towels")
        self.assertFalse(r["online"])
        self.assertIn("for today", r["note"])
        self.assertTrue(r["words"])

    async def test_without_key_or_internet(self):
        r = await self.find()
        self.assertEqual((r["online"], self.calls), (False, []))
        self.assertIn("Administration", r["note"])
        self.assertTrue(r["words"])
        await self.switch_on()
        await self.google.close()
        r = await self.find()
        self.assertIn("could not reach", r["note"])
        self.assertTrue(r["words"])
        await self.ok(self.admin, "post", "/api/admin/settings", {"hs_key": KEY}, status=400)

    async def test_used_before_and_check(self):
        await self.job("J7", cargo_items=[{"description": "Cotton terry towels dyed", "hs_code": "63026090"}, {"description": "Old cotton terry towels", "hs_code": "99999999"}])
        r = await self.find()
        self.assertEqual([(b["code"], b["job_no"], b["current"]) for b in r["before"]], [("63026090", "J7", True), ("99999999", "J7", False)])
        self.assertEqual((await self.ok(self.desk, "post", "/api/hs/check", {"text": "63026090, 99999999 / 12"}))["unknown"], ["99999999"])
        self.assertEqual(len((await self.ok(self.desk, "get", "/api/hs/search?q=smartphone"))["rows"]) > 0, True)
        await self.ok(self.desk, "post", "/api/hs/find", {"product": " "}, status=400)
        await self.ok(self.desk, "post", "/api/hs/find", {"product": "x" * 2001}, status=400)
        pc = self.pc()
        await self.ok(pc, "get", "/api/hs/search?q=towel", status=401)
        await self.ok(pc, "post", "/api/hs/find", {"product": "towel"}, status=401)
        await pc.close()


if __name__ == "__main__":
    unittest.main()
