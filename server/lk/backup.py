"""Daily copies of the database (kept 30 deep) and, optionally, a mirror on a second drive."""
import os
import re
import shutil
import sqlite3
from datetime import datetime

from .db import DB, Invalid, SCHEMA_VERSION

KEEP = 30
NAME = re.compile(r"^leadking-\d{8}-\d{6}(-\w+)?\.db$")


def run(db, label=""):
    name = "leadking-%s%s.db" % (datetime.now().strftime("%Y%m%d-%H%M%S"), "-" + label if label else "")
    path = os.path.join(db.backup_dir, name)
    with db.lock:
        dest = sqlite3.connect(path + ".part")
        db.con.backup(dest)
        dest.execute("PRAGMA journal_mode=DELETE")
        dest.close()
    os.replace(path + ".part", path)
    _trim(db.backup_dir)
    problem = None
    folder = db.settings().get("backup_folder")
    if folder:
        try:
            mirror = os.path.join(folder, "Leadking Suite backup")
            os.makedirs(os.path.join(mirror, "files"), exist_ok=True)
            shutil.copy2(path, os.path.join(mirror, name))
            _trim(mirror)
            have = set(os.listdir(os.path.join(mirror, "files")))
            for f in os.listdir(db.files_dir):
                if f not in have:
                    shutil.copy2(os.path.join(db.files_dir, f), os.path.join(mirror, "files", f + ".part"))
                    os.replace(os.path.join(mirror, "files", f + ".part"), os.path.join(mirror, "files", f))
        except OSError as e:
            problem = "The copy to %s failed: %s" % (folder, e.strerror or e)
    return name, problem


def _trim(folder):
    names = sorted(n for n in os.listdir(folder) if NAME.match(n))
    for old in names[:-KEEP]:
        os.remove(os.path.join(folder, old))


def listing(db):
    out = []
    for n in sorted(os.listdir(db.backup_dir), reverse=True):
        if NAME.match(n):
            st = os.stat(os.path.join(db.backup_dir, n))
            out.append({"name": n, "size": st.st_size, "at": st.st_mtime})
    return out


def due(db):
    items = listing(db)
    return not items or datetime.now().timestamp() - items[0]["at"] > 23 * 3600


def _check(src):
    try:
        ok = src.execute("PRAGMA integrity_check").fetchone()[0] == "ok" and 0 < src.execute("PRAGMA user_version").fetchone()[0] <= SCHEMA_VERSION
    except sqlite3.DatabaseError:
        ok = False
    if not ok:
        raise Invalid("That backup is damaged or comes from a newer version of the app.")


def restore(db, name):
    """Copy a backup over the live database. The present state is backed up first, so this can be undone."""
    path = os.path.join(db.backup_dir, name)
    if not NAME.match(name) or not os.path.isfile(path):
        raise Invalid("That backup no longer exists.")
    src = sqlite3.connect(path)
    try:
        _check(src)
        run(db, "before_restore")
        with db.lock:
            src.backup(db.con)
            db.upgrade()
    finally:
        src.close()


def take_over(db, folder):
    """Continue from another main PC's data folder or from the second copy on a USB drive."""
    if not os.path.isabs(folder) or os.path.realpath(folder) == os.path.realpath(db.dir):
        raise Invalid("Enter the USB drive or the folder copied from the old PC, for example E:\\\\")
    for root in (os.path.join(folder, "Leadking Suite backup"), folder):
        names = sorted(n for n in os.listdir(root) if NAME.match(n)) if os.path.isdir(root) else []
        name = "leadking.db" if os.path.isfile(os.path.join(root, "leadking.db")) else names[-1] if names else None
        if name:
            break
    else:
        raise Invalid("No Leadking Suite backup could be read there. Enter the USB drive, for example E:\\")
    src = sqlite3.connect(os.path.join(root, name))
    try:
        _check(src)
        files = os.path.join(root, "files")
        for f in os.listdir(files) if os.path.isdir(files) else ():
            if not f.endswith(".part") and not os.path.exists(os.path.join(db.files_dir, f)):
                shutil.copy2(os.path.join(files, f), os.path.join(db.files_dir, f))
        with db.lock:
            src.backup(db.con)
            db.upgrade()
    finally:
        src.close()
