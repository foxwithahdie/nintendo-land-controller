# Patches to Vanilla

These apply to [Vanilla](https://github.com/vanilla-wiiu/vanilla) commit
`9f205694e2f940278ae335adb370c8b660aa7195`, in the order below.
`scripts/fetch-vanilla` applies them for you.

## sync-cancel-wifi.patch

Cancelling a sync left the network helper running, so it kept hold of Wi-Fi.
Cancel, Back and dismissing a sync error now stop the helper before returning to
the main menu. Checked by `tests/test_sync_cancel.c`.

## window-title.patch

Lets the launcher name the game window through SDL's `SDL_APP_NAME`.

## dualsense.patch

- `gui/ui/ui_sdl_pointer.h` (new): the on-screen pointing hand and its press animation.
- `gui/ui/ui_sdl_pad.h` (new): maps the controller touchpad to the touch screen.
  Checked by `tests/test_touchpad.c`.
- `gui/ui/ui_sdl.c`: reads touchpad events and draws the pointer; moves the
  PlayStation face buttons to GamePad positions; makes Mute open the menu in
  game (ignored on the main menu, where it would quit); releases touches on
  unplug or menu changes; honours `VANILLA_CONTROLLER=vvvv:pppp`.
