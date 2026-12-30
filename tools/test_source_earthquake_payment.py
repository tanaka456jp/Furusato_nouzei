"""Synthetic evidence-only tests; no private source, Excel, or tax-policy change."""
import csv
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from automatic_slip_reference import make_automatic_reference
from batch_manual_edit import INPUT_COLUMNS, recalculate_file
from bulk_salary_only import REPORT_COLUMNS, pack_editor_source
from withholding_reader import extract

# Gross 2m, source tax zero. Both sides of G28 comparisons below preserve
# the original withholding total; zero tax alone cannot validate the detail.
FIELDS = dict(salary_gross=2_000_000, salary_reference=1_260_000,
              income_tax_withheld=0, social_insurance=300_000,
              basic_reference=1_040_000, deductions_reference=1_340_000)


def fixture(path, paid, claimed, old_long=0):
    fields = dict(FIELDS)
    if paid is not None:
        fields["earthquake_paid"] = paid
    if claimed is not None:
        fields["earthquake_deduction_reference"] = claimed
        fields["deductions_reference"] += claimed
    if old_long:
        fields["old_long_premium_reference"] = old_long
    if path.suffix == ".json":
        path.write_text(json.dumps(dict(schema="furusato-withholding/v1",
                                        year=2026,fields=fields)),encoding="utf-8")
    else:
        with path.open("w",encoding="utf-8",newline="") as f:
            w = csv.writer(f,delimiter="\t" if path.suffix==".tsv" else ",")
            w.writerows([("field","value"),("year",2026),*fields.items()])
    return fields


class EarthquakePayment(unittest.TestCase):
    def test_actual_structured_inputs_corroborate_g28_without_filling_it(self):
        with TemporaryDirectory() as tmp:
            for suffix in (".json",".csv",".tsv"):
                p=Path(tmp)/("slip"+suffix)
                for paid,g28,old,ok in (
                    (None,None,0,True),(None,12000,0,True),(0,None,0,True),
                    (0,0,0,True),(1,1,0,True),(49999,49999,0,True),
                    (50000,50000,0,True),(50001,50000,0,True),
                    (100000,50000,0,True),(1,None,0,False),(48000,0,0,False),
                    (12000,11999,0,False),(12000,12001,0,False),
                    (0,100,0,False),(50000,49999,0,False),(50001,50001,0,False),
                    (50001,40000,0,False),(50001,50000,100,False)):
                    with self.subTest(suffix=suffix,paid=paid,g28=g28,old=old):
                        fields=fixture(p,paid,g28,old)
                        before=p.read_bytes(); ev=extract(p)
                        actual=make_automatic_reference(ev,2026)
                        if ok:
                            self.assertEqual(actual["status"],"AUTO_REFERENCE")
                            # Supplying corroborating payment must never add it
                            # a second time or change an otherwise identical result.
                            control={**ev,"fields":dict(ev["fields"])}
                            control["fields"].pop("earthquake_paid",None)
                            self.assertEqual(actual,make_automatic_reference(control,2026))
                        else:
                            self.assertEqual(actual,{"status":"HOLD","reason":"MORTGAGE_EARTHQUAKE_REVIEW"})
                        self.assertEqual(p.read_bytes(),before)
                        self.assertEqual(ev["fields"],fields)

    def test_paid_is_not_a_wire_field_conflict_survives_recalculation(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp); src=d/"source.json"; edit=d/"edit.tsv"; out=d/"result.tsv"
            inputs=[]
            for n,(paid,claimed) in enumerate(((None,None),(48000,0),(48000,None),
                                               (48000,48000),(0,100),(None,None)),1):
                fixture(src,paid,claimed)
                inputs.append({"PAGE":n,"RECIPIENT_NAME_HEX":"",**pack_editor_source(extract(src),2026)})
            self.assertNotIn("EDIT_EARTHQUAKE_PAID",INPUT_COLUMNS)
            for i in (1,2,4):
                self.assertIn("CONFLICT_EARTHQUAKE_PAID",inputs[i]["EDIT_WARNINGS"].split("|"))
            with edit.open("w",encoding="ascii",newline="") as f:
                w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter="\t");w.writeheader();w.writerows(inputs)
            recalculate_file(edit,out)
            with out.open(encoding="ascii",newline="") as f:
                rows=list(csv.DictReader(f,delimiter="\t"))
            self.assertEqual([r["STATUS"] for r in rows],["PROVISIONAL","HOLD","HOLD","PROVISIONAL","HOLD","PROVISIONAL"])
            for i in (1,2,4):
                self.assertTrue(all(rows[i][k]=="" for k in ("REFERENCE_LIMIT","FILING_LIMIT",*REPORT_COLUMNS)))
            self.assertEqual(rows[0]["REFERENCE_LIMIT"],rows[-1]["REFERENCE_LIMIT"])

    def test_local_text_cli_never_emits_contradictory_auto_limit(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp); src=d/"slip.txt"; out=d/"result.json"; bridge=d/"result.tsv"
            labels=("令和8年分","支払金額：2000000","給与所得控除後の金額：1260000",
                    "源泉徴収税額：0","社会保険料等の金額：300000","基礎控除の額：1040000",
                    "所得控除の額の合計額：1340000","地震保険料の支払額：48000")
            src.write_text("\n".join(labels)+"\n",encoding="utf-8")
            before=src.read_bytes()
            cmd=[sys.executable,str(Path(__file__).with_name("withholding_reader.py")),
                 "--input",str(src),"--output",str(out),"--bridge",str(bridge),"--auto-reference-year","2026"]
            run=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(run.returncode,0,(run.stdout,run.stderr))
            doc=json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(doc["fields"]["earthquake_paid"],48000)
            self.assertNotIn("earthquake_deduction_reference",doc["fields"])
            self.assertEqual(doc["automatic_reference"],{"status":"HOLD","reason":"MORTGAGE_EARTHQUAKE_REVIEW"})
            wire=bridge.read_text(encoding="utf-8");self.assertIn("AUTO_STATUS\tHOLD",wire)
            self.assertNotIn("AUTO_LIMIT\t",wire);self.assertEqual(before,src.read_bytes())

if __name__ == "__main__":
    unittest.main()
