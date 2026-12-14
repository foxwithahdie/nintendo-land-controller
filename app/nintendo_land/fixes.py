"""Problems the app can repair with one button."""
from .controllers import CONTROLLERS
from .paths import ROOT, SOURCE_CHECKOUT

# One-click repairs, so nobody has to type commands. The system ones run through
# pkexec, which shows the normal password window. The text passed to root is
# fixed here; no file from this folder is run as root.
POINTER_RULE = (
    'ACTION!="remove", KERNEL=="event*", ATTRS{name}=="*DualSense Wireless Controller Touchpad", '
    'ENV{LIBINPUT_IGNORE_DEVICE}="1"\n'
)
ACCESS_RULE = "".join(
    f'KERNEL=="hidraw*", ATTRS{{idVendor}}=="{ident[:4]}", ATTRS{{idProduct}}=="{ident[5:]}", TAG+="uaccess"\n'
    for ident in CONTROLLERS
)


def udev_command(filename: str, rule: str) -> list[str]:
    script = 'printf %s "$1" > "/etc/udev/rules.d/$2" && udevadm control --reload'
    return ["pkexec", "/bin/sh", "-c", script, "sh", rule, filename]


# name: (button label, progress heading, command, what to say when it worked)
FIXES = {
    "pointer": (
        "Fix pointer", "Stopping the pad from moving the pointer…",
        udev_command("72-dualsense-touchpad.rules", POINTER_RULE),
        "Unplug the controller and plug it back in.",
    ),
    "access": (
        "Fix controller access", "Allowing access to the controller…",
        udev_command("70-nintendo-land-controllers.rules", ACCESS_RULE),
        "Unplug the controller and plug it back in.",
    ),
    "repair": (
        "Repair app", "Rebuilding the app. This takes a few minutes…",
        ["/bin/sh", "-c",
         'cmake -S "$1" -B "$1/build" -DCMAKE_BUILD_TYPE=Release && cmake --build "$1/build" --parallel',
         "sh", str(ROOT)],
        "The app was rebuilt.",
    ),
    "restore": ("Restore Wi-Fi", None, None, None),
}


def available_fix(output: str) -> str:
    """Which button in FIXES would solve what this check reported, if any."""
    if "binaries are missing" in output or "assets are missing" in output:
        # An installed package cannot rebuild itself; the message says to reinstall.
        return "repair" if SOURCE_CHECKOUT else ""
    if "not managed by NetworkManager" in output or "Wi-Fi restore failed" in output:
        return "restore"
    if any(text in output for text in ("cannot enable gyro", "cannot enable accelerometer", "reports no touchpad")):
        return "access"
    if "touchpad also moves the laptop pointer" in output:
        return "pointer"
    return ""
