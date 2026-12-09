#!/usr/bin/env bash
# Test Arch PKGBUILD / .pkg.tar.zst installation.
# Usage: test-arch-pkg.sh <pkg-file>
set -euo pipefail

PKG_FILE="${1:-}"

[[ -f "$PKG_FILE" ]] || { echo "✗ Package not found: $PKG_FILE"; exit 1; }
command -v docker >/dev/null 2>&1 || { echo "⚠ docker not found — skipping"; exit 2; }

# Convert to absolute path for Docker
PKG_FILE="$(cd "$(dirname "$PKG_FILE")" && pwd)/$(basename "$PKG_FILE")"
PKG_NAME="$(basename "$PKG_FILE")"

echo "→ Testing $PKG_NAME on Arch Linux"
echo "→ Pulling Docker image: archlinux:latest"
docker pull archlinux:latest

docker run --rm \
    -v "$PKG_FILE:/tmp/$PKG_NAME:ro" \
    archlinux:latest \
    bash -euo pipefail -c "
        pacman -Syu --noconfirm 2>&1 | tail -3
        pacman -U --noconfirm /tmp/$PKG_NAME 2>&1 | tail -5
        echo '→ Verifying installation'
        pacman -Q linxpad
        python3 -c 'import linxpad; print(\"linxpad import OK\")'
        test -f /usr/bin/linxpad && echo 'linxpad binary OK'
        test -f /usr/share/applications/linxpad.desktop && echo 'desktop file OK'
        test -f /usr/share/icons/hicolor/256x256/apps/linxpad.png && echo 'icon OK'
        command -v gtk-launch || { echo 'gtk-launch missing'; exit 1; }
        echo 'All checks passed'
    "
echo "✓ $PKG_NAME on Arch Linux — OK"
