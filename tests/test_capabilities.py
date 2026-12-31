"""Read-only IPP advertisement reporting and output redaction."""
import json
import unittest
from unittest.mock import patch

from test_controller import Connection, ctl


class Capabilities(unittest.TestCase):
    def setUp(self):
        self.connection = Connection()
        self.attrs = self.connection.queues["Unit"]
        self.attrs.update({
            "document-format-supported": [
                "application/pdf", "image/pwg-raster", "application/vnd.fixture-private",
            ],
            "ipp-versions-supported": "2.0",
            "operations-supported": [2, 4, 11],
        })
        self.args = ctl.parse(["capabilities", "--queue", "Unit"])

    def run_probe(self):
        return ctl.execute(self.args, lambda: self.connection)

    def test_fixed_fields_and_redaction(self):
        result = self.run_probe()
        self.assertEqual(result["state"], "inspected")
        self.assertEqual(result["client_compatibility"], "unverified")
        self.assertFalse(result["network_activation"])
        self.assertFalse(result["requires_privilege"])
        self.assertEqual(result["changes"], [])
        advertised = result["advertised"]
        for supported in ("pdf", "pwg_raster", "ipp_2_0", "get_printer_attributes", "print_job", "validate_job"):
            self.assertIs(advertised[supported], True)
        for unsupported in ("urf", "jpeg", "raw", "octet_stream", "create_job", "send_document",
                            "get_job_attributes", "cancel_job"):
            self.assertIs(advertised[unsupported], False)
        self.assertNotRegex(json.dumps(result), "fixture-private|Unit|urn:uuid|laserbridge:/")

    def test_generic_input_does_not_imply_raw(self):
        self.attrs["document-format-supported"] = "application/octet-stream"
        advertised = self.run_probe()["advertised"]
        self.assertIs(advertised["octet_stream"], True)
        self.assertIs(advertised["raw"], False)

    def test_missing_and_empty_attributes_are_unknown(self):
        del self.attrs["document-format-supported"]
        self.attrs["operations-supported"] = []
        result = self.run_probe()["advertised"]
        self.assertIsNone(result["pwg_raster"])
        self.assertIsNone(result["print_job"])

    def test_refuse_malformed_attribute_values(self):
        for key, bad in [
            ("operations-supported", [True]),
            ("operations-supported", [0x80000000]),
            ("document-format-supported", ["x" * 128]),
            ("document-format-supported", ["image/urf\n"]),
            ("ipp-versions-supported", ["2.0"] * 257),
        ]:
            with self.subTest(key=key):
                normal = self.attrs[key]
                try:
                    self.attrs[key] = bad
                    with self.assertRaisesRegex(ctl.Refused, "invalid_capability_response"):
                        self.run_probe()
                finally:
                    self.attrs[key] = normal

    def test_nonlocal_destination_refused_before_second_query(self):
        self.attrs["printer-type"] = 2
        with patch.object(self.connection, "getPrinterAttributes",
                          wraps=self.connection.getPrinterAttributes) as get:
            with self.assertRaisesRegex(ctl.Refused, "nonlocal_destination"):
                self.run_probe()
        get.assert_called_once()

    def test_changed_queue_refused_without_identity_output(self):
        for field, value in (("printer-uuid", "private-new"), ("printer-config-change-time", 2)):
            with self.subTest(field=field):
                get = self.connection.getPrinterAttributes

                def changed(name, requested_attributes):
                    attrs = get(name, requested_attributes)
                    if "operations-supported" in requested_attributes:
                        attrs[field] = value
                    return attrs

                with patch.object(self.connection, "getPrinterAttributes", side_effect=changed):
                    with self.assertRaisesRegex(ctl.Refused, "^destination_changed$"):
                        self.run_probe()

    def test_command_cannot_request_writes(self):
        with self.assertRaises(ctl.Refused):
            ctl.parse(["capabilities", "--queue", "Unit", "--maintenance"])
        with self.assertRaises(ctl.Refused):
            ctl.parse(["capabilities"])
