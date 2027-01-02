"""Synthetic producer/bridge and VBA source contracts. No Excel or VBA runtime."""
import ast
import csv
import inspect
import io
import os
import re
import unittest
from pathlib import Path

import automatic_slip_reference as auto
import bulk_salary_only as bulk
from withholding_reader import _write_bridge_rows, _native_life_amount_veto

VBA = Path(os.environ.get('FURUSATO_SOURCE_VBA',
           Path(__file__).resolve().parents[1] / 'vba' / 'TaxLawUpdater.bas')).read_text('utf-8')


def function(name):
    return VBA.split('Private Function ' + name + '(', 1)[1].split('End Function', 1)[0]


def case_codes(name):
    return {code for line in function(name).splitlines() if line.startswith('        Case ')
            for code in re.findall(r'"([A-Z0-9_]+)"', line)}


def prefix_codes(name):
    return tuple(re.findall(r'"([A-Z0-9_]+)"', function(name).split('In Array(', 1)[1].split(')', 1)[0]))


KNOWN = case_codes('SingleFixedWarning') | {
    p + field for p in prefix_codes('SingleKnownWarning') for field in case_codes('SingleWarningField')}
FATAL = prefix_codes('SingleFatalWarning')
AUTO = case_codes('SingleAutoCaveat')
BASE = {'SALARY_ONLY_ASSUMED', 'LOCAL_TAX_RESIDENCE_UNCONFIRMED',
        'NATIONAL_TO_LOCAL_DEDUCTIONS_ASSUMED', 'NO_OTHER_CREDITS_ASSUMED'}


def model(wire):  # Independent Python model of the targeted gates, not an Excel run
    src = wire.get('WARNINGS')
    if not isinstance(src, str) or len(src) > 32000:
        return False
    warnings = src.split(';') if src else []
    if any(not re.fullmatch('[a-zA-Z_0-9]{1,64}', w) or w.upper() not in KNOWN for w in warnings):
        return False
    if wire.get('AUTO_STATUS') == 'HOLD':
        return 'AUTO_LIMIT' not in wire and 'AUTO_WARNINGS' not in wire
    reason = wire.get('AUTO_WARNINGS', '')
    if not reason or len(reason) > 230 or any(w.upper().startswith(FATAL) for w in warnings):
        return False
    parts = reason.split(';')
    c = set(parts)
    return (c <= AUTO and len(c) == len(parts) and BASE <= c
            and 'NO_TAX_RETURN_ONE_STOP_ASSUMED' in c
            and not c.intersection({'FIRST_YEAR_TAX_RETURN_REQUIRED', 'MORTGAGE_FILING_ONLY_PROVISIONAL'})
            and len(c & {'MUNICIPALITY_FROM_DOCUMENT_ASSUMED', 'MUNICIPALITY_RATE_UNCERTAIN'}) == 1
            and ('BLANK_SOCIAL_INSURANCE_ASSUMED_ZERO' in c) ==
            ('BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW' in {w.upper() for w in warnings}))


def wire(warnings=(), target=2025):
    payload = {'status': 'REQUIRES_REVIEW' if warnings else 'READY_FOR_EXCEL_CROSSCHECK',
               'year': 2025, 'format': 'PDF_TEXT', 'warnings': list(warnings), 'fields': {
                   'salary_gross': 8_800_000, 'salary_reference': 6_850_000,
                   'deductions_reference': 2_871_190, 'social_insurance': 2_183_340,
                   'income_tax_withheld': 375_800, 'basic_reference': 580_000}}
    payload['automatic_reference'] = auto.make_automatic_reference(payload, target)
    s = io.StringIO()
    _write_bridge_rows(payload, csv.writer(s, delimiter='\t'))
    return dict(csv.reader(io.StringIO(s.getvalue()), delimiter='\t'))


class WarningBridgeTests(unittest.TestCase):
    def test_exact_source_vocabulary_and_fatal_class(self):
        self.assertEqual(KNOWN, bulk._SOURCE_WARNING_CODES)
        self.assertEqual(FATAL, auto.FATAL_WARNINGS)
        for code in sorted(KNOWN):
            self.assertEqual(bulk.source_warning_codes([code.lower()]), [code])
            hold = {'WARNINGS': code.lower(), 'AUTO_STATUS': 'HOLD'}
            self.assertTrue(model(hold), code)

    def test_reader_native_life_amount_diagnostics_survive_without_an_amount(self):
        for tag in ('G27', 'G30', 'G31', 'G32', 'G33', 'G34'):
            flags = list(_native_life_amount_veto([(1, 1, 9, 9, tag+'AB')], [], {}))
            self.assertEqual(len(flags), 1)
            code = flags[0][1]
            self.assertEqual(code, 'UNSUPPORTED_'+tag+'_UNPARSED_AMOUNT')
            self.assertEqual(bulk.source_warning_codes([code]), [code])
            w = wire([code])
            self.assertEqual(w['AUTO_STATUS'], 'HOLD')
            self.assertEqual(w['WARNINGS'], code)
            self.assertTrue(model(w))
            self.assertFalse(model({**wire(), 'WARNINGS': code}))

    def test_g29_mortgage_credit_source_hold_is_transport_only(self):
        # A native G29 warning is a valid diagnostic, never permission for a limit.
        from withholding_reader import G29_UNPARSED, _native_g29_credit_veto
        self.assertTrue(_native_g29_credit_veto([(1, 1, 9, 9, 'G29?')], [], None))
        self.assertEqual(G29_UNPARSED, 'UNSUPPORTED_G29_UNPARSED_AMOUNT')
        for other in ([], ['YEAR_NOT_APPROVED']):
            response = wire([G29_UNPARSED] + other)
            self.assertEqual(response['AUTO_STATUS'], 'HOLD')
            self.assertEqual(response['WARNINGS'].split(';'), [G29_UNPARSED] + other)
            self.assertNotIn('AUTO_LIMIT', response)
            self.assertTrue(model(response))
            self.assertFalse(model({**response, 'AUTO_LIMIT': '0'}))
            self.assertFalse(model({**wire(), 'WARNINGS': response['WARNINGS']}))
        for invalid in (G29_UNPARSED + '_X', 'UNSUPPORTED_G29_UNOBSERVED_AMOUNT'):
            self.assertFalse(model({'WARNINGS': invalid, 'AUTO_STATUS': 'HOLD'}))

    def test_actual_emittable_automatic_codes_not_lookalike_conditions(self):
        nodes = ast.walk(ast.parse(inspect.getsource(auto.make_automatic_reference)))
        values = []
        for n in nodes:
            if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'caveats' for t in n.targets):
                values.append(n.value)
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'append'
                    and isinstance(n.func.value, ast.Name) and n.func.value.id == 'caveats'):
                values.append(n.args[0])
        expected = {v.value for node in values for v in ast.walk(node)
                    if isinstance(v, ast.Constant) and isinstance(v.value, str)}
        self.assertEqual(AUTO, expected)

    def test_data_and_preflight_order(self):
        entry = VBA.split('Public Sub ImportWithholding()', 1)[1].split('End Sub', 1)[0]
        for guard in ('Not fields.Exists("WARNINGS")', 'fields("WARNINGS") = CheckedSingleWarnings(',
                      'If Not ValidSingleAutoCaveats(', 'If fatalSourceWarning Then', 'checkedLimit = CheckedSingleAutoLimit('):
            self.assertLess(entry.index(guard), entry.index('SaveCopyAs'), guard)
        self.assertIn('Not fields.Exists("AUTO_WARNINGS")', entry)
        self.assertIn('If Len(raw) = 0 Or Len(raw) > 230 Then Exit Function', function('ValidSingleAutoCaveats'))
        self.assertIn('Not SingleKnownWarning(token)', function('CheckedSingleWarnings'))
        self.assertIn('result = result & CStr(part)', function('CheckedSingleWarnings'))
        self.assertIn('If seen.Exists(CStr(part)) Then Exit Function', function('ValidSingleAutoCaveats'))
        self.assertIn('If Not SingleAutoCaveat(CStr(part)) Then Exit Function', function('ValidSingleAutoCaveats'))
        self.assertIn('BLANK_SOCIAL_INSURANCE_ASSUMED_ZERO', function('ValidSingleAutoCaveats'))
        for proc in ('CheckedSingleWarnings', 'ValidSingleAutoCaveats'):
            for line in function(proc).splitlines():
                if 'Err.Raise' in line:
                    self.assertNotIn('&', line)  # no raw-token echo

    def test_valid_producer_and_preserved_hold(self):
        for ws in ([], ['INCOMPLETE_OR_UNVERIFIED'], ['BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW'],
                   ['INVALID_LABELLED_salary_gross'], ['UNSUPPORTED_G46_UNPARSED_AMOUNT']):
            for year in (2025, 2026):
                w = wire(ws, year)
                self.assertEqual(w['WARNINGS'], ';'.join(ws))
                expected = len(w.get('AUTO_WARNINGS', '')) <= 230
                self.assertEqual(model(w), expected, (ws, year))
        self.assertEqual(wire(['INVALID_LABELLED_salary_gross'])['AUTO_STATUS'], 'HOLD')

    def test_unknown_missing_private_and_contradictions(self):
        w = wire()
        for bad in ('PRIVATE_123', 'INVALID_X', 'no code', 'A'*65, 'abc;', 'a;;b', 'Ａ', '=synthetic'):
            for k in ('WARNINGS', 'AUTO_WARNINGS'):
                self.assertFalse(model({**w, k: bad}))
        for k in ('WARNINGS', 'AUTO_WARNINGS'):
            self.assertFalse(model({a:v for a,v in w.items() if a != k}))
        for code in sorted(KNOWN):
            if code.startswith(FATAL):
                self.assertFalse(model({**w, 'WARNINGS': code}), code)
        for s in (';PRIVATE_123', ';', ';SALARY_ONLY_ASSUMED', ';MUNICIPALITY_FROM_DOCUMENT_ASSUMED',
                  ';FIRST_YEAR_TAX_RETURN_REQUIRED', ';BLANK_SOCIAL_INSURANCE_ASSUMED_ZERO'):
            self.assertFalse(model({**w, 'AUTO_WARNINGS': w['AUTO_WARNINGS'] + s}))
        filing = w['AUTO_WARNINGS'].replace('NO_TAX_RETURN_ONE_STOP_ASSUMED','FIRST_YEAR_TAX_RETURN_REQUIRED')
        self.assertFalse(model({**w, 'AUTO_WARNINGS': filing}))
        self.assertFalse(model({**w, 'AUTO_WARNINGS': w['AUTO_WARNINGS']+';MORTGAGE_FILING_ONLY_PROVISIONAL'}))
        for s in w['AUTO_WARNINGS'].split(';'):
            self.assertFalse(model({**w, 'AUTO_WARNINGS': ';'.join(
                x for x in w['AUTO_WARNINGS'].split(';') if x != s)}))
        self.assertFalse(model({**w, 'WARNINGS':'BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW'}))
        h = wire(['INVALID_LABELLED_salary_gross'])
        for k, v in [('AUTO_LIMIT','10'), ('AUTO_WARNINGS',w['AUTO_WARNINGS'])]:
            self.assertFalse(model({**h, k:v}))


if __name__ == '__main__':
    unittest.main()
