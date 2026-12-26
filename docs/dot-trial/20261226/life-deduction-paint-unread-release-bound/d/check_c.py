from test_batch_unread_edit_placeholder import UnreadEditPlaceholderTests as F
from bulk_salary_only import all_page_rows
from test_source_salary_high_adjustment import make
from withholding_reader import finish
from unittest.mock import patch
from itertools import product
from pathlib import Path
from batch_manual_edit import recalculate_file
f=F();f.setUp()
doc=finish(2026,make(2026,9000000,0)['fields'],'STRUCTURED_JSON')
def gen(seq):
 with patch('withholding_reader.pdf_page_count',return_value=len(seq)),patch('withholding_reader.extract',side_effect=[doc if i else ValueError('synthetic') for i in seq]):
  return all_page_rows(Path('synthetic.pdf'),2026)
def calc(rows):
 ip,op=f.root/'i',f.root/('o'+str(len(list(f.root.iterdir()))));f.export(rows,ip);n=recalculate_file(ip,op);return f.contents(op)
ref=calc(gen([1]))[0]
count=0;rowchecks=0
for s in product([0,1],repeat=4):
 rows=gen(s)
 for i in range(3):
  rows=calc(rows)
  for j,(v,r) in enumerate(zip(s,rows)):
   if v:assert r=={**ref,'PAGE':str(j+1)}, (s,j,r)
   else:assert {k:v for k,v in r.items() if v}=={'PAGE':str(j+1),'STATUS':'HOLD','REASON':'EDIT_INPUT_REVIEW_REQUIRED'}
   rowchecks+=1
  count+=1
print('C',count,rowchecks)
