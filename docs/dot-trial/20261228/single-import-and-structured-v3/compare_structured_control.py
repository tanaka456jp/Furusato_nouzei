import csv,io,json,subprocess,sys,tempfile
from pathlib import Path
runner=Path(sys.argv[1]).resolve()
base=dict(salary_gross=8800000,salary_reference=6850000,deductions_reference=2871190,social_insurance=2183340,income_tax_withheld=375800,basic_reference=580000)
bad=0;ready=0;hold=0;normal=0
for fmt in ('csv','tsv'):
  for field in ('salary_gross','income_tax_withheld','life_new','under16_count'):
    for ch in '\x1c\x1d\x1e\x1f':
      for side in ('left','right'):
        raw=str(base.get(field,0)); corrupted=ch+raw if side=='left' else raw+ch
        values=base|{field:corrupted}
        with tempfile.TemporaryDirectory() as tmp:
          t=Path(tmp);p=t/('case.'+fmt);o=t/'out.json';b=t/'out.tsv'
          with p.open('w',newline='',encoding='utf-8') as f:
            csv.writer(f,delimiter=',' if fmt=='csv' else '\t').writerows([('field','value'),('year',2025),*values.items()])
          before=p.read_bytes()
          result=subprocess.run([sys.executable,str(runner),'--input',str(p),'--output',str(o),'--bridge',str(b),'--auto-reference-year','2025'],capture_output=True,text=True)
          assert result.returncode==0,(result.stdout,result.stderr)
          j=json.loads(o.read_text());status=j['automatic_reference']['status'];raw_bridge=b.read_text()
          assert p.read_bytes()==before and ch not in raw_bridge
          if status=='AUTO_REFERENCE':ready+=1
          elif status=='HOLD':hold+=1
          else:raise AssertionError(status)
          bad+=1
for fmt in ('csv','tsv'):
  for raw in ('8800000','8,800,000','８，８００，０００',' 8800000 ','\t8800000\t','\n8800000\n','\u30008800000\u3000'):
    with tempfile.TemporaryDirectory() as tmp:
      t=Path(tmp);p=t/('case.'+fmt);o=t/'out.json';b=t/'out.tsv'
      with p.open('w',newline='',encoding='utf-8') as f:
        csv.writer(f,delimiter=',' if fmt=='csv' else '\t').writerows([('field','value'),('year',2025),*(base|{'salary_gross':raw}).items()])
      before=p.read_bytes()
      result=subprocess.run([sys.executable,str(runner),'--input',str(p),'--output',str(o),'--bridge',str(b),'--auto-reference-year','2025'],capture_output=True,text=True)
      assert result.returncode==0
      j=json.loads(o.read_text());assert j['fields']['salary_gross']==8800000 and j['automatic_reference']['status']=='AUTO_REFERENCE'
      assert p.read_bytes()==before
      normal+=1
print(f'actual CLI {bad} corrupted: AUTO_REFERENCE={ready}, HOLD={hold}; normal {normal}')
