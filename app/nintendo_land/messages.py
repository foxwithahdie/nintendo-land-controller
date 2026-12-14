"""Turns the output of a command into a heading and a sentence for people."""
from .controllers import CONTROLLERS, detected_controller
from .fixes import FIXES


def result_message(action: str, status: int, output: str) -> tuple[str, str]:
    """Keep command lines and implementation details in the expandable log."""
    if action == "forget":
        if status == 0:
            return "Wii U forgotten", "Choose Pair Wii U to connect to a console again."
        return "Could not forget the Wii U", "Your saved settings were kept. Choose Open logs from the menu."
    if action in FIXES and action != "restore":
        if status == 0:
            return "Fixed", FIXES[action][3]
        if action != "repair" and status in (126, 127):
            return "Nothing changed", "The password window was closed. Press the button to try again."
        return "That did not work", "Choose Open logs from the menu to see what happened."
    if "already running" in output or "already open" in output:
        return "Nintendo Land is already open", "Close the current Nintendo Land session before starting another check or restoring Wi-Fi."
    if status == 0:
        if action == "game":
            return "Session closed", "Choose Play to connect again, or Pair Wii U to use a different console."
        if action == "controller":
            return "Controller works", "Every input registered."
        if action == "restore":
            if "connected again" in output or "connection restored" in output:
                return "Wi-Fi is connected", "Your laptop has returned to its usual Wi-Fi connection."
            return "Wi-Fi is available again", "Choose your usual network in the laptop’s Wi-Fi settings if it has not reconnected yet."
        ident = detected_controller(output)
        using = f"{CONTROLLERS[ident]['name']} connected. " if ident else ""
        if "DualSense touchpad also moves the laptop pointer" in output:
            using += "Its pad also moves the laptop pointer. Choose Fix pointer to stop that. "
        if "Saved consoles: 0" in output.splitlines():
            return "Ready to pair", using + "Choose Pair Wii U, then Sync."
        return "Ready to play", using + "Choose Play to reconnect, or Pair Wii U for a different console."

    # A readiness log also includes successful controller output. Classify the
    # explicit failures so a passing SDL/gyro check cannot hide a config error.
    failures = "\n".join(line for line in output.splitlines() if line.startswith(("FAIL:", "FIX:")))
    problem = failures or output

    if "Steam is running" in problem:
        return "Quit Steam completely", "In Steam, choose Exit. Closing its window is not enough. Then choose Check again."
    if "no supported controller" in problem:
        return "Plug in a controller", "Use a USB data cable. A Switch Pro Controller or a DualSense will do."
    if "previous Wii U helper is still running" in problem:
        return "The previous session is still closing", "Close the GamePad window and wait a few seconds before checking again. If it stays stuck, restart the laptop before trying again."
    if "not managed by NetworkManager" in problem:
        return "Restore laptop Wi-Fi", "Close the GamePad window, then choose Restore Wi-Fi from the menu. After it finishes, choose Check again."
    if "blocked" in problem or "Enable Wi-Fi" in problem or "Wi-Fi interface" in problem:
        return "Turn on laptop Wi-Fi", "Open the laptop’s Wi-Fi settings, turn off airplane mode and enable Wi-Fi. Then choose Check again."
    if action == "restore" or "Wi-Fi restore failed" in problem or "reconnect failed" in problem:
        return "Wi-Fi needs attention", "Close the GamePad window and choose your usual network in the laptop’s Wi-Fi settings. Open logs if you need help with the recorded error."
    if action == "controller" and "INCOMPLETE:" in output:
        missing = []
        for line in output.split("INCOMPLETE:", 1)[1].splitlines()[1:]:
            if line.startswith("  "):
                missing.append(line.strip())
        detail = "The test did not see every input. This can mean a control was not exercised."
        if missing:
            detail += "\nStill needed: " + "; ".join(missing) + "."
        return "Some inputs were not seen", detail + "\nChoose Test controller when you are ready to try those controls."
    if "binaries are missing" in problem or "assets are missing" in problem or "cannot build" in problem:
        return "The app needs repair", "The installed application or its controller diagnostic is incomplete. Open logs and ask for help restoring this laptop’s setup."
    if "config could not" in problem.lower() or "settings" in failures.lower():
        return "Saved settings need attention", "Your existing settings have been kept. Open logs and ask for help before changing the saved console settings."
    if any(text in problem for text in ("FAIL: SDL", "FAIL: USB controller", "cannot enable gyro", "cannot enable accelerometer")):
        return "Controller needs attention", "Quit Steam and reconnect the USB data cable. Choose Test controller to check its buttons and motion. If the problem continues, open logs and ask for help."
    if action == "game":
        return "The session ended unexpectedly", "The session log is available below. Check your Wi-Fi connection before trying again."
    return "This check needs attention", "The details below contain the recorded problem. Open logs if you need help; you can check again after addressing it."
