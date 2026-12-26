"""Run with baseline/tools and candidate/tools respectively in separate interpreters."""
import os, sys, json, csv
from pathlib import Path
from tempfile import TemporaryDirectory
from test_pdf_count_hold_guidance import roundtrip
from bulk_salary_only import all_page_rows
import test_native_unassigned_count as s, test_two_up_g20_unassigned as t
s.setup();t.UnassignedPanelCount.setUpClass()
with TemporaryDirectory() as td:
 p=Path(td); single=p/'one.pdf'; landscape=p/'two.pdf'; out={}
 with s.new_doc() as doc:
  for tokens in ([(50,225,"G20"),(110,225,"0")],[(110,225,"0")],[(110,225,"1")],
                 [(50,225,"G20"),(110,225,"0"),(420,790,"G20")],[(50,225,"G20"),(110,225,"1")]):
   s.add_page(doc,tokens)
  doc.save(single)
 t.UnassignedPanelCount().make(landscape,[((None,"1"),("16","1")), (("16","0"),(None,"0")), ((None,None),("16","01")), (("12",None),("16","1"))])
 for path in (single,landscape):
  folder=p/path.stem; folder.mkdir(); rows=all_page_rows(path,2026); imported,edited=roundtrip(folder,rows)
  out[path.name]={'import':imported,'recalculation':edited}
  # Manual edit of the unsafe field cannot grant permission. Preserve siblings.
  for value in (0,1):
   changed=[{**r,**({'EDIT_UNDER16_COUNT':value} if r['STATUS']=='HOLD' else {})} for r in rows]
   editfolder=folder/str(value); editfolder.mkdir(); _,new=roundtrip(editfolder,changed); out[path.name]['edit'+str(value)]=new
 print(json.dumps(out,sort_keys=True))
