from pathlib import Path
import fitz,json,re
from openpyxl import load_workbook
r=Path(__file__).parent;out=[];compact=lambda s:re.sub(r'\s+','',s)
for lane in ('dedicated','formal','pr9'):
 for version in ('old','new','v2'):
  pdf=r/'out'/f'{lane}_{version}_panel.pdf'
  if not pdf.exists():continue
  w=load_workbook(r/f'{lane}_{version}_panel.xlsx');s=w['一括入力修正'];note1=s['A2'].value;note2=s['A3'].value
  with fitz.open(pdf) as doc:
   assert len(doc)==1
   lines=[]
   for block in doc[0].get_text('dict')['blocks']:
    for line in block.get('lines',[]):
     text=''.join(x['text'] for x in line['spans'])
     lines.append((line['bbox'],text))
   lines.sort(key=lambda x:(x[0][1],x[0][0]))
   a=next(i for i,(_,t) in enumerate(lines) if t.startswith('原票番号（B列）で対象者を照合。'))
   b=next(i for i,(_,t) in enumerate(lines) if t.startswith('HOLD理由は一括計算一覧のJ/K列で確認。'))
   c=next(i for i,(_,t) in enumerate(lines) if t=='一覧へ戻る')
   one=''.join(x[1] for x in lines[a:b]);two=''.join(x[1] for x in lines[b:c])
   assert compact(note1).startswith(compact(one)) and compact(note2).startswith(compact(two)),(lane,version,one,two)
   if version!='old':assert compact(one)==compact(note1) and compact(two)==compact(note2),(lane,version,one,two)
   else:assert len(one)<len(note1) and len(two)<len(note2)
   for i in range(1,12):assert any(t==f'合成受給者{i:02d}' for _,t in lines)
   control=next(x[0] for x in lines if x[1]=='修正値で全員再計算')
   first=next(x[0] for x in lines if x[1]=='合成受給者01')
   header=sum(s.row_dimensions[i].height for i in range(1,6));row=s.row_dimensions[6].height
   out.append({'lane':lane,'version':version,'characters':[len(one),len(two)],'lines':[b-a,c-b],'notes_x_max':max(x[0][2] for x in lines[a:c]),'control_bbox':control,'first_row_bbox':first,'rows_observed':11,'model_header_px_150percent_80zoom':header*1.6,'model_first_row_bottom_px':(header+row)*1.6,'model_complete_rows_in_490px':int((490-header*1.6)//(row*1.6)),'page_count':len(doc)})
  w.close()
(r/'RENDER.json').write_text(json.dumps(out,indent=2,ensure_ascii=False));print(json.dumps(out,ensure_ascii=False))
