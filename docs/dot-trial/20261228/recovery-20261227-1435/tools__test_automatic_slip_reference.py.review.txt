"""Anonymous synthetic tests for the source-only auto-reference pathway."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import subprocess
import sys

from bulk_salary_only import all_page_rows

from automatic_slip_reference import make_automatic_reference


def source(year=2025, **overrides):
    fields = {"salary_gross": 8_800_000,
              "salary_reference": 6_850_000,
              "deductions_reference": 2_871_190,
              "social_insurance": 2_183_340,
              # Taxable 3,978,000 -> 368,100 x 102.1%, truncated to 100 yen.
              "income_tax_withheld": 375_800,
              "basic_reference": 580_000 if year == 2025 else 620_000}
    fields.update(overrides)
    return {"year": year, "fields": fields, "format": "PDF_TEXT", "warnings": []}


class AutoReferenceTests(unittest.TestCase):
    def test_malformed_optional_source_metadata_cannot_look_neutral(self):
        reasons = {
            **{k: "MORTGAGE_FAMILY_DEDUCTION_REVIEW" for k in (
                "under16_count", "dependent_general_count", "dependent_special_count",
                "dependent_elderly_count", "dependent_cohabiting_elderly_count", "under23_life_eligible_flag")},
            **{k: "MORTGAGE_SPOUSE_DEDUCTION_REVIEW" for k in (
                "spouse_deduction_reference", "spouse_income_reference", "spouse_eligibility_flag")},
            **{k: "MORTGAGE_LIFE_PREMIUM_REVIEW" for k in (
                "life_new", "life_old", "medical_care", "annuity_new", "annuity_old")},
            "earthquake_deduction_reference": "MORTGAGE_EARTHQUAKE_REVIEW",
            **{k:"MORTGAGE_OCCUPANCY_CLASS_REVIEW" for k in (
                "mortgage_credit","mortgage_possible_credit","mortgage_claim_count","mortgage_occupancy_year")},
        }
        for item, target in ((source(),2025),(source(),2026),(
                source(year=2026,salary_gross=2_000_000,salary_reference=1_260_000,
                       basic_reference=1_040_000,social_insurance=300_000,
                       deductions_reference=1_340_000,income_tax_withheld=0),2026)):
            original=make_automatic_reference(item,target)
            self.assertEqual(original["status"],"AUTO_REFERENCE")
            for key, reason in reasons.items():
                for malformed in (False,0.0,None,""):
                    with self.subTest(key=key,value=malformed,target=target):
                        bad={**item,"fields":{**item["fields"],key:malformed}}
                        self.assertEqual(make_automatic_reference(bad,target),{"status":"HOLD","reason":reason})
                zero={**item,"fields":{**item["fields"],key:0}}
                self.assertEqual(make_automatic_reference(zero,target),original)
            for bad in (None,False,0,"",{},[False],[{}],[""],["not a code"],[" "],["X"*65],["SECRET_PRIVATE_123"],["invalid_x"]):
                self.assertEqual(make_automatic_reference({**item,"warnings":bad},target),{"status":"HOLD","reason":"WARNINGS_INVALID"})
            absent={k:v for k,v in item.items() if k!="warnings"}
            self.assertEqual(make_automatic_reference(absent,target),{"status":"HOLD","reason":"WARNINGS_INVALID"})
            for hint in (False,"SENSITIVE SOURCE",[],{"class":False},{"class":[]}):
                self.assertEqual(make_automatic_reference({**item,"municipality_hint":hint},target),{"status":"HOLD","reason":"DOCUMENT_UNRELIABLE"})

    def test_malformed_editor_metadata_isolated_from_healthy_siblings(self):
        from bulk_salary_only import EDIT_COLUMNS,REPORT_COLUMNS,write_batch_bridge
        import csv
        valid=source(year=2026,salary_gross=2_000_000,salary_reference=1_260_000,
                    basic_reference=1_040_000,social_insurance=300_000,
                    deductions_reference=1_340_000,income_tax_withheld=0)
        cases=[
            ({**valid,"fields":{**valid["fields"],"spouse_eligibility_flag":False}},"EDIT_SPOUSE_ELIGIBILITY_FLAG"),
            ({**valid,"fields":{**valid["fields"],"life_new":0.0}},"EDIT_LIFE_NEW"),
            ({**valid,"fields":{**valid["fields"],"under16_count":None}},"EDIT_UNDER16_COUNT"),
            ({**valid,"warnings":[{}]},None),
            ({**valid,"warnings":["SECRET_PRIVATE_123"]},None),
            ({**valid,"warnings":["invalid_x"]},None),
            ({**valid,"warnings":["not a code"]},None),
            ({**valid,"municipality_hint":"SENSITIVE SOURCE"},None),
            ({**valid,"format":"INVALID PERSONAL STRING"},None),
            ({**valid,"year":False},"EDIT_SOURCE_YEAR"),
            ({**valid,"recipient_name_hex":"INVALID NAME"},None),
        ]
        with TemporaryDirectory() as tmp:
            for idx,(bad,key) in enumerate(cases):
                with self.subTest(idx=idx),patch("withholding_reader.pdf_page_count",return_value=3), \
                     patch("withholding_reader.extract",side_effect=[valid,bad,valid]):
                    rows=all_page_rows(Path("synthetic.pdf"),target_year=2026)
                    self.assertEqual([r["STATUS"] for r in rows],["PROVISIONAL","HOLD","PROVISIONAL"])
                    for k in ("REFERENCE_LIMIT","FILING_LIMIT",*REPORT_COLUMNS):
                        self.assertEqual(rows[1][k],"")
                    if key:
                        self.assertEqual(rows[1][key],"")
                    if rows[1]["REASON"]!="PAGE_READ_ERROR":
                        self.assertIn("INVALID_EDITOR_WARNING_METADATA",rows[1]["EDIT_WARNINGS"])
                    path=Path(tmp)/f"out-{idx}.tsv";write_batch_bridge(rows,path)
                    raw=path.read_text(encoding="ascii")
                    self.assertNotIn("SENSITIVE",raw);self.assertNotIn("INVALID PERSONAL STRING",raw);self.assertNotIn("SECRET_PRIVATE_123",raw)
                    with path.open(encoding="ascii",newline="") as handle:
                        final=list(csv.DictReader(handle,delimiter="\t"))
                    self.assertEqual(final[0]["REFERENCE_LIMIT"],final[2]["REFERENCE_LIMIT"])
                    self.assertEqual(final[1]["STATUS"],"HOLD")
                    self.assertEqual(final[1]["REFERENCE_LIMIT"],"")

    def test_printed_deduction_detail_cannot_bypass_review(self):
        from withholding_reader import finish
        reasons = {
            "special_relative_count": "MORTGAGE_FAMILY_DEDUCTION_REVIEW",
            "special_relative_deduction_reference": "MORTGAGE_FAMILY_DEDUCTION_REVIEW",
            "old_long_premium_reference": "MORTGAGE_EARTHQUAKE_REVIEW",
            "life_deduction_reference": "MORTGAGE_LIFE_PREMIUM_REVIEW",
        }
        r8 = source(year=2026, salary_gross=2_000_000, salary_reference=1_260_000,
                    basic_reference=1_040_000, social_insurance=300_000,
                    deductions_reference=1_340_000, income_tax_withheld=0)
        for item, target in ((source(), 2025), (source(), 2026), (r8, 2026)):
            base = finish(item["year"], item["fields"], "STRUCTURED_JSON")
            original = make_automatic_reference(base, target)
            self.assertEqual(original["status"], "AUTO_REFERENCE")
            for key, code in reasons.items():
                with self.subTest(year=item["year"], target=target, field=key):
                    bad = finish(item["year"], {**item["fields"], key: 1}, "STRUCTURED_JSON")
                    self.assertEqual(make_automatic_reference(bad, target),
                                     {"status": "HOLD", "reason": code})
                    empty = finish(item["year"], {**item["fields"], key: 0}, "STRUCTURED_JSON")
                    self.assertEqual(make_automatic_reference(empty, target), original)
                    for malformed in (None, False, 0.0, ""):
                        raw = {**base, "fields": {**base["fields"], key: malformed}}
                        self.assertEqual(make_automatic_reference(raw, target),
                                         {"status": "HOLD", "reason": code})

    def test_printed_details_real_json_reader_and_batch_isolation(self):
        from withholding_reader import extract
        from bulk_salary_only import REPORT_COLUMNS, evaluate_page, write_batch_bridge
        import csv
        base = source(year=2026, salary_gross=7_000_000,
                      salary_reference=5_200_000, basic_reference=670_000,
                      social_insurance=1_000_000, deductions_reference=1_670_000,
                      income_tax_withheld=284_300)
        # Five synthetic source documents, read through the actual JSON reader.
        variants = ({}, {"special_relative_count": 1}, {"old_long_premium_reference": 2000},
                    {"life_deduction_reference": 5000}, {})
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            items = []
            for i, extra in enumerate(variants):
                p = d / f"person{i}.json"
                p.write_text(json.dumps({"schema":"furusato-withholding/v1", "year":2026,
                    "fields":{**base["fields"], **extra}}), encoding="utf-8")
                items.append(extract(p))
            # Batch PDF extraction is injected; actual routing and TSV writing run unchanged.
            with patch("withholding_reader.pdf_page_count", return_value=len(items)), \
                 patch("withholding_reader.extract", side_effect=items):
                rows = all_page_rows(d / "synthetic.pdf", target_year=2026)
            bridge = d / "rows.tsv"
            write_batch_bridge(rows, bridge)
            with bridge.open(encoding="ascii", newline="") as handle:
                out = list(csv.DictReader(handle, delimiter="\t"))
            self.assertEqual([r["STATUS"] for r in out], ["PROVISIONAL","HOLD","HOLD","HOLD","PROVISIONAL"])
            self.assertEqual(out[0]["REFERENCE_LIMIT"], out[-1]["REFERENCE_LIMIT"])
            for r in out[1:4]:
                self.assertTrue(all(r[k] == "" for k in ("REFERENCE_LIMIT","FILING_LIMIT",*REPORT_COLUMNS)))
            self.assertEqual(evaluate_page(1, items[2])["STATUS"], "HOLD")
            for malformed in (False, 0.0):
                bad = {**items[0], "fields":{**items[0]["fields"], "life_deduction_reference":malformed}}
                self.assertEqual(evaluate_page(1, bad)["REASON"], "LIFE_DEDUCTION_NOT_RECONCILED")

    def test_reading_alone_returns_2026_number_as_explicit_hypothesis(self):
        result = make_automatic_reference(source(), 2026)
        self.assertEqual(result["status"], "AUTO_REFERENCE")
        self.assertEqual(result["target_year"], 2026)
        self.assertIsInstance(result["salary_income"], int)
        self.assertIsInstance(result["limit"], int)
        self.assertGreater(result["limit"], 0)
        self.assertEqual(result["limit"] % 1000, 0)
        self.assertIn("PRIOR_YEAR_CONDITIONS_CARRIED_FORWARD", result["reason"])
        self.assertIn("LOCAL_TAX_RESIDENCE_UNCONFIRMED", result["reason"])

    def test_source_g01_candidate_is_used_only_as_local_tax_hypothesis(self):
        original = source()
        original["municipality_hint"] = {"name": "京都市", "class": "DESIGNATED"}
        result = make_automatic_reference(original, 2026)
        self.assertEqual(result["status"], "AUTO_REFERENCE")
        self.assertIn("MUNICIPALITY_FROM_DOCUMENT_ASSUMED", result["reason"])
        self.assertIn("LOCAL_TAX_RESIDENCE_UNCONFIRMED", result["reason"])
        original["municipality_hint"] = {"name": "名古屋市", "class": "SPECIAL"}
        special = make_automatic_reference(original, 2026)
        self.assertEqual(special["status"], "AUTO_REFERENCE")
        self.assertIn("MUNICIPALITY_RATE_UNCERTAIN", special["reason"])

    def test_r8_unexplained_g06_never_infers_personal_relief(self):
        from audit_salary_donation_limit import BASIC, independent_nta_fifth_table_salary_income
        from audit_withholding_reconciliation import progressive_income_tax, reconcile
        # Synthetic cases include low income/zero withholding and positive
        # withholding. The same residual can have several explanations.
        # Amount 270k/350k is never proof of a widow or single parent.
        for gross in (2_000_000, 4_000_000, 7_000_000):
            salary = independent_nta_fifth_table_salary_income(2026, gross)
            basic = next(v for ceiling, v in BASIC[2026] if salary <= ceiling)
            for extra in (0, 1, 100_000, 270_000, 350_000, 380_000):
                with self.subTest(gross=gross, extra=extra):
                    total = basic + 300_000 + extra
                    taxable = max(0, salary - total) // 1000 * 1000
                    withheld = progressive_income_tax(taxable) * 1021 // 100000 * 100
                    item = source(year=2026, salary_gross=gross,
                                  salary_reference=salary, basic_reference=basic,
                                  social_insurance=300_000, income_adjustment=0,
                                  deductions_reference=total, income_tax_withheld=withheld)
                    self.assertEqual(reconcile(2026, item["fields"])["source_tax"], "MATCH")
                    for fmt in ("PDF_TEXT", "STRUCTURED_JSON"):
                        item["format"] = fmt
                        result = make_automatic_reference(item, 2026)
                        if extra:
                            self.assertEqual(result, {"status": "HOLD",
                                              "reason": "MORTGAGE_DEDUCTION_DETAIL_REVIEW"})
                        else:
                            self.assertEqual(result["status"], "AUTO_REFERENCE", result)
                            self.assertEqual(result["report_trace"]["R_RESIDENT_DEDUCTIONS"], 730_000)
        # The R7 to R8 provisional carry-forward path is an existing,
        # separate hypothesis, not admission of same-year R8 relief.
        prior = make_automatic_reference(source(), 2026)
        self.assertEqual(prior["status"], "AUTO_REFERENCE")
        self.assertIn("PRIOR_YEAR_CONDITIONS_CARRIED_FORWARD", prior["reason"])

    def test_r8_unexplained_g06_batch_hold_has_no_limit_or_trace(self):
        from bulk_salary_only import REPORT_COLUMNS, write_batch_bridge
        import csv
        valid = source(year=2026, salary_gross=2_000_000, salary_reference=1_260_000,
                       basic_reference=1_040_000, social_insurance=300_000,
                       deductions_reference=1_340_000, income_tax_withheld=0)
        unknown = {**valid, "fields": {**valid["fields"],
                                      "deductions_reference": 1_610_000}}
        with patch("withholding_reader.pdf_page_count", return_value=3), \
             patch("withholding_reader.extract", side_effect=[valid, unknown, valid]):
            rows = all_page_rows(Path("synthetic.pdf"), target_year=2026)
        self.assertEqual([r["STATUS"] for r in rows], ["PROVISIONAL", "HOLD", "PROVISIONAL"])
        self.assertEqual(rows[0]["REFERENCE_LIMIT"], rows[2]["REFERENCE_LIMIT"])
        self.assertEqual(rows[1]["REASON"], "MORTGAGE_DEDUCTION_DETAIL_REVIEW")
        self.assertEqual(rows[1]["REFERENCE_LIMIT"], "")
        self.assertEqual(rows[1]["FILING_LIMIT"], "")
        self.assertTrue(all(rows[1][k] == "" for k in REPORT_COLUMNS))
        with TemporaryDirectory() as folder:
            target = Path(folder) / "batch.tsv"
            write_batch_bridge(rows, target)
            with target.open(encoding="ascii", newline="") as handle:
                observed = list(csv.DictReader(handle, delimiter="\t"))
        self.assertEqual(observed[1]["REFERENCE_LIMIT"], "")
        self.assertEqual(observed[0]["REFERENCE_LIMIT"], observed[2]["REFERENCE_LIMIT"])

    def test_old_fixture_conflicts_are_still_blocked_separately(self):
        # Preserve the old mismatches as two negative controls, not a
        # relaxed tolerance or an updated expected result for bad data.
        for change, code in (({"basic_reference": 630000}, "MORTGAGE_BASIC_DEDUCTION_REVIEW"),
                             ({"income_tax_withheld": 383900}, "SOURCE_TAX_NOT_RECONCILED")):
            self.assertEqual(make_automatic_reference(source(**change), 2026),
                             {"status": "HOLD", "reason": code})

    def test_numeric_trace_matches_the_same_selected_model(self):
        result = make_automatic_reference(source(), 2026)
        trace = result["report_trace"]
        self.assertEqual(trace["R_SOURCE_YEAR"], 2025)
        self.assertEqual(trace["R_SOURCE_BASIC"], 580000)
        self.assertEqual(trace["R_SPECIAL_CAP"], trace["R_RESIDENT_LEVY"] // 5)
        self.assertGreater(trace["R_RESIDENT_TAXABLE"], 0)
        self.assertGreater(trace["R_SPECIAL_RATIO_PPM"], 0)
        self.assertEqual(trace["R_MODEL_LOCALITY"], "UNCERTAIN")
        self.assertNotIn("name", str(trace).lower())

    def test_small_r8_life_reference_requires_integer_evidence(self):
        from audit_withholding_reconciliation import progressive_income_tax
        for premium, invalid in ((1, True), (10000, 10000.0)):
            total = 2050000 + premium
            taxable = (5200000 - total) // 1000 * 1000
            withheld = progressive_income_tax(taxable) * 1021 // 100000 * 100
            item = source(year=2026, salary_gross=7000000,
                          salary_reference=5200000, basic_reference=670000,
                          social_insurance=1000000, dependent_general_count=1,
                          life_new=premium, life_deduction_reference=premium,
                          deductions_reference=total, income_tax_withheld=withheld)
            good = make_automatic_reference(item, 2026)
            self.assertEqual(good["status"], "AUTO_REFERENCE", good)
            item["fields"]["life_deduction_reference"] = invalid
            bad = make_automatic_reference(item, 2026)
            self.assertEqual(bad, {"status":"HOLD", "reason":"MORTGAGE_LIFE_PREMIUM_REVIEW"})
            self.assertNotIn("limit", bad)

    def test_unverified_housing_is_hold_not_an_undiscounted_limit(self):
        result = make_automatic_reference(
            source(mortgage_possible_credit=300_000), 2026)
        self.assertEqual(result["status"], "HOLD")
        self.assertNotIn("limit", result)

    def test_same_year_2026_mortgage_is_one_stop_and_comparison_stays_optional(self):
        candidate = source(
            year=2026, salary_gross=7_000_000,
            salary_reference=5_200_000, deductions_reference=1_670_000,
            social_insurance=1_000_000, basic_reference=670_000,
            income_tax_withheld=0, mortgage_possible_credit=300_000,
            mortgage_credit=278_500, mortgage_claim_count=1, mortgage_occupancy_year=2024)
        actual = make_automatic_reference(candidate, 2026)
        self.assertEqual(actual["status"], "AUTO_REFERENCE", actual)
        self.assertTrue(actual["mortgage_mode"])
        self.assertEqual(actual["limit"] % 1000, 0)
        self.assertIn("NO_TAX_RETURN_ONE_STOP_ASSUMED", actual["reason"])
        self.assertIn("MORTGAGE_ONE_STOP_5PCT_MODEL_PROVISIONAL", actual["reason"])
        self.assertNotIn("MORTGAGE_CREDIT_NOT_MODELLED", actual["reason"])
        self.assertNotIn("name", str(actual["report_trace"]).lower())
        # Same source reused for the next tax year must not project the
        # mortgage balance, housing credit and residency as already known.
        projected = make_automatic_reference(candidate, 2025)
        self.assertEqual(projected["status"], "HOLD")

    def test_special_locality_and_omitted_housing_carryover_are_hold(self):
        annual = source(
            year=2026, salary_gross=7_000_000,
            salary_reference=5_200_000, deductions_reference=1_670_000,
            social_insurance=1_000_000, basic_reference=670_000,
            income_tax_withheld=0, mortgage_possible_credit=300_000,
            mortgage_credit=278_500, mortgage_claim_count=1, mortgage_occupancy_year=2024)
        annual["municipality_hint"] = {"name": "synthetic city",
                                        "class": "SPECIAL"}
        special = make_automatic_reference(annual, 2026)
        self.assertEqual(special["status"], "HOLD")
        self.assertEqual(special["reason"], "MORTGAGE_LOCAL_TAX_REVIEW")
        self.assertNotIn("limit", special)
        annual["municipality_hint"] = {"class": "STANDARD"}
        del annual["fields"]["mortgage_possible_credit"]
        unverified = make_automatic_reference(annual, 2026)
        self.assertEqual(unverified["status"], "HOLD")
        self.assertEqual(unverified["reason"],
                         "MORTGAGE_POSSIBLE_AMOUNT_MISSING")
        self.assertNotIn("limit", unverified)
        with patch("withholding_reader.pdf_page_count", return_value=2), \
             patch("withholding_reader.extract",
                   side_effect=[annual, annual]):
            rows = all_page_rows(Path("synthetic.pdf"), target_year=2026)
        self.assertTrue(all(row["STATUS"] == "HOLD" for row in rows))
        self.assertEqual(
            [row["REASON"] for row in rows],
            ["MORTGAGE_POSSIBLE_AMOUNT_MISSING"] * 2)

    def test_2026_mortgage_with_insurance_uses_distinct_resident_relief(self):
        # Synthetic ¥7m salary, single approved 2024 mortgage. The slip
        # gives national new-life deduction ¥40,000, whereas the resident
        # relief computed from the same ¥120,000 premium is ¥28,000.
        insured = source(
            year=2026, salary_gross=7_000_000,
            salary_reference=5_200_000, basic_reference=670_000,
            social_insurance=1_000_000,
            life_new=120_000, life_deduction_reference=40_000,
            under23_life_eligible_flag=0,  # explicitly confirmed in this synthetic ordinary case
            deductions_reference=1_710_000, income_tax_withheld=0,
            mortgage_possible_credit=300_000, mortgage_credit=270_500,
            mortgage_claim_count=1, mortgage_occupancy_year=2024)
        accepted = make_automatic_reference(insured, 2026)
        self.assertEqual(accepted["status"], "AUTO_REFERENCE", accepted)
        self.assertTrue(accepted["mortgage_mode"])
        self.assertEqual(
            accepted["report_trace"]["R_RESIDENT_DEDUCTIONS"], 1_458_000)
        self.assertGreater(accepted["limit"], 0)
        unconfirmed = dict(insured, fields=dict(insured["fields"]))
        del unconfirmed["fields"]["under23_life_eligible_flag"]
        self.assertEqual(make_automatic_reference(unconfirmed, 2026), {
            "status": "HOLD", "reason": "MORTGAGE_FAMILY_DEDUCTION_REVIEW"})
        # Nonreconciling the printed national deduction cannot be silently
        # mistaken for identical local and national life relief.
        insured["fields"]["life_deduction_reference"] = 39_999
        held = make_automatic_reference(insured, 2026)
        self.assertEqual(held["status"], "HOLD")
        self.assertEqual(held["reason"], "MORTGAGE_LIFE_PREMIUM_REVIEW")

    def test_prior_year_spouse_earthquake_under16_mortgage_projection(self):
        # All synthetic values: reproduce deduction CATEGORIES, not any
        # actual taxpayer's income, identity, source document or amounts.
        fixture = source(
            salary_gross=7_600_000, salary_reference=5_740_000,
            basic_reference=630_000, social_insurance=1_230_000,
            deductions_reference=2_312_000, income_tax_withheld=0,
            life_new=150_000, medical_care=20_000,
            life_deduction_reference=60_000,
            earthquake_deduction_reference=12_000,
            old_long_premium_reference=0,
            spouse_income_reference=300_000,
            spouse_deduction_reference=380_000,
            under16_count=2,
            mortgage_possible_credit=300_000, mortgage_credit=258_100,
            mortgage_occupancy_year=2024, mortgage_claim_count=1,
        )
        from audit_withholding_reconciliation import reconcile
        from batch_source_deductions import reconcile_mortgage_deductions
        self.assertEqual(reconcile(2025, fixture["fields"])["source_tax"], "MATCH")
        detail = reconcile_mortgage_deductions(
            fixture["fields"], 2025, 2026, 630_000, 5_740_000, 5_740_000)
        self.assertEqual(detail["source_national"], 2_312_000)
        self.assertEqual(detail["target_national"], 2_372_000)
        self.assertEqual(detail["target_resident"], 2_040_000)  # Resident care relief is ¥16k
        projected = make_automatic_reference(fixture, 2026)
        self.assertEqual(projected["status"], "AUTO_REFERENCE", projected)
        self.assertTrue(projected["mortgage_mode"])
        self.assertGreater(projected["limit"], 0)
        self.assertEqual(projected["report_trace"]["R_SOURCE_YEAR"], 2025)
        self.assertEqual(projected["target_year"], 2026)
        self.assertIn("MORTGAGE_BALANCE_CHANGE_NOT_MODELLED",
                      projected["reason"])
        self.assertIn("UNDER23_DEPENDENTS_ASSUMED_ELIGIBLE_NEXT_YEAR",
                      projected["reason"])
        with patch("withholding_reader.pdf_page_count", return_value=1), \
             patch("withholding_reader.extract", return_value=fixture):
            row = all_page_rows(Path("fictional.pdf"), target_year=2026)[0]
        self.assertEqual(row["STATUS"], "PROVISIONAL", row)
        self.assertEqual(row["REASON"], "AUTO_ONE_STOP_HOUSING")
        self.assertEqual(row["R_SOURCE_YEAR"], 2025)

        # The G13 amount may be located left of its printed code; only the
        # explicit G09 flag, G43 spouse income and exact G06 residual permit
        # an assumption, which must be labelled as such.
        inferred = {**fixture, "fields": {**fixture["fields"],
                                          "spouse_eligibility_flag": 1}}
        del inferred["fields"]["spouse_deduction_reference"]
        inferred_result = make_automatic_reference(inferred, 2026)
        self.assertEqual(inferred_result["status"], "AUTO_REFERENCE",
                         inferred_result)
        self.assertIn("SOURCE_SPOUSE_DEDUCTION_INFERRED_FROM_TOTAL",
                      inferred_result["reason"])
        with patch("withholding_reader.pdf_page_count", return_value=1), \
             patch("withholding_reader.extract", return_value=inferred):
            inferred_row = all_page_rows(Path("fictional.pdf"), target_year=2026)[0]
        self.assertEqual(inferred_row["STATUS"], "PROVISIONAL")
        self.assertEqual(inferred_row["REASON"],
                         "AUTO_ONE_STOP_HOUSING_SPOUSE_INFERRED")
        inferred["fields"]["spouse_eligibility_flag"] = 0
        self.assertEqual(make_automatic_reference(inferred, 2026)["reason"],
                         "MORTGAGE_SPOUSE_DEDUCTION_REVIEW")

        # Neither invalid spouse entitlement nor old-long earthquake relief
        # is laundered into a plausible-looking reference amount.
        for mutation, reason in (
            ({"spouse_income_reference": 900_000},
             "MORTGAGE_SPOUSE_DEDUCTION_REVIEW"),
            ({"old_long_premium_reference": 10_000},
             "MORTGAGE_EARTHQUAKE_REVIEW"),
            ({"life_deduction_reference": 59_000},
             "MORTGAGE_LIFE_PREMIUM_REVIEW"),
            ({"deductions_reference": 2_311_999},
             "MORTGAGE_DEDUCTION_DETAIL_REVIEW"),
        ):
            changed = {**fixture,
                       "fields": {**fixture["fields"], **mutation}}
            actual = make_automatic_reference(changed, 2026)
            self.assertEqual(actual["status"], "HOLD", actual)
            self.assertEqual(actual["reason"], reason)
            self.assertNotIn("limit", actual)

    def test_first_year_and_2022_mortgage_classes_fail_closed(self):
        base = dict(year=2026, salary_gross=7_000_000,
                    salary_reference=5_200_000, deductions_reference=1_670_000,
                    social_insurance=1_000_000, basic_reference=670_000,
                    income_tax_withheld=0, mortgage_possible_credit=300_000,
                    mortgage_credit=278_500, mortgage_claim_count=1)
        for occupancy in (2022, 2026, 2027):
            with self.subTest(occupancy=occupancy):
                proposal = make_automatic_reference(
                    source(**base, mortgage_occupancy_year=occupancy), 2026)
                self.assertEqual(proposal["status"], "HOLD", proposal)
                self.assertNotIn("limit", proposal)

    def test_no_numeric_for_wrong_year_or_incomplete_deductions(self):
        for evidence, target in (
            (source(), 2027),
            (source(year=2026), 2025),
            (source(deductions_reference=100), 2026),
            ({**source(), "warnings": ["CONFLICT_salary_gross"]}, 2026),
            ({**source(), "format": "SCAN_OCR"}, 2026),
        ):
            report = make_automatic_reference(evidence, target)
            self.assertEqual(report["status"], "HOLD", report)
            self.assertNotIn("limit", report)

    def test_native_blank_g26_is_only_a_provisional_zero_hypothesis(self):
        original = source(social_insurance=0, deductions_reference=580000,
                          income_tax_withheld=843800)
        original["warnings"] = ["BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW"]
        proposed = make_automatic_reference(original, 2026)
        self.assertEqual(proposed["status"], "AUTO_REFERENCE")
        self.assertIn("BLANK_SOCIAL_INSURANCE_ASSUMED_ZERO", proposed["reason"])
        original["fields"].pop("social_insurance")
        self.assertEqual(make_automatic_reference(original, 2026)["status"], "HOLD")

    def test_non_salary_facts_are_assumptions_never_certifications(self):
        candidate = make_automatic_reference(source(), 2025)
        self.assertEqual(candidate["status"], "AUTO_REFERENCE")
        self.assertNotIn("VERIFIED", candidate["status"])
        self.assertIn("NO_OTHER_CREDITS_ASSUMED", candidate["reason"])


    def test_batch_2026_reference_from_two_2025_pages_without_any_dialog(self):
        original = source()
        with patch("withholding_reader.pdf_page_count", return_value=2), \
                patch("withholding_reader.extract", side_effect=[original, original]):
            rows = all_page_rows(Path("synthetic.pdf"), target_year=2026)
        self.assertEqual(len(rows), 2)
        for index, row in enumerate(rows, 1):
            self.assertEqual(row["PAGE"], index)
            self.assertEqual(row["YEAR"], 2026)
            self.assertEqual(row["STATUS"], "PROVISIONAL")
            self.assertEqual(row["REASON"], "AUTO_SOURCE_ASSUMPTION")
            self.assertGreater(row["REFERENCE_LIMIT"], 0)
        with patch("withholding_reader.pdf_page_count", return_value=2), \
                patch("withholding_reader.extract", side_effect=[original, ValueError("damaged")]):
            rows = all_page_rows(Path("synthetic.pdf"), target_year=2026)
        self.assertEqual(rows[1]["STATUS"], "HOLD")
        self.assertEqual(rows[1]["REFERENCE_LIMIT"], "")

    def test_v4_mortgage_filing_amount_is_numeric_and_never_in_hold(self):
        import csv
        from bulk_salary_only import write_batch_bridge
        # The historical generic fixture contains unexplained same-year
        # G06 excess; preserve it as a negative control, not a real filing case.
        from audit_withholding_reconciliation import progressive_income_tax
        unexplained = source(year=2026)
        tax = progressive_income_tax((unexplained["fields"]["salary_reference"]
                    - unexplained["fields"]["deductions_reference"]) // 1000 * 1000)
        unexplained["fields"]["income_tax_withheld"] = tax * 1021 // 100000 * 100
        self.assertEqual(make_automatic_reference(unexplained, 2026),
                         {"status": "HOLD", "reason": "MORTGAGE_DEDUCTION_DETAIL_REVIEW"})
        # This transport-only positive fixture has exact basic/social-only G06
        # and an independently reconstructed matching G08.
        valid = source(year=2026)
        f = valid["fields"]
        f["deductions_reference"] = f["basic_reference"] + f["social_insurance"]
        taxable = (f["salary_reference"] - f["deductions_reference"]) // 1000 * 1000
        f["income_tax_withheld"] = progressive_income_tax(taxable) * 1021 // 100000 * 100
        with patch("withholding_reader.pdf_page_count", return_value=2), \
             patch("withholding_reader.extract", side_effect=[valid, valid]), \
             patch("automatic_slip_reference.make_automatic_reference") as model:
            model.return_value = make_automatic_reference(valid, 2026)
            # Artificially inject a comparison only for transport testing:
            # this does NOT assert real tax-filing superiority.
            model.return_value["filing_higher_limit"] = (
                model.return_value["limit"] + 10_000)
            model.return_value["filing_limit"] = (
                model.return_value["limit"] + 10_000)
            model.return_value["mortgage_mode"] = True
            rows = all_page_rows(Path("synthetic.pdf"), target_year=2026)
        self.assertEqual(rows[0]["FILING_LIMIT"], rows[0]["REFERENCE_LIMIT"]+10_000)
        self.assertEqual(rows[0]["REASON"], "AUTO_ONE_STOP_HOUSING")
        with TemporaryDirectory() as folder:
            target = Path(folder) / "batch.tsv"
            write_batch_bridge(rows, target)
            with target.open(encoding="ascii", newline="") as f:
                observed = list(csv.DictReader(f, delimiter="\t"))
        self.assertEqual(len(observed), 2)
        self.assertEqual(observed[0]["FILING_LIMIT"],
                         str(rows[0]["FILING_LIMIT"]))
        rows[0]["FILING_LIMIT"] = -1_000
        with TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "INVALID_FILING_COMPARISON"):
                write_batch_bridge(rows, Path(folder) / "invalid.tsv")

    def test_v3_name_hex_retains_exact_person_page_association(self):
        import csv
        from recipient_name import encode
        from bulk_salary_only import write_batch_bridge, REPORT_COLUMNS
        valid = source()
        valid["recipient_name_hex"] = encode("山田 太郎")
        other = {**source(), "warnings": ["INVALID_SALARY"],
                 "recipient_name_hex": encode("佐藤 花子")}
        with patch("withholding_reader.pdf_page_count", return_value=2), \
                patch("withholding_reader.extract", side_effect=[valid, other]):
            rows = all_page_rows(Path("synthetic.pdf"), target_year=2026)
        self.assertEqual(rows[0]["PAGE"], 1)
        self.assertEqual(rows[1]["PAGE"], 2)
        self.assertNotEqual(rows[0]["RECIPIENT_NAME_HEX"],
                            rows[1]["RECIPIENT_NAME_HEX"])
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "batch.tsv"
            write_batch_bridge(rows, target)
            text = target.read_text(encoding="ascii")
            self.assertNotIn("山田", text)
            self.assertNotIn("佐藤", text)
            with target.open(encoding="ascii", newline="") as handle:
                observed = list(csv.DictReader(handle, delimiter="\t"))
        self.assertEqual(observed[0]["RECIPIENT_NAME_HEX"], encode("山田 太郎"))
        self.assertEqual(observed[1]["RECIPIENT_NAME_HEX"], encode("佐藤 花子"))
        self.assertEqual(observed[1]["STATUS"], "HOLD")
        self.assertTrue(all(observed[1][key] == "" for key in REPORT_COLUMNS))
        rows[1]["RECIPIENT_NAME_HEX"] = "003D00530055004D0028"
        with TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                write_batch_bridge(rows, Path(tmp) / "invalid.tsv")

    def test_v2_per_page_report_bridge_holds_unsafe_pages_without_details(self):
        import csv
        from bulk_salary_only import write_batch_bridge, REPORT_COLUMNS
        valid = source()
        invalid = {**source(), "warnings": ["INVALID_SALARY"]}
        with patch("withholding_reader.pdf_page_count", return_value=2), \
                patch("withholding_reader.extract", side_effect=[valid, invalid]):
            rows = all_page_rows(Path("synthetic.pdf"), target_year=2026)
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "batch.tsv"
            write_batch_bridge(rows, out)
            with out.open(encoding="ascii", newline="") as f:
                lines = list(csv.DictReader(f, delimiter="\t"))
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0]["STATUS"], "PROVISIONAL")
        self.assertEqual(lines[0]["R_SOURCE_YEAR"], "2025")
        self.assertGreater(int(lines[0]["R_RESIDENT_LEVY"]), 0)
        self.assertEqual(lines[1]["STATUS"], "HOLD")
        self.assertTrue(all(lines[1][k] == "" for k in REPORT_COLUMNS))

    def test_local_json_cli_exports_auto_reference_and_no_identifier(self):
        with TemporaryDirectory() as tmp:
            file = Path(tmp) / "synthetic.json"
            output = Path(tmp) / "result.json"
            bridge = Path(tmp) / "bridge.tsv"
            raw = source()
            file.write_text(json.dumps({
                "schema": "furusato-withholding/v1",
                "year": raw["year"],
                "fields": raw["fields"],
            }), encoding="utf-8")
            cli = Path(__file__).with_name("withholding_reader.py")
            run = subprocess.run([
                sys.executable, str(cli), "--input", str(file),
                "--output", str(output), "--bridge", str(bridge),
                "--auto-reference-year", "2026",
            ], text=True, capture_output=True, check=False, timeout=30)
            self.assertEqual(run.returncode, 0, run.stderr)
            data = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(data["automatic_reference"]["status"], "AUTO_REFERENCE")
            output_text = bridge.read_text(encoding="utf-8")
            self.assertIn("AUTO_STATUS\tAUTO_REFERENCE", output_text)
            self.assertIn("AUTO_SCOPE\tUNVERIFIED_SOURCE_ONLY", output_text)
            self.assertIn("AUTO_YEAR\t2026", output_text)
            self.assertNotIn("personal_name", output_text)
            self.assertNotIn("residential_address", output_text)

if __name__ == "__main__":
    unittest.main(verbosity=2)
