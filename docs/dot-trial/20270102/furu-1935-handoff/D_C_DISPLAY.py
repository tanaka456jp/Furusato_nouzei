from pathlib import Path
from PIL import Image
from zipfile import ZipFile
import tempfile,sys,importlib.util,json,hashlib,copy,os
ROOT=Path(__file__).resolve().parent;lane,version=sys.argv[1:]
project=ROOT.parent/'furu-jan2-1935-c'
source=project/lane/'tools';sys.path.insert(0,str(source))
def load(name):
 path=source/name if version=='new' else project/'old'/lane/'tools'/name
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
results=[]
with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
 root=Path(tmp);folders=[root/'screen100',root/'screen150'];data=[make_file(f,m) for f,m in zip(folders,MODES)]
 paths=[f/'display_review.json' for f in folders];base=[p.read_bytes() for p in paths]
 candidate=root/'candidate';candidate.mkdir();receipt=candidate/'candidate.json';receipt.write_text('{"synthetic":"accepted-only-test"}')
 archive=candidate/RELEASE_ZIP
 with ZipFile(archive,'w') as z:z.writestr('synthetic.txt','not a published release')
 original_candidate=(sha(receipt),sha(archive))
 public=review.inspect_display_matrix(folders,BOOK,HEAD,modes=tuple(MODES))
 assert 'display_review_sha256' not in public and public['status']=='PASS'
 for case in ['normal','bom','wrong_manifest','dup_top','dup_nested','dup_screenshot','nonfinite_extra','ordinary_extra','suffix_whitespace','empty','oversize','symlink','replace_wrong_hash100','replace_wrong_hash150','replace_manifest_orig','identical_replace','remove_after_review','rewrite_same_len','checked_hash_map_corrupt','checked_hash_map_missing']:
  for p,raw in zip(paths,base):
   p.unlink(missing_ok=True);p.write_bytes(raw)
  p=paths[1] if case.endswith('150') else paths[0]
  uraw=p.read_bytes()
  wrong=uraw.replace(b'"MEASURED"',b'"REJECTED"')
  assert len(wrong)==len(uraw)
  if case=='bom':p.write_bytes(b'\xef\xbb\xbf'+uraw)
  elif case=='dup_top':p.write_bytes(b'{"status":"REJECTED",'+uraw[1:])
  elif case=='dup_nested':p.write_bytes(uraw.replace(b'"excel_window_dpi":',b'"excel_window_dpi":1,"excel_window_dpi":',1))
  elif case=='dup_screenshot':p.write_bytes(uraw.replace(b'"sampled_colors":',b'"sampled_colors":0,"sampled_colors":',1))
  elif case=='nonfinite_extra':p.write_bytes(uraw[:-1]+b',"synthetic_invalid":NaN}')
  elif case=='ordinary_extra':p.write_bytes(uraw[:-1]+b',"synthetic_note":"fiction"}')
  elif case=='suffix_whitespace':p.write_bytes(uraw+b' \r\n')
  elif case=='empty':p.write_bytes(b'')
  elif case=='oversize':p.write_bytes(uraw+b' '*25000)
  elif case=='symlink':
   other=root/'elsewhere.json';other.write_bytes(uraw);p.unlink();p.symlink_to(other)
  actual={
    'ci_exact_commit':sha(receipt),'screen_1920x1080_100pct':sha(paths[0]),'screen_1920x1080_125pct':sha(receipt),
    'screen_1366x768_150pct':sha(paths[1]),'distribution_integrity_and_sha256':sha(archive)}
  if case=='wrong_manifest':actual['screen_1920x1080_100pct']='e'*64
  if case in ('replace_wrong_hash100','replace_wrong_hash150','rewrite_same_len'):
   actual['screen_1920x1080_100pct' if p==paths[0] else 'screen_1366x768_150pct']=hashlib.sha256(wrong).hexdigest()
  manifest=dict(schema=SCHEMA,head_sha=HEAD,checks={k:dict(status='REVIEWED',sha256=actual[k],reviewer_role=REVIEWER_ROLES[k][0],head_sha=HEAD) for k in REQUIRED})
  report=dict(candidate_verified=True,display_modes=['1920x1080@125'],unverified_display_modes=MODES.copy(),head_sha=HEAD,workbook_sha256=BOOK,archive_sha256=sha(archive))
  prior=copy.deepcopy(report)
  def inspect(*args,**kwargs):
   result=review.inspect_display_matrix(*args,**kwargs)
   if case in ('replace_wrong_hash100','replace_wrong_hash150','replace_manifest_orig','identical_replace'):
    other=root/'replacement.json';other.write_bytes(uraw if case=='identical_replace' else wrong);os.replace(other,p)
   elif case=='rewrite_same_len':p.write_bytes(wrong)
   elif case=='remove_after_review':p.unlink()
   elif case=='checked_hash_map_corrupt':result['display_review_sha256']={'1920x1080@125':'a'*64}
   elif case=='checked_hash_map_missing':result.pop('display_review_sha256',None)
   return result
  publish.inspect_display_matrix=inspect
  try:
   summary=publish.apply_private_display_and_scope(report,*folders,manifest,candidate)
   ok=True;reason=''
   assert report['private_manifest_v6_checked'] is True and report['unverified_display_modes']==[]
   if version=='new':assert set(summary['display_review_sha256'])==set(MODES)
  except (ValueError,OSError) as exc:
   ok=False;reason=str(exc);assert report==prior
  assert (sha(receipt),sha(archive))==original_candidate
  results.append(dict(case=case,ok=ok,reason=reason))
  print(lane,version,case,ok,reason,flush=True)
(ROOT/f'c-{lane}-{version}.json').write_text(json.dumps(results,indent=2))
