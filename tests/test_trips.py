"""The office's list of sailings and flights, and the shipments that can be tracked."""
from test_server import Base


class Trips(Base):
    async def add(self, rows, mode="sea", status=200, **more):
        rows = [{"from": "Chennai", "to": "Hamburg", "carrier": "ONE", "vessel": "NEW STAR 104", "etd": "2027-01-10", "eta": "2027-02-05", **r} for r in rows]
        return await self.ok(self.desk, "post", "/api/trips", {"mode": mode, "rows": rows}, status)

    async def find(self, start="", end="", since="2027-01-01", mode="sea"):
        return await self.ok(self.admin, "get", "/api/trips?mode=%s&from=%s&to=%s&since=%s" % (mode, start, end, since))

    async def test_list(self):
        self.assertEqual(await self.add([{}, {"vessel": "BLUE SEA 9W", "etd": "2027-01-03", "eta": "", "cutoff": "2027-01-01T17:00"}]), {"added": 2, "updated": 0})
        got = (await self.find("CHENNAI %2F INDIA", "hamburg"))["trips"]
        self.assertEqual([(t["vessel"], t["cutoff"], t["by"]) for t in got], [("BLUE SEA 9W", "2027-01-01T17:00", "Desk 1"), ("NEW STAR 104", "", "Desk 1")])
        # the same voyage a day later is the same sailing; a flight or a ship without a voyage number is a new one
        self.assertEqual(await self.add([{"from": "CHENNAI", "etd": "2027-01-11"}]), {"added": 0, "updated": 1})
        self.assertEqual(await self.add([{"vessel": "NEW STAR"}, {"vessel": "NEW STAR", "etd": "2027-01-24"}]), {"added": 2, "updated": 0})
        self.assertEqual(await self.add([{"vessel": "LH759"}, {"vessel": "LH759", "etd": "2027-01-11"}], "air"), {"added": 2, "updated": 0})
        self.assertEqual(len((await self.find("Chennai (MAA)", "Hamburg", mode="air"))["trips"]), 2)
        self.assertEqual([t["etd"] for t in (await self.find("Chennai", "Hamburg", "2027-01-11"))["trips"]], ["2027-01-11", "2027-01-24"])
        self.assertEqual((await self.find("Chennai", "Hamburg Bay"))["trips"][0]["to"], "Hamburg")
        self.assertEqual((await self.find("Chennai", "Antwerp"))["trips"], [])
        await self.ok(self.desk, "delete", "/api/records/%d" % got[0]["id"])
        self.assertEqual(len((await self.find())["trips"]), 3)

    async def test_refused(self):
        for bad in ({"to": ""}, {"vessel": "", "carrier": ""}, {"etd": ""}, {"etd": "12/01/2027"}, {"eta": "2027-01-01"}, {"cutoff": "x"}):
            await self.add([{}, bad], status=400)
        await self.add([], status=400)
        await self.add([{}], "rail", 400)
        self.assertEqual((await self.find())["trips"], [])  # one bad line saves nothing

    async def test_past_and_moving(self):
        await self.job("T1", port_of_loading="CHENNAI / INDIA", port_of_discharge="HAMBURG", vessel_voyage="OLD SHIP 1", carrier="ONE", etd="2026-10-01", eta="2026-10-27",
                       mbl_no="ONEY1", containers=[{"container_no": "MSKU1234565"}], shipper="ACME\nStreet")
        await self.job("T2", port_of_loading="CHENNAI", port_of_discharge="ANTWERP", vessel_voyage="OTHER 2")
        r = await self.find("Chennai", "Hamburg")
        self.assertEqual([(p["job_no"], p["vessel_voyage"]) for p in r["past"]], [("T1", "OLD SHIP 1")])
        self.assertEqual((await self.find("Chennai"))["past"], [])
        m = (await self.ok(self.desk, "get", "/api/moving"))["jobs"]
        self.assertEqual([(j["job_no"], j["mbl_no"], j["shipper"], j["containers"]) for j in m if j["job_no"] == "T1"], [("T1", "ONEY1", "ACME", [{"container_no": "MSKU1234565"}])])
        await self.ok(self.desk, "post", "/api/jobs/%d/archive" % m[0]["id"], {})
        self.assertEqual(len((await self.ok(self.desk, "get", "/api/moving"))["jobs"]), 1)
