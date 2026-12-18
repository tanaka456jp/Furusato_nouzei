"""Excel input prototype; available to the explicitly isolated integration REVIEW only.
No source documents, macros or certified donation ceiling. Research trials and grid only.
"""
from pathlib import Path
import sys
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, Alignment, PatternFill, Protection
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.workbook.properties import CalcProperties

def add_sheets(wb):
    """Append unchanged research formulas to a caller-owned review workbook."""
    if any(name in wb.sheetnames for name in ("課税所得入力・研究", "研究探索明細")):
        raise ValueError("RESEARCH_SHEET_COLLISION")
    s=wb.create_sheet("課税所得入力・研究")
    s.sheet_view.showGridLines=False
    s.sheet_view.zoomScale=85
    for col,width in {"A":32,"B":22,"C":22,"D":22}.items():
        s.column_dimensions[col].width=width
    def banner(row,text):
        s.merge_cells(start_row=row,start_column=1,end_row=row,end_column=4)
        c=s.cell(row,1,text)
        c.fill=PatternFill("solid",fgColor="163A56")
        c.font=Font(name="Yu Gothic",size=12,bold=True,color="FFFFFF")
        c.alignment=Alignment(vertical="center",indent=1)
        s.row_dimensions[row].height=30
    def note(row,text,height=30):
        s.merge_cells(start_row=row,start_column=1,end_row=row,end_column=4)
        c=s.cell(row,1,text)
        c.alignment=Alignment(wrap_text=True,vertical="center",indent=1)
        s.row_dimensions[row].height=height
    def input_cell(addr,value=None,choices=None,maximum=200000000):
        c=s[addr];c.value=value
        c.fill=PatternFill("solid",fgColor="E2F2FF")
        c.protection=Protection(locked=False)
        c.alignment=Alignment(horizontal="right",vertical="center",indent=1)
        if choices:
            dv=DataValidation(type="list",formula1='"'+",".join(choices)+'"')
        else:
            dv=DataValidation(type="whole",operator="between",formula1=0,formula2=maximum)
            c.number_format='#,##0'
        dv.allow_blank=True;dv.showErrorMessage=True;dv.errorStyle="stop"
        dv.errorTitle="入力を確認";dv.error="選択肢または指定範囲の整数を入力してください。"
        s.add_data_validation(dv);dv.add(c)
    banner(1,"ふるさと納税 | 課税所得直接入力（研究専用・HOLD）")
    note(2,"製品版とは独立した研究画面。任意寄附額・千円刻みの候補探索のみ。正式限度額は未提供。架空データのみ。",36)
    s["A4"]="対象年";input_cell("B4",2026,maximum=2026)
    s["A5"]="所得税・住民税を同額にする";input_cell("B5","未選択",("未選択","同額","別額"))
    banner(7,"1 | 寄附金控除前の課税所得（千円単位）")
    for col,label in zip("ABCD",("所得区分","所得税","住民税（別額入力）","住民税（計算用）")):
        s[f"{col}8"]=label
    for row,label in ((9,"総合課税"),(10,"土地建物・一般長期")):
        s[f"A{row}"]=label
        input_cell(f"B{row}");input_cell(f"C{row}")
        s[f"D{row}"]=f'=IF(B5="同額",IF(ISNUMBER(B{row}),B{row},""),IF(B5="別額",IF(ISNUMBER(C{row}),C{row},""),""))'.replace('B5="','$B$5="')
        s[f"D{row}"].number_format='#,##0'
        s[f"D{row}"].fill=PatternFill("solid",fgColor="EAF3EA")
    note(11,"同額を選ぶ場合、住民税の別額入力欄は空欄にしてください。別額から同額へ変更しても旧値は自動削除しません。",32)
    banner(13,"2 | 控除・所得上限の判定条件")
    for row,label in ((14,"控除前の総所得金額等"),(15,"法定人的控除差"),(16,"所得税・総合課税の端数（任意）")):
        s[f"A{row}"]=label
        input_cell(f"B{row}",maximum=999 if row==16 else 200000000)
    s["A17"]="標準条件の確認";input_cell("B17","未確認",("未確認","照合済"))
    note(18,"2026年、一般長期譲渡＋総合課税、所得合計2,500万円超～2億円、標準税率、特殊控除・他所得・他寄附なしの研究範囲。",36)
    s["A19"]="所得税・長期譲渡の端数（配分時必須）"
    input_cell("B19",maximum=999)
    s["A19"].alignment=Alignment(wrap_text=True,vertical="center")
    s.row_dimensions[19].height=34
    banner(20,"3 | 入力状態")
    s["A21"]="入力チェック"
    s.merge_cells("B21:D21")
    # Even pasted values must satisfy the validation predicate.
    s["B21"]='=IFERROR(IF(OR(B4<>2026,B17<>"照合済"),"年分・標準条件を確認",IF(AND(B5="同額",COUNTA(C9:C10)>0),"住民税別額欄の旧値を確認",IF(OR(AND(B5<>"同額",B5<>"別額"),COUNT(B9:B10,D9:D10,B14:B15)<>6),"必須金額・同額設定を確認",IF(OR(MIN(B9:B10,D9:D10)<=0,MAX(B9:B10,D9:D10)>200000000,SUMPRODUCT(--(MOD(B9:B10,1000)<>0))+SUMPRODUCT(--(MOD(D9:D10,1000)<>0))>0,B14<=25000000,B14>200000000,MOD(B14,1)<>0,B14<MAX(SUM(B9:B10),SUM(D9:D10)),B15<0,MOD(B15,1)<>0,B15>=D9,AND(B16<>"",OR(NOT(ISNUMBER(B16)),B16<0,B16>999,MOD(B16,1)<>0))),"研究条件外・入力を確認","入力条件確認済み（研究範囲のみ）")))),"入力エラーを確認")'
    s["B21"].alignment=Alignment(wrap_text=True,vertical="center")
    s["B21"].fill=PatternFill("solid",fgColor="FFF0C2")
    s["A23"]="寄附限度額"
    s.merge_cells("B23:D23")
    s["B23"]="未提供（研究専用）"
    s["B23"].font=Font(name="Yu Gothic",size=16,bold=True,color="9C4100")
    s["B23"].alignment=Alignment(vertical="center",horizontal="center")
    for row in (4,5,8,9,10,14,15,16,17,21,23):
        s.row_dimensions[row].height=30
        s[f"A{row}"].alignment=Alignment(wrap_text=True,vertical="center")
    # Single trial, same restricted integer-grid model as Web/Python.
    # No grid maximum is exposed in this workbook. All outputs depend
    # on the live input gate; no stale values or external references.
    banner(25,"4 | 任意寄附額の研究試算（千円刻み）")
    s["A26"]="課税自治体";input_cell("B26","未選択",("未選択","標準市町村","標準指定都市"))
    s["A27"]="寄附額（円）";input_cell("B27",maximum=60000000)
    s["A28"]="研究試算の状態"
    s.merge_cells("B28:D28")
    s["B28"]='=IFERROR(IF(AND(B21="入力条件確認済み（研究範囲のみ）",OR(B26="標準市町村",B26="標準指定都市"),ISNUMBER(B27),B27>=2000,MOD(B27,1000)=0,B27*10<=B14*3,B27-2000<=B9+B10,OR(B27-2000<=B9,AND(ISNUMBER(B16),B16=0,ISNUMBER(B19),B19=0))),"研究試算可能","研究条件外・未入力"),"入力エラー")'
    s["B28"].alignment=Alignment(wrap_text=True)
    gate='$B$28="研究試算可能"'
    def guarded(expr):
        return f'=IF({gate},{expr},"")'
    def bracket_rate(amount):
        result="45"
        for cap,rate in reversed(((1950000,5),(3300000,10),(6950000,20),(9000000,23),(18000000,33),(40000000,40))):
            result=f"IF({amount}<={cap},{rate},{result})"
        return result
    def principal(amount,land="B10"):
        result=f"{amount}*45/100-4796000"
        for cap,rate,offset in reversed(((1950000,5,0),(3300000,10,97500),(6950000,20,427500),(9000000,23,636000),(18000000,33,1536000),(40000000,40,2796000))):
            result=f"IF({amount}<={cap},{amount}*{rate}/100-{offset},{result})"
        return result+f"+{land}*15/100"
    # Explicit intermediate audit cells, protected and visible on a
    # separate section, so reviewers can trace every rounding step.
    banner(35,"研究計算根拠（税額控除・端数条件限定）")
    rows={
       36:("控除対象寄附額","B27-2000"),
       37:("所得税本税・寄附前",principal("B9")),
       38:("所得税本税・寄附後",principal("(B9-B48)","(B10-B49)")),
       39:("住民税所得割・合算","D9/10+D10/20"),
       40:("特例控除割合・10万倍","90000-1021*"+bracket_rate("(D9-B15)")),
       41:("市民税の配分・5分率",'IF(B26="標準市町村",3,4)'),
       42:("市民税所得割・丸め前","B39*B41/5"),
       43:("県民税所得割・丸め前","B39*(5-B41)/5"),
       44:("市民税控除・50万倍","B36*10000*B41+MIN(B36*B40*B41,B42*100000)"),
       45:("県民税控除・50万倍","B36*10000*(5-B41)+MIN(B36*B40*(5-B41),B43*100000)"),
       46:("市民税軽減額","(INT(B42/100)-INT(MAX(0,B42*500000-B44)/50000000))*100"),
       47:("県民税軽減額","(INT(B43/100)-INT(MAX(0,B43*500000-B45)/50000000))*100"),
       48:("総合課税への寄附金控除","MIN(B36,B9)"),
       49:("一般長期譲渡への寄附金控除","B36-B48"),
    }
    for row,(label,expr) in rows.items():
        s[f"A{row}"]=label
        s[f"B{row}"]=guarded(expr)
        s[f"B{row}"].number_format='#,##0'
    for row,label,expr in (
        (29,"所得税・復興税込軽減額","B37+INT(B37*21/1000)-B38-INT(B38*21/1000)"),
        (30,"住民税軽減額","B46+B47"),
        (31,"研究上の自己負担額","B27-B29-B30"),
        (32,"研究判定",'IF(B31<=2000,"2,000円以内（研究）","2,000円超（研究）")')):
        s[f"A{row}"]=label
        s[f"B{row}"]=guarded(expr)
        s[f"B{row}"].fill=PatternFill("solid",fgColor="EAF3EA")
        if row<32:s[f"B{row}"].number_format='#,##0'
        s.row_dimensions[row].height=28
    note(33,"千円刻み。長期譲渡への控除配分は国税の両区分の千円未満残余が明示的に0の場合のみ。正式限度額は未提供。",36)
    # B52:B57 is an independent research scan, not the trial gate.
    # Classic scalar formulas use a bounded hidden audit sheet.
    banner(51,"5 | 千円刻みの研究探索（正式限度額ではない）")
    for row,label in ((52,"探索範囲"),(53,"探索終端（円）"),(54,"候補数"),(55,"最終合格候補（研究）"),(56,"研究探索状態"),(57,"探索結果の表示")):
        s[f"A{row}"]=label
        s[f"A{row}"].alignment=Alignment(wrap_text=True,vertical="center")
        s[f"B{row}"].alignment=Alignment(wrap_text=True,vertical="center")
        s[f"B{row}"].fill=PatternFill("solid",fgColor="EAF3EA")
        s.row_dimensions[row].height=32
    s["B52"]='=IFERROR(IF(AND(B21="入力条件確認済み（研究範囲のみ）",OR(B26="標準市町村",B26="標準指定都市")),IF(AND(ISNUMBER(B16),B16=0,ISNUMBER(B19),B19=0),"総合＋一般長期","総合課税内のみ"),""),"")'
    s["B53"]='=IF(B52="","",INT(MIN(B9+IF(B52="総合＋一般長期",B10,0)+2000,INT(B14*3/10))/1000)*1000)'
    s["B54"]='=IF(ISNUMBER(B53),(B53-2000)/1000+1,"")'
    # Classic scalar formulas avoid dynamic-array OOXML compatibility.
    # A protected audit sheet contains every one of the 60,000 possible
    # grid points; inactive rows return blank. No macros or external links.
    grid=wb.create_sheet("研究探索明細")
    grid.append(("寄附額","自己負担額","合格候補"))
    grid.freeze_panes="A2"
    grid.sheet_state="hidden"
    grid.protection.sheet=True
    src="'課税所得入力・研究'!"
    n=src+"$B$9"; l=src+"$B$10"
    # These shared inputs are independent of the optional trial donation.
    s["D52"]='=IF(B52="","",'+principal("B9")+')'
    s["D53"]='=IF(B52="","",D52+INT(D52*21/1000))'
    s["D54"]='=IF(B52="","",90000-1021*'+bracket_rate("(D9-B15)") + ')'
    s["D55"]='=IF(B52="","",IF(B26="標準市町村",3,4))'
    s["D56"]='=IF(B52="","",(D9/10+D10/20)*D55/5)'
    s["D57"]='=IF(B52="","",(D9/10+D10/20)*(5-D55)/5)'
    for row,label in ((52,"本税"),(53,"復興税込"),(54,"特例割合10万倍"),(55,"市配分"),(56,"市所得割"),(57,"県所得割")):
        s[f"C{row}"]=label
    for row in range(2,60002):
        d=f"A{row}"; x=f"({d}-2000)"
        ord_after=f"MAX(0,{n}-{x})"
        land_after=f"({l}-MAX(0,{x}-{n}))"
        after=principal(ord_after,land_after)
        national=f"({src}$D$53-({after})-INT(({after})*21/1000))"
        local=[]
        for gross,share in ((src+"$D$56",src+"$D$55"),(src+"$D$57",f"(5-{src}$D$55)")):
            credit=f"({x}*10000*{share}+MIN({x}*{src}$D$54*{share},{gross}*100000))"
            local.append(f"(INT({gross}/100)-INT(MAX(0,{gross}*500000-{credit})/50000000))*100")
        grid.cell(row,1,f'=IF(AND(ISNUMBER({src}$B$54),{src}$B$54>={row-1},{src}$B$54<=60000),{row*1000},"")')
        grid.cell(row,2,f'=IF(ISNUMBER({d}),{d}-{national}-({" + ".join(local)}),"")')
        grid.cell(row,3,f'=IF(ISNUMBER(B{row}),IF(B{row}<=2000,{d},0),"")')
    s["B55"]='=IFERROR(IF(AND(ISNUMBER(B54),B54>=1,B54<=60000),MAX(\'研究探索明細\'!C2:C60001),""),"探索未対応・HOLD")'
    s["B56"]='=IF(B52="","入力待ち",IF(NOT(ISNUMBER(B55)),"探索未対応・HOLD",IF(B55=B53,"探索終端でも合格・HOLD","研究候補のみ・HOLD")))'
    s["B57"]='=IF(AND(ISNUMBER(B55),ISNUMBER(B53),B55<B53,B55>=2000),B55,"")'
    for row in (53,54,55,57):s[f"B{row}"].number_format='#,##0'
    note(58,"探索終端でも合格した場合は最大額未確定。研究候補は安全な寄附額を保証しません。",40)
    s.freeze_panes="B9"
    s.protection.sheet=True
    s.print_area="A1:D33"
    return s, grid

def build(path):
    wb=Workbook()
    wb.remove(wb.active)
    add_sheets(wb)
    wb.calculation=CalcProperties(calcMode="auto",fullCalcOnLoad=True)
    wb.save(path)

def verify(path):
    wb=load_workbook(path)
    s=wb.active
    assert wb.sheetnames==["課税所得入力・研究","研究探索明細"]
    assert s["B23"].value=="未提供（研究専用）"
    assert s["B21"].value.startswith("=IFERROR(")
    assert '$B$5="同額"' in s["D9"].value
    assert 'COUNTA(C9:C10)>0' in s["B21"].value
    assert not s["B9"].protection.locked and s["D9"].protection.locked
    assert s["B9"].value is None and s["B14"].value is None
    assert s.protection.sheet and len(s.data_validations.dataValidation)==13
    for addr in ("B29","B30","B31","B32","B36","B47","B48","B49"):
        assert s[addr].value.startswith('=IF($B$28="研究試算可能",')
        assert s[addr].protection.locked
    assert not s["B27"].protection.locked
    assert "B27-2000<=B9+B10" in s["B28"].value
    assert "AND(ISNUMBER(B16),B16=0,ISNUMBER(B19),B19=0)" in s["B28"].value
    assert "B10-B49" in s["B38"].value
    assert not s["B19"].protection.locked
    grid=wb["研究探索明細"]
    assert grid.sheet_state=="hidden" and grid.protection.sheet
    assert grid.max_row==60001 and grid.max_column==3
    assert "MAX('研究探索明細'!C2:C60001)" in s["B55"].value
    assert "60000000" in grid["A60000"].value
    assert "60001000" in grid["A60001"].value
    assert "_xlfn" not in s["B55"].value
    assert "B54<=60000" in s["B55"].value
    assert "B55<B53" in s["B57"].value
    assert "ISNUMBER(B16)" in s["B52"].value and "ISNUMBER(B19)" in s["B52"].value
    assert all(s[f"B{row}"].protection.locked for row in range(52,58))
    assert not wb._external_links
    print("DIRECT_TAXABLE_EXCEL_INPUT_PROTOTYPE_STRUCTURE_PASS; not Excel recalculation")

if __name__=="__main__":
    path=Path(sys.argv[1])
    assert not path.exists()
    build(path);verify(path)
