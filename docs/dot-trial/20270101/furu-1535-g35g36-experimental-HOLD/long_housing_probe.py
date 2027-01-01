"""Actual synthetic PDFium/TSV differential for G35/G36 long identifiers."""
import csv, hashlib, json, sys
from pathlib import Path
from tempfile import TemporaryDirectory
import fitz
from withholding_reader import extract
from batch_manual_edit import INPUT_COLUMNS, recalculate_file
from bulk_salary_only import all_page_rows,write_batch_bridge,REPORT_COLUMNS

def build(path):
    cases=[]
    for tag,value in [('G35','1'),('G36','300000')]:
        for suffix in ['ABC','ABCDE','aBcDe']:
            long=tag+suffix
            cases.extend([(tag,'LEFT-'+suffix,[(15,long),(85,tag),(150,value)],[],True),
                          (tag,'RIGHT-BEFORE-'+suffix,[(50,tag),(90,long),(165,value)],[],True),
                          (tag,'RIGHT-AFTER-'+suffix,[(50,tag),(110,value),(180,long)],[],True)])
        cases.extend([(tag,'SOLE-LONG',[(50,tag+'ABC'),(110,value)],[],None),
                      (tag,'REMOTE-SAME-ROW',[(50,tag),(110,value),(390,tag+'ABC')],[],False),
                      (tag,'REMARKS-OTHER-ROW',[(50,tag),(110,value)],[(300,550,'摘要'),(360,550,tag+'ABC'),(450,550,'123')],False),
                      (tag,'REMARKS-NEAR-OTHER-ROW',[(50,tag),(110,value)],[(50,50+(7 if tag=='G35' else 8)*25+14,tag+'ABC')],False),
                      (tag,'FORM-FENCE',[(50,tag),(110,value),(165,'N99'),(210,tag+'ABC')],[],False),
                      (tag,'ORDINARY',[(50,tag),(110,value)],[],False),
                      (tag,'ORDINARY-UNIT',[(50,tag),(110,value),(180,'回' if tag=='G35' else '円')],[],False)])
    font=fitz.Font('cjk').buffer
    with fitz.open() as doc:
        for tag,name,tokens,extra,expected in cases:
            p=doc.new_page(width=595.28,height=841.89)
            p.insert_font(fontname='FixtureCJK',fontbuffer=font)
            def put(x,y,s):
                p.insert_text((x,y),s,fontsize=11,fontname='helv' if s.isascii() else 'FixtureCJK')
            put(50,25,'令和８年分 給与所得の源泉徴収票')
            values=[('G04','7000000'),('G05','5200000'),('G06','1670000'),('G08','0'),
                    ('G26','1000000'),('G46','670000'),('G29','278500'),('G35','1'),('G36','300000')]
            for i,(code,val) in enumerate(values):
                y=50+i*25
                for x,t in tokens if code==tag else [(50,code),(110,val)]:put(x,y,t)
            put(50,280,'1回目 N01 令和6年1月1日')
            for x,y,t in extra:put(x,y,t)
        doc.save(path)
    return cases

def read(path):
    with path.open(encoding='ascii',newline='') as f:return list(csv.DictReader(f,delimiter='\t'))
def record(case,source,row):
    field='mortgage_claim_count' if case[0]=='G35' else 'mortgage_possible_credit'
    return dict(tag=case[0],name=case[1],expected=case[4],field=source['fields'].get(field),
                warnings=source['warnings'],status=row['STATUS'],limit=row['REFERENCE_LIMIT'],edit_warnings=row['EDIT_WARNINGS'],row=row)
def main(out):
    with TemporaryDirectory(prefix='long-housing-') as d:
        d=Path(d);path=d/'synthetic.pdf';cases=build(path)
        sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
        before=sha(path)
        source=[extract(path,page_number=i) for i in range(1,len(cases)+1)]
        rows=all_page_rows(path,2026);p=d/'initial.tsv';write_batch_bridge(rows,p);first=read(p)
        assert len(first)==len(cases)
        result=[dict(initial=record(case,obs,row),rounds=[]) for case,obs,row in zip(cases,source,first)]
        for r in range(2):
            src=d/f'edit{r}.tsv';dst=d/f'result{r}.tsv'
            with src.open('x',encoding='ascii',newline='') as file:
                writer=csv.DictWriter(file,fieldnames=INPUT_COLUMNS,delimiter='\t',lineterminator='\n')
                writer.writeheader();writer.writerows([{k:row[k] for k in INPUT_COLUMNS} for row in first])
            snap=sha(src);assert recalculate_file(src,dst)==len(cases);assert sha(src)==snap
            first=read(dst)
            for item,row in zip(result,first):
                item['rounds'].append(dict(status=row['STATUS'],limit=row['REFERENCE_LIMIT'],edit_warnings=row['EDIT_WARNINGS'],row=row))
        assert sha(path)==before
        Path(out).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
        for item in result:
            i=item['initial'];print(i['tag'],i['name'],i['status'],i['limit'],i['warnings'],[x['status'] for x in item['rounds']])
if __name__=='__main__':main(sys.argv[1])
