# VM testing (Linux Mint Cinnamon)

Disposable QEMU/KVM test VMs: one read-only base image plus a throwaway qcow2 overlay per run.

## Requirements

Host: `qemu-system-x86_64`, `qemu-img`, `rsync`, `ssh`, `ssh-copy-id`, `nc`, access to `/dev/kvm`.

## Storage

The base image needs about 8-10 GB. Default location is `~/.local/share/linxpad-vm`.
Use another drive if `/home` is short on space:

```bash
export LINXPAD_VM_DIR=/path/with/space/linxpad-vm
```

Overlays are created in `$TMPDIR` (default `/tmp`) and deleted on exit.

## One-time setup

1. Install Mint by hand into the base disk:
   ```bash
   packaging/vm/mint-prepare.sh install ~/Downloads/linuxmint-22.3-cinnamon-64bit.iso
   ```
   - User: `tester` (any password).
   - Enable automatic login.
   - Reboot into the installed system once, then shut down.

2. Provision the base:
   ```bash
   packaging/vm/mint-prepare.sh provision
   ```
   - When asked, run `sudo apt install -y openssh-server` in the guest, then press Enter on the host.
   - Enter the guest password when `ssh-copy-id` asks.
   - The script installs `python3-pyqt6`, `python3-watchdog`, `rsync`, `xdotool`, shuts the VM down and makes the base read-only.

## Each test run

```bash
packaging/vm/mint-run.sh            # boot, sync src/, launch linxpad
packaging/vm/mint-run.sh --shell    # same, plus an SSH shell in the guest
```

- Closing the VM window ends the run and deletes the overlay.
- Guest log: `~/linxpad.log` in the guest.
- Source is rsynced to `~/linxpad` in the guest and run with `PYTHONPATH=src python3 -m linxpad.main`.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `LINXPAD_VM_DIR` | `~/.local/share/linxpad-vm` | Base image and SSH key location |
| `SSH_PORT` | `2222` | Host port forwarded to guest port 22 |
| `MEM` | `4G` | Guest RAM |
| `CPUS` | `4` | Guest CPUs |

## Updating the base

The base is read-only because overlays depend on it. Do not modify it in place.
To change it, copy it to a new file, boot that copy on its own, then point `BASE` in the scripts at the new file. You can also delete the base and redo the setup.

## Troubleshooting

- **Black or slow display:** change `-device virtio-vga-gl -display gtk,gl=on` in `common.sh` to `-device virtio-vga -display gtk`.
- **SSH never connects:** check that `openssh-server` is installed in the guest and that `SSH_PORT` is free on the host.
- **App does not appear:** read `~/linxpad.log` in the guest.
