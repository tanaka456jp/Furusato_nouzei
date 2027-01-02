"""Local-only withholding document reader. Does not transmit or retain identifiers."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import date
import csv
import json
import math
import os
import stat
from pathlib import Path
import re
import sys
import tempfile
import unicodedata
from municipality_hint import (recipient_municipality_hint, encode_municipality_name,
                               canonical_municipality_hint)
from recipient_name import from_e03, encode as encode_name

SUPPORTED = {".pdf",".png",".jpg",".jpeg",".webp",".tif",".tiff",".bmp",
             ".heic",".heif",".txt",".csv",".tsv",".json"}
CODE_MAP = {
    "G04":"salary_gross","G05":"salary_reference","G06":"deductions_reference",
    "G08":"income_tax_withheld","G26":"social_insurance",
    "G27":"life_deduction_reference","G28":"earthquake_deduction_reference",
    "G29":"mortgage_credit","G30":"life_new","G31":"life_old",
    "G32":"medical_care","G33":"annuity_new","G34":"annuity_old",
    "G35":"mortgage_claim_count","G36":"mortgage_possible_credit",
    "G09":"spouse_eligibility_flag",
    "G13":"spouse_deduction_reference",
    "G43":"spouse_income_reference",
    "G72":"special_relative_count", "G20":"under16_count",
    "G74":"special_relative_deduction_reference",
    "G45":"old_long_premium_reference",
    "G46":"basic_reference",
    "G47":"income_adjustment",
}
TEXT_MAP = {
    "支払金額":"salary_gross", "給与所得控除後の金額":"salary_reference",
    "所得控除の額の合計額":"deductions_reference",
    "源泉徴収税額":"income_tax_withheld", "社会保険料等の金額":"social_insurance",
    "新生命保険料":"life_new", "旧生命保険料":"life_old",
    "新個人年金保険料":"annuity_new", "旧個人年金保険料":"annuity_old",
    "介護医療保険料":"medical_care", "地震保険料の支払額":"earthquake_paid",
    "住宅借入金等特別控除の額":"mortgage_credit",
    "住宅借入金等特別控除可能額":"mortgage_possible_credit",
    "配偶者の合計所得":"spouse_income_reference",
    "基礎控除の額":"basic_reference",
    "所得金額調整控除額":"income_adjustment", "所得金額調整控除の額":"income_adjustment",
    "住宅借入金等特別控除適用数":"mortgage_claim_count",
    "住宅借入金等特別控除居住開始年":"mortgage_occupancy_year",
}
STRUCTURED_FIELDS = frozenset(CODE_MAP.values()) | frozenset(TEXT_MAP.values())
# Preserve recognized explicit family evidence on the narrow positive-G47
# structured route; a contradictory or malformed count must not disappear.
G47_FAMILY_FIELDS = frozenset({
    "dependent_general_count", "dependent_special_count",
    "dependent_elderly_count", "dependent_cohabiting_elderly_count",
    "under23_life_eligible_flag",
})
AMOUNT = re.compile(r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,12})$")
YEAR = re.compile(r"令和\s*([0-9０-９]{1,2})\s*年分")
DIGITS = str.maketrans("０１２３４５６７８９","0123456789")


# On structured text input, str.strip() must not erase record/unit separators.
STRUCTURED_INFO_SEPARATORS = "\x1c\x1d\x1e\x1f"
STRUCTURED_KEY_DELETE = str.maketrans("", "", STRUCTURED_INFO_SEPARATORS + '"')


def damaged_known_name(key, recognized):
    # Detection only: never repair a submitted identifier into a tax field.
    check = key.translate(STRUCTURED_KEY_DELETE).strip()
    return check != key and check in recognized


def number(value):
    raw = str(value).strip().translate(DIGITS).replace("，",",")
    if not AMOUNT.fullmatch(raw): return None
    v = int(raw.replace(",",""))
    return v if 0 <= v <= 10**12 else None


def reject_duplicate_json_members(pairs):
    """Never accept silent last-write-wins for user-supplied JSON tax fields."""
    result = {}
    for key, value in pairs:
        if key in result:
            # Constant error, to avoid logging identifiers supplied by users.
            raise ValueError("Duplicate JSON member")
        result[key] = value
    return result


def _year_candidates_by_geometry(words):
    """Read the L01 income-year header when embedded PDF text order is scrambled.

    Some government-style PDFs store amounts before headings, so the text
    stream contains an isolated "7", then "令和", then "L01 年分".  Geometry
    identifies their *printed* relationship.  Never use other Reiwa dates
    (housing occupancy, retirement, etc.) as the income year.
    """
    if not words:
        return set()

    def same_row(left, right, tolerance=12):
        return abs((left[1] + left[3] - right[1] - right[3]) / 2) <= tolerance

    found = set()
    # This is the top-left title field on the NTA source form, not G-code
    # amounts or a year elsewhere in the document.
    for label in words:
        if label[4] != "L01" or not (0 <= label[0] <= 250 and 0 <= label[1] <= 120):
            continue
        for era in words:
            if (era[4] != "令和" or not label[2] < era[0] < label[2] + 75
                    or not same_row(label, era)):
                continue
            for digit in words:
                if (not re.fullmatch(r"[0-9０-９]{1,2}", digit[4])
                        or not era[2] < digit[0] < era[2] + 75
                        or not same_row(era, digit)):
                    continue
                if any(tail[4] == "年分"
                       and digit[2] < tail[0] < digit[2] + 75
                       and same_row(digit, tail) for tail in words):
                    found.add(2018 + int(digit[4].translate(DIGITS)))
    return found


def _native_l01_year_agrees(words, detected):
    """An extracted L01 locator binds an approved year to its own printed cell.

    Veto only: never promote a new year. Other dates elsewhere on a native
    sheet cannot complete a blank, damaged or ambiguous L01 header.
    """
    headers = [w for w in words if w[4] == "L01"
               and 0 <= w[0] <= 250 and 0 <= w[1] <= 120]
    if not headers:
        return True  # Non-L01 form; preserve the existing route.
    if len(headers) != 1 or detected not in (2025, 2026):
        return False
    label = headers[0]
    # Reuse the existing row and inter-word gap limits; unlike the permissive
    # geometry fallback, do not jump over a damaged token in the year cell.
    def same_row(a, b):
        return abs((a[1]+a[3]-b[1]-b[3])/2) <= 12
    row = sorted((w for w in words if w is not label
                  and w[2] > label[0] and same_row(label, w)),
                 key=lambda w: (w[0], w[2]))
    expected = {"令和" + n + "年分" for n in
                (str(detected-2018), f"{detected-2018:02d}")}
    # The form title may share the last text token; accept only that exact
    # known title and never arbitrary adjoining text.
    known_complete = expected | {v+"給与所得の源泉徴収票" for v in expected}
    observed = ""
    previous = label
    for word in row[:5]:
        if not (previous[2] <= word[0] < previous[2]+75
                and same_row(previous, word)):
            return False
        token = word[4].translate(DIGITS)
        if not token:
            return False
        if observed and observed[-1].isdigit() and token[0].isdigit():
            return False  # Two separately printed year-number fragments.
        observed += token
        if observed in known_complete:
            # Refuse a second word whose box overlaps the final year token.
            return not any(w is not word and w[0] >= word[0]
                           and w[0] < word[2] for w in row)
        if not any(v.startswith(observed) for v in known_complete):
            return False
        previous = word
    return False


def detect_year(text, words=None):
    """Accept only one consistent source income year across text and layout."""
    found = {2018 + int(x.translate(DIGITS)) for x in YEAR.findall(text)}
    found.update(_year_candidates_by_geometry(words))
    return next(iter(found)) if len(found) == 1 else None


N01_REIWA_ANCHOR = re.compile(r"(?<![0-9０-９])[1１]回目\s*N01\s*令和\s*([0-9０-９]{1,2})(?![0-9０-９])")
N01_MONTH_DAY = re.compile(
    r"(?:\s*年\s*|\s+)([0-9０-９]{1,2})(?![0-9０-９])"
    r"(?:\s*月\s*|\s+)([0-9０-９]{1,2})(?![0-9０-９])"
)
N01_NUMBER = re.compile(r"[0-9０-９]{1,2}")


def extract_occupancy_year(text, words=None, *, with_flags=False):
    """Read an N01 year only when a complete Reiwa calendar date supports it."""
    seen_text_years, seen_geometry_years, valid_dates = set(), set(), set()
    invalid_date = False

    def record(year, month, day):
        nonlocal invalid_date
        year = 2018 + int(year.translate(DIGITS))
        try:
            value = date(year, int(month.translate(DIGITS)), int(day.translate(DIGITS)))
        except ValueError:
            invalid_date = True
            return
        if value < date(2019, 5, 1):
            invalid_date = True
            return
        valid_dates.add(value)

    for match in N01_REIWA_ANCHOR.finditer(text):
        era = match[1]
        seen_text_years.add(2018 + int(era.translate(DIGITS)))
        tail = N01_MONTH_DAY.match(text, match.end())
        if tail:
            record(era, tail[1], tail[2])

    words = words or []

    def same_row(a, b):
        return abs((a[1] + a[3] - b[1] - b[3]) / 2) <= 12

    def nearest_after(anchor, row):
        choices = sorted((word for word in words
                          if word[4].strip() and anchor[2] < word[0] < anchor[2] + 35
                          and same_row(row, word)),
                         key=lambda word: word[0])
        if not choices:
            return None, False
        if len(choices) > 1 and choices[1][0] <= choices[0][2]:
            return None, True  # Overlapping glyph boxes cannot be ordered safely.
        return choices[0], False

    def date_number(anchor, row, optional_unit=None):
        word, unclear = nearest_after(anchor, row)
        if word is not None and word[4] == optional_unit:
            word, unclear = nearest_after(word, row)
        if word is not None and not N01_NUMBER.fullmatch(word[4]):
            if word[4] in {"年", "月", "日"} or re.fullmatch(r"[GN][0-9]{2}", word[4]):
                return None, False  # Unfilled printed unit, or next form field; never cross it.
            return None, True  # Do not skip a garbled token to find a later digit.
        return word, unclear

    for label in words:
        if label[4] != "N01":
            continue
        era, _ = nearest_after(label, label)
        if era is None or era[4] != "令和":
            continue
        year, unclear = date_number(era, label)
        invalid_date |= unclear
        if year is None:
            continue
        seen_geometry_years.add(2018 + int(year[4].translate(DIGITS)))
        month, unclear_month = date_number(year, label, "年")
        day, unclear_day = date_number(month, label, "月") if month else (None, False)
        invalid_date |= unclear_month or unclear_day
        if day is not None:
            record(year[4], month[4], day[4])

    valid_years = {value.year for value in valid_dates}
    combined = seen_text_years | seen_geometry_years | valid_years
    flags = []
    if invalid_date:
        flags.append("UNSUPPORTED_N01_OCCUPANCY_DATE_INVALID")
    if len(combined) > 1:
        flags.append("CONFLICT_mortgage_occupancy_year")
    elif len(valid_dates) > 1:
        flags.append("CONFLICT_mortgage_occupancy_date")
    if (seen_text_years or seen_geometry_years) and not valid_years and not invalid_date:
        flags.append("UNSUPPORTED_N01_OCCUPANCY_DATE_INCOMPLETE")
    result = ({"mortgage_occupancy_year": next(iter(valid_years))}
              if len(valid_years) == 1 and not flags else {})
    return (result, flags) if with_flags else result


G26_FUSED = re.compile(r"G26[0-9０-９,，.． \t\-−－–—…?？*＊△▲(（¥￥円/／].*")


def _fused_g26_token(value):
    """Recognize a native G26 code joined to amount-like or damaged ink."""
    return G26_FUSED.fullmatch(value.strip()) is not None


def _fused_g46_token(value):
    # A code joined to a sign, digits or other non-label ink is not
    # independent evidence of an amount, but still bounds its neighbour.
    return re.fullmatch(r"G46[^A-Za-z].*", value.strip()) is not None


G20_UNPARSED = "UNSUPPORTED_G20_UNPARSED_COUNT"


def _native_count(value):
    # A count is not currency. Never interpret a grouped count or a sign.
    return number(value) if re.fullmatch(r"[0-9０-９]{1,12}", value) else None


def _fused_g20_token(value):
    # An amount or a single damaged letter attached to the count label is
    # not a standalone native code. Do not consume ordinary longer words.
    return re.fullmatch(r"G20(?:[^A-Za-z].*|[A-Za-z])", value.strip()) is not None


G46_UNPARSED = "UNSUPPORTED_G46_UNPARSED_AMOUNT"
G46_UNOBSERVED = "UNSUPPORTED_G46_UNOBSERVED_AMOUNT"
G47_UNPARSED = "UNSUPPORTED_G47_UNPARSED_AMOUNT"


def _fused_g47_token(value):
    # The native label must be a standalone token. Alphabetic OCR
    # disambiguation or damaged ink must not turn a printed value into
    # a supposedly absent optional field.
    text = value.strip()
    return text.startswith("G47") and len(text) > 3


_NATIVE_VALUE_SPAN = 125  # Existing rightward span of one code's value on a native page.


def _g47_requires_global_review(value):
    # Retain the earlier whole-page veto for a sign, number, question mark
    # or other non-Latin ink fused to G47. A single Latin letter (e.g. O/X)
    # is a damaged-code candidate, not an ordinary name or identifier.
    suffix = value.strip()[3:]
    return bool(suffix) and (len(suffix) == 1 or re.match(r"[A-Za-z]", suffix) is None)


def _g47_shares_ink_row(word, code, ink_rows):
    top, bottom = ink_rows.get(id(word), (word[1], word[3]))
    code_top, code_bottom = ink_rows.get(id(code), (code[1], code[3]))
    # Positive overlap in the rendered glyph bounds, not a midpoint distance.
    return max(top, code_top) < min(bottom, code_bottom)


def _native_fused_g47_anchors(words, exact, ink_rows=None):
    """Whole-page review for damaged codes; place ordinary words locally."""
    damaged = [word for word in words if _fused_g47_token(word[4])]
    locators = [code for code in exact if code[4] in {"G46", "G47", "G48"}]
    if not locators:
        # Unsupported layout: no independent neighbourhood witness.
        return {id(word) for word in damaged}
    ink_rows = ink_rows or {}
    bounded = {id(word) for word in damaged if _g47_requires_global_review(word[4])}
    left_priority = {"G46": 3, "G47": 2, "G45": 1}
    right_partner = {"G47", "G48"}
    for word in damaged:
        if id(word) in bounded:
            continue
        x = word[0]
        row = [code for code in exact if _g47_shares_ink_row(word, code, ink_rows)]
        # Equal x positions may be overlapping/ambiguous ink. Do not let
        # PDF text traversal order hide a possible G47 review witness.
        previous = max((c for c in row if c[0] <= x),
                       key=lambda c: (c[0], left_priority.get(c[4], 0), c[2]), default=None)
        following = min((c for c in row if c[0] > x),
                        key=lambda c: (c[0], c[4] not in right_partner), default=None)
        # A G46 label, its one value span, and the immediately following
        # G47 cell are local evidence. An intervening exact code owns its
        # cell; G48 and later cells are not evidence for G47.
        if (previous is not None
                and (previous[4] == "G46" and x <= previous[2] + 2 * _NATIVE_VALUE_SPAN
                     or previous[4] == "G47" and x <= previous[2] + _NATIVE_VALUE_SPAN)):
            bounded.add(id(word))
        elif (following is not None and following[4] in right_partner
              and following[0] - x <= _NATIVE_VALUE_SPAN
              and (previous is None or previous[4] in {"G45", "G46", "G47"})):
            bounded.add(id(word))
    return bounded


def _native_code_anchors(words, *, fused_g26_boundary, strict_native_g46, strict_native_g47,
                         native_g47_ink_rows=None, strict_native_g20=False):
    exact = [word for word in words if re.fullmatch(r"G[0-9]{2}", word[4])]
    fused_g47 = (_native_fused_g47_anchors(words, exact, native_g47_ink_rows)
                 if strict_native_g47 else set())
    exact_ids = {id(word) for word in exact}
    # Preserve word order and duplicate occurrences even when boxes/text match.
    return [word for word in words if id(word) in exact_ids or id(word) in fused_g47
            or fused_g26_boundary and _fused_g26_token(word[4])
            or strict_native_g46 and _fused_g46_token(word[4])
            or strict_native_g20 and _fused_g20_token(word[4])]


def _native_bounded_amount(code, words, anchors, *, unparsed, empty=None,
                           unit="円", bare_unit_blank=False, value_parser=number):
    # Unlike ordinary code lookup, inspect all native tokens in its bounded
    # cell: a surviving digit token cannot erase a sign or unknown ink.
    entries = sorted((w for w in words if _in_code_value_region(code, w, anchors)),
                     key=lambda w: w[0])
    if not entries:
        return None, empty
    # Preserve a separate trailing 円 label as a unit, never a missing value.
    if bare_unit_blank and len(entries) == 1 and entries[0][4] == unit:
        return None, empty
    if len(entries) == 2 and entries[1][4] == unit:
        entries.pop()
    value = value_parser(entries[0][4]) if len(entries) == 1 else None
    return (None, unparsed) if value is None else (value, None)


G08_UNPARSED = "UNSUPPORTED_G08_UNPARSED_AMOUNT"


def _native_g08_amount_veto(words, ink_rows, proposed):
    """Veto an incomplete native G08; never supply an inferred source tax."""
    # One attached Latin letter may be a damaged amount/tag, not ordinary
    # identifier text. Longer alphabetic names are deliberately not codes.
    g08 = [w for w in words if w[4] == "G08"
           or re.fullmatch(r"G08(?:[^A-Za-z].*|[A-Za-z])", w[4])]
    if not g08:
        return False
    if len(g08) != 1 or g08[0][4] != "G08":
        return True
    anchors = _native_code_anchors(words, fused_g26_boundary=True, strict_native_g46=True,
                                   strict_native_g47=True, native_g47_ink_rows=ink_rows,
                                   strict_native_g20=True)
    # N/E/L codes belong to other boxes; never borrow their numeric payload.
    anchors.extend(w for w in words if re.fullmatch(r"[NEL][0-9]{2}", w[4]))
    amount, flag = _native_bounded_amount(g08[0], words, anchors, unparsed=G08_UNPARSED)
    return flag is not None or (proposed is not None and amount != proposed)


# Exact printed two-digit codes are the only admitted identities. Short
# attached alphabetic fragments (e.g. a broken "G30AB") are veto evidence,
# not fields. Numeric continuations are ambiguous and never supply a
# premium; longer alphabetic names are outside this identifier grammar.
_LIFE_BOX = re.compile(r"(G27|G3[0-4])(?:[^A-Za-z].*|[A-Za-z]{1,2})?")


def _native_life_amount_veto(words, ink_rows, fields):
    """Review-only: never infer a premium from a printed fragment or an adjacent box."""
    groups = {}
    for word in words:
        match = _LIFE_BOX.fullmatch(word[4])
        if match:
            groups.setdefault(match[1], []).append(word)
    if not groups:
        return
    anchors = _native_code_anchors(words, fused_g26_boundary=True, strict_native_g46=True,
                                   strict_native_g47=True, native_g47_ink_rows=ink_rows,
                                   strict_native_g20=True)
    # Include non-amount form codes and damaged insurance tags as boundaries.
    anchors.extend(w for w in words if re.fullmatch(r"[NEL][0-9]{2}", w[4]))
    anchors.extend(w for tag, hits in groups.items() for w in hits if w[4] != tag)
    for tag, hits in groups.items():
        field, flag = CODE_MAP[tag], "UNSUPPORTED_" + tag + "_UNPARSED_AMOUNT"
        if len(hits) != 1 or hits[0][4] != tag:
            yield field, flag
            continue
        value, warning = _native_bounded_amount(hits[0], words, anchors,
                                                unparsed=flag, bare_unit_blank=True)
        if warning or value != fields.get(field):
            yield field, flag


def _plain_special_ink_page(page, text_page, words):
    # Only extend the existing admission grammar for a visibly printed zero.
    # Do not render an arbitrary-sized page, admit annotations, or infer a
    # positive deduction from a fused token. Never alter the evidence PDF.
    if not (any(w[4] in {"0人", "０人", "0円", "０円"} for w in words)
            or (any(w[4] == "G73" for w in words)
                and any(w[4] in {"N01", "E03", "E05", "L01"} for w in words))):
        return False
    from pypdfium2 import raw
    from two_up_withholding import _plain_terminal_ink
    width, height = page.get_size()
    return (0 < width <= 1200 and 0 < height <= 1200
            and raw.FPDFPage_GetAnnotCount(page) == 0
            and _plain_terminal_ink(page, text_page))


def _owns_joined_zero(code, words, anchors, unit):
    # All bounded tokens, not just numeric-looking ones. Both glyphs must
    # end inside the cell and the WHOLE pair must precede any next code.
    entries = [w for w in words if _in_code_value_region(code, w, anchors)]
    if len(entries) != 1 or entries[0][4] not in {"0" + unit, "０" + unit}:
        return False
    token = entries[0]
    return (token[2] <= code[2] + _NATIVE_VALUE_SPAN
            and not any(a is not code and (
                (a[0] <= code[0] < a[2] or code[0] <= a[0] < code[2])
                and max(a[1], code[1]) < min(a[3], code[3])
                or _next_native_code_on_row(code, a) and a[0] < token[2])
                for a in anchors))


def _g73_visible_fences(code, words, plain):
    # A neighbour can end G73's box, never supply a value. Use only a
    # separately printed, nonoverlapping, baseline-aligned code in a page
    # of verified ordinary ink. Clipped, fused, hidden or offset neighbours
    # cannot release an existing review. No source field is created here.
    if not plain:
        return []
    def midpoint(w):
        return (w[1] + w[3]) / 2
    return [a for a in words if a[4] in {"N01", "E03", "E05", "L01"}
            and code[2]+3 <= a[0] < a[2] <= code[2]+_NATIVE_VALUE_SPAN
            and abs(midpoint(a)-midpoint(code)) <= 1.5
            and not any(w is not a and w is not code
                        and max(w[0],a[0]-0.5) < min(w[2],a[2]+0.5)
                        and max(w[1],a[1]) < min(w[3],a[3]) for w in words)]


def _g73_nonprinting_boundary_veto(page, words):
    """A uniformly blank rendered G-code cannot fence off a visible candidate.

    This is a veto on the *existing* numeric/word ownership heuristic, not
    an OCR reader or an affirmative witness that every nonblank G is valid.
    No PDF state or input file is changed.
    """
    codes = [w for w in words if w[4] == "G73"]
    if len(codes) != 1:
        return False
    code = codes[0]
    others = [w for w in words if w is not code and
              re.fullmatch(r"(?:[GNEL][0-9]{2}|G(?:20|26|46|47|72|74)[^A-Za-z].*)", w[4])
              and _next_native_code_on_row(code, w) and code[2]+1 <= w[0] <= code[2]+_NATIVE_VALUE_SPAN]
    if not others:
        return False
    boundary = min(others, key=lambda w:w[0])
    if not re.fullmatch(r"G[0-9]{2}", boundary[4]):
        return False
    right = min([code[2]+_NATIVE_VALUE_SPAN]+[w[0] for w in others if w is not boundary])
    if not any(boundary[2]+1 <= w[0] < right and _in_code_value_region(code, w, [code])
               and w[4] not in {"0", "０", "人", "0人", "０人"} for w in words):
        return False
    width, height = page.get_size()
    if not (0 < width <= 1200 and 0 < height <= 1200 and page.get_rotation() == 0
            and all(abs(a-b)<0.01 for a,b in zip(page.get_bbox(), (0,0,width,height)))):
        return False
    scale = 2
    W, H = math.ceil(scale*width), math.ceil(scale*height)
    x,y,X,Y = (math.floor(boundary[0]*scale),math.floor(boundary[1]*scale),
                math.ceil(boundary[2]*scale),math.ceil(boundary[3]*scale))
    if not (0 <= x < X <= W and 0 <= y < Y <= H and 5 <= X-x <= 256 and 3 <= Y-y <= 96):
        return False
    # A matching ambiguous field is already identified. A rendering failure
    # cannot establish that the separating label was printed.
    try:
        bmp = page.render(scale=scale, crop=(x/scale,(H-Y)/scale,(W-X)/scale,y/scale),
                          grayscale=True, may_draw_forms=False)
        try:
            if (bmp.width,bmp.height) != (X-x,Y-y):
                return True
            with bmp.to_pil() as image, image.convert("L") as grey:
                dark, light = grey.getextrema()
            return light == dark
        finally:
            bmp.close()
    except (RuntimeError, OSError, ValueError, OverflowError, TypeError, AttributeError):
        return True


def _native_special_relative_veto(words, ink_rows, fields, *, plain_joined_zero=False):
    """An unreadable native special-relative box is not an absent deduction."""
    groups = {}
    for word in words:
        hit = re.fullmatch(r"(G72|G73|G74)(?:[^A-Za-z].*|[A-Za-z]{1,2})?", word[4])
        if hit:
            groups.setdefault(hit[1], []).append(word)
    if not groups:
        return
    anchors = _native_code_anchors(words, fused_g26_boundary=True, strict_native_g46=True,
                                   strict_native_g47=True, native_g47_ink_rows=ink_rows,
                                   strict_native_g20=True)
    g_anchors = list(anchors)
    anchors.extend(w for w in words if re.fullmatch(r"[NEL][0-9]{2}", w[4]))
    anchors.extend(w for tag, hits in groups.items() if tag != "G73" for w in hits if w[4] != tag)
    for tag, hits in groups.items():
        if tag == "G73":
            # Unlike G72/G74, this subordinate-payroll count is not a numeric
            # workbook input. Occupied, unreadable evidence must not silently
            # disappear. Only veto; never create an editable count/under-16 field.
            flag = "UNSUPPORTED_SPECIAL_RELATIVE_SUBORDINATE_COUNT"
            if len(hits) != 1 or hits[0][4] != tag:
                yield "special_relative_subordinate_count", flag
                continue
            code = hits[0]
            # Veto only. The legacy G73 warning is always retained, even if
            # an apparently adjacent cell might explain its positive count.
            # An arbitrary N/E/L marker cannot establish a tax-field boundary.
            own = g_anchors + _g73_visible_fences(code, words, plain_joined_zero)
            if plain_joined_zero and _owns_joined_zero(code, words, own, "人"):
                continue
            entries = sorted((w for w in words if _in_code_value_region(code, w, own)),
                             key=lambda w: w[0])
            if not entries or [w[4] for w in entries] == ["人"]:
                continue  # Blank optional cell or unit label alone, not evidence of zero.
            if len(entries) == 2 and entries[-1][4] == "人":
                entries = entries[:-1]
            if len(entries) != 1 or not re.fullmatch(r"[0０]", entries[0][4]):
                yield "special_relative_subordinate_count", flag
            continue
        field = CODE_MAP[tag]
        # Use an existing fixed diagnostic that survives manual no-edit replay.
        flag = "AMBIGUOUS_" + field
        if len(hits) != 1 or hits[0][4] != tag:
            yield field, flag
            continue
        unit = "人" if tag == "G72" else "円"
        if (plain_joined_zero and field not in fields
                and _owns_joined_zero(hits[0], words, anchors, unit)):
            # Exact printed zero, not zero substituted for a blank value.
            fields[field] = 0
            continue
        value, unreadable = _native_bounded_amount(hits[0], words, anchors,
                                     unparsed=flag, unit=unit,
                                     bare_unit_blank=True)
        if unreadable or value != fields.get(field):
            yield field, flag


def _in_code_value_region(code, word, anchors):
    if not code[2]+1 <= word[0] <= code[2]+_NATIVE_VALUE_SPAN:
        return False
    if abs((word[1]+word[3])/2 - (code[1]+code[3])/2) > 9:
        return False
    return not any(other[0] <= word[0] and _next_native_code_on_row(code, other)
                   for other in anchors)


def _next_native_code_on_row(code, other):
    return (other is not code and code[0] < other[0]
            and (abs(other[1]-code[1]) <= 9
                 or ((_fused_g26_token(other[4]) or _fused_g46_token(other[4])
                      or _fused_g47_token(other[4]) or _fused_g20_token(other[4]))
                     and abs((other[1]+other[3]-code[1]-code[3])/2) <= 9)))


UNASSIGNED_NATIVE_COUNT = "UNSUPPORTED_NATIVE_UNASSIGNED_COUNT"


_PERSON_UNIT_COUNT = re.compile(r"[0-9０-９]{1,12}[人名]")


def _orphan_count_ink(text):
    # Unit-suffixed native words are review evidence only. Never feed them
    # into the parser for a particular tax field.
    return (_PERSON_UNIT_COUNT.fullmatch(text) is not None
            or (n := _native_count(text)) is not None and n <= 99)


def _orphan_digit_box(text_page, word, glyph_indices):
    if _PERSON_UNIT_COUNT.fullmatch(word[4]):
        indices = glyph_indices.get(id(word))
        if indices and len(indices) == len(word[4]):
            # The right edge of the numeral may align with the column
            # while its attached 人/名 extends beyond that column.
            try:
                boxes = [text_page.get_charbox(i, loose=True) for i in indices[:-1]]
                if boxes and all(all(map(math.isfinite, b)) and b[0] < b[2] for b in boxes):
                    return min(b[0] for b in boxes), max(b[2] for b in boxes)
            except (ValueError, RuntimeError, OSError):
                pass
    return word[0], word[2]


def _has_orphan_count_in_native_column(words, anchors, may_be_obscured, digit_box):
    """Veto only: no unlabeled number ever supplies a field or a zero.

    A single-slip native form has no universal G20 rectangle. Recognise a
    repeated, locally aligned *value column*, not an assumed tax-form row.
    Three distinct scalar fields must independently witness the column and
    its row spacing. A standalone small number there with no identified
    owner is an input question, not evidence for a particular deduction.
    """
    from itertools import combinations
    from statistics import median

    def cy(word):
        return (word[1] + word[3]) / 2

    # These fields are single scalar amounts. Do not train the geometry on
    # a duplicate tag, multiple candidate values, family counts, or remarks.
    scalar = {"G04", "G05", "G06", "G08", "G26", "G46"}
    short = [w for w in words if _orphan_count_ink(w[4])]
    if not short:
        return False
    g20 = [a for a in anchors if a[4] == "G20" or _fused_g20_token(a[4])]
    if g20:
        if len(g20) != 1 or g20[0][4] != "G20":
            return False  # Existing strict G20 validation rejects these.
        code = g20[0]
        count, error = _native_bounded_amount(code, words, anchors,
                unparsed=G20_UNPARSED, unit="人", bare_unit_blank=True,
                value_parser=_native_count)
        if error or (count is not None and count > 30):
            return False  # Do not replace the original G20 error.
        if count is not None:
            # A unique bounded G20 reading owns its actual numeric token
            # only. A blank label, or even an explicit count elsewhere on
            # the page, cannot own a second unexplained numeric token.
            # Preserve genuinely observed values on a nonstandard column.
            own_word = next((w for w in short if _native_count(w[4]) == count
                             and _in_code_value_region(code, w, anchors)), None)
            short = [w for w in short if w is not own_word]
            if not short:
                return False
    numbers = [w for w in words if number(w[4]) is not None]
    witnesses = []
    for tag in sorted(scalar):
        tags = [a for a in anchors if a[4] == tag]
        if len(tags) != 1:
            continue
        a = tags[0]
        choices = [w for w in numbers if _in_code_value_region(a, w, anchors)]
        if len(choices) == 1:
            witnesses.append((a, choices[0]))

    # Keep at most C(6,3) witnessed strips; no extrapolation beyond two
    # local rows, and no fixture coordinates/page-level numeric heuristic.
    strips = []
    for group in combinations(sorted(witnesses, key=lambda pair: cy(pair[0])), 3):
        labels, values = zip(*group)
        ys = list(map(cy, labels))
        h = median(a[3] - a[1] for a in labels)
        tol = min(9, h / 2)
        p, q = ys[1] - ys[0], ys[2] - ys[1]
        if (min(p, q) < h or max(p, q) > 3*h or abs(p-q) > tol
                or max(a[0] for a in labels) - min(a[0] for a in labels) > tol):
            continue
        for edge in (0, 2):  # decimal tables may be left- or right-aligned
            xs = [v[edge] for v in values]
            if max(xs) - min(xs) <= tol:
                pitch = min(p, q)
                strips.append((edge, median(xs), ys[0]-2*pitch-tol,
                               ys[2]+2*pitch+tol, tol, median(a[0] for a in labels)))
    if not strips:
        return False

    # Explicit adjacent source codes, even non-calculated E/N fields, bound
    # their own values. A second number in a single cell is not assigned.
    other_codes = [w for w in words if re.fullmatch(r"[EN][0-9]{2}", w[4])]
    owners = anchors + other_codes
    numeric_evidence = numbers + [w for w in short if _PERSON_UNIT_COUNT.fullmatch(w[4])]
    for w in short:
        x0, x1 = digit_box(w)
        observed_edges = {0: (w[0], x0), 2: (w[2], x1)}
        matching_strips = [(tol, label_x) for edge, x, lo, hi, tol, label_x in strips
                           if lo <= cy(w) <= hi
                           and min(abs(p-x) for p in observed_edges[edge]) <= tol]
        if not matching_strips:
            continue
        rowowners = [a for a in owners if a[0] <= w[0] and abs(cy(a) - cy(w)) <= 9]
        if rowowners:
            a = max(rowowners, key=lambda entry: entry[0])
            # An unrelated field farther left can have a generic scalar
            # span reaching across into this unlabelled column. Mere
            # proximity is not confirmation of that field's ownership.
            # Require the owner to share a matching strip's observed
            # label column as well as its uniquely attributed value.
            if (_in_code_value_region(a, w, owners)
                    and any(abs(a[0]-label_x) <= tol
                            for tol, label_x in matching_strips)):
                nearest = [n for n in numeric_evidence if _in_code_value_region(a, n, owners)]
                if len(nearest) == 1 and not may_be_obscured([a, w]):
                    continue
        # The same small numeral can legitimately be a printed page number.
        # A page caption cannot own a count bearing a person unit (even
        # when that unit was emitted separately by the native extractor).
        has_person_unit = (_PERSON_UNIT_COUNT.fullmatch(w[4]) is not None
                           or any(t[4] in {"人", "名"} and
                                  0 <= t[0]-w[2] <= w[3]-w[1] and abs(cy(t)-cy(w)) <= 3
                                  for t in words))
        if not has_person_unit and any((t[4].casefold() in {"page", "p.", "ページ", "頁"} and
                0 <= w[0]-t[2] <= w[3]-w[1] or t[4] in {"ページ", "頁"} and
                0 <= t[0]-w[2] <= w[3]-w[1]) and abs(cy(t)-cy(w)) <= 3
               and not may_be_obscured([t, w]) for t in words):
            continue
        return True
    return False


def _lost_native_amount_flags(page, page_top, words, ink_rows):
    """Only a uniquely anchored native value lane can veto its own field.

    The object origin is a baseline, not the center of an extracted glyph.
    Use the code's own row band, rightward span and next same-row anchor.
    No dropped object can supply a sign, a digit, a zero, or a deduction.
    """
    from two_up_withholding import has_unavailable_native_text
    anchors = _native_code_anchors(words, fused_g26_boundary=True,
                                   strict_native_g46=True, strict_native_g47=True,
                                   native_g47_ink_rows=ink_rows, strict_native_g20=True)
    flags = []
    for tag, fused, flag in (("G46", _fused_g46_token, G46_UNPARSED),
                             ("G47", _fused_g47_token, G47_UNPARSED),
                             ("G20", _fused_g20_token, G20_UNPARSED)):
        hits = [w for w in anchors if w[4] == tag or fused(w[4])]
        if len(hits) != 1 or hits[0][4] != tag:
            continue  # Existing missing/duplicate/damaged-anchor rules are unchanged.
        code = hits[0]
        end = min((other[0] for other in anchors if _next_native_code_on_row(code, other)),
                  default=math.inf)
        left, right = code[2] + 1, min(end, math.nextafter(code[2] + _NATIVE_VALUE_SPAN, math.inf))
        if left >= right:
            continue
        bands = [(left, code[1], right, code[3])]
        # An accepted value can have another baseline within the same-row
        # tolerance. Its actual word band, not only the label, owns that value.
        accepted_words = (w for w in words if left <= w[0] < right
                          and abs(w[1]+w[3]-code[1]-code[3]) <= 18
                          and number(w[4]) is not None)
        first = next(accepted_words, None)
        if first is not None and next(accepted_words, None) is None:
            bands.append((left, first[1], right, first[3]))
        if has_unavailable_native_text(page, page_top, bands, amount_x_domain=(code[2], right)):
            flags.append(flag)
    return flags


def g26_has_unparsed_native_text(words):
    """An occupied native amount box must not fall back to a provisional zero."""
    anchors = [word for word in words if re.fullmatch(r"G[0-9]{2}", word[4])
               or _fused_g46_token(word[4])]
    return any(word[4].strip() not in {"", "円"}
               and number(word[4]) is None
               and _in_code_value_region(code, word, anchors)
               for code in anchors if code[4] == "G26" for word in words)


def _native_g09_flag_veto(words, ink_rows, proposed):
    """Unreadable native G09 is review evidence, not an omitted spouse flag."""
    codes = [w for w in words if w[4] == "G09"
             or re.fullmatch(r"G09(?:[^A-Za-z].*|[A-Za-z])", w[4])]
    if not codes:
        return False
    if len(codes) != 1 or codes[0][4] != "G09":
        return True
    code = codes[0]
    anchors = _native_code_anchors(words, fused_g26_boundary=True, strict_native_g46=True,
                                   strict_native_g47=True, native_g47_ink_rows=ink_rows,
                                   strict_native_g20=True)
    anchors.extend(w for w in words if re.fullmatch(r"[NEL][0-9]{2}", w[4]))
    entries = [w for w in words if _in_code_value_region(code, w, anchors)]
    if not entries:
        return proposed is not None
    if len(entries) != 1:
        return True
    text = entries[0][4].translate(DIGITS)
    return text not in ("0", "1") or number(text) != proposed


G29_UNPARSED = "UNSUPPORTED_G29_UNPARSED_AMOUNT"


def _native_optional_amount_veto(words, ink_rows, proposed, tag):
    """A partial or ambiguously owned optional amount is not a blank."""
    # A short damaged label or joined non-Latin amount-like token is veto
    # evidence only. Longer identifiers require separate geometry below.
    codes = [w for w in words if re.fullmatch(tag + r"(?:[^A-Za-z].*|[A-Za-z]{1,2})?", w[4])]
    # A longer ASCII suffix can be an ordinary identifier outside the form
    # cell. Recognize it only as local veto evidence, never as a tax-code anchor.
    long_tokens = [w for w in words if w not in codes and re.match(tag + r"[A-Za-z]", w[4])]
    if tag in ("G13", "G32", "G43"):
        # An optional spouse/premium tag in free text is not a form field.
        # Subject even short damaged tokens to the existing local row/column
        # corroboration; never turn them into values or use a global veto.
        long_tokens.extend(w for w in codes if w[4] != tag)
        codes = [w for w in codes if w[4] == tag]
    if not codes and not long_tokens:
        return False
    anchors = _native_code_anchors(words, fused_g26_boundary=True,
                                   strict_native_g46=True, strict_native_g47=True,
                                   native_g47_ink_rows=ink_rows, strict_native_g20=True)
    # Other exact form labels fence their own amounts, even if a generic
    # lookup did not recognize an N/E/L code as a numeric field.
    anchors.extend(w for w in words if re.fullmatch(r"[NEL][0-9]{2}", w[4]))
    def same_row(a, b):
        return abs(a[1]+a[3]-b[1]-b[3]) <= 18

    remarks = [w for w in words if re.fullmatch(
        r"(?:摘要(?:欄)?|\(摘要(?:欄)?\)):?",
        unicodedata.normalize("NFKC", w[4]))]
    if tag in ("G13", "G32", "G43") and remarks:
        # An exact-looking spouse/premium tag may be prose underneath an explicit remarks
        # heading. Ignore only a separate right-hand remarks column, outside
        # the amount lane of two observed left-column tags on distinct rows.
        # Never discard a printed numeric amount or infer one from a note.
        def separate_remarks(code):
            if any(number(w[4]) is not None and _in_code_value_region(code, w, anchors)
                   for w in words):
                return False
            peers = [a for a in anchors if re.fullmatch(r"G[0-9]{2}", a[4])
                     and a[4] != tag and not same_row(code, a)]
            for label in remarks:
                if not (same_row(code, label) and 0 <= code[0]-label[2] <= _NATIVE_VALUE_SPAN):
                    continue
                if any(label[0] < a[0] < code[0] and same_row(code, a) for a in anchors):
                    continue
                left = [a for a in peers if a[2]+_NATIVE_VALUE_SPAN < label[0]]
                # The form's regular left margin must itself be evidenced;
                # a solitary annotation cannot create a separate column.
                if left:
                    margin = min(a[0] for a in left)
                    rows = [a[1]+a[3] for a in left if a[0] <= margin+9]
                    if max(rows)-min(rows) > 18:
                        return True
            return False
        codes = [w for w in codes if not separate_remarks(w)]
    if codes and (len(codes) != 1 or codes[0][4] != tag):
        return True
    if not codes and not long_tokens:
        return False
    if codes:
        exact = codes[0]
        for token in long_tokens:
            # A declared remarks column outside the established amount lane
            # is a separate observation, even when on the same physical row.
            # Do not let a caption inside that lane erase a damaged amount cell.
            if any(exact[2]+_NATIVE_VALUE_SPAN < label[0] < token[0]
                   and same_row(exact, label) for label in remarks):
                continue
            # Allow either order around the existing amount cell; do not
            # steal a separate exact form field or a distant remarks identifier.
            left, right = sorted((exact, token), key=lambda w: w[0])
            if (same_row(exact, token)
                    and right[0]-left[2] <= 2*_NATIVE_VALUE_SPAN
                    and not any(left[0] < anchor[0] < right[0] and same_row(exact, anchor)
                                for anchor in anchors)):
                return True
    else:
        # Without an exact label, require an observed code column (two other
        # exact G labels on different rows, one nearby) and a numeric token
        # inside this damaged label's own bounded amount lane. No global
        # code-prefix search across free text or invented zero is permitted.
        for token in long_tokens:
            # A nearby preceding, nonoverlapping explicit remarks caption on
            # this row owns its own identifier; a distinct form label between
            # them prevents that exception. The geometry alone is review evidence.
            if any(0 <= token[0]-label[2] <= _NATIVE_VALUE_SPAN and same_row(token, label)
                   and not any(label[0] < anchor[0] < token[0] and same_row(token, anchor)
                               for anchor in anchors) for label in remarks):
                continue
            peers = [anchor for anchor in anchors if re.fullmatch(r"G[0-9]{2}", anchor[4])
                     and abs(anchor[0]-token[0]) <= 9 and not same_row(anchor, token)]
            centers = [anchor[1]+anchor[3] for anchor in peers]
            # A G32 or G43 amount may be fused into the code token itself, leaving
            # no separate numeric glyph to inspect. Veto only a leading
            # numeric/sign/question continuation in the observed code lane,
            # not a bare alphabetic identifier or a remote remarks token.
            fused_amount = (tag in ("G32", "G43") and
                            re.match(tag + r"[0-9０-９.,，+＋\-－−?？]", token[4]) is not None)
            if (len(centers) >= 2 and max(centers)-min(centers) > 18
                    and any(abs(anchor[1]+anchor[3]-token[1]-token[3]) <= 2*_NATIVE_VALUE_SPAN
                            for anchor in peers)
                    and (fused_amount or any((number(w[4]) is not None or
                             (tag in ("G13", "G32", "G43") and w[4] in {"?", "？"}))
                            and _in_code_value_region(token, w, anchors) for w in words))):
                return True
        return False
    entries = sorted((w for w in words if _in_code_value_region(codes[0], w, anchors)),
                     key=lambda w: w[0])
    if not entries or (len(entries) == 1 and entries[0][4] == "円"):
        return proposed is not None
    if len(entries) == 2 and entries[1][4] == "円":
        entries.pop()
    value = number(entries[0][4]) if len(entries) == 1 else None
    return value is None or value != proposed



def _native_g29_credit_veto(words, ink_rows, proposed):
    return _native_optional_amount_veto(words, ink_rows, proposed, "G29")

def extract_codes(words, *, fused_g26_boundary=False, strict_native_g46=False,
                  strict_native_g47=False, native_g47_ink_rows=None,
                  strict_native_g20=False):
    """A value must be a *single* numeric token right of its G-code in same row."""
    out, flags = {}, []
    anchors = _native_code_anchors(words, fused_g26_boundary=fused_g26_boundary,
                                   strict_native_g46=strict_native_g46,
                                   strict_native_g47=strict_native_g47,
                                   native_g47_ink_rows=native_g47_ink_rows,
                                   strict_native_g20=strict_native_g20)
    native_amount_anchors = []
    if strict_native_g20:
        counts = [code for code in anchors if code[4] == "G20" or _fused_g20_token(code[4])]
        native_amount_anchors.extend(counts)
        if len(counts) > 1 or (counts and counts[0][4] != "G20"):
            flags.append(G20_UNPARSED)
        elif counts:
            count, flag = _native_bounded_amount(counts[0], words, anchors,
                                      unparsed=G20_UNPARSED, unit="人", bare_unit_blank=True,
                                      value_parser=_native_count)
            if flag or (count is not None and count > 30):
                flags.append(G20_UNPARSED)
            elif count is not None:
                out["under16_count"] = count
    for enabled, tag, field, fused, unparsed, empty in (
            (strict_native_g46, "G46", "basic_reference", _fused_g46_token, G46_UNPARSED, G46_UNOBSERVED),
            (strict_native_g47, "G47", "income_adjustment", _fused_g47_token, G47_UNPARSED, None)):
        matching = [code for code in anchors if enabled and (code[4] == tag or fused(code[4]))]
        native_amount_anchors.extend(matching)
        if not matching:
            continue
        if len(matching) != 1 or matching[0][4] != tag:
            flags.append(unparsed)
            continue
        value, flag = _native_bounded_amount(matching[0], words, anchors,
                                             unparsed=unparsed, empty=empty)
        if flag:
            flags.append(flag)
        elif value is not None:
            out[field] = value
    nums = [w for w in words if number(w[4]) is not None]
    for code in anchors:
        if code in native_amount_anchors:
            continue
        # G73 is the secondary special-relative count, not the under-16 count.
        # G20 is the correct under-16 field in both attached form years.
        key = ("special_relative_subordinate_count" if code[4] == "G73"
               else CODE_MAP.get(code[4]))
        if key is None: continue
        choices = [word for word in nums if _in_code_value_region(code, word, anchors)]
        if len(choices)!=1:
            if len(choices)>1: flags.append("AMBIGUOUS_"+key)
            continue
        val=number(choices[0][4])
        if code[4] == "G73":
            if val > 0:
                flags.append("UNSUPPORTED_SPECIAL_RELATIVE_SUBORDINATE_COUNT")
            continue
        if key in out and out[key]!=val:
            flags.append("CONFLICT_"+key); out.pop(key,None)
        elif "CONFLICT_"+key not in flags: out[key]=val
    return out, flags


def _spouse_income_label_veto(text, proposed):
    """A separately printed G43 label can disprove, but never supply, its amount."""
    mismatch = False
    for row in text.splitlines():
        match = re.fullmatch(r"[ \u3000]*配偶者の合計所得[ \u3000]*[:：\t](.*)", row)
        if not match:
            continue
        payload = match[1].strip()
        if not payload or payload == "円":
            continue  # empty optional template caption; not an observed zero
        if payload.endswith("円"):
            payload = payload[:-1].strip()
        amount = number(payload)
        if amount is None:
            return "INVALID_LABELLED_spouse_income_reference"
        if amount != proposed and not (proposed is None and amount == 0):
            # With no coded amount, a printed zero alone is not positive
            # evidence of a missing amount, spouse or deduction.
            mismatch = True
    return "CONFLICT_spouse_income_reference" if mismatch else None



def _native_life_label_veto(text, label, proposed):
    """An independently printed exact life-premium subtype can only veto its code."""
    for row in text.splitlines():
        match = re.fullmatch(
            rf"[ \u3000]*{re.escape(label)}(?:の金額)?[ \u3000]*[:：\t](.*)", row)
        if not match:
            continue
        payload = match[1].strip(" \t\u3000")
        if not payload or payload == "円":
            continue  # a printed empty caption is not an observed amount
        if payload.endswith("円"):
            payload = payload[:-1].strip(" \t\u3000")
        numeric = payload.translate(DIGITS).replace("，", ",")
        amount = number(payload) if AMOUNT.fullmatch(numeric) else None
        if amount is None or (amount != proposed and
                              not (proposed is None and amount == 0)):
            return True
    return False


def _spouse_deduction_label_veto(text, proposed):
    """An explicit G13 amount label is independent conflicting evidence only."""
    mismatch = False
    for row in text.splitlines():
        match = re.fullmatch(
            r"[ \u3000]*配偶者(?:（特別）|\(特別\))控除の額[ \u3000]*[:：\t](.*)", row)
        if not match:
            continue
        payload = match[1].strip(" \t\u3000")
        if not payload or payload == "円":
            continue  # unused printed caption, not an observed amount
        if payload.endswith("円"):
            payload = payload[:-1].strip(" \t\u3000")
        numeric = payload.translate(DIGITS).replace("，", ",")
        amount = number(payload) if AMOUNT.fullmatch(numeric) else None
        if amount is None:
            return "INVALID_LABELLED_spouse_deduction_reference"
        if amount != proposed and not (proposed is None and amount == 0):
            mismatch = True
    return "CONFLICT_spouse_deduction_reference" if mismatch else None


def extract_labelled(text,with_flags=False):
    """Refuse invalid or conflicting labelled amounts before Excel crosscheck.

    Unrecognized labels are ignored. Recognized labels with unreadable
    numbers are never silently dropped just because the required salary
    fields happen to be present. Flags contain field codes, not source text.
    """
    result, flags = {}, []
    for row in text.splitlines():
        m=re.match(r"^\s*(.+?)\s*[:：\t]\s*(.*?)\s*$",row)
        if not m: continue
        field=TEXT_MAP.get(m.group(1).strip())
        if field is None: continue
        val=number(m.group(2))
        invalid="INVALID_LABELLED_"+field
        if val is None:
            result.pop(field,None)
            flags.append(invalid)
            continue
        if invalid in flags: continue
        conflict="CONFLICT_"+field
        if field in result and result[field]!=val:
            result.pop(field,None)
            flags.append(conflict)
        elif conflict not in flags:
            result[field]=val
    return (result,flags) if with_flags else result


def image_words(image, scale=1):
    try:
        import pytesseract
        from pytesseract import Output
        data=pytesseract.image_to_data(
            image,lang="jpn+eng",config="--psm 11",output_type=Output.DICT)
    except Exception as exc:
        raise RuntimeError("Japanese/English offline OCR is not installed") from exc
    words=[]
    for i,raw in enumerate(data["text"]):
        if not str(raw).strip(): continue
        x,y=float(data["left"][i])/scale,float(data["top"][i])/scale
        w,h=float(data["width"][i])/scale,float(data["height"][i])/scale
        words.append((x,y,x+w,y+h,str(raw).strip()))
    return " ".join(w[4] for w in words),words


class PdfBatchSnapshot:
    """One batch reads one bounded PDF image in memory, never a private copy.
    
    Load lazily at the first PDFium open. The count and all logical slip
    reads use the exact same immutable bytes, not a path reopened each time.
    Detect ordinary in-place writes while capturing; after capture, even a
    replaced or removed pathname cannot mix a new source into this batch.
    """
    LIMIT = 25 * 1024 * 1024

    def __init__(self, path):
        self.path = Path(path)
        self._data = None

    @staticmethod
    def _fingerprint(st):
        return (st.st_dev, st.st_ino, st.st_mode, st.st_size,
                st.st_mtime_ns, st.st_ctime_ns)

    def read(self):
        if self._data is not None:
            return self._data
        if self.path.suffix.lower() != ".pdf":
            raise ValueError("Expected a PDF")
        initial = self.path.stat()
        if not stat.S_ISREG(initial.st_mode) or not 0 < initial.st_size <= self.LIMIT:
            raise ValueError("Expected a regular PDF no larger than 25 MiB")
        # A normal-looking path can be replaced before open. Nonblocking
        # open on POSIX prevents a swapped FIFO from waiting for a writer.
        # Windows retains binary mode; ordinary regular reads remain blocking
        # file reads on both platforms.
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
        if os.name == "posix":
            flags |= os.O_NONBLOCK
        fd = os.open(self.path, flags)
        try:
            before = os.fstat(fd)
            if (not stat.S_ISREG(before.st_mode)
                    or not 0 < before.st_size <= self.LIMIT
                    or self._fingerprint(initial) != self._fingerprint(before)):
                raise ValueError("PDF changed during capture")
            # Validate the descriptor before even constructing its stream.
            # Keep descriptor ownership with this finally block.
            with os.fdopen(fd, "rb", closefd=False) as source:
                data = source.read(self.LIMIT + 1)
            after = os.fstat(fd)
            if (self._fingerprint(before) != self._fingerprint(after)
                    or not 0 < len(data) == before.st_size <= self.LIMIT):
                raise ValueError("PDF changed during capture")
        finally:
            os.close(fd)
        self._data = data
        return data


@contextmanager
def open_pdf(path):
    if isinstance(path, PdfBatchSnapshot):
        source = path.read()
    else:
        if path.suffix.lower()!=".pdf" or path.stat().st_size>25*1024*1024:
            raise ValueError("Expected a PDF no larger than 25 MiB")
        source = path
    try:
        import pypdfium2
    except ImportError as exc:
        raise RuntimeError("Local PDFium runtime unavailable") from exc
    document = pypdfium2.PdfDocument(source)
    try:
        if not 1 <= len(document) <= 100:
            raise ValueError("PDF must have 1 to 100 pages")
        yield document
    finally:
        document.close()


def pdf_slip_slots(doc):
    """Logical source indices: physical pages in order, left then right."""
    from two_up_withholding import detect
    slots = []
    previous_pair = False
    for index in range(len(doc)):
        page = doc[index]
        try:
            text_page = page.get_textpage()
            try:
                shifts = detect(page, text_page, terminal_after_pair=(
                    previous_pair and index == len(doc) - 1))
                previous_pair = shifts is not None and len(shifts) == 2
                slots.extend((index, shift) for shift in
                             (shifts if shifts is not None else (None,)))
            finally:
                text_page.close()
        finally:
            page.close()
    if not 1 <= len(slots) <= 100:
        raise ValueError("PDF must have 1 to 100 logical withholding slips")
    return slots


def pdf_page_count(path, *, pdf_snapshot=None):
    """Count logical slips; no source values or identifiers are returned."""
    if pdf_snapshot is not None and pdf_snapshot.path != Path(path):
        raise ValueError("PDF snapshot source mismatch")
    with open_pdf(pdf_snapshot if pdf_snapshot is not None else Path(path)) as doc:
        return len(pdf_slip_slots(doc))


def _unsafe_native_amount_glyphs(text_page, indices):
    # Loose boxes intentionally allow PDF words to join. Check the actual
    # ink boxes in text order before a numeric word can be G46 evidence.
    prior = None
    for index in indices:
        left, bottom, right, top = text_page.get_charbox(index)
        if (not all(map(math.isfinite, (left, bottom, right, top)))
                or left >= right or bottom >= top):
            return True
        if prior is not None:
            prev_left, prev_right = prior
            narrower = min(right - left, prev_right - prev_left)
            if left <= prev_left or prev_right - left > 0.35 * narrower:
                return True
        prior = (left, right)
    return False


def _unsafe_native_count_visibility(text_page, indices):
    # G20 is a count: do not accept a native numeric glyph that may be
    # extracted but is not visibly printed. This is a veto on the supported
    # ordinary print profile, not raster reconstruction or authenticity.
    try:
        from ctypes import byref, c_int, c_uint
        import pypdfium2.raw as raw
        for index in indices:
            left, bottom, right, top = text_page.get_charbox(index)
            matrix = raw.FS_MATRIX()
            if (not all(map(math.isfinite,(left,bottom,right,top)))
                    or right-left < 1.4 or top-bottom < 3.2
                    or not raw.FPDFText_GetMatrix(text_page, index, byref(matrix))
                    or not all(math.isfinite(v) for v in (matrix.a,matrix.b,matrix.c,matrix.d))
                    or matrix.a <= 0 or matrix.d <= 0
                    or abs(matrix.b) > .0001 or abs(matrix.c) > .0001):
                return True
            obj = raw.FPDFText_GetTextObject(text_page, index)
            if not obj:
                return True
            active, rgba = c_int(), [c_uint() for _ in range(4)]
            clip = raw.FPDFPageObj_GetClipPath(obj)
            if (not raw.FPDFPageObj_GetIsActive(obj, byref(active)) or not active.value
                    or raw.FPDFPageObj_CountMarks(obj) != 0
                    or raw.FPDFPageObj_HasTransparency(obj)
                    or (clip and raw.FPDFClipPath_CountPaths(clip) > 0)
                    or raw.FPDFTextObj_GetTextRenderMode(obj) != raw.FPDF_TEXTRENDERMODE_FILL
                    or not raw.FPDFPageObj_GetFillColor(obj, *(byref(c) for c in rgba))
                    or [c.value for c in rgba] != [0,0,0,255]):
                return True
        return False
    except (ValueError, RuntimeError, OSError, AttributeError):
        return True


def _native_g20_paint_veto(text_page, words, index_map, ink_rows):
    """Require the observed label and count to be ordinary, uncovered page text.

    A later active object intersecting the tight ink box is ambiguous even
    if it may not actually obscure the glyph. Earlier objects are not covers.
    Nested text, ambiguous ordering or unavailable geometry is not proof.
    """
    codes = _native_code_anchors(words, fused_g26_boundary=True, strict_native_g46=True,
                                 strict_native_g47=True, native_g47_ink_rows=ink_rows,
                                 strict_native_g20=True)
    anchors = [w for w in codes if w[4] == "G20" or _fused_g20_token(w[4])]
    if len(anchors) != 1 or anchors[0][4] != "G20":
        return False  # duplicate/fused anchors are rejected by extract_codes
    code = anchors[0]
    required = [code] + [w for w in words if _in_code_value_region(code, w, codes)
                         and (_native_count(w[4]) is not None or w[4] == "人")]
    return _native_word_paint_veto(text_page, required, index_map)


def _native_word_paint_veto(text_page, required, index_map):
    """Only ordinary native paint proves the cited label and figure are visible."""
    from ctypes import cast, c_void_p
    import pypdfium2.raw as raw
    try:
        from ctypes import byref, c_int
        if len(required) > 3:
            return True
        targets = []
        for word in required:
            indices = index_map.get(id(word))
            if not indices or _unsafe_native_count_visibility(text_page, indices):
                return True
            for i in indices:
                owner = cast(raw.FPDFText_GetTextObject(text_page, i), c_void_p).value
                targets.append((owner, text_page.get_charbox(i)))
        page = text_page.page
        if not 0 <= raw.FPDFPage_CountObjects(page) <= 20000:
            return True
        pending = {owner for owner, _ in targets}
        live = []
        for obj in page.get_objects(max_depth=1):
            key = cast(obj.raw, c_void_p).value
            if live:
                active = c_int()
                if not raw.FPDFPageObj_GetIsActive(obj, byref(active)):
                    return True
                if active.value:
                    l,b,r,t = obj.get_bounds()
                    if not all(map(math.isfinite,(l,b,r,t))) or l > r or b > t:
                        return True
                    if any(min(r,x1)>=max(l,x0) and min(t,y1)>=max(b,y0)
                           for x0,y0,x1,y1 in live):
                        return True
            if key in pending:
                pending.remove(key)
                live.extend(box for owner, box in targets if owner == key)
        if pending:
            return True
        # Annotations paint separately from the normal page display list.
        # Never treat a potentially covering annotation as proof of a value.
        n = raw.FPDFPage_GetAnnotCount(page)
        if not 0 <= n <= 2000:
            return True
        for i in range(n):
            annot = raw.FPDFPage_GetAnnot(page, i)
            if not annot:
                return True
            try:
                rect = raw.FS_RECTF()
                if not raw.FPDFAnnot_GetRect(annot, byref(rect)):
                    return True
                l,b,r,t = rect.left,rect.bottom,rect.right,rect.top
                if (not all(map(math.isfinite,(l,b,r,t))) or l > r or b > t
                        or any(min(r,x1)>=max(l,x0) and min(t,y1)>=max(b,y0)
                               for x0,y0,x1,y1 in live)):
                    return True
            finally:
                raw.FPDFPage_CloseAnnot(annot)
        return False
    except (ValueError, TypeError, RuntimeError, OSError, AttributeError):
        return True


def _has_unsafe_native_amount_word(words, unsafe_amount_words, tag, fused, native_g47_ink_rows):
    if not unsafe_amount_words:
        return False
    codes = _native_code_anchors(words, fused_g26_boundary=True,
                                 strict_native_g46=True, strict_native_g47=True,
                                 native_g47_ink_rows=native_g47_ink_rows, strict_native_g20=True)
    amounts = [w for w in codes if w[4] == tag or fused(w[4])]
    # Absent/ambiguous/fused anchors retain their existing independent guard.
    return (len(amounts) == 1 and amounts[0][4] == tag
            and any(_in_code_value_region(amounts[0], word, codes) for word in unsafe_amount_words))


def pdf_words(text_page, page_top, *, unsafe_amount_words=None, native_g47_ink_rows=None,
              count_word_indices=None, check_recipient=False):
    """Return word boxes in points from the page top for same-row matching."""
    from pypdfium2 import PdfiumError
    import pypdfium2.raw as pdfium

    words = []
    letters = []
    boxes = []

    indices = []

    def finish_word():
        if not letters:
            return
        word = (min(box[0] for box in boxes), min(box[1] for box in boxes),
                max(box[2] for box in boxes), max(box[3] for box in boxes),
                "".join(letters))
        words.append(word)
        if (native_g47_ink_rows is not None
                and (re.fullmatch(r"G[0-9]{2}", word[4]) or _fused_g47_token(word[4]))):
            # The suffix may use a different font. Measure just the three
            # code glyphs in PDFium's tight, rather than loose, ink boxes.
            try:
                spans = [text_page.get_charbox(index) for index in indices[:3]]
            except PdfiumError:
                spans = []  # The wider word geometry remains available.
            if len(spans) == 3 and all(all(map(math.isfinite, span))
                                      and span[1] < span[3] for span in spans):
                native_g47_ink_rows[id(word)] = (page_top - max(span[3] for span in spans),
                                                page_top - min(span[1] for span in spans))
        if (unsafe_amount_words is not None and number(word[4]) is not None
                and _unsafe_native_amount_glyphs(text_page, indices)):
            unsafe_amount_words.add(word)
        if (count_word_indices is not None and (word[4] in {"人", "ページ", "頁"}
                or word[4].casefold() in {"page", "p."} or re.fullmatch(r"[GEN][0-9]{2}", word[4])
                or _native_count(word[4]) is not None
                or _PERSON_UNIT_COUNT.fullmatch(word[4])
                or (check_recipient and word[1] < 230 and len(word[4]) <= 64))):
            count_word_indices[id(word)] = tuple(indices)
        letters.clear()
        boxes.clear()
        indices.clear()

    count = text_page.count_chars()
    if count < 0 or count > 100_000:
        raise ValueError("PDF text length outside supported range")
    for index in range(count):
        # PDFium's text string may omit or insert codepoints. Use its
        # character-array indices for both Unicode and geometry.
        code = pdfium.FPDFText_GetUnicode(text_page, index)
        if not code or code > 0x10FFFF:
            finish_word()
            continue
        char = chr(code)
        if char.isspace() or pdfium.FPDFText_IsGenerated(text_page, index) == 1:
            finish_word()
            continue
        left, bottom, right, top = text_page.get_charbox(index, loose=True)
        box = (left, page_top - top, right, page_top - bottom)
        if not all(math.isfinite(coord) for coord in box) or right <= left or top <= bottom:
            finish_word()
            continue
        if boxes:
            prev = boxes[-1]
            line_step = abs((box[1] + box[3] - prev[1] - prev[3]) / 2)
            height = min(box[3] - box[1], prev[3] - prev[1])
            if line_step > max(2, height / 2) or left - prev[2] > max(2, height / 2):
                finish_word()
        letters.append(char)
        boxes.append(box)
        if (unsafe_amount_words is not None or native_g47_ink_rows is not None
                or count_word_indices is not None):
            indices.append(index)
    finish_word()
    return words


def _compact_g26_token(value):
    return unicodedata.normalize("NFKC", value).strip()


_G26_INNER_MARKERS = ("内", "内書", "内書き", "(内)")
_G26_AMOUNT_CUE = re.compile(r"[0-9,.\-−–—…?*△▲(¥円/]")
_G26_FUSED_INNER = re.compile(r"(?:内書き?|内|\(内\))[ \t]*[0-9,.\-−–—…?*△▲¥円/]")


def _g26_upper_graphics_boxes(x0, x1, y0, y1, codes):
    # Do not assign marks from a distinct G-code row to this source field.
    # Keep only unowned slices of the otherwise plausible upper amount band.
    zones = [(x0, y0, x1, y1)]
    for code in codes:
        cy = (code[1] + code[3]) / 2
        owned_from_x = code[0] - 1
        updated = []
        for left, lo, right, hi in zones:
            overlap_lo, overlap_hi = max(lo, cy - 7), min(hi, cy + 7)
            if owned_from_x >= right or overlap_lo >= overlap_hi:
                updated.append((left, lo, right, hi))
                continue
            # Keep the unowned left part of the same row as well as its
            # top/bottom neighbours. A G27 to the right does not own G26.
            if owned_from_x > left:
                updated.append((left, overlap_lo, owned_from_x, overlap_hi))
            if lo < overlap_lo:
                updated.append((left, lo, right, overlap_lo))
            if overlap_hi < hi:
                updated.append((left, overlap_hi, right, hi))
        zones = updated
    return [(l, t, r, b) for l, t, r, b in zones if r - l >= 4 and b - t >= 4]


def _single_native_g26_review(words, glyphs, page, height):
    """A nearby upper number can veto; require its explicit "内" to transcribe it."""
    from two_up_withholding import (
        G26_INCLUDED_UNVERIFIED, _has_relief_graphics, g26_review_candidate,
        g26_strict_amount,
    )
    codes = [w for w in words if re.fullmatch(r"G[0-9]{2}", w[4])
             or _fused_g26_token(w[4]) or _fused_g46_token(w[4])]
    anchors = [w for w in codes if w[4] == "G26"]
    label_only = not anchors
    if label_only:
        # The existing label fallback also reads a native printed total
        # without G26. This route can veto a bridge value, but may not
        # diagnose separate source amounts from that looser label geometry.
        anchors = [w for w in words if re.fullmatch(
            r"社会保険料等の金額(?::[ \t]*[0-9,]*)?", _compact_g26_token(w[4]))]
        if not anchors:
            return None, None
        codes.extend(w for w in words if w in anchors or
                     _compact_g26_token(w[4]).rstrip(":") in TEXT_MAP)
    witnesses = []
    for code in anchors:
        cy = (code[1] + code[3]) / 2
        max_x = code[2] + 125
        value_left = (code[0] + (code[2] - code[0]) / 3 if label_only else code[2] + 5)
        nearby = [w for w in words if code[0] - 2 <= w[0] <= max_x]
        upper = [w for w in nearby if 8 <= cy - (w[1] + w[3]) / 2 <= 23]
        lower = [w for w in words if number(w[4]) is not None
                 and _in_code_value_region(code, w, codes)
                 and abs((w[1] + w[3]) / 2 - cy) <= 4]
        def other_code_owns(word):
            y = (word[1] + word[3]) / 2
            return any(other is not code and other[0] <= word[0]
                       and abs((other[1] + other[3]) / 2 - y) <= 4 for other in codes)
        below = [w for w in nearby if 8 <= (w[1] + w[3]) / 2 - cy <= 18]
        for possible in upper + below:
            if not other_code_owns(possible) and _G26_FUSED_INNER.match(_compact_g26_token(possible[4])):
                return G26_INCLUDED_UNVERIFIED, None
        # A standalone non-embedded CJK "内" may disappear from PDFium's
        # character array when no substitute font is available. The remaining
        # lower-band amount is evidence of ambiguity, never of its category,
        # a confirmed deduction or a zero. Exclude separately owned rows.
        if any(w[0] >= value_left and not other_code_owns(w)
               and _compact_g26_token(w[4]) not in ("千", "円")
               and _G26_AMOUNT_CUE.match(_compact_g26_token(w[4])) for w in below):
            return G26_INCLUDED_UNVERIFIED, None
        for marker in (w for w in below if _compact_g26_token(w[4]) in _G26_INNER_MARKERS):
            if other_code_owns(marker):
                continue
            y = (marker[1] + marker[3]) / 2
            if any(w[0] >= marker[2] and abs((w[1] + w[3]) / 2 - y) <= 4
                   and _G26_AMOUNT_CUE.match(_compact_g26_token(w[4]))
                   and not other_code_owns(w) for w in nearby):
                return G26_INCLUDED_UNVERIFIED, None  # inverted: never classify
        markers = [w for w in upper if _compact_g26_token(w[4]) in _G26_INNER_MARKERS
                   and not other_code_owns(w)]
        if not markers:
            for word in upper:
                # With no label, an isolated amount-like token above the
                # G26 value may be an inner amount, but cannot be classified.
                if (word[0] >= value_left and not other_code_owns(word)
                        and _G26_AMOUNT_CUE.match(_compact_g26_token(word[4]))):
                    return G26_INCLUDED_UNVERIFIED, None
            left = (max(value_left, lower[0][0] - 7)
                    if len(lower) == 1 and not label_only else value_left)
            right = min(max_x, lower[0][2] + 12) if len(lower) == 1 else max_x
            boxes = _g26_upper_graphics_boxes(left, right, cy - 23, cy - 8, codes)
            if boxes and _has_relief_graphics(page, height, boxes, short_horizontal_rule=35):
                return G26_INCLUDED_UNVERIFIED, None
            continue
        if len(markers) != 1:
            return G26_INCLUDED_UNVERIFIED, None
        marker = markers[0]
        row_y = (marker[1] + marker[3]) / 2
        row = [w for w in upper if abs((w[1] + w[3]) / 2 - row_y) <= 4]
        if any(w in codes for w in row):
            continue  # A separately marked G-code owns its own upper row.
        entered = [w for w in row if w != marker and w[4] not in ("円", "千")]
        bounds = (marker[2] + 1, row_y - 4, max_x, row_y + 4)
        graphics = _has_relief_graphics(page, height, [bounds], short_horizontal_rule=35)
        if not entered and not graphics:
            continue
        if (label_only or graphics or len(entered) != 1 or entered[0][0] < bounds[0]
                or entered[0][2] > bounds[2] or any(w[4] in ("円", "千") for w in row)):
            return G26_INCLUDED_UNVERIFIED, None
        if len(lower) != 1 or lower[0][2] > bounds[2]:
            return G26_INCLUDED_UNVERIFIED, None
        def amount(word):
            l, t, R, b, _ = word
            observed = [g for g in glyphs if l <= g[0] <= R and t <= g[1] <= b]
            value = number(word[4])
            return value if value is not None and g26_strict_amount(observed) == value else None
        witnesses.append(g26_review_candidate(amount(entered[0]), amount(lower[0])))
    if len(witnesses) == 1 and len(anchors) == 1:
        return witnesses[0]
    return (G26_INCLUDED_UNVERIFIED, None) if witnesses else (None, None)


def _native_e03_visible(text_page, required, word_indices):
    """Veto an opt-in positive E03 assignment unless its cited print contributed ink.

    Geometry, text and paint must refer to the same source glyphs. Only the
    present page is used; render-mode, paint-order or a nearby dark pixel
    alone cannot prove the named person. Never export this temporary index.
    """
    import pypdfium2.raw as raw
    from two_up_withholding import (_actual_amount_ink, _amount_paint_owner,
        _annotation_over_amounts, _plain_name_owner, _WitnessRestoreError)
    if not 4 <= len(required) <= 11 or sum(len(w[4]) for w in required) > 72:
        return False
    try:
        tp, page = text_page, text_page.page
        # Page boxes supplied by pdf_words use top-left coordinates.
        # Disallow overlapping annotations; no form actions are executed.
        height = page.get_height()
        if _annotation_over_amounts(page, height, [(str(i), *w[:4])
                for i, w in enumerate(required)], raw):
            return False
        direct = callable(getattr(raw, "FPDFText_GetTextObject", None))
        groups = []
        for w in required:
            indices = word_indices.get(id(w), ())
            if (len(indices) != len(w[4]) or not indices or
                    "".join(chr(raw.FPDFText_GetUnicode(tp, i)) for i in indices) != w[4]):
                return False
            cells = [(c, tp.get_charbox(i), _amount_paint_owner(tp, i, raw)
                      if direct else None, None) for c, i in zip(w[4], indices)]
            if any(not all(map(math.isfinite, b)) or not b[0] < b[2] or not b[1] < b[3]
                   for _, b, _, _ in cells):
                return False
            if _unsafe_native_amount_glyphs(tp, indices):
                return False
            groups.append(cells)
        fallbacks = [None] * len(groups)
        if not direct:
            # Genuine spaced family/given names may be separate parsed words
            # from one whole text object. The old-PDFium fallback must match
            # either every complete word owner or one complete name owner;
            # it may not invent a binding to a substring or borrow nearby ink.
            fallbacks = [_plain_name_owner(tp, cells, raw) for cells in groups]
            if len(groups) > 4 and not all(fallbacks[3:]):
                whole = _plain_name_owner(tp, [c for g in groups[3:] for c in g], raw)
                if not whole:
                    return False
                fallbacks[3:] = [whole] * (len(groups)-3)
        for cells, fallback in zip(groups, fallbacks):
            for _, box, owner, _ in cells:
                obj = owner if direct else fallback
                if not obj or not _actual_amount_ink(page, obj, [box], raw,
                        native_owner=True, single_e03=True):
                    return False
        return True
    except _WitnessRestoreError:
        raise  # Discard the in-memory page rather than emit a partial assignment.
    except (AttributeError, TypeError, ValueError, RuntimeError, OSError, OverflowError):
        return False


def pdf_content(path, page_number, *, pdf_snapshot=None, check_recipient=False):
    if pdf_snapshot is not None and pdf_snapshot.path != Path(path):
        raise ValueError("PDF snapshot source mismatch")
    with open_pdf(pdf_snapshot if pdf_snapshot is not None else path) as doc:
        slots = pdf_slip_slots(doc)
        multiple = len(slots) > 1
        if page_number is None and multiple:
            return "", [], "MULTIPAGE_REVIEW"
        if page_number is not None and (
                type(page_number) is not int or not 1 <= page_number <= len(slots)):
            raise ValueError("Selected withholding slip out of range")
        physical_index, shift = slots[(page_number or 1) - 1]
        page = doc[physical_index]
        try:
            text_page = page.get_textpage()
            try:
                if not 0 <= text_page.count_chars() <= 100_000:
                    raise ValueError("PDF text length outside supported range")
                if shift is not None:
                    from two_up_withholding import TerminalOrigin, _plain_terminal_ink, extract as extract_two_up
                    if isinstance(shift, TerminalOrigin) and not _plain_terminal_ink(page, text_page):
                        # Count known; scope/appearance of this person's source
                        # is not. Batch retains siblings and blanks this row.
                        raise ValueError("UNVERIFIED_TERMINAL_PRINT")
                    year, fields, name, flags, hint, g26_review = extract_two_up(page, text_page, shift)
                    return {"year": year, "fields": fields, "name": name,
                            "flags": flags, "municipality_hint": hint, "g26_review": g26_review}
                text = text_page.get_text_bounded()
                if len(text.strip()) >= 40:
                    from two_up_withholding import (
                        TITLE, compact, glyphs, native_form_scan_warnings,
                        personal_relief_flags, remarks_review_flags,
                    )
                    flags = native_form_scan_warnings(page, page.get_height())
                    g26 = (None, None)
                    unsafe_amount_words = set()
                    count_word_indices = {}
                    native_g47_ink_rows = {}
                    words = pdf_words(text_page, page.get_bbox()[3],
                                      unsafe_amount_words=unsafe_amount_words,
                                      native_g47_ink_rows=native_g47_ink_rows,
                                      count_word_indices=count_word_indices, check_recipient=check_recipient)
                    if _native_g20_paint_veto(text_page, words, count_word_indices, native_g47_ink_rows):
                        flags.append(G20_UNPARSED)
                    if TITLE in compact(text):
                        if _g73_nonprinting_boundary_veto(page, words):
                            flags.append("UNSUPPORTED_SPECIAL_RELATIVE_SUBORDINATE_COUNT")
                        codes = _native_code_anchors(words, fused_g26_boundary=True,
                            strict_native_g46=True, strict_native_g47=True, strict_native_g20=True,
                            native_g47_ink_rows=native_g47_ink_rows)
                        if _has_orphan_count_in_native_column(words, codes,
                                lambda group: _native_word_paint_veto(text_page, group, count_word_indices),
                                lambda w: _orphan_digit_box(text_page, w, count_word_indices)):
                            flags.append(UNASSIGNED_NATIVE_COUNT)
                        width, height = page.get_size()
                        remark_spaces = []
                        items = glyphs(text_page, height, remark_spaces=remark_spaces)
                        flags.extend(personal_relief_flags(items, height=height, page=page))
                        flags.extend(remarks_review_flags(
                            items + remark_spaces, height=height, width=width,
                            page=page))
                        g26 = _single_native_g26_review(words, items, page, height)
                    flags.extend(_lost_native_amount_flags(
                        page, page.get_bbox()[3], words, native_g47_ink_rows))
                    # Only recognized native boxes can acquire a generic warning.
                    for tag, fused, flag in (("G46", _fused_g46_token, G46_UNPARSED),
                                             ("G47", _fused_g47_token, G47_UNPARSED),
                                             ("G20", _fused_g20_token, G20_UNPARSED)):
                        if _has_unsafe_native_amount_word(words, unsafe_amount_words, tag, fused,
                                                         native_g47_ink_rows):
                            flags.append(flag)
                    recipient = None
                    if check_recipient:
                        required = []
                        candidate = from_e03(words, source_words=required)
                        if candidate and _native_e03_visible(text_page, required, count_word_indices):
                            recipient = candidate
                        elif candidate:
                            flags.append("UNSUPPORTED_MULTIFORM_RECIPIENT_REVIEW")
                    return (text, words, "PDF_PAGE_SELECTED" if multiple else "PDF_TEXT",
                            flags, g26, native_g47_ink_rows, recipient,
                            _plain_special_ink_page(page, text_page, words))
            finally:
                text_page.close()
            scale = 2
            width, height = page.get_size()
            if not (0 < width <= 10_000 and 0 < height <= 10_000
                    and math.ceil(width * scale) * math.ceil(height * scale) <= 20_000_000):
                raise ValueError("PDF OCR raster outside supported size")
            bitmap = page.render(scale=scale, may_draw_forms=False)
            try:
                with bitmap.to_pil().convert("RGB") as image:
                    mode = "SCAN_OCR_PAGE_SELECTED" if multiple else "SCAN_OCR"
                    if all(lo == hi for lo, hi in image.getextrema()):
                        return "", [], mode
                    return (*image_words(image, scale), mode)
            finally:
                bitmap.close()
        finally:
            page.close()


def document_content(path,page_number=None, *, pdf_snapshot=None, check_recipient=False):
    suffix=path.suffix.lower()
    if suffix==".pdf":
        return pdf_content(path, page_number, pdf_snapshot=pdf_snapshot, check_recipient=check_recipient)
    if suffix in {".png",".jpg",".jpeg",".webp",".tif",".tiff",".bmp",".heic",".heif"}:
        from PIL import Image
        if suffix in {".heic",".heif"}:
            try:
                import pillow_heif
                pillow_heif.register_heif_opener()
            except ImportError as exc:
                raise RuntimeError("HEIC local decoder unavailable") from exc
        with Image.open(path) as image:
            text,words=image_words(image.convert("RGB"))
        return text,words,"IMAGE_OCR"
    return path.read_text(encoding="utf-8-sig"),[], "TEXT_LABELS"


def finish(year,fields,mode,warnings=None):
    warnings=list(warnings or [])
    # A JSON float, string, or boolean must never become an apparently
    # approved income year through Excel's automatic integer conversion.
    if type(year) is not int:
        year=None
    if not isinstance(fields,dict):
        raise ValueError("Malformed structured fields")
    # A recognized optional field with an invalid numeric value must not
    # disappear while the remaining fields are marked crosscheck-ready.
    # Unknown identifier-like keys are never transferred to Excel.
    allowed_fields = STRUCTURED_FIELDS
    adjustment = fields.get("income_adjustment")
    if mode in ("STRUCTURED_JSON", "STRUCTURED_TEXT"):
        if type(adjustment) is int and adjustment > 0:
            allowed_fields |= G47_FAMILY_FIELDS
        else:
            # A zero under-23 declaration is not neutral when the same
            # source reports under-16 dependents. Retain the conflict in
            # the existing warning vocabulary; do not add unsupported
            # numeric fields to the single-workbook import.
            if (type(fields.get("under23_life_eligible_flag")) is int
                    and fields["under23_life_eligible_flag"] == 0
                    and type(fields.get("under16_count")) is int
                    and fields["under16_count"] > 0):
                warnings.append("CONFLICT_under23_life_eligible_flag")
            if any(k in fields and (type(fields[k]) is not int or fields[k] != 0)
                   for k in G47_FAMILY_FIELDS):
                warnings.append("INVALID_STRUCTURED_FIELD")
    if any(k in allowed_fields and (type(v) is not int or not 0<=v<=10**12)
           for k,v in fields.items()):
        warnings.append("INVALID_STRUCTURED_FIELD")
    fields={k:v for k,v in fields.items()
            if k in allowed_fields and type(v) is int and 0<=v<=10**12}
    needed={"salary_gross","income_tax_withheld","social_insurance"}
    enough=type(year) is int and year in (2025,2026) and needed.issubset(fields)
    if fields.get("salary_reference",0)>fields.get("salary_gross",0):
        enough=False;warnings.append("INVALID_SALARY_REFERENCE")
    possible=fields.get("mortgage_possible_credit",0)
    used=fields.get("mortgage_credit")
    if possible>0 and used is None:
        # Infer an applied zero only where both the taxable salary income is
        # proven nonpositive and the slip explicitly states zero tax.
        if (G29_UNPARSED not in warnings
                and fields.get("salary_reference") is not None
                and fields.get("deductions_reference") is not None
                and fields["deductions_reference"]>=fields["salary_reference"]
                and fields.get("income_tax_withheld")==0):
            fields["mortgage_credit"]=0
            used=0
            warnings.append("MORTGAGE_ZERO_FROM_ZERO_TAXABLE_INCOME")
        else:
            enough=False;warnings.append("MORTGAGE_APPLIED_CREDIT_MISSING")
    if possible>0 and "mortgage_occupancy_year" not in fields:
        enough=False;warnings.append("MORTGAGE_OCCUPANCY_YEAR_MISSING")
    if possible>0 and used is not None and used>possible:
        enough=False;warnings.append("MORTGAGE_APPLIED_EXCEEDS_POSSIBLE")
    # G72 is the special-relative count, G20 the under-16 count, and
    # G74 the special-relative tax deduction. The slip does not reveal all
    # qualifying relatives' incomes, so require an explicit reconciliation.
    special_count=fields.get("special_relative_count",0)
    special_deduction=fields.get("special_relative_deduction_reference",0)
    if special_count or special_deduction:
        enough=False
        warnings.append("SPECIAL_RELATIVE_REQUIRES_INCOME_DETAILS")
        if special_deduction and not special_count:
            warnings.append("SPECIAL_RELATIVE_COUNT_MISSING")
        if special_count>5:
            warnings.append("SPECIAL_RELATIVE_COUNT_EXCEEDS_UI")
    # G43 does not establish a spouse's age or statutory eligibility.
    if "spouse_income_reference" in fields:
        enough=False;warnings.append("SPOUSE_AGE_AND_INCOME_REVIEW")
    if fields.get("mortgage_claim_count",0)>1:
        enough=False;warnings.append("MULTIPLE_MORTGAGE_CREDITS_REQUIRE_REVIEW")
    if "mortgage_occupancy_year" in fields:
        occupancy_year = fields["mortgage_occupancy_year"]
        if not isinstance(year, int) or not 1980 <= occupancy_year <= year:
            enough=False;warnings.append("INVALID_MORTGAGE_OCCUPANCY_YEAR")
    if mode in {"IMAGE_OCR","SCAN_OCR","SCAN_OCR_PAGE_SELECTED"}:
        enough=False;warnings.append("OCR_REQUIRES_VERIFICATION")
    if mode in {"PDF_PAGE_SELECTED","SCAN_OCR_PAGE_SELECTED"}:
        enough=False;warnings.append("MULTIPAGE_SELECTED_PAGE_REVIEW")
    if "MULTIPAGE" in mode:
        enough=False;warnings.append("MULTIPAGE_REQUIRES_REVIEW")
    if any(x.startswith(("AMBIGUOUS_","CONFLICT_","INVALID_STRUCTURED_","INVALID_LABELLED_","UNSUPPORTED_","BLANK_")) for x in warnings):
        enough=False
    if type(year) is not int or year not in (2025,2026):
        warnings.append("YEAR_NOT_APPROVED")
    if not enough: warnings.append("INCOMPLETE_OR_UNVERIFIED")
    return {"schema":"furusato-withholding-extract/v1",
            "status":"READY_FOR_EXCEL_CROSSCHECK" if enough else "REQUIRES_REVIEW",
            "year":year,"format":mode,"fields":fields,
            "warnings":sorted(set(warnings)),
            "personal_identifiers":"NEVER_EXTRACTED"}


def extract(path,page_number=None,include_recipient_name=False, *, pdf_snapshot=None):
    path=Path(path)
    ext=path.suffix.lower()
    if ext not in SUPPORTED: raise ValueError("Unsupported format")
    if pdf_snapshot is not None:
        if ext != ".pdf" or pdf_snapshot.path != path:
            raise ValueError("PDF snapshot source mismatch")
    elif path.stat().st_size>25*1024*1024:
        raise ValueError("Input too large")
    if page_number is not None and ext!=".pdf":
        raise ValueError("Page selection is supported for PDF only")
    if ext==".json":
        data=json.loads(path.read_text(encoding="utf-8-sig"),
                        object_pairs_hook=reject_duplicate_json_members)
        if not isinstance(data,dict) or data.get("schema")!="furusato-withholding/v1":
            raise ValueError("Unsupported JSON schema")
        fields = data.get("fields", {})
        # Check only the two consumed namespaces. Unknown metadata, including
        # nested objects, is intentionally ignored, never treated as tax data.
        if any(damaged_known_name(k, {"schema", "year", "fields"}) for k in data):
            raise ValueError("Malformed structured field name")
        recognized = STRUCTURED_FIELDS | G47_FAMILY_FIELDS
        if isinstance(fields, dict) and any(damaged_known_name(k, recognized) for k in fields):
            raise ValueError("Malformed structured field name")
        return finish(data.get("year"),fields,"STRUCTURED_JSON")
    if ext in {".tsv",".csv"}:
        with path.open(encoding="utf-8-sig",newline="") as f:
            try:
                reader=csv.DictReader(f,delimiter="\t" if ext==".tsv" else ",",strict=True)
                if len(reader.fieldnames or []) != 2 or set(reader.fieldnames) != {"field","value"}:
                    raise ValueError("Expected exactly field,value columns")
                rows=list(reader)
            except csv.Error:
                # An unterminated quote or appended suffix can otherwise become a
                # different, apparently valid tax amount. Do not echo source data.
                raise ValueError("Malformed structured row") from None
        if any(set(r) != {"field","value"} or r["field"] is None
               or r["value"] is None for r in rows):
            raise ValueError("Malformed structured row")
        allowed_fields = STRUCTURED_FIELDS | G47_FAMILY_FIELDS
        # csv.strict accepts an unquoted literal quote inside an identifier.
        # Reject a damaged alias of a known field rather than drop a deduction.
        # This comparison only detects ambiguity; it never repairs input.
        recognized = allowed_fields | {"year"}
        for row in rows:
            key = row["field"]
            if not key.strip() or damaged_known_name(key, recognized):
                raise ValueError("Malformed structured field name")
        if len({r["field"] for r in rows}) != len(rows):
            # Even repeated identical values must not bypass source review.
            # Never silently select the last conflicting tax figure.
            raise ValueError("Duplicate structured field")
        raw={r["field"]:r["value"] for r in rows}
        # Four printed year digits are required. Python int() accepts
        # punctuation, separator underscores, other-script digits and
        # leading zeros which would otherwise silently authorize a year.
        # Standard Japanese fullwidth digits and surrounding whitespace
        # remain supported; do not normalize arbitrary Unicode characters.
        source_year=raw.get("year","")
        raw_year=source_year.strip().translate(DIGITS)
        # str.strip() removes four ASCII information separators that
        # int() historically rejected. Never turn those into a valid year.
        year=(int(raw_year) if not any(c in source_year for c in STRUCTURED_INFO_SEPARATORS)
              and re.fullmatch(r"[0-9]{4}",raw_year) else None)
        # Give finish() explicit presence, even for an unparseable
        # recognized family field; the positive-G47 contract is checked there.
        fields={k:(None if any(c in v for c in STRUCTURED_INFO_SEPARATORS)
                   else number(v)) for k,v in raw.items()
                if k in allowed_fields}
        return finish(year,fields,"STRUCTURED_TEXT")
    content = document_content(path, page_number=page_number, pdf_snapshot=pdf_snapshot,
                               check_recipient=include_recipient_name)
    if isinstance(content, dict):
        # Two-up layout: source fields never share a text stream or a row.
        year, fields = content["year"], content["fields"]
        flags = list(content["flags"])
        # Independently reconstruct the source deductions before allowing
        # the existing provisional salary-only calculation to run.
        try:
            from batch_source_deductions import reconcile_mortgage_deductions
            from audit_salary_donation_limit import independent_nta_fifth_table_salary_income
            salary = fields["salary_reference"]
            if salary != independent_nta_fifth_table_salary_income(year, fields["salary_gross"]):
                raise ValueError("SOURCE_SALARY_NOT_RECONCILED")
            reconcile_mortgage_deductions(
                fields, year, year, fields["basic_reference"], salary, salary)
        except (KeyError, TypeError, ValueError):
            flags.append("UNSUPPORTED_MULTIFORM_DEDUCTION_REVIEW")
        # Reconcile the ordinary year-end withholding independently too.
        # A cross-person or mistyped G08 can otherwise leave a plausible
        # one-stop amount even when the original source tax cannot reconcile.
        from audit_withholding_reconciliation import reconcile
        if reconcile(year, fields)["source_tax"] != "MATCH":
            flags.append("UNSUPPORTED_MULTIFORM_SOURCE_TAX_REVIEW")
        # The basic/optional source fields remain available for manual review.
        from recipient_name import validate_name
        name = validate_name(content["name"])
        if not name:
            flags.append("UNSUPPORTED_MULTIFORM_RECIPIENT_REVIEW")
        report = finish(year, fields, "PDF_PAGE_SELECTED", flags)
        if content.get("municipality_hint"):
            report["municipality_hint"] = content["municipality_hint"]
        if content.get("g26_review") is not None:
            report["g26_review"] = content["g26_review"]
        if include_recipient_name and name:
            report["recipient_name_hex"] = encode_name(name)
        return report
    text,words,mode,*native_diagnostics=content
    native_pdf = mode in {"PDF_TEXT", "PDF_PAGE_SELECTED"}
    native_g47_ink_rows = native_diagnostics[2] if len(native_diagnostics) > 2 else None
    vals,flags=extract_codes(words, fused_g26_boundary=native_pdf,
                             strict_native_g46=native_pdf,
                             strict_native_g47=native_pdf,
                             native_g47_ink_rows=native_g47_ink_rows,
                             strict_native_g20=native_pdf) if words else ({},[])
    if native_diagnostics:
        flags.extend(native_diagnostics[0])
    from_codes=bool(vals)
    if native_pdf and _native_g09_flag_veto(
            words, native_g47_ink_rows, vals.get("spouse_eligibility_flag")):
        flags.append("INVALID_spouse_eligibility_flag")
        vals.pop("spouse_eligibility_flag", None)
    if not vals:
        vals,label_flags=extract_labelled(text,with_flags=True)
        flags.extend(label_flags)
    if native_pdf and (G20_UNPARSED in flags or UNASSIGNED_NATIVE_COUNT in flags):
        vals.pop("under16_count", None)
    if native_pdf:
        for field, warning in _native_life_amount_veto(words, native_g47_ink_rows, vals):
            flags.append(warning)
            vals.pop(field, None)
        for field, warning in _native_special_relative_veto(words, native_g47_ink_rows, vals,
                plain_joined_zero=len(native_diagnostics) > 4 and native_diagnostics[4] is True):
            flags.append(warning)
            vals.pop(field, None)
    field = "social_insurance"
    has_g26 = native_pdf and any(w[4] == "G26" for w in words)
    fused_g26 = native_pdf and any(_fused_g26_token(w[4]) for w in words)
    unreadable_g26 = fused_g26 or (has_g26 and g26_has_unparsed_native_text(words))
    if unreadable_g26:
        # A valid-looking fragment beside malformed ink is not a whole amount.
        flags.append("UNSUPPORTED_G26_UNPARSED_AMOUNT")
    labelled_g26_hold = False
    if has_g26 and from_codes:
        # Text labels may only veto this coordinate candidate. They never
        # fill or replace a G26 value on a page with detected numeric codes.
        labels, label_flags = extract_labelled(text, with_flags=True)
        relevant = [flag for flag in label_flags
                    if flag in {f"CONFLICT_{field}", f"INVALID_LABELLED_{field}"}]
        if field in labels and labels[field] != vals.get(field, 0):
            relevant.append(f"CONFLICT_{field}")
        labelled_g26_hold = bool(relevant)
        flags.extend(relevant)
    g26_flag, g26_review = native_diagnostics[1] if len(native_diagnostics) > 1 else (None, None)
    if g26_flag and (unreadable_g26 or labelled_g26_hold or not g26_review
                     or vals.get(field) != g26_review["printed_total_including_small_business"]):
        from two_up_withholding import G26_INCLUDED_UNVERIFIED
        g26_flag, g26_review = G26_INCLUDED_UNVERIFIED, None
    if g26_flag:
        flags.append(g26_flag)
    if unreadable_g26 or labelled_g26_hold or g26_flag:
        vals.pop(field, None)
    # Labelled text can independently veto, but cannot repair a blank,
    # ambiguous or unreadable native G46 field. Keep explicit numeric zero.
    basic = "basic_reference"
    if native_pdf and any(w[4] == "G46" or _fused_g46_token(w[4]) for w in words):
        labels, label_flags = extract_labelled(text, with_flags=True)
        relevant = [f for f in label_flags
                    if f in {f"CONFLICT_{basic}", f"INVALID_LABELLED_{basic}"}]
        if basic in labels and labels[basic] != vals.get(basic):
            relevant.append(f"CONFLICT_{basic}")
        flags.extend(relevant)
        if relevant or any(f in flags for f in (G46_UNPARSED, G46_UNOBSERVED)):
            vals.pop(basic, None)
    adjustment = "income_adjustment"
    if native_pdf:
        labels, label_flags = extract_labelled(text, with_flags=True)
        if from_codes:
            # On a code-based single-slip PDF, an explicit labelled salary
            # amount may disprove the coordinate reading, never supply it.
            for salary_key in ("salary_gross", "salary_reference", "deductions_reference"):
                conflicts = [f for f in label_flags
                             if f in {f"CONFLICT_{salary_key}", f"INVALID_LABELLED_{salary_key}"}]
                if salary_key in labels and labels[salary_key] != vals.get(salary_key):
                    conflicts.append(f"CONFLICT_{salary_key}")
                if conflicts:
                    flags.extend(conflicts)
                    vals.pop(salary_key, None)
        relevant = [flag for flag in label_flags
                    if flag in {f"CONFLICT_{adjustment}", f"INVALID_LABELLED_{adjustment}"}]
        if adjustment in labels and labels[adjustment] != vals.get(adjustment):
            relevant.append(f"CONFLICT_{adjustment}")
        flags.extend(relevant)
        if relevant or G47_UNPARSED in flags:
            vals.pop(adjustment, None)
    if native_pdf and _native_g08_amount_veto(words, native_g47_ink_rows,
                                               vals.get("income_tax_withheld")):
        flags.append(G08_UNPARSED)
        vals.pop("income_tax_withheld", None)
    if native_pdf and from_codes:
        # G43 does not establish age or eligibility. An explicit conflicting
        # label is retained as review evidence, not substituted into tax inputs.
        spouse_veto = _spouse_income_label_veto(text, vals.get("spouse_income_reference"))
        if spouse_veto:
            flags.append(spouse_veto)
            vals.pop("spouse_income_reference", None)
    # G28 is a printed deduction, not the premium paid. On a coded native
    # single-slip PDF, the independently printed payment label may veto an
    # inconsistent G28 but never fill, replace or increase a coded amount.
    # Keep the established code-only/consistent-label fields and wire
    # shape unchanged; preserve only the conflict provenance for re-edit.
    if native_pdf and from_codes:
        from bulk_salary_only import earthquake_payment_requires_review
        payment = "earthquake_paid"
        labels, label_flags = extract_labelled(text, with_flags=True)
        flags.extend(f for f in label_flags
                     if f in {f"CONFLICT_{payment}", f"INVALID_LABELLED_{payment}"})
        if payment in labels and earthquake_payment_requires_review(
                {**vals, payment: labels[payment]}):
            flags.append(f"CONFLICT_{payment}")
    if native_pdf and _native_g29_credit_veto(
            words, native_g47_ink_rows, vals.get("mortgage_credit")):
        flags.append(G29_UNPARSED)
        vals.pop("mortgage_credit", None)
    # G13, G28, G32, G43 and G45 are optional printed amount boxes, not a license
    # to ignore a malformed label or accept only its surviving zero.
    # Use the established bounded native geometry and fatal field-warning
    # vocabulary. No values are supplied, and a genuine blank stays blank.
    if native_pdf:
        for tag in ("G13", "G28", "G32", "G43", "G45"):
            field = CODE_MAP[tag]
            if tag == "G32" and "UNSUPPORTED_G32_UNPARSED_AMOUNT" in flags:
                continue  # Retain an existing stronger premium-source warning.
            if _native_optional_amount_veto(words, native_g47_ink_rows, vals.get(field), tag):
                flags.append("AMBIGUOUS_" + field)
                vals.pop(field, None)
    if native_pdf:
        # A separately printed G13 label cannot establish a spouse claim or
        # repair the coordinate value. This also applies to a native text
        # slip read from labels without any detected numeric codes; a
        # positive or unreadable G13 label is not evidence of a blank box.
        # Retain conflicting source provenance, never supply a deduction.
        spouse_amount_veto = _spouse_deduction_label_veto(
            text, vals.get("spouse_deduction_reference"))
        if spouse_amount_veto:
            flags.append(spouse_amount_veto)
            vals.pop("spouse_deduction_reference", None)
    if native_pdf and from_codes:
        # Independent explicit subtype labels can veto, but cannot fill a
        # missing coded premium or transfer an amount between insurance boxes.
        for tag, label in (("G30", "新生命保険料"), ("G31", "旧生命保険料"),
                           ("G32", "介護医療保険料"), ("G33", "新個人年金保険料"),
                           ("G34", "旧個人年金保険料")):
            field = CODE_MAP[tag]
            if _native_life_label_veto(text, label, vals.get(field)):
                flags.append("UNSUPPORTED_" + tag + "_UNPARSED_AMOUNT")
                vals.pop(field, None)
    # A labelled source tax is independent evidence, not a way to fill a
    # missing G08 on a code-based PDF. Explicit zero remains a valid value.
    if native_pdf and from_codes and any(w[4] == "G08" for w in words):
        tax_field = "income_tax_withheld"
        labels, label_flags = extract_labelled(text, with_flags=True)
        relevant = [flag for flag in label_flags
                    if flag in {f"CONFLICT_{tax_field}", f"INVALID_LABELLED_{tax_field}"}]
        if tax_field in labels and labels[tax_field] != vals.get(tax_field):
            relevant.append(f"CONFLICT_{tax_field}")
        if relevant:
            flags.extend(relevant)
            vals.pop(tax_field, None)
    # A visibly blank G26 box is distinct from a missing/garbled PDF field.
    # Transfer a provisional zero only from a native-text page whose G26
    # coordinate anchor exists.  Force source verification; never mark READY.
    if (has_g26 and not unreadable_g26 and not labelled_g26_hold and not g26_flag
            and "social_insurance" not in vals
            and {"salary_gross", "income_tax_withheld"}.issubset(vals)
            and not any(f in {"AMBIGUOUS_social_insurance",
                              "CONFLICT_social_insurance"} for f in flags)):
        vals["social_insurance"] = 0
        flags.append("BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW")
    # Occupancy year is an anchored field, not the document income year.
    # Never override a disagreeing structured value.
    occupancy, occupancy_flags = extract_occupancy_year(text, words, with_flags=True)
    flags.extend(occupancy_flags)
    if occupancy_flags:
        vals.pop("mortgage_occupancy_year", None)
    elif occupancy and "mortgage_occupancy_year" in vals and vals["mortgage_occupancy_year"]!=occupancy["mortgage_occupancy_year"]:
        flags.append("CONFLICT_mortgage_occupancy_year")
        vals.pop("mortgage_occupancy_year",None)
    elif occupancy:
        vals.update(occupancy)
    source_year = detect_year(text, words)
    if native_pdf and not _native_l01_year_agrees(words, source_year):
        # Existing YEAR_NOT_APPROVED gate remains the single source of
        # downstream HOLD for this unresolved original income year.
        source_year = None
    report = finish(source_year,vals,mode,flags)
    if g26_review is not None:
        report["g26_review"] = g26_review
    # Only batch mode opts into E03; default JSON stays identifier-free.
    if include_recipient_name and mode in ("PDF_TEXT","PDF_PAGE_SELECTED"):
        recipient = native_diagnostics[3] if len(native_diagnostics) > 3 else None
        if recipient:
            report["recipient_name_hex"] = encode_name(recipient)
    # Never send raw address or taxpayer identity to Excel or CI. Native PDF
    # candidate only; source record does not prove residence on 1 January.
    if mode in ("PDF_TEXT", "PDF_PAGE_SELECTED"):
        hint = recipient_municipality_hint(words)
        if hint:
            report["municipality_hint"] = hint
    return report


def _write_bridge_rows(result,writer):
    writer.writerow(["STATUS",result["status"]])
    writer.writerow(["YEAR",result["year"] if result["year"] is not None else ""])
    # ASCII warnings, not raw personal data. The VBA UI can show precisely
    # why the extracted document is only a *provisional* import.
    writer.writerow(["WARNINGS",";".join(result.get("warnings",[]))])
    auto = result.get("automatic_reference")
    if auto is not None:
        if auto.get("status") == "AUTO_REFERENCE":
            amount, year = auto["limit"], auto["target_year"]
            if type(amount) is not int or not 0 <= amount <= 10**9:
                raise ValueError("INVALID_AUTOMATIC_LIMIT")
            if type(year) is not int or year not in (2025, 2026):
                raise ValueError("INVALID_AUTOMATIC_YEAR")
            writer.writerow(["AUTO_STATUS", "AUTO_REFERENCE"])
            writer.writerow(["AUTO_LIMIT", amount])
            writer.writerow(["AUTO_YEAR", year])
            writer.writerow(["AUTO_SCOPE", "UNVERIFIED_SOURCE_ONLY"])
            writer.writerow(["AUTO_WARNINGS", auto["reason"]])
        else:
            writer.writerow(["AUTO_STATUS", "HOLD"])
    hint = canonical_municipality_hint(result.get("municipality_hint"))
    if hint:
        writer.writerow(["MUNI_CLASS", hint["class"]])
        writer.writerow(["MUNI_NAME_HEX", encode_municipality_name(hint["name"])])
    for key,val in sorted(result["fields"].items()):
        writer.writerow([key,val])


def _write_atomic(output, writer, *, encoding, prefix, newline=None):
    """Replace one output only after a complete same-directory staged write."""
    target = Path(output)
    opened = tempfile.NamedTemporaryFile(
        mode="w", encoding=encoding, newline=newline, dir=target.parent,
        prefix=prefix, suffix=".tmp", delete=False,
    )
    staged = Path(opened.name)
    try:
        with opened:
            writer(opened)
            opened.flush()
            os.fsync(opened.fileno())
        # The file is closed before replacement for Windows compatibility.
        os.replace(staged, target)
    finally:
        staged.unlink(missing_ok=True)


def write_bridge(result,output):
    """Publish a complete TSV of allowlisted fields, never a partial target."""
    def write_rows(stream):
        _write_bridge_rows(result, csv.writer(stream, delimiter="\t"))
    _write_atomic(output, write_rows, encoding="utf-8",
                  prefix=".withholding-bridge-", newline="")


def require_distinct_io_paths(input_path, output_path, bridge_path=None):
    """Reject accidental aliases before any CLI output, not a concurrent lock."""
    declared = [input_path, output_path]
    if bridge_path is not None:
        declared.append(bridge_path)
    seen = []
    for entry in declared:
        current = Path(entry).resolve()
        for older in seen:
            equal = current == older
            if not equal:
                try:
                    equal = current.samefile(older)
                except FileNotFoundError:
                    pass  # A not-yet-created path cannot be an existing hard link.
            if equal:
                raise ValueError("INPUT_AND_OUTPUT_PATHS_MUST_BE_DISTINCT")
        seen.append(current)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input",required=True,type=Path)
    ap.add_argument("--output",required=True,type=Path)
    ap.add_argument("--bridge",type=Path)
    ap.add_argument("--auto-reference-year",type=int,choices=(2025,2026),
                    help="source-only hypothetical amount, not a verified limit")
    ap.add_argument("--page",type=int,help="1-based logical slip index, one taxpayer only")
    ap.add_argument("--page-count",action="store_true",help="write count only; never inspect tax values")
    ap.add_argument("--batch-recalculate", action="store_true",
                    help="re-evaluate local corrected numeric batch TSV")
    ap.add_argument("--batch-bridge", action="store_true",
                    help="write one summary row per logical withholding slip")
    ap.add_argument("--batch-target-year",type=int,choices=(2025,2026),
                    help="automatic provisional per-page target year")
    args=ap.parse_args()
    try:
        require_distinct_io_paths(args.input,args.output,args.bridge)
        if args.batch_recalculate:
            if (args.batch_bridge or args.page is not None or
                    args.bridge is not None or args.page_count or
                    args.batch_target_year is not None or
                    args.auto_reference_year is not None):
                raise ValueError("Batch edit mode arguments conflict")
            from batch_manual_edit import recalculate_file
            recalculate_file(args.input, args.output)
            print("BATCH_RECALCULATED_PROVISIONAL")
            sys.exit(0)
        if args.batch_bridge:
            if (args.page is not None or args.bridge is not None or args.page_count
                    or args.auto_reference_year is not None):
                raise ValueError("Batch mode arguments conflict; use --batch-target-year")
            from bulk_salary_only import all_page_rows, write_batch_bridge
            rows = all_page_rows(args.input, target_year=args.batch_target_year)
            # CLI handoff paths belong to one request. A normal re-import must
            # not overwrite another import or concurrent manual recalculation.
            # Keep the direct helper's explicit legacy replacement contract.
            write_batch_bridge(rows, args.output, create_only=True)
            print("BATCH_ROWS_READY")
            sys.exit(0)
        if args.batch_target_year is not None:
            raise ValueError("--batch-target-year requires --batch-bridge")
        if args.page_count:
            if (args.page is not None or args.bridge is not None
                    or args.auto_reference_year is not None):
                raise ValueError("Page-count mode arguments conflict")
            count = str(pdf_page_count(args.input))+"\n"
            _write_atomic(args.output, lambda stream: stream.write(count),
                          encoding="ascii", prefix=".withholding-count-")
            print("PAGE_COUNT_READY")
            sys.exit(0)
        data=extract(args.input,page_number=args.page)
        if args.auto_reference_year is not None:
            if args.bridge is None:
                raise ValueError("Automatic reference needs a local bridge")
            from automatic_slip_reference import make_automatic_reference
            data["automatic_reference"] = make_automatic_reference(
                data,args.auto_reference_year)
        report = json.dumps(data,ensure_ascii=False,indent=2)+"\n"
        _write_atomic(args.output, lambda stream: stream.write(report),
                      encoding="utf-8", prefix=".withholding-json-")
        if args.bridge: write_bridge(data,args.bridge)
        print("READER_"+data["status"])
    except Exception as exc:
        print("READ_ERROR_"+type(exc).__name__,file=sys.stderr)
        sys.exit(2)
