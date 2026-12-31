#!/usr/bin/python3 -I
"""Single-page PBM relay for a disposable, two-scheduler CUPS lab."""
import os
from pathlib import Path
import re
import signal
import sys
import tempfile

SOCKET = "/run/local/cups.sock"
STATE = "/run/ingress"
HEADER = b"P4\n4960 7016\n"
PIXELS = 620 * 7016
MARKER = b"FILTERED\n"
STOP = 4


def read_page(stream):
    # Accept only the minimal binary PBM subset. Never interpret a dimension
    # supplied by the client as an allocation or a read size.
    prefix = MARKER + HEADER
    if stream.read(len(prefix)) != prefix:
        return None
    data = stream.read(PIXELS + 1)
    if len(data) != PIXELS:
        return None
    return HEADER + data


def forward(stream, argv, state, cups):
    if (len(argv) != 6 or argv[4] != "1" or not re.fullmatch(r"[1-9][0-9]{0,9}", argv[1])
            or int(argv[1]) > 2147483647):
        return STOP
    page = read_page(stream)
    if page is None:
        return STOP
    # A local job might already exist if an acknowledgement is lost.
    # Reserve this ingress ID once per lab lifetime, even across restarts.
    with tempfile.NamedTemporaryFile(dir=state) as document:
        document.write(page)
        document.flush()
        try:
            fd = os.open(state / ("sent-" + argv[1]),
                         os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        except FileExistsError:
            return STOP
        os.close(fd)
        cups.setPasswordCB2(lambda *_: None)
        cups.setServer(SOCKET)
        conn = cups.Connection(host=SOCKET)
        job = conn.printFile("Target", document.name, "fixture",
                             {"document-format": "image/x-portable-bitmap"})
        return 0 if type(job) is int and job > 0 else STOP


def main():
    if (os.geteuid() != 1000 or os.getenv("DEVICE_URI") != "fixture:/sink"
            or not Path("/cups.pkg").is_file() or not Path(SOCKET).is_socket()):
        return STOP
    import cups
    signal.alarm(15)
    return forward(sys.stdin.buffer, sys.argv, Path(STATE), cups)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(STOP)
