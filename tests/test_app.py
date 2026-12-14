#!/usr/bin/python3
"""App window checks with all subprocesses mocked; no Wi-Fi or controller use."""
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
STATE = tempfile.TemporaryDirectory()
os.environ["XDG_STATE_HOME"] = STATE.name

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

if not Gtk.init_check()[0]:
    print("SKIP: no display (run under xvfb-run to include these tests)")
    raise SystemExit(77)

from nintendo_land import application, controllers, fixes, messages, paths, window


def drain_gtk():
    while Gtk.events_pending():
        Gtk.main_iteration_do(False)


class SetupWindowTest(unittest.TestCase):
    def setUp(self):
        self.window = window.SetupWindow(autorun=False)
        drain_gtk()

    def tearDown(self):
        self.window.destroy()
        drain_gtk()

    def test_actions_exist_and_idle_constructor_does_not_start_work(self):
        self.assertEqual(set(self.window.action_buttons), {
            "Play", "Pair Wii U", "Check again", "Test controller", "Pairing help", "Restore Wi-Fi", "Forget saved Wii U…", "Open logs"
        })
        self.assertFalse(self.window.busy)
        self.assertIsNone(self.window.process)

    def test_check_is_serialized_and_does_not_restore_wifi(self):
        with mock.patch.object(window.threading, "Thread") as thread:
            self.window.start_action("check")
            self.window.start_action("restore")
            thread.assert_called_once()
            self.assertEqual(thread.call_args.kwargs["args"], ("check", [str(ROOT / "nintendo-land"), "--check"]))
            self.assertTrue(self.window.busy)
            self.assertTrue(all(not button.get_sensitive() for button in self.window.action_buttons.values()))
        self.window._finish_action("check", 0, "Readiness check passed.")
        self.assertEqual(self.window.heading.get_text(), "Ready to play")
        self.assertTrue(all(button.get_sensitive() for button in self.window.action_buttons.values()))

    def test_controller_instructions_and_bounded_command(self):
        with mock.patch.object(window.threading, "Thread") as thread:
            self.window.start_action("controller")
            self.assertEqual(thread.call_args.kwargs["args"], ("controller", [str(ROOT / "build/bin/controller-check"), "--test", "90"]))
        self.assertTrue(self.window.controller_revealer.get_reveal_child())
        self.assertEqual(set(controllers.CONTROLLERS), {"057e:2009", "054c:0ce6"})

    def test_plugging_in_a_controller_rechecks_and_updates_the_hint(self):
        self.window.controllers = ()
        with mock.patch.object(window, "connected_controllers", return_value=("054c:0ce6",)), \
                mock.patch.object(self.window, "start_action") as start:
            self.window._watch_controllers()
            self.window._watch_controllers()
        start.assert_called_once_with("check")
        self.assertIn("press down to touch", self.window.hint.get_text())

    def test_change_during_a_session_is_checked_afterwards(self):
        self.window.controllers = ()
        with mock.patch.object(window, "connected_controllers", return_value=("057e:2009",)), \
                mock.patch.object(self.window, "start_action") as start:
            self.window.busy = True
            self.window._watch_controllers()
            start.assert_not_called()
            self.window.busy = False
            self.window._watch_controllers()
        start.assert_called_once_with("check")

    def test_ready_message_names_the_detected_controller(self):
        heading, text = messages.result_message("check", 0, "CONTROLLER: 054c:0ce6 DualSense\nSaved consoles: 0\n")
        self.assertEqual(heading, "Ready to pair")
        self.assertTrue(text.startswith("DualSense connected."))

    def test_unpaired_shows_pair_as_the_only_start_button(self):
        self.window._finish_action("check", 0, "Saved consoles: 0\n")
        self.assertFalse(self.window.action_buttons["Play"].get_visible())
        self.assertTrue(self.window.action_buttons["Pair Wii U"].get_visible())
        self.window._finish_action("check", 0, "Saved consoles: 1\n")
        self.assertTrue(self.window.action_buttons["Play"].get_visible())

    def test_pointer_warning_offers_a_button_not_a_command(self):
        self.window._finish_action("check", 0, "WARN: the DualSense touchpad also moves the laptop pointer.\n")
        self.assertTrue(self.window.fix_button.get_visible())
        self.assertEqual(self.window.fix_button.get_label(), "Fix pointer")
        with mock.patch.object(window.threading, "Thread") as thread:
            self.window.fix_button.clicked()
        name, command = thread.call_args.kwargs["args"]
        self.assertEqual((name, command[0]), ("pointer", "pkexec"))
        self.assertFalse(self.window.fix_button.get_visible())

    def test_clean_check_has_no_fix_button_and_cancel_is_explained(self):
        self.window._finish_action("check", 0, "Readiness check passed.\n")
        self.assertFalse(self.window.fix_button.get_visible())
        self.assertEqual(messages.result_message("pointer", 126, "")[0], "Nothing changed")

    def test_forget_runs_only_the_config_helper(self):
        with mock.patch.object(window.threading, "Thread") as thread:
            self.window.start_action("forget")
        name, command = thread.call_args.kwargs["args"]
        self.assertEqual((name, command[-1]), ("forget", "--forget"))

    def test_explicit_restore_action_only(self):
        with mock.patch.object(window.threading, "Thread") as thread:
            self.window.start_action("restore")
            self.assertEqual(thread.call_args.kwargs["args"], ("restore", [str(ROOT / "nintendo-land"), "--restore-wifi"]))

    def test_game_launch_is_detached(self):
        with mock.patch.object(window.threading, "Thread") as thread:
            self.window.launch_game(False)
        self.assertEqual(thread.call_args.kwargs["args"], ("game", [str(ROOT / "nintendo-land")]))
        self.assertTrue(self.window.busy)
        self.assertFalse(self.window.get_visible())
        self.window._finish_action("game", 0, "Session ended (status 0).")
        self.assertTrue(self.window.get_visible())
        self.assertFalse(self.window.busy)
        self.assertEqual(self.window.heading.get_text(), "Session closed")

    def test_pairing_launch_has_menu_override(self):
        with mock.patch.object(window.threading, "Thread") as thread:
            self.window.launch_game(True)
        self.assertEqual(thread.call_args.kwargs["args"], ("game", [str(ROOT / "nintendo-land"), "--menu"]))

    def test_game_cannot_start_a_second_session(self):
        with mock.patch.object(window.threading, "Thread") as thread:
            self.window.launch_game(False)
            self.window.launch_game(True)
            self.window.start_action("restore")
        thread.assert_called_once()

    def test_zero_saved_consoles_reports_pairing_not_connectivity(self):
        self.assertEqual(messages.result_message("check", 0, "Saved consoles: 0\nReadiness check passed.\n")[0], "Ready to pair")

    def test_repeated_application_activation_reuses_one_window(self):
        app = application.NintendoLandApplication()
        self.assertEqual(app.get_application_id(), paths.APPLICATION_ID)
        command_line = mock.Mock()
        command_line.get_options_dict.return_value = GLib.VariantDict.new(None)
        with mock.patch.object(application, "SetupWindow") as window_class:
            window_class.return_value.busy = False
            app.do_command_line(command_line)
            app.do_command_line(command_line)
        window_class.assert_called_once()
        self.assertEqual(window_class.return_value.present.call_count, 2)
        window_class.return_value.start_action.assert_not_called()

    def test_previous_failure_stays_until_user_action(self):
        self.window.destroy()
        fixture = Path(STATE.name) / "missing-controller.log"
        fixture.parent.mkdir(parents=True, exist_ok=True)
        fixture.write_text("FAIL: no supported controller on USB (Switch 1 Pro Controller or DualSense). Fix: plug in a USB data cable.\n")
        with mock.patch.object(window.GLib, "timeout_add") as timeout:
            self.window = window.SetupWindow(log_path=fixture, message="Readiness needs attention.")
            timeout.assert_not_called()
        self.assertEqual(self.window.heading.get_text(), "Plug in a controller")
        self.assertFalse(self.window.busy)

    def test_passing_controller_does_not_hide_config_or_build_failure(self):
        controller_pass = "PASS: USB controller, SDL button/stick/trigger mapping, gyro and accelerometer are available.\n"
        self.assertEqual(messages.result_message("check", 1, controller_pass + "FIX: Vanilla config could not be read.")[0], "Saved settings need attention")
        self.assertEqual(messages.result_message("check", 1, "FIX: Vanilla binaries are missing. Run: cmake...\n" + controller_pass)[0], "The app needs repair")
        self.assertEqual(messages.result_message("check", 1, "FAIL: SDL cannot enable gyro.")[0], "Controller needs attention")

    def test_worker_collects_output_and_result_without_blocking_ui(self):
        self.window._set_busy(True)
        self.window.session_log = Path(STATE.name) / "worker.log"
        process = mock.Mock(stdout=io.StringIO("Readiness check passed.\n"))
        process.wait.return_value = 0
        with mock.patch.object(window.subprocess, "Popen", return_value=process):
            self.window._run_command("check", ["mocked-readiness-check"])
        drain_gtk()
        self.assertFalse(self.window.busy)
        self.assertEqual(self.window.heading.get_text(), "Ready to play")


if __name__ == "__main__":
    unittest.main()
