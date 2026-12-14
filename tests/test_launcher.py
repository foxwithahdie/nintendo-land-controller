#!/usr/bin/env python3
"""Exercise the real launcher with fake programs; never change actual networking.

Each case gets a throwaway copy of the launcher with a fake Wi-Fi interface.
Set NINTENDO_LAND_KEEP_TESTS=1 to keep the copies for inspection.
"""
import argparse
import atexit
import fcntl
import json
import os
from pathlib import Path
import shutil
import re
import signal
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET

PROJECT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--only", default="", help="Run test names matching this regular expression")
FILTER = re.compile(parser.parse_args().only)
RUN = Path(tempfile.mkdtemp(prefix="nintendo-land-tests-"))
if os.environ.get("NINTENDO_LAND_KEEP_TESTS"):
    print("Keeping test copies in", RUN)
else:
    atexit.register(shutil.rmtree, RUN, ignore_errors=True)
RESULTS = []


def write_executable(path, text):
    path.write_text(text)
    path.chmod(0o700)


def fixture(name, config=None, mode="normal", controller="present"):
    root = RUN / name
    for part in ("app/nintendo_land", "build/bin", "vanilla/build/bin", "vanilla/build/share/vanilla/assets",
                 "sys/wlp0s20f3/wireless", "mocks", "data/Vanilla"):
        (root / part).mkdir(parents=True)
    shutil.copy2(PROJECT / "nintendo-land", root / "nintendo-land")
    shutil.copy2(PROJECT / "app/nintendo_land/config.py", root / "app/nintendo_land/config.py")
    (root / "CMakeLists.txt").touch()  # marks a source checkout
    (root / "app/nintendo_land/__init__.py").touch()
    write_executable(root / "app/nintendo_land/__main__.py", """#!/usr/bin/env python3
import json, os, sys, time
from pathlib import Path
try:
    os.fstat(9)
except OSError:
    fd9_open = False
else:
    fd9_open = True
Path(os.environ['TEST_UI_LOG']).write_text(json.dumps({
    'pid': os.getpid(), 'args': sys.argv[1:], 'fd9_open': fd9_open}))
if os.environ.get('TEST_UI_WAIT'):
    deadline = time.monotonic() + 10
    while not Path(os.environ['TEST_UI_RELEASE']).exists() and time.monotonic() < deadline:
        time.sleep(.05)
    Path(os.environ['TEST_UI_RELEASE'] + '.finished').touch()
""")
    write_executable(root / "build/bin/controller-check", """#!/usr/bin/env python3
import os, sys
if os.environ['TEST_CONTROLLER'] == 'absent':
    print('FIX: Connect a supported controller using a USB data cable.')
    sys.exit(1)
print('Controller available (fixture)')
""")
    write_executable(root / "vanilla/build/bin/vanilla", """#!/usr/bin/env python3
import json, os, signal, sys, time
from pathlib import Path
Path(os.environ['TEST_APP']).write_text(json.dumps({'pid': os.getpid(), 'args': sys.argv[1:]}))
mode = os.environ['TEST_MODE']
if mode == 'crash':
    sys.exit(42)
if mode == 'ignore-term':
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
if mode in ('wait', 'ignore-term'):
    while True:
        time.sleep(.1)
""")
    write_executable(root / "vanilla/build/bin/vanilla-pipe", "#!/bin/sh\nexit 99\n")
    write_executable(root / "mocks/pkexec", "#!/bin/sh\nexit 99\n")
    # pgrep must never mistake another real session for a fixture helper.
    write_executable(root / "mocks/pgrep", "#!/bin/sh\nexit 1\n")
    write_executable(root / "mocks/nmcli", """#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
with open(os.environ['TEST_NM_LOG'], 'a') as f:
    f.write(json.dumps(args) + '\\n')
if args == ['radio', 'wifi']: print('enabled')
elif args == ['-g', 'WIFI-PROPERTIES.5GHZ', 'device', 'show', 'wlp0s20f3']: print(os.environ.get('TEST_5GHZ', 'yes'))
elif args == ['-g', 'GENERAL.NM-MANAGED', 'device', 'show', 'wlp0s20f3']: print('yes')
elif args == ['-g', 'GENERAL.CON-UUID', 'device', 'show', 'wlp0s20f3']: print('fixture-uuid')
elif args == ['-g', 'GENERAL.STATE', 'device', 'show', 'wlp0s20f3']: print(os.environ.get('TEST_NM_STATE', '100 (connected)'))
elif args == ['--wait', '10', 'device', 'set', 'wlp0s20f3', 'managed', 'yes']:
    if os.environ.get('TEST_RESTORE_FAIL'): sys.exit(10)
elif args == ['--wait', '20', 'connection', 'up', 'uuid', 'fixture-uuid', 'ifname', 'wlp0s20f3']: pass
else:
    print('Unexpected nmcli fixture command: ' + repr(args), file=sys.stderr)
    sys.exit(91)
""")
    if config is not None:
        (root / "data/Vanilla/config.xml").write_text(config)
    env = dict(os.environ, PATH=str(root / "mocks") + os.pathsep + os.environ["PATH"],
               DISPLAY=":fixture", XDG_STATE_HOME=str(root / "state"),
               NINTENDO_LAND_SYS_NET=str(root / "sys"), XDG_DATA_HOME=str(root / "data"), NINTENDO_LAND_WIFI="wlp0s20f3",
               TEST_MODE=mode, TEST_CONTROLLER=controller,
               TEST_APP=str(root / "app.json"), TEST_NM_LOG=str(root / "nmcli.jsonl"),
               TEST_UI_LOG=str(root / "ui.json"), TEST_UI_RELEASE=str(root / "release-ui"))
    return root, env


def commands(root):
    return [json.loads(line) for line in (root / "nmcli.jsonl").read_text().splitlines()]


def mutations(root):
    return [args for args in commands(root) if "set" in args or "up" in args]


def wait_json(path):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        try:
            return json.loads(path.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            time.sleep(.05)
    raise AssertionError(f"No complete JSON record appeared at {path}")


def invoke(root, env, args=()):
    proc = subprocess.run([str(root / "nintendo-land"), *args], env=env, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
    (root / "output.txt").write_text(proc.stdout)
    return proc


def record(name, function):
    if not FILTER.search(name):
        return
    try:
        function()
    except Exception as exc:
        RESULTS.append((name, "FAIL", repr(exc)))
        print("FAIL", name, repr(exc), flush=True)
    else:
        RESULTS.append((name, "PASS", ""))
        print("PASS", name, flush=True)


SAVED = '<vanilla><consoles><console><name>Fixture Wii U</name><bssid>001122334455</bssid><psk>' + 'ab' * 32 + '</psk></console></consoles><wireless>old</wireless><server>1</server></vanilla>'


def launch_case(name, config, options, expected):
    root, env = fixture(name, config)
    proc = invoke(root, env, options)
    assert proc.returncode == 0, proc.stdout
    assert json.loads((root / "app.json").read_text())["args"] == expected
    assert len(mutations(root)) == 1, commands(root)
    tree = ET.parse(root / "data/Vanilla/config.xml")
    assert tree.findtext("wireless") == "wlp0s20f3"
    assert tree.findtext("server") == "FFFFFFFF"
    assert tree.findtext("connectionsetup") == "1"
    assert tree.findtext("cursorinfullscreen") == "1"
    if config:
        backups = list((root / "data/Vanilla").glob("config.xml.backup-*"))
        assert len(backups) == 1 and backups[0].read_text() == config
        assert tree.findtext("consoles/console/psk") == "ab" * 32


def readonly_check():
    root, env = fixture("check", SAVED)
    proc = invoke(root, env, ["--check"])
    assert proc.returncode == 0, proc.stdout
    assert not (root / "app.json").exists()
    assert not mutations(root), commands(root)
    assert (root / "data/Vanilla/config.xml").read_text() == SAVED
    assert len(list((root / "data/Vanilla").iterdir())) == 1


def rejected(name, config=None, controller="present"):
    root, env = fixture(name, config, controller=controller)
    proc = invoke(root, env)
    assert proc.returncode == 1, proc.stdout
    assert not (root / "app.json").exists()
    assert not mutations(root), commands(root)
    assert "FIX:" in proc.stdout
    if config:
        assert (root / "data/Vanilla/config.xml").read_text() == config


def crash():
    root, env = fixture("crash", mode="crash")
    proc = invoke(root, env)
    assert proc.returncode == 42, proc.stdout
    assert len(mutations(root)) == 1, commands(root)


def unavailable_radio():
    root, env = fixture("no-5ghz")
    env["TEST_5GHZ"] = "no"
    proc = invoke(root, env, ["--check"])
    assert proc.returncode == 1 and "5 GHz support" in proc.stdout, proc.stdout
    assert not (root / "app.json").exists() and not mutations(root)


def stale_helper():
    root, env = fixture("stale-helper")
    write_executable(root / "mocks/pgrep", "#!/bin/sh\nexit 0\n")
    proc = invoke(root, env, ["--check"])
    assert proc.returncode == 1 and "previous Wii U helper is still running" in proc.stdout, proc.stdout
    assert not (root / "app.json").exists() and not mutations(root)


def reconnect():
    root, env = fixture("reconnect")
    env["TEST_NM_STATE"] = "30 (disconnected)"
    # The retry counter, command sequence, and reconnect are real; skip delays.
    write_executable(root / "mocks/sleep", "#!/bin/sh\nexit 0\n")
    proc = invoke(root, env)
    assert proc.returncode == 0, proc.stdout
    assert mutations(root) == [
        ['--wait', '10', 'device', 'set', 'wlp0s20f3', 'managed', 'yes'],
        ['--wait', '20', 'connection', 'up', 'uuid', 'fixture-uuid', 'ifname', 'wlp0s20f3']]


def restore_failure():
    root, env = fixture("restore-failure")
    env["TEST_RESTORE_FAIL"] = "1"
    proc = invoke(root, env)
    assert proc.returncode == 1, proc.stdout
    assert "Wi-Fi restore failed" in proc.stdout


def concurrent():
    root, env = fixture("concurrent", mode="wait")
    with (root / "first-output.txt").open("w") as output:
        first = subprocess.Popen([str(root / "nintendo-land")], env=env, stdout=output,
                                 stderr=subprocess.STDOUT, start_new_session=True)
        try:
            deadline = time.monotonic() + 10
            while not (root / "app.json").exists():
                assert first.poll() is None
                assert time.monotonic() < deadline
                time.sleep(.05)
            second = invoke(root, env)
            assert second.returncode == 1, second.stdout
            assert "already running" in second.stdout
            assert first.poll() is None, "Second launcher stopped the first"
            assert not mutations(root), "Second launcher restored Wi-Fi during active session"
        finally:
            first.terminate()
            assert first.wait(timeout=25) == 143
    assert len(mutations(root)) == 1


def desktop_routes():
    cases = [
        (["--desktop", "--check"], ["--check"]),
        (["--desktop", "--restore-wifi"], ["--restore-wifi"]),
        (["--desktop", "--controller-test"], ["--controller-test"]),
        (["--desktop", "--setup"], []),
        (["--setup"], []),
    ]
    for index, (args, expected) in enumerate(cases):
        root, env = fixture(f"desktop-route-{index}")
        proc = invoke(root, env, args)
        assert proc.returncode == 0, proc.stdout
        call = wait_json(root / "ui.json")
        assert call["args"] == expected, call
        assert not call["fd9_open"], call
        assert not (root / "app.json").exists()
        assert not (root / "nmcli.jsonl").exists(), "Desktop action bypassed its window"
        assert not (root / "data/Vanilla/config.xml").exists()


def desktop_error():
    root, env = fixture("desktop-error", controller="absent")
    env["TEST_UI_WAIT"] = "1"
    try:
        proc = invoke(root, env, ["--desktop"])
        assert proc.returncode == 1, proc.stdout
        call = wait_json(root / "ui.json")
        assert len(call["args"]) == 4, call
        assert call["args"][0] == "--message" and "readiness check" in call["args"][1]
        assert call["args"][2] == "--log"
        log = Path(call["args"][3])
        assert log.parent == root / "state/nintendo-land/logs" and log.is_file()
        assert "USB data cable" in log.read_text()
        assert not call["fd9_open"], "Detached error window inherited session lock descriptor"
        os.kill(call["pid"], 0)  # Window is still alive while checking the lock.
        with (root / "state/nintendo-land/session.lock").open("a") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert not (root / "app.json").exists()
        assert not mutations(root)
    finally:
        Path(env["TEST_UI_RELEASE"]).touch()
    deadline = time.monotonic() + 5
    while not Path(env["TEST_UI_RELEASE"] + ".finished").exists():
        assert time.monotonic() < deadline, "Fixture error window did not finish"
        time.sleep(.05)


def interrupted(name, target, signum, expected, ignore_term=False):
    root, env = fixture(name, mode="ignore-term" if ignore_term else "wait")
    with (root / "output.txt").open("w") as output:
        proc = subprocess.Popen([str(root / "nintendo-land")], env=env, stdout=output,
                                stderr=subprocess.STDOUT, start_new_session=True)
        deadline = time.monotonic() + 10
        while not (root / "app.json").exists():
            assert proc.poll() is None, (root / "output.txt").read_text()
            assert time.monotonic() < deadline, "GUI did not start"
            time.sleep(.05)
        child_pid = json.loads((root / "app.json").read_text())["pid"]
        os.kill(child_pid if target == "app" else proc.pid, signum)
        assert proc.wait(timeout=25) == expected, (root / "output.txt").read_text()
    assert len(mutations(root)) == 1, commands(root)
    try:
        os.kill(child_pid, 0)
    except ProcessLookupError:
        pass
    else:
        raise AssertionError("GUI remained alive after wrapper exit")


record("desktop utility actions route to visible setup helper", desktop_routes)
record("desktop failure shows message and log without holding lock", desktop_error)
record("desktop main entry launches Vanilla", lambda: launch_case("desktop-main", None, ["--desktop"], ["-f"]))
record("desktop menu action skips auto-connect", lambda: launch_case("desktop-menu", SAVED, ["--desktop", "--menu"], ["-f"]))
record("no saved console opens menu", lambda: launch_case("new", None, [], ["-f"]))
record("saved console auto-connects", lambda: launch_case("saved", SAVED, [], ["-f", "-a", "0"]))
record("--menu skips auto-connect", lambda: launch_case("menu", SAVED, ["--menu"], ["-f"]))
record("--check is read-only for config/network and does not launch", readonly_check)
record("absent controller blocks launch", lambda: rejected("absent-controller", controller="absent"))
record("missing 5 GHz support blocks launch", unavailable_radio)
record("stale helper blocks a conflicting session", stale_helper)
record("malformed XML blocks launch", lambda: rejected("malformed", "<vanilla>"))
record("invalid saved key blocks launch", lambda: rejected("bad-key", SAVED.replace("ab" * 32, "bad")))
record("duplicate config field blocks launch", lambda: rejected("duplicate", SAVED.replace("</vanilla>", "<wireless>wrong-interface</wireless></vanilla>")))
record("second launcher cannot disturb active session", concurrent)
record("app error exit restores Wi-Fi", crash)
record("disconnected Wi-Fi reactivates previous UUID", reconnect)
record("restore failure is visible and returns failure", restore_failure)
record("app SIGTERM restores Wi-Fi", lambda: interrupted("app-term", "app", signal.SIGTERM, 143))
record("app SIGKILL restores Wi-Fi", lambda: interrupted("app-kill", "app", signal.SIGKILL, 137))
record("wrapper TERM stops app and restores Wi-Fi", lambda: interrupted("wrapper-term", "wrapper", signal.SIGTERM, 143))
record("wrapper TERM kills unresponsive app and restores Wi-Fi", lambda: interrupted("wrapper-stuck", "wrapper", signal.SIGTERM, 143, True))
(RUN / "results.json").write_text(json.dumps(RESULTS, indent=2) + "\n")
raise SystemExit(not RESULTS or any(status != "PASS" for _, status, _ in RESULTS))
