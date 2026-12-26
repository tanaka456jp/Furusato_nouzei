from pathlib import Path
from tempfile import TemporaryDirectory
from test_native_personal_relief import NativePersonalReliefMarks as F
from withholding_reader import extract,write_bridge
import csv,json
F.setUpClass()
res=[]
for addr in ['東京都港区架空市場通り八番','京都府久世郡久御山町架空市場前八番','東京都東村山市架空町','東京都町田市架空町']:
 with TemporaryDirectory() as td,F.fitz.open() as doc:
  p=doc.new_page(width=595.28,height=841.89)
  for x,y,v,size,font in ((42,26,'令和８年分 給与所得の源泉徴収票',11,'fixture-cjk'),(36,126,'住所又は居所',5,'fixture-cjk'),(72,126,'E01',5,'helv'),(104,126,addr,8,'fixture-cjk')): F._put(p,x,y,v,size,font)
  F._put(p,48,320,"synthetic independent source address test no actual taxpayer material",8,"helv")
  path,bridge=Path(td)/'synthetic.pdf',Path(td)/'out.tsv';doc.save(path)
  obj=extract(path);write_bridge(obj,bridge)
  m=obj.get('municipality_hint');found=[a[1] for a in csv.reader(bridge.read_text().splitlines(),delimiter='\t') if a[0]=='MUNI_NAME_HEX']
  res.append([m, ''.join(chr(int(found[0][i:i+4],16))for i in range(0,len(found[0]),4)) if found else None])
print(json.dumps(res,ensure_ascii=False))
