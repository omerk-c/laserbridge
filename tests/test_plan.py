"""A02. Synthetic addresses only, no calls to ip or a scheduler."""
import json
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from test_controller import Connection, ctl, printer

INTENT = ctl.Intent("Unit", "net0", "192.168.50.2", "192.168.50.0/24", "off", False)
ARGS = ["--queue", INTENT.queue, "--interface", INTENT.interface,
        "--address", INTENT.address, "--subnet", INTENT.subnet, "--discovery", "off"]


def link_data(intent=INTENT, prefix=24):
    return [{"ifname": "net0", "ifindex": 4, "flags": ["UP"], "operstate": "UP",
             "addr_info": [{"local": intent.address, "prefixlen": prefix, "scope": "global",
                            "family": "inet6" if ":" in intent.address else "inet"}]}]


class Planning(unittest.TestCase):
    def setUp(self):
        self.conn = Connection()
        self.queues = ctl.inventory(self.conn)

    def test_invalid_cli(self):
        for extra in (["--subnet", "0.0.0.0/0"], ["--interface", "bad"], ["--queue", "Unit"],
                      ["--stage-only"] * 2, ["--address", "1"], ["--discovery", "off"],
                      ["--stage"], ["--force"], ["--config", "bad"]):
            with self.subTest(extra=extra), self.assertRaises(ctl.Refused):
                ctl.parse(["plan", *ARGS, *extra])
        for key, value in (("--interface", "--bad"), ("--interface", "net0;id"),
                           ("--interface", "lo"), ("--discovery", "auto"),
                           ("--subnet", "192.168.50.2/24"), ("--address", "bad")):
            argv = ARGS.copy()
            argv[argv.index(key) + 1] = value
            with self.assertRaises(ctl.Refused):
                ctl.parse(["plan", *argv])

    def test_reject_unsafe_networks(self):
        for address, subnet in [("192.168.50.2", "0.0.0.0/0"), ("10.1.1.1", "10.1.2.0/24"),
                                ("192.168.50.255", INTENT.subnet), ("127.0.0.1", "127.0.0.0/8"),
                                ("::1", "::/0"), ("fe80::2", "fe80::/64"), ("ff02::1", "ff02::/16"),
                                ("fd00::2%net0", "fd00::/64"), ("::ffff:c000:202", "::ffff:c000:200/120"),
                                ("fd00::1", INTENT.subnet), ("192.0.2.2", "192.0.2.0/24")]:
            with self.subTest(address=address), self.assertRaises(ctl.Refused):
                replace(INTENT, address=address, subnet=subnet).validate()

    def test_ipv6_is_separate(self):
        intent = replace(INTENT, address="fd00::2", subnet="fd00::/64")
        self.assertEqual(ctl.verify_link(intent, 4, link_data(intent, 64)), (4, 64))
        with self.assertRaises(ctl.Refused):
            ctl.verify_link(intent, 4, link_data())
        result = ctl.plan(intent, self.queues, lambda _: (4, 64))
        self.assertEqual(result["address_family"], 6)
        self.assertFalse(result["network_activation"])

    def test_off_link_or_uncertain(self):
        for key, value in (("flags", ["UP", "POINTOPOINT"]), ("ifindex", 5),
                           ("operstate", "DOWN"), ("ifname", "wrong"), ("addr_info", [])):
            rows = link_data()
            rows[0][key] = value
            with self.assertRaises(ctl.Refused):
                ctl.verify_link(INTENT, 4, rows)
        with self.assertRaisesRegex(ctl.Refused, "subnet_too_wide"):
            ctl.verify_link(INTENT, 4, link_data(prefix=25))

    def test_cli_plan_is_deterministic_and_redacted(self):
        args = ctl.parse(["plan", *ARGS])
        output = json.dumps(link_data()).encode()
        with patch.object(ctl.socket, "if_nametoindex", return_value=4), \
             patch.object(ctl.subprocess, "run", return_value=Mock(stdout=output)) as ip:
            first = ctl.execute(args, Connection)
            self.assertEqual(first, ctl.execute(args, Connection))
            self.assertEqual(ip.call_args.args[0][-1], "net0")
            self.assertNotIn("shell", ip.call_args.kwargs)
        self.assertEqual(first["changes"], [])
        self.assertIn("raw_rejection_unverified", first["blockers"])
        self.assertIn("ingress_unverified", first["blockers"])
        self.assertNotRegex(json.dumps(first), r"Unit|net0|192\.168|uuid")

    def test_network_never_proposes_sharing_the_stock_queue(self):
        for formats, blocker in [
            (["application/pdf", "APPLICATION/VND.CUPS-RAW; x=private"], "raw_format_advertised"),
            ("application/vnd.cups-raw", "raw_format_advertised"),
            (["application/postscript"], "raw_rejection_unverified"),
            ("application/octet-stream", "raw_rejection_unverified"),
            ([], "raw_rejection_unverified"),
        ]:
            with self.subTest(formats=formats):
                self.conn.queues["Unit"]["document-format-supported"] = formats
                with patch.object(ctl.socket, "if_nametoindex", return_value=4), \
                     patch.object(ctl.subprocess, "run", return_value=Mock(stdout=json.dumps(link_data()))):
                    result = ctl.execute(ctl.parse(["plan", *ARGS]), lambda: self.conn)
                self.assertIn(blocker, result["blockers"])
                self.assertEqual(result["state"], "blocked")
                self.assertFalse(result["network_activation"])
                self.assertEqual(result["changes"], [])
                self.assertNotIn("private", json.dumps(result))

    def test_invalid_format_refused_before_network_plan(self):
        self.conn.queues["Unit"]["document-format-supported"] = ["application/pdf\n"]
        with self.assertRaisesRegex(ctl.Refused, "invalid_capability_response"):
            ctl.execute(ctl.parse(["plan", *ARGS]), lambda: self.conn)

    def test_conflicts_and_raw_queues(self):
        self.conn.queues["Other"] = printer("Other")
        self.conn.queues["Unit"].update({"printer-is-shared": True,
                                         "printer-make-and-model": "Local Raw Printer"})
        self.conn.groups["Group"] = ["Unit"]
        result = ctl.plan(INTENT, ctl.inventory(self.conn), lambda _: (4, 24))
        self.assertTrue({"conflicting_queue", "filter_unverified", "unsupported_destination",
                         "already_shared_unmanaged"}.issubset(result["blockers"]))
        self.assertFalse(result["changes"])

    def test_discovery_requires_separate_proof(self):
        intent = replace(INTENT, discovery="on")
        self.assertIn("discovery_unverified", ctl.plan(intent, self.queues, Mock())["blockers"])
        with self.assertRaises(ctl.Refused):
            replace(intent, stage_only=True).validate()

    def test_no_mutation(self):
        before = ctl.inventory(self.conn)
        intent = ctl.parse(["plan", *ARGS, "--stage-only"]).intent
        result = ctl.plan(intent, before, lambda _: (4, 24))
        self.assertEqual(result["blockers"], ["privileged_preflight_required"])
        self.assertEqual(result["changes"], [{"attribute": "printer-is-shared", "before": False, "after": True}])
        self.assertEqual(before, ctl.inventory(self.conn))
