# LaserBridge 1.0.0

A small, independent CUPS backend for the HP LaserJet 1018 USB printer on modern Linux. It handles device identification, firmware loading and transfer of already-rendered print data. It uses existing Foomatic/foo2zjs filters; it is not a replacement for them.

**Status:** experimental, open source. The original backend was used on CachyOS with CUPS 2.4.x and an HP LaserJet 1018 (USB VID:PID `03f0:4117`). Other models and distributions have not been validated. No affiliation with HP or OpenPrinting.

## Requirements

- Linux with the `usblp` kernel module and udev
- CUPS 2.x with legacy PPD/backend support
- Working Foomatic/foo2zjs-z1 filter and PPD for the LaserJet 1018
- `usb_printerid` (provided by a suitable foo2zjs installation), Bash, coreutils, util-linux and kmod
- Legitimately obtained LaserJet 1018 firmware in printer-ready .dl format at `/usr/lib/firmware/hp/sihp1018.dl`

Install dependencies from your distribution's trusted package sources. On Arch-based systems, see the [ArchWiki printer-specific guide](https://wiki.archlinux.org/title/CUPS/Printer-specific_problems). Review AUR packages before installing them. Firmware and third-party drivers are **not included** in this repository; their own licenses apply.

## Installation

Read the backend before installing it. CUPS runs it with root privileges.
For a new manual installation on Arch, first check [package ownership and
dependencies](docs/package-validation.md). If a working installation already
exists, preserve it and test changes on a separate disposable system.

```sh
git clone https://github.com/omerk-c/laserbridge.git
cd laserbridge
bash -n laserbridge
command -v usb_printerid
sudo test -s /usr/lib/firmware/hp/sihp1018.dl
```

Stop if a prerequisite is missing or conflicts with the existing installation.
Only proceed on a system where you intend to install and restart CUPS.

```sh
sudo bash tools/install.sh
sudo systemctl enable --now cups.service
sudo systemctl restart cups.service
LC_ALL=C lpinfo -v
LC_ALL=C lpinfo -m | grep -i 'LaserJet 1018'
```

Create a printer in the [local CUPS administration interface](http://localhost:631/admin), select the LaserBridge device (`laserbridge:/1018`) and choose the HP LaserJet 1018 Foomatic/foo2zjs-z1 PPD. Do not choose a raw or IPP Everywhere queue: this printer needs rendered data. Use one queue per physical printer. The default URI requires one matching printer. Local queues can bind to USB ports as described in the [USB profiles guide](docs/usb-profiles.md).

Check the queue and send a PDF (replace the example filename and queue name if needed):

```sh
LC_ALL=C lpstat -t
LC_ALL=C lp -d LaserBridge1018 -o media=A4 -o sides=one-sided example.pdf
```

## Troubleshooting

- Connect and power on the printer. Check `lsusb` for `03f0:4117`, and `ls /dev/usb/lp*` for the character device.
- If firmware loading fails, verify the correct printer-ready firmware file, its availability and access. Do not flash unrelated firmware.
- Check `sudo journalctl -u cups.service` or the configured CUPS error log. Remove usernames, serial numbers, job titles and other personal information before sharing logs.
- If the CUPS web interface lists the printer but a Turkish-locale desktop client does not, see [CUPS issue #1884](https://github.com/OpenPrinting/cups/issues/1884). Try `LC_ALL=C.UTF-8 lpstat -t`; launch affected applications in a new process with that environment if needed. This is a CUPS/client issue, not a firmware fix. Prefer a distribution update containing the upstream fix when available.
- Avoid running another USB backend against the same device while LaserBridge is printing.

## How it works

1. Advertises a CUPS device URI in discovery mode.
2. Loads usblp and identifies the matching character device via sysfs/udev.
3. Checks the model and firmware marker. After a firmware transfer it verifies the USB parent, model and marker again. A changed target stops the job.
4. Transfers the job file or standard input to the USB device using bounded timeouts.

## Limitations

Discovery advertises the supported model even when unplugged. The backend locks the selected port for the job and expects the device node and USB parent to remain stable across a ten-second firmware wait. It accepts the exact model as a standalone field or in an `MDL` or `MODEL` field. Confirm compatibility with the target printer before replacing a working installation. Successful transfer is not proof of physical page completion. The backend does not separately implement copy counting, advanced status polling, CUPS side-channel handling or dynamic printer selection. Retrying a partially transferred job can duplicate pages. CUPS legacy driver support may change; the backend is not a CUPS 3 Printer Application.

## Uninstallation

For manual installations, confirm that no queue still needs the backend.
Remove only a dedicated test queue that you created. The removal script
leaves queues intact. Use the owning package manager for packaged files.

```sh
sudo bash tools/uninstall.sh
sudo systemctl restart cups.service
```

Restore any prior installation from its verified backup during maintenance.

## License

The LaserBridge source code and project documentation are released under the MIT license. HP firmware, CUPS, Foomatic and foo2zjs are separate components governed by their own licenses.

## Version 1.0.0 tools

- [Türkçe rehber](docs/README.tr.md)
- `sudo bash tools/install.sh`: checks dependencies and installs the root-only backend; it does not replace different code without `--replace`. It does not create a queue.
- `bash tools/diagnose.sh`: read-only, limited diagnostics to stdout.
- `sudo bash tools/uninstall.sh`: removes only an identical installed backend. For a package-managed installation use the package manager instead.
- [Arch package validation](docs/package-validation.md) covers dependency checks and the disposable installation and removal lab.
- `python3 -B -m unittest discover -s tests -v`: offline regression suite.
- `bash tools/test.sh` runs the offline checks and optional Ghostscript render. Diagnostics run only with `--help`.
- [Test guide](docs/TESTING.md) — offline tests and physical acceptance checklist.
- [Changelog](CHANGELOG.md)

## Experimental network controller

The [controller guide](docs/controller.md) covers read-only queue inspection,
sharing plans and reversible staging in a disconnected CUPS lab. Network
activation is disabled. The controller is separate from the 1.0.0 installer.

The [IPPS and DNS-SD lab](docs/network-clients.md) exercises two isolated
client networks with synthetic queues. The stock MIME database still
permits raw format validation. A restricted test database rejects it.
**Network release remains blocked.** See the [NET-04 security review](docs/security-review.md)
for regression results, CI coverage and remaining risks.


Use `laserbridgectl capabilities --queue Unit` to inspect the formats and
IPP operations advertised by a local queue. See the
[mobile validation guide](docs/mobile-validation.md) for client tests and
the local management boundary.

The [release readiness guide](docs/release-readiness.md) lists the Linux
test matrix, IPPS trust checks and remaining hardware and network gates.
