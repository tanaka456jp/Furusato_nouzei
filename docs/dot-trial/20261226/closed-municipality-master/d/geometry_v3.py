from pathlib import Path
import sys,tempfile,os
T=Path(__file__).resolve().parents[1]/'b/candidate/tools';sys.path.insert(0,str(T))
import fitz
from test_native_personal_relief import NativePersonalReliefMarks as F
from withholding_reader import extract,write_bridge
F.setUpClass()
cases=[('direct',[(0,0,'京都府京都市')],'京都市'),
       ('adjacent',[(0,0,'京都府'),(21,0,'京都市')],'京都市'),
       ('near_2pt',[(0,0,'京都府'),(23,0,'京都市')],'京都市'),
       ('separate_11pt',[(0,0,'京都府'),(32,0,'京都市')],None),
       ('overlap_7pt',[(0,0,'京都府'),(14,0,'京都市')],None),
       ('wide',[(0,0,'京都府'),(80,0,'京都市')],None),
       ('wide_reverse_objects',[(80,0,'京都市'),(0,0,'京都府')],None),
       ('other_same',[(0,0,'東京都府中市'),(87,0,'広島県府中市')],None),
       ('other',[(0,0,'京都府京都市'),(86,0,'東京都町田市')],None),
       ('unknown',[(0,0,'東京都町田市'),(86,0,'北海道架空市')],None),
       ('two_baselines',[(0,0,'京都府'),(21,-4,'京都市')],None),
       ('ambiguous',[(0,0,'北海道泊村')],None),
       ('confirmed',[(0,0,'北海道国後郡泊村')],'国後郡泊村')]
def run():
  with tempfile.TemporaryDirectory() as d:
    files=0; records=[]
    class Sheet(F):
      def _put(self,page,x,y,text,size=7,font='fixture-cjk'):
        if text=='東京都千代田区':
            if self.target==(1 if x<300 else 2):
                for a,b,t in self.parts:F._put(page,x+a,y+b,t,7,font)
                return
            text='愛知県名古屋市熱田区'
            size=7
        return F._put(page,x,y,text,size,font)
    for name,parts,want in cases:
      for target in (1,2):
        s=Sheet();s.target=target;s.parts=parts
        with fitz.open() as doc:
          p=doc.new_page(width=841.89,height=595.28)
          for x in (0,418.1):s._grid(p,x,'架空氏');s._footer(p,x)
          f=Path(d)/'fixture.pdf';f.write_bytes(doc.tobytes())
        rep=extract(f,page_number=target); other=extract(f,page_number=3-target)
        value=(rep.get('municipality_hint') or {}).get('name'); ov=other.get('municipality_hint');assert ov=={'name':'名古屋市','class':'SPECIAL'},(name,target,ov)
        tab=Path(d)/'out.tsv';write_bridge(rep,tab)
        assert ('MUNI_NAME_HEX' in tab.read_text())==bool(value)
        print(name,target,repr(value),'want',repr(want),flush=True)
        records.append((name,target,want,value))
    print('checks',len(records),'want/actual matched',sum(a==b for _,_,a,b in records))
if __name__=='__main__':run()
