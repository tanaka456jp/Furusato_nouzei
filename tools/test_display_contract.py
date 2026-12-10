"""Fail-closed static contract for the isolated Windows display evidence collector.

Real desktop coverage requires the PC runner and the captured evidence.
"""
from pathlib import Path
import re
from verify_release_display_matrix import COMMANDS, COMMAND_SHEETS
root = Path(__file__).resolve().parents[1]
ps = (root / "tools/probe_display_layout.ps1").read_text(encoding="utf-8-sig")
workflow = (root / ".github/workflows/workbook.yml").read_text(encoding="utf-8")
for token in (
    "generated synthetic review workbook",
    "StartsWith($runnerTemp",
    "Workbooks.Open($source,0,$true)",
    "$excel.AutomationSecurity = 3",
    "FurusatoWindowCapture]::PrintWindow",
    "foreach ($flags in @(2,0))",
    "$attempt -le 3",
    "$colors.Count -ge 8",
    "EXCEL_CAPTURE_BLANK_OR_UNRENDERED",
    "RedrawWindow($hwnd", "DwmFlush()", "WORKSHEET_VIEW_CHANGED_DURING_CAPTURE",
    "$colors.Count -lt 8", "$x+=7", "$y+=5", "DISPLAY_CAPTURE_ROW_",
    "GetDpiForWindow",
    "review_excel_window_sheet_only.png",
    "review_excel_window_lower_section.png",
    "review_excel_window_mortgage_and_projection.png",
    "review_excel_window_municipality.png",
    "FromHandle($hwnd)",
    "$link.Follow()",
    "$homeSheet.Range($capture.focus).Select()",
    "COMMAND_OVERLAP_OR_CLIP",
    "COMMAND_CAPTION_CLIPS",
    "WORKSHEET_CONTENT_CLIPPED_BY_VIEWPORT",
    "DISPLAY_WORKBOOK_CHANGED_DURING_CAPTURE",
    "ScrollRow = [int]$capture.row",
    "row = 12", "row = 24", "row = 42", "focus = 'D51'",
    "$top = [Math]::Min(350",
    "physical_resolution_verified = $false",
    "screenshots = @($pictures)",
    "display_review.json",
    "furusato-display-review/v2",
    "source_head = $SourceHead",
    "workbook_sha256 = $workbookHash",
    "WRONG_OWNER_OR_PROCEDURE",
    "UNEXPECTED_COMMAND_ACTION_",
    "Furusato_nouzei.xlsm!TaxLawUpdater.",
    "'MEASURED'",
    "'UNVERIFIED'",
    "1920x1080@100", "1920x1080@125", "1366x768@150",
    "ImportWithholdingBatch", "ClearBatchOverviewWithConfirm",
    "ExportAllBatchReferencePDFs",
    "book.Close($false)", "excel.Quit()",
):
    assert token in ps, f"Missing display safety invariant: {token}"
# Regression: malformed replacement previously duplicated the PowerShell collector
# and broke its native parser. Keep the source within the reviewed size.
assert len(ps.splitlines()) < 470, "Display collector contains duplicated or malformed source"
for forbidden in ("SetDisplayConfig", "ChangeDisplaySettings", "Set-DisplayResolution",
                  "GetDesktopWindow", "CopyFromScreen", "BitBlt(", "CAPTURED_PASS"):
    assert forbidden not in ps, f"Unreviewed desktop/screen mutation: {forbidden}"
for token in (
    r".\tools\probe_display_layout.ps1",
    "tools/test_display_contract.py",
    "Furusato_nouzei_DISPLAY_REVIEW_",
    "display_review.json",
    "verify_release_display_matrix.py",
):
    assert token in workflow, f"Display CI hook missing: {token}"
# Prevent installer/collector drift: each installed Forms button must have
# one independently measured anchor and matching sheet. Repeated macro
# names on different sheets are intentionally separate.
setup = (root / "tools/setup.ps1").read_text(encoding="utf-8-sig")
sheet_by_var = {"sheet": "操作画面", "details": "計算根拠",
                "advanced": "例外・分離課税", "batch": "一括計算一覧",
                "editor": "一括入力修正"}
installed = {(sheet_by_var[var], cell, macro) for var, cell, macro in
             re.findall(r"Add-WorkbookButton \$(\w+) '([A-Z]+\d+)' '[^']+' '(\w+)'", setup)}
sheet_by_index = dict(enumerate(sheet_by_var.values(), 1))
collected = set()
for line in ps.splitlines():
    match = re.search(r"Sheet = (\d+); Cell = '([A-Z]+\d+)'; Macro = '(\w+)'", line)
    if not match:
        continue
    idx, cell, macro = match.groups()
    sheet = sheet_by_index[int(idx)]
    evidence = re.search(r"EvidenceId = '(\w+)'", line)
    key = evidence.group(1) if evidence else macro
    assert COMMANDS[key] == cell and COMMAND_SHEETS[key] == sheet
    collected.add((sheet, cell, macro))
assert len(installed) == len(collected) == len(COMMANDS) == 18
assert installed == collected, "Installed and measured controls differ"
assert "$commands.Count -ne 18" in ps
assert "'btnRecalculateBatchEdits'" in ps
assert workflow.index("- name: Capture isolated desktop Excel window and observed DPI") < workflow.index("- name: Apex One operator confirmation gate")
assert "display_acceptance.json" in workflow
print("DISPLAY_EVIDENCE_CONTRACT_PASS (not real-display release acceptance)")
