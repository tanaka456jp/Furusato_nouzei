"""Source-free salary-only research. Never substitute a fictitious withholding amount.
Uses the existing independently reviewed salary and resident-levy oracle.
Not a production donation ceiling; no user documents or identifiers.
"""
from pathlib import Path
import sys
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, Alignment, PatternFill, Protection
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.workbook.properties import CalcProperties
from audit_salary_donation_limit import (
    independent_nta_fifth_table_salary_income, independent_salary_ceiling,
    verified_family_deductions,
)

def salary_case(year,gross,social,municipality,confirmed):
    if confirmed is not True or municipality not in ("standard","designated"):
        raise ValueError("CONDITIONS_UNCONFIRMED")
    if any(type(v) is not int for v in (year,gross,social)) or year not in (2025,2026) or not 0<=social<=gross<=8_500_000:
        raise ValueError("SALARY_SCOPE")
    income=independent_nta_fifth_table_salary_income(year,gross)
    d=verified_family_deductions(year=year,salary_income=income,social_insurance=social)
    # No family deductions, other income, credits, or withholding/refund calculation.
    if d["resident_income_levy_exempt"] or income<=d["national_deductions"] or income<=d["resident_deductions"]:
        raise ValueError("NON_TAXABLE_OR_UNVERIFIED")
    r=independent_salary_ceiling(year=year,salary_income=income,
        resident_deductions=d["resident_deductions"],personal_difference=d["personal_difference"],municipality=municipality)
    return dict(salary_income=income,national_deductions=d["national_deductions"],
        resident_deductions=d["resident_deductions"],resident_taxable=r["resident_taxable_income"],
        resident_levy=r["resident_income_levy"],ratio_ppm=int(r["special_ratio"]*1000000),
        research_candidate=r["thousand_yen_reference"],certified_limit=None)

def build(path):
    wb=Workbook(); s=wb.active; s.title="給与年収・研究"
    s.sheet_view.showGridLines=False
    s.column_dimensions["A"].width=39
    s.column_dimensions["B"].width=29
    s.column_dimensions["C"].width=29
    def bar(row,text):
        s.merge_cells(start_row=row,start_column=1,end_row=row,end_column=3)
        c=s.cell(row,1,text);c.font=Font(name="Yu Gothic",bold=True,size=14,color="FFFFFF")
        c.fill=PatternFill("solid",fgColor="163A56");c.alignment=Alignment(vertical="center",indent=1)
        s.row_dimensions[row].height=30
    def note(row,text):
        s.merge_cells(start_row=row,start_column=1,end_row=row,end_column=3)
        s.cell(row,1,text).alignment=Alignment(wrap_text=True,vertical="center")
        s.row_dimensions[row].height=45
    def inp(row,label,value=None,choices=None,maximum=8500000):
        s.cell(row,1,label);c=s.cell(row,2,value)
        c.fill=PatternFill("solid",fgColor="E2F2FF");c.protection=Protection(locked=False)
        c.alignment=Alignment(horizontal="right")
        dv=DataValidation(type="list",formula1='"'+','.join(choices)+'"') if choices else DataValidation(type="whole",operator="between",formula1=0,formula2=maximum)
        dv.allow_blank=True;dv.showErrorMessage=True;dv.errorStyle="stop"
        s.add_data_validation(dv);dv.add(c)
        if not choices:c.number_format='#,##0'
    bar(1,"② 給与年収から試算 | 研究専用 HOLD")
    note(2,"源泉徴収票・源泉徴収税額は不要。単一給与・社会保険料と基礎控除のみ・ワンストップ特例の限定研究。架空入力のみ。")
    inp(4,"所得年",2026,maximum=2026)
    inp(5,"年間給与収入（円）")
    inp(6,"年間社会保険料（円）")
    inp(7,"課税自治体","未選択",("未選択","標準市町村","標準指定都市"))
    inp(8,"研究条件確認","未確認",("未確認","照合済"))
    note(9,"扶養・配偶者・医療費・保険料控除・住宅・他所得・他寄附・特例なし。給与850万円以下。非居住・条例差・所得割非課税等は対象外。")
    bar(11,"入力判定と研究結果")
    s["A12"]="入力状態"
    s["B12"]='=IFERROR(IF(AND(ISNUMBER(B4),OR(B4=2025,B4=2026),COUNT(B5:B6)=2,B5>=0,B5<=8500000,B6>=0,B6<=B5,MOD(B5,1)=0,MOD(B6,1)=0,OR(B7="標準市町村",B7="標準指定都市"),B8="照合済"),IF(AND(B25>450000,B25>B26+B6,B25>430000+B6,B28>0,B30>0),"研究試算可能","非課税等・研究対象外"),"条件未確認・入力待ち"),"入力エラー")'
    s["A13"]="給与所得";s["A14"]="所得税の所得控除";s["A15"]="住民税の所得控除"
    s["A16"]="住民税の課税所得";s["A17"]="調整控除後所得割";s["A18"]="特例控除割合"
    s["A19"]="研究上の千円刻み候補";s["A20"]="正式限度額"
    for row,expr in ((13,"B25"),(14,"B26+B6"),(15,"430000+B6"),(16,"B28"),(17,"B30"),(18,"B31/1000000"),(19,"INT(MIN(2000+B30/5*1000000/B31,B25*3/10)/1000)*1000")):
        s[f"B{row}"]=f'=IF(B12="研究試算可能",{expr},"")'
        s[f"B{row}"].number_format='0.000%' if row==18 else '#,##0'
        s[f"B{row}"].fill=PatternFill("solid",fgColor="EAF3EA")
    s["B20"]="未提供（研究専用）"
    note(21,"研究候補は既存独立検算モデルの理論額であり、正式限度額・実際の自己負担2,000円を保証しません。")
    bar(24,"計算根拠（研究・出力判定前）")
    s["A25"]="給与所得"
    band="IF(B5<3600000,INT(B5/4000)*2800-80000,INT(B5/4000)*3200-440000)"
    upper=f'IF(B5<6600000,{band},INT(B5*9/10)-1100000)'
    s["B25"]=f'=IF(B4=2025,IF(B5<651000,0,IF(B5<1900000,B5-650000,{upper})),IF(B5<741000,0,IF(B5<2191000,B5-740000,IF(B5<2193000,1451000,IF(B5<2196000,1453000,IF(B5<2200000,1456000,{upper}))))))'
    s["A26"]="所得税基礎控除"
    s["B26"]='=IF(B4=2025,IF(B25<=1320000,950000,IF(B25<=3360000,880000,IF(B25<=4890000,680000,IF(B25<=6550000,630000,580000)))),IF(B25<=4890000,1040000,IF(B25<=6550000,670000,620000)))'
    s["A28"]="住民税課税所得";s["B28"]='=MAX(0,INT((B25-B6-430000)/1000)*1000)'
    s["A29"]="調整控除";s["B29"]='=MIN(B28/10,IF(B28<=2000000,MIN(50000,B28),50000)/20)'
    s["A30"]="市県民税所得割";s["B30"]='=INT((B28/10-B29)*IF(B7="標準市町村",3,4)/500)*100+INT((B28/10-B29)*IF(B7="標準市町村",2,1)/500)*100'
    s["A31"]="特例割合百万倍";s["B31"]='=IF(B28-50000-MAX(0,B26-480000)<0,900000,IF(B28-50000-MAX(0,B26-480000)<=1950000,848950,IF(B28-50000-MAX(0,B26-480000)<=3300000,797900,IF(B28-50000-MAX(0,B26-480000)<=6950000,695800,665170))))'
    for row in range(24,32):s.row_dimensions[row].hidden=True
    s.protection.sheet=True;s.print_area="A1:C21"
    wb.calculation=CalcProperties(calcMode="auto",fullCalcOnLoad=True)
    wb.save(path)

def self_test(path):
    import unittest
    class Check(unittest.TestCase):
        def test_verified_oracle(self):
            for y in (2025,2026):
                for g,s in ((2191000,220000),(3600000,460000),(6600000,900000),(8500000,1200000)):
                    for m in ("standard","designated"):
                        r=salary_case(y,g,s,m,True)
                        self.assertEqual(r["salary_income"],independent_nta_fifth_table_salary_income(y,g))
                        self.assertIsNone(r["certified_limit"])
                        self.assertGreater(r["resident_levy"],0)
        def test_gate(self):
            for args in ((2026,500000,0,"standard",True),(2026,9000000,0,"standard",True),(2026,5000000,0,"unknown",True),(2026,5000000,0,"standard",False),(2026,5000000,5000000,"standard",True),(2026,5000000,True,"standard",True)):
                with self.assertRaises(ValueError):salary_case(*args)
        def test_structure(self):
            b=load_workbook(path);s=b.active
            self.assertEqual(b.sheetnames,["給与年収・研究"])
            self.assertEqual(s["B20"].value,"未提供（研究専用）")
            self.assertEqual(len(s.data_validations.dataValidation),5)
            for row in range(13,20):
                self.assertTrue(s[f"B{row}"].value.startswith('=IF(B12="研究試算可能",'))
                self.assertTrue(s[f"B{row}"].protection.locked)
            self.assertIsNone(s["B5"].value);self.assertIsNone(s["B6"].value)
            self.assertFalse(b._external_links)
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Check))
    if not result.wasSuccessful():raise SystemExit(1)
    print("SOURCE_FREE_SALARY_RESEARCH_STRUCTURE_PASS; real Excel not tested")

if __name__=="__main__":
    path=Path(sys.argv[1])
    if path.exists():raise SystemExit("OUTPUT_EXISTS")
    build(path);self_test(path)
