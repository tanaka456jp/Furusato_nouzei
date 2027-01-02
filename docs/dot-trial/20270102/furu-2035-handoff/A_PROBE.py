"""Actual original PDF / local TSV twice replay, old vs fixed evidence."""
import json
from pathlib import Path
affected={"missing","lower","higher","zero","other_year","wrong_total_other","missing_label"}
out={}
for n in ("dedicated","formal","pr9"):
 old=json.loads(Path(f"OLD-{n}.json").read_text())
 new=json.loads(Path(f"NEW-{n}.json").read_text())
 assert old.keys()==new.keys() and len(old)==36
 held={}; unchanged={}
 for k,a in old.items():
  b=new[k];name=k.split("-",2)[2]
  assert a["basic"]==b["basic"] and a["auto"]==b["auto"] and a["warnings"]==b["warnings"],k
  if name in affected:
   assert a["auto"]==["HOLD","MORTGAGE_BASIC_DEDUCTION_REVIEW"]
   assert a["stages"][0][:3]==b["stages"][0][:3]==["HOLD","","MORTGAGE_BASIC_DEDUCTION_REVIEW"]
   assert all(s[0]=="HOLD" and s[1]==s[4]=="" and not s[5] for s in b["stages"])
   marker="INVALID_EDITOR_LEGACY_SOURCE_REIMPORT" if n=="dedicated" else "INVALID_EDITOR_SOURCE_REIMPORT"
   assert all(marker in s[3].split("|") for s in b["stages"])
   if n=="dedicated":
    assert a==b
   else:
    assert all(s[0:2]==["PROVISIONAL","109000"] and s[5] for s in a["stages"][1:])
    held[k]={"source_initial":a["stages"][0][:3],"old_replays":[s[:3] for s in a["stages"][1:]],
             "new_replays":[s[:3] for s in b["stages"][1:]],"marker":marker}
  else:
   assert a==b,k
   unchanged[k]={"initial":a["stages"][0][:3],"replays":[s[:3] for s in a["stages"][1:]]}
 assert len(unchanged)==15
 assert len(held)==(0 if n=="dedicated" else 21)
 out[n]={"observations":36,"initial_hold_promotions_fixed":len(held),
         "false_replay_outputs_suppressed":2*len(held),"normal_exact":6,"prior_hold_exact":9,
         "dedicated_existing_guard_exact":21 if n=="dedicated" else 0,
         "held":held,"unchanged":unchanged}
print(json.dumps(out,ensure_ascii=False,indent=2))
