"""The app window: readiness, pairing, playing and repairs."""
import datetime
import os
from pathlib import Path
import signal
import subprocess
import threading

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, Gio, GLib, Gtk, Pango

from .controllers import CONTROLLERS, NO_CONTROLLER_HINT, connected_controllers
from .fixes import FIXES, available_fix
from .messages import result_message
from .paths import APPLICATION_ID, CONFIG_HELPER, CONTROLLER_CHECK, ICON, LAUNCHER, LOGS, ROOT


class SetupWindow(Gtk.Window):
    def __init__(self, action="check", log_path=None, message=None, *, autorun=True, application=None):
        super().__init__(title="Nintendo Land", application=application)
        self.set_default_size(600, 340)
        self.set_border_width(0)
        self.set_role(APPLICATION_ID)
        self.set_icon_name("input-gaming")
        app_icon = ICON
        if app_icon.is_file():
            self.set_icon_from_file(str(app_icon))
        self.busy = False
        self.process = None
        self.current_action = None
        self.close_when_finished = False
        self.stop_requested = threading.Event()
        self.needs_pairing = False  # set when a check finds no saved console
        self.controllers = connected_controllers()
        self.hotplug_timer = None
        self.action_buttons = {}
        stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        self.session_log = LOGS / f"{stamp}-{os.getpid()}-setup.log"

        header = Gtk.HeaderBar(title="Nintendo Land")
        header.set_show_close_button(True)
        self.set_titlebar(header)
        menu_button = Gtk.MenuButton()
        menu_button.set_image(Gtk.Image.new_from_icon_name("open-menu-symbolic", Gtk.IconSize.BUTTON))
        menu_button.set_tooltip_text("Actions")
        header.pack_end(menu_button)
        menu = Gtk.Menu()
        for label, callback in [
            ("Check again", lambda *_: self.start_action("check")),
            ("Test controller", lambda *_: self.start_action("controller")),
            ("Pairing help", lambda *_: self.show_pairing_help()),
            ("Restore Wi-Fi", lambda *_: self.start_action("restore")),
            ("Forget saved Wii U…", lambda *_: self.confirm_forget()),
            ("Open logs", lambda *_: self.open_logs()),
        ]:
            item = Gtk.MenuItem.new_with_label(label)
            item.connect("activate", callback)
            menu.append(item)
            self.action_buttons[label] = item
        menu.show_all()
        menu_button.set_popup(menu)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        content.set_border_width(20)
        self.add(content)

        status_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        content.pack_start(status_row, False, False, 0)
        self.status_icon = Gtk.Image.new_from_icon_name("input-gaming-symbolic", Gtk.IconSize.DIALOG)
        if app_icon.is_file():
            self.status_icon.set_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_scale(str(app_icon), 40, 40, True))
        status_row.pack_start(self.status_icon, False, False, 0)
        status_text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        status_row.pack_start(status_text, True, True, 0)
        self.heading = self._label("Plug in a controller")
        title_attributes = Pango.AttrList()
        title_attributes.insert(Pango.attr_scale_new(1.2))
        title_attributes.insert(Pango.attr_weight_new(Pango.Weight.BOLD))
        self.heading.set_attributes(title_attributes)
        status_text.pack_start(self.heading, False, False, 0)
        self.description = self._label(NO_CONTROLLER_HINT)
        status_text.pack_start(self.description, False, False, 0)

        self.notice = self._label("This is from your last launch." if message else "")
        self.notice.get_style_context().add_class("dim-label")
        content.pack_start(self.notice, False, False, 0)
        self.notice.set_no_show_all(True)
        self.notice.set_visible(bool(message))

        self.controller_revealer = Gtk.Revealer()
        controller_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.test_instructions = self._label("")
        controller_box.pack_start(self.test_instructions, False, False, 0)
        self.controller_progress = self._label("")
        self.controller_progress.get_style_context().add_class("dim-label")
        controller_box.pack_start(self.controller_progress, False, False, 0)
        self.controller_revealer.add(controller_box)
        content.pack_start(self.controller_revealer, False, False, 0)

        self.spinner = Gtk.Spinner()
        self.spinner.set_halign(Gtk.Align.START)
        self.spinner.set_no_show_all(True)
        content.pack_start(self.spinner, False, False, 0)

        primary = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        content.pack_start(primary, False, False, 0)
        play = self._button("Play", lambda *_: self.launch_game(False))
        play.set_size_request(170, 40)
        play.get_style_context().add_class("suggested-action")
        primary.pack_start(play, False, False, 0)
        primary.pack_start(self._button("Pair Wii U", lambda *_: self.launch_game(True)), False, False, 0)
        self.retry_button = Gtk.Button(label="Check again")
        self.retry_button.set_size_request(170, 40)
        self.retry_button.get_style_context().add_class("suggested-action")
        self.retry_button.connect("clicked", lambda *_: self.start_action("check"))
        self.retry_button.set_no_show_all(True)
        primary.pack_start(self.retry_button, False, False, 0)

        self.fix = ""  # key into FIXES while a repair is on offer
        self.fix_button = Gtk.Button()
        self.fix_button.set_halign(Gtk.Align.START)
        self.fix_button.set_size_request(170, 40)
        self.fix_button.connect("clicked", lambda *_: self.start_action(self.fix))
        self.fix_button.set_no_show_all(True)
        content.pack_start(self.fix_button, False, False, 0)

        self.hint = self._label("")
        self.hint.get_style_context().add_class("dim-label")
        content.pack_start(self.hint, False, False, 0)
        self._show_controller_text()

        footer = self._label("Wi-Fi is used by the Wii U while you play. If asked for your password, leave Remember unchecked.")
        footer.get_style_context().add_class("dim-label")
        content.pack_start(footer, False, False, 0)

        self.details = Gtk.Expander(label="Details and log")
        self.details.set_resize_toplevel(True)
        content.pack_start(self.details, False, False, 0)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.set_min_content_height(130)
        self.log_view = Gtk.TextView()
        self.log_view.set_editable(False)
        self.log_view.set_cursor_visible(False)
        self.log_view.set_monospace(True)
        self.log_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        scroll.add(self.log_view)
        self.details.add(scroll)
        self.log_buffer = self.log_view.get_buffer()
        if log_path or message:
            self.show_previous_failure(log_path, message)
        self.connect("delete-event", self.on_close)
        self.connect("destroy", self.on_destroy)
        self.connect("destroy", self._stop_watching)
        self.show_all()
        if autorun:
            self.hotplug_timer = GLib.timeout_add_seconds(1, self._watch_controllers)
        if autorun and not message:
            # Give GTK a chance to show the window and controller instructions.
            GLib.timeout_add(250, self._initial_action, action)

    @staticmethod
    def _label(text):
        label = Gtk.Label(label=text)
        label.set_xalign(0)
        label.set_line_wrap(True)
        label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        label.set_max_width_chars(64)
        return label

    def _button(self, label, callback):
        button = Gtk.Button(label=label)
        button.set_size_request(-1, 40)
        button.connect("clicked", callback)
        self.action_buttons[label] = button
        return button

    def _current_controller(self) -> str:
        """Same preference as controller-check: the Switch Pro if both are in."""
        for ident in CONTROLLERS:
            if ident in self.controllers:
                return ident
        return ""

    def _offer_fix(self, name):
        """Show the button for one repair, or hide it when there is nothing to fix."""
        self.fix = name
        if name:
            self.fix_button.set_label(FIXES[name][0])
        self.fix_button.set_visible(bool(name))

    def _show_controller_text(self):
        ident = self._current_controller()
        self.hint.set_text(CONTROLLERS[ident]["hint"] if ident else NO_CONTROLLER_HINT)
        self.test_instructions.set_text(CONTROLLERS[ident]["test"] if ident else NO_CONTROLLER_HINT)

    def _watch_controllers(self):
        """Once a second: re-check by itself when a controller comes or goes.

        While something is running the change is left pending, so it is picked
        up as soon as the window is free again.
        """
        if self.busy or not self.get_visible():
            return GLib.SOURCE_CONTINUE
        found = connected_controllers()
        if found != self.controllers:
            self.controllers = found
            self._show_controller_text()
            self.start_action("check")
        return GLib.SOURCE_CONTINUE

    def _initial_action(self, action):
        if not self.close_when_finished:
            self.start_action(action)
        return GLib.SOURCE_REMOVE

    def show_previous_failure(self, log_path, message):
        previous_text = ""
        if log_path:
            previous = Path(log_path).expanduser()
            try:
                with previous.open("rb") as handle:
                    handle.seek(0, os.SEEK_END)
                    size = handle.tell()
                    handle.seek(max(0, size - 100_000))
                    previous_text = handle.read().decode("utf-8", errors="replace")
                self.append_log(f"Previous session: {previous}\n{previous_text}\n")
            except OSError as exc:
                self.append_log(f"Previous log could not be opened: {exc}\n")
        if message:
            self.notice.set_visible(True)
            self.notice.set_text("This is from your last launch.")
            self.append_log(f"Launch message: {message}\n")
            heading, description = result_message("check", 1, previous_text + "\n" + message)
            self.set_status(heading, description, "dialog-information-symbolic")
            self._show_retry(True)
            self._offer_fix(available_fix(previous_text + "\n" + message))

    def _show_retry(self, retry):
        """Offer only what makes sense: fix a problem, pair, or play."""
        self.retry_button.set_visible(retry)
        for name, hidden in (("Play", retry or self.needs_pairing), ("Pair Wii U", retry)):
            self.action_buttons[name].set_no_show_all(hidden)
            self.action_buttons[name].set_visible(not hidden)
        pair_style = self.action_buttons["Pair Wii U"].get_style_context()
        if self.needs_pairing:
            pair_style.add_class("suggested-action")
        else:
            pair_style.remove_class("suggested-action")

    def set_status(self, heading, description, icon="input-gaming-symbolic"):
        self.heading.set_text(heading)
        self.description.set_text(description)
        self.status_icon.set_from_icon_name(icon, Gtk.IconSize.DIALOG)

    def append_log(self, text):
        self.log_buffer.insert(self.log_buffer.get_end_iter(), text)
        return GLib.SOURCE_REMOVE

    def _receive_line(self, action, line):
        self.append_log(line)
        if action == "controller" and line.startswith("Observed "):
            self.controller_progress.set_text(line.strip())
        return GLib.SOURCE_REMOVE

    def _set_busy(self, busy):
        self.busy = busy
        for button in self.action_buttons.values():
            button.set_sensitive(not busy)
        self.spinner.set_visible(busy)
        if busy:
            self.spinner.start()
        else:
            self.spinner.stop()

    def start_action(self, action):
        if self.busy:
            return
        commands = {
            "check": [str(LAUNCHER), "--check"],
            "controller": [str(CONTROLLER_CHECK), "--test", "90"],
            "restore": [str(LAUNCHER), "--restore-wifi"],
            "forget": ["/usr/bin/python3", str(CONFIG_HELPER), "--forget"],
        }
        commands.update({name: fix[2] for name, fix in FIXES.items() if fix[2]})
        if action not in commands:
            raise ValueError(f"Unknown setup action: {action}")
        self.current_action = action
        self._show_retry(False)
        self._offer_fix("")
        self.notice.set_visible(False)
        self.stop_requested.clear()
        self.controller_revealer.set_reveal_child(action == "controller")
        self.controller_progress.set_text("Waiting for your inputs…" if action == "controller" else "")
        if action in FIXES and action != "restore":
            self.set_status(FIXES[action][1], "This may ask for your password.")
        elif action == "controller":
            self.set_status("Testing your controller…", "Exercise the controls below. Live results appear as each input registers.")
        elif action == "forget":
            self.set_status("Forgetting the Wii U…", "")
        elif action == "restore":
            self.set_status("Restoring laptop Wi-Fi…", "Returning the wireless connection to the laptop. This may take a moment.")
        else:
            self.set_status("Checking readiness…", "Checking the controller, Wi-Fi and Vanilla installation. This check keeps your current Wi-Fi connection.")
        self._set_busy(True)
        self.append_log(f"\n--- {action.title()} ---\n")
        threading.Thread(target=self._run_command, args=(action, commands[action]), daemon=True).start()

    def _run_command(self, action, command):
        output = []
        status = 1
        try:
            self.session_log.parent.mkdir(parents=True, exist_ok=True)
            with self.session_log.open("a", encoding="utf-8") as log:
                os.chmod(self.session_log, 0o600)
                log.write(f"\n--- {action.title()} ---\n")
                log.flush()
                process = subprocess.Popen(
                    command, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, errors="replace", bufsize=1, start_new_session=True,
                )
                self.process = process
                if self.stop_requested.is_set():
                    self._terminate_command()
                for line in process.stdout:
                    output.append(line)
                    log.write(line)
                    log.flush()
                    GLib.idle_add(self._receive_line, action, line)
                status = process.wait()
                process.stdout.close()
        except (OSError, subprocess.SubprocessError) as exc:
            line = f"Unable to run this check: {exc}\n"
            output.append(line)
            GLib.idle_add(self.append_log, line)
        finally:
            self.process = None
            GLib.idle_add(self._finish_action, action, status, "".join(output))

    def _finish_action(self, action, status, output):
        self._set_busy(False)
        heading, description = result_message(action, status, output)
        if action == "check" and status == 0:
            self.needs_pairing = "Saved consoles: 0" in output.splitlines()
        self.set_status(heading, description, "emblem-ok-symbolic" if status == 0 else "dialog-information-symbolic")
        self._show_retry(status != 0)
        self._show_controller_text()
        self._offer_fix(available_fix(output) if action in ("check", "game", "controller") else "")
        if action in ("repair", "forget") and status == 0 and not self.close_when_finished:
            self.start_action("check")
        if action == "game":
            self.show()
            self.present()
            # The session may have just paired a console, so look again
            if status == 0 and self.needs_pairing and not self.close_when_finished:
                self.start_action("check")
        if self.close_when_finished:
            self.destroy()
        return GLib.SOURCE_REMOVE

    def launch_game(self, pair):
        if self.busy:
            return
        self._offer_fix("")
        command = [str(LAUNCHER)]
        if pair:
            command.append("--menu")
        self.current_action = "game"
        self.notice.set_visible(False)
        self.stop_requested.clear()
        self.controller_revealer.set_reveal_child(False)
        self.set_status("Session in progress", "Use the GamePad window to play. This window will be ready when the session closes.")
        self._set_busy(True)
        self.hide()
        threading.Thread(target=self._run_command, args=("game", command), daemon=True).start()

    def open_logs(self):
        if self.busy:
            return
        try:
            LOGS.mkdir(parents=True, exist_ok=True)
            Gio.AppInfo.launch_default_for_uri(LOGS.as_uri(), None)
        except (OSError, GLib.Error) as exc:
            self.append_log(f"Could not open the logs folder: {exc}\n")
            self.set_status("Logs are shown below", "The file manager could not open. Expand Details and log to read this session’s results.")
            self.details.set_expanded(True)

    def confirm_forget(self):
        """Ask first: afterwards, playing needs a new pairing at the console."""
        if self.busy:
            return
        dialog = Gtk.MessageDialog(
            transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.NONE, text="Forget the saved Wii U?",
        )
        dialog.format_secondary_text(
            "This laptop will no longer connect to it. To play there again, pair again at the console."
        )
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("Forget", Gtk.ResponseType.ACCEPT)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        answer = dialog.run()
        dialog.destroy()
        if answer == Gtk.ResponseType.ACCEPT:
            self.start_action("forget")

    def show_pairing_help(self):
        dialog = Gtk.MessageDialog(
            transient_for=self, modal=True, message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.CLOSE, text="Pair with the Wii U",
        )
        dialog.format_secondary_text(
            "Ask staff for permission, then turn on the Wii U and its TV.\n\n"
            "Press the console’s SYNC button twice. Choose Pair Wii U here, then Sync in the GamePad window. "
            "Enter the TV’s four symbols from left to right.\n\n"
            "Keep the laptop near the console with its lid open. Normal Wi-Fi pauses while you play. "
            "After pairing once, choose Play to reconnect.\n\n"
            "Switch Pro: drag on the laptop touchpad to touch the screen. Esc opens the menu.\n"
            "DualSense: rest a finger on its pad to aim, press down to touch. Mute opens the menu.\n\n"
            "Touch only reaches the Wii U while the menu is closed. F11 toggles fullscreen."
        )
        dialog.run()
        dialog.destroy()

    def _terminate_command(self):
        process = self.process
        if process is not None:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass

    def on_close(self, *_):
        if not self.busy:
            return False
        if self.current_action == "game":
            self.hide()
            return True
        self.close_when_finished = True
        self.set_status("Finishing this check…", "This window will close when the current action finishes.")
        if self.current_action not in ("restore", "forget", *FIXES):
            self.stop_requested.set()
            self._terminate_command()
        return True

    def _stop_watching(self, *_):
        if self.hotplug_timer:
            GLib.source_remove(self.hotplug_timer)
            self.hotplug_timer = None

    @staticmethod
    def on_destroy(*_):
        if Gtk.main_level():
            Gtk.main_quit()
