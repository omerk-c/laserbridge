"""Offline A02-A04 with an injected connection and a private temporary journal."""
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from test_controller import Connection, ctl, printer
from test_plan import ARGS

STAGE = ["apply", *ARGS, "--stage-only"]


class Transactions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / ctl.JOURNAL
        self.folder = os.open(self.root, os.O_DIRECTORY)
        self.addCleanup(os.close, self.folder)
        self.conn = Connection()
        self.conn.queues["Other"] = {**printer("Other"), "device-uri": "synthetic:control"}
        self.control = self.conn.queues["Other"].copy()
        self.unit = self.conn.queues["Unit"]
        self.conn.setPrinterShared = Mock(side_effect=self.write)
        self.profile = self.enterContext(patch.object(ctl, "preflight", return_value="socket-only"))
        self.link = self.enterContext(patch.object(ctl, "local_link", return_value=(4, 24)))

    def write(self, name, value):
        self.assertEqual(name, "Unit")
        self.unit["printer-is-shared"] = value
        self.unit["printer-config-change-time"] += 1

    def tx(self, argv):
        return ctl.transact(ctl.parse(argv), self.conn, self.folder)

    def preview(self):
        return self.tx([*STAGE, "--dry-run"])["transaction"]

    def apply(self, txid):
        return self.tx([*STAGE, "--maintenance", "--transaction", txid])

    def rollback(self, txid, flag="--maintenance"):
        return self.tx(["rollback", "--transaction", txid, flag])

    def test_repeat_and_restore(self):
        txid = self.preview()
        self.assertEqual(self.preview(), txid)
        self.assertFalse(self.path.exists())
        self.conn.setPrinterShared.assert_not_called()
        self.assertEqual(self.apply(txid)["state"], "staged")
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        inode = self.path.stat().st_ino
        self.assertEqual(self.apply(txid)["state"], "unchanged")
        self.assertEqual(self.rollback(txid, "--dry-run")["state"], "preview")
        self.assertEqual(inode, self.path.stat().st_ino)
        self.assertEqual(self.rollback(txid)["state"], "restored")
        self.assertEqual(self.rollback(txid)["state"], "unchanged")
        self.assertFalse(self.unit["printer-is-shared"])
        self.assertEqual(self.conn.queues["Other"], self.control)
        self.assertEqual(self.conn.setPrinterShared.call_count, 2)
        self.assertNotEqual(txid, self.preview())
        with self.assertRaisesRegex(ctl.Refused, "stale_transaction"):
            self.apply(txid)

    def test_non_root_before_connect(self):
        connect = Mock()
        with patch.object(ctl.os, "geteuid", return_value=1001):
            for argv in ([*STAGE, "--dry-run"], [*STAGE, "--maintenance", "--transaction", "a"*64],
                         ["rollback", "--maintenance", "--transaction", "b"*64]):
                with self.assertRaisesRegex(ctl.Refused, "administrator_required"):
                    ctl.execute(ctl.parse(argv), connect)
        connect.assert_not_called()

    def test_no_implicit_apply_or_network_enable(self):
        for argv in (STAGE, ["apply", *ARGS, "--dry-run"], [*STAGE, "--maintenance"],
                     [*STAGE, "--dry-run", "--maintenance"], ["rollback", "--dry-run"],
                     ["rollback", "--transaction", "../bad", "--maintenance"]):
            with self.assertRaises(ctl.Refused):
                ctl.parse(argv)

    def test_stale_approval_and_link_drift(self):
        identifier = self.preview()
        self.unit["printer-op-policy"] = "new"
        with self.assertRaisesRegex(ctl.Refused, "stale"):
            self.apply(identifier)
        self.unit["printer-op-policy"] = "default"
        self.link.side_effect = [(4, 24), (4, 24), (5, 24)]
        with self.assertRaisesRegex(ctl.Refused, "interface_changed"):
            self.apply(identifier)
        self.conn.setPrinterShared.assert_not_called()

    def test_unowned_share_or_conflicting_queue(self):
        self.unit["printer-is-shared"] = True
        self.assertIn("already_shared_unmanaged", self.tx([*STAGE, "--dry-run"])["blockers"])
        self.assertFalse(self.path.exists())

    def test_no_clobber(self):
        identifier = self.preview()
        self.apply(identifier)
        self.unit["printer-op-policy"] = "external"
        with self.assertRaisesRegex(ctl.Refused, "state_changed"):
            self.rollback(identifier)
        self.assertEqual(self.conn.setPrinterShared.call_count, 1)
        self.assertTrue(self.unit["printer-is-shared"])

    def test_failure_after_ipp(self):
        def fail_after(name, value):
            self.write(name, value)
            raise OSError("ambiguous")

        self.conn.setPrinterShared.side_effect = fail_after
        identifier = self.preview()
        for action in (self.apply, self.apply, self.rollback):
            with self.assertRaisesRegex(ctl.Refused, "recovery_required"):
                action(identifier)
        self.conn.setPrinterShared.assert_called_once()
        self.assertEqual(ctl.load_record(self.folder)["phase"], "applying")

    def test_rollback_interruption(self):
        identifier = self.preview()
        self.apply(identifier)
        self.conn.setPrinterShared.side_effect = OSError("disconnected")
        for _ in range(2):
            with self.assertRaisesRegex(ctl.Refused, "recovery_required"):
                self.rollback(identifier)
        self.assertTrue(self.unit["printer-is-shared"])
        self.assertEqual(ctl.load_record(self.folder)["phase"], "restoring")
        self.assertEqual(self.conn.setPrinterShared.call_count, 2)

    def test_recheck_after_prepare(self):
        identifier = self.preview()
        self.profile.side_effect = ["socket-only", "socket-only", "changed"]
        with self.assertRaisesRegex(ctl.Refused, "recovery_required"):
            self.apply(identifier)
        self.conn.setPrinterShared.assert_not_called()

    def test_reject_unknown_scheduler(self):
        self.unit["cups-version"] = "unknown"
        with self.assertRaisesRegex(ctl.Refused, "untested_scheduler"):
            self.preview()
        self.assertFalse(self.path.exists())

    def test_missing_or_stale_rollback(self):
        with self.assertRaisesRegex(ctl.Refused, "unknown_transaction"):
            self.rollback("0"*64)
        self.apply(self.preview())
        with self.assertRaisesRegex(ctl.Refused, "unknown_transaction"):
            self.rollback("0"*64)

    def test_reject_invalid_configuration(self):
        self.profile.side_effect = ctl.Refused("unsupported_configuration")
        with self.assertRaisesRegex(ctl.Refused, "unsupported_configuration"):
            self.preview()
        self.conn.setPrinterShared.assert_not_called()

    def test_storage_failure_before_write(self):
        identifier = self.preview()
        with patch.object(ctl.os, "fsync", side_effect=OSError):
            with self.assertRaises(OSError):
                self.apply(identifier)
        self.conn.setPrinterShared.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_final_journal_replace_failure(self):
        identifier = self.preview()
        replace = os.replace

        def fail_after_ipp(*args, **kwargs):
            if self.unit["printer-is-shared"]:
                raise OSError("synthetic storage failure")
            replace(*args, **kwargs)

        with patch.object(ctl.os, "replace", side_effect=fail_after_ipp):
            with self.assertRaisesRegex(ctl.Refused, "recovery_required"):
                self.apply(identifier)
        self.assertEqual(list(self.root.iterdir()), [self.path])
        self.assertEqual(ctl.load_record(self.folder)["phase"], "applying")
        for action in (self.rollback, self.apply):
            with self.assertRaisesRegex(ctl.Refused, "recovery_required"):
                action(identifier)
        self.conn.setPrinterShared.assert_called_once()

    def test_external_journal_edit_during_prepare(self):
        identifier = self.preview()
        self.apply(identifier)
        external = dict(ctl.load_record(self.folder), id="b" * 64)

        def change_record(fd):
            self.path.write_bytes(ctl.encoded(external))

        with patch.object(ctl.os, "fsync", side_effect=change_record):
            with self.assertRaisesRegex(ctl.Refused, "journal_changed"):
                self.rollback(identifier)
        self.assertEqual(ctl.load_record(self.folder), external)
        self.assertEqual(list(self.root.iterdir()), [self.path])
        self.assertTrue(self.unit["printer-is-shared"])
        self.conn.setPrinterShared.assert_called_once()

    def test_unsafe_storage(self):
        file = self.root / "outside"
        file.write_bytes(b"initial")
        self.path.symlink_to(file)
        with self.assertRaises(OSError):
            self.preview()
        self.path.unlink()
        self.path.hardlink_to(file)
        with self.assertRaisesRegex(ctl.Refused, "unsafe_file"):
            self.preview()
        self.assertEqual(file.read_bytes(), b"initial")
        self.path.unlink()
        self.path.write_bytes(b'{"id": "invalid"}')
        self.path.chmod(0o644)
        with self.assertRaisesRegex(ctl.Refused, "unsafe_file"):
            self.preview()
        self.path.chmod(0o600)
        with self.assertRaisesRegex(ctl.Refused, "invalid_journal"):
            self.preview()
        self.conn.setPrinterShared.assert_not_called()
