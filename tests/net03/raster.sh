#!/usr/bin/env bash
# Sourced inside the multi-ID lab. No changes to host identities or paths.
[[ -f /cups.pkg && $PWD == /tmp && $(hostname) == printlab && ! -e /run/local ]] || exit 1
local_user=(setpriv --reuid 1001 --regid 1001 --clear-groups --no-new-privs)
printf 'output:x:1001:1001::/tmp:/bin/false\n' >>/etc/passwd
printf 'output:x:1001:\n' >>/etc/group
chmod 755 /var/{cache,spool,log} /tmp/usr{,/bin} /tmp/usr/bin/cupsd
chmod 1777 /tmp
mkdir /run/ingress
printf 'image/x-portable-bitmap pbm string(0,P4)\n' >data/mime/mime.types
echo application/vnd.cups-pbm >>data/mime/mime.types
echo "image/x-portable-bitmap application/vnd.cups-pbm 0 -" >data/mime/mime.convs
sed -i 's|application/postscript|image/x-portable-bitmap|' /etc/cups/ppd/Unit.ppd
printf 'LimitRequestBody 4500000\nMaxJobs 8\nMaxJobTime 30\n' >>/etc/cups/cupsd.conf
chown -R 1000:1000 /run/{ingress,cups} /tmp/{bin,data} /etc/cups /var/{cache,spool,log}/cups

prepare_local() {
    sed -i 's/^User lab$/User output/; s/^Group lab$/Group output/' local/cups-files.conf
    sed -i '/^<Printer Target>/a OpPolicy Submit' local/printers.conf
    cat >>local/cupsd.conf <<'EOF'
LimitRequestBody 4500000
MaxJobs 8
MaxJobTime 30
<Policy default>
  <Limit Get-Printer-Attributes CUPS-Get-Printers Get-Jobs>
    Order allow,deny
    Allow from localhost
  </Limit>
  <Limit All>
    AuthType Default
    Require user output
  </Limit>
</Policy>
<Policy Submit>
  <Limit Get-Printer-Attributes Get-Jobs>
    Order allow,deny
    Allow from localhost
  </Limit>
  <Limit Print-Job Create-Job Send-Document>
    Order allow,deny
    Allow from localhost
  </Limit>
  <Limit All>
    AuthType Default
    Require user output
  </Limit>
</Policy>
<Location /admin>
  AuthType Default
  Require user output
  Order deny,allow
  Deny from all
</Location>
<Location /printers/Other>
  AuthType Default
  Require user output
  Order deny,allow
  Deny from all
</Location>
EOF
    cat >local/bin/filter/fixture-filter <<'EOF'
#!/bin/bash
set -euo pipefail
if [[ $# == 6 ]]; then exec <"$6"; fi
ulimit -v 131072 -t 10
exec env -i PATH=/usr/bin LC_ALL=C foo2zjs -z1 -P -L0 -p9 -r600x600
EOF
    install -m755 /tests/net03/raster.py /tmp/bin/backend/fixture
    chown -R 1001:1001 local /run/local
    chmod 700 local
}

prepare_rasters() {
    chown 1001:1000 /run/local{,/cups.sock}
    chmod 710 /run/local
    chmod 660 /run/local/cups.sock
    # Render only repository-controlled fixtures. No remote page goes to gs.
    printf '%%!PS\n72 72 72 72 rectfill\nshowpage\n' >square.ps
    local family source_file index
    for family in 4 6; do
        if [[ $family == 4 ]]; then
            source_file=/tests/a4-test.ps
            index=1
        else
            source_file=square.ps
            index=2
        fi
        gs -q -dSAFER -dBATCH -dNOPAUSE -r600 -g4960x7016 -dFIXEDMEDIA \
            -sDEVICE=pbmraw -sOutputFile=page.pbm "$source_file"
        # Drop the generator comment, retaining the exact binary pixels.
        python3 -IB - "print$family.pbm" <<'PY'
from pathlib import Path
import sys
with open("page.pbm", "rb") as source:
    assert source.readline() == b"P4\n"
    assert source.readline().startswith(b"#")
    assert source.readline() == b"4960 7016\n"
    pixels = source.read(4349921)
    assert len(pixels) == 4349920
Path(sys.argv[1]).write_bytes(b"P4\n4960 7016\n" + pixels)
PY
        local/bin/filter/fixture-filter <"print$family.pbm" >"reference$index"
    done
    chown 1001:1001 reference1 reference2
    if cmp -s print4.pbm print6.pbm; then exit 1; fi
}

check_services() {
    : "${network_user[0]:?}" "${scheduler_pid:?}" "${local_pid:?}"
    [[ $(stat -c %u "/proc/$scheduler_pid") == 1000 && $(stat -c %u "/proc/$local_pid") == 1001 ]]
    [[ $(stat -c %u:%g:%a /run/local/cups.sock) == 1001:1000:660 ]]
    "${network_user[@]}" test ! -r /tmp/local/cupsd.conf
    "${local_user[@]}" test ! -r /etc/cups/ssl/printlab.local.key
    "${local_user[@]}" test ! -r /run/ingress
    "${network_user[@]}" python3 -IB - <<'PY'
import http.client
import socket
for path in ("/admin/", "/printers/Other"):
    conn = http.client.HTTPConnection("localhost", timeout=3)
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(3)
        sock.connect("/run/local/cups.sock")
        conn.sock = sock
        conn.request("GET", path)
        code = conn.getresponse().status
        assert code in (401, 403), (path, code)
        conn.close()
PY
    setpriv --reuid 1002 --regid 1002 --clear-groups --no-new-privs python3 -IB - <<'PY'
import socket
with socket.socket(socket.AF_UNIX) as sock:
    try:
        sock.connect("/run/local/cups.sock")
    except PermissionError:
        pass
    else:
        raise AssertionError("unrelated identity reached local scheduler")
PY
    echo 'PASS A05 separate service identities, private files and restricted socket'
}
