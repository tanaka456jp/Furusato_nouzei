from pathlib import Path
import sys,importlib.util,tempfile,hashlib,json
from unittest.mock import patch
import fitz
ROOT=Path(__file__).resolve().parent
lane=sys.argv[1]
project=ROOT.parent/'furu-jan2-1935-b'/lane
sys.path.insert(0,str(project/'base/tools'))
for name in ['recipient_name','withholding_reader']:
 file=project/'v2/tools'/(name+'.py')
 spec=importlib.util.spec_from_file_location(name,file);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m)
import recipient_name as name,withholding_reader as reader
import pypdfium2 as pdfium, pypdfium2.raw as raw
results=[]
with tempfile.TemporaryDirectory(dir=ROOT) as td:
 d=Path(td)
 for sz in [8,11,13]:
  p=d/f'optional{sz}.pdf'
  with fitz.open() as doc:
   page=doc.new_page(width=595,height=842);page.insert_font(fontname='SynthCJK',fontbuffer=fitz.Font('cjk').buffer)
   def put(x,y,s):page.insert_text((x,y),s,fontname='helv' if s.isascii() else 'SynthCJK',fontsize=sz)
   put(282,104,'支払を受ける者');put(44,151,'氏名');put(75,151,'E03');put(75+sz*2.1+10,151,'架空確認')
   put(40,20,'令和7年分 給与所得の源泉徴収票')
   for j,(k,v) in enumerate([('G04','7000000'),('G05','5200000'),('G06','1630000'),('G08','228900'),('G26','1000000'),('G46','630000')]):
    put(50,300+j*28,k);put(125,300+j*28,v)
   doc.save(p)
  sha=hashlib.sha256(p.read_bytes()).hexdigest()
  plain=reader.extract(p);normal=reader.extract(p,include_recipient_name=True)
  assert normal.pop('recipient_name_hex') and normal==plain
  for exc in (RuntimeError('synthetic optional proof exception'),OverflowError('synthetic proof overflow'),IndexError('synthetic proof index')):
   with patch.object(name,'_known_native_word_collision',side_effect=exc):
    value=reader.extract(p,include_recipient_name=True)
    assert value==plain
   results.append(dict(size=sz,case=type(exc).__name__,tax_equal=True,name_unreadable=True))
  assert hashlib.sha256(p.read_bytes()).hexdigest()==sha
 # Pure mock of already captured index witness deliberately exercising NFC contraction.
 # Actual decomposed PDF glyph extraction is provider-dependent and is not claimed.
 raw_text='e\u0301'*36;words=[(282,108,320,114,'支払を受ける者'),(47,154,59,160,'氏名'),(77,154,88,160,'E03'),(89,153,230,160,raw_text)]
 w=words[-1];indices={id(w):tuple(range(len(raw_text)))}
 assert len(raw_text)==72 and name.from_e03(words)=='é'*36
 with patch.object(raw,'FPDFText_GetUnicode',side_effect=lambda _,i:ord(raw_text[i])),patch.object(name,'_known_native_word_collision',return_value=False):
  assert name.native_e03(None,words,indices)=='é'*36
 results.append(dict(case='NFC 72 raw →36 normalized',mock_source_only=True))
(ROOT/f'b2-proof-{lane}.json').write_text(json.dumps(results,ensure_ascii=False))
print(lane,len(results))
