#!/usr/bin/env bash
# Sourceable helper: check_version <pyproject-version>
# Compares against packaging/debian/changelog (top entry) and
# packaging/specs/linxpad.spec (Version: and latest %changelog entry).
# Requires REPO_ROOT. Returns 1 on mismatch. Never exits.

if ! declare -F fail >/dev/null; then
    fail() { echo "✗ $1" >&2; }
fi

check_version() {
    local pv="$1"
    local changelog="$REPO_ROOT/packaging/debian/changelog"
    local spec="$REPO_ROOT/packaging/specs/linxpad.spec"
    local deb_v spec_v spec_cl_v

    deb_v="$(dpkg-parsechangelog -l"$changelog" -S Version 2>/dev/null \
             || head -1 "$changelog" | sed -E 's/.*\(([^)]+)\).*/\1/')"
    if [[ "$deb_v" != "$pv" ]]; then
        fail "Version mismatch: pyproject.toml=$pv debian/changelog=$deb_v"
        return 1
    fi

    spec_v="$(grep -m1 '^Version:' "$spec" | awk '{print $2}')"
    if [[ "$spec_v" != "$pv" ]]; then
        fail "Version mismatch: pyproject.toml=$pv linxpad.spec=$spec_v"
        return 1
    fi

    spec_cl_v="$(awk '/^%changelog/{f=1;next} f && /^\*/{print $NF; exit}' "$spec")"
    if [[ "$spec_cl_v" != "$pv" ]]; then
        fail "Version mismatch: pyproject.toml=$pv linxpad.spec %changelog=$spec_cl_v"
        return 1
    fi
    return 0
}
