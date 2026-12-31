#!/usr/bin/env bash
# Sourced only by the disposable network server. A second CUPS instance
# keeps the distribution MIME database and has no TCP listener.
[[ -f /cups.pkg && $PWD == /tmp && $(hostname) == printlab && ! -e /run/local ]] || exit 1
: "${raster:?}" "${local_user[0]:?}" "${network_user[0]:?}"
mkdir -p /run/local /tmp/local/{ppd,cache,spool/tmp,bin/backend,bin/filter}
cat >local/cups-files.conf <<'EOF'
User lab
Group lab
SystemGroup sys
ServerRoot /tmp/local
ServerBin /tmp/local/bin
StateDir /run/local
CacheDir /tmp/local/cache
RequestRoot /tmp/local/spool
TempDir /tmp/local/spool/tmp
ErrorLog stderr
AccessLog /dev/null
PageLog /dev/null
EOF
cat >local/cupsd.conf <<'EOF'
ServerName localhost
Listen /run/local/cups.sock
Browsing Off
BrowseLocalProtocols none
DefaultShared No
WebInterface No
LogLevel warn
EOF
for queue in Target Other; do
    cat >>local/printers.conf <<EOF
<Printer $queue>
DeviceURI capture:/sink
Info $queue
State Idle
Accepting Yes
Shared No
</Printer>
EOF
    cp /etc/cups/ppd/Unit.ppd "local/ppd/$queue.ppd"
done
cat >local/bin/filter/fixture-filter <<'EOF'
#!/bin/bash
set -euo pipefail
if [[ $# == 6 ]]; then exec <"$6"; fi
env -i PATH=/usr/bin HOME=/tmp LC_ALL=C gs -q -dSAFER -dBATCH -dNOPAUSE -sDEVICE=pbmraw -r600 -sPAPERSIZE=a4 -sOutputFile=- - |
    env -i PATH=/usr/bin HOME=/tmp LC_ALL=C foo2zjs -z1 -P -L0 -p9 -r600x600
EOF
cat >local/bin/backend/capture <<'EOF'
#!/bin/sh
[ "$PRINTER" = Target ] && [ "$3" = fixture ] || exit 4
if [ "$#" -eq 6 ]; then cat "$6"; else cat; fi >>/tmp/sink
EOF
ln -s /usr/lib/cups/daemon local/bin/daemon
chmod 755 local/bin/filter/fixture-filter local/bin/backend/capture
install -m755 /tests/net03/relay.py /tmp/bin/backend/fixture
if (( raster )); then prepare_local; fi
local_args=(-s /tmp/local/cups-files.conf -c /tmp/local/cupsd.conf)
"${local_user[@]}" /tmp/usr/bin/cupsd -t "${local_args[@]}" >/tmp/local-syntax.log 2>&1 || { echo 'FAIL local syntax'; exit 1; }
"${local_user[@]}" /tmp/usr/bin/cupsd -f "${local_args[@]}" >/tmp/local.log 2>&1 &
local_pid=$!
for _ in {1..80}; do [[ -S /run/local/cups.sock ]] && break; sleep .05; done
kill -0 "$local_pid"
test -S /run/local/cups.sock
if (( raster )); then
    prepare_rasters
    sample=print4.pbm
else
    sample=page.ps
    printf '%%!PS-Adobe-3.0\n%%%%Pages: 1\n72 72 72 72 rectfill\nshowpage\n' >page.ps
    local/bin/filter/fixture-filter <page.ps >reference1
    cp reference1 reference2
fi
for ref in reference1 reference2; do grep -aq PJL "$ref"; done
sha256sum local/{cups-files.conf,cupsd.conf,ppd/*.ppd} >local.sha256
check_local() {
    sha256sum --check --status local.sha256 || { echo "FAIL stock config changed"; exit 1; }
    "${local_user[@]}" python3 -IB - "$1" <<'PY'
import cups, json, re, sys, time
from pathlib import Path

conn = cups.Connection(host="/run/local/cups.sock")
count = int(sys.argv[1])
assert set(conn.getPrinters()) == {"Target", "Other"}
for _ in range(80):
    jobs = conn.getJobs(which_jobs="all", requested_attributes=["job-id", "job-state", "job-printer-uri"])
    if len(jobs) == count and all(job.get("job-state") == cups.IPP_JOB_COMPLETED and
                                  job.get("job-printer-uri", "").endswith("/printers/Target")
                                  for job in jobs.values()):
        break
    time.sleep(.1)
else:
    sys.exit("FAIL local target job accounting")
fields = ["printer-uuid", "printer-is-shared", "device-uri", "printer-op-policy",
          "printer-config-change-time", "document-format-supported"]
snapshot = {}
for name in ("Target", "Other"):
    attrs = conn.getPrinterAttributes(name=name, requested_attributes=fields)
    assert attrs["printer-is-shared"] is False and attrs["device-uri"] == "capture:/sink"
    snapshot[name] = attrs
path = Path("/tmp/stock-queues.json")
if count:
    assert json.loads(path.read_text()) == snapshot
    # Each conversion embeds its own 14-digit wall clock in the PJL header.
    actual = Path("sink").read_bytes()
    offset = 0
    for index in range(1, count + 1):
        reference = Path(f"reference{index}").read_bytes()
        header, magic, _ = reference.partition(b"JZJZ")
        assert magic and len(header) < 1024
        matches = list(re.finditer(rb'@PJL SET JOBATTR="JobAttr4=([0-9]{14})"', header))
        assert len(matches) == 1
        start, end = matches[0].span(1)
        page = actual[offset:offset + len(reference)]
        assert page[start:end].isdigit()
        assert page[:start] == reference[:start] and page[end:] == reference[end:], "ZjStream mismatch"
        offset += len(reference)
    assert offset == len(actual)
else:
    path.write_text(json.dumps(snapshot))
PY
}
# Exercise the relay directly with fixture data before enabling the network.
# These inputs must stop before contacting the stock scheduler.
refuse_input() {
    local status=0
    DEVICE_URI=fixture:/sink "${network_user[@]}" \
        /tmp/bin/backend/fixture "${2:-1}" lab fixture "$1" "" || status=$?
    [[ $status == 4 ]]
}
{ printf 'FILTERED\n'; cat "$sample"; } >filtered
refuse_input 1 <"$sample"
refuse_input 2 <filtered
{ cat filtered; printf 'x'; } >long
refuse_input 1 <long
head -c -1 filtered >short
refuse_input 1 <short
check_local 0
test ! -e /tmp/sink
echo 'PASS A06 missing filter marker, extra copies, trailing and truncated bytes refused'
echo 'PASS A06 private stock scheduler ready with two unshared queues'
