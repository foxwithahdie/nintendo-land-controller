# Manual checks

These open the real app on your desktop, so they are not part of `ctest`. Close
Nintendo Land first. The search and single-instance checks are specific to the
Pop!_OS (COSMIC) launcher.

```sh
/usr/bin/python3 tests/manual/test_native_lifecycle.py  # needs a controller and no saved console
/usr/bin/python3 tests/manual/test_native_singleton.py
```
