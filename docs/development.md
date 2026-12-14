# Development

```sh
scripts/install-dependencies --install   # once
scripts/fetch-vanilla                    # download Vanilla and apply the patches
cmake --preset release
cmake --build --preset release
ctest --preset release
./nintendo-land --setup                  # run your checkout
```

The tests need no controller, console or root, and never change networking. The
app window test needs a display; without one it is skipped (use `xvfb-run`).

## Changing Vanilla

Edit the files in `vanilla/`, rebuild, then update the matching file in
`patches/`. The patches apply in the order listed in `scripts/fetch-vanilla`, so
a diff must be taken against the state left by the patches before it. Check with
a fresh checkout:

```sh
mv vanilla vanilla.old && scripts/fetch-vanilla
```

## Packages

`scripts/build-package` writes a `.deb` or `.rpm` for the system it runs on into
`dist/`. Build releases in a clean container, so nothing from your computer
leaks in:

```sh
docker run --rm -v "$PWD:/src" -w /src ubuntu:24.04 scripts/release-build
docker run --rm -v "$PWD:/src" -w /src fedora:latest scripts/release-build
```

These run as root, so the files they create belong to root.

## Releasing

1. Set the version in `CMakeLists.txt`.
2. Tag it and push the tag: `git tag v0.1.0 && git push origin v0.1.0`.

The [release workflow](../.github/workflows/release.yml) builds both packages and
the matching source archive, and creates a **draft** release. Install a package
on a real computer, then publish the draft.
