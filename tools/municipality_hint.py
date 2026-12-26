"""Conservative municipality *candidate* from the recipient's printed address.

Only the municipality name/class is exported, never the street address or
employer's location. A candidate is NOT proof of residence on 1 January of
the year after the selected income year. Excel requires explicit confirmation.
Only native-text PDF G01 address fields are eligible; OCR never auto-selects.
"""
import re
from municipality_names import MUNICIPAL_ENTRIES

PREFECTURES = (
    "北海道", "東京都", "京都府", "大阪府",
    "青森県", "岩手県", "宮城県", "秋田県", "山形県", "福島県",
    "茨城県", "栃木県", "群馬県", "埼玉県", "千葉県", "神奈川県",
    "新潟県", "富山県", "石川県", "福井県", "山梨県", "長野県",
    "岐阜県", "静岡県", "愛知県", "三重県", "滋賀県", "兵庫県",
    "奈良県", "和歌山県", "鳥取県", "島根県", "岡山県", "広島県",
    "山口県", "徳島県", "香川県", "愛媛県", "高知県",
    "福岡県", "佐賀県", "長崎県", "熊本県", "大分県",
    "宮崎県", "鹿児島県", "沖縄県",
)
DESIGNATED_CITIES = frozenset({
    "札幌市", "仙台市", "さいたま市", "千葉市", "横浜市", "川崎市",
    "相模原市", "新潟市", "静岡市", "浜松市", "名古屋市", "京都市",
    "大阪市", "堺市", "神戸市", "岡山市", "広島市", "北九州市",
    "福岡市", "熊本市",
})
# Nagoya has a special 7.7% local income tax rate in 2026: not the
# standard 8% designated-city calculation.
NONSTANDARD_CITIES = frozenset({"名古屋市"})
CHARS = r"[一-龯々ヶぁ-んァ-ン]"
CITY = re.compile(rf"({CHARS}{{1,16}}?市)(?!市)")
TOWN = re.compile(rf"((?:{CHARS}{{1,12}}郡)?{CHARS}{{1,12}}?[区町村])")


# Closed, bundled public vocabulary. Never copy a substring from the PDF
# to a municipal output field, and never look up a private address online.
_PREFIXES = {pref: {} for pref in PREFECTURES}
for _pref, _prefix, _canonical in MUNICIPAL_ENTRIES:
    if (_pref not in _PREFIXES or not _prefix or not _canonical or
            _prefix in _PREFIXES[_pref] and _PREFIXES[_pref][_prefix] != _canonical):
        raise ValueError("INVALID_MUNICIPALITY_MASTER")
    _PREFIXES[_pref][_prefix] = _canonical
_KNOWN_NAMES = frozenset(v for mapping in _PREFIXES.values() for v in mapping.values())


def _class(name):
    if name in NONSTANDARD_CITIES:
        return "SPECIAL"
    return "DESIGNATED" if name in DESIGNATED_CITIES else "STANDARD"


def canonical_municipality_hint(hint):
    # Validate both fields before either one reaches the TSV.
    if type(hint) is not dict:
        return None
    name = hint.get("name")
    if type(name) is str and name in _KNOWN_NAMES and hint.get("class") == _class(name):
        return {"name": name, "class": _class(name)}
    return None


def _ambiguous_city_prefix(text):
    """Reject two known privacy-risk shapes; not a municipal master."""
    compact = re.sub(r"[\s　]", "", text or "")
    for pref in PREFECTURES:
        if compact.startswith(pref):
            city = CITY.match(compact[len(pref):])
            if city:
                stem = city.group(1)[:-1]
                # A ward or county-locality boundary before the chosen 市
                # can mean the rest is a street name, not municipal text.
                # Keep legitimate city names such as 郡山市 and 東村山市.
                return ("区" in stem or
                        bool(re.search(r".郡.+[町村]", stem)))
            break
    return False


def municipality_from_address(text):
    """Return name + tax-rate *class*, no address, or None if ambiguous."""
    if _ambiguous_city_prefix(text):
        return None
    compact = re.sub(r"[\s　]", "", text or "")
    for pref, mapping in _PREFIXES.items():
        if not compact.startswith(pref):
            continue
        rest = compact[len(pref):]
        if any(next_pref in rest for next_pref in PREFECTURES):
            return None
        possible = {name for prefix, name in mapping.items() if rest.startswith(prefix)}
        if len(possible) == 1:
            name = next(iter(possible))
            return {"name": name, "class": _class(name)}
        break
    return None


def recipient_municipality_hint(words):
    """Require upper-left NTA G01 + recipient-address label/geometry.

    Both the anchor and label must exist; employer address lower on the page,
    names, dependents and other printed dates cannot be misread as residence.
    """
    if not words:
        return None
    labels = [w for w in words if "住所又は居所" in w[4]
              and 0 <= w[0] <= 110 and 75 <= w[1] <= 190]
    if len(labels) != 1:
        return None
    label = labels[0]
    y_center = (label[1] + label[3]) / 2
    # Current NTA forms use E01 at the recipient address; G01 is the
    # invalidation flag. Keep the old upper-form anchor for legacy layouts.
    if not any((w[4] == "E01" and label[2]-2 <= w[0] <= 125
                and abs((w[1]+w[3])/2-y_center) <= 9) or
               (w[4] == "G01" and 0 <= w[0] <= 100 and 65 <= w[1] <= 155)
               for w in words):
        return None
    # Limit to the *same line* and directly adjoining recipient column.
    tokens = [w for w in words if w is not label
              and label[2] + 2 <= w[0] <= 350
              and abs((w[1] + w[3]) / 2 - y_center) <= 9
              and "住所" not in w[4]]
    tokens.sort(key=lambda w: w[0])
    # Treat every adjacent possible prefecture start independently. An
    # unrecognized address with place text vetoes a parallel known one.
    # A detached prefecture alone is insufficient evidence of a locality.
    direct_exists = any(municipality_from_address(w[4]) for w in tokens)
    guesses = set()
    for i, token in enumerate(tokens):
        group = token[4]
        candidates = set()
        unresolved = False
        partial_city = False
        for j in range(i, min(i + 4, len(tokens))):
            if j != i:
                if (tokens[j][0] - tokens[j-1][2] > 5 or
                        tokens[j][4].startswith(PREFECTURES)):
                    break
                group += tokens[j][4]
            compact = re.sub(r"[\s　]", "", group)
            pref = next((p for p in PREFECTURES if compact.startswith(p)), None)
            if pref is None:
                continue
            rest = compact[len(pref):]
            if _ambiguous_city_prefix(compact) or any(p in rest for p in PREFECTURES):
                return None
            candidate = municipality_from_address(compact)
            if candidate:
                # 同名の市町村が別都道府県に存在する。表示名・税率区分だけで
                # 競合を同一票とみなさず、都道府県つきで照合する。
                candidates.add((pref, candidate["name"], candidate["class"]))
            elif rest:
                unresolved = True
                if CITY.fullmatch(rest):
                    partial_city = True
        if not candidates and unresolved:
            return None
        if not direct_exists and candidates and partial_city:
            # Preserve ambiguity policy for split-only 四日市 + 市 etc.
            return None
        guesses.update(candidates)
    if len(guesses) != 1:
        return None
    _, name, category = next(iter(guesses))
    return {"name": name, "class": category}


def encode_municipality_name(name):
    """ASCII-only bridge encoding; source address must never cross."""
    if type(name) is not str or name not in _KNOWN_NAMES or not 1 <= len(name) <= 16 or any(
        ord(c) > 0xFFFF or ord(c) < 0x3000 for c in name
    ):
        raise ValueError("INVALID_MUNICIPALITY_NAME")
    return "".join(f"{ord(ch):04X}" for ch in name)
