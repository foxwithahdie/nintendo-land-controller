"""The supported controllers, read from data/controllers.json."""
import json
from pathlib import Path

from .paths import CONTROLLERS_FILE

# Keys are USB vendor:product IDs. Order is the preference when several are in.
CONTROLLERS = {entry["id"]: entry for entry in json.loads(CONTROLLERS_FILE.read_text(encoding="utf-8"))}
NO_CONTROLLER_HINT = "Works with a %s, over USB." % " or a ".join(c["name"] for c in CONTROLLERS.values())
USB_DEVICES = Path("/sys/bus/usb/devices")


def connected_controllers() -> tuple[str, ...]:
    """IDs of supported controllers on USB right now. Cheap enough to poll."""
    found = set()
    for device in USB_DEVICES.glob("*"):
        try:
            ident = f"{(device / 'idVendor').read_text().strip()}:{(device / 'idProduct').read_text().strip()}"
        except OSError:
            continue
        if ident in CONTROLLERS:
            found.add(ident)
    return tuple(sorted(found))


def detected_controller(output: str) -> str:
    """The ID that controller-check chose, from its "CONTROLLER:" line, or ""."""
    for line in output.splitlines():
        if line.startswith("CONTROLLER: "):
            ident = line.split()[1]
            if ident in CONTROLLERS:
                return ident
    return ""
