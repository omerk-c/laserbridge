#!/usr/bin/python3 -I
"""Lab-only CUPS backend for one fixed, filtered synthetic page."""
import os
import sys
import tempfile
from pathlib import Path

import cups

SOCKET = "/run/local/cups.sock"
PAGE = b"%!PS-Adobe-3.0\n%%Pages: 1\n72 72 72 72 rectfill\nshowpage\n"


def main():
    # Neither destination nor downstream options come from the network job.
    if (os.getenv("DEVICE_URI") != "fixture:/sink" or len(sys.argv) != 6
            or sys.argv[4] != "1" or not Path(SOCKET).is_socket()
            or not Path("/cups.pkg").is_file()):
        return 4
    expected = b"FILTERED\n" + PAGE
    data = sys.stdin.buffer.read(len(expected) + 1)
    if data != expected:
        return 4
    cups.setPasswordCB2(lambda *_: None)
    cups.setServer(SOCKET)
    conn = cups.Connection(host=SOCKET)
    with tempfile.NamedTemporaryFile(dir="/tmp") as page:
        page.write(data[len(b"FILTERED\n"):])
        page.flush()
        job = conn.printFile("Target", page.name, "fixture",
                             {"document-format": "application/postscript"})
    return 0 if job > 0 else 4


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        # Stop the fixture queue instead of retrying an ambiguous handoff.
        sys.exit(4)
