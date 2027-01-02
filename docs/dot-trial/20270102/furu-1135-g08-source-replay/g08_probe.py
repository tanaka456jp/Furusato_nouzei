from pathlib import Path
import tempfile,csv,sys,json
import fitz
from withholding_reader import extract
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
from bulk_salary_only import all_page_rows,write_batch_bridge,REPORT_COLUMNS

def build_pdf(path,cases):
    font=fitz.Font('cjk').buffer
    with fitz.open() as doc:
        for tax in cases:
            p=doc.new_page(width=595.28,height=841.89)
            p.insert_font(fontname='FixtureCJK',fontbuffer=font)
            p.insert_text((50,25),'令和８年分 給与所得の源泉徴収票',fontname='FixtureCJK',fontsize=11)
            for i,(code,value) in enumerate((('G04','7000000'),('G05','5200000'),('G06','1670000'),('G08',str(tax)),('G26','1000000'),('G46','670000'))):
                y=50+i*25
                p.insert_text((50,y),code,fontsize=11)
                p.insert_text((110,y),value,fontsize=11)
        doc.save(path)

def read(p):
    with p.open(encoding='ascii',newline='') as f:return list(csv.DictReader(f,delimiter='\t'))
def write(p,rows):
    with p.open('x',encoding='ascii',newline='') as f:
        w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter='\t',lineterminator='\n')
        w.writeheader();w.writerows([{k:r[k] for k in INPUT_COLUMNS} for r in rows])
def run():
    cs=[284300,284400,0,284200,1,284300]
    with tempfile.TemporaryDirectory(prefix='g08-source-') as d:
        d=Path(d); p=d/'test.pdf'; build_pdf(p,cs)
        imp=all_page_rows(p,2026); tsv=d/'imp.tsv';write_batch_bridge(imp,tsv);rows=read(tsv)
        def compact(x):return [x['STATUS'],x['REASON'],x['REFERENCE_LIMIT'],x['SOURCE_TAX'],x['EDIT_WARNINGS']]
        out=[]
        for i in range(len(cs)):out.append([cs[i],compact(rows[i]),extract(p,page_number=i+1)['warnings']])
        for n in range(2):
            e=d/f'edit{n}.tsv';o=d/f'out{n}.tsv';write(e,rows);recalculate_file(e,o);rows=read(o)
            for i in range(len(cs)):out[i].append(compact(rows[i]))
        return out
if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False))
