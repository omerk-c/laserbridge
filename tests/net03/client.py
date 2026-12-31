"""Private NET-03 lab client. Endpoints and requests are fixed synthetic fixtures."""
import base64
import http.client
import io
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import time

import cups
import dns.flags
import dns.message
import dns.name
import dns.rdatatype

RASTER = os.getenv("LASERBRIDGE_RASTER") == "yes"
FORMAT = "image/x-portable-bitmap" if RASTER else "application/postscript"
HOST = "printlab.local"
ADDRESSES = ("192.0.2.1", "fd03:1::1")
PORT = 8631
PATH = "/printers/Unit"
URI = f"ipps://{HOST}:{PORT}{PATH}"
SERVICE = "_ipps._tcp.local."
PAYLOAD = b"%!PS-Adobe-3.0\n%%Pages: 1\n72 72 72 72 rectfill\nshowpage\n"


def records(name, kind):
    """Legacy unicast mDNS response to a multicast query from an ephemeral port."""
    query = dns.message.make_query(name, kind)
    query.flags = 0
    # A multicast destination receives replies from unicast sources. Ask for
    # all matching responses in a bounded window, including duplicates.
    found = set()
    deadline = time.monotonic() + 0.55
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
        sock.sendto(query.to_wire(), ("224.0.0.251", 5353))
        while (remaining := deadline - time.monotonic()) > 0:
            sock.settimeout(remaining)
            try:
                wire, source = sock.recvfrom(9000)
            except TimeoutError:
                break
            response = dns.message.from_wire(wire)
            if source[1] != 5353 or response.id != query.id or not response.flags & dns.flags.QR:
                continue
            for rr in response.answer:
                if rr.name == dns.name.from_text(name) and rr.rdtype == dns.rdatatype.from_text(kind) and rr.ttl:
                    found.update(rr)
    return found


def resolved(name, kind):
    deadline = time.monotonic() + 7
    while time.monotonic() < deadline:
        entries = records(name, kind)
        if entries:
            assert len(entries) == 1, f"ambiguous {kind} record"
            return entries.pop()
    raise AssertionError(f"missing {kind} record")


def discover():
    instance = resolved(SERVICE, "PTR").target.to_text()
    srv = resolved(instance, "SRV")
    txt = resolved(instance, "TXT")
    assert srv.target.to_text() == HOST + "." and srv.port == PORT
    attrs = {}
    for field in txt.strings:
        key, _, value = field.partition(b"=")
        assert key.lower() not in attrs, "duplicate TXT field"
        attrs[key.lower()] = value
    assert attrs[b"rp"] == PATH[1:].encode()
    if RASTER:
        pdl = attrs.get(b"pdl", b"").lower().split(b",")
        assert b"application/vnd.cups-raw" not in pdl
        print("PBM advertised via DNS-SD" if FORMAT.encode() in pdl else "PBM absent from DNS-SD")
    else:
        assert b"application/postscript" in attrs[b"pdl"].split(b",")
    address = resolved(srv.target.to_text(), "A")
    assert address.address == ADDRESSES[0]
    # Some schedulers also publish an IPP record on the TLS-only port.
    companion = records("_ipp._tcp.local.", "PTR")
    if companion:
        assert len(companion) == 1
        name = companion.pop().target.to_text()
        assert resolved(name, "SRV") == srv
        other = resolved(name, "TXT")
        assert [s for s in other.strings if s.startswith(b"rp=")] == [b"rp=printers/Unit"]
        print("PASS A07 companion IPP record targets the same TLS-only resource")
    print("PASS A07 single service, SRV, queue path, format and IPv4 address")


def absent():
    for _ in range(3):
        for kind in (SERVICE, "_ipp._tcp.local."):
            assert not records(kind, "PTR"), "unexpected service publication"
    print("PASS A07 fresh IPP and IPPS lookups returned no live records")


def goodbye():
    target = resolved(SERVICE, "PTR")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("", 5353))
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP,
                        socket.inet_aton("224.0.0.251") + socket.inet_aton("192.0.2.2"))
        print("READY", flush=True)
        deadline = time.monotonic() + 8
        while (remaining := deadline - time.monotonic()) > 0:
            sock.settimeout(remaining)
            wire, peer = sock.recvfrom(9000)
            if peer != ("192.0.2.1", 5353):
                continue
            msg = dns.message.from_wire(wire)
            if any(rr.ttl == 0 and rr.name == dns.name.from_text(SERVICE)
                   and target in rr for rr in msg.answer if rr.rdtype == dns.rdatatype.PTR):
                print("PASS A07 multicast withdrawal for the observed IPPS service")
                return
    raise AssertionError("missing IPPS withdrawal")


def check_leaf(conn, certificate):
    """Match the provisioned leaf after platform CA and hostname checks."""
    expected = ssl.PEM_cert_to_DER_cert(Path(certificate).read_text())
    if conn.sock.getpeercert(binary_form=True) != expected:
        raise ssl.CertificateError("unapproved certificate replacement")


def check_rotation(rotated):
    for host in ADDRESSES:
        conn = http.client.HTTPSConnection(host, PORT, context=tls(), timeout=4)
        try:
            conn.connect()
            try:
                check_leaf(conn, "/tmp/original.crt")
            except ssl.CertificateError:
                if not rotated:
                    raise
            else:
                assert not rotated, "old certificate still accepted"
            check_leaf(conn, "/etc/cups/ssl/printlab.local.crt")
        finally:
            conn.close()
    if rotated:
        print("PASS A14 previous leaf rejected and approved renewal verified on IPv4 and IPv6")


def access(host, path, denied, operation=cups.IPP_OP_VALIDATE_JOB, uri=URI, job=None, auth=None,
           missing=False):
    conn = http.client.HTTPSConnection(host, PORT, context=tls(), timeout=4)
    try:
        if path == PATH:
            request = cups.IPPRequest(operation)
            request.add(cups.IPPAttribute(cups.IPP_TAG_OPERATION, cups.IPP_TAG_URI,
                                          "printer-uri", [uri]))
            if job is not None:
                request.add(cups.IPPAttribute(cups.IPP_TAG_OPERATION, cups.IPP_TAG_INTEGER,
                                              "job-id", [job]))
            buffer = io.BytesIO()
            request.writeIO(buffer.write)
            headers = {"Content-Type": "application/ipp", "Host": HOST}
            if auth == "approved":
                conn.connect()
                check_leaf(conn, "/etc/cups/ssl/printlab.local.crt")
                credential = Path("/tmp/fixture-credential").read_bytes().strip()
                headers["Authorization"] = "Basic " + base64.b64encode(b"lab:" + credential).decode()
            conn.request("POST", path, buffer.getvalue(), headers)
        else:
            conn.request("GET", path, headers={"Host": HOST})
        response = conn.getresponse()
        status = response.status
        body = response.read()
        assert b"fixture-private-marker" not in body
        if missing:
            assert denied and status == 200 and response.getheader("Content-Type") == "application/ipp"
            assert len(body) >= 8 and int.from_bytes(body[2:4], "big") == cups.IPP_STATUS_ERROR_NOT_FOUND
        elif auth == "challenge":
            assert status == 401 and response.getheader("WWW-Authenticate", "").startswith("Basic ")
        else:
            assert status == (403 if denied else 200), (operation, status)
        if auth == "approved" and not denied:
            assert response.getheader("Content-Type") == "application/ipp"
            assert len(body) >= 8 and int.from_bytes(body[2:4], "big") == cups.IPP_STATUS_OK
    finally:
        conn.close()


def tls():
    return ssl.create_default_context(cafile="/tmp/ca.crt")


def certificate_tests():
    for name, ctx, code in [(HOST, ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT), (20, 21)),
                            ("wrong.local", tls(), (62,))]:
        with socket.create_connection(("192.0.2.1", PORT), timeout=3) as raw:
            try:
                ctx.wrap_socket(raw, server_hostname=name).close()
            except ssl.SSLCertVerificationError as err:
                assert err.verify_code in code
            else:
                raise AssertionError("certificate unexpectedly trusted")
    clear = http.client.HTTPConnection(ADDRESSES[0], PORT, timeout=3)
    try:
        clear.request("GET", PATH)
        assert clear.getresponse().status >= 400
    except (http.client.RemoteDisconnected, ConnectionResetError):
        pass
    finally:
        clear.close()
    print("PASS A14 untrusted issuer, hostname mismatch and plaintext refusal")


def print_checks(family):
    if family == "4":
        certificate_tests()
    Path("/tmp/unknown.bin").write_bytes(b"synthetic")
    page = "/tmp/page.pbm" if RASTER else "/tmp/page.ps"
    if not RASTER:
        Path(page).write_bytes(PAYLOAD)
    result = subprocess.run(["ipptool", "-" + family, "-T", "4", "-t", "-f", page,
                             "-d", "page_format=" + FORMAT,
                             URI, "/tests/net03/print.test"], capture_output=True, timeout=25)
    if result.returncode:
        sys.exit("FAIL IPPS conformance checks on IPv" + family)
    print("PASS IPP capabilities, format validation, and submission")
    # This check makes no submission. Treat acceptance of raw input as a
    # release blocker even if the synthetic PostScript path works.
    raw = subprocess.run(["ipptool", "-" + family, "-T", "4", "-t",
                          URI, "/tests/net03/raw.test"], capture_output=True, timeout=10)
    if raw.returncode == 0:
        print("PASS A06 raw format rejected during validation")
    elif b"status-code = successful-ok " in raw.stdout:
        print("BLOCKED A06 raw format accepted during validation")
    else:
        sys.exit("FAIL raw format validation probe")


def mobile_formats(family):
    formats = ["application/pdf", "image/pwg-raster", "image/urf", "image/jpeg"]
    if RASTER:
        formats.append("application/postscript")
    for mime_type in formats:
        probe = subprocess.run([
            "ipptool", "-" + family, "-T", "4", "-t", "-d", "mobile_format=" + mime_type,
            URI, "/tests/net03/mobile-format.test",
        ], capture_output=True, timeout=8)
        if probe.returncode:
            sys.exit("FAIL NET-07 restricted mobile-format validation on IPv" + family)
    print("PASS NET-07 IPv" + family + " rejected PDF, PWG Raster, URF and JPEG validation")


if __name__ == "__main__":
    if os.getenv("LASERBRIDGE_DISPOSABLE_CLIENT") != "yes":
        sys.exit("Use bash tests/net03_lab.sh")
    mode = sys.argv[1]
    if mode in ("original", "rotated"):
        check_rotation(mode == "rotated")
    elif mode == "authenticated":
        for host in ADDRESSES:
            access(host, PATH, False, auth="challenge")
            access(host, PATH, False, auth="approved")
            access(host, PATH, True, cups.IPP_OP_GET_JOBS, auth="approved")
        print("PASS A05 IPPS challenge, authenticated validation and job privacy")
    elif mode == "discover":
        discover()
    elif mode in ("absent", "withdrawn"):
        if mode == "withdrawn":
            time.sleep(2)
        absent()
    elif mode in ("print4", "print6"):
        print_checks(mode[-1])
    elif mode in ("mobile4", "mobile6"):
        mobile_formats(mode[-1])
    elif mode in ("privacy4", "privacy6"):
        host = ADDRESSES[0 if mode == "privacy4" else 1]
        access(host, PATH, True, cups.IPP_OP_GET_JOBS)
        access(host, PATH, True, cups.IPP_OP_GET_JOB_ATTRIBUTES, job=int(sys.argv[2]))
        access(host, PATH, True, cups.IPP_OP_CREATE_JOB)
        access(host, PATH, True, cups.IPP_OP_PAUSE_PRINTER)
        access(host, PATH, True, uri=f"ipps://{HOST}:{PORT}/printers/Other",
               missing=sys.argv[3] == "1")
        print("PASS A05/A13 restricted IPP operations and alternate queue denied")
    elif mode == "denied":
        for host in ADDRESSES:
            access(host, PATH, True)
        print("PASS IPv4 and IPv6 validation requests denied with HTTP 403")
    elif mode == "access":
        for host in ADDRESSES:
            access(host, PATH, False)
            for path in ("/admin/", "/printers/Other"):
                access(host, path, True)
        print("PASS IPv4/IPv6 queue, admin and control queue ACLs")
    elif mode == "goodbye":
        goodbye()
    else:
        raise ValueError("unknown test mode")
