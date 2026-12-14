#!/usr/bin/env python3
"""Read Vanilla's Linux SDL data path; prepare local Wi-Fi/touchpad settings."""
import os
from pathlib import Path
import re
import sys
import time
import xml.etree.ElementTree as ET


def config_path():
    # SDL_GetPrefPath("", "Vanilla") on Linux (gui/platform.c).
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local/share")
    if not Path(base).is_absolute():
        raise ValueError("XDG_DATA_HOME must be an absolute path")
    return Path(base) / "Vanilla/config.xml"


def read_config(path):
    if not path.exists():
        return ET.ElementTree(ET.Element("vanilla"))
    tree = ET.parse(path)
    if tree.getroot().tag != "vanilla":
        raise ValueError("expected a <vanilla> root")
    for tag in ("consoles", "server", "wireless", "connectionsetup", "cursorinfullscreen"):
        if len(tree.getroot().findall(tag)) > 1:
            raise ValueError(f"duplicate <{tag}> settings; repair the config before launching")
    consoles = tree.getroot().findall("consoles/console")
    if len(consoles) > 255:
        raise ValueError("too many saved consoles for this Vanilla version")
    for entry in consoles:
        if not entry.findtext("name"):
            raise ValueError("a saved console has no name")
        for field, size in (("bssid", 12), ("psk", 64)):
            if not re.fullmatch(r"[0-9a-fA-F]{%d}" % size, entry.findtext(field, "")):
                raise ValueError(f"a saved console has an invalid {field}; repair it in Vanilla")
    return tree


def forget(path, tree):
    """Remove every saved console, and with it the pairing keys."""
    consoles = tree.getroot().find("consoles")
    if consoles is None or not len(consoles):
        return
    for entry in list(consoles):
        consoles.remove(entry)
    write_config(path, tree)


def prepare(path, tree):
    root = tree.getroot()
    settings = {"server": "FFFFFFFF", "wireless": os.environ["NINTENDO_LAND_WIFI"],
                "connectionsetup": "1", "cursorinfullscreen": "1"}
    changed = False
    for key, value in settings.items():
        node = root.find(key)
        if node is None:
            node = ET.SubElement(root, key)
        if node.text != value:
            node.text = value
            changed = True
    if not changed:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        # Preserve the original config (including console keys) before editing.
        backup = path.with_name(f"config.xml.backup-{time.time_ns()}")
        with backup.open("xb") as f:
            f.write(path.read_bytes())
        print(f"Config backup: {backup}", file=sys.stderr)
    write_config(path, tree)


def write_config(path, tree):
    """Replace the config in one step, readable only by its owner."""
    ET.indent(tree, space="  ")
    staging = path.with_name(f"config.xml.new-{os.getpid()}-{time.time_ns()}")
    with staging.open("xb") as f:
        tree.write(f, encoding="utf-8", xml_declaration=True)
    os.chmod(staging, 0o600)
    os.replace(staging, path)


def main():
    os.umask(0o077)
    if len(sys.argv) != 2 or sys.argv[1] not in ("--status", "--prepare", "--forget"):
        print("Usage: vanilla-config.py --status|--prepare|--forget", file=sys.stderr)
        return 2
    try:
        path = config_path()
        tree = read_config(path)
        if sys.argv[1] == "--prepare":
            prepare(path, tree)
        elif sys.argv[1] == "--forget":
            forget(path, tree)
        print(path)
        print(len(tree.getroot().findall("consoles/console")))
        return 0
    except (OSError, ValueError, ET.ParseError) as exc:
        print(f"Config check failed: {exc}. Your existing config was kept.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
