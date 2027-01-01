"""Actual synthetic before/after OOXML comparison for each pinned editor builder."""
from pathlib import Path
import sys
import tempfile
import hashlib
import json
import xml.etree.ElementTree as ET
from zipfile import ZipFile
from collections import Counter
from openpyxl import load_workbook

root=Path(__file__).resolve().parent
sys.path.insert(0,str(root/"candidate/dedicated/tools"))
from test_batch_editor_viewport import build_editor,fill_synthetic,NS

def sha(path):
    data=path.read_bytes()
    return hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()

pins={
 "dedicated":("ac16ba44cd61eaf902ca171d0c498f670e31a23d","249d3c324be4bcdea9be1384c4a173f4b3cffef2","9a0d037ef07ec32a19e5f74155cc047e5e91bd18"),
 "formal":("358012518591bcda39b2fe8d0d6564ad3bd39940","9216764401abdb9f2487f2456a6bf16dca1e798b","954176427294d9fa63abd906dae02f04fd2dda9c"),
 "pr9":("358012518591bcda39b2fe8d0d6564ad3bd39940","9216764401abdb9f2487f2456a6bf16dca1e798b","9a7558be2a70034c950aac1d76a81225e9ed7c5d")
}
counts=Counter()
results={}
for branch,(before_sha,after_sha,vba_sha) in pins.items():
    base=root/"base"/branch
    cand=root/"candidate"/branch
    a=base/"tools/build_workbook.py"; b=cand/"tools/build_workbook.py"
    assert sha(a)==before_sha and sha(b)==after_sha
    setup=base/"tools/setup.ps1"; vba=base/"vba/TaxLawUpdater.bas"
    assert sha(setup)==sha(cand/"tools/setup.ps1")=="a6185afdfa4636e428796cdb5fcbd30ca47ce0ab"
    assert sha(vba)==vba_sha
    # Only view metadata and a single literal guidance label change in builder.
    before=a.read_text(); after=b.read_text()
    old='    editor.freeze_panes = "H6"'
    new='''    # Keep the selected person's name, original slip number/year and the
    # C4 "recalculate" control visible while scrolling to later deductions.
    # Target year/municipality and hidden provenance need not use fixed width.
    editor.freeze_panes = "D6"'''
    x=next(line for line in before.splitlines() if 'editor["A2"] =' in line)
    y=next(line for line in after.splitlines() if 'editor["A2"] =' in line)
    assert before.replace(old,new).replace(x,y)==after
    # No native script post-build overwrites the frozen pane.
    assert not any(t in vba.read_text(encoding="utf-8-sig",errors="strict") for t in ("FreezePanes","SplitColumn"))
    assert not any(t in setup.read_text(encoding="utf-8-sig",errors="strict") for t in ("FreezePanes","SplitColumn"))
    counts["base_exact"]+=1

    with tempfile.TemporaryDirectory(prefix="furu_viewport_comparison_") as tmp:
        paths=[Path(tmp)/"old.xlsx",Path(tmp)/"new.xlsx"]
        for src,output in zip((a,b),paths):
            wb=build_editor(src)
            fill_synthetic(wb.active)
            wb.save(output);wb.close()
        old=load_workbook(paths[0]);new=load_workbook(paths[1])
        try:
            left,right=old.active,new.active
            assert (left.freeze_panes,right.freeze_panes)==("H6","D6")
            assert (left.sheet_view.pane.xSplit,right.sheet_view.pane.xSplit)==(7,3)
            assert (left.sheet_view.pane.ySplit,right.sheet_view.pane.ySplit)==(5,5)
            for row in range(1,106):
                for col in range(1,36):
                    l=left.cell(row,col);r=right.cell(row,col)
                    if (row,col)!=(2,1):assert l.value==r.value,(branch,row,col)
                    else:assert l.value!=r.value
                    assert l._style==r._style,(branch,row,col)
                    assert l.hyperlink==r.hyperlink
                    counts["cells_compared"]+=1
                    if row>=6:counts["synthetic_inputs_retained"]+=1
            assert str(left.merged_cells)==str(right.merged_cells)
            assert left.auto_filter==right.auto_filter
            assert left.sheet_protection==right.sheet_protection if hasattr(left,"sheet_protection") else left.protection==right.protection
            assert left.page_setup==right.page_setup
            assert left.print_options==right.print_options
            assert left.data_validations==right.data_validations
            for name in left.column_dimensions:
                assert dict(left.column_dimensions[name])==dict(right.column_dimensions[name])
            for number in left.row_dimensions:
                assert dict(left.row_dimensions[number])==dict(right.row_dimensions[number])
            # Candidate differs only by pane metadata and A2 literal in
            # actual serialized worksheet XML.
            docs=[]
            for path in paths:
                with ZipFile(path) as z:
                    doc=ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
                pane=doc.find(f"{NS}sheetViews/{NS}sheetView/{NS}pane")
                assert pane is not None
                del pane.attrib["xSplit"];del pane.attrib["topLeftCell"]
                text=doc.find(f".//{NS}c[@r='A2']/{NS}is/{NS}t")
                assert text is not None;text.text="NORMALIZED_GUIDANCE"
                docs.append(ET.tostring(doc,encoding="utf-8"))
            assert docs[0]==docs[1],branch
            counts["xlsx_xml_equal_except_2_fields"]+=1
            # Model a typical Excel width from the same column widths and zoom.
            widths={c:left.column_dimensions[c].width for c in "ABCDE"}
            nominal=lambda width:int(width*7+5)
            old_width=sum(nominal(widths[c]) for c in "ABCDE")
            new_width=sum(nominal(widths[c]) for c in "ABC")
            assert old_width-new_width==234
            viewport=[]
            for screen,scale,zoom in ((1366,1.0,.8),(1366,1.25,.8),(1366,1.5,.8),(1920,1.5,.8)):
                a_px=old_width*scale*zoom;b_px=new_width*scale*zoom
                assert a_px>b_px
                viewport.append(dict(screen_width=screen,dpi_model=scale,zoom=zoom,
                    old_fixed_px=round(a_px,1),new_fixed_px=round(b_px,1),
                    nominal_scroll_gain_px=round(a_px-b_px,1)))
                counts["width_model_controls"]+=1
            results[branch]=dict(cells=3675,synthetic_inputs=3500,nominal_fixed_width_96dpi=[old_width,new_width],
                view_models=viewport,source_sha=after_sha,vba_sha=vba_sha)
        finally:
            old.close();new.close()

print(json.dumps(dict(counts),sort_keys=True))
print(json.dumps(results,ensure_ascii=False,indent=2))
print("PASS (actual synthetic XLSX; Excel/VBA/DPI NOT_RUN)")
