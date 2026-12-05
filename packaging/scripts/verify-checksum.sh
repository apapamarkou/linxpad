#!/usr/bin/env bash
# Sourceable helper: verify_checksum <file> <expected-sha256>
# Returns 0 on match; prints an error and returns 1 on mismatch or missing file.

verify_checksum() {
    local file="${1:-}" expected="${2:-}"
    if [ -z "$file" ] || [ -z "$expected" ]; then
        echo "✗ verify_checksum: usage: verify_checksum <file> <sha256>" >&2
        return 1
    fi
    if [ ! -f "$file" ]; then
        echo "✗ verify_checksum: file not found: $file" >&2
        return 1
    fi
    if ! echo "${expected}  ${file}" | sha256sum -c - >/dev/null 2>&1; then
        echo "✗ checksum mismatch for $file (expected $expected)" >&2
        return 1
    fi
    return 0
}
