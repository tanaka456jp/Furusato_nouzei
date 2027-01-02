"""Real physical synthetic acquisition and scope gate, old/new exact source."""
import argparse,json,tempfile
from collections import Counter
from test_ci_candidate_receipt_capture_20270102 import ACQUIRE_CASES,SCOPE_CASES,acquire,scope_case,digest
p=argparse.ArgumentParser();p.add_argument("--old",action="store_true");p.add_argument("--lane",required=True);a=p.parse_args()
rows=[]
for scenario in ACQUIRE_CASES:
 with tempfile.TemporaryDirectory() as td:
  status,category,report,received,raw=acquire(td,scenario)
  expected="PASS" if scenario in ("valid","bom","provided_hash") or (a.old and scenario.startswith("during_")) else "HOLD"
  assert status==expected,(scenario,status,expected,category)
  bound=None if report is None else report.get("candidate_receipt_sha256")==digest(raw)
  if not a.old and status=="PASS":assert bound is True
  rows.append({'stage':'acquisition','scenario':scenario,'outcome':status,'category':category,'actual_receipt_hash_bound':bound})
for scenario in SCOPE_CASES:
 with tempfile.TemporaryDirectory() as td:
  status,category=scope_case(td,scenario,old=a.old)
  expected="PASS" if scenario=="normal" or (a.old and scenario!="after_fail_manifest_original") else "HOLD"
  assert status==expected,(scenario,status,expected,category)
  rows.append({'stage':'private-ci-scope','scenario':scenario,'outcome':status,'category':category})
print(json.dumps({'lane':a.lane,'version':'old' if a.old else 'new','cases':len(rows),'counts':dict(Counter(r['outcome'] for r in rows)),
 'scope':'Actual synthetic structural XLSM/PE/ZIP, actual release receipt/byte validators/local screenshot scope, mocked GitHub read/download. No actual approval/publication/runner.',
 'rows':rows},indent=2))
