from pathlib import Path
from tempfile import TemporaryDirectory
from collect_reader_notices import notice_matches_source
import hashlib,json
h='ac'*20;o='fb'*20
base=f'FurusatoDocumentReader.exe third-party notices\nSource HEAD: {h}\n\nSynthetic notice\n'
cases={
 'duplicate-same':'Source HEAD: '+h,'duplicate-conflict':'Source HEAD: '+o,'uppercase':'Source HEAD: '+h.upper(),
 'CRLF':'Source HEAD: '+o+'\r\n','multiple-lines':'Source HEAD: '+h+'\nSource HEAD: '+o,
 'unicode-separators':'pre\u2028Source HEAD: '+o+'\u2029end','VT':'pre\vSource HEAD: '+o+'\vpost',
 'prose':'The license refers to Source HEAD: '+o,'invalid_short':'Source HEAD: '+o[:-1],
 'trailing_space':'Source HEAD: '+o+' ','leading_indent':' Source HEAD: '+o,'ordinary_unicode':'合成本文です',
 'nonhex':'Source HEAD: '+('x'*40),'normal':'CPython and runtime license texts', 'header_like_prose':'Source HEAD: '+h+' is an example',
 }
expected={k:True for k in cases};expected.update({k:False for k in ('duplicate-same','duplicate-conflict','uppercase','CRLF','multiple-lines','unicode-separators','VT')})
with TemporaryDirectory() as td:
 p=Path(td)/'notice.txt'
 for k,s in cases.items():
  b=(base+s+'\n').encode();p.write_bytes(b);got=notice_matches_source(p,h,hashlib.sha256(b).hexdigest());assert p.read_bytes()==b
  print(k,got,expected[k])
