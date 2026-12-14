"""Keeps one window per session and handles the command line."""
import argparse
import os
from pathlib import Path
import sys

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib, Gtk

from .paths import APPLICATION_ID
from .window import SetupWindow


def argument_parser():
    parser = argparse.ArgumentParser(description="Nintendo Land")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_const", const="check", dest="action")
    modes.add_argument("--controller-test", action="store_const", const="controller", dest="action")
    modes.add_argument("--restore-wifi", action="store_const", const="restore", dest="action")
    parser.add_argument("--log", type=Path)
    parser.add_argument("--message")
    parser.set_defaults(action="check")
    return parser


class NintendoLandApplication(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APPLICATION_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.window = None
        for name, description in [
            ("check", "Check controller, Wi-Fi and application readiness"),
            ("controller-test", "Test physical controller inputs"),
            ("restore-wifi", "Restore laptop Wi-Fi"),
        ]:
            self.add_main_option(name, 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE, description, None)
        self.add_main_option("log", 0, GLib.OptionFlags.NONE, GLib.OptionArg.STRING, "Previous session log", "PATH")
        self.add_main_option("message", 0, GLib.OptionFlags.NONE, GLib.OptionArg.STRING, "Previous session message", "TEXT")

    def do_activate(self):
        if self.window is None:
            self.window = SetupWindow(application=self)
            self.window.connect("destroy", self._window_destroyed)
        self.window.present()

    def _window_destroyed(self, *_):
        self.window = None

    def do_command_line(self, command_line):
        options = command_line.get_options_dict()
        action = "controller" if options.contains("controller-test") else "restore" if options.contains("restore-wifi") else "check"
        message_option = options.lookup_value("message", None)
        log_option = options.lookup_value("log", None)
        message = message_option.unpack() if message_option else None
        log_path = log_option.unpack() if log_option else None
        if self.window is None:
            self.window = SetupWindow(action, log_path, message, application=self)
            self.window.connect("destroy", self._window_destroyed)
        elif not self.window.busy:
            if message:
                self.window.show_previous_failure(log_path, message)
            elif any(options.contains(name) for name in ("check", "controller-test", "restore-wifi")):
                self.window.start_action(action)
        self.window.show()
        self.window.present()
        return 0


def main():
    # Validate conflicting options locally before forwarding to an existing app.
    argument_parser().parse_args()
    os.umask(0o077)
    GLib.set_prgname(APPLICATION_ID)
    GLib.set_application_name("Nintendo Land")
    return NintendoLandApplication().run(sys.argv)
