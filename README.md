# Nintendo Land for Linux

Use a Linux computer as a Wii U GamePad, with a Switch Pro Controller or a
DualSense, so you can play Nintendo Land on a console that has no GamePad. No
extra Wi-Fi adapter needed.

The GamePad itself is [Vanilla][vanilla]. This project adds a small app around
it (readiness checks, one-click play, Wi-Fi recovery), DualSense touchpad
support, and installable packages.

Pairing and playing have been tried on a real Wii U with a DualSense. The Switch
Pro Controller has been tested on the computer, but not yet against a console.

![The app, ready to pair with a DualSense connected](docs/app.png)

## Install

### From a package

Download the file for your system from the [latest release][releases].

| System        | File              | Install with                     |
| ------------- | ----------------- | -------------------------------- |
| Ubuntu 24.04, Pop!_OS 24.04 | `…-ubuntu24.04-x86_64.deb` | `sudo apt install ./nintendo-land-*.deb` |
| Fedora        | `…-fedoraNN-x86_64.rpm` | `sudo dnf install ./nintendo-land-*.rpm` |

Then open **Nintendo Land** from your app menu. A package is built for one
distribution release; on anything else, build from source.

### From source

```sh
git clone https://github.com/foxwithahdie/nintendo-land-controller.git
cd nintendo-land-controller
./install.sh
```

The installer adds the libraries it needs (with `apt`, `dnf` or `pacman`),
downloads and builds Vanilla, lets you read the controller, and adds **Nintendo
Land** to your app menu. Running it again is safe. If you move the folder
afterwards, run `scripts/install-user-launcher` again.

## Requirements

- A 64-bit Intel or AMD PC running Linux with a desktop and NetworkManager
- Built-in Wi-Fi with 5 GHz that is on
  [Vanilla's compatibility list][vanilla-wifi]
- A Switch Pro Controller (the first Switch) or a DualSense, and a USB **data**
  cable
- A Wii U you have permission to pair with

### Wi-Fi

This is the part that most often decides whether it works.

| Wi-Fi card                               | Status                         |
| ---------------------------------------- | ------------------------------ |
| Intel AX211                              | Used to play on a real console |
| Intel AX200, AX201, AX210, 8265, 9260    | Listed as working by Vanilla   |
| MediaTek MT7921, several Realtek cards   | Listed as working by Vanilla   |
| MediaTek MT7922 (also sold as AMD RZ616) | **Listed as not working**      |
| Anything without 5 GHz                   | Will not work                  |

[Vanilla's list][vanilla-wifi] is the up to date one.

### Linux versions

| System                     | Status                                      |
| -------------------------- | ------------------------------------------- |
| Pop!_OS 24.04              | Used to play on a real console              |
| Ubuntu 24.04               | Builds and installs in a container          |
| Fedora 45                  | Builds and installs in a container          |
| Arch Linux (December 2026) | Source build tried in a container           |

A container does not test controllers or Wi-Fi, so please report how it goes.
Read-only systems such as SteamOS, Bazzite and Silverblue are not supported.

## Pairing (once)

1. Plug in your controller and open **Nintendo Land**.
2. Turn on the Wii U and press its SYNC button twice. Four symbols appear on the
   TV ([Nintendo's guide][sync]).
3. Choose **Pair Wii U**, then **Sync**, and pick the same four symbols from left
   to right.

After that, choose **Play**.

While you play, your computer's Wi-Fi is talking to the Wii U, so you have no
Wi-Fi internet until you quit. It reconnects by itself. If you are asked for
your password, leave **Remember** unchecked.

To unpair, choose **Forget saved Wii U** from the app's menu. Nothing on the
console needs to change.

## Controls

| Wii U         | Switch Pro Controller       | DualSense                          |
| ------------- | --------------------------- | ---------------------------------- |
| Touch screen  | Drag on the laptop touchpad | Press down on the controller's pad |
| A / B / X / Y | A / B / X / Y               | Circle / Cross / Triangle / Square |
| - / + / Home  | - / + / Home                | Create / Options / PS              |
| Motion        | Tilt the controller         | Tilt the controller                |
| TV            | Capture                     | none                               |
| Open the menu | <kbd>Esc</kbd>              | Mute button                        |

On the DualSense, rest a finger on the pad to see where you are pointing, press
down to touch, and slide while pressed to drag. Touch works while the menu is
closed. <kbd>F11</kbd> toggles fullscreen. With both controllers plugged in, the
Switch Pro Controller is used.

Both controllers must be on USB. Bluetooth, DualSense Edge, DualShock 4, Switch 2
and Xbox controllers are not supported yet, and adaptive triggers are not used.
[Adding a controller](docs/adding-a-controller.md) is a small change.

## Troubleshooting

When the app finds something it can repair, it shows a button for it.

| Problem                               | What to do                                               |
| ------------------------------------- | -------------------------------------------------------- |
| "Plug in a controller"                | Use a data cable; some cables only charge                |
| "Quit Steam completely"               | Choose Steam > Exit, not just close the window           |
| DualSense pad moves the mouse pointer | In the app, choose **Fix pointer**, then replug          |
| Wi-Fi did not come back               | In the app's menu, choose **Restore Wi-Fi**              |
| Anything else                         | Choose **Open logs**; see [Vanilla's wiki][vanilla-wiki] |

Logs are kept in `~/.local/state/nintendo-land/logs`. They can contain your
network's name, so check them before sharing.

## Uninstall

A package: `sudo apt remove nintendo-land` or `sudo dnf remove nintendo-land`.

A source install:

```sh
rm ~/.local/bin/nintendo-land
rm ~/.local/share/applications/io.github.foxwithahdie.NintendoLand.desktop
sudo rm /etc/udev/rules.d/70-nintendo-land-controllers.rules
```

and then delete the folder. If you used **Fix pointer**, also remove
`/etc/udev/rules.d/72-dualsense-touchpad.rules`. Saved pairings are in
`~/.local/share/Vanilla`.

## Contributing

See [how it fits together](docs/architecture.md),
[development](docs/development.md) and
[adding a controller](docs/adding-a-controller.md). Reports from other hardware
and distributions are welcome.

## License

GPL-2.0, the same as Vanilla. See [LICENSE](./LICENSE).

This is a fan project. It is not affiliated with or endorsed by Nintendo or Sony.

[releases]: https://github.com/foxwithahdie/nintendo-land-controller/releases/latest
[sync]: https://en-americas-support.nintendo.com/app/answers/detail/a_id/1131/~/how-to-sync-a-wii-u-gamepad-with-a-wii-u-console
[vanilla]: https://github.com/vanilla-wiiu/vanilla
[vanilla-wifi]: https://github.com/vanilla-wiiu/vanilla/wiki/Wireless-Compatibility
[vanilla-wiki]: https://github.com/vanilla-wiiu/vanilla/wiki
