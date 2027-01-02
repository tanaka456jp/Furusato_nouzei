from pathlib import Path
from tempfile import TemporaryDirectory
import fitz,pypdfium2,json,hashlib,collections
from withholding_reader import pdf_words,extract
from recipient_name import from_e03,validate_name,decode
FONT=fitz.Font('cjk').buffer
cases=['normal','split','latin','outside_right','outside_lower','duplicate_heading','duplicate_label',
       'right_cross','overprint','left_intruder','off_center_intruder','no_heading','no_label','far_heading']
with TemporaryDirectory() as td:
 path=Path(td)/'recipient.pdf';d=fitz.open()
 for case in cases:
  p=d.new_page(width=595,height=842);p.insert_font(fontname='D_CJK',fontbuffer=FONT)
  def put(x,y,t,size=10):
   p.insert_text((x,y),str(t),fontname='helv' if str(t).isascii() else 'D_CJK',fontsize=size)
  put(50,40,'令和8年分 給与所得の源泉徴収票')
  if case!='no_heading':put(45,85,'支払を受ける者',9)
  if case=='duplicate_heading':put(330,82,'支払を受ける者',9)
  if case=='far_heading':put(330,280,'支払を受ける者',9)
  if case!='no_label':put(40,125,'氏名',9)
  if case=='duplicate_label':put(5,125,'氏名',9)
  put(78,125,'E03',8)
  if case=='split':put(110,125,'架空',9);put(160,125,'甲',9)
  elif case=='latin':put(110,125,'SYNTHETIC',10)
  elif case=='left_intruder':put(165,125,'合成甲',10)
  else:put(110,125,'合成甲',10)
  if case=='right_cross':put(308,125,'架空乙',13)
  if case=='overprint':put(120,125,'架空乙',10)
  if case=='left_intruder':put(88,125,'架空乙',12)
  if case=='off_center_intruder':put(111,135,'合成乙',15)
  if case=='outside_right':put(340,125,'架空乙',10)
  if case=='outside_lower':put(110,270,'架空乙',10)
  for i,(tag,val) in enumerate(zip(('G04','G05','G06','G08','G26','G46'),(3200000,2160000,1350000,41300,310000,1040000))):
   put(50,160+i*25,tag,8);put(112,160+i*25,val,11)
 d.save(path,garbage=4,deflate=True);d.close();sha=path.read_bytes()
 pdf=pypdfium2.PdfDocument(str(path));out={}
 for i,k in enumerate(cases):
  page=pdf[i];tp=page.get_textpage();words=pdf_words(tp,page.get_bbox()[3]);direct=from_e03(words);tp.close();page.close()
  with_name=extract(path,page_number=i+1,include_recipient_name=True);without=extract(path,page_number=i+1)
  assert with_name['fields']==without['fields'] and 'recipient_name_hex' not in without
  out[k]={'direct':direct,'name':decode(with_name.get('recipient_name_hex','')),'fields':with_name['fields'],'warnings':with_name['warnings'],
          'words':[[round(z,2) for z in a[:4]]+[a[4]] for a in words if a[1]<145]}
 pdf.close();assert path.read_bytes()==sha
# Independent exact raw geometry cases, separate from physical PDFium extraction.
base=[(40,70,120,80,'支払を受ける者'),(30,115,50,125,'氏名'),(70,115,90,125,'E03')]
name=(105,115,140,125,'合成甲')
raw_shapes={
 'normal':base+[name],
 'normal_reversed':list(reversed(base+[name])),
 'split':base+[(105,115,125,125,'架空'),(135,115,145,125,'甲')],
 'exact_right_bound':base+[(290,115,320,125,'合成甲')],
 'cross_right_bound':base+[(290,115,321,125,'合成甲')],
 'overprint':base+[name,(120,115,150,125,'架空乙')],
 'same_exact_overlap':base+[name,name],
 'tiny_overlap_tolerance':base+[(105,115,125,125,'架空'),(124.75,115,145,125,'甲')],
 'cross_left':base+[(89,115,100,125,'架空乙'),name],
 'off_center_vertical':base+[name,(108,122,145,144,'架空乙')],
 'near_above_name_only':base+[name,(108,98,145,116,'架空乙')],
 'outside_right':base+[name,(321,115,350,125,'架空乙')],
 'other_row':base+[name,(105,150,145,160,'架空乙')],
 'duplicate_heading':base+[name,(300,80,380,90,'支払を受ける者')],
 'duplicate_same_row_label':base+[name,(5,115,25,125,'氏名')],
 'other_row_label':base+[name,(5,220,25,230,'氏名')],
 'zero_width':base+[(105,115,105,125,'合成甲')],
 'inverted_coordinates':base+[(105,115,100,125,'合成甲')],
}
raw_results={k:from_e03(w) for k,w in raw_shapes.items()}
whitespace={repr(ch):validate_name(ch+'合成甲'+ch) for ch in (' ','\u3000','\t','\n','\r','\u00a0','\u2002','\u2028','\x0b')}
print(json.dumps({'physical':out,'raw':raw_results,'whitespace':whitespace},ensure_ascii=False,indent=2))
