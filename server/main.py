"""main.py [run] --data DIR [--port N] | stop --data DIR | install --data DIR | uninstall --data DIR"""
import argparse
import asyncio
import logging
import logging.handlers
import os
import subprocess
import sys

from lk import server

TASK = "Leadking Suite Server"
HIDDEN = 0x08000000


def cmd(*args, check=False):
    r = subprocess.run(args, capture_output=True, text=True, creationflags=HIDDEN)
    logging.info("%s -> %s %s", " ".join(args[:4]), r.returncode, (r.stdout + r.stderr).strip()[:300])
    if check and r.returncode:
        sys.exit(r.returncode)
    return r.returncode


def install(data, port):
    """Start with Windows, before anyone signs in. If it fails, Windows tries three times more and then leaves it: something that is
    blocked, by an antivirus program for example, must not keep the PC busy. Needs administrator rights."""
    from xml.sax.saxutils import escape
    os.makedirs(data, exist_ok=True)
    cmd("icacls", data, "/grant", "*S-1-5-19:(OI)(CI)M", "/T", "/C", "/Q")
    xml = """<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
<RegistrationInfo><Description>Shares shipments, quotations and documents with the office PCs.</Description></RegistrationInfo>
<Triggers><BootTrigger><Enabled>true</Enabled></BootTrigger></Triggers>
<Principals><Principal id="a"><UserId>S-1-5-19</UserId><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
<Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><ExecutionTimeLimit>PT0S</ExecutionTimeLimit><Priority>5</Priority>
<RestartOnFailure><Interval>PT5M</Interval><Count>3</Count></RestartOnFailure><Enabled>true</Enabled></Settings>
<Actions Context="a"><Exec><Command>%s</Command><Arguments>%s</Arguments></Exec></Actions></Task>""" % (
        escape(sys.executable), escape('"%s" run --data "%s" --port %d' % (os.path.abspath(__file__), data, port)))
    path = os.path.join(data, "task.xml")
    with open(path, "w", encoding="utf-16") as f:
        f.write(xml)
    cmd("schtasks", "/Create", "/TN", TASK, "/XML", path, "/F", check=True)
    os.remove(path)
    firewall(False, port)
    firewall(True, port)
    cmd("schtasks", "/Run", "/TN", TASK)


def stop(data):
    """Ends the server that uses this data folder. The number in the file is only trusted if that process runs our own Python."""
    import ctypes
    from ctypes import wintypes
    path = os.path.join(data, "server.pid")
    try:
        with open(path) as f:
            pid = int(f.read())
    except (OSError, ValueError):
        return
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    k.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
    k.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
    k.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    h = k.OpenProcess(0x1 | 0x1000 | 0x100000, False, pid)
    if h:
        name, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        if k.QueryFullProcessImageNameW(h, 0, name, ctypes.byref(size)) and os.path.dirname(os.path.realpath(name.value)).lower() == os.path.dirname(os.path.realpath(sys.executable)).lower():
            k.TerminateProcess(h, 0)
            k.WaitForSingleObject(h, 5000)
        k.CloseHandle(h)
    try:
        os.remove(path)
    except OSError:
        pass


def firewall(add, port):
    for proto, p in (("TCP", port), ("UDP", server.DISCOVERY_PORT)):
        name = "Leadking Suite (%s)" % proto
        if add:
            cmd("netsh", "advfirewall", "firewall", "add", "rule", "name=" + name, "dir=in", "action=allow", "protocol=" + proto,
                "localport=%d" % p, "remoteip=localsubnet", "profile=any")
        else:
            cmd("netsh", "advfirewall", "firewall", "delete", "rule", "name=" + name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", nargs="?", default="run", choices=("run", "stop", "install", "uninstall"))
    ap.add_argument("--data", default=os.path.join(os.environ.get("LOCALAPPDATA", "."), "LeadkingSuite"))
    ap.add_argument("--port", type=int, default=server.PORT)
    ap.add_argument("--discovery", type=int, default=server.DISCOVERY_PORT)
    ap.add_argument("--host", default=os.environ.get("LEADKING_HOST", "0.0.0.0"))
    a = ap.parse_args()
    data = os.path.abspath(a.data)
    os.makedirs(data, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=[
        logging.handlers.RotatingFileHandler(os.path.join(data, "setup.log" if a.action != "run" else "server.log"), maxBytes=2 ** 20, backupCount=3,
                                             encoding="utf-8")] + ([logging.StreamHandler()] if sys.stderr else []))
    if a.action == "stop":
        stop(data)
    elif a.action == "install":
        install(data, a.port)
    elif a.action == "uninstall":
        cmd("schtasks", "/End", "/TN", TASK)
        stop(data)
        cmd("schtasks", "/Delete", "/TN", TASK, "/F")
        firewall(False, a.port)
    else:
        try:
            asyncio.run(server.serve(data, a.port, a.discovery, a.host, os.path.join(data, "server.pid")))
        except KeyboardInterrupt:
            pass
        except OSError as e:
            logging.error("could not start (is it already running?): %s", e)
            sys.exit(1)


if __name__ == "__main__":
    main()
