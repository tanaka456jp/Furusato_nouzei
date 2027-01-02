from pathlib import Path
import importlib.util,copy,json,hashlib,tempfile,sys,itertools
import release_readiness as new
from test_candidate_evidence_diagnostics import CandidateEvidenceDiagnostics
ROOT=Path(__file__).parent;lane=sys.argv[1]
oldp=ROOT.parent/'furu-jan2-1735-c'/'old'/lane/'release_readiness.py'
spec=importlib.util.spec_from_file_location('old',oldp);old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
HASH={'dedicated':'24061de4ec44fbfc04e3e54593da6c4a1a6947f8','formal':'4d48697989b717f4ad83136ba69ea5f34f4bdb0f','pr9':'f15972de66a2772817445d8944aba8c936ae02b8'}[lane]
p=Path(new.__file__);raw=p.read_bytes();assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==HASH
cases={}
def run(module,path):
 try:return ['PASS',module.validate_candidate_report(module.read_evidence(path),'a'*40,1,1)['signing_state']]
 except ValueError as ex:return ['HOLD',str(ex)]
with tempfile.TemporaryDirectory() as td:
 root=Path(td);out,build=CandidateEvidenceDiagnostics().full_synthetic_candidate(root)
 produced=build();receipt=out/'candidate.json';original=receipt.read_bytes()
 assert produced['signing_state']=='UNSIGNED' and produced['source_workbook_sha256']==produced['signing_evidence']['source_workbook_sha256']
 zipdigest={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in out.iterdir() if f.is_file() and f!=receipt}
 for mode in ('actual-unsigned-receipt','synthetic-signed-shape'):
  valid=copy.deepcopy(produced)
  if mode=='synthetic-signed-shape':
   valid['signing_state']='SIGNED';valid['signing_availability']='AVAILABLE';valid['source_workbook_sha256']='7'*64
   valid['signing_evidence'].update(signing_state='SIGNED',availability='AVAILABLE',source_workbook_sha256='7'*64)
  variants={'valid':lambda o:None,
    'top-source-conflicting':lambda o:o.update(source_workbook_sha256='8'*64),
    'nested-source-conflicting':lambda o:o['signing_evidence'].update(source_workbook_sha256='9'*64),
    'both-source-zero':lambda o:(o.update(source_workbook_sha256='0'*64),o['signing_evidence'].update(source_workbook_sha256='0'*64)),
    'both-source-upper':lambda o:(o.update(source_workbook_sha256='A'*64),o['signing_evidence'].update(source_workbook_sha256='A'*64)),
    'both-source-short':lambda o:(o.update(source_workbook_sha256='a'*63),o['signing_evidence'].update(source_workbook_sha256='a'*63)),
    'missing-summary-source':lambda o:o.pop('source_workbook_sha256'),
    'missing-nested-source':lambda o:o['signing_evidence'].pop('source_workbook_sha256'),
    'nested-not-object':lambda o:o.update(signing_evidence=[{'source_workbook_sha256':o['source_workbook_sha256']}]),
    'missing-nested':lambda o:o.pop('signing_evidence'),
    'top-availability-conflict':lambda o:o.update(signing_availability='OTHER'),
    'nested-availability-conflict':lambda o:o['signing_evidence'].update(availability='OTHER'),
    'both-availability-empty':lambda o:(o.update(signing_availability=''),o['signing_evidence'].update(availability='')),
    'both-availability-integer':lambda o:(o.update(signing_availability=1),o['signing_evidence'].update(availability=1)),
    'both-availability-null':lambda o:(o.update(signing_availability=None),o['signing_evidence'].update(availability=None)),
    'missing-top-availability':lambda o:o.pop('signing_availability'),
    'missing-nested-availability':lambda o:o['signing_evidence'].pop('availability'),
    'prior-invalid-run':lambda o:o.update(run_id=True),
    'prior-invalid-scope':lambda o:o.update(physical_printer_tested=True),
    'source-summary-extra-receipt-metadata':lambda o:o['signing_evidence'].update(synthetic_extra='ignored'),
  }
  for tag,alter in variants.items():
   obj=copy.deepcopy(valid);alter(obj);path=root/f'synthetic-{mode}-{tag}.json'
   path.write_text(json.dumps(obj),encoding='utf-8');bytes0=path.read_bytes();o,n=run(old,path),run(new,path)
   if tag in ('valid','source-summary-extra-receipt-metadata'):assert o==n==['PASS',valid['signing_state']],(mode,tag,o,n)
   elif tag.startswith('prior-'):assert o==n and o[0]=='HOLD',(mode,tag,o,n)
   else:assert o[0]=='PASS' and n==['HOLD','CANDIDATE_SIGNING_SUMMARY_MISMATCH'],(mode,tag,o,n)
   cases[mode+':'+tag]=[o,n];assert path.read_bytes()==bytes0
 assert receipt.read_bytes()==original and zipdigest=={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in out.iterdir() if f.is_file() and f!=receipt}
print(json.dumps(cases,ensure_ascii=False,indent=2))
