#!/usr/bin/python3
"""Check the installed COSMIC launcher search and desktop dispatch target.

Default behavior queries and resolves the app without launching it. --launch
also asks Gio to launch the desktop file returned by pop-launcher, as a desktop
frontend would. No keyboard or pointer automation is used.
"""
import argparse
import json
import os
from pathlib import Path
import selectors
import subprocess
import sys
import time


class Launcher:
    def __init__(self):
        self.process = subprocess.Popen(
            ["/usr/bin/pop-launcher"], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.selector = selectors.DefaultSelector()
        self.selector.register(self.process.stdout, selectors.EVENT_READ)
        self.buffer = b""
        self.trace = []

    def send(self, message):
        self.trace.append({"request": message})
        self.process.stdin.write((json.dumps(message) + "\n").encode())
        self.process.stdin.flush()

    def responses(self, timeout):
        for key, _ in self.selector.select(timeout):
            chunk = os.read(key.fd, 65536)
            if not chunk:
                raise RuntimeError("pop-launcher closed its output unexpectedly")
            self.buffer += chunk
        messages = []
        while b"\n" in self.buffer:
            line, self.buffer = self.buffer.split(b"\n", 1)
            message = json.loads(line)
            self.trace.append({"response": message})
            messages.append(message)
        return messages

    def search(self, query):
        self.send({"Search": query})
        deadline = time.monotonic() + 8
        updated = None
        matches = []
        # The service emits Update lists, not a terminal Finished response.
        while time.monotonic() < deadline:
            for message in self.responses(.1):
                if "Update" in message:
                    matches = [result for result in message["Update"]
                               if "nintendo land" in result["name"].casefold()
                               and not result.get("window")]
                    updated = time.monotonic()
            if matches and updated is not None and time.monotonic() - updated >= .5:
                return matches
        return matches

    def resolve(self, result_id):
        self.send({"Activate": result_id})
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            for message in self.responses(.1):
                if "DesktopEntry" in message:
                    return message["DesktopEntry"]
        raise RuntimeError("No desktop dispatch response received")

    def close(self):
        if self.process.poll() is None:
            self.send("Exit")
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                self.process.wait(timeout=2)
        self.selector.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query", default="Nintendo Land")
    parser.add_argument("--launch", action="store_true", help="Actually launch the resolved desktop entry")
    parser.add_argument("--log", type=Path, help="Save request/response evidence as JSON")
    args = parser.parse_args()
    expected = Path.home() / ".local/share/applications/io.github.foxwithahdie.NintendoLand.desktop"
    report = {"query": args.query, "expected_desktop": str(expected), "launched": False}
    launcher = Launcher()
    try:
        matches = launcher.search(args.query)
        report["matches"] = matches
        if len(matches) != 1 or matches[0]["name"] != "Nintendo Land":
            raise RuntimeError(f"Expected one visible Nintendo Land app; got {matches!r}")
        entry = launcher.resolve(matches[0]["id"])
        report["desktop_dispatch"] = entry
        if Path(entry["path"]).resolve() != expected.resolve() or entry.get("action_name"):
            raise RuntimeError(f"Search resolved to an unexpected desktop target: {entry!r}")
        if args.launch:
            import gi
            gi.require_version("Gio", "2.0")
            from gi.repository import Gio
            app = Gio.DesktopAppInfo.new_from_filename(str(expected))
            if app is None or not app.launch([], None):
                raise RuntimeError("Gio did not accept the desktop launch")
            report["launched"] = True
        report["status"] = "PASS"
        return_code = 0
    except Exception as error:
        report["status"] = "FAIL"
        report["error"] = str(error)
        return_code = 1
    finally:
        launcher.close()
    report["trace"] = launcher.trace
    encoded = json.dumps(report, indent=2) + "\n"
    if args.log:
        args.log.parent.mkdir(parents=True, exist_ok=True)
        args.log.write_text(encoded)
    print(encoded, end="")
    return return_code


if __name__ == "__main__":
    sys.exit(main())
