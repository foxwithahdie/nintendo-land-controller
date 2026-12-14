#!/usr/bin/env bash
# Build from source and add Nintendo Land to your app menu. (If your system has
# a package on the releases page, installing that is quicker.)
# Safe to run again. Asks for your password only to install libraries, allow
# access to the controllers and, optionally, apply the DualSense pointer fix.
#
#   ./install.sh               full install
#   ./install.sh --build-only  only download, patch and build (no sudo, no menu)
#   ./install.sh --no-packages you installed the libraries yourself
set -euo pipefail
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
BUILD_ONLY=0
PACKAGES=1
case ${1:-} in
    '') ;;
    --build-only) BUILD_ONLY=1; PACKAGES=0 ;;
    --no-packages) PACKAGES=0 ;;
    *) echo "Usage: $0 [--build-only|--no-packages]" >&2; exit 2 ;;
esac
step() { printf '\n== %s\n' "$*"; }

if (( EUID == 0 )); then
    echo 'Run this as your normal user, not with sudo.' >&2
    exit 1
fi

if (( PACKAGES )); then
    step 'Installing packages'
    "$ROOT/scripts/install-dependencies" --install
fi

step 'Getting Vanilla'
"$ROOT/scripts/fetch-vanilla"

step 'Building (a few minutes the first time)'
cmake -S "$ROOT" -B "$ROOT/build" -DCMAKE_BUILD_TYPE=Release
cmake --build "$ROOT/build" --parallel

if (( ! BUILD_ONLY )); then
    step 'Allowing access to the controllers'
    "$ROOT/scripts/setup-controller-access"
    step 'Adding to the app menu'
    "$ROOT/scripts/install-user-launcher"
    if [[ -t 0 ]]; then
        read -rp 'Using a DualSense? Stop its touchpad moving the desktop pointer (needs sudo) [y/N] ' answer
        [[ $answer == [yY]* ]] && "$ROOT/scripts/fix-dualsense-pointer"
    fi
fi

step 'Done'
(( BUILD_ONLY )) || echo 'Open "Nintendo Land" from your app menu.'
