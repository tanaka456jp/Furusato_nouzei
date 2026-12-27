"""Independent Calc evaluation of counter semantics. Sources synthetic; no macros or customer data."""
from pathlib import Path
from openpyxl import Workbook,load_workbook
from openpyxl.utils.cell import range_boundaries
import re,sys
here=Path(__file__).parent
# Independent fixture sheets encode the actual declared source regions, but are never opened by Excel/VBA.
vba=(here.parent/'candidate/vba/TaxLawUpdater.bas').read_text('utf8')
guard=vba.split('Private Function BatchCopyContainsPersonData()',1)[1].split('End Function',1)[0]
regions=re.findall(r'ThisWorkbook\.Worksheets\("([^"]+)"\)\.Range\("([^"]+)"\)',guard)
names=['一括計算一覧','一括入力修正','自動試算根拠']
fixtures=[('clean',None,None,None,0,0),('overview-page',0,'B105',100,1,1),
          ('overview-name',0,'A6','SYNTHETIC',0,1),('overview-zero',0,'V105',0,0,1),
          ('overview-trace',0,'X105','TRACE',0,1),('editor-name',1,'A6','NAME',0,1),
          ('editor-zero',1,'H6',0,0,1),('editor-last-col',1,'AI105',1000,0,1),
          ('editor-hidden',1,'G105','TEST',0,1),('report-identity',2,'B3','LABEL',0,1),
          ('report-merged-last',2,'B23','REFERENCE',0,1),('editor-empty-formula',1,'I44','=""',0,1),
          ('editor-error',1,'J33','=NA()',0,1),('editor-false',1,'K45',False,0,1),
          ('overview-err',0,'D67','#N/A',0,1),('report-zero',2,'B19',0,0,1)]
if sys.argv[-1]=='prepare':
    w=Workbook();out=w.active;out.title='readout'
    for i,(label,idx,addr,value,old,new) in enumerate(fixtures,1):
        local=[w.create_sheet('g%d_%d'%(i,j)) for j in range(3)]
        for row in range(6,106):
            # These are invariant formulas even in a zero-person workbook.
            local[0][f'W{row}']=f'=IF(ISNUMBER(V{row}),MAX(0,V{row}-2000),"")'
        for row in range(20,24):
            local[2].merge_cells(f'B{row}:D{row}')
        for j in range(3):local[j]['A1']='STATIC'
        if idx is not None:local[idx][addr]=value
        sheetref=lambda sheet,area:"'%s'!%s"%(local[names.index(sheet)].title,area)
        out.cell(i,1,label);out.cell(i,2,'=IF(COUNTA('+sheetref(names[0],'B6:B105')+')>0,1,0)')
        out.cell(i,3,'=IF(COUNTA('+','.join(sheetref(sh,area) for sh,area in regions)+')>0,1,0)')
    w.save(here/'in/probe.xlsx')
else:
    w=load_workbook(here/'out/probe.xlsx',data_only=True); out=w['readout']
    for i,(label,idx,addr,value,old,new) in enumerate(fixtures,1):
        got=[out.cell(i,2).value,out.cell(i,3).value];assert got==[old,new],(label,got,[old,new])
        print(label,old,new)
    print(f'Calc recalculated {len(fixtures)}/{len(fixtures)} matched; old false-allow=14, new=0 within named person-data regions; no Excel VBA or Windows.')
