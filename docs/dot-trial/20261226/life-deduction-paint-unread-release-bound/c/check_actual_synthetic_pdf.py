"""Produce all documents in temporary storage; uses only synthetic sources."""
from pathlib import Path
import tempfile, csv
import fitz
from batch_manual_edit import INPUT_COLUMNS, recalculate_file
from bulk_salary_only import all_page_rows, write_batch_bridge
from make_native_source_guard_fixture import make_pdf
with tempfile.TemporaryDirectory() as temp:
    root=Path(temp)
    make_pdf(root/'valid.pdf')
    with fitz.open(root/'valid.pdf') as source, fitz.open() as doc:
        doc.insert_pdf(source,from_page=0,to_page=0)
        doc.new_page(width=6200,height=3000) # intentionally unsupported OCR raster size
        doc.insert_pdf(source,from_page=1,to_page=1)
        doc.insert_pdf(source,from_page=0,to_page=0)
        doc.save(root/'mixed.pdf', garbage=3, deflate=True)
    rows=all_page_rows(root/'mixed.pdf',2026)
    print('synthetic pages',len(rows),'import',[(r['STATUS'],r['REASON']) for r in rows])
    assert [r['REASON'] for r in rows]==['AUTO_SOURCE_ASSUMPTION','PAGE_READ_ERROR','MORTGAGE_LIFE_PREMIUM_REVIEW','AUTO_SOURCE_ASSUMPTION']
    write_batch_bridge(rows,root/'initial.tsv')
    prior_guards=[r['EDIT_WARNINGS'] for r in rows]
    for n in (1,2):
        with (root/f'edit{n}').open('w',encoding='ascii',newline='') as f:
            w=csv.DictWriter(f,INPUT_COLUMNS,delimiter='\t',extrasaction='ignore'); w.writeheader(); w.writerows(rows)
        count=recalculate_file(root/f'edit{n}',root/f'out{n}')
        with (root/f'out{n}').open(encoding='ascii',newline='') as f: rows=list(csv.DictReader(f,delimiter='\t'))
        print('recalc',n,'rows',count,'column counts',[len(r) for r in rows],'statuses',[(r['STATUS'],r['REASON']) for r in rows])
        assert all(len(r)==55 for r in rows) and count==4
        assert [r['REASON'] for r in rows]==['EDIT_SCENARIO','EDIT_INPUT_REVIEW_REQUIRED','MORTGAGE_LIFE_PREMIUM_REVIEW','EDIT_SCENARIO']
        assert rows[0]['REFERENCE_LIMIT']==rows[3]['REFERENCE_LIMIT']!='' and rows[2]['REFERENCE_LIMIT']==rows[1]['REFERENCE_LIMIT']==''
        assert [r['EDIT_WARNINGS'] for r in rows]==prior_guards
    print('PASS: actual generated PDFium batch reader and no-op edits; Excel and private cards NOT_RUN.')
