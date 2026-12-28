"""Messages on their way to Outlook. The page leaves one here and opens leadking:mail/<token>; the desktop app on that PC
collects it and fills in a new Outlook message, which the person reads and sends. Nothing is ever sent from here."""
import os
import re
import secrets
import time
from xml.sax.saxutils import escape, quoteattr

from .db import Invalid

LIFE = 180  # seconds
LIMIT = 20 * 2 ** 20
ADDRESS = re.compile(r"[^\s@<>,;\"']+@[^\s@<>,;\"']+\.[^\s@<>,;\"']+")


def addresses(text):
    out = []
    for a in re.split(r"[;,\n]+", str(text or "")):
        a = a.strip()
        if a and not ADDRESS.fullmatch(a):
            raise Invalid("“%s” is not an email address." % a[:80])
        if a:
            out.append(a)
    return "; ".join(out)


def leave(box, db, b):
    for t in [t for t, m in box.items() if m["until"] < time.monotonic()]:
        del box[t]
    files, size = [], 0
    for fid in b.get("files") or ():
        f = db.one("SELECT name,stored,size FROM files WHERE id=? AND job_id=?", int(fid), b.get("job_id"))
        if not f:
            raise Invalid("One of the files no longer exists. Open the shipment again.")
        size += f["size"]
        files.append({"name": f["name"], "path": os.path.join(db.files_dir, f["stored"])})
    if size > LIMIT:
        raise Invalid("The files are too big for one email. Choose fewer.")
    m = {"to": addresses(b.get("to")), "cc": addresses(b.get("cc")), "subject": " ".join(str(b.get("subject") or "").split())[:250],
         "text": str(b.get("text") or "")[:50000], "html": str(b.get("html") or "")[:500000], "files": files,
         "until": time.monotonic() + LIFE, "id": secrets.token_hex(6), "taken": False}
    token = secrets.token_urlsafe(32)
    box[token] = m
    return token, m


def take(box, token):
    m = box.get(token)
    return m if m and m["until"] > time.monotonic() else None


def as_xml(m):
    clean = lambda t: re.sub("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "", t)
    parts = ["<%s>%s</%s>" % (k, escape(clean(m[k])), k) for k in ("to", "cc", "subject", "text", "html")]
    parts += ["<file name=%s/>" % quoteattr(clean(f["name"])) for f in m["files"]]
    return '<?xml version="1.0" encoding="utf-8"?><mail>%s</mail>' % "".join(parts)
