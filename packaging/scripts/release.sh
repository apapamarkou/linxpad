#!/usr/bin/env bash
# Non-interactive release script — for CI use.
# Runs pre-flight checks then builds ALL packages for ALL configured versions.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SCRIPTS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONF="$REPO_ROOT/packaging/distro-versions.conf"
VERSION="$(grep '^version' "$REPO_ROOT/pyproject.toml" | head -1 | sed 's/.*= *"\(.*\)"/\1/')"
OUTPUT="$REPO_ROOT/packaging/output"

RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; CYAN='\033[0;36m'; NC='\033[0m'

header() { echo -e "\n${CYAN}══════════════════════════════════════${NC}"; echo -e "${CYAN}  $1${NC}"; echo -e "${CYAN}══════════════════════════════════════${NC}"; }
ok()     { echo -e "${GREEN}✓ $1${NC}"; }
warn()   { echo -e "${YELLOW}⚠ $1${NC}"; }
fail()   { echo -e "${RED}✗ $1${NC}"; }

# shellcheck source=check-version.sh
source "$SCRIPTS/check-version.sh"
# shellcheck source=release-lib.sh
source "$SCRIPTS/release-lib.sh"

# Read comma-separated versions from conf
conf_versions() { grep "^$1=" "$CONF" | cut -d= -f2 | tr ',' ' '; }

header "LinxPad Release — v$VERSION (CI)"

check_version "$VERSION" || exit 1

# ── Pre-flight checks ─────────────────────────────────────────────────────
header "Pre-flight checks"

echo "→ Lint"
ruff check src/ tests/ && black --check src/ tests/ && ok "Lint passed" || { fail "Lint failed"; exit 1; }

echo "→ Tests"
export QT_QPA_PLATFORM=offscreen
pytest tests/ -q && ok "Tests passed" || { fail "Tests failed"; exit 1; }

echo "→ Git status"
if [ -n "$(git -C "$REPO_ROOT" status --porcelain)" ]; then
    fail "Uncommitted changes — commit before releasing"
    exit 1
fi
ok "Working tree clean"

mkdir -p "$OUTPUT"

# ── Build all packages ────────────────────────────────────────────────────
run() {
    local label="$1"; shift
    header "Building: $label"
    local rc=0
    bash "$@" || rc=$?
    record_result "$label" "$rc"
}

run "Source tarball"  "$SCRIPTS/build-src-tarball.sh"
run "Binary tarball"  "$SCRIPTS/build-tarball.sh"
run "Arch PKGBUILD"   "$SCRIPTS/build-arch-pkgbuild.sh"
run "AppImage"        "$SCRIPTS/build-appimage.sh"

for ver in $(conf_versions "opensuse-versions"); do
    run "openSUSE $ver RPM" "$SCRIPTS/build-opensuse-rpm.sh" "$ver"
done

for ver in $(conf_versions "fedora-versions"); do
    run "Fedora $ver RPM" "$SCRIPTS/build-fedora-rpm.sh" "$ver"
done

for ver in $(conf_versions "debian-versions"); do
    run "Debian $ver .deb" "$SCRIPTS/build-deb.sh" "$ver"
done

for ver in $(conf_versions "ubuntu-versions"); do
    run "Ubuntu $ver .deb" "$SCRIPTS/build-deb.sh" "$ver"
done

# ── Test packages ────────────────────────────────────────────────────────
rc=0
bash "$SCRIPTS/test-packages.sh" || rc=$?
record_result "Package tests" "$rc"

# ── Summary ───────────────────────────────────────────────────────────────
header "Output"
ls -lh "$OUTPUT"/ 2>/dev/null || warn "No output files found"
finish_release || exit 1
ok "Release v$VERSION complete"
