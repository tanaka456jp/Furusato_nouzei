import json, subprocess, tempfile, sys
from pathlib import Path
from collections import Counter
reader=Path(sys.argv[1]).resolve()
base={'salary_gross':8800000,'salary_reference':6850000,'deductions_reference':2871190,'social_insurance':2183340,'income_tax_withheld':375800,'basic_reference':580000}
counts=Counter()
for key,val in {'life_old':16700,'spouse_eligibility_flag':1,'income_adjustment':50000,'mortgage_possible_credit':200000}.items():
    for bad in (key+' ', ' '+key, key+'"','"'+key,key+'\x1c',key[:2]+'\x1f'+key[2:]):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'case.json';o=p.with_name('result.json');b=p.with_name('bridge.tsv')
            p.write_text(json.dumps({'schema':'furusato-withholding/v1','year':2025,'fields':{**base,bad:val}}),encoding='utf-8')
            before=p.read_bytes()
            proc=subprocess.run([sys.executable,str(reader),'--input',str(p),'--output',str(o),'--bridge',str(b),'--auto-reference-year','2025'],capture_output=True,text=True)
            assert p.read_bytes()==before
            if proc.returncode==2:
                assert not o.exists() and not b.exists()
                counts['reject']+=1
            elif proc.returncode==0:
                result=json.loads(o.read_text())
                counts[result['automatic_reference']['status']]+=1
            else:raise AssertionError(proc)
print(dict(counts))
