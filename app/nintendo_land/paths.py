"""Where things live, for both a source checkout and an installed package."""
import os
from pathlib import Path

APPLICATION_ID = "io.github.foxwithahdie.NintendoLand"
# app/nintendo_land/paths.py -> the project folder, or /usr/lib/nintendo-land
ROOT = Path(__file__).resolve().parents[2]
SOURCE_CHECKOUT = (ROOT / "CMakeLists.txt").is_file()
LAUNCHER = ROOT / "nintendo-land"
CONTROLLER_CHECK = ROOT / ("build/bin" if SOURCE_CHECKOUT else "bin") / "controller-check"
CONFIG_HELPER = ROOT / "app/nintendo_land/config.py"
ICON = ROOT / "data/nintendo-land.svg"
CONTROLLERS_FILE = ROOT / "data/controllers.json"
# Logs cannot live next to the code: an installed copy is read-only.
STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "nintendo-land"
LOGS = STATE / "logs"
