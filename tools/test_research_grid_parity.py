"""Cross-language synthetic parity for the restricted grid, not a release gate."""
import json,subprocess
from pathlib import Path
from research_direct_taxable import DirectCase,research_grid,combined_rounding_interval,research_cross_bucket_trial,research_cross_bucket_grid

def main():
    cases=[]
    for n,l,r,rl,total,pd in [(3400000,47000000,3400000,47000000,52000000,0),
            (5100000,51000000,5000000,51000000,57000000,20000),
            (1000,50000000,1000,50000000,51000000,0),
            (42000000,90000000,41000000,90000000,140000000,30000),
            (18000000,30000000,18000000,30000000,50000000,0)]:
        c=DirectCase(2026,n,l,r,rl,total,pd,True)
        v=dict(year=2026,mode="different",nationalOrdinary=n,nationalLong=l,
            residentOrdinary=r,residentLong=rl,totalIncome=total,personalDifference=pd,remainder=None,confirmed=True)
        for municipality in ("standard","designated"):
            grid=research_grid(c,municipality)
            trials=[]
            for donation in sorted({2000,grid["grid_upper"],grid["last_passing_grid_point"],min(grid["grid_upper"],203000),min(grid["grid_upper"],1002000)}):
                r=combined_rounding_interval(c,donation,municipality)
                assert r["cost_min"]==r["cost_max"]
                trials.append(dict(donation=donation,expected=dict(status="RESEARCH_ONLY_RELEASE_HOLD",
                    national_saving=r["national_saving_min"],local_saving=r["local_saving"],cost=r["cost_max"],certified_limit=None)))
            cross=[]
            for donation in (n+1000,n+2000,n+3000,n+102000):
                if donation*10<=total*3 and donation-2000<=n+l:
                    cross.append(dict(donation=donation,expected=research_cross_bucket_trial(c,donation,municipality,0,0)))
            cases.append(dict(input=v,municipality=municipality,expected=grid,trials=trials,cross=cross,cross_grid=research_cross_bucket_grid(c,municipality,0,0)))
    script=Path(__file__).resolve().parents[1]/"research-ui/direct-taxable/test-grid-parity.cjs"
    subprocess.run(["node",str(script)],input=json.dumps(cases),text=True,check=True)
if __name__=="__main__":main()
