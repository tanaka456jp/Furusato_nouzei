"""Independent actual Pillow and candidate byte-gate checks, no Windows."""
import importlib.util
from PIL import Image
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha1,sha256
import struct,zlib,re,io,json,time,random,sys
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parent
A=ROOT.parent/'furu-01-1235-release-a'
def blob(b):return sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
refs={
 'aba31870':('c7f8cae207e2befa4bbb48b46738ad3fefe3421d','32a23f54ab93d036198230c19dc5d1754516d36c','4e3f7473c9a0e32b7aa70c97fe7c479de28aa0bb'),
 'df395d636':('310f2e5ab59a77534e77da2ed0e2d2382b3416f0','2f78b7f693d899dc907a2ed61f5633f878a6da24','7a3a042c38fd20230c78e49f2bf0b2378b85db44'),
 'dedicated':('91ffad6e60a6aed96b9f7bca7e9e91902756eb11','263cf61076eb71c836809e62da6746ddec9b33d4',None),
 'formal':('c93eb09b21d16939f19cb995e182649a685e3ae1','c07cb8a42ff8dd950a5790cd003aa05d0b7d4a63',None)}
mods={}
for role,(product,test,producer) in refs.items():
 p=A/role/'tools'
 assert blob((p/'verify_release_display_matrix.py').read_bytes())==product
 assert blob((p/'test_release_display_matrix.py').read_bytes())==test
 if producer:
  b=(p/'probe_display_layout.ps1').read_bytes();assert blob(b)==producer
  for marker in (b'for ($x=5; $x -lt $cropWidth; $x+=31)',b'for ($y=5; $y -lt $cropHeight; $y+=23)',
                 b'$crop.GetPixel($x,$y).ToArgb()',b'$colors.Count -ge 8',b'[Drawing.Imaging.ImageFormat]::Png',
                 b'Get-FileHash -LiteralPath (Join-Path $EvidenceDirectory $capture.name)',b'sampled_colors = $colors.Count'):
   assert marker in b,(role,marker)
 spec=importlib.util.spec_from_file_location(role,p/'verify_release_display_matrix.py')
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);mods[role]=m

# Ensure all non-PNG validation logic preserved aside from exact color count hook.
for base,cand in [('aba31870','dedicated'),('df395d636','formal')]:
 x=(A/base/'tools/verify_release_display_matrix.py').read_text()
 y=(A/cand/'tools/verify_release_display_matrix.py').read_text()
 assert x.split('def _safe_png',1)[0]==y.split('def _png_sampled_colors',1)[0]
 after=x[x.index('def _measurements_pass'):];new=y[y.index('def _measurements_pass'):]
 added='''            pixels, sha, actual_colors = _safe_png(folder, name)
            if record["sampled_colors"] != actual_colors:
                raise ValueError("SCREENSHOT_SAMPLED_COLOR_COUNT_MISMATCH")
'''
 assert new.replace(added,'            pixels, sha = _safe_png(folder, name)\n',1)==after

SIG=b'\x89PNG\r\n\x1a\n'
def chunk(k,d):
 return struct.pack('>I',len(d))+k+d+struct.pack('>I',zlib.crc32(k+d)&0xffffffff)
def parts(w,h,ch,depth=8,ctype=None,interlace=0):
 return chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,depth,ctype if ctype is not None else 2 if ch==3 else 6,0,0,interlace))
def make_filtered(w,h,ch,filters):
 # Non-identical adjacent rows, left transitions, above-left effects and
 # Paeth ties; generate independent original pixels then encode PNG.
 raw=bytes(((x*37+y*13+(x*y)%251+c*71)^((x%7)*19+(y%5)*5))&255
          for y in range(h) for x in range(w) for c in range(ch))
 # Positive alpha samples (mostly opaque, some partially transparent).
 if ch==4:raw=bytes(value if i%4!=3 else 255 if (i//4)%5 else 173 for i,value in enumerate(raw))
 stride=w*ch;rows=bytearray()
 def pred(a,b,c):
  ideal=a+b-c
  return min(((abs(ideal-q),prior,q) for prior,q in enumerate((a,b,c))))[2]
 for y in range(h):
  f=filters[y%len(filters)]
  rows.append(f)
  for i in range(stride):
   pos=y*stride+i;v=raw[pos]
   left=raw[pos-ch] if i>=ch else 0
   above=raw[pos-stride] if y else 0
   corner=raw[pos-stride-ch] if y and i>=ch else 0
   p=(0,left,above,(left+above)//2,pred(left,above,corner))[f]
   rows.append((v-p)%256)
 data=zlib.compress(rows)
 # Split actual zlib stream at a non-byte-row boundary.
 png=SIG+parts(w,h,ch)+chunk(b'IDAT',data[:13])+chunk(b'IDAT',data[13:])+chunk(b'IEND',b'')
 return png,raw,bytes(rows),data

def pillow_sample(data):
 with Image.open(io.BytesIO(data)) as im:
  im.load();rgb=im.convert('RGBA')
  w,h=rgb.size
  return (w,h),len({rgb.getpixel((x,y)) for x in range(5,w,31) for y in range(5,h,23)})
def result(m,p):
 try: return m._safe_png(p.parent,p.name)
 except ValueError as e:return str(e)
cases=[]
with TemporaryDirectory(dir=ROOT,prefix='png_review_') as d:
 folder=Path(d);p=folder/mods['dedicated'].EXPECTED_IMAGES[0]
 for w,h in ((400,240),(507,313)):
  for ch in (3,4):
   for fs in ((0,),(1,),(2,),(3,),(4,),(0,1,2,3,4)):
    b,raw,rows,enc=make_filtered(w,h,ch,fs)
    dim,count=pillow_sample(b)
    with Image.open(io.BytesIO(b)) as image:assert image.tobytes()==raw
    assert dim==(w,h) and count>=8
    p.write_bytes(b)
    for role in ('dedicated','formal'):
     assert result(mods[role],p)==([w,h],sha256(b).hexdigest(),count), (w,h,ch,fs,role)
    cases.append(('valid_filter',w,h,ch,fs,count))
 # Use Pillow's real encoder for another 4 actual valid RGB and RGBA PNGs.
 for mode in ('RGB','RGBA'):
  ch=len(mode)
  for opt in (False,True):
   w,h=480,270
   raw=bytes(((x*3+y*11+c*47) if c!=3 else 255)&255 for y in range(h) for x in range(w) for c in range(ch))
   im=Image.frombytes(mode,(w,h),raw)
   dst=io.BytesIO();im.save(dst,format='PNG',optimize=opt);b=dst.getvalue()
   dim,count=pillow_sample(b);p.write_bytes(b)
   for role in ('dedicated','formal'):assert result(mods[role],p)==([w,h],sha256(b).hexdigest(),count)
   cases.append(('valid_pillow',mode,opt,count))
 w,h,ch=400,240,4
 b,raw,rows,enc=make_filtered(w,h,ch,(0,1,2,3,4))
 hdr=parts(w,h,ch);data=chunk(b'IDAT',enc);end=chunk(b'IEND',b'')
 def pack(*chunks):return SIG+hdr+b''.join(chunks)+end
 variants=[
  ('bad_zlib',pack(chunk(b'IDAT',b'x'*200))),
  ('short_inflated',pack(chunk(b'IDAT',zlib.compress(rows[:-1])))),
  ('long_inflated',pack(chunk(b'IDAT',zlib.compress(rows+b'\0')))),
  ('inflate_bomb_bound',pack(chunk(b'IDAT',zlib.compress(b'\0'*(len(rows)*8))))),
  ('zlib_trail',pack(chunk(b'IDAT',enc+b'junk'))),
  ('zlib_second',pack(chunk(b'IDAT',enc+zlib.compress(rows)))),
  ('zlib_truncated',pack(chunk(b'IDAT',enc[:-1]))),
  ('invalid_filter',pack(chunk(b'IDAT',zlib.compress(b'\x05'+rows[1:])))),
  ('noncontiguous',pack(chunk(b'IDAT',enc[:13]),chunk(b'tEXt',b'note\0x'),chunk(b'IDAT',enc[13:]))),
  ('critical_unknown',pack(chunk(b'ABCD',b'unknown'),data)),
  ('reserved_bit_invalid',pack(chunk(b'abcd',b'unknown'),data)),
  ('APNG',pack(chunk(b'acTL',b'no'),data)),
  ('transparent_format',pack(chunk(b'tRNS',b'\0\0'),data)),
  ('duplicated_palette',pack(chunk(b'PLTE',b'\0'*3),chunk(b'PLTE',b'\0'*3),data)),
  ('bad_palette',pack(chunk(b'PLTE',b'\0'*4),data)),
  ('late_palette',pack(data,chunk(b'PLTE',b'\0'*3))),
  ('duplicate_IHDR',pack(hdr,data)),
  ('bad_IEND',SIG+hdr+data+chunk(b'IEND',b'x')),
  ('file_tail',pack(data)+b'x'),
  ('wrong_crc',b[:-1]+bytes([b[-1]^1])),
  ('interlace',SIG+parts(w,h,ch,interlace=1)+data+end),
  ('depth16',SIG+parts(w,h,ch,depth=16)+data+end),
  ('palette_type',SIG+parts(w,h,ch,ctype=3)+chunk(b'PLTE',b'\0'*3)+data+end),
 ]
 for mode in ('RGB','RGBA'):
  # One sampled color, actual hidden alpha all zero, and constant visible
  # white with alpha variations all must fail the sampled content gate.
  im=Image.new(mode,(w,h),(17,17,17) if mode=='RGB' else (17,17,17,0))
  dst=io.BytesIO();im.save(dst,format='PNG');variants.append(('solid_'+mode,dst.getvalue()))
 for alpha in (0,1):
  raw=bytes(v for y in range(h) for x in range(w)
            for v in (x%16,2+y%8,3,alpha))
  im=Image.frombytes('RGBA',(w,h),raw);dst=io.BytesIO();im.save(dst,format='PNG')
  variants.append(('transparent_or_invisible'+str(alpha),dst.getvalue()))
 negatives=[]
 for name,b in variants:
  p.write_bytes(b)
  rr=[result(mods[r],p) for r in ('dedicated','formal')]
  assert all(isinstance(x,str) for x in rr),(name,rr)
  before=[result(mods[r],p) for r in ('aba31870','df395d636')]
  negatives.append((name,all(not isinstance(x,str) for x in before),rr))
 # Ancillary parser limitations: CRC-valid broken metadata ignored by gate.
 # Some actual decoders can refuse it; this is inherited, not a new admission.
 _,_,_,enc=make_filtered(w,h,ch,(0,))
 data=chunk(b'IDAT',enc)
 ancillary=[]
 for k,metadata in ((b'pHYs',b'\0'*2),(b'iCCP',b'\0\0junk'),(b'zTXt',b'tag\0\0not-zlib'),(b'tEXt',b'no-null-separator')):
  v=pack(chunk(k,metadata),data);p.write_bytes(v)
  old=result(mods['aba31870'],p);new=result(mods['dedicated'],p)
  try:pillow_sample(v);pil='decoded'
  except Exception as e:pil=type(e).__name__
  ancillary.append((k.decode(),not isinstance(old,str),not isinstance(new,str),pil))
 # Sample-only proof remains: almost uniformly white pixels with eight
 # colored points at exact sampling coordinates passes, without UI content.
 im=Image.new('RGB',(w,h),'white')
 for i in range(8):im.putpixel((5+31*i,5),(i*25,10,20))
 dst=io.BytesIO();im.save(dst,format='PNG');p.write_bytes(dst.getvalue())
 sparse=result(mods['dedicated'],p)
 assert isinstance(sparse,tuple) and sparse[-1]==9
summary={"candidate_hashes":refs,"valid_actual_Pillow_oracle":len(cases),"negative_new_rejected":len(negatives),"negative_old_pass":sum(x[1] for x in negatives),"negative_details":negatives,"inherited_ancillary_limits":ancillary,"sparse_grid_only_counterexample":True,"GDI_Windows":"NOT_RUN","actual_display":"NOT_RUN"}
print(json.dumps(summary,indent=2,ensure_ascii=False))
