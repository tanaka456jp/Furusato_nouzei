"""Prepare synthetic macro-free Excel trial fixtures. No production files."""
import hashlib,json,os,sys
from pathlib import Path
from research_direct_input_screen import build,verify
from research_salary_source_free import build as build_salary,salary_case,return_trial,housing_auto_cap_trial,housing_allocation_study,housing_filing_comparison,housing_maximum_research
from research_insurance_deductions import PREMIUM_KEYS
from research_direct_taxable import DirectCase,research_cross_bucket_trial,research_cross_bucket_grid,research_grid

def main():
    root=Path(sys.argv[1])
    root.mkdir(parents=True,exist_ok=False)
    book=root/"research.xlsx"
    build(book)
    verify(book)
    cases=[]
    for n,l,r,rl,total,pd,same in [
        (100000,50000000,100000,50000000,52000000,0,True),
        (3400000,47000000,3400000,47000000,52000000,0,True),
        (5100000,51000000,5000000,51000000,57000000,20000,False),
        (42000000,90000000,41000000,90000000,140000000,30000,False),
        (18000000,30000000,18000000,30000000,50000000,0,True),
    ]:
        c=DirectCase(2026,n,l,r,rl,total,pd,True,same)
        for muni in ("standard","designated"):
            full=research_cross_bucket_grid(c,muni,0,0)
            ordinary=research_grid(c,muni)
            def grid_expected(g,scope):
                return {"B52":scope,"B53":g["grid_upper"],"B54":g["checked_count"],
                    "B55":g["last_passing_grid_point"],"B57":None if g["boundary_passes"] else g["last_passing_grid_point"]}
            upper=total*3//10//1000*1000
            # Keep distinct trials even when the donation-income bound
            # is reached before the ordinary-to-land crossover.
            for d in (2000,min(n+1000,upper-1000),min(n+3000,upper)):
                result=research_cross_bucket_trial(c,d,muni,0,0)
                cells={"B4":2026,"B5":"同額" if same else "別額","B9":n,"B10":l,
                    "C9":None if same else r,"C10":None if same else rl,
                    "B14":total,"B15":pd,"B16":0,"B17":"照合済","B19":0,
                    "B26":"標準市町村" if muni=="standard" else "標準指定都市","B27":d}
                expected=dict(B29=result["national_saving"],B30=result["local_saving"],B31=result["cost"],
                              B48=result["ordinary_applied"],B49=result["land_applied"])
                cases.append(dict(cells=cells,expected=expected,grid=grid_expected(full,"総合＋一般長期"),
                                  ordinaryGrid=grid_expected(ordinary,"総合課税内のみ")))
    assert len(cases)==30
    manifest={"schema":"direct-taxable-excel-research/v1","sourceSha":os.environ["GITHUB_SHA"],
        "runId":os.environ["GITHUB_RUN_ID"],"runAttempt":os.environ.get("GITHUB_RUN_ATTEMPT"),"bookSha256":hashlib.sha256(book.read_bytes()).hexdigest(),
        "syntheticOnly":True,"release":"HOLD","cases":cases}
    (root/"expected.json").write_text(json.dumps(manifest,ensure_ascii=False),encoding="utf-8")
    salary=root/"salary.xlsx"
    build_salary(salary)
    salary_cases=[]
    for y in (2025,2026):
        for m in ("standard","designated"):
            for g,si,f in ((2193000,180000,{}),(4388000,510000,{}),(8100000,930000,dict(spouse="ordinary",general=1,special=1)),(8100000,930000,dict(spouse="elderly",elderly=1,cohabiting_elderly=1)),(5800000,630000,dict(under16=2))):
                r=salary_case(y,g,si,m,True,**f)
                cells=dict(B4=y,B5=g,B6=si,B7="標準市町村" if m=="standard" else "標準指定都市",B8="照合済",
                    D4={"none":"なし","ordinary":"一般","elderly":"老人"}[f.get("spouse","none")])
                for i,key in enumerate(("general","special","elderly","cohabiting_elderly","under16"),5):cells[f"D{i}"]=f.get(key,0)
                expected=dict(B13=r["salary_income"],B14=r["national_deductions"],B15=r["resident_deductions"],
                    B16=r["resident_taxable"],B17=r["resident_levy"],B18=r["ratio_ppm"]/1000000,B19=r["research_candidate"])
                for row in range(13,20):cells[f"D{row}"]=0
                cells["D20"]="対象外"
                salary_cases.append(dict(cells=cells,expected=expected))
            threshold=580000 if y==2025 else 620000
            for spouse_income,relative_income in ((threshold+1,850000),(950001,850001),(1000001,950001),(1330000,1230000)):
                r=salary_case(y,8152000,915000,m,True,spouse_special_income=spouse_income,relative_special_income=relative_income)
                cells=dict(B4=y,B5=8152000,B6=915000,B7="標準市町村" if m=="standard" else "標準指定都市",B8="照合済",D4="なし",D5=0,D6=0,D7=0,D8=0,D9=0,D20="対象外",D22=spouse_income,D23=relative_income)
                for row in range(13,20):cells[f"D{row}"]=0
                expected=dict(B13=r["salary_income"],B14=r["national_deductions"],B15=r["resident_deductions"],B16=r["resident_taxable"],B17=r["resident_levy"],B18=r["ratio_ppm"]/1000000,B19=r["research_candidate"])
                salary_cases.append(dict(cells=cells,expected=expected))
            for index,enhanced in enumerate((False,True) if y==2026 else (False,False)):
                paid={k:0 for k in PREMIUM_KEYS}
                paid.update(new_life=73123,old_life=37891,care=23579,new_pension=48901,old_pension=71234,earthquake=12345,old_long=9876)
                if index==1 and y==2025:paid.update(old_life=84013,old_pension=50987,earthquake=77777)
                r=salary_case(y,7128000,831000,m,True,premiums=paid,under23_eligible=enhanced,under16=1 if enhanced else 0)
                cells=dict(B4=y,B5=7128000,B6=831000,B7="標準市町村" if m=="standard" else "標準指定都市",B8="照合済",D4="なし",D5=0,D6=0,D7=0,D8=0,D9=1 if enhanced else 0,D20="対象" if enhanced else "対象外")
                for row,key in enumerate(PREMIUM_KEYS,13):cells[f"D{row}"]=paid[key]
                expected=dict(B13=r["salary_income"],B14=r["national_deductions"],B15=r["resident_deductions"],B16=r["resident_taxable"],B17=r["resident_levy"],B18=r["ratio_ppm"]/1000000,B19=r["research_candidate"])
                salary_cases.append(dict(cells=cells,expected=expected))
    for y in (2025,2026):
        for m in ("standard","designated"):
            for disability in ("ordinary","special"):
                r=salary_case(y,7856000,876000,m,True,contributions=144000,self_disability=disability)
                cells=dict(B4=y,B5=7856000,B6=876000,B7="標準市町村" if m=="standard" else "標準指定都市",B8="照合済",D4="なし",D5=0,D6=0,D7=0,D8=0,D9=0,D20="対象外",B51="一般" if disability=="ordinary" else "特別",B52=144000)
                for row in range(13,20):cells[f"D{row}"]=0
                expected=dict(B13=r["salary_income"],B14=r["national_deductions"],B15=r["resident_deductions"],B16=r["resident_taxable"],B17=r["resident_levy"],B18=r["ratio_ppm"]/1000000,B19=r["research_candidate"])
                salary_cases.append(dict(cells=cells,expected=expected))
    for case in salary_cases:
        for key,value in dict(B51="なし",B52=0,B53=0,B54="ワンストップ").items():case["cells"].setdefault(key,value)
        case["cells"].setdefault("D22",0)
        case["cells"].setdefault("D23",0)
    assert len(salary_cases)==52
    return_cases=[]
    for y in (2025,2026):
        for m in ("standard","designated"):
            for d in (2000,103000,203000):
                r=return_trial(y,7348000,862000,m,True,d,net_medical=183457)
                return_cases.append(dict(year=y,municipality=m,donation=d,expected=dict(B56=r["medical_deduction"],B65=r["national_saving"],B66=r["local_saving"],B67=r["cost"])))
    assert len(return_cases)==12

    housing_cases=[]
    for y in (2025,2026):
        for m in ("standard","designated"):
            for gross,social,credit,move,acq,d,med in (
                (7348000,862000,10000,2024,"ordinary",103000,0),
                (7348000,862000,280000,2024,"ordinary",203000,183457),
                (5000000,750000,600000,2024,"ordinary",103000,0),
                (3000000,400000,200000,2021,"specified",12000,0),
                (5000000,750000,300000,2022,"reviewed_2022_transition",2000,0),
                (5000000,750000,300000,y,"ordinary",103000,0)):
                r=housing_auto_cap_trial(y,gross,social,m,True,d,housing_possible=credit,
                    move_year=move,acquisition=acq,eligibility_reviewed=True,net_medical=med)
                h=housing_allocation_study(y,gross,social,m,True,d,housing_possible=credit,
                    resident_cap_before=r["resident_cap_before"],resident_cap_after=r["resident_cap_after"],
                    caps_reviewed=True,net_medical=med)
                cells=dict(B4=y,B5=gross,B6=social,B7="標準市町村" if m=="standard" else "標準指定都市",
                           B53=med,B63=d)
                inputs=dict(B4=credit,B5=move,B6={"ordinary":"通常","specified":"特定取得等","reviewed_2022_transition":"令和4年経過措置"}[acq],B7="照合済")
                expected=dict(B23=r["national_saving"],B24=r["local_saving"],B25=float(r["additional_unused_housing"]),
                              B26=d,B27=r["research_cost"],B14=r["resident_cap_before"],C14=r["resident_cap_after"])
                for col,stage in (("B","before"),("C","after")):
                    a=h[stage];parts=r["resident_parts_"+stage]
                    expected.update({col+"13":a["principal"],col+"15":a["national_used"],
                        col+"16":a["national_after_credit"],col+"17":a["resident_transfer"],
                        col+"18":float(sum(p["housing_used"] for p in parts)),
                        col+"19":r["local_"+stage],col+"20":float(r["unused_housing_"+stage])})
                maximum=housing_maximum_research(y,gross,social,m,True,housing_possible=credit,move_year=move,
                    acquisition=acq,eligibility_reviewed=True,net_medical=med)
                expected.update(B54=maximum["search_upper"],B55=maximum["research_maximum"],B56=maximum["research_cost"],B57=maximum["next_grid_cost"])
                from research_salary_source_free import _salary_components
                comp=_salary_components(y,gross,social,m,True,filing="return",net_medical=med)
                web=dict(income=comp["salary_income"],nationalDeductions=comp["national_deductions"],
                    residentTaxable=comp["resident_taxable"],personalDifference=comp["personal_difference"],
                    ratioPpm=comp["ratio_ppm"],municipality=m,confirmed=True,relativeSpecialIncome=0)
                web_housing=dict(year=y,basic=r["national_basic_deduction"],moveYear=move,acquisition=acq,possible=credit,reviewed=True)
                housing_cases.append(dict(cells=cells,housing=inputs,expected=expected,web=web,webHousing=web_housing))
    assert len(housing_cases)==24
    comparison_cases=[]
    for case in housing_cases:
        c=case["cells"];h=case["housing"]
        for count in (5,6):
            q=housing_filing_comparison(c["B4"],c["B5"],c["B6"],"standard" if c["B7"]=="標準市町村" else "designated",True,c["B63"],
                housing_possible=h["B4"],move_year=h["B5"],acquisition={"通常":"ordinary","特定取得等":"specified","令和4年経過措置":"reviewed_2022_transition"}[h["B6"]],
                eligibility_reviewed=True,recipient_count=count,filing_required=False,other_return_planned=False,one_stop_application_confirmed=True,net_medical=c["B53"])
            expected=None if q["comparison"] is None else dict(B43=q["return_research_cost"],B44=q["one_stop_research_cost"],B45=q["difference"],B46={"ONE_STOP_LOWER":"ワンストップが低額","RETURN_LOWER":"確定申告が低額","EQUAL":"同額"}[q["comparison"]])
            comparison_cases.append(dict(cells=c,housing=dict(h,B38=count,B39="なし",B40="なし",B41="照合済"),expected=expected))
    assert len(comparison_cases)==48
    sm=dict(schema="source-free-salary-research/v1",sourceSha=os.environ["GITHUB_SHA"],runId=os.environ["GITHUB_RUN_ID"],runAttempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
        bookSha256=hashlib.sha256(salary.read_bytes()).hexdigest(),syntheticOnly=True,release="HOLD",cases=salary_cases,returnCases=return_cases,housingCases=housing_cases,comparisonCases=comparison_cases)
    (root/"salary-expected.json").write_text(json.dumps(sm,ensure_ascii=False),encoding="utf-8")
if __name__=="__main__":main()
