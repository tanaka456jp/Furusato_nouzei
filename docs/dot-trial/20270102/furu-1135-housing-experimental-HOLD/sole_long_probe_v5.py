"""Actual PDFium and TSV roundtrips of fictional housing-label geometry."""
import csv, hashlib, json, sys
from pathlib import Path
from tempfile import TemporaryDirectory
import fitz
from withholding_reader import extract
from batch_manual_edit import INPUT_COLUMNS, recalculate_file
from bulk_salary_only import REPORT_COLUMNS, all_page_rows,write_batch_bridge


def cases():
    for tag,credit,tax,occupancy in (
            ("G35","0","284300",False),
            ("G36","100000","182200",True),
            ("G36","0","284300",False)):
        value="2回" if tag=="G35" else "300000円"
        variants=[
            ("sole_long",[(50,0,tag+'ABC','black'),(135,0,value,'black')],[],True),
            ("sole_long_blank",[(50,0,tag+'ABCDE','black')],[],True),
            ("sole_long_case",[(50,0,tag+'aBcDe','black'),(135,0,value,'black')],[],True),
            ("same_row_remark",[(10,0,'摘要','black'),(50,0,tag+'ABC','black'),(135,0,value,'black')],[],False),
            ("same_row_remark_colon",[(5,0,'摘要：','black'),(50,0,tag+'ABC','black'),(135,0,value,'black')],[],False),
            ("same_row_form",[(10,0,'N99','black'),(50,0,tag+'ABC','black'),(135,0,value,'black')],[],False),
            ("remark_hidden",[(10,0,'摘要','white'),(50,0,tag+'ABC','black'),(135,0,value,'black')],[],True),
            ("remark_invisible",[(10,0,'摘要','invisible'),(50,0,tag+'ABC','black'),(135,0,value,'black')],[],True),
            ("remark_covered",[(10,0,'摘要','black'),(50,0,tag+'ABC','black'),(135,0,value,'black')],[(5,-13,39,2)],True),
            ("other_row_remark",[(10,14,'摘要','black'),(50,0,tag+'ABC','black'),(135,0,value,'black')],[],True),
            ("right_row_remark",[(50,0,tag+'ABC','black'),(135,0,value,'black'),(265,0,'摘要','black')],[],True),
            ("long_hidden",[(50,0,tag+'ABC','white'),(135,0,value,'black')],[],True),
            ("long_covered",[(50,0,tag+'ABC','black'),(135,0,value,'black')],[(47,-13,107,2)],True),
            ("far_long",[(320,0,tag+'ABC','black'),(420,0,value,'black')],[],False),
            ("off_row",[(50,14,tag+'ABC','black'),(135,14,value,'black')],[],False),
            ("no_label",[],[],False),
            ("ordinary_blank",[(50,0,tag,'black')],[],False),
            ("ordinary_explicit_zero",[(50,0,tag,'black'),(110,0,'0','black')],[],False),
        ]
        for name,tokens,covers,expected in variants:
            yield dict(tag=tag,credit=credit,tax=tax,occupancy=occupancy,name=name,
                       tokens=tokens,covers=covers,expected=expected)
        # Same-row caption too far left to establish ownership of the
        # aligned housing label. Contrast with a close visible caption.
        for name,left,expected in (("remote_caption_in_slot",5,True),
                                   ("near_caption_shifted_slot",182,False)):
            yield dict(tag=tag,credit=credit,tax=tax,occupancy=occupancy,name=name,
                       shift=170,tokens=[(left,0,'摘要','black'),(220,0,tag+'ABC','black'),
                                         (305,0,value,'black')],covers=[],expected=expected)



def build(path,cases):
    font=fitz.Font('cjk').buffer
    with fitz.open() as doc:
        for case in cases:
            p=doc.new_page(width=595.28,height=841.89)
            p.insert_font(fontname='FixtureCJK',fontbuffer=font)
            def put(x,y,s,appearance='black'):
                p.insert_text((x,y),s,fontsize=11,fontname='helv' if s.isascii() else 'FixtureCJK',
                              color=(1,1,1) if appearance=='white' else (0,0,0),
                              render_mode=3 if appearance=='invisible' else 0)
            put(50,25,'令和８年分 給与所得の源泉徴収票')
            rows=[('G04','7000000'),('G05','5200000'),('G06','1670000'),('G08',case['tax']),
                    ('G26','1000000'),('G46','670000'),('G29',case['credit']),
                    ('G35','1' if case['occupancy'] else '0'),
                    ('G36','0')]
            for i,(code,val) in enumerate(rows):
                y=50+i*25
                if code==case['tag']:
                    for x,dy,t,a in case['tokens']:put(x,y+dy,t,a)
                    for x0,dy0,x1,dy1 in case['covers']:
                        p.draw_rect(fitz.Rect(x0,y+dy0,x1,y+dy1),color=None,fill=(1,1,1),overlay=True)
                else:put(50+case.get('shift',0),y,code);put(110+case.get('shift',0),y,val)
            if case['occupancy']:
                put(50,280,'1回目 N01 令和6年1月1日')
        doc.save(path)


def read(path):
    with path.open(encoding='ascii',newline='') as f:return list(csv.DictReader(f,delimiter='\t'))


def main(out):
    with TemporaryDirectory(prefix='sole-long-housing-') as d:
        d=Path(d);path=d/'synthetic.pdf';matrix=list(cases());build(path,matrix)
        sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
        before=sha(path)
        source=[extract(path,page_number=i) for i in range(1,len(matrix)+1)]
        rows=all_page_rows(path,2026);first_path=d/'initial.tsv';write_batch_bridge(rows,first_path)
        data=read(first_path);assert len(data)==len(matrix)
        results=[]
        for case,obs,row in zip(matrix,source,data):
            field='mortgage_claim_count' if case['tag']=='G35' else 'mortgage_possible_credit'
            results.append(dict(case=case,field=obs['fields'].get(field),warnings=obs['warnings'],stages=[row]))
        for r in range(2):
            src=d/f'edit{r}.tsv';dst=d/f'result{r}.tsv'
            with src.open('x',encoding='ascii',newline='') as stream:
                writer=csv.DictWriter(stream,fieldnames=INPUT_COLUMNS,delimiter='\t',lineterminator='\n')
                writer.writeheader();writer.writerows([{k:row[k] for k in INPUT_COLUMNS} for row in data])
            snap=sha(src);assert recalculate_file(src,dst)==len(matrix);assert sha(src)==snap
            data=read(dst)
            for item,row in zip(results,data):item['stages'].append(row)
        assert sha(path)==before
        Path(out).write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n')
        for item in results:
            c=item['case'];row=item['stages'][0]
            print(c['tag'],c['credit'],c['name'],c['expected'],row['STATUS'],row['REFERENCE_LIMIT'],
                  '|'.join(item['warnings']),[x['STATUS'] for x in item['stages'][1:]])

if __name__=='__main__':main(sys.argv[1])
