from pathlib import Path
import json, sys, tempfile
import fitz
from test_native_personal_relief import NativePersonalReliefMarks as F
from withholding_reader import extract,write_bridge
F.setUpClass()
out=[]
for p,q in [('東京都','東京都'),('東京都','広島県'),('広島県','東京都'),('広島県','広島県')]:
 for fragmented in (False,True):
  with tempfile.TemporaryDirectory() as d, fitz.open() as doc:
   page=doc.new_page(width=595.28,height=841.89)
   items=[(42,26,'令和８年分 給与所得の源泉徴収票',11,'fixture-cjk'),(36,126,'住所又は居所',5,'fixture-cjk'),(72,126,'E01',5,'helv'),(105,126,p+'府中市',7,'fixture-cjk'),(42,250,'支払金額所得控除の額の合計額源泉徴収税額',8,'fixture-cjk')]
   if fragmented: items += [(200,126,q,7,'fixture-cjk'),(224,126,'府中市',7,'fixture-cjk')]
   else: items += [(200,126,q+'府中市',7,'fixture-cjk')]
   for v in items:F._put(page,*v)
   dst=Path(d)/'s.pdf';dst.write_bytes(doc.tobytes())
   result=extract(dst);expected={'name':'府中市','class':'STANDARD'} if p==q else None
   hint=result.get('municipality_hint')
   bridge=Path(d)/'r.tsv';write_bridge(result,bridge)
   assert hint==expected and ('MUNI_NAME_HEX\t' in bridge.read_text())==(p==q),(p,q,fragmented,hint)
   out.append([p,q,fragmented,'canonical' if hint else 'no-candidate'])
print(json.dumps({'syntheticNativePDFs':len(out),'rows':out},ensure_ascii=False,indent=2))
