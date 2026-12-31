"""Offline regression tests. Only a temporary copy of the backend is modified.

Replace the hardcoded device/sysfs paths, PATH and character-device test
with private fixtures; never invoke the production print path or real USB.
"""
import fcntl
import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
BACKEND = ROOT / "laserbridge"


class BackendTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.node = self.root / "dev/usb/lp0"
        self.node.parent.mkdir(parents=True)
        self.node.touch()
        self.usb = self.root / "sys/devices/1-2"
        self.locks = self.root / "locks"
        self.usb.mkdir(parents=True)
        (self.usb / "idVendor").write_text("03f0\n")
        (self.usb / "idProduct").write_text("4117\n")
        self.firmware = self.root / "firmware"
        self.firmware.write_bytes(b"mock firmware")
        self.job = self.root / "job"
        self.job.write_bytes(b"fake print data")
        self.log = self.root / "transfers"
        self.loaded = self.root / "loaded"
        self.env = dict(PATH="/usr/bin:/bin", MOCK_LOG=str(self.log), MOCK_LOADED=str(self.loaded),
                        MOCK_NODE=str(self.node), MOCK_USB=str(self.usb), MOCK_DD_NODE=str(self.root / "destination"))
        # A fixture-only copy: redirect every hardware-specific path.
        s = BACKEND.read_text()
        for original, replacement in (
            ('[ "$EUID" -eq 0 ]', '[ "$EUID" -ge 0 ]'),
            ("lock_root=/run/laserbridge", f"lock_root={self.locks}"),
            ("export PATH=/usr/bin:/usr/sbin", f"export PATH={self.bin}:/usr/bin:/usr/sbin"),
            ("/usr/lib/firmware/hp/sihp1018.dl", str(self.firmware)),
            ("/dev/usb/lp*", str(self.root / "dev/usb/lp*")),
            ('[ -c "$node" ]', '[ -f "$node" ]'),
            ('path="/sys$devpath"', f'path="{self.root}/sys$devpath"'),
            ("/sys/*", str(self.root / "sys/*")),
        ):
            self.assertEqual(s.count(original), 1, "Review backend fixture isolation")
            s = s.replace(original, replacement)
        self.script = self.root / "backend"
        self.script.write_text(s)
        self.mock("modprobe", 'exit "${MOCK_MODPROBE:-0}"')
        self.mock("udevadm", '''
if [[ -f "$MOCK_LOADED" && ${MOCK_CHANGE:-} == parent ]]; then
    echo /devices/1-3/interface
elif [[ ${MOCK_CHANGE:-} == path ]]; then
    echo /devices/1-3/../1-2/interface
elif [[ ${!#} == */lp1 ]]; then
    echo /devices/1-3/interface
else
    echo /devices/1-2/interface
fi
''')
        self.mock("usb_printerid", '''
echo fixture-private-marker >&2
if [[ -f "$MOCK_LOADED" && ${MOCK_CHANGE:-} == model ]]; then
    echo 'MDL:Other;DES:HP LaserJet 1018;FWVER:1;'
    exit 0
fi
case "${MOCK_ID:-normal}" in
  description) echo 'MDL:HP LaserJet 1018;DES:FWVER:1;';;
  empty) echo 'MDL:HP LaserJet 1018;FWVER: ;';;
  versions) echo 'MDL:HP LaserJet 1018;FWVER:1;FWVER:2;';;
  ieee) echo 'MFG:Fixture;MDL:HP LaserJet 1018;FWVER:1;';;
  conflict) echo 'MDL:HP LaserJet 1018;MODEL:Other;FWVER:1;';;
  suffix) echo 'MDL:HP LaserJet 10180;FWVER:1;';;
  wrong) echo 'Other printer';;
  fail) exit 1;;
  nofw) echo 'HP LaserJet 1018';;
  *) if [[ -f "$MOCK_LOADED" || ${MOCK_READY:-1} == 1 ]]; then
       echo 'HP LaserJet 1018;FWVER:1;'
     else echo 'HP LaserJet 1018'; fi;;
esac
''')
        self.mock("sleep", '''
case "${MOCK_CHANGE:-}" in
  unplug) rm "$MOCK_NODE";;
  product) echo 0000 > "$MOCK_USB/idProduct";;
  interrupt) exit 1;;
  reused) mv "$MOCK_NODE" "$MOCK_NODE.old"; touch "$MOCK_NODE";;
esac
''')
        self.mock("timeout", 'shift 3; exec "$@"')
        self.mock("dd", '''
echo fixture-private-marker >&2
[[ ${MOCK_DD_FAIL:-0} == 0 ]] || exit 1
if [[ -n ${MOCK_PARTIAL:-} ]]; then
    printf x >> "$MOCK_LOG"
    case "$MOCK_PARTIAL" in
      cancel) kill -TERM "$$";;
      stall) exec /usr/bin/sleep 3;;
    esac
    exit 1
fi
src=''
for x in "$@"; do
    case "$x" in
        if=*) src=${x#if=};;
        of=*) printf '%s\n' "${x#of=}" > "$MOCK_DD_NODE";;
    esac
done
if [[ -n "$src" ]]; then
  cat "$src" >> "$MOCK_LOG"
  if [[ "$src" == */firmware ]]; then touch "$MOCK_LOADED"; fi
else
  cat >> "$MOCK_LOG"
fi
''')

    def mock(self, name, body):
        p = self.bin / name
        p.write_text("#!/bin/bash\n" + body + "\n")
        p.chmod(0o700)

    def run_job(self, *, filename=True, data=b"", **env):
        args = ["bash", str(self.script), "1", "test", "test", "1", ""]
        if filename:
            args.append(str(self.job))
        return subprocess.run(args, input=data, capture_output=True,
                              env=dict(self.env, **env), timeout=5)

    def test_discovery(self):
        p = subprocess.run(["bash", str(BACKEND)], capture_output=True, check=True)
        self.assertIn(b"laserbridge:/1018", p.stdout)

    def test_bad_arguments(self):
        p = subprocess.run(["bash", str(BACKEND), "invalid"], capture_output=True)
        self.assertEqual(p.returncode, 1)

    def test_ready_printer(self):
        self.assertEqual(self.run_job().returncode, 0)
        self.assertEqual(self.log.read_bytes(), self.job.read_bytes())

    def test_firmware_then_job(self):
        self.assertEqual(self.run_job(MOCK_READY="0").returncode, 0)
        self.assertEqual(self.log.read_bytes(), self.firmware.read_bytes() + self.job.read_bytes())

    def test_stdin_job(self):
        self.assertEqual(self.run_job(filename=False, data=b"stdin job").returncode, 0)
        self.assertEqual(self.log.read_bytes(), b"stdin job")

    def test_wrong_usb_product(self):
        (self.usb / "idProduct").write_text("0000")
        self.assertEqual(self.run_job().returncode, 6)
        self.assertFalse(self.log.exists())

    def test_unplugged(self):
        self.node.unlink()
        self.assertEqual(self.run_job().returncode, 6)
        self.assertFalse(self.log.exists())

    def test_wrong_identity(self):
        self.assertEqual(self.run_job(MOCK_ID="wrong").returncode, 4)
        self.assertFalse(self.log.exists())

    def test_ieee_model_and_private_diagnostics(self):
        result = self.run_job(MOCK_ID="ieee")
        self.assertEqual(result.returncode, 0)
        self.assertNotIn(b"fixture-private-marker", result.stdout + result.stderr)

    def test_wrong_or_conflicting_model(self):
        for identity in ("suffix", "conflict"):
            self.assertEqual(self.run_job(MOCK_ID=identity).returncode, 4)
        self.assertFalse(self.log.exists())

    def test_replaced_target_after_firmware(self):
        other = self.usb.with_name("1-3")
        other.mkdir()
        for field in ("idVendor", "idProduct"):
            (other / field).write_bytes((self.usb / field).read_bytes())
        for change in ("model", "product", "parent", "unplug", "interrupt", "reused"):
            with self.subTest(change=change):
                self.loaded.unlink(missing_ok=True)
                self.log.unlink(missing_ok=True)
                self.node.touch()
                (self.usb / "idProduct").write_text("4117")
                result = self.run_job(MOCK_READY="0", MOCK_CHANGE=change)
                self.assertEqual(result.returncode, 4)
                self.assertEqual(self.log.read_bytes(), self.firmware.read_bytes())
                self.assertNotIn(b"fixture-private-marker", result.stdout + result.stderr)

    def test_reconnect_requires_new_invocation(self):
        self.node.unlink()
        self.assertEqual(self.run_job().returncode, 6)
        self.assertFalse(self.log.exists())
        self.node.touch()
        self.assertEqual(self.run_job().returncode, 0)
        self.assertEqual(self.log.read_bytes(), self.job.read_bytes())

    def test_symlink_node(self):
        self.node.unlink()
        self.node.symlink_to(self.job)
        self.assertEqual(self.run_job().returncode, 6)
        self.assertFalse(self.log.exists())

    def test_partial_write_and_interrupted_writer(self):
        for reason in ("error", "cancel"):
            with self.subTest(reason=reason):
                self.log.unlink(missing_ok=True)
                result = self.run_job(MOCK_PARTIAL=reason)
                self.assertEqual(result.returncode, 4)
                self.assertEqual(self.log.read_bytes(), b"x")
                self.assertNotIn(b"fixture-private-marker", result.stdout + result.stderr)

    def test_real_timeout_after_partial_write(self):
        # Shorten only the fixture timeout. Record that coreutils expired.
        self.mock("timeout", """
if [[ $3 == 300s && $4 == dd ]]; then
    shift 3
    /usr/bin/timeout -k 1s 0.5s "$@"
    rc=$?
    echo "$rc" > "$MOCK_LOG.status"
    exit "$rc"
fi
exec /usr/bin/timeout "$@"
""")
        result = self.run_job(MOCK_PARTIAL="stall")
        self.assertEqual(result.returncode, 4)
        self.assertEqual(self.log.read_bytes(), b"x")
        self.assertEqual(self.log.with_suffix(".status").read_text().strip(), "124")

    def test_missing_firmware(self):
        self.firmware.unlink()
        self.assertEqual(self.run_job(MOCK_READY="0").returncode, 4)
        self.assertFalse(self.log.exists())

    def test_firmware_verification(self):
        self.assertEqual(self.run_job(MOCK_ID="nofw").returncode, 4)
        self.assertEqual(self.log.read_bytes(), self.firmware.read_bytes())

    def test_usb_query_failure(self):
        self.assertEqual(self.run_job(MOCK_ID="fail").returncode, 4)
        self.assertFalse(self.log.exists())

    def test_transfer_failure(self):
        self.assertEqual(self.run_job(MOCK_DD_FAIL="1").returncode, 4)
        self.assertFalse(self.log.exists())

    def add_second_printer(self):
        other_node = self.node.with_name("lp1")
        other_node.touch()
        other_device = self.usb.with_name("1-3")
        other_device.mkdir()
        for field in ("idVendor", "idProduct"):
            (other_device / field).write_bytes((self.usb / field).read_bytes())
        return other_node

    def test_unknown_profile_and_invalid_port(self):
        for uri in ("laserbridge:/1020", "laserbridge:/1018?port=../1-2",
                    "laserbridge:/1018?port=1-2&port=1-3", "laserbridge://host/1018",
                    "laserbridge:/1018?port=%31-2", ""):
            with self.subTest(uri=uri):
                result = self.run_job(DEVICE_URI=uri, MOCK_MODPROBE="1")
                self.assertEqual(result.returncode, 4)
                self.assertNotIn(b"Kernel module", result.stderr)
                self.assertFalse(self.log.exists())

    def test_unbound_ambiguity_and_bound_routing(self):
        other_node = self.add_second_printer()
        self.assertEqual(self.run_job().returncode, 4)
        self.assertFalse(self.log.exists())
        self.assertEqual(self.run_job(DEVICE_URI="laserbridge:/1018?port=1-4").returncode, 6)
        self.assertFalse(self.log.exists())
        self.assertEqual(self.run_job(DEVICE_URI="laserbridge:/1018?port=1-3").returncode, 0)
        self.assertEqual((self.root / "destination").read_text().strip(), str(other_node))

    def test_port_locks_are_shared_by_queues_but_separate_by_port(self):
        self.add_second_printer()
        self.locks.mkdir(mode=0o700)
        port = self.locks / "1-2"
        port.mkdir(mode=0o700)
        lock = os.open(port, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertEqual(self.run_job(DEVICE_URI="laserbridge:/1018?port=1-2").returncode, 6)
            self.assertFalse(self.log.exists())
            self.assertEqual(self.run_job(DEVICE_URI="laserbridge:/1018?port=1-3").returncode, 0)
        finally:
            os.close(lock)
        self.assertEqual(self.run_job(DEVICE_URI="laserbridge:/1018?port=1-2").returncode, 0)

    def test_unsafe_lock_path_and_invalid_sysfs_path_refused(self):
        self.assertEqual(self.run_job(MOCK_CHANGE="path").returncode, 6)
        self.locks.symlink_to(self.root, target_is_directory=True)
        self.assertEqual(self.run_job().returncode, 4)
        self.assertFalse(self.log.exists())

    def test_unsafe_firmware_and_conflicting_markers_refused(self):
        self.firmware.chmod(0o666)
        self.assertEqual(self.run_job(MOCK_READY="0").returncode, 4)
        self.firmware.chmod(0o600)
        self.assertEqual(self.run_job(MOCK_ID="versions").returncode, 4)
        self.assertFalse(self.log.exists())
        self.firmware.unlink()
        self.firmware.symlink_to(self.job)
        self.assertEqual(self.run_job(MOCK_READY="0").returncode, 4)
        self.assertFalse(self.log.exists())

    def test_empty_marker_and_description_do_not_authorize_printing(self):
        for descriptor in ("empty", "description"):
            self.log.unlink(missing_ok=True)
            self.assertEqual(self.run_job(MOCK_ID=descriptor).returncode, 4)
            self.assertEqual(self.log.read_bytes(), self.firmware.read_bytes())

    def test_module_failure(self):
        self.assertEqual(self.run_job(MOCK_MODPROBE="1").returncode, 4)
        self.assertFalse(self.log.exists())


if __name__ == "__main__":
    unittest.main()
