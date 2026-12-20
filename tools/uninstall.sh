#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
export PATH=/usr/bin:/usr/sbin:/bin:/sbin
if [[ ${1:-} == --help || ${1:-} == -h ]]; then
  echo 'Usage: sudo bash tools/uninstall.sh (remove your LaserBridge queue first)'
  exit 0
fi
[[ $# -eq 0 ]] || exit 2
[[ $EUID -eq 0 ]] || { echo 'Run as root (sudo).' >&2; exit 1; }
base=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
serverbin=/usr/lib/cups
if command -v cups-config >/dev/null; then serverbin=$(cups-config --serverbin); fi
dest="$serverbin/backend/laserbridge"
[[ ! -L "$dest" ]] || { echo 'Refusing to remove a symlink.' >&2; exit 1; }
if [[ ! -e "$dest" ]]; then echo 'Backend not installed.'; exit 0; fi
cmp -s "$base/laserbridge" "$dest" || { echo 'Backend differs; refusing to remove it.' >&2; exit 1; }
rm -- "$dest"
echo 'Backend removed. Restart CUPS manually. Queues, dependencies and firmware are unchanged.'
