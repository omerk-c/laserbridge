"""Offline checks for bounded PBM input and ambiguous CUPS responses."""
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from net03 import raster


class Raster(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.state = Path(directory.name)
        self.cups = Mock()
        self.submit = self.cups.Connection.return_value.printFile
        self.args = ["fixture", "17", "private", "private", "1", "private"]
        self.header = b"FILTERED\nP4\n4960 7016\n"
        self.data = bytes(range(256)) * (4349920 // 256) + bytes(range(4349920 % 256))

    def send(self, payload, args=None):
        return raster.forward(io.BytesIO(payload), args or self.args, self.state, self.cups)

    def test_only_pixels_and_fixed_metadata_reach_local_scheduler(self):
        def inspect(queue, path, title, options):
            self.assertEqual((queue, title, options),
                             ("Target", "fixture", {"document-format": "image/x-portable-bitmap"}))
            self.assertEqual(Path(path).read_bytes(), b"P4\n4960 7016\n" + self.data)
            self.assertEqual(Path(path).stat().st_mode & 0o777, 0o600)
            return 38

        self.submit.side_effect = inspect
        self.assertEqual(self.send(self.header + self.data), 0)
        self.cups.Connection.assert_called_once_with(host="/run/local/cups.sock")
        self.assertEqual(self.send(self.header + self.data), 4)
        self.submit.assert_called_once()
        self.assertEqual([p.name for p in self.state.iterdir()], ["sent-17"])
        self.assertEqual((self.state / "sent-17").stat().st_size, 0)

    def test_header_and_size_are_exact(self):
        for data in (self.data[:-1], self.data + b"X", self.data + self.header + self.data):
            self.assertEqual(self.send(self.header + data), 4)
        for header in (b"", b"P4\n4960 7016\n", b"FILTERED\n%!PS",
                       b"FILTERED\nP4\n4961 7016\n", b"FILTERED\nP4\n# note\n4960 7016\n",
                       b"FILTERED\nP4\n999999999999 999999999999\n"):
            self.assertEqual(self.send(header + self.data), 4)
        self.cups.Connection.assert_not_called()
        self.assertEqual(list(self.state.iterdir()), [])

    def test_no_unbounded_read(self):
        source = io.BytesIO(self.header + self.data + b"X" * 1000)
        self.assertIsNone(raster.read_page(source))
        self.assertEqual(len(source.read()), 999)

    def test_bad_id_file_argument_and_extra_copies(self):
        for bad in ["../a", "1\n", "0", "01", "2147483648", "1" * 1000]:
            self.assertEqual(self.send(self.header + self.data, ["fixture", bad, *self.args[2:]]), 4)
        self.assertEqual(self.send(self.header + self.data, [*self.args, "/tmp/other"]), 4)
        self.assertEqual(self.send(self.header + self.data, [*self.args[:4], "2", ""]), 4)
        self.cups.Connection.assert_not_called()

    def test_uncertain_acknowledgement_prevents_resubmission(self):
        self.submit.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.send(self.header + self.data)
        self.assertEqual(self.send(self.header + self.data), 4)
        self.submit.assert_called_once()
        self.assertEqual([p.name for p in self.state.iterdir()], ["sent-17"])

    def test_existing_symlink_refuses_submission(self):
        (self.state / "sent-17").symlink_to(self.state / "unrelated")
        self.assertEqual(self.send(self.header + self.data), 4)
        self.assertFalse((self.state / "unrelated").exists())
        self.cups.Connection.assert_not_called()
