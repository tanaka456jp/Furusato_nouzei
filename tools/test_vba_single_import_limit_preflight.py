"""VBA wiring contracts and Python model, NOT native VBA, worksheet execution or rollback."""
from pathlib import Path
import os
import random
import re
import unittest

SOURCE = Path(os.environ.get('FURUSATO_SOURCE_VBA',
                            Path(__file__).resolve().parents[1] / 'vba' / 'TaxLawUpdater.bas')).read_text('utf-8')
def proc(name, kind):
    m = re.search(r'^(?:Public|Private) ' + kind + ' ' + name + r'\(.*?^End ' + kind + '$',
                  SOURCE, flags=re.M | re.S)
    if not m:
        raise AssertionError('missing ' + name)
    return m.group(0)

def inputs():
    cases = ['', '0', '1', '000000', '000010', '1000000000', '01000000000',
             '1.0', '+1', '-0', ' 1', '1 ', '\t1', '1,000', '1e3', '1E+9',
             '&H10', '４', '٠', '０1', '\x001', '1\r', '1\n', '\u202e0', '9'*256+'!',
             '0'*4096, '0'*4096+'1000000000', '0'*4096+'1000000001', '9'*4096]
    for j in (10**k for k in range(1,13)):
        for i in range(j-7,j+8):
            cases.extend([str(i), '000'+str(i)])
    rng = random.Random(20261228)
    for _ in range(200):
        n=str(rng.randrange(0, 2000000001))
        cases.append(n)
        cases.append(n[:2]+rng.choice(' +.,x-')+n[2:])
    return list(dict.fromkeys(cases))

def oracle(raw):
    if not re.fullmatch(r'[0-9]+', raw): return 'E381'
    canon = raw.lstrip('0') or '0'
    if len(canon)>10 or (len(canon)==10 and canon>'1000000000'): return 'E382'
    return 'V'+canon

class Tests(unittest.TestCase):
    def test_check_precedes_all_single_import_mutations(self):
        s=proc('ImportWithholding','Sub')
        early=s.index('checkedLimit = CheckedSingleAutoLimit(CStr(fields("AUTO_LIMIT")))')
        before=s[:early]
        for token in ('UniqueBackupPath(','.SaveCopyAs','ResetSeparateInputs home','ResetRelativeInputs',
                      'PrepareAdditionalIncomeForImport extra','ClearContents','Application.Calculate'):
            self.assertNotIn(token,before)
        self.assertNotRegex(before,r'(?im)^\s*(?:home|extra|ThisWorkbook\.Worksheets\(.*?\))\.Range\([^\n]+?\)\.Value2\s*=')
        self.assertLess(early,s.index('backup = UniqueBackupPath(ThisWorkbook)'))
        self.assertLess(s.index('ThisWorkbook.SaveCopyAs backup'),s.index('extra.Range("B45").Value2 = checkedLimit'))

    def test_guard_scope_hold_manual_and_single_consumer(self):
        s=proc('ImportWithholding','Sub')
        quick=s.split('If quick Then\n        If Not fields.Exists("AUTO_STATUS")',1)[1].split('End Select\n    End If',1)[0]
        hold,auto=quick.split('Case "HOLD"',1)[1].split('Case "AUTO_REFERENCE"',1)
        self.assertIn('If fields.Exists("AUTO_LIMIT") Then _',hold)
        self.assertNotIn('CheckedSingleAutoLimit(',hold)
        self.assertIn('checkedLimit = CheckedSingleAutoLimit(CStr(fields("AUTO_LIMIT")))\n                hasCheckedLimit = True\n            Case Else',auto)
        self.assertEqual(s.count('hasCheckedLimit = True'),1)
        self.assertEqual(s.count('CStr(fields("AUTO_LIMIT"))'),1)
        self.assertIn('If hasCheckedLimit Then\n        extra.Range("B45").Value2 = checkedLimit',s)
        self.assertIn('extra.Range("B46").Value2 = "AUTO_REFERENCE"',s)

    def test_helper_and_independent_reference(self):
        # Fail if any executable statement changes: the model below is intentionally
        # specific to this verified helper, not an implementation of all of VBA.
        body=proc('CheckedSingleAutoLimit','Function').splitlines()[1:-1]
        flat=' '.join(' '.join(body).split()).replace(' _ ', ' ')
        expected=' '.join("""
Dim i As Long, digit As Long, amount As Long, overLimit As Boolean
If Len(raw) = 0 Then Err.Raise vbObjectError + 381, , "自動参考額が整数ではありません。"
For i = 1 To Len(raw)
digit = AscW(Mid$(raw, i, 1)) - 48&
If digit < 0 Or digit > 9 Then Err.Raise vbObjectError + 381, , "自動参考額が整数ではありません。"
If Not overLimit Then
If amount > 100000000 Or (amount = 100000000 And digit > 0) Then
overLimit = True
Else
amount = amount * 10& + digit
End If
End If
Next i
If overLimit Then Err.Raise vbObjectError + 382, , "自動参考額の範囲外です。"
CheckedSingleAutoLimit = amount
""".split())
        self.assertEqual(flat,expected)
        for token in inputs():
            with self.subTest(token=repr(token)[:50]):
                self.assertEqual(modeled_parser(token),oracle(token))

    def test_single_import_simulated_mutation_order(self):
        s=proc('ImportWithholding','Sub')
        positions={
            'check':s.index('checkedLimit = CheckedSingleAutoLimit(CStr(fields("AUTO_LIMIT")))'),
            'snapshot':s.index('ThisWorkbook.SaveCopyAs backup'),
            'reset':s.index('ResetSeparateInputs home'),
            'write':s.index('extra.Range("B45").Value2 = checkedLimit'),
        }
        order=sorted(positions,key=positions.get)
        for raw in inputs():
            state={'B45':98765,'salary':34567}
            original=state.copy()
            backups=[]
            checked=None
            for op in order:
                if op=='check':
                    checked=modeled_parser(raw)
                    if checked.startswith('E'):
                        break
                elif op=='snapshot': backups.append(state.copy())
                elif op=='reset': state.clear()
                elif op=='write': state['B45']=int(checked[1:])
            result=oracle(raw)
            if result.startswith('E'):
                self.assertEqual((state,backups),(original,[]))
            else:
                self.assertEqual((state,backups),({'B45':int(result[1:])},[original]))

def modeled_parser(raw):
    if not raw: return 'E381'
    amount=0; over=False
    for ch in raw:
        digit=ord(ch)-48
        if not 0<=digit<=9: return 'E381'
        if not over:
            if amount>100000000 or (amount==100000000 and digit>0): over=True
            else: amount=amount*10+digit
    return 'E382' if over else 'V'+str(amount)

if __name__=='__main__':
    unittest.main(verbosity=2)
