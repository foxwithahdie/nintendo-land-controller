# Adding a controller

A controller needs motion sensors, since several Nintendo Land games use tilt.

1. Find its USB ID with `lsusb`, for example `054c:09cc`.
2. Add an entry to [`data/controllers.json`](../data/controllers.json):

   | Field   | Meaning                                                        |
   | ------- | -------------------------------------------------------------- |
   | `id`    | USB ID, lower case                                             |
   | `name`  | What people call it                                            |
   | `style` | `nintendo`, or `playstation` (PS button names, touchpad, Mute) |
   | `hint`  | One line shown in the app: how to touch and open the menu      |
   | `test`  | Instructions for the input test                                |

   The controller check, the app and the access rule are all generated from
   this file. Order matters: the first one plugged in wins.
3. If it has a touchpad, or its face buttons sit somewhere else, look at
   `is_playstation` in Vanilla's `gui/ui/ui_sdl.c` and update
   `patches/dualsense.patch` (see [development](development.md)).
4. If it fits neither style, extend `button_label()` in
   `src/controller_check.c`.
5. Rebuild, then run `./nintendo-land --controller-test` and `ctest --preset
   release`. `tests/test_app.py` lists the supported IDs; add yours.

Please say in your pull request whether you tried it against a real Wii U.
