"""Anonymous only: E03 name privacy and recipient binding regression."""
import unittest
from pathlib import Path
from recipient_name import from_e03, encode, decode, validate_name, UNREADABLE

def synthetic(name="山田 太郎", header=True, label=True):
    out = [(282,108,320,114,"支払を受ける者")] if header else []
    if label:
        out.append((47,154,59,160,"氏名"))
    out += [(77,154,88,160,"E03"),(89,153,168,160,name),
            (334,154,358,160,"代表取締役"),
            (47,542,59,548,"氏名"),(89,542,160,548,"佐藤 花子")]
    return out

class NameTests(unittest.TestCase):
    def test_e03_anchored_not_dependents_or_employer(self):
        self.assertEqual(from_e03(synthetic()), "山田 太郎")
        self.assertEqual(from_e03(synthetic("JOHN SMITH")), "JOHN SMITH")
        self.assertIsNone(from_e03(synthetic(header=False)))
        self.assertIsNone(from_e03(synthetic(label=False)))
        self.assertIsNone(from_e03([w for w in synthetic() if w[4]!="E03"]))
    def test_split_surname_and_given_name_native_text_gap(self):
        words = synthetic()
        words[3] = (89,153,111,160,"山田")
        words.insert(4,(122,153,144,160,"太郎"))
        self.assertEqual(from_e03(words),"山田 太郎")

    def test_name_lane_rejects_overlapping_or_crossing_words(self):
        # Two individually plausible words may be independent overlay objects.
        base = synthetic()
        for fragment in ((92,153,170,160,"別名"),(167,153,200,160,"別名"),
                         (310,153,331,160,"別名"),(169,153,169,160,"別名"),
                         (169,155,180,155,"別名"),
                         (87,153,140,160,"別名"),(170,120,200,158,"別名"),
                         (170,153,200,160,"氏名")):
            self.assertIsNone(from_e03(base+[fragment]))
        shifted=synthetic()
        shifted[3]=(89,161,168,166,"山田 太郎")
        shifted.append((92,162,170,180,"別名"))
        self.assertIsNone(from_e03(shifted))
        # Slight coordinate inflation between native word boxes is not a large overlap.
        words = synthetic()
        words[3]=(89,153,111,160,"山田")
        words.insert(4,(110.75,153,145,160,"太郎"))
        self.assertEqual(from_e03(words),"山田太郎")

    def test_edge_whitespace_is_not_silently_erased(self):
        for ch in ("\n","\r","\t","\v","\f","\u0085","\u00a0","\u2028","\u2029"):
            for value in (ch+"山田 太郎","山田 太郎"+ch):
                self.assertIsNone(validate_name(value))
                with self.assertRaises(ValueError):
                    encode(value)
        self.assertEqual(validate_name("  \u3000山田 太郎\u3000 "),"山田 太郎")

    def test_formula_and_address_injection_rejected(self):
        for s in ("=HYPERLINK(1)", "+cmd", "@HACK", "123456789",
                  "山田\n太郎", "山田\t太郎", "A1/B2", "", UNREADABLE):
            self.assertIsNone(validate_name(s))
    def test_hex_carries_no_plain_name(self):
        sample="山田 太郎"
        wire=encode(sample)
        self.assertEqual(decode(wire),sample)
        self.assertNotIn(sample,wire)
        for s in ("000A","D800","0040","0061"*41,"ffff","0000"):
            with self.assertRaises(ValueError): decode(s)
        self.assertIsNone(decode(""))

    def test_vba_updater_decimal_long_suffix_round_trip(self):
        # PC1 VBE exported these numeric suffixes without '&', leaving a
        # persistent semantic diff after VBAUpdater imports TaxLawUpdater.
        source = (Path(__file__).resolve().parents[1] / "vba" /
                  "TaxLawUpdater.bas").read_text(encoding="utf-8")
        self.assertIn("cp >= 13312 And cp <= 40959", source)
        self.assertNotIn("13312&", source)
        self.assertNotIn("40959&", source)

if __name__=="__main__":
    unittest.main(verbosity=2)
