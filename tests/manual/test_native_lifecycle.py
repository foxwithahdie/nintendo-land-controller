#!/usr/bin/python3
"""Manual desktop integration: opens the real app and unsynced GamePad menu.

Requires the controller and an empty saved-console list. Never selects Sync or
starts the privileged network helper. Screenshots capture only our own window.
"""
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

os.environ["GDK_BACKEND"] = "x11"  # Lets GDK capture this test's own window.
import gi
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = Path(tempfile.mkdtemp(prefix="nintendo-land-manual-"))
print("Screenshots and logs:", OUTPUT)
sys.path.insert(0, str(ROOT / "app"))
config = subprocess.check_output(["python3", str(ROOT / "app/nintendo_land/config.py"), "--status"], text=True)
assert config.splitlines()[-1] == "0", "Use this no-network test before pairing a real console."
from nintendo_land import window as setup
window = setup.SetupWindow(autorun=False)


def pump_until(predicate, seconds=20):
    deadline = time.monotonic() + seconds
    while not predicate():
        while setup.Gtk.events_pending():
            setup.Gtk.main_iteration_do(False)
        assert time.monotonic() < deadline, "Timed out waiting for app state"
        time.sleep(.02)
    for _ in range(10):
        while setup.Gtk.events_pending():
            setup.Gtk.main_iteration_do(False)
        time.sleep(.02)


def screenshot(name):
    native = window.get_window()
    picture = Gdk.pixbuf_get_from_window(native, 0, 0, native.get_width(), native.get_height())
    assert picture is not None, "Could not capture this app's window"
    picture.savev(str(OUTPUT / name), "png", [], [])


try:
    window.start_action("check")
    pump_until(lambda: not window.busy)
    assert window.heading.get_text() == "Ready to pair", window.heading.get_text()
    screenshot("nintendo-land-home.png")
    print("PASS: native home runs the real readiness check", flush=True)

    window.action_buttons["Pair Wii U"].emit("clicked")
    pump_until(lambda: window.process is not None)
    assert not window.get_visible(), "Home did not hide while launching"
    child_pid = None
    deadline = time.monotonic() + 10
    while child_pid is None:
        while setup.Gtk.events_pending():
            setup.Gtk.main_iteration_do(False)
        proc = window.process
        assert proc is not None, "Session exited before the GamePad menu opened"
        match = subprocess.run(["pgrep", "-P", str(proc.pid), "-x", "vanilla"], capture_output=True, text=True)
        if match.returncode == 0:
            child_pid = int(match.stdout.strip())
            break
        assert time.monotonic() < deadline, "GamePad process did not appear"
        time.sleep(.05)
    time.sleep(2)
    os.kill(child_pid, 0)
    env = Path(f"/proc/{child_pid}/environ").read_bytes().split(b"\0")
    assert b"SDL_APP_NAME=Nintendo Land" in env
    assert b"SDL_VIDEO_WAYLAND_WMCLASS=io.github.foxwithahdie.NintendoLand" in env
    print("PASS: Pair Wii U opens the actual GamePad client with matching desktop identity", flush=True)
    os.kill(child_pid, signal.SIGTERM)
    pump_until(lambda: not window.busy, 35)
    assert window.get_visible(), "Home did not return after the GamePad window closed"
    assert window.heading.get_text() in ("Session closed", "Ready to pair"), window.heading.get_text()
    print("PASS: quitting GamePad returns to the same usable home window", flush=True)

    failure = OUTPUT / "missing-controller.log"
    failure.parent.mkdir(parents=True, exist_ok=True)
    failure.write_text("FAIL: no supported controller on USB (Switch 1 Pro Controller or DualSense). Fix: plug in a USB data cable.\n")
    window.show_previous_failure(failure, "A readiness check needs attention before you can play.")
    pump_until(lambda: window.heading.get_text() == "Plug in a controller")
    screenshot("nintendo-land-missing-controller.png")
    print("PASS: missing-controller guidance is visible without a terminal", flush=True)
finally:
    if window.busy:
        window.stop_requested.set()
        window._terminate_command()
        pump_until(lambda: not window.busy, 35)
    window.destroy()
    while setup.Gtk.events_pending():
        setup.Gtk.main_iteration_do(False)
