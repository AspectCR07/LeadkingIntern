"""LeadkingServer.exe [run] --data DIR [--port N] | install --data DIR | uninstall"""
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
    """Start with Windows, before anyone signs in; restart if it ever stops. Needs administrator rights."""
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
<RestartOnFailure><Interval>PT1M</Interval><Count>999</Count></RestartOnFailure><Enabled>true</Enabled></Settings>
<Actions Context="a"><Exec><Command>%s</Command><Arguments>%s</Arguments></Exec></Actions></Task>""" % (
        escape(sys.executable), escape('run --data "%s" --port %d' % (data, port)))
    path = os.path.join(data, "task.xml")
    with open(path, "w", encoding="utf-16") as f:
        f.write(xml)
    cmd("schtasks", "/Create", "/TN", TASK, "/XML", path, "/F", check=True)
    os.remove(path)
    firewall(False, port)
    firewall(True, port)
    cmd("schtasks", "/Run", "/TN", TASK)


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
    ap.add_argument("action", nargs="?", default="run", choices=("run", "install", "uninstall"))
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
    if a.action == "install":
        install(data, a.port)
    elif a.action == "uninstall":
        cmd("schtasks", "/End", "/TN", TASK)
        cmd("schtasks", "/Delete", "/TN", TASK, "/F")
        firewall(False, a.port)
    else:
        try:
            asyncio.run(server.serve(data, a.port, a.discovery, a.host))
        except KeyboardInterrupt:
            pass
        except OSError as e:
            logging.error("could not start (is it already running?): %s", e)
            sys.exit(1)


if __name__ == "__main__":
    main()
