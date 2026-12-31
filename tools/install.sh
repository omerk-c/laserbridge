#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
export PATH=/usr/bin:/usr/sbin:/bin:/sbin
usage() { printf '%s\n' 'Usage: sudo bash tools/install.sh [--replace]' 'Installs only the LaserBridge backend. Configure the CUPS queue separately.'; }
replace=0
case "${1:-}" in
  --help|-h) usage; exit 0;;
  --replace) replace=1;;
  '') ;;
  *) usage >&2; exit 2;;
esac
[[ $# -le 1 ]] || exit 2
[[ $EUID -eq 0 ]] || { echo 'Run as root (sudo).' >&2; exit 1; }
base=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
serverbin=/usr/lib/cups
if command -v cups-config >/dev/null; then serverbin=$(cups-config --serverbin); fi
dest="$serverbin/backend/laserbridge"
bash "$base/tools/check-ownership.sh" "$dest"
bash -n "$base/laserbridge"
if [[ -e $dest ]] && ! cmp -s "$base/laserbridge" "$dest" && (( ! replace )); then
  echo 'Different backend already exists. Review it before using --replace.' >&2
  exit 1
fi
for cmd in modprobe udevadm usb_printerid timeout dd flock lpinfo install; do
  command -v "$cmd" >/dev/null || { echo "Missing dependency: $cmd" >&2; exit 1; }
done
[[ -s /usr/lib/firmware/hp/sihp1018.dl ]] || { echo 'Missing printer-ready firmware; see README.' >&2; exit 1; }
if [[ -e "$dest" ]]; then
  if cmp -s "$base/laserbridge" "$dest"; then
    echo 'Backend already installed; enforcing root-only permissions.'
  elif (( replace )); then
    backup=$(mktemp "$serverbin/backend/.laserbridge-backup.XXXXXX")
    cp -- "$dest" "$backup"
    chmod 0600 "$backup"
    echo "Backup: $backup"
  else
    echo 'Backend changed during preflight. Review it before continuing.' >&2
    exit 1
  fi
fi
bash "$base/tools/check-ownership.sh" "$dest"
install -o root -g root -m 0700 "$base/laserbridge" "$dest"
echo "Installed: $dest"
echo 'Restart CUPS and configure the printer as described in README.md.'
