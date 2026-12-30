"""C7, print, PDF must agree on split-request/unknown-layout routing.

These tests exercise the VBA *source contract*, not Excel automation. An invalid
layout must not expose a salary report, but a recognized split case may still
navigate to its status and explanation when calculation of the split fails.
"""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
def body(src, name):
    match = re.search(r"^(?:Public|Private) (?:Sub|Function) "+name+
                      r"\b[^\n]*\n(.*?)^End (?:Sub|Function)\s*$",
                      src, re.M | re.S)
    if not match:
        raise AssertionError(f"missing {name}")
    lines = (x.strip() for x in match[1].splitlines())
    return "\n".join(x for x in lines if x and not x.startswith("'"))

def assert_order(case, text, *parts):
    cursor = 0
    for part in parts:
        pos = text.find(part, cursor)
        case.assertNotEqual(pos, -1, f"missing or out of order: {part}")
        cursor = pos + len(part)

class DetailsRoute(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = (ROOT / 'vba/TaxLawUpdater.bas').read_text(encoding='utf-8-sig')

    def test_shared_route_uses_binary_modes_without_guessing(self):
        guard = body(self.src, "DetailRouteProblem")
        assert_order(self, guard, 'chosen = screen.Range("B44").Value2',
            'DetailRouteProblem = "案件区分が確認できません。',
            'If IsEmpty(chosen) Then\nmode = vbNullString\nElseIf VarType(chosen) = vbString Then\nmode = CStr(chosen)\nElse\nExit Function\nEnd If',
            'If StrComp(mode, "給与・通常", vbBinaryCompare) = 0 Then\nDetailRouteProblem = vbNullString',
            'ElseIf StrComp(mode, "申告分離", vbBinaryCompare) = 0 Then\nIf HasSeparateInputs(screen) Then\nDetailRouteProblem = vbNullString\nElse\nDetailRouteProblem = "分離課税の入力画面を確認できません。対応版で再計算してください。"\nEnd If',
            'ElseIf IsEmpty(chosen) Then\nIf PreSelectorDetailLayout(screen) Then DetailRouteProblem = vbNullString\nEnd If')
        self.assertEqual(guard.count('DetailRouteProblem = vbNullString'), 3)
        self.assertEqual(guard.count('Range('), 1)
        for op in ('Trim', 'UCase', 'LCase', 'On Error', '.Activate', '.Value2 =', 'Replace(', 'vbTextCompare'):
            self.assertNotIn(op, guard)
        self.assertEqual(self.src.count('problem = DetailRouteProblem(screen)'), 2)
        # Existing approved layout captions, including the legacy spelling.
        lookup = body(self.src, "HasSeparateInputs")
        self.assertIn('Select Case CStr(screen.Range("A42").Value2)',lookup)
        self.assertTrue(all(x in lookup for x in (
            "詳細設定 | 申告分離課税（検証版）","詳細設定 | 課税自治体・申告分離課税（条件限定）",
            "源泉票なし | 課税自治体・所得・分離課税（条件限定）")))
        self.assertNotIn("Case Else", lookup)

    def test_legacy_route_requires_literal_recorded_caption_and_physically_unused_selector(self):
        legacy = body(self.src,'PreSelectorDetailLayout')
        assert_order(self, legacy, 'If screen.Range("A1").HasFormula Then Exit Function',
            'caption = screen.Range("A1").Value2', 'If VarType(caption) <> vbString Then Exit Function',
            'For Each addr In Array("A42", "A44", "B44", "B55")',
            'If screen.Range(CStr(addr)).HasFormula Then Exit Function',
            'If Not IsEmpty(screen.Range(CStr(addr)).Value2) Then Exit Function', 'Next addr',
            'For Each suffix In Array(', 'If StrComp(CStr(caption), titlePrefix & CStr(suffix), vbBinaryCompare) = 0 Then',
            'PreSelectorDetailLayout = True', 'Exit Function', 'End If', 'Next suffix')
        self.assertEqual(legacy.count('PreSelectorDetailLayout = True'),1)
        self.assertIn('Const titlePrefix As String = "ふるさと納税 寄附限度額試算    "', legacy)
        end = legacy.split('For Each suffix In Array(', 1)[1].split(')',1)[0]
        self.assertEqual(set(re.findall(r'"([^"]+)"', end)), {'v4.18.3 修正検証版', 'v4.17 検証版', '1.0 開発版', 'v4.16 検証版', 'v4.18.1 検証版', 'v4.18.2 正式版', 'v4.13 検証版', 'v4.18 検証版', 'v4.18.2 検証版', 'v4.14 検証版', 'v4.15 検証版'})
        for term in (' Like ', 'Trim', 'CDate', '.Formula =', '.Value2 =', 'On Error Resume Next'):
            self.assertNotIn(term,legacy)

    def test_c7_stops_before_navigation_and_preserves_valid_details(self):
        show = body(self.src,'ShowDetails')
        assert_order(self, show,
            'If Not ResultsAreCurrent() Then', 'Exit Sub\nEnd If',
            'problem = DetailRouteProblem(screen)\nIf Len(problem) > 0 Then\nMsgBox problem, vbExclamation\nExit Sub\nEnd If',
            'If SeparateMode(screen) Then\nApplication.Goto screen.Range("A55"), True\nExit Sub\nEnd If',
            'With ThisWorkbook.Worksheets("計算根拠")\n.Visible = xlSheetVisible\n.Activate\nApplication.Goto .Range("A1"), True')
        self.assertEqual(show.count('.Visible = xlSheetVisible'),1)
        self.assertEqual(show.count('Application.Goto'),2)
        self.assertNotIn('CheckReportAvailable', show)

    def test_print_and_export_keep_both_eligibility_checks(self):
        check = body(self.src,'CheckReportAvailable')
        assert_order(self,check, 'If Not ResultsAreCurrent() Then','Err.Raise vbObjectError + 310',
            'problem = DetailRouteProblem(screen)\nIf Len(problem) > 0 Then Err.Raise vbObjectError + 111, , problem',
            'If SeparateMode(screen) Then','screen.Range("B55").Value2','Err.Raise vbObjectError + 111',
            'screen.Range("B28").Value2','Err.Raise vbObjectError + 111')
        for name, action in (('PrintDetails','.PrintPreview'),('ExportDetailsToFile','.ExportAsFixedFormat')):
            assert_order(self,body(self.src,name),'CheckReportAvailable screen',action)

if __name__ == "__main__":
    unittest.main()
