#!/usr/bin/env bash
# One-time: build the Mint Cinnamon base image.
# Usage: mint-prepare.sh install <iso>   # boot installer, install by hand (user: tester)
#        mint-prepare.sh provision       # boot installed disk, bake SSH/autologin/deps, shut down
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"; . "$here/common.sh"
BASE="$VM_DIR/base-mint-cinnamon.qcow2"
mkdir -p "$VM_DIR"

case "${1:-}" in
install)
  iso="${2:?path to Mint ISO}"
  [ -e "$BASE" ] && { echo "$BASE exists; remove it to redo"; exit 1; }
  qemu-img create -f qcow2 "$BASE" 20G
  echo ">> Install Mint: user '$VM_USER', any password, enable 'log in automatically'. Reboot, then shut down."
  "${qemu_common[@]}" -drive file="$BASE",if=virtio -cdrom "$iso" -boot d
  ;;
provision)
  [ -e "$SSH_KEY" ] || ssh-keygen -q -t ed25519 -N '' -f "$SSH_KEY"
  "${qemu_common[@]}" -drive file="$BASE",if=virtio &
  qpid=$!
  echo ">> In the guest terminal run: sudo apt install -y openssh-server"
  read -rp ">> Press Enter here when done " _
  echo ">> Copying key (enter the guest password)"
  ssh-copy-id -f -i "$SSH_KEY.pub" -p "$SSH_PORT" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null "$VM_USER@127.0.0.1"
  read -rsp ">> Guest password (for sudo, used once, not stored): " pw; echo
  gsudo() { printf '%s\n' "$pw" | vm_ssh "sudo -S -p '' $*"; }
  gsudo "sh -c \"echo '$VM_USER ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/90-$VM_USER && chmod 440 /etc/sudoers.d/90-$VM_USER\""
  vm_ssh 'sudo -n true' || { echo "sudo setup failed (wrong password?)"; exit 1; }
  vm_ssh 'sudo apt-get update && sudo DEBIAN_FRONTEND=noninteractive apt-get install -y python3-pyqt6 python3-watchdog rsync xdotool'
  vm_ssh 'sudo systemctl enable ssh; sudo poweroff' || true
  wait "$qpid" || true
  chmod a-w "$BASE"
  echo ">> Base ready (read-only): $BASE"
  ;;
*) sed -n 2,5p "$0"; exit 1;;
esac
