from pathlib import Path
from tempfile import TemporaryDirectory
import csv,json
from test_native_unassigned_count import setup,new_doc,add_page
from test_two_up_g20_unassigned import UnassignedPanelCount
from batch_manual_edit import recalculate_file,INPUT_COLUMNS
from bulk_salary_only import all_page_rows,write_batch_bridge
setup()
cols=('STATUS','REASON','EDIT_UNDER16_COUNT','REFERENCE_LIMIT','FILING_LIMIT')
def read(p):
 with p.open(encoding='ascii',newline='') as f:return list(csv.DictReader(f,delimiter='\t'))
result={}
with TemporaryDirectory() as td:
 folder=Path(td)
 gsingle=folder/'single.pdf'; gtwo=folder/'two.pdf'
 with new_doc() as d:
  for tokens in ([],[(50,225,'G20'),(100,225,'13A')],[(110,225,'01')],[(50,225,'E03'),(110,225,'1')],[(50,225,'G20'),(110,225,'1')],[(50,225,'G20'),(110,225,'4?')]):add_page(d,tokens)
  d.save(gsingle)
 rig=UnassignedPanelCount();rig.setUpClass()
 rig.make(gtwo,[(('apart','7'),('full','1')),(('16','0'),('aside','2'))])
 for fn in (gsingle,gtwo):
  rs=all_page_rows(fn,2026);iv=folder/'iv.tsv';write_batch_bridge(rs,iv);inp=read(iv)
  for mode in ('blank','same','force_zero'):
   ef=folder/'edit.tsv';op=folder/(fn.stem+mode+'.tsv')
   with ef.open('w',encoding='ascii',newline='') as f:
    w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter='\t',lineterminator='\n');w.writeheader()
    for row in inp:
     e={k:row[k] for k in INPUT_COLUMNS}
     if row['STATUS']=='HOLD' and mode!='same':e['EDIT_UNDER16_COUNT']='' if mode=='blank' else '0'
     w.writerow(e)
   recalculate_file(ef,op)
   result[fn.stem+'/'+mode]=[[[r[k] for k in cols] for r in inp], [[r[k] for k in cols] for r in read(op)]]
print(json.dumps(result))
