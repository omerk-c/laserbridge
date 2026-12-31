#!/usr/bin/env bash
# Internal entry point of net03_lab.sh. Require its private root and mounts.
set -euo pipefail
ulimit -c 0
[[ -f /cups.pkg && ! -e /etc/passwd && -f /tests/net03/client.py && $(hostname) == printlab ]]
umask 077
cd /tmp
ip link set lo up
# Each client has only its own connected route. Give the denied client an
# explicit route to the listening address so that its ACL test reaches CUPS.
make_client() {
    local iface=$1 prefix=$2 subnet6=$3 pid
    unshare --net sleep 120 &
    pid=$!
    for _ in {1..50}; do
        [[ $(readlink /proc/"$pid"/ns/net) != "$(readlink /proc/self/ns/net)" ]] && break
        sleep .02
    done
    [[ $(readlink /proc/"$pid"/ns/net) != "$(readlink /proc/self/ns/net)" ]]
    ip link add "$iface" type veth peer name peer0
    ip link set peer0 netns "$pid"
    ip address add "$prefix.1/24" dev "$iface"
    ip link set "$iface" up
    nsenter -n -t "$pid" ip address add "$prefix.2/24" dev peer0
    nsenter -n -t "$pid" ip link set peer0 up
    nsenter -n -t "$pid" ip route add 224.0.0.0/4 dev peer0
    ip -6 address add "$subnet6::1/64" dev "$iface" nodad
    nsenter -n -t "$pid" ip -6 address add "$subnet6::2/64" dev peer0 nodad
    CLIENT_PID=$pid
}
make_client trusted0 192.0.2 fd03:1
trusted=$CLIENT_PID
make_client denied0 198.51.100 fd03:2
denied=$CLIENT_PID
nsenter -n -t "$denied" ip route add 192.0.2.1 via 198.51.100.1
nsenter -n -t "$denied" ip -6 route add fd03:1::1 via fd03:2::1 dev peer0
mkdir -p /etc/cups/{ppd,ssl} /etc/avahi /run/{dbus,avahi-daemon,cups} /var/{cache/cups,spool/cups/tmp,log/cups} /tmp/bin/{backend,filter}
printf 'root:x:0:0::/tmp:/bin/false\nlab:x:1000:1000::/tmp:/bin/false\n' >/etc/passwd
printf 'root:x:0:\nlab:x:1000:\nlp:x:7:\nsys:x:3:\n' >/etc/group
printf '127.0.0.1 localhost\n192.0.2.1 printlab.local\nfd03:1::1 printlab.local\n' >/etc/hosts
printf 'printlab\n' >/etc/hostname
printf "avahi:x:1000:1000::/tmp:/bin/false\n" >>/etc/passwd
printf "avahi:x:1000:\n" >>/etc/group
dbus-uuidgen --ensure=/etc/machine-id
cat >/tmp/bus.conf <<'EOF'
<busconfig><type>system</type><listen>unix:path=/run/dbus/system_bus_socket</listen>
<policy context="default"><allow user="*"/><allow own="*"/><allow receive_sender="*"/><allow send_destination="*"/></policy></busconfig>
EOF
network_user=(unshare --user --map-user=1000 --map-group=1000)
if [[ ${1:-} == --raster-queue ]]; then
    network_user=(setpriv --reuid 1000 --regid 1000 --clear-groups --no-new-privs)
    chown -R 1000:1000 /run/{dbus,avahi-daemon} /etc/avahi
    chmod 644 /tmp/bus.conf /etc/{passwd,group,hosts,hostname,machine-id}
    chmod 755 /etc/avahi
fi
"${network_user[@]}" dbus-daemon --config-file=/tmp/bus.conf --fork
cat >/etc/avahi/lab.conf <<'EOF'
[server]
host-name=printlab
domain-name=local
allow-interfaces=trusted0
use-ipv4=yes
use-ipv6=no
[publish]
publish-workstation=no
[reflector]
enable-reflector=no
EOF
chmod 644 /etc/avahi/lab.conf
"${network_user[@]}" avahi-daemon -f /etc/avahi/lab.conf --no-chroot --no-drop-root --no-proc-title >/tmp/avahi.log 2>&1 &
avahi=$!
# The namespace PID supervisor tears down both client namespaces and daemons.
for _ in {1..80}; do
    [[ -S /run/avahi-daemon/socket ]] && break
    sleep .05
done
test -S /run/avahi-daemon/socket
kill -0 "$avahi"
bsdtar xf /cups.pkg usr/bin/cupsd
chmod 700 usr/bin/cupsd
cat >/tmp/req.cnf <<'EOF'
[req]
distinguished_name = dn
[dn]
EOF
openssl req -config /tmp/req.cnf -new -x509 -newkey rsa:2048 -nodes -days 2 \
    -subj /CN=FixtureCA -addext basicConstraints=critical,CA:TRUE \
    -addext keyUsage=critical,keyCertSign,cRLSign -addext subjectKeyIdentifier=hash \
    -keyout ca.key -out ca.crt >/tmp/cert.log 2>&1
cat >/tmp/leaf.cnf <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=DNS:printlab.local,IP:192.0.2.1,IP:fd03:1::1
subjectKeyIdentifier=hash
authorityKeyIdentifier=keyid
EOF
leaf=/etc/cups/ssl/printlab.local.crt
issue_leaf() {
    openssl req -config /tmp/req.cnf -new -newkey rsa:2048 -nodes -subj /CN=printlab.local \
        -keyout /etc/cups/ssl/printlab.local.key \
        -out leaf.csr >>/tmp/cert.log 2>&1
    openssl x509 -req -in leaf.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
        -days 1 -extfile /tmp/leaf.cnf -out /etc/cups/ssl/printlab.local.crt >>/tmp/cert.log 2>&1
    openssl verify -CAfile ca.crt -verify_hostname printlab.local "$leaf" >/dev/null
}
issue_leaf
cp "$leaf" /tmp/original.crt
# Check expiry after the leaf lifetime, while the issuer is still valid.
if openssl verify -CAfile ca.crt -attime "$(($(date +%s) + 129600))" "$leaf" >expiry.log 2>&1; then
    exit 1
fi
grep -q 'error 10 at 0 depth' expiry.log
echo 'PASS A14 offline certificate expiry check'
cat >/etc/cups/cups-files.conf <<'EOF'
User lab
Group lab
SystemGroup sys
ServerBin /tmp/bin
CreateSelfSignedCerts No
ErrorLog stderr
AccessLog /dev/null
PageLog /dev/null
EOF
if [[ ${1:-} == --stock-mime ]]; then
    echo 'Using stock MIME database (strict control)'
else
    echo 'Using isolated MIME database'
    # The raster profile replaces this database before starting CUPS.
    mkdir -p /tmp/data/mime
    printf 'application/postscript ps string(0,%%!)\n' >/tmp/data/mime/mime.types
    printf 'application/vnd.cups-postscript\n' >>/tmp/data/mime/mime.types
    printf 'application/postscript application/vnd.cups-postscript 0 -\n' >/tmp/data/mime/mime.convs
    echo 'DataDir /tmp/data' >>/etc/cups/cups-files.conf
fi
cat >/etc/cups/cupsd.conf <<'EOF'
ServerName printlab.local
DNSSDHostName printlab.local
Listen /run/cups/cups.sock
SSLListen 192.0.2.1:8631
SSLListen [fd03:1::1]:8631
LogLevel warn
Browsing Yes
BrowseLocalProtocols dnssd
DefaultShared No
WebInterface No
<Location />
Order allow,deny
Allow from localhost
</Location>
<Location /printers/Unit>
Encryption Required
Order allow,deny
Allow from localhost
Allow from 192.0.2.0/24
Allow from [fd03:1::]/64
</Location>
<Policy default>
  <Limit All>
    Order allow,deny
    Allow from localhost
  </Limit>
</Policy>
<Policy Fixture>
  JobPrivateAccess @SYSTEM
  JobPrivateValues all
  SubscriptionPrivateAccess @SYSTEM
  SubscriptionPrivateValues all
  <Limit Get-Printer-Attributes Validate-Job Print-Job>
    Order allow,deny
    Allow from localhost
    Allow from 192.0.2.0/24
    Allow from [fd03:1::]/64
  </Limit>
  <Limit All>
    Order allow,deny
    Allow from localhost
  </Limit>
</Policy>
<Policy AuthenticatedFixture>
  <Limit Get-Printer-Attributes Validate-Job Print-Job>
    AuthType Basic
    Require user lab
    Order allow,deny
    Allow from 192.0.2.0/24
    Allow from [fd03:1::]/64
  </Limit>
  <Limit All>
    Order allow,deny
    Allow from localhost
  </Limit>
</Policy>
EOF
queues=(Unit Other)
raster=0
if [[ ${1:-} == --raster-queue ]]; then raster=1; fi
if [[ ${1:-} == --isolated-queue || $raster == 1 ]]; then queues=(Unit); fi
for queue in "${queues[@]}"; do
    cat >>/etc/cups/printers.conf <<EOF
<Printer $queue>
Info $queue
OpPolicy default
DeviceURI fixture:/sink
State Idle
Accepting Yes
Shared No
</Printer>
EOF
done
cat >/etc/cups/ppd/Unit.ppd <<'EOF'
*PPD-Adobe: "4.3"
*FormatVersion: "4.3"
*FileVersion: "1"
*LanguageVersion: English
*LanguageEncoding: ISOLatin1
*PCFileName: "FIX.PPD"
*Manufacturer: "Fixture"
*Product: "(Fixture)"
*ModelName: "Fixture"
*NickName: "Fixture IPPS"
*ShortNickName: "Fixture"
*OpenUI *PageSize/Page Size: PickOne
*DefaultPageSize: A4
*PageSize A4/A4: ""
*CloseUI: *PageSize
*DefaultPaperDimension: A4
*PaperDimension A4: "595 842"
*DefaultImageableArea: A4
*ImageableArea A4: "0 0 595 842"
*cupsFilter: "application/postscript 0 fixture-filter"
EOF
cat >/tmp/bin/filter/fixture-filter <<'EOF'
#!/bin/sh
printf 'FILTERED\n'
if [ "$#" -eq 6 ]; then cat "$6"; else cat; fi
EOF
cat >/tmp/bin/backend/fixture <<'EOF'
#!/bin/sh
[ "$3" = fixture-private-marker ] || exit 1
if [ "$#" -eq 6 ]; then cat "$6"; else cat; fi >> /tmp/sink
EOF
chmod 755 /tmp/bin/{filter/fixture-filter,backend/fixture}
# Run cupsd as the unprivileged owner inside its own user namespace.
local_user=("${network_user[@]}")
scheduler() { "${network_user[@]}" /tmp/usr/bin/cupsd "$@"; }
ln -s /usr/lib/cups/daemon /tmp/bin/daemon
if (( raster )); then
    # shellcheck source=tests/net03/raster.sh
    source /tests/net03/raster.sh
fi
if (( ${#queues[@]} == 1 )); then
    # shellcheck source=tests/net03/isolated.sh
    source /tests/net03/isolated.sh
fi
scheduler -t >/tmp/syntax.log 2>&1 || { echo 'FAIL scheduler syntax'; exit 1; }
start_scheduler() {
    "${network_user[@]}" /tmp/usr/bin/cupsd -f >>/tmp/scheduler.log 2>&1 &
    scheduler_pid=$!
    for _ in {1..80}; do [[ -S /run/cups/cups.sock ]] && break; sleep .05; done
    kill -0 "$scheduler_pid"
    if (( raster )); then check_services; fi
    test -S /run/cups/cups.sock
}
start_scheduler
cat >/tmp/client.conf <<'EOF'
Encryption Required
TrustOnFirstUse No
ValidateCerts Yes
AllowAnyRoot No
EOF
client() {
    local -a extra=()
    if (( raster )); then
        extra+=(--setenv LASERBRIDGE_RASTER yes)
        if [[ $2 == print4 || $2 == print6 ]]; then
            extra+=(--ro-bind "/tmp/$2.pbm" /tmp/page.pbm)
        fi
    fi
    if [[ $2 == authenticated ]]; then
        extra+=(--ro-bind /tmp/fixture-credential /tmp/fixture-credential)
    fi
    nsenter -n -t "$1" bwrap --die-with-parent --ro-bind /usr /usr \
        --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib /lib64 \
        --proc /proc --dev /dev --tmpfs /tmp --ro-bind /etc/hosts /etc/hosts \
        "${extra[@]}" --ro-bind /tmp/original.crt /tmp/original.crt \
        --ro-bind /tmp/ca.crt /tmp/ca.crt --ro-bind /tmp/client.conf /etc/cups/client.conf \
        --ro-bind /etc/cups/ssl/printlab.local.crt /etc/cups/ssl/printlab.local.crt \
        --ro-bind /tests/net03 /tests/net03 --chdir /tmp --setenv HOME /tmp \
        --setenv LASERBRIDGE_DISPOSABLE_CLIENT yes /usr/bin/python3 -IB /tests/net03/client.py "${@:2}"
}
share() {
    "${network_user[@]}" python3 -IB - "$1" <<'PY'
import cups, sys
conn = cups.Connection(host="/run/cups/cups.sock")
# Revoke access before withdrawing discovery. The sharing flag alone
# did not deny Validate-Job while the network operation policy remained.
if sys.argv[1] in ("on", "authenticated"):
    conn.setPrinterShared("Unit", True)
    conn.setPrinterOpPolicy("Unit", "Fixture" if sys.argv[1] == "on" else "AuthenticatedFixture")
else:
    conn.setPrinterOpPolicy("Unit", "default")
    conn.setPrinterShared("Unit", False)
assert conn.getPrinterAttributes(name="Unit")["printer-is-shared"] == (sys.argv[1] != "off")
PY
}
# Remote clients have no authenticated identity. Only the local observer
# may read job state, including the job ID used for the denial test.
completed_job() {
    "${network_user[@]}" python3 -IB - "$1" <<'PY'
import cups, sys, time
conn = cups.Connection(host="/run/cups/cups.sock")
for _ in range(80):
    jobs = conn.getJobs(which_jobs="all", requested_attributes=["job-id", "job-state"])
    if len(jobs) == int(sys.argv[1]) and all(
            job.get("job-state") == cups.IPP_JOB_COMPLETED for job in jobs.values()):
        print(max(jobs))
        break
    time.sleep(.1)
else:
    sys.exit("FAIL local completion check")
PY
}
client "$trusted" original
client "$trusted" absent
client "$trusted" denied
share on
client "$trusted" discover
client "$denied" absent
client "$denied" denied
if [[ ${1:-} != --stock-mime ]]; then
    client "$trusted" mobile4
    client "$trusted" mobile6
fi
test ! -e /tmp/sink
raw_blocked=0
count=0
for family in 4 6; do
    client "$trusted" "print$family" | tee /tmp/result
    if grep -q '^BLOCKED A06' /tmp/result; then
        raw_blocked=1
    fi
    count=$((count + 1))
    job=$(completed_job "$count")
    client "$trusted" "privacy$family" "$job" "${#queues[@]}"
    if (( ${#queues[@]} == 1 )); then
        check_local "$count"
    else
        printf 'FILTERED\n%%!PS-Adobe-3.0\n%%%%Pages: 1\n72 72 72 72 rectfill\nshowpage\n' >> /tmp/expected
        cmp -s /tmp/expected /tmp/sink
    fi
    echo "PASS A06 IPv$family completed job and verified filtered output"
done
client "$trusted" access
client "$trusted" goodbye >/tmp/observer.out &
observer=$!
for _ in {1..200}; do
    grep -qx READY /tmp/observer.out && break
    sleep .05
done
grep -qx READY /tmp/observer.out
share off
wait "$observer"
grep -Fx "PASS A07 multicast withdrawal for the observed IPPS service" /tmp/observer.out
client "$trusted" withdrawn
client "$trusted" denied
# Withdraw first. Only the disposable scheduler and its leaf are replaced.
kill -TERM "$scheduler_pid"
wait "$scheduler_pid"
test ! -S /run/cups/cups.sock
issue_leaf
# A single random credential exists only in the server tmpfs and the
# authenticated test client. The fixture account is private to this namespace.
openssl rand -hex 24 >/tmp/fixture-credential
mkdir -p /etc/pam.d
printf 'auth required pam_unix.so\naccount required pam_unix.so\n' >/etc/pam.d/cups
{
    printf 'lab:'
    openssl passwd -6 -stdin </tmp/fixture-credential | tr -d '\n'
    printf ':1000:1000::/tmp:/bin/false\n'
    grep -v '^lab:' /etc/passwd
} >/tmp/new-passwd
mv /tmp/new-passwd /etc/passwd
if (( raster )); then
    chgrp 1000 /etc/passwd /etc/pam.d/cups
    chmod 440 /etc/passwd /etc/pam.d/cups
    chown 1000:1000 /etc/cups/ssl/printlab.local.{crt,key}
    chmod 755 /etc/pam.d
fi
start_scheduler
if (( raster )); then
    test -f "/run/ingress/sent-$job"
    { printf 'FILTERED\n'; cat print6.pbm; } >replay
    refuse_input 1 "$job" <replay
    check_local "$count"
    echo 'PASS A08 no repeat handoff after ingress restart'
fi
client "$trusted" rotated
client "$trusted" denied
share authenticated
client "$denied" denied
client "$trusted" authenticated
share off
client "$trusted" denied
python3 -IB - <<'PY'
import base64
from pathlib import Path

credential = Path("/tmp/fixture-credential").read_bytes().strip()
log = Path("/tmp/scheduler.log").read_bytes()
assert credential and credential not in log and base64.b64encode(b"lab:" + credential) not in log
print("PASS A13 fixture credential absent from scheduler log")
PY
if (( ${#queues[@]} == 1 )); then
    check_local "$count"
    if grep -Fq fixture-private-marker /tmp/local.log; then exit 1; fi
    echo 'PASS A06 matching ZjStream except PJL clock and unchanged local queues after withdrawal'
else
    cmp -s /tmp/expected /tmp/sink
fi
if grep -Fq fixture-private-marker /tmp/scheduler.log; then
    echo 'FAIL A13 private marker in scheduler log'
    exit 1
fi
echo 'PASS A13 synthetic title absent from scheduler log'
if (( raw_blocked )); then
    echo 'BLOCKED network release requires raw rejection'
    if [[ $# -gt 0 ]]; then
        exit 2
    fi
else
    echo 'PASS raw format validation gate'
fi
