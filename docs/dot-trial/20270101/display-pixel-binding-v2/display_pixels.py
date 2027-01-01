"""Independent synthetic PNG image/data test. No real screenshots or Windows."""
import sys,tempfile,zipfile,struct,zlib,json,hashlib,importlib.util
from pathlib import Path
from PIL import Image
D=Path(__file__).resolve().parent
folder=Path(sys.argv[1]).resolve()
def load(name,path):
 s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
sys.path.insert(0,str(folder))
v=load('verify_release_display_matrix',folder/'verify_release_display_matrix.py')
t=load('display_test',folder/'test_release_display_matrix.py')
def chunk(kind,data):return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
def corrupt_idat(data, kind):
 pos=8;parts=[data[:8]];seen=False
 while pos<len(data):
  sz=struct.unpack('>I',data[pos:pos+4])[0];tag=data[pos+4:pos+8];c=data[pos+8:pos+8+sz];pos+=12+sz
  if tag==b'IEND':parts.append(chunk(b'tEXt',b'synthetic='+b'x'*180))
  if tag==b'IDAT' and not seen:
   seen=True
   if kind=='bad_zlib':c=b'x\x01' + b'invalid compressed payload'
   if kind=='truncated_zlib':c=c[:-5]
   if kind=='trailing_zlib':c=c+zlib.compress(b'extra')
  parts.append(chunk(tag,c))
 return b''.join(parts)
def pixels(p,mode,pattern):
 im=Image.new(mode,(500,300))
 if pattern=='solid': im.paste((31,61,90) if mode=='RGB' else (31,61,90,255),(0,0,*im.size))
 else:
  for x in range(im.width):
   for y in range(im.height):
    if pattern=='unsampled' and x>=5 and y>=5 and (x-5)%31==0 and (y-5)%23==0:
     c=(1,2,3)
    else:c=(x%17*11,y%13*13,((x+y)%11)*19)
    im.putpixel((x,y),c if mode=='RGB' else (*c,255))
 im.save(p,compress_level=6)
 rgba=im.convert('RGBA'); return len({rgba.getpixel((x,y)) for x in range(5,im.width,31) for y in range(5,im.height,23)})
cases=[('normal_rgb','RGB','color',None,None),('normal_rgba','RGBA','color',None,None),('solid_forged','RGB','solid',8,None),('unsampled_multicolor','RGB','unsampled',8,None),('claimed_mismatch','RGBA','color',8,None),('bad_zlib','RGB','color',8,'bad_zlib'),('truncated_zlib','RGB','color',8,'truncated_zlib'),('trailing_zlib','RGB','color',8,'trailing_zlib')]
results=[]
for name,mode,pattern,claimed,corruption in cases:
 case=t.DisplayMatrixContract();case.setUp()
 try:
  # Replace all four images in each mode, with independently colored variants; test target first only.
  f=case.folders[0];j=f/'display_review.json';obj=json.loads(j.read_text())
  for k,imgname in enumerate(v.EXPECTED_IMAGES):
   pp=f/imgname
   actual=pixels(pp,mode,pattern if k==0 else 'color')
   if k: # ensure hashes remain distinct without changing samples
    im=Image.open(pp).copy();im.putpixel((0,0),(k,k,k) if mode=='RGB' else (k,k,k,255));im.save(pp)
   if k==0 and corruption:pp.write_bytes(corrupt_idat(pp.read_bytes(),corruption))
   record=obj['screenshots'][k];record['sha256']=hashlib.sha256(pp.read_bytes()).hexdigest();record['sampled_colors']=claimed if k==0 and claimed is not None else actual
   if k==0:firstactual=actual
  j.write_text(json.dumps(obj))
  try:out=v.inspect_display_matrix([f],t.SHA,t.HEAD,[v.MODES[0]]);result=out['status']
  except (ValueError,OSError) as e:result='HOLD:'+str(e)
  results.append(dict(case=name,actual_sample_count=firstactual,result=result))
 finally:case.doCleanups()
print(json.dumps(results,indent=2))
