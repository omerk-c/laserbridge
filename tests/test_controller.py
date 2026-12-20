"""Offline controller tests. No production sockets or devices."""
import io
import json
import os
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "laserbridgectl"
loader = SourceFileLoader("controller", str(SCRIPT))
ctl = module_from_spec(spec_from_loader(loader.name, loader))
loader.exec_module(ctl)


def printer(name):
    return {"printer-name": name, "printer-type": 0, "printer-is-shared": False,
            "printer-op-policy": "default", "device-uri": "laserbridge:/1018",
            "printer-uuid": "urn:uuid:" + name, "printer-config-change-time": 1,
            "cups-version": "2.4.21",
            "printer-make-and-model": "HP LaserJet 1018 Foomatic/foo2zjs-z1"}


class Connection:
    def __init__(self):
        self.queues = {"Unit": printer("Unit")}
        self.groups = {}

    def getPrinters(self):
        return self.queues

    def getClasses(self):
        return self.groups

    def getPrinterAttributes(self, name, requested_attributes):
        return {k: self.queues[name][k] for k in requested_attributes if k in self.queues[name]}


class Inspection(unittest.TestCase):
    def setUp(self):
        self.conn = Connection()

    def execute(self, *args):
        return ctl.execute(ctl.parse(list(args)), lambda: self.conn)

    def test_inventory_and_privacy(self):
        self.conn.groups["Group"] = ["Unit"]
        self.conn.queues["Unit"]["device-uri"] = "synthetic:private"
        self.assertEqual(self.execute("inspect")["queue_count"], 1)
        out = self.execute("status", "--queue", "Unit")
        self.assertTrue(out["class_member"])
        self.assertFalse(out["laserbridge"])
        self.assertFalse(out["requires_privilege"])
        self.assertNotRegex(json.dumps(out), "private|Unit|Group|default")

    def test_malformed_attributes(self):
        for key, bad in [("printer-type", True), ("printer-is-shared", "false"),
                         ("printer-op-policy", None), ("printer-name", "Other"),
                         ("printer-uuid", []), ("device-uri", 7)]:
            self.conn.queues["Unit"] = {**printer("Unit"), key: bad}
            with self.assertRaises(ctl.Refused):
                self.execute("inspect")

    def test_ambiguous_and_missing(self):
        with self.assertRaisesRegex(ctl.Refused, "queue_not_found"):
            self.execute("status", "--queue", "unit")
        self.conn.queues["unit"] = printer("unit")
        with self.assertRaisesRegex(ctl.Refused, "ambiguous"):
            self.execute("inspect")

    def test_remote_types(self):
        for flag in (1, 2, 65536, 16777216):
            self.conn.queues["Unit"]["printer-type"] = flag
            self.assertFalse(self.execute("inspect", "--queue", "Unit")["local"])

    def test_no_error_echo_or_connection_on_invalid_input(self):
        for value in ["-private", "../private", "private\n", "private;id", "p" * 64]:
            output = io.StringIO()
            with patch.object(ctl, "bounded") as worker, redirect_stdout(output), redirect_stderr(output):
                self.assertEqual(ctl.main(["status", "--queue", value]), 2)
                worker.assert_not_called()
            self.assertNotIn(value, output.getvalue())
            self.assertEqual(json.loads(output.getvalue())["state"], "blocked")

    def test_fixed_socket_and_no_password_prompt(self):
        from unittest.mock import Mock
        cups = Mock()
        with patch.dict("sys.modules", cups=cups):
            ctl.local_connection()
        cups.Connection.assert_called_once_with(host=ctl.SERVER)
        self.assertIsNone(cups.setPasswordCB2.call_args.args[0]("prompt"))

    def test_worker(self):
        def failed():
            os.write(2, b"private")
            raise RuntimeError("private")

        args = ctl.parse(["inspect"])
        self.assertEqual(ctl.bounded(args, Connection)["queue_count"], 1)
        self.assertEqual(ctl.bounded(args, failed)["blockers"], ["scheduler_unavailable"])
        self.assertEqual(ctl.bounded(args, lambda: time.sleep(2), .05)["blockers"],
                         ["worker_failed_or_timed_out"])
