"""Offline regression tests. Only a temporary copy of the backend is modified.

Replace the hardcoded device/sysfs paths, PATH and character-device test
with private fixtures; never invoke the production print path or real USB.
"""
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
        self.usb = self.root / "sys/device"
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
                        MOCK_NODE=str(self.node), MOCK_USB=str(self.usb))
        # A fixture-only copy: redirect every hardware-specific path.
        s = BACKEND.read_text()
        for original, replacement in (
            ("export PATH=/usr/bin:/usr/sbin", f"export PATH={self.bin}:/usr/bin:/usr/sbin"),
            ("/usr/lib/firmware/hp/sihp1018.dl", str(self.firmware)),
            ("/dev/usb/lp*", str(self.root / "dev/usb/lp*")),
            ('[ -c "$node" ]', '[ -f "$node" ]'),
            ('path="/sys$path"', f'path="{self.root}/sys$path"'),
            ("/sys/*", str(self.root / "sys/*")),
        ):
            self.assertEqual(s.count(original), 1, "Review backend fixture isolation")
            s = s.replace(original, replacement)
        self.script = self.root / "backend"
        self.script.write_text(s)
        self.mock("modprobe", 'exit "${MOCK_MODPROBE:-0}"')
        self.mock("udevadm", '''
if [[ -f "$MOCK_LOADED" && ${MOCK_CHANGE:-} == parent ]]; then
    echo /other/interface
else
    echo /device/interface
fi
''')
        self.mock("usb_printerid", '''
echo fixture-private-marker >&2
if [[ -f "$MOCK_LOADED" && ${MOCK_CHANGE:-} == model ]]; then
    echo 'MDL:Other;DES:HP LaserJet 1018;FWVER:1;'
    exit 0
fi
case "${MOCK_ID:-normal}" in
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
for x in "$@"; do case "$x" in if=*) src=${x#if=};; esac; done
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
        other = self.usb.with_name("other")
        other.mkdir()
        for field in ("idVendor", "idProduct"):
            (other / field).write_bytes((self.usb / field).read_bytes())
        for change in ("model", "product", "parent", "unplug", "interrupt"):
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

    def test_module_failure(self):
        self.assertEqual(self.run_job(MOCK_MODPROBE="1").returncode, 4)
        self.assertFalse(self.log.exists())


if __name__ == "__main__":
    unittest.main()
