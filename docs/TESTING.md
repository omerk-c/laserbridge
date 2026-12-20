# Validation checklist

Automated tests use temporary fixture files and stub commands; no root, USB or print jobs are involved. Ghostscript checks the provided A4 PostScript page with the nullpage device.

Run: `python3 -m unittest discover -s tests -v` and `gs -dSAFER -dBATCH -dNOPAUSE -sDEVICE=nullpage tests/a4-test.ps`.

Local v1.0.0 verification: 13/13 mock/discovery tests passed, Bash syntax passed, A4 nullpage render passed, package recipe staging and hashes passed. The native Arch makepkg build and real installation/removal were not run in the Debian-based build environment.

Hardware acceptance (NOT RUN for v1.0.0 in the build environment):
- Verify the USB VID/PID, correct firmware with legitimate provenance, and CUPS queue.
- Power-cycle printer three times; verify firmware loads and another job does not unnecessarily reload it.
- Print the A4 page at actual size using `LC_ALL=C lp -d LaserBridge1018 -o media=A4 -o sides=one-sided tests/a4-test.ps`. The marked horizontal edge should measure 100 mm.
- Print a multi-page PDF; verify count, order, scale, and legibility.
- Check unplug/reconnect and reboot recovery; check that the wrong USB printer is never selected.
- Verify the existing queue and unrelated devices remain unchanged after uninstall.
- Never share raw CUPS logs, serial numbers or job titles publicly.

A successful mocked transfer or nullpage render is not a physical print test. Partial transfers and retries can duplicate output.
