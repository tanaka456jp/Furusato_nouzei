"""Actual synthetic CSV/TSV/JSON and editor round trips. No real slips."""
import csv
import json
from pathlib import Path
import tempfile
import unittest

from automatic_slip_reference import make_automatic_reference
from batch_manual_edit import INPUT_COLUMNS, recalculate_file
from bulk_salary_only import pack_editor_source, REPORT_COLUMNS
from withholding_reader import extract, write_bridge


# R7/R8 ordinary salary inputs. No names, addresses or taxpayer records.
def ordinary(year):
    return dict(salary_gross=7_000_000, salary_reference=5_200_000,
                deductions_reference={2025:1_630_000, 2026:1_670_000}[year],
                basic_reference={2025:630_000, 2026:670_000}[year],
                social_insurance=1_000_000,
                income_tax_withheld={2025:292_500, 2026:284_300}[year])


def input_report(folder, fmt, year, fields):
    path = folder / ("fictional." + fmt)
    if fmt == "json":
        path.write_text(json.dumps(dict(schema="furusato-withholding/v1", year=year,fields=fields)),
                        encoding="utf-8")
    else:
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer=csv.writer(stream, delimiter="\t" if fmt=="tsv" else ",")
            writer.writerows([("field","value"),("year",year),*fields.items()])
    before=path.read_bytes()
    result=extract(path)
    assert path.read_bytes()==before
    return result


def roundtrip(folder, serial, rows):
    src=folder/f"edit-{serial}.tsv"; dst=folder/f"out-{serial}.tsv"
    with src.open("w", encoding="ascii", newline="") as stream:
        writer=csv.DictWriter(stream, INPUT_COLUMNS, delimiter="\t",
                              lineterminator="\n", extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)
    assert recalculate_file(src,dst)==len(rows)
    with dst.open(encoding="ascii",newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


class StructuredFamilyDenial(unittest.TestCase):
    def test_contradiction_does_not_disappear_in_reader_or_single_bridge(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            for year in (2025,2026):
                for fmt in ("json","csv","tsv"):
                    for g47 in ({},{"income_adjustment":0}):
                        for count in (1,2,15,30):
                            fields=ordinary(year)|g47|dict(under16_count=count,
                                                            under23_life_eligible_flag=0)
                            with self.subTest(year=year,fmt=fmt,g47=g47,count=count):
                                r=input_report(folder,fmt,year,fields)
                                self.assertEqual(r["status"],"REQUIRES_REVIEW")
                                self.assertIn("CONFLICT_under23_life_eligible_flag",r["warnings"])
                                self.assertEqual(r["fields"]["under16_count"],count)
                                self.assertNotIn("under23_life_eligible_flag",r["fields"])
                                a=make_automatic_reference(r,year)
                                self.assertEqual(a["status"],"HOLD");self.assertNotIn("limit",a)
                                bridge=folder/"one.tsv"
                                write_bridge(dict(r,automatic_reference=a),bridge)
                                cells=dict(csv.reader(bridge.read_text().splitlines(),delimiter="\t"))
                                self.assertEqual(cells["AUTO_STATUS"],"HOLD")
                                self.assertNotIn("AUTO_LIMIT",cells)
                                self.assertNotIn("under23_life_eligible_flag",cells)
                                self.assertIn("CONFLICT_under23_life_eligible_flag",cells["WARNINGS"])

    def test_unrelated_malformed_or_positive_family_facts_keep_their_own_fatal_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            for fmt in ("json","csv","tsv"):
                for key in ("dependent_general_count","dependent_special_count",
                            "dependent_elderly_count","dependent_cohabiting_elderly_count"):
                    for value in ("unreadable",1):
                        fields=ordinary(2026)|dict(under16_count=1,under23_life_eligible_flag=0)|{key:value}
                        r=input_report(Path(tmp),fmt,2026,fields)
                        self.assertTrue({"CONFLICT_under23_life_eligible_flag","INVALID_STRUCTURED_FIELD"}.issubset(r["warnings"]))
                        self.assertNotIn("limit",make_automatic_reference(r,2026))

    def test_neutral_zero_is_not_a_denial_of_a_positive_count_unless_both_are_printed(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            for fmt in ("json","csv","tsv"):
                for year in (2025,2026):
                    for g47 in ({},{"income_adjustment":0}):
                        for extra in ({},{"under16_count":0},{"under16_count":1},
                                      {"under23_life_eligible_flag":0},
                                      {"under16_count":0,"under23_life_eligible_flag":0}):
                            source=ordinary(year)|g47|extra
                            with self.subTest(year=year,fmt=fmt,g47=g47,extra=extra):
                                r=input_report(folder,fmt,year,source)
                                self.assertEqual(r["warnings"],[])
                                a=make_automatic_reference(r,year)
                                self.assertEqual(a["status"],"AUTO_REFERENCE",a)
                                self.assertEqual(a["limit"],109_000)

    def test_conflict_stays_held_through_reedit_but_healthy_siblings_stay_usable(self):
        for fmt in ("json","csv","tsv"):
            with tempfile.TemporaryDirectory() as tmp:
                d=Path(tmp)
                items=[input_report(d,fmt,2026,ordinary(2026)|f) for f in (
                    {},{"under16_count":1,"under23_life_eligible_flag":0},{"under16_count":1})]
                rows=[dict(PAGE=i,RECIPIENT_NAME_HEX="",**pack_editor_source(r,2026))
                      for i,r in enumerate(items,1)]
                for step in range(3):
                    rows=roundtrip(d,step,rows)
                    self.assertEqual([r["STATUS"] for r in rows],["PROVISIONAL","HOLD","PROVISIONAL"])
                    self.assertEqual([r["REFERENCE_LIMIT"] for r in rows],["109000","","109000"])
                    self.assertEqual(rows[1]["FILING_LIMIT"],"")
                    self.assertTrue(all(rows[1][k]=="" for k in REPORT_COLUMNS))
                    self.assertEqual(rows[1]["EDIT_UNDER23_LIFE_ELIGIBLE_FLAG"],"")
                    self.assertIn("CONFLICT_UNDER23_LIFE_ELIGIBLE_FLAG",rows[1]["EDIT_WARNINGS"])

if __name__=="__main__":
    unittest.main()
