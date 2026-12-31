#!/usr/bin/env bash
# Optional Arch x86_64 integration test. No installation, print jobs or root.
set -euo pipefail
export PATH=/usr/bin:/bin LC_ALL=C
cd -- "$(dirname -- "$0")/.."
[[ $EUID -ne 0 ]] || { echo 'Run as an unprivileged user.' >&2; exit 1; }
package=/var/cache/pacman/pkg/cups-2:2.4.21-1-x86_64.pkg.tar.zst
if [[ ! -f $package || -L $package || $(pacman -Q cups) != 'cups 2:2.4.21-1' ]]; then
    echo 'SKIP: matching CUPS 2.4.21 package cache required'
    exit 77
fi

timeout 30s bwrap --unshare-all --die-with-parent --new-session \
  --ro-bind /usr /usr --symlink usr/bin /bin --symlink usr/lib /lib \
  --symlink usr/lib /lib64 --dev /dev --tmpfs /tmp --proc /proc \
  --tmpfs /usr/lib/firmware --tmpfs /usr/lib/cups/backend --dir /sys \
  --dir /etc --dir /var --dir /run/cups --ro-bind "$package" /cups.pkg \
  --ro-bind "$PWD/laserbridgectl" /source/laserbridgectl \
  --ro-bind "$PWD/tests" /source/tests --chdir /source --clearenv \
  --setenv PATH /usr/bin:/bin --setenv LC_ALL C --setenv HOME /tmp \
  /usr/bin/bash -se <<'LAB'
set -eu
cd /tmp
bsdtar xf /cups.pkg usr/bin/cupsd
chmod 700 usr/bin/cupsd
mkdir -p /etc/cups/ppd /var/cache/cups /var/spool/cups/tmp /var/log/cups
printf 'lab:x:%s:%s::/tmp:/bin/false\nroot:x:0:0::/:/bin/false\n' "$(id -u)" "$(id -g)" >/etc/passwd
printf 'lab:x:%s:\nroot:x:0:\nlp:x:7:\nsys:x:3:\n' "$(id -g)" >/etc/group
printf 'localhost\n' > /etc/hostname
printf '127.0.0.1 localhost\n' >/etc/hosts
cat >/etc/cups/cups-files.conf <<'CONF'
User lab
Group lab
SystemGroup sys
ErrorLog stderr
AccessLog /dev/null
PageLog /dev/null
CONF
cat >/etc/cups/cupsd.conf <<'CONF'
Listen /run/cups/cups.sock
Browsing Off
BrowseLocalProtocols none
DefaultShared No
WebInterface No
LogLevel warn
CONF
for q in Unit Other; do
  uri=laserbridge:/1018
  if [[ $q == Other ]]; then uri=file:/dev/null; fi
  cat >>/etc/cups/printers.conf <<EOF
<Printer $q>
DeviceURI $uri
Info $q
State Idle
Accepting Yes
Shared No
</Printer>
EOF
done
mkdir -p /var/lib/laserbridge && chmod 700 /var/lib/laserbridge
cat >/etc/cups/ppd/Unit.ppd <<'EOF'
*PPD-Adobe: "4.3"
*FormatVersion: "4.3"
*FileVersion: "1.0"
*LanguageVersion: English
*LanguageEncoding: ISOLatin1
*PCFileName: "MOCK.PPD"
*Manufacturer: "Synthetic"
*Product: "(Fixture)"
*ModelName: "Fixture"
*NickName: "HP LaserJet 1018 Foomatic/foo2zjs-z1"
*ShortNickName: "Fixture"
*OpenUI *PageSize/Page Size: PickOne
*DefaultPageSize: A4
*PageSize A4/A4: ""
*CloseUI: *PageSize
*DefaultPaperDimension: A4
*PaperDimension A4: "595 842"
*DefaultImageableArea: A4
*ImageableArea A4: "0 0 595 842"
*cupsFilter: "application/vnd.cups-raster 0 rastertopwg"
EOF

cd /source
/tmp/usr/bin/cupsd -t
/tmp/usr/bin/cupsd -f >/tmp/out 2>&1 &
daemon=$!
trap 'kill "$daemon" 2>/dev/null || true; wait "$daemon" || true' EXIT
for i in {1..60}; do test -S /run/cups/cups.sock && break; sleep 0.05; done
test -S /run/cups/cups.sock
./laserbridgectl status --queue Unit
if result=$(./laserbridgectl apply --queue Unit --interface net0 \
    --address 192.168.50.2 --subnet 192.168.50.0/24 --discovery off \
    --stage-only --dry-run); then
    exit 1
else
    [[ $? == 2 && $result == *administrator_required* ]]
fi
test ! -e /var/lib/laserbridge/transaction.json
echo "PASS A02 non-admin CLI refused before staging"
python3 -I -B - <<'PY'
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, "tests")
from test_controller import ctl
from test_plan import ARGS

conn = ctl.local_connection()
before = ctl.inventory(conn)
config = Path("/etc/cups/cupsd.conf")
original = config.read_bytes()
printers_file = Path("/etc/cups/printers.conf")
original_printers = printers_file.read_bytes()
jobs = conn.getJobs(which_jobs="all")
probe = subprocess.run(["./laserbridgectl", "capabilities", "--queue", "Unit"],
                       check=True, capture_output=True, text=True, timeout=12)
reported = json.loads(probe.stdout)
assert reported["state"] == "inspected" and reported["changes"] == []
assert reported["advertised"]["get_printer_attributes"] is True
assert reported["advertised"]["ipp_2_0"] is True
assert reported["client_compatibility"] == "unverified" and not reported["network_activation"]
assert not probe.stderr and "Unit" not in probe.stdout and "laserbridge:/" not in probe.stdout
plan = ctl.execute(ctl.parse(["plan", *ARGS]), lambda: conn)
expected = "raw_format_advertised" if reported["advertised"]["raw"] else "raw_rejection_unverified"
assert expected in plan["blockers"] and not plan["changes"] and not plan["network_activation"]
print("PASS A06 network plan blocked without sharing the stock queue")
assert before == ctl.inventory(conn) and jobs == conn.getJobs(which_jobs="all")
assert config.read_bytes() == original and printers_file.read_bytes() == original_printers
print("PASS NET-07 redacted capabilities on a private CUPS socket without mutations")
stage = ["apply", *ARGS, "--stage-only"]
# Exercise the transaction directly as the sandbox owner. No administrator
# privileges. A synthetic network identity stands in for a disconnected LAN.
with patch.object(ctl, "local_link", return_value=(4, 24)), ctl.journal_lock() as folder:
    def run(args, expected):
        result = ctl.transact(ctl.parse(args), conn, folder)
        assert result["state"] == expected, result["blockers"]
        return result

    def rejected(args, code):
        try:
            ctl.transact(ctl.parse(args), conn, folder)
        except ctl.Refused as err:
            assert str(err) == code
        else:
            raise AssertionError("unexpected success")

    try:
        with ctl.journal_lock():
            raise AssertionError("second journal lock succeeded")
    except ctl.Refused as err:
        assert str(err) == "transaction_busy"

    preview = [*stage, "--dry-run"]
    config.write_bytes(original + b"Port 631\n")
    rejected(preview, "unsupported_configuration")
    config.write_bytes(original)
    txid = run(preview, "preview")["transaction"]
    apply = [*stage, "--maintenance", "--transaction", txid]
    undo = ["rollback", "--transaction", txid]
    for state in ("staged", "unchanged"):
        run(apply, state)
        assert ctl.selected(ctl.inventory(conn), "Unit").shared
    run([*undo, "--dry-run"], "preview")
    for state in ("restored", "unchanged"):
        run([*undo, "--maintenance"], state)
        assert not ctl.selected(ctl.inventory(conn), "Unit").shared
    assert ctl.selected(ctl.inventory(conn), "Other") == ctl.selected(before, "Other")
    assert config.read_bytes() == original
    print("PASS A03 repeated apply/rollback and unrelated queue preservation")

    txid = run(preview, "preview")["transaction"]
    run([*stage, "--maintenance", "--transaction", txid], "staged")
    conn.setPrinterShared("Unit", False)
    rejected(["rollback", "--transaction", txid, "--maintenance"], "state_changed")
    assert not ctl.selected(ctl.inventory(conn), "Unit").shared
    print("PASS A04 unexpected listener and external queue edit refused")

    # Start a fresh case with no outstanding share. Terminate the writer
    # immediately after its journal sync, before the scheduler mutation.
    os.unlink(ctl.JOURNAL, dir_fd=folder)
    txid = run(preview, "preview")["transaction"]
    save = ctl.save_record

    def interrupt(*args):
        save(*args)
        os._exit(42)

    pid = os.fork()
    if not pid:
        with patch.object(ctl, "save_record", interrupt):
            run([*stage, "--maintenance", "--transaction", txid], "staged")
        os._exit(1)
    assert os.waitpid(pid, 0)[1] == 42 << 8
    rejected(preview, "recovery_required")
    assert not ctl.selected(ctl.inventory(conn), "Unit").shared
    print("PASS A04 interrupted transaction held for manual recovery")
PY
LAB
