import csv,subprocess,sys,tempfile,json
from pathlib import Path
runner=Path(sys.argv[1]).resolve()
base={'salary_gross':8800000,'salary_reference':6850000,'deductions_reference':2871190,'social_insurance':2183340,'income_tax_withheld':375800,'basic_reference':580000}
bad=0;accepted=0;rejected=0;control=0
for fmt,sep in [('csv',','),('tsv','\t')]:
  for x in ['"0', '"0"0', '"0" ', '"0"x', '"0"\x00']:
    with tempfile.TemporaryDirectory() as tmp:
      t=Path(tmp);p=t/('case.'+fmt);o=t/'out.json';b=t/'out.tsv'
      data=''.join(sep.join((k,str(v)))+'\n' for k,v in [('field','value'),('year',2025),*base.items()])+'life_new'+sep+x
      p.write_text(data,encoding='utf-8')
      before=p.read_bytes()
      result=subprocess.run([sys.executable,str(runner),'--input',str(p),'--output',str(o),'--bridge',str(b),'--auto-reference-year','2025'],capture_output=True,text=True)
      if result.returncode==0:
         accepted+=1
         assert o.exists() and b.exists()
      else:
         rejected+=1
         assert result.returncode==2 and not o.exists() and not b.exists()
      assert p.read_bytes()==before
      bad+=1
  for x in ['"0"','"０"','0']:
    with tempfile.TemporaryDirectory() as tmp:
      t=Path(tmp);p=t/('case.'+fmt);o=t/'out.json';b=t/'out.tsv'
      p.write_text(''.join(sep.join((k,str(v)))+'\n' for k,v in [('field','value'),('year',2025),*base.items()])+'life_new'+sep+x,encoding='utf-8')
      result=subprocess.run([sys.executable,str(runner),'--input',str(p),'--output',str(o),'--bridge',str(b),'--auto-reference-year','2025'],capture_output=True,text=True)
      assert result.returncode==0 and json.loads(o.read_text())['automatic_reference']['status']=='AUTO_REFERENCE'
      control+=1
print(f'actual CLI malformed final rows={bad} admitted={accepted} rejected={rejected}, controls={control}')
