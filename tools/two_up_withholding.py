"""Local native-text A4 landscape two-up withholding slips.

The layout is recognized by independent headings and geometry, not by names
or amounts. Unknown layouts fail closed. Logical slots are left then right.
"""
from datetime import date
import math
import re
import unicodedata

TITLE = "給与所得の源泉徴収票"
LABELS = ("支払金額", "給与所得控除後の金額", "所得控除の額の合計額",
          "源泉徴収税額", "社会保険料等の金額", "基礎控除の額")
# Point coordinates for the recognized two-up printed layout.
REGIONS = {
    "salary_gross": (102, 112, 178, 122),
    "salary_reference": (178, 112, 255, 122),
    "deductions_reference": (255, 112, 328, 122),
    "income_tax_withheld": (328, 112, 409, 122),
    "social_insurance": (110, 193, 194, 202),
    "life_deduction_reference": (194, 193, 267, 202),
    "earthquake_deduction_reference": (267, 193, 335, 202),
    "mortgage_credit": (335, 193, 409, 202),
    "special_relative_deduction_reference": (32, 193, 110, 202),
    "spouse_deduction_reference": (86, 161, 149, 171),
    "under16_count": (307, 161, 328, 171),
    "life_new": (94, 261, 134, 269),
    "life_old": (163, 261, 203, 269),
    "medical_care": (233, 261, 272, 269),
    "annuity_new": (302, 261, 342, 269),
    "annuity_old": (371, 261, 409, 269),
    "basic_reference": (293, 322.5, 340.8, 330),
    "income_adjustment": (363, 322, 409, 330),
    "mortgage_claim_count": (113, 276, 134, 284),
    "mortgage_possible_credit": (94, 291, 134, 299),
    "spouse_income_reference": (222, 322, 270, 330),
    "old_long_premium_reference": (363, 305, 409, 314),
}
REQUIRED = ("salary_gross", "salary_reference", "deductions_reference",
            "income_tax_withheld", "basic_reference")


def compact(value):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", value))


def glyphs(text_page, height):
    import pypdfium2.raw as raw
    count = text_page.count_chars()
    if not 0 <= count <= 100_000:
        raise ValueError("PDF_TEXT_OUTSIDE_SUPPORTED_RANGE")
    result = []
    for index in range(count):
        code = raw.FPDFText_GetUnicode(text_page, index)
        if not 0 < code <= 0x10ffff:
            continue
        char = chr(code)
        if char.isspace() or raw.FPDFText_IsGenerated(text_page, index) == 1:
            continue
        left, bottom, right, top = text_page.get_charbox(index)
        if (right <= left or top <= bottom or
                not all(map(math.isfinite, (left, bottom, right, top)))):
            continue
        result.append(((left+right)/2, height-(bottom+top)/2,
                       char, left, right))
    return result


def region_glyphs(items, shift, rect):
    x, y, X, Y = rect
    return sorted((g for g in items
                   if x+shift <= g[0] < X+shift and y <= g[1] < Y),
                  key=lambda g: g[0])


def region(items, shift, rect, spaced=False):
    selected = region_glyphs(items, shift, rect)
    if spaced:
        result = ""
        prev = None
        for g in selected:
            if prev is not None and g[3] - prev > 4:
                result += " "
            result += g[2]
            prev = g[4]
        return result
    return compact("".join(g[2] for g in selected))


def detect(page, text_page):
    """Return two form origins, None for single, or reject ambiguous layout."""
    width, height = page.get_size()
    if not 0 <= text_page.count_chars() <= 100_000:
        raise ValueError("PDF_TEXT_OUTSIDE_SUPPORTED_RANGE")
    text = compact(text_page.get_text_bounded())
    title_count = text.count(TITLE)
    repeated_grid = all(text.count(label) >= 2 for label in
                        ("支払金額", "所得控除の額の合計額", "源泉徴収税額"))
    if title_count < 2 and not repeated_grid:
        return None
    if (title_count != 2 or abs(width-841.89) > 2 or
            abs(height-595.28) > 2):
        raise ValueError("UNSUPPORTED_MULTIFORM_LAYOUT")
    items = glyphs(text_page, height)
    shifts = []
    for start, end in ((0, width/2), (width/2, width)):
        half = compact(text_page.get_text_bounded(start, 0, end, height))
        if half.count(TITLE) != 1 or not all(label in half for label in LABELS):
            raise ValueError("UNSUPPORTED_MULTIFORM_LAYOUT")
        row = sorted((g for g in items if start <= g[0] < end
                      and 12 <= g[1] <= 27), key=lambda g: g[0])
        row_text = "".join(g[2] for g in row)
        idx = row_text.find(TITLE)
        if idx < 0 or row_text.count(TITLE) != 1:
            raise ValueError("UNSUPPORTED_MULTIFORM_TITLE")
        shift = row[idx][3] - 192.2
        expected = 0 if start == 0 else width/2-2.8
        if abs(shift-expected) > 3:
            raise ValueError("UNSUPPORTED_MULTIFORM_MARGIN")
        anchors = (((251, 90, 323, 102), "所得控除の額の合計額"),
                   ((332, 90, 406, 102), "源泉徴収税額"),
                   ((115, 169, 192, 181), "社会保険料等の金額"),
                   ((265, 318, 293, 322.5), "基礎控除の額"),
                   ((58, 255, 92, 260), "新生命保険料"),
                   ((130, 255, 162, 260), "旧生命保険料"))
        for anchor_index, (box, label) in enumerate(anchors, 1):
            if label not in region(items, shift, box):
                # Fixed structural diagnostic only; never include source text.
                raise ValueError(f"UNSUPPORTED_MULTIFORM_GRID_ANCHOR_{anchor_index}")
        shifts.append(shift)
    return shifts


def extract_modern_occupancy(items, shift, year, fields):
    """Strict two-up first housing row, contemporary ordinary 5% model only.

    Bare Japanese era years are accepted only within the supported modern
    credit window (Reiwa 5 onward), with the Reiwa source heading and the
    exact first-row label, unit headers and ordinary housing class. No
    2022 transition, unknown suffix, second credit or future/invalid date
    is inferred. The class is a validation gate, not a new bridge field.
    """
    if year not in (2025, 2026) or fields.get("mortgage_claim_count") != 1:
        return {}
    if not (fields.get("mortgage_credit", 0) or
            fields.get("mortgage_possible_credit", 0)):
        return {}
    def read(box):
        return region(items, shift, box)
    if (read((129, 270, 161, 276)) != "居住開始年月" or
            read((130, 276, 162, 281)) != "日(1回目)" or
            read((231, 276, 268, 282)) != "控除区分(1回目)"):
        return {}
    units = ((178, 268, 197, 273), (197, 268, 217, 273),
             (217, 268, 234, 273))
    if tuple(read(box) for box in units) != ("年", "月", "日"):
        return {}
    boxes = ((162, 274, 197, 283), (197, 274, 217, 283),
             (217, 274, 234, 283))
    yy, mm, dd = map(read, boxes)
    if read((269, 273, 301, 283)) not in ("住", "認"):
        return {}
    # The second housing row must have no date, class or balance.
    if any(read(box) for box in ((162, 289, 234, 298),
                                  (269, 288, 301, 298),
                                  (335, 289, 409, 298))):
        return {}
    match = re.fullmatch(r"(?:令和|R)?([0-9]{1,2})", yy)
    if not match or not all(re.fullmatch(r"[0-9]{1,2}", v) for v in (mm, dd)):
        return {}
    occupancy = 2018 + int(match[1])
    if not 2023 <= occupancy < year:
        return {}
    try:
        date(occupancy, int(mm), int(dd))
    except ValueError:
        return {}
    return {"mortgage_occupancy_year": occupancy}


def overlapping_amount_digits(items, shift, rect):
    # Two overprinted readings can arrive as a single apparently numeric
    # string (PDFium may remove coincident equal characters). Never choose
    # between substantially overlapping visible digit boxes.
    digits = [g for g in region_glyphs(items, shift, rect)
              if re.fullmatch(r"[0-9]", compact(g[2]))]
    # Two rows in the amount box are not one amount. Do not add or
    # concatenate inner figures and totals, even if their x positions differ.
    if digits and max(g[1] for g in digits) - min(g[1] for g in digits) > 4:
        return True
    for left, right in zip(digits, digits[1:]):
        overlap = min(left[4], right[4]) - max(left[3], right[3])
        narrower = min(left[4] - left[3], right[4] - right[3])
        if narrower > 0 and overlap >= narrower * 0.4:
            return True
    return False


def extract_regions(items, shift):
    fields, flags = {}, []
    for key, box in REGIONS.items():
        if key == "social_insurance" and overlapping_amount_digits(items, shift, box):
            flags.append("INVALID_MULTIFORM_social_insurance")
            continue
        value = region(items, shift, box)
        if not value:
            if key in REQUIRED:
                flags.append("INVALID_MULTIFORM_MISSING_" + key)
            elif key == "social_insurance":
                fields[key] = 0
                flags.append("BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW")
            elif key == "under16_count":
                fields[key] = 0
            continue
        if not re.fullmatch(r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,12})", value):
            flags.append("INVALID_MULTIFORM_" + key)
            continue
        fields[key] = int(value.replace(",", ""))
    name = region(items, shift, (252, 78, 405, 90), spaced=True)
    title = region(items, shift, (80, 12, 350, 27))
    match = re.search(r"令和([0-9]{1,2})年分", title)
    year = 2018+int(match[1]) if match else None
    # Unmapped adult-dependent, disability and exceptional marks must never
    # imply zero. Restrict automatic calculation to reconciled ordinary cases.
    for box in ((149, 161, 307, 171), (329, 161, 409, 171)):
        value = region(items, shift, box)
        if value and not re.fullmatch(r"0+", value):
            flags.append("UNSUPPORTED_MULTIFORM_DEDUCTION_REVIEW")
            break
    # Actual checkboxes occupy the short row immediately below their labels.
    # The previous 494–528pt window overlapped the employer postal address.
    if region(items, shift, (31, 481, 201, 494)):
        flags.append("UNSUPPORTED_MULTIFORM_DEDUCTION_REVIEW")
    if (region(items, shift, (31, 161, 85, 171))
            and not fields.get("spouse_deduction_reference")):
        flags.append("UNSUPPORTED_MULTIFORM_DEDUCTION_REVIEW")
    if any(fields.get(k, 0) for k in
           ("special_relative_deduction_reference", "income_adjustment")):
        flags.append("UNSUPPORTED_MULTIFORM_DEDUCTION_REVIEW")
    # The recognized two-up layout has an abbreviated Reiwa date in
    # separate year/month/day cells. Keep the existing downstream income
    # tax reconciliation and blank-possible-amount rules unchanged.
    fields.update(extract_modern_occupancy(items, shift, year, fields))
    return year, fields, name, flags


def extract(page, text_page, shift):
    from municipality_hint import municipality_from_address
    items = glyphs(text_page, page.get_size()[1])
    year, fields, name, flags = extract_regions(items, shift)
    # The recipient address is the upper-left row, never the employer row.
    # Only the existing municipality candidate escapes this function.
    hint = municipality_from_address(region(items, shift, (68, 45, 229, 54)))
    return year, fields, name, flags, hint
