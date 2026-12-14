# How it fits together

```
app window  ──runs──>  nintendo-land (launcher)  ──runs──>  vanilla  ──pkexec──>  vanilla-pipe
(Python, GTK)          checks, starts, restores             the GamePad           Wi-Fi, as root
                              │
                              └──>  controller-check (C, SDL2)
```

- **The app window** never touches Wi-Fi itself. It runs the launcher and the
  controller check, reads their output, and shows a sentence and a button.
- **The launcher** is the only thing that starts a session. It takes a lock,
  checks the computer, starts Vanilla, and returns Wi-Fi to NetworkManager when
  Vanilla exits, however it exits.
- **Vanilla** is the upstream GamePad client, at a pinned commit with
  [our patches](../patches/README.md). `vanilla-pipe` is its helper that takes
  over the Wi-Fi interface.

## Layout

| Path                   | What it is                                             |
| ---------------------- | ------------------------------------------------------ |
| `nintendo-land`        | The launcher, and the command you run                  |
| `app/nintendo_land/`   | The app                                                |
| `src/`                 | `controller-check`                                     |
| `data/`                | Controller list, icon, desktop entry                   |
| `patches/`             | Changes to Vanilla                                     |
| `cmake/`               | Controller table generation, install and packaging     |
| `scripts/`             | Building, installing and releasing                     |
| `tests/`               | Automated tests; `tests/manual/` needs a real desktop  |
| `vanilla/`             | Downloaded by `scripts/fetch-vanilla`, not committed   |

Inside `app/nintendo_land/`:

| Module           | Responsibility                                |
| ---------------- | --------------------------------------------- |
| `application.py` | Command line, one window per session          |
| `window.py`      | Widgets and running commands                  |
| `messages.py`    | Command output to words people read           |
| `fixes.py`       | One-click repairs                             |
| `controllers.py` | Which controllers are supported and plugged in |
| `config.py`      | Vanilla's saved settings (also run by the launcher) |
| `paths.py`       | Where files are                               |

## The text protocol

The launcher and `controller-check` talk to the app in plain lines. Changing
this wording changes behavior, so update `messages.py`, `fixes.py` and the tests
together.

| Line                        | Meaning                                  |
| --------------------------- | ---------------------------------------- |
| `CONTROLLER: vvvv:pppp Name` | The controller that will be used        |
| `FAIL: … Fix: …`, `FIX: …`  | Not ready, with what to do               |
| `WARN: …`                   | Usable, but worth telling the person     |
| `Saved consoles: N`         | Whether to offer pairing or playing      |

## Two layouts

The same files run from a checkout and from a package. A checkout is recognised
by its `CMakeLists.txt`.

| Part             | Source checkout          | Installed (`/usr/lib/nintendo-land`) |
| ---------------- | ------------------------ | ------------------------------------ |
| Vanilla          | `vanilla/build/`         | `vanilla/`                           |
| Controller check | `build/bin/`             | `bin/`                               |

Logs and the session lock always go to `~/.local/state/nintendo-land`.

## Privileges

The app runs as you. Root is used in only two places, both through the system's
own password window: `vanilla-pipe`, and the one-click udev fixes, whose text is
fixed in `fixes.py`. In a package, `vanilla-pipe` is owned by root. In a source
install it sits in your own folder, so never enable a password skip for it.
