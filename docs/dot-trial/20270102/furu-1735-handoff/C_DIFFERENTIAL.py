"""Offline old/new exact-source comparison on real invented receipt files and ZIPs."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import importlib.util
import json
import shutil
import sys
lane=sys.argv[1]
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root/lane/'tools'))
spec=importlib.util.spec_from_file_location('old_readiness',root/'old'/lane/'release_readiness.py')
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
import release_readiness as current
import test_candidate_signing_summary_20270102 as fixture
import smoke_excel_release as smoke
import publish_excel_release as publication

summary={"lane":lane,"mechanism":"Physical synthetic candidate receipts, XLSM+reader ZIP; all API and subprocess boundaries simulated, no real Office signing or publication", "cases":[]}
for is_signed in (False,True):
 with TemporaryDirectory() as d:
  base=Path(d); bundle,receipt=fixture.build(base,is_signed)
  json_path=bundle/'candidate.json'; zip_path=bundle/current.RELEASE_ZIP
  zip_sha=fixture.sha(zip_path)
  for name,updates,expected in fixture.variants(receipt,is_signed):
   case={'signing_mode':'SIGNED-SHAPE' if is_signed else 'UNSIGNED','case':name,'expected_accept':expected}
   json_path.write_text(json.dumps(dict(receipt,**updates)))
   receipt_sha=fixture.sha(json_path)
   for version,validate in [('old',old.validate_candidate_report),('new',current.validate_candidate_report)]:
    outcomes={}
    try: validate(current.read_evidence(json_path),fixture.HEAD,1,1); outcomes['receipt']='ACCEPT'
    except Exception as e: outcomes['receipt']='HOLD:'+str(e)
    with patch.object(smoke,'validate_candidate_report',validate),patch.object(smoke.subprocess,'run',side_effect=fixture.reader) as proc:
     try: smoke.smoke(bundle);outcomes['smoke']='READER_BOUNDARY'
     except Exception as e: outcomes['smoke']='HOLD:'+str(e)
     assert proc.call_count == int(outcomes['smoke']=='READER_BOUNDARY')
    received=base/f'{name}-{version}'
    def download(*args):shutil.copytree(bundle,received)
    with patch.object(publication,'validate_candidate_report',validate),patch.object(publication,'approved_head'), \
      patch.object(publication,'api',side_effect=fixture.mock_api_records()),patch.object(publication,'gh',side_effect=download):
     try:
      result=publication.pull_verified_candidate(1,fixture.HEAD,received);outcomes['acquisition']='ACCEPT_HOLD'
      assert result['release_decision']=='HOLD' and (received/'release-report.json').is_file()
     except Exception as e:
      outcomes['acquisition']='HOLD:'+str(e)
      assert not (received/'release-report.json').exists() and not (received/'SHA256SUMS.txt').exists()
    assert fixture.sha(zip_path)==zip_sha and fixture.sha(json_path)==receipt_sha
    case[version]=outcomes
   for boundary,result in case['new'].items():
    assert (not result.startswith('HOLD:'))==expected,(name,boundary,result)
   summary['cases'].append(case)
summary['totals']={}
for boundary in ['receipt','smoke','acquisition']:
 counts={'old_false_accept_new_hold':0,'normal_preserved':0,'prior_hold_preserved':0}
 for case in summary['cases']:
  oldgood=not case['old'][boundary].startswith('HOLD:');good=not case['new'][boundary].startswith('HOLD:')
  if good: assert oldgood;counts['normal_preserved']+=1
  elif oldgood:counts['old_false_accept_new_hold']+=1
  else:counts['prior_hold_preserved']+=1
 summary['totals'][boundary]=counts
print(json.dumps(summary,ensure_ascii=False,indent=2))
