"""Synthetic geometry; candidate-only, never proof of actual residence."""
from unittest import TestCase, main
from municipality_hint import recipient_municipality_hint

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
    def test_missing_anchor(self):
        self.assertIsNone(recipient_municipality_hint(frame([(90,60,"京都府京都市")])[0:1]+frame([(90,60,"京都府京都市")])[2:]))

if __name__=="__main__": main(verbosity=2)
