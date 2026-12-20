#!/usr/bin/env bash
# Read-only diagnostics; no logs, job titles, URIs, serials or usernames.
set -u
export LC_ALL=C
export PATH=/usr/bin:/usr/sbin:/bin:/sbin
if [[ ${1:-} == --help || ${1:-} == -h ]]; then
  echo 'Usage: bash tools/diagnose.sh (writes a short report to stdout; review before sharing)'
  exit 0
fi
[[ $# -eq 0 ]] || exit 2
echo 'LaserBridge 1.0.0 diagnostics'
for cmd in cupsd lpstat lpinfo usb_printerid foo2zjs modprobe udevadm timeout dd gs; do
  if command -v "$cmd" >/dev/null; then echo "$cmd: available"; else echo "$cmd: missing"; fi
done
if command -v cups-config >/dev/null; then printf 'CUPS version: '; cups-config --version; fi
matched=0
for dev in /sys/bus/usb/devices/*; do
  [[ -r "$dev/idVendor" && -r "$dev/idProduct" ]] || continue
  [[ $(<"$dev/idVendor") == 03f0 && $(<"$dev/idProduct") == 4117 ]] || continue
  matched=1
done
echo "HP LaserJet 1018 USB present: $matched"
nodes=0
for dev in /dev/usb/lp*; do [[ -c "$dev" ]] && ((nodes+=1)); done
echo "USB printer character devices: $nodes"
[[ -s /usr/lib/firmware/hp/sihp1018.dl ]] && echo 'Firmware: present' || echo 'Firmware: missing or empty'
serverbin=/usr/lib/cups
if command -v cups-config >/dev/null; then serverbin=$(cups-config --serverbin); fi
[[ -x "$serverbin/backend/laserbridge" ]] && echo 'Backend: executable' || echo 'Backend: missing or not accessible to current user (root-only mode is normal)'
if command -v lpstat >/dev/null && command -v timeout >/dev/null; then
  if timeout 12s lpstat -r >/dev/null 2>&1; then echo 'CUPS status query: successful'; else echo 'CUPS status query: failed'; fi
  if timeout 12s lpstat -p LaserBridge1018 >/dev/null 2>&1; then echo 'Default LaserBridge queue lookup: successful'; else echo 'Default LaserBridge queue lookup: failed or differently named'; fi
fi
echo 'Review before sharing. No configuration changed.'
