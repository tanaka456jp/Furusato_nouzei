"""Synthetic fault-injection for one local bridge TSV, not JSON pair atomicity."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

import withholding_reader as reader

DATA = {"status":"READY_FOR_CROSSCHECK", "year":2025, "warnings":[],
        "fields":{"income_tax_withheld":0,"salary_gross":5000000}}
OLD = b"existing complete independent bridge\n"


class AtomicBridge(unittest.TestCase):
    def test_invalid_automatic_reference_leaves_absent_target_absent(self):
        with TemporaryDirectory() as root:
            p=Path(root)/"bridge.tsv"
            with self.assertRaisesRegex(ValueError,"INVALID_AUTOMATIC_LIMIT"):
                reader.write_bridge(DATA | {"automatic_reference":{
                    "status":"AUTO_REFERENCE","limit":True,"target_year":2025}},p)
            self.assertEqual(list(Path(root).iterdir()),[])

    def test_late_metadata_failure_preserves_preexisting_target_and_no_scratch(self):
        with TemporaryDirectory() as root:
            p=Path(root)/"bridge.tsv"
            p.write_bytes(OLD)
            # The current closed municipality gate intentionally omits an
            # incomplete hint instead of raising KeyError. Use a valid
            # synthetic hint and inject the same late metadata failure at
            # the encoding boundary, after status/year/warnings/MUNI_CLASS.
            valid={"name":"京都市","class":"DESIGNATED"}
            self.assertEqual(reader.canonical_municipality_hint(valid),valid)
            with patch.object(reader, "encode_municipality_name", side_effect=KeyError("synthetic metadata failure")), self.assertRaises(KeyError):
                reader.write_bridge(DATA | {"municipality_hint":valid},p)
            self.assertEqual(p.read_bytes(),OLD)
            self.assertEqual(list(Path(root).iterdir()),[p])

    def test_incomplete_municipality_hint_is_omitted_without_leaking_raw_data(self):
        with TemporaryDirectory() as root:
            p=Path(root)/"bridge.tsv"
            p.write_bytes(OLD)
            reader.write_bridge(DATA | {"municipality_hint":{"class":"STANDARD"}},p)
            self.assertEqual(p.read_bytes(),b"STATUS\tREADY_FOR_CROSSCHECK\r\nYEAR\t2025\r\nWARNINGS\t\r\nincome_tax_withheld\t0\r\nsalary_gross\t5000000\r\n")
            self.assertEqual(list(Path(root).iterdir()),[p])

    def test_failed_final_replace_preserves_preexisting_target_and_no_scratch(self):
        with TemporaryDirectory() as root:
            p=Path(root)/"bridge.tsv"
            p.write_bytes(OLD)
            with patch("os.replace", side_effect=PermissionError("synthetic locked target")), self.assertRaises(PermissionError):
                reader.write_bridge(DATA,p)
            self.assertEqual(p.read_bytes(),OLD)
            self.assertEqual(list(Path(root).iterdir()),[p])

    def test_sync_failure_does_not_publish_or_leave_staging_file(self):
        with TemporaryDirectory() as root:
            p=Path(root)/"bridge.tsv"
            with patch("os.fsync", side_effect=OSError("synthetic write barrier")), self.assertRaises(OSError):
                reader.write_bridge(DATA,p)
            self.assertEqual(list(Path(root).iterdir()),[])

    def test_success_retains_tsv_contract_and_replaces_target(self):
        with TemporaryDirectory() as root:
            p=Path(root)/"bridge.tsv"
            p.write_bytes(OLD)
            reader.write_bridge(DATA,p)
            self.assertEqual(p.read_bytes(),b"STATUS\tREADY_FOR_CROSSCHECK\r\nYEAR\t2025\r\nWARNINGS\t\r\nincome_tax_withheld\t0\r\nsalary_gross\t5000000\r\n")
            self.assertEqual(list(Path(root).iterdir()),[p])


if __name__ == "__main__":
    unittest.main(verbosity=2)
