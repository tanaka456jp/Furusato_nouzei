"""Synthetic geometry; candidate-only, never proof of actual residence."""
from unittest import TestCase, main
from municipality_hint import recipient_municipality_hint, municipality_from_address

def frame(parts):
    out=[(36,121,70,127,"住所又は居所"),(72,121,85,127,"E01")]
    out.extend((x,119,x+w,127,t) for x,w,t in parts)
    return out

class MixedAddressTests(TestCase):
    def test_complete_plus_conflicting_split(self):
        for direct,split in [
            ("京都府京都市",("大阪府","大阪市")),
            ("東京都港区",("愛知県","名古屋市")),
            ("愛知県名古屋市",("京都府","宇治市")),
            ("京都府宇治市",("京","都府","京都市")),
        ]:
            for split_before in (False,True):
                with self.subTest(direct=direct,split=split,split_before=split_before):
                    parts=[(90,60,direct)] + [(200+32*i,29,x) for i,x in enumerate(split)]
                    if split_before:
                        parts=[(90+32*i,29,x) for i,x in enumerate(split)]+[(245,60,direct)]
                    self.assertIsNone(recipient_municipality_hint(frame(parts)))

    def test_same_and_nonadjoining(self):
        expected={"name":"京都市","class":"DESIGNATED"}
        for parts in (
            [(90,60,"京都府京都市")],
            [(90,60,"京都府京都市"),(200,29,"京都府"),(232,29,"京都市")],
            [(90,60,"京都府京都市"),(200,29,"大阪府"),(245,29,"大阪市")],
            [(90,29,"京都府"),(122,29,"京都市")],
        ):
            self.assertEqual(recipient_municipality_hint(frame(parts)),expected)
    def test_short_city_prefix_is_superseded_only_within_same_start(self):
        for prefecture, prefix, complete in (
            ("三重県","四日市","四日市市"),
            ("広島県","廿日市","廿日市市"),
        ):
            with self.subTest(complete=complete):
                parts=[(90,60,prefecture+complete),(200,29,prefecture),
                       (232,29,prefix),(264,10,"市")]
                self.assertEqual(recipient_municipality_hint(frame(parts)),
                                 {"name":complete,"class":"STANDARD"})
                # Without the complete token keep the existing conservative
                # split-only result; do not widen the old candidate scope.
                self.assertIsNone(recipient_municipality_hint(frame(parts[1:])))

    def test_pdfium_mixed_token_entry(self):
        # Real native text objects: a gap of 3 or 4 points yields separate
        # PDFium words but remains within the established join threshold.
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import fitz, pypdfium2
        from test_native_personal_relief import NativePersonalReliefMarks as F
        from withholding_reader import extract, pdf_words, write_bridge
        F.setUpClass()
        for gap, conflict in ((3,True),(4,True),(6,False)):
            with self.subTest(gap=gap), TemporaryDirectory() as d, fitz.open() as doc:
                page=doc.new_page(width=595.28,height=841.89)
                for x,y,v,size,font in (
                    (42,26,"令和８年分 給与所得の源泉徴収票",11,"fixture-cjk"),
                    (36,126,"住所又は居所",5,"fixture-cjk"),
                    (72,126,"E01",5,"helv"),
                    (105,126,"京都府京都市",7,"fixture-cjk"),
                    (200,126,"大阪府",7,"fixture-cjk"),
                    (221+gap,126,"大阪市",7,"fixture-cjk"),
                ):
                    F._put(page,x,y,v,size,font)
                path=Path(d)/"synthetic.pdf"; path.write_bytes(doc.tobytes())
                with pypdfium2.PdfDocument(path) as pdf:
                    p=pdf[0]; tp=p.get_textpage()
                    try: words=pdf_words(tp,p.get_bbox()[3])
                    finally: tp.close(); p.close()
                self.assertTrue({"大阪府","大阪市","京都府京都市"}.issubset(w[4] for w in words))
                result=extract(path)
                self.assertEqual(result.get("municipality_hint"),None if conflict else
                                 {"name":"京都市","class":"DESIGNATED"})
                bridge=Path(d)/"bridge.tsv"; write_bridge(result,bridge)
                text=bridge.read_text(encoding="utf-8")
                self.assertNotIn("大阪府",text)
                self.assertNotIn("京都府",text)
                if conflict:
                    self.assertNotIn("MUNI_NAME_HEX",text)

    def test_known_privacy_risk_city_after_ward_or_county_town(self):
        for bad in ("東京都港区架空市場通り八番",
                    "京都府久世郡久御山町架空市場前八番"):
            with self.subTest(bad=bad):
                self.assertIsNone(municipality_from_address(bad))
                self.assertIsNone(recipient_municipality_hint(frame([(90,100,bad)])))
                self.assertIsNone(recipient_municipality_hint(frame([(90,100,bad),(220,60,"京都府京都市")])))
        for value,name in (("東京都東村山市架空町","東村山市"),("東京都町田市架空町","町田市"),
                           ("福島県郡山市架空町","郡山市")):
            self.assertEqual(municipality_from_address(value)["name"],name)

    def test_missing_anchor(self):
        self.assertIsNone(recipient_municipality_hint(frame([(90,60,"京都府京都市")])[0:1]+frame([(90,60,"京都府京都市")])[2:]))

if __name__=="__main__": main(verbosity=2)
