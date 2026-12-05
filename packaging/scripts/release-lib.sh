#!/usr/bin/env bash
# Sourceable FAILED accounting for release.sh (requires ok/warn/fail helpers).

FAILED=()

# record_result <label> <rc>: 0 = ok, 2 = skipped, anything else = failure.
record_result() {
    local label="$1" rc="$2"
    if   [[ $rc -eq 0 ]]; then ok "$label done"
    elif [[ $rc -eq 2 ]]; then warn "$label skipped — tool not available on this host"
    else fail "$label failed"; FAILED+=("$label")
    fi
}

# finish_release: prints summary and returns 1 if any step failed.
finish_release() {
    if ((${#FAILED[@]} > 0)); then
        fail "Release failed (${#FAILED[@]} step(s)):"
        local f
        for f in "${FAILED[@]}"; do fail "  - $f"; done
        return 1
    fi
}
