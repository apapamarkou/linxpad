#!/usr/bin/env bash
# Boot a disposable Mint overlay, sync the working tree, launch linxpad. Overlay is deleted on exit.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"; . "$here/common.sh"
repo="$(cd "$here/../.." && pwd)"
BASE="$VM_DIR/base-mint-cinnamon.qcow2"
[ -r "$BASE" ] || { echo "No base image; run mint-prepare.sh first"; exit 1; }
overlay="$(mktemp --suffix=.qcow2 -p "${TMPDIR:-/tmp}" linxpad-mint-XXXX)"
qemu-img create -q -f qcow2 -b "$BASE" -F qcow2 "$overlay"
"${qemu_common[@]}" -drive file="$overlay",if=virtio &
qpid=$!
trap 'kill "$qpid" 2>/dev/null || true; wait "$qpid" 2>/dev/null || true; rm -f "$overlay"' EXIT

echo ">> Waiting for SSH..."
until vm_ssh true 2>/dev/null; do kill -0 "$qpid" 2>/dev/null || exit 1; sleep 2; done
rsync -a --delete --exclude .git --exclude htmlcov --exclude '__pycache__' --exclude packaging/output \
  -e "ssh ${SSH_OPTS[*]}" "$repo/src" "$repo/packaging/specs" "$VM_USER@127.0.0.1:/home/$VM_USER/linxpad/"
echo ">> Launching linxpad in the guest session"
vm_ssh 'until pgrep -u $USER cinnamon >/dev/null; do sleep 2; done; sleep 3
  cd ~/linxpad && DISPLAY=:0 PYTHONPATH=src nohup python3 -m linxpad.main >~/linxpad.log 2>&1 &' || true
[ "${1:-}" = "--shell" ] && vm_ssh
wait "$qpid" || true
