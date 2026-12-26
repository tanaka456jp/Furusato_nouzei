"""Synthetic addresses: public vocabulary, independent PDF writer, actual CLI."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import TestCase

from municipality_hint import (
    municipality_from_address, recipient_municipality_hint, encode_municipality_name)
from test_municipality_hint import words_for
from test_municipality_mixed_tokens import frame


def _hex(s):
    return ''.join('%04X' % ord(ch) for ch in s)


class ClosedMunicipalNames(TestCase):
    def test_native_json_tsv(self):
        import fitz
        from test_native_personal_relief import NativePersonalReliefMarks as F
        F.setUpClass()
        cases = [
            ('大阪府架空新市場通り', None),
            ('北海道余市郡架空町市場通り', None),
            ('東京都京都市架空', None),
            ('京都府宇治市架空新市場通り','宇治市'),
            ('愛知県名古屋市熱田区架空市場通り','名古屋市'),
        ]
        for addr, expected in cases:
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as tmp, fitz.open() as doc:
                root=Path(tmp); page=doc.new_page(width=595.28,height=841.89)
                for x,y,v,size,font in [(42,26,'令和８年分 給与所得の源泉徴収票',11,'fixture-cjk'),
                    (36,126,'住所又は居所',5,'fixture-cjk'),(72,126,'E01',5,'helv'),
                    (105,126,addr,7,'fixture-cjk'),(42,250,'支払金額所得控除の額の合計額源泉徴収税額',8,'fixture-cjk')]:
                    F._put(page,x,y,v,size,font)
                f=root/'synthetic.pdf'; f.write_bytes(doc.tobytes())
                report=root/'out.json'; table=root/'out.tsv'
                proc=subprocess.run([sys.executable,str(Path(__file__).with_name('withholding_reader.py')),
                       '--input',str(f),'--output',str(report),'--bridge',str(table)],
                       capture_output=True,check=False,timeout=20)
                self.assertEqual(proc.returncode,0)
                stdout=proc.stdout.decode(); self.assertNotIn(addr,stdout)
                raw=report.read_text(); parsed=json.loads(raw); t=table.read_text()
                self.assertNotIn('架空',raw); self.assertNotIn(_hex('架空'),t)
                if expected is None:
                    self.assertNotIn('municipality_hint',parsed)
                    self.assertNotIn('MUNI_NAME_HEX',t); self.assertNotIn('MUNI_CLASS',t)
                else:
                    self.assertEqual(parsed['municipality_hint']['name'],expected)
                    self.assertIn('MUNI_NAME_HEX\t'+_hex(expected)+'\n',t)

    def test_two_up_actual_sibling(self):
        import fitz
        from test_native_personal_relief import NativePersonalReliefMarks as F
        from withholding_reader import extract, write_bridge
        from bulk_salary_only import all_page_rows
        F.setUpClass()
        class Sheet(F):
            def _put(self,page,x,y,text,size=7,font='fixture-cjk'):
                if text=='東京都千代田区':
                    text='北海道余市郡架空町市場通り' if x<300 else '京都府宇治市架空通り'
                    size=7
                return F._put(page,x,y,text,size,font)
        s=Sheet()
        with fitz.open() as doc:
            p=doc.new_page(width=841.89,height=595.28)
            for x,n in [(0,'架空甲'),(418.1,'架空乙')]:
                s._grid(p,x,n); s._footer(p,x)
            with s._contents(doc) as f:
                first=extract(f,page_number=1); other=extract(f,page_number=2)
                self.assertNotIn('municipality_hint',first)
                self.assertEqual(other['municipality_hint']['name'],'宇治市')
                rows=all_page_rows(f,target_year=2026)
                self.assertEqual(rows[0]['EDIT_MUNI_CLASS'],'UNCERTAIN')
                self.assertEqual(rows[1]['EDIT_MUNI_CLASS'],'STANDARD')

    def test_two_up_disconnected_native_address_is_not_joined(self):
        import fitz
        from test_native_personal_relief import NativePersonalReliefMarks as F
        from withholding_reader import extract
        F.setUpClass()
        # Only the left recipient changes. The right recipient supplies a
        # positive control with identical data on all four generated PDFs.
        for x,y,accepted in [(93,53,True),(175,53,False),(92,57,False),(77,53,False)]:
            class Sheet(F):
                def _put(self,page,x0,y0,text,size=7,font='fixture-cjk'):
                    if text=='東京都千代田区' and x0<300:
                        F._put(page,71,53,'東京都',7)
                        return F._put(page,x,y,'町田市',7)
                    return F._put(page,x0,y0,text,size,font)
            s=Sheet()
            with self.subTest(x=x,y=y), fitz.open() as doc:
                p=doc.new_page(width=841.89,height=595.28)
                for side,n in [(0,'合成甲'),(418.1,'合成乙')]:
                    s._grid(p,side,n); s._footer(p,side)
                with s._contents(doc) as f:
                    expected={'name':'町田市','class':'STANDARD'} if accepted else None
                    self.assertEqual(extract(f,page_number=1).get('municipality_hint'),expected)
                    self.assertEqual(extract(f,page_number=2)['municipality_hint'],
                                     {'name':'千代田区','class':'STANDARD'})

    def test_unsupported_or_ambiguous_does_not_hide_second_address(self):
        for unknown in ('東京都架空新市場', '北海道余市郡架空町', '京都府町札架空町', '東京都大阪市'):
            self.assertIsNone(municipality_from_address(unknown))
            for parts in [[(90,60,unknown),(200,54,'京都府京都市')],[(90,54,'京都府京都市'),(200,60,unknown)]]:
                self.assertIsNone(recipient_municipality_hint(frame(parts)))
        for known in ('東京都港区','愛知県名古屋市','広島県廿日市市'):
            self.assertIsNotNone(recipient_municipality_hint(words_for(known)))

    def test_same_name_in_two_prefectures_does_not_collapse(self):
        # Both are real STANDARD cities, but they have different codes.
        for pref in ('東京都','広島県'):
            self.assertEqual(municipality_from_address(pref+'府中市架空町'),
                             {'name':'府中市','class':'STANDARD'})
        for p,q in (('東京都','広島県'),('広島県','東京都')):
            for parts in ([(90,50,p+'府中市'),(200,50,q+'府中市')],
                          [(90,50,p+'府中市'),(200,24,q),(226,27,'府中市')]):
                self.assertIsNone(recipient_municipality_hint(frame(parts)))

    def test_county_qualified_bare_and_ambiguous_sources(self):
        for addr,name in (
                ('北海道余市郡余市町架空市場','余市郡余市町'),
                ('北海道余市町架空市場','余市郡余市町'),
                ('北海道古宇郡泊村架空町','古宇郡泊村'),
                ('北海道国後郡泊村架空町','国後郡泊村'),
                ('京都府久御山町架空市場前','久世郡久御山町'),
                ('長野県軽井沢町架空市場','北佐久郡軽井沢町'),
                ('北海道余市郡仁木町架空市場','余市郡仁木町')):
            with self.subTest(name=name):
                h={'name':name,'class':'STANDARD'}
                self.assertEqual(municipality_from_address(addr),h)
                self.assertEqual(recipient_municipality_hint(words_for(addr)),h)
        for addr in ('北海道泊村架空町','北海道架空郡泊村','東京都架空市','京都府名古屋市'):
            self.assertIsNone(municipality_from_address(addr))
            self.assertIsNone(recipient_municipality_hint(words_for(addr)))
        for parts, expected in (
                ([(90,24,'北海道'),(116,28,'余市郡'),(145,21,'余市町')],{'name':'余市郡余市町','class':'STANDARD'}),
                ([(90,24,'北海道'),(116,28,'架空郡'),(145,21,'泊村')],None)):
            self.assertEqual(recipient_municipality_hint(frame(parts)),expected)

    def test_direct_bridge_never_emits_arbitrary_dictionary_values(self):
        from withholding_reader import write_bridge
        # Clone a real minimal extractor result so output schema validation is unchanged.
        from unittest.mock import patch
        from withholding_reader import extract
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'dummy.pdf'; f.write_bytes(b'synthetic')
            with patch('withholding_reader.document_content',return_value=('令和８年分',words_for('京都府宇治市'),'PDF_TEXT')):
                good=extract(f)
            for name,kls in [('架空新市','STANDARD'),('京都市','STANDARD'),('名古屋市','DESIGNATED'),('宇治市','SPECIAL')]:
                t=Path(d)/'bridge.tsv'; write_bridge(dict(good,municipality_hint={'name':name,'class':kls}),t)
                self.assertNotIn('MUNI_',t.read_text())
            with self.assertRaises(ValueError): encode_municipality_name('架空新市')
