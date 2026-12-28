import csv,subprocess,sys,tempfile,json
from pathlib import Path
runner=Path(sys.argv[1]).resolve()
base={'salary_gross':8800000,'salary_reference':6850000,'deductions_reference':2871190,'social_insurance':2183340,'income_tax_withheld':375800,'basic_reference':580000}
affected={'life_old':'16700','spouse_eligibility_flag':'1','income_adjustment':'50000','mortgage_possible_credit':'200000'}
reject=hold=auto=0
for fmt,sep in [('csv',','),('tsv','\t')]:
  for key,val in affected.items():
    for variant in (key+'"','"'+key, key+'\x1f','\x1c'+key, key+' ', ' '+key, key[:3]+'\x1e'+key[3:]):
      with tempfile.TemporaryDirectory() as tmp:
        t=Path(tmp);p=t/('case.'+fmt);o=t/'out.json';b=t/'out.tsv'
        # Use proper CSV writer for embedded quote tests: a semantically
        # contaminated field identifier can appear even in lexically valid CSV.
        with p.open('w',newline='',encoding='utf-8') as f:
          csv.writer(f,delimiter=sep).writerows([('field','value'),('year',2025),*base.items(),(variant,val)])
        before=p.read_bytes()
        result=subprocess.run([sys.executable,str(runner),'--input',str(p),'--output',str(o),'--bridge',str(b),'--auto-reference-year','2025'],capture_output=True,text=True)
        if result.returncode==2:
          reject+=1; assert not o.exists() and not b.exists()
        elif result.returncode==0:
          status=json.loads(o.read_text())['automatic_reference']['status']
          if status=='HOLD':hold+=1
          elif status=='AUTO_REFERENCE':auto+=1
          else:raise AssertionError(status)
        else:raise AssertionError((result.stdout,result.stderr))
        assert p.read_bytes()==before and variant not in result.stdout+result.stderr
print(f'actual CLI contaminated keys: reject={reject} HOLD={hold} AUTO_REFERENCE={auto}')
