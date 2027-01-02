"""Cross-format synthetic withholding field contract, no real worksheet or PDF."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from withholding_reader import extract, write_bridge

BASIC={"salary_gross":5000000,"income_tax_withheld":0,"social_insurance":700000}
OPTIONAL={"earthquake_paid":12345,"mortgage_occupancy_year":2023}


class StructuredAllowlist(unittest.TestCase):
    def collect(self, fields, fmt):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/("slip."+fmt)
            if fmt=="json":
                p.write_text(json.dumps({"schema":"furusato-withholding/v1","year":2025,"fields":fields}),encoding="utf-8")
            else:
                with p.open("w",encoding="utf-8",newline="") as stream:
                    writer=csv.writer(stream,delimiter="\t" if fmt=="tsv" else ",")
                    writer.writerows([("field","value"),("year","2025"),*fields.items()])
            report=extract(p)
            bridge=Path(tmp)/"bridge.tsv"
            write_bridge(report,bridge)
            return report,bridge.read_text(encoding="utf-8")

    def test_valid_optional_source_fields_match_all_formats(self):
        fields=BASIC | OPTIONAL
        reference,_=self.collect(fields,"json")
        self.assertTrue(OPTIONAL.items() <= reference["fields"].items())
        for fmt in ("csv","tsv"):
            with self.subTest(fmt=fmt):
                r,b=self.collect(fields,fmt)
                self.assertEqual(r["fields"],reference["fields"])
                self.assertEqual((r["status"],r["warnings"]),(reference["status"],reference["warnings"]))
                self.assertIn("earthquake_paid\t12345",b)
                self.assertIn("mortgage_occupancy_year\t2023",b)

    def test_invalid_recognized_optional_value_does_not_disappear(self):
        for fmt in ("csv","tsv","json"):
            for key in OPTIONAL:
                with self.subTest(fmt=fmt,key=key):
                    report,bridge=self.collect(BASIC | {key:"invalid"},fmt)
                    self.assertEqual(report["status"],"REQUIRES_REVIEW")
                    self.assertIn("INVALID_STRUCTURED_FIELD",report["warnings"])
                    self.assertNotIn(key,report["fields"])
                    self.assertNotIn("invalid",bridge)

    def test_future_occupancy_routes_to_existing_review(self):
        for fmt in ("json","csv","tsv"):
            with self.subTest(fmt=fmt):
                report,_=self.collect(BASIC | {"mortgage_occupancy_year":2026},fmt)
                self.assertEqual(report["status"],"REQUIRES_REVIEW")
                self.assertIn("INVALID_MORTGAGE_OCCUPANCY_YEAR",report["warnings"])

    def test_unrecognized_identifier_not_in_bridge(self):
        for fmt in ("json","csv","tsv"):
            with self.subTest(fmt=fmt):
                report,bridge=self.collect(BASIC | {"personal_name":"SYNTHETIC PRIVATE TOKEN"},fmt)
                self.assertNotIn("personal_name",report["fields"])
                self.assertNotIn("SYNTHETIC PRIVATE TOKEN",bridge)

if __name__ == "__main__":
    unittest.main()
