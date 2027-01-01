from pathlib import Path
import textwrap,zipfile,xml.etree.ElementTree as ET,itertools,json
from openpyxl import Workbook,load_workbook
from openpyxl.styles import Font,PatternFill,Alignment,Protection
from openpyxl.worksheet.hyperlink import Hyperlink
from PIL import ImageFont
p=Path(__file__).parent;base=Path('furu-01-1535-ui')
ns={'s': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
r=[]
for lane in ['dedicated','formal','pr9']:
 data=[]
 for variant in ['base','candidate']:
  source=(base/variant/lane/'tools/build_workbook.py').read_text()
  lo=source.index('    editor.sheet_view.showGridLines = False');hi=source.index('    # Prepared per-person report sheet',lo)
  block=textwrap.dedent(source[lo:hi])
  wb=Workbook();editor=wb.active
  ns2=dict(globals(),editor=editor)
  exec(compile(block,str(base/variant/lane/'tools/build_workbook.py'),'exec'),ns2)
  dest=p/f'{lane}-{variant}.xlsx';wb.save(dest);wb.close()
  x=load_workbook(dest);ed=x.active
  assert ed.freeze_panes==('H6' if lane=='pr9' else 'D6') and ed.auto_filter.ref=='A5:AI105' and ed.row_dimensions[5].height==44 and ed.column_dimensions['F'].hidden and ed.column_dimensions['G'].hidden
  assert ed['AI5'].alignment.wrap_text and not ed['AI6'].protection.locked
  label=ed['AI5'].value;width=ed.column_dimensions['AI'].width;x.close()
  with zipfile.ZipFile(dest) as z:
   xml=ET.fromstring(z.read('xl/worksheets/sheet1.xml'))
   col=next(c for c in xml.find('s:cols',ns) if c.get('min')=='35' and c.get('max')=='35')
   old_width=col.attrib.pop('width')
   data.append((ET.tostring(xml),width,label))
  for dpi,mdw in itertools.product([96,120,144],[6,7,8]):
   scale=dpi/96;font=ImageFont.truetype('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',round(9*dpi/72))
   available=(width*mdw-14)*scale
   lines=1;segment=''
   for char in label:
    if segment and font.getlength(segment+char)>available:lines+=1;segment=char
    else:segment+=char
   pixel_height=sum(font.getmetrics())*lines
   fit=pixel_height<=44*dpi/72
   r.append({'lane':lane,'variant':variant,'width':width,'dpi':dpi,'mdw':mdw,'lines':lines,'font_height':pixel_height,'available_height':44*dpi/72,'fits_proxy':fit})
 assert data[0][0]==data[1][0] and data[0][1]==18 and data[1][1]==40 and data[0][2]==data[1][2]
print(len(r))
from collections import Counter
print(Counter((a['variant'],a['fits_proxy']) for a in r))
(p/'result.json').write_text(json.dumps(r,indent=2))
