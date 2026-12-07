# Shared settings. Override via env.
VM_DIR="${LINXPAD_VM_DIR:-$HOME/.local/share/linxpad-vm}"
SSH_KEY="$VM_DIR/id_ed25519"
SSH_PORT="${SSH_PORT:-2222}"
VM_USER=tester
MEM="${MEM:-4G}"
CPUS="${CPUS:-4}"
SSH_OPTS=(-i "$SSH_KEY" -p "$SSH_PORT" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=3)

qemu_common=(
  qemu-system-x86_64 -enable-kvm -cpu host -smp "$CPUS" -m "$MEM"
  -device virtio-vga-gl -display gtk,gl=on
  -device qemu-xhci -device usb-tablet
  -nic "user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:${SSH_PORT}-:22"
)
vm_ssh() { ssh "${SSH_OPTS[@]}" "$VM_USER@127.0.0.1" "$@"; }
