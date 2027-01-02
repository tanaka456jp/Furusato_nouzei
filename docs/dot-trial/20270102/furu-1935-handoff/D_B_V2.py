from pathlib import Path
import sys,importlib.util,itertools,json,tempfile,hashlib,collections
import fitz
ROOT=Path(__file__).resolve().parent
lane,mode=sys.argv[1:]
project=ROOT.parent/'furu-jan2-1935-b'/lane
base=project/'base/tools';candidate=project/'v2/tools'
sys.path.insert(0,str(base))
chosen=base if mode=='old' else candidate
for name in ['recipient_name','withholding_reader']:
 p=chosen/(name+'.py');spec=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m)
import withholding_reader as reader
import pypdfium2 as pdfium
from pypdfium2 import raw
cases=[]
# Select different glyph combinations, font sizes and offsets from author.
for size,tag in itertools.product([8,11,13],['normal_single','normal_split','normal_split_gap','latin_single','latin_split','mixed_single','tight_overlay','half_overlay','full_overlay','backtracking','offaxis','touching','adjacent_dual','crossing_other_row','duplicate_heading','title_fused']):
 cases.append((size,tag))
results=[]
with tempfile.TemporaryDirectory(dir=ROOT) as td:
 d=Path(td);p=d/'sample.pdf'
 with fitz.open() as doc:
  font=fitz.Font('cjk').buffer
  for size,tag in cases:
   pg=doc.new_page(width=595,height=842);pg.insert_font(fontname='SynthCJK',fontbuffer=font)
   def put(x,y,s,force_ascii=False):pg.insert_text((x,y),s,fontname='helv' if force_ascii else 'SynthCJK',fontsize=size)
   put(39,20,'令和7年分 給与所得の源泉徴収票')
   put(282,104,'支払を受ける者')
   put(45,151,'氏名');put(75,151,'E03',True);x=75+size*2.1+9
   if tag=='normal_single':put(x,151,'架空五郎')
   elif tag=='normal_split':put(x,151,'架空');put(x+size*2,151,'五郎')
   elif tag=='normal_split_gap':put(x,151,'架空');put(x+size*2+4,151,'五郎')
   elif tag=='latin_single':put(x,151,'Avery Fiction',True)
   elif tag=='latin_split':put(x,151,'AV',True);put(x+size*1.48,151,'Fiction',True)
   elif tag=='mixed_single':put(x,151,'架空A甲')
   elif tag=='tight_overlay':put(x,151,'架空甲丁');put(x+size*.23,151,'仮名丙乙')
   elif tag=='half_overlay':put(x,151,'架空甲丁');put(x+size*.52,151,'仮名丙乙')
   elif tag=='full_overlay':put(x,151,'架空甲丁');put(x,151,'仮名丙乙')
   elif tag=='backtracking':put(x+size*3,151,'架空甲丁');put(x,151,'仮名丙乙')
   elif tag=='offaxis':put(x,151,'架空甲丁');put(x+size*.14,151+size*.15,'仮名丙乙')
   elif tag=='touching':put(x,151,'架空甲丁');put(x+size*3.8,151,'仮名丙乙')
   elif tag=='adjacent_dual':put(x,151,'架空甲丁');put(x+size*4,151,'仮名丙乙')
   elif tag=='crossing_other_row':put(x,151,'架空甲丁');put(x+size*.8,151+size*.8,'仮名丙乙')
   elif tag=='duplicate_heading':put(220,109,'支払を受ける者');put(x,151,'架空甲丁')
   elif tag=='title_fused':put(x,151,'架空甲代表取締役')
   for j,(code,amount) in enumerate([('G04','7000000'),('G05','5200000'),('G06','1630000'),('G08','228900'),('G26','1000000'),('G46','630000')]):
    put(50,300+j*30,code,True);put(130,300+j*30,amount,True)
  doc.save(p,garbage=4)
 before=hashlib.sha256(p.read_bytes()).hexdigest()
 # use each actual individual physical PDF for reader scope and one combined for selected-page scope
 with fitz.open(p) as full:
  for i,(size,tag) in enumerate(cases):
   single=d/f'{i}.pdf'
   with fitz.open() as part:part.insert_pdf(full,from_page=i,to_page=i);part.save(single)
   sd=hashlib.sha256(single.read_bytes()).hexdigest()
   e=reader.extract(single,include_recipient_name=True);no=reader.extract(single)
   e_multi=reader.extract(p,page_number=i+1,include_recipient_name=True)
   h=e.pop('recipient_name_hex',None);h_multi=e_multi.pop('recipient_name_hex',None)
   assert 'recipient_name_hex' not in no and e==no,(size,tag)
   assert sd==hashlib.sha256(single.read_bytes()).hexdigest()
   results.append(dict(size=size,tag=tag,name=h,name_multi=h_multi,state=e,state_multi=e_multi))
 assert hashlib.sha256(p.read_bytes()).hexdigest()==before
(ROOT/f'b2-{lane}-{mode}.json').write_text(json.dumps(results,ensure_ascii=False,indent=2))
print(lane,mode,len(results),collections.Counter((r['tag'],r['name'] is not None) for r in results))
