"""Historic occupancy isn't evidence of the current year's mortgage credit."""
from copy import deepcopy
import unittest

from automatic_slip_reference import make_automatic_reference
from test_batch_mortgage_one_stop import sample


class PriorOccupancyCurrentAmounts(unittest.TestCase):
    def test_missing_current_amount_on_supported_prior_occupancy_keeps_amounts_blank(self):
        for format_name in ("PDF_TEXT", "PDF_PAGE_SELECTED", "STRUCTURED_JSON"):
            for year in (2023, 2024, 2025):
                for explicit_zero in (False, True):
                    with self.subTest(fmt=format_name, year=year, explicit_zero=explicit_zero):
                        e = sample(occupancy=year, used=0)
                        e["format"] = format_name
                        fields = e["fields"]
                        fields.pop("mortgage_possible_credit")
                        if not explicit_zero:
                            fields.pop("mortgage_credit")
                        # Genuine zero current credit would yield this source tax.
                        fields["income_tax_withheld"] = 284_300
                        before = deepcopy(e)
                        out = make_automatic_reference(e, 2026)
                        self.assertEqual(out, {"status": "HOLD",
                            "reason": "MORTGAGE_POSSIBLE_AMOUNT_MISSING"})
                        self.assertEqual(e, before)

    def test_conflicting_bad_values_and_unsupported_claim_remain_separate(self):
        cases = [
            {"mortgage_credit": False}, {"mortgage_credit": None},
            {"mortgage_credit": -1}, {"mortgage_possible_credit": 0},
            {"mortgage_possible_credit": None}, {"mortgage_claim_count": 2},
            {"mortgage_occupancy_year": 2026}, {"mortgage_occupancy_year": 2022},
        ]
        for change in cases:
            with self.subTest(change=change):
                e = sample(occupancy=2024, used=0)
                e["fields"].pop("mortgage_possible_credit")
                e["fields"].update(change)
                result = make_automatic_reference(e, 2026)
                self.assertEqual(result["status"], "HOLD")
                self.assertNotEqual(result["reason"], "MORTGAGE_POSSIBLE_AMOUNT_MISSING")

    def test_valid_and_unrelated_records_unchanged(self):
        self.assertEqual(make_automatic_reference(sample(), 2026)["status"],
                         "AUTO_REFERENCE")
