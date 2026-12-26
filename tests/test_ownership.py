"""Manual installation guards with a private mock package database."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class OwnershipTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.target = self.folder / "backend" / "laserbridge"
        self.target.parent.mkdir()
        self.guard = self.folder / "check"
        source = (ROOT / "tools/check-ownership.sh").read_text()
        fixed = "export PATH=/usr/bin:/usr/sbin:/bin:/sbin"
        self.assertEqual(source.count(fixed), 1)
        self.guard.write_text(source.replace(fixed, f"export PATH={self.folder}:/usr/bin:/bin"))
        self.pacman = self.folder / "pacman"
        self.pacman.write_text("""#!/bin/bash
if [[ $1 == -Qq ]]; then
    [[ $CASE != unavailable ]] || exit 1
    echo fixture
    exit 0
fi
[[ $1 == -Qqo && $2 == -- && $3 == "$TARGET" ]] || exit 2
case "$CASE" in
  owned) echo private-marker; exit 0;;
  unowned) echo "error: No package owns $3" >&2; exit 1;;
  error) echo private-marker >&2; exit 1;;
  warning) echo private-marker >&2; echo "error: No package owns $3" >&2; exit 1;;
  *) exit 2;;
esac
""")
        self.pacman.chmod(0o700)

    def check(self, case, allowed=False):
        result = subprocess.run(["/bin/bash", str(self.guard), str(self.target)],
                                env={"TARGET": str(self.target), "CASE": case},
                                capture_output=True, timeout=4)
        self.assertEqual(result.returncode, 0 if allowed else 1)
        self.assertNotIn(b"private-marker", result.stdout + result.stderr)
        self.assertNotIn(str(self.folder).encode(), result.stdout + result.stderr)

    def test_owned_even_when_missing(self):
        self.check("owned")
        self.target.write_bytes(b"fixture")
        self.check("owned")
        self.assertEqual(self.target.read_bytes(), b"fixture")

    def test_positive_unowned_response(self):
        self.check("unowned", True)
        self.target.touch()
        self.check("unowned", True)

    def test_unknown_database_response(self):
        for case in ("unavailable", "warning", "error", "unexpected"):
            with self.subTest(case=case):
                self.check(case)

    def test_symlink_and_non_regular_target(self):
        self.target.symlink_to(self.guard)
        self.check("unowned")
        self.target.unlink()
        self.target.mkdir()
        self.check("unowned")

    def test_redirected_backend_directory(self):
        self.target.parent.rmdir()
        self.target.parent.symlink_to(self.folder)
        self.check("unowned")
