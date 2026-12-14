#!/usr/bin/python3
"""Launch through Pop!_OS search and verify desktop app single-instance behavior."""
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time

from gi.repository import Gio, GLib

HERE = Path(__file__).resolve().parent
OUTPUT = Path(tempfile.mkdtemp(prefix="nintendo-land-manual-"))
print("Logs:", OUTPUT)
APP_ID = "io.github.foxwithahdie.NintendoLand"
bus = Gio.bus_get_sync(Gio.BusType.SESSION)


def call(method, result_type):
    return bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                         method, GLib.Variant("(s)", (APP_ID,)), GLib.VariantType.new(result_type),
                         Gio.DBusCallFlags.NONE, 3000, None).unpack()[0]


assert not call("NameHasOwner", "(b)"), "Close Nintendo Land before running this desktop test."
pid = None
try:
    with (OUTPUT / "desktop-search-launch-output.txt").open("w") as output:
        subprocess.run(["/usr/bin/python3", str(HERE / "test_desktop_search.py"), "--launch",
                        "--log", str(OUTPUT / "desktop-search-launch.json")], stdout=output,
                       stderr=subprocess.STDOUT, check=True, timeout=10)
    deadline = time.monotonic() + 10
    while not call("NameHasOwner", "(b)"):
        assert time.monotonic() < deadline, "The desktop entry did not register its native app"
        time.sleep(.1)
    pid = call("GetConnectionUnixProcessID", "(u)")
    time.sleep(2)
    os.kill(pid, 0)
    print("PASS: actual Pop!_OS search dispatch opens the native app", flush=True)
    entry = Gio.DesktopAppInfo.new(APP_ID + ".desktop")
    assert entry.launch([], Gio.AppLaunchContext())
    time.sleep(1)
    assert call("GetConnectionUnixProcessID", "(u)") == pid, "Second desktop launch replaced the app"
    print("PASS: a second desktop launch reuses the same app process", flush=True)
    for query in ("Nintendo", "Wii U"):
        with (OUTPUT / f"search-{query.replace(' ', '-')}.txt").open("w") as output:
            subprocess.run(["/usr/bin/python3", str(HERE / "test_desktop_search.py"), "--query", query],
                           stdout=output, stderr=subprocess.STDOUT, check=True, timeout=10)
        print(f"PASS: {query!r} finds one canonical Nintendo Land app", flush=True)
finally:
    if pid is not None:
        os.kill(pid, signal.SIGTERM)
        deadline = time.monotonic() + 5
        while call("NameHasOwner", "(b)"):
            assert time.monotonic() < deadline, "Test app did not close"
            time.sleep(.1)
