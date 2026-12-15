"""Standalone Excel input prototype; NEVER imported by production builder.
No source documents, macros, tax amount or donation ceiling.
"""
from pathlib import Path
import sys
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, Alignment, PatternFill, Protection
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.workbook.properties import CalcProperties

def build(path):
    wb=Workbook()
    s=wb.active
    s.title="課税所得入力・研究"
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
    note(2,"製品版とは独立した入力画面の試作です。税額・寄附限度額は算出しません。架空データだけで確認してください。",36)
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
    banner(20,"3 | 入力状態")
    s["A21"]="入力チェック"
    s.merge_cells("B21:D21")
    # Even pasted values must satisfy the validation predicate.
    s["B21"]='=IFERROR(IF(OR(B4<>2026,B17<>"照合済"),"年分・標準条件を確認",IF(AND(B5="同額",COUNTA(C9:C10)>0),"住民税別額欄の旧値を確認",IF(OR(AND(B5<>"同額",B5<>"別額"),COUNT(B9:B10,D9:D10,B14:B15)<>6),"必須金額・同額設定を確認",IF(OR(MIN(B9:B10,D9:D10)<=0,MAX(B9:B10,D9:D10)>200000000,SUMPRODUCT(--(MOD(B9:B10,1000)<>0))+SUMPRODUCT(--(MOD(D9:D10,1000)<>0))>0,B14<=25000000,B14>200000000,MOD(B14,1)<>0,B14<MAX(SUM(B9:B10),SUM(D9:D10)),B15<0,MOD(B15,1)<>0,B15>=D9,AND(B16<>"",OR(NOT(ISNUMBER(B16)),B16<0,B16>999,MOD(B16,1)<>0))),"研究条件外・入力を確認","入力条件確認済み（研究・計算未接続）")))),"入力エラーを確認")'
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
    s.freeze_panes="B9"
    s.protection.sheet=True
    s.print_area="A1:D23"
    wb.calculation=CalcProperties(calcMode="auto",fullCalcOnLoad=True)
    wb.save(path)

def verify(path):
    wb=load_workbook(path)
    s=wb.active
    assert wb.sheetnames==["課税所得入力・研究"]
    assert s["B23"].value=="未提供（研究専用）"
    assert s["B21"].value.startswith("=IFERROR(")
    assert '$B$5="同額"' in s["D9"].value
    assert 'COUNTA(C9:C10)>0' in s["B21"].value
    assert not s["B9"].protection.locked and s["D9"].protection.locked
    assert s["B9"].value is None and s["B14"].value is None
    assert s.protection.sheet and len(s.data_validations.dataValidation)==10
    assert not wb._external_links
    print("DIRECT_TAXABLE_EXCEL_INPUT_PROTOTYPE_STRUCTURE_PASS; not Excel recalculation")

if __name__=="__main__":
    path=Path(sys.argv[1])
    assert not path.exists()
    build(path);verify(path)
