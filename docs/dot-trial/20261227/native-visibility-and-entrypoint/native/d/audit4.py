from pathlib import Path
import re,sys,hashlib
def lines(f):return Path('v4'+f+'/readout.log').read_text().splitlines()
base=lines('base'); widgets=lines('widget'); kern=lines('kern')[1:]; restore=lines('restore')[1:]
assert (len(base),len(widgets),len(kern),len(restore))==(33,30,12,2)
numbers={'0/income_tax_withheld':'41300','1/basic_reference':'1040000','0/income_adjustment':'0'}
for l in base:
 sel,v=l.split(' ')[:2];val=numbers[sel];status=('HOLD' if (v in ('annotation','split-hidden','offclip','cover','gray239') or
  (v.startswith('bar') and ('basic_reference' in sel or v.endswith(':0.42') and 'withheld' in sel))) else 'PROVISIONAL')
 assert ('warn=True target=HOLD,' in l and 'v=None ' in l) if status=='HOLD' else ('warn=False target=PROVISIONAL,34000' in l and 'v='+val+' ' in l), l
 assert 'sib=PROVISIONAL,34000 unchanged=True' in l,l
for l in widgets:
 assert 'sib=PROVISIONAL,34000 unchanged=True' in l,l
 assert ('ink(<220)=0 min=255; v=None warn=True target=HOLD' in l) if ' widget ' in l else 'warn=False target=PROVISIONAL,34000' in l,l
for l in kern:
 assert 'sib=PROVISIONAL,34000 unchanged=True' in l
 if any('kern'+v in l for v in ('375','485')): assert 'v=None warn=True target=HOLD' in l
 elif any('kern'+v in l for v in ('550','556')): assert 'v=4130 warn=False target=HOLD' in l
 else: assert 'v=41300 warn=False target=PROVISIONAL,34000' in l
for l in restore:
 assert "'HOLD', '', 'PAGE_READ_ERROR'" in l and "'PROVISIONAL', 34000" in l and 'file_identical True' in l
print('Native Linux independent behavioral comparisons:',len(base),len(widgets),len(kern),len(restore))
for key in ('base','widget','kern','restore'):
 p=Path('v4'+key+'/readout.log')
 print(str(p),hashlib.sha256(p.read_bytes()).hexdigest())
