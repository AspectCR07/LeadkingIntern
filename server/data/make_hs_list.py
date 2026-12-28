"""Makes hs_india.tsv, the list of codes the HS finder chooses from. Run it again after each Union Budget:

    python server/data/make_hs_list.py

Sources: the GST portal's list of Indian codes, and the UN's 2022 edition of the HS for clear six-digit wording.
Indian lines whose first six digits are not in the current HS edition were retired in 2022 and are left out."""
import csv
import io
import os
import urllib.request
from collections import Counter

import openpyxl

INDIA = "https://tutorial.gst.gov.in/downloads/HSN_SAC.xlsx"
WORLD = "https://raw.githubusercontent.com/datasets/harmonized-system/main/data/harmonized-system.csv"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hs_india.tsv")

# The portal's finer lines leave out the words they stand under. These are the ones that cannot be understood without them.
PARENT = {"1006301": "Parboiled", "1006309": "Not parboiled", "2008192": "Other roasted nuts and seeds", "2903192": "Trichloroethane",
          "3808934": "Plant growth regulators", "3814001": "Organic composite solvents and thinners", "3814002": "Prepared paint or varnish removers",
          "5504101": "Obtained from wood other than bamboo", "5504102": "Obtained from bamboo", "6205901": "Of silk", "7106922": "Bar",
          "7110111": "Unwrought form", "7110112": "In powder form"}


def fetch(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=90).read()


def tidy(text):
    return " ".join(str(text or "").replace("~", " - ").split()).strip(" :;-.")


def main():
    sheet = openpyxl.load_workbook(io.BytesIO(fetch(INDIA)), read_only=True)["HSN_MSTR"]
    india = {str(r[0]).strip(): tidy(r[1]) for r in sheet.iter_rows(min_row=2, values_only=True) if r[0]}
    world = {r["hscode"]: tidy(r["description"]) for r in csv.DictReader(io.StringIO(fetch(WORLD).decode("utf8")))}
    lines = {k: v for k, v in india.items() if len(k) == 8 and k.isdigit() and k[:6] in world}
    # Once a subheading is split into finer lines its old line, ending in 00, is dead, but the portal keeps both. New
    # lines are added at the foot of the portal's list, which shows the recent splits. Where that does not settle it,
    # both stay and the app tells the person to check.
    place = {k: i for i, k in enumerate(india)}
    finer = {}
    for k in lines:
        if k[6:] != "00":
            finer[k[:6]] = min(place[k], finer.get(k[:6], 10 ** 9))
    lines = {k: v for k, v in lines.items() if k[6:] != "00" or finer.get(k[:6], 0) <= place[k] + 30}
    # A line ending in 0 (such as 1006 30 90) is only the heading of its finer lines 1 to 9 once those exist. Beside a
    # single finer line that is not certain, so both stay.
    count = Counter(k[:7] for k in lines if k[7] != "0" and k[6] != "0")
    tens = {k for k, n in count.items() if n > 1}
    lines = {k: v for k, v in lines.items() if k[7] != "0" or k[:7] not in tens}
    lines.pop("10063020", None)  # basmati before the 2025 Budget: now 1006 30 12 and 1006 30 92
    if len(lines) < 12000:
        raise SystemExit("Only %d codes came through, so the old list was kept. Has the source changed?" % len(lines))
    out = {}
    for code, text in lines.items():
        for n in (2, 4, 6):
            out[code[:n]] = world.get(code[:n]) or india.get(code[:n], "")
        if len(text) > 160 and "- " in text:  # some lines repeat the whole heading before their own words
            text = text.rsplit(" - ", 1)[-1] if len(text.rsplit(" - ", 1)[-1]) > 3 else text
        if code[:7] in PARENT and code[7] != "0":
            text = "%s: %s" % (PARENT[code[:7]], text)
        out[code] = "" if text.lower() == india.get(code[:4], "").lower() and len(text) > 60 else text[:400]
    with open(OUT, "w", encoding="utf8", newline="\n") as f:
        for code in sorted(out):
            f.write("%s\t%s\n" % (code, out[code]))
    print("%d codes" % len(lines))


if __name__ == "__main__":
    main()
