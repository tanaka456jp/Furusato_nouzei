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
            before=p.read_bytes()
            report=extract(p)
            self.assertEqual(p.read_bytes(),before)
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

    def test_structured_text_year_requires_four_printed_digits(self):
        valid=("2025","2026","２０２５","２０２６","２0２６"," 2026 ")
        invalid=("+2026","02_026","2_026","02026","202_6","20_26","2__026",
                 "٢٠٢٦","२०२६","𝟚𝟘𝟚𝟞","²⁰²⁶","2026.0","2e3","2026\x00",
                 "2026\n2025","", "２０２６年", "2026-01-01",
                 *(c+"2026"+c for c in "\x1c\x1d\x1e\x1f"))
        for fmt in ("csv","tsv"):
            for raw_year in (*valid,*invalid,"2027"):
                with self.subTest(fmt=fmt,year=raw_year):
                    with TemporaryDirectory() as tmp:
                        p=Path(tmp)/("slip."+fmt)
                        with p.open("w",encoding="utf-8",newline="") as stream:
                            csv.writer(stream,delimiter="\t" if fmt=="tsv" else ",").writerows(
                                [("field","value"),("year",raw_year),*BASIC.items()])
                        before=p.read_bytes()
                        report=extract(p)
                        bridge=Path(tmp)/"bridge.tsv";write_bridge(report,bridge)
                        self.assertEqual(p.read_bytes(),before)
                        self.assertEqual(report["fields"],BASIC)
                        b=bridge.read_text(encoding="utf-8")
                        if raw_year in valid:
                            self.assertEqual(report["status"],"READY_FOR_EXCEL_CROSSCHECK")
                            self.assertIn(report["year"],(2025,2026))
                            self.assertIn(f'YEAR\t{report["year"]}',b)
                        else:
                            self.assertEqual(report["status"],"REQUIRES_REVIEW")
                            self.assertIn("YEAR_NOT_APPROVED",report["warnings"])
                            self.assertEqual(report["year"],2027 if raw_year=="2027" else None)
                            self.assertNotIn("YEAR\t2026",b)
                            self.assertNotIn("YEAR\t2025",b)

    def test_structured_amount_information_separators_never_vanish(self):
        # Actual CSV/TSV bytes, including the zero-withheld and G47 family paths.
        base=BASIC | {"earthquake_paid":12345,"income_adjustment":10000,
                      "dependent_general_count":1}
        for fmt in ("csv","tsv"):
            for key in ("salary_gross","income_tax_withheld","earthquake_paid",
                        "income_adjustment","dependent_general_count"):
                digits=str(base[key])
                for control in "\x1c\x1d\x1e\x1f":
                    for raw in (control+digits,digits+control,digits+control+"0"):
                        with self.subTest(fmt=fmt,key=key,raw=raw):
                            report,b=self.collect(base | {key:raw},fmt)
                            self.assertEqual(report["status"],"REQUIRES_REVIEW")
                            self.assertIn("INVALID_STRUCTURED_FIELD",report["warnings"])
                            self.assertNotIn(key,report["fields"])
                            self.assertNotIn(control,b)
                            self.assertEqual(report["fields"]["social_insurance"],700000)
                            self.assertEqual(report["year"],2025)

    def test_structured_amount_ordinary_printed_values_still_work(self):
        base=BASIC | {"income_adjustment":10000,"dependent_general_count":1}
        for fmt in ("csv","tsv"):
            for raw,n in (("0",0),("　０　",0),(" １２，３４５ ",12345),
                          ("\t12,345\t",12345),("12,３４５",12345),("12345",12345)):
                with self.subTest(fmt=fmt,raw=raw):
                    report,b=self.collect(base | {"earthquake_paid":raw},fmt)
                    self.assertEqual(report["status"],"READY_FOR_EXCEL_CROSSCHECK")
                    self.assertEqual(report["fields"],base | {"earthquake_paid":n})
                    self.assertIn(f"earthquake_paid\t{n}",b)

    def test_malformed_structured_quoting_cannot_create_a_valid_amount(self):
        for fmt,sep in (("csv",","),("tsv","\t")):
            with TemporaryDirectory() as tmp:
                p=Path(tmp)/("slip."+fmt)
                rows=[("field","value"),("year","2025"),*BASIC.items()]
                prefix="".join(f"{k}{sep}{v}\r\n" for k,v in rows)
                for malformed in ('"1234','"12"34','"1234" '):
                    with self.subTest(fmt=fmt,malformed=malformed):
                        payload=(prefix+"earthquake_paid"+sep+malformed).encode()
                        p.write_bytes(payload)
                        with self.assertRaisesRegex(ValueError,"^Malformed structured row$"):
                            extract(p)
                        self.assertEqual(p.read_bytes(),payload)
                # A valid quoted final record need not end with a newline.
                payload=(prefix+"earthquake_paid"+sep+'"1,234"').encode()
                p.write_bytes(payload)
                r=extract(p)
                self.assertEqual(r["status"],"READY_FOR_EXCEL_CROSSCHECK")
                self.assertEqual(r["fields"],BASIC | {"earthquake_paid":1234})
                self.assertEqual(p.read_bytes(),payload)

    def test_malformed_field_names_are_not_silently_dropped(self):
        for fmt,sep in (("csv",","),("tsv","\t")):
            with TemporaryDirectory() as tmp:
                p=Path(tmp)/("slip."+fmt)
                rows=[("field","value"),("year","2025"),*BASIC.items()]
                prefix="".join(f"{k}{sep}{v}\r\n" for k,v in rows)
                # Reject a known alias even if the literal quote was encoded
                # legally. Do not auto-repair; keep unknown metadata private.
                for name in ('life_old"','life_"old','"life_old"""',
                             'life_old\x1f',"", "   ","life_old　","　life_old",
                             ' salary_gross','year\x1c','depe"ndent_general_count'):
                    with self.subTest(fmt=fmt,name=name):
                        payload=(prefix+name+sep+"16700").encode()
                        p.write_bytes(payload)
                        with self.assertRaisesRegex(ValueError,"^Malformed structured field name$"):
                            extract(p)
                        self.assertEqual(p.read_bytes(),payload)
                # Correctly quoted names, ordinary unknown metadata and a
                # quoted metadata VALUE containing quotes retain their meaning.
                payload=(prefix+'"life_old"'+sep+"16700\r\n"+
                         'UNKNOWN_SOURCE'+sep+'"SYNTHETIC ""PRIVATE"""\r\n'+
                         '"UNKNOWN""PRIVATE"'+sep+'other').encode()
                p.write_bytes(payload)
                r=extract(p)
                self.assertEqual(r["status"],"READY_FOR_EXCEL_CROSSCHECK")
                self.assertEqual(r["fields"],BASIC | {"life_old":16700})
                self.assertNotIn("PRIVATE",str(r))
                self.assertEqual(p.read_bytes(),payload)

    def test_unrecognized_identifier_not_in_bridge(self):
        for fmt in ("json","csv","tsv"):
            with self.subTest(fmt=fmt):
                report,bridge=self.collect(BASIC | {"personal_name":"SYNTHETIC PRIVATE TOKEN"},fmt)
                self.assertNotIn("personal_name",report["fields"])
                self.assertNotIn("SYNTHETIC PRIVATE TOKEN",bridge)

if __name__ == "__main__":
    unittest.main()
