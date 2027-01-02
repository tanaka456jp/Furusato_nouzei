from pathlib import Path
from PIL import Image
from zipfile import ZipFile
import tempfile,sys,importlib.util,json,hashlib,copy,os
ROOT=Path(__file__).resolve().parent;lane,version=sys.argv[1:]
project=ROOT.parent/'furu-jan2-2035-c';prev=ROOT.parent/'furu-jan2-1935-c'
source=project/lane/'tools';sys.path[:0]=[str(source),str(prev/lane/'tools')]
def load(name):
 path=(source/name if (source/name).exists() else prev/lane/'tools'/name) if version=='new' else prev/lane/'tools'/name
 n=Path(name).stem
 spec=importlib.util.spec_from_file_location(n,path);m=importlib.util.module_from_spec(spec);sys.modules[n]=m;spec.loader.exec_module(m);return m
review=load('verify_release_display_matrix.py')
publish=load('publish_excel_release.py')
from release_readiness import REQUIRED,REVIEWER_ROLES,SCHEMA,RELEASE_ZIP
HEAD='c'*40;BOOK='d'*64;MODES=['1920x1080@100','1366x768@150']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def make_file(folder,mode):
 folder.mkdir()
 width,height=516,288
 screens=[]
 for i,name in enumerate(review.EXPECTED_IMAGES):
  # Independently drawn synthetic multi-color image; exact sampling from pixels.
  image=Image.new('RGB',(width,height));image.putdata([((x//29%9)*24+1,(y//43%5)*36+2,40+i*28) for y in range(height) for x in range(width)])
  path=folder/name;image.save(path,compress_level=6)
  cols=len({image.getpixel((x,y)) for x in range(5,width,31) for y in range(5,height,23)})
  assert cols>=8 and path.stat().st_size>100
  screens.append(dict(file=name,sha256=sha(path),pixels=[width,height],sampled_colors=cols))
 w,h,scale=[int(x) for x in mode.replace('@','x').split('x')]
 data=dict(schema='furusato-display-review/v2',status='MEASURED',source_head=HEAD,workbook_sha256=BOOK,mode=mode,inside_workbook_link='A2->A42' if lane=='dedicated' else 'A2->A95',excel_zoom_percent=85,failure_category='',
           display_observation=dict(display_mode_observed=True,display_mode_source='EnumDisplaySettingsW',physical_resolution_verified=False,current_mode_pixels=[w,h],observed_scale_percent=scale,excel_window_dpi=96*scale//100),
           commands=[dict(command=name,anchor=anchor,inside_anchor=True,expected_action=True,font_points=12,spare_pixels=[15,12]) for name,anchor in review.COMMANDS.items()],
           worksheet_readback=[dict(first_row=top,last_row=bottom+2,first_column=1,column_count=6,focused_cell=cell) for top,bottom,cell in review.VIEWPORTS],screenshots=screens)
 (folder/'display_review.json').write_text(json.dumps(data))
 return data
def snapshot(r):return {k:v for k,v in r.items()}

REPORT_FIELD="candidate_receipt_sha256"
results=[]
with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
 root=Path(tmp);folders=[root/'screen100',root/'screen150'];data=[make_file(f,m) for f,m in zip(folders,MODES)]
 paths=[f/'display_review.json' for f in folders]
 candidate=root/'candidate';candidate.mkdir();receipt=candidate/'candidate.json'
 archive=candidate/RELEASE_ZIP
 with ZipFile(archive,'w') as z:z.writestr('synthetic.txt','no publication')
 base=json.dumps({'synthetic':'test-only', 'source_head':HEAD,'status':'PASS','prior_checks':['synthetic']}).encode();wrong=base.replace(b'PASS',b'FAIL')
 for case in ['normal','bom_original','identical_replace','new_fail','new_fail_manifest_orig','wrong_head','dup_key','nonfinite','same_len_write','delete','oversize','symlink','missing_report_hash','bad_report_hash','wrong_report_hash']:
  receipt.unlink(missing_ok=True);receipt.write_bytes((b'\xef\xbb\xbf'+base) if case=='bom_original' else base)
  initial=sha(receipt);replacement=None
  if case in ('identical_replace','new_fail','new_fail_manifest_orig','wrong_head','dup_key','nonfinite'):
   replacement=root/'other.json'
   raw={'identical_replace':receipt.read_bytes(),'new_fail':wrong,'new_fail_manifest_orig':wrong,'wrong_head':base.replace(HEAD.encode(),b'e'*40),'dup_key':base[:-1]+b',"status":"FAIL"}','nonfinite':base[:-1]+b',"value":NaN}'}[case]
   replacement.write_bytes(raw);os.replace(replacement,receipt)
  elif case=='same_len_write':receipt.write_bytes(wrong)
  elif case=='delete':receipt.unlink()
  elif case=='oversize':receipt.write_bytes(base+b' '*2_000_001)
  elif case=='symlink':
   replacement=root/'other.json';replacement.write_bytes(base);receipt.unlink();receipt.symlink_to(replacement)
  current=sha(receipt) if receipt.exists() else initial
  receipt_hash=initial if case=='new_fail_manifest_orig' else current
  actual={'ci_exact_commit':receipt_hash,'screen_1920x1080_100pct':sha(paths[0]),'screen_1920x1080_125pct':receipt_hash,'screen_1366x768_150pct':sha(paths[1]),'distribution_integrity_and_sha256':sha(archive)}
  manifest=dict(schema=SCHEMA,head_sha=HEAD,checks={k:dict(status='REVIEWED',sha256=actual[k],reviewer_role=REVIEWER_ROLES[k][0],head_sha=HEAD) for k in REQUIRED})
  report=dict(candidate_verified=True,display_modes=['1920x1080@125'],unverified_display_modes=MODES.copy(),head_sha=HEAD,workbook_sha256=BOOK,archive_sha256=sha(archive))
  if version=='new' and case!='missing_report_hash':report[REPORT_FIELD]= {'bad_report_hash':'bad','wrong_report_hash':'a'*64}.get(case,initial)
  prior=copy.deepcopy(report)
  try:
   summary=publish.apply_private_display_and_scope(report,*folders,manifest,candidate);ok=True;reason=''
   assert report['private_manifest_v6_checked'] is True and report['unverified_display_modes']==[]
  except (ValueError,OSError) as e:
   ok=False;reason=str(e);assert report==prior
  results.append(dict(case=case,ok=ok,reason=reason))
  print(lane,version,case,ok,reason,flush=True)
(ROOT/f'c-{lane}-{version}.json').write_text(json.dumps(results,indent=2))
