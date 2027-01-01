"""Local native-text A4 landscape two-up withholding slips.

The layout is recognized by independent headings and geometry, not by names
or amounts. Unknown layouts fail closed. Logical slots are left then right.
"""
from ctypes import cast, c_void_p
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
_SALARY_TOTALS = ("salary_gross", "salary_reference", "deductions_reference")
REQUIRED = (*_SALARY_TOTALS, "income_tax_withheld", "basic_reference")


def compact(value):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", value))


def _amount_paint_owner(text_page, index, raw):
    """Return the borrowed owner only if the glyph has an effective painting channel.

    This is a veto for nonpainting native numeric text, not an assertion of
    final rendered visibility (e.g. clipping, overpaint or background).
    In a fill+stroke mode, either actual paint channel can carry the ink.
    """
    from ctypes import byref, c_uint
    try:
        obj = raw.FPDFText_GetTextObject(text_page, index)
        if not obj:
            return None
        mode = raw.FPDFTextObj_GetTextRenderMode(obj)
        channels = []
        if mode in (raw.FPDF_TEXTRENDERMODE_FILL, raw.FPDF_TEXTRENDERMODE_FILL_STROKE,
                    raw.FPDF_TEXTRENDERMODE_FILL_CLIP, raw.FPDF_TEXTRENDERMODE_FILL_STROKE_CLIP):
            channels.append(raw.FPDFPageObj_GetFillColor)
        if mode in (raw.FPDF_TEXTRENDERMODE_STROKE, raw.FPDF_TEXTRENDERMODE_FILL_STROKE,
                    raw.FPDF_TEXTRENDERMODE_STROKE_CLIP, raw.FPDF_TEXTRENDERMODE_FILL_STROKE_CLIP):
            channels.append(raw.FPDFPageObj_GetStrokeColor)
        for get_color in channels:
            rgba = [c_uint() for _ in range(4)]
            if get_color(obj, *(byref(c) for c in rgba)) and rgba[-1].value > 0:
                return obj
        return None
    except (AttributeError, TypeError, ValueError, RuntimeError, OSError, OverflowError):
        return None


class _WitnessRestoreError(ValueError):
    """Discard this in-memory page rather than reading from a failed knockout."""


def _actual_amount_ink(page, owner, boxes, raw, *, native_owner=False, single_e03=False):
    """Bounded, same-page glyph contribution; never save the temporary PDF state."""
    from ctypes import byref, c_int
    scale = 4
    w, h = page.get_size()
    # A single E03 may live on different size forms. Apply the reader's
    # existing OCR page budget before even the small, higher-resolution crop.
    size_ok = (all(math.isfinite(v) and 0 < v <= 10_000 for v in (w,h))
               and math.ceil(w*2)*math.ceil(h*2) <= 20_000_000 if single_e03 else
               abs(w-841.89) <= 2 and abs(h-595.28) <= 2)
    if (not size_ok or page.get_rotation() != 0
            or any(abs(a-b) > .01 for a,b in zip(page.get_bbox(), (0,0,w,h)))):
        return False
    W, H = math.ceil(w*scale), math.ceil(h*scale)
    rects = [(math.floor(l*W/w), math.floor((h-t)*H/h),
              math.ceil(r*W/w), math.ceil((h-b)*H/h)) for l,b,r,t in boxes]
    x0, y0 = min(b[0] for b in rects)-1, min(b[1] for b in rects)-1
    x1, y1 = max(b[2] for b in rects)+1, max(b[3] for b in rects)+1
    if (not 0 <= x0 < x1 <= W or not 0 <= y0 < y1 <= H
            or x1-x0 > 360 or y1-y0 > 64):
        return False
    def render():
        bmp = page.render(scale=scale, crop=(x0/scale,(H-y1)/scale,(W-x1)/scale,y0/scale),
                          grayscale=True, may_draw_forms=False)
        try:
            if (bmp.width,bmp.height)!=(x1-x0,y1-y0):
                raise ValueError("UNEXPECTED_AMOUNT_CROP")
            with bmp.to_pil() as image:
                if image.mode != "L":
                    raise ValueError("UNEXPECTED_AMOUNT_BITMAP")
                return image.tobytes()
        finally:
            bmp.close()
    def state(obj, wanted):
        v = c_int()
        if not raw.FPDFPageObj_GetIsActive(obj, byref(v)):
            raise ValueError("AMOUNT_WITNESS_ACTIVE_STATE_UNKNOWN")
        return bool(v.value) == wanted

    def temporarily_off(obj, before, observe):
        # Nested counterfactuals use the same restoration invariant as the
        # original owner-only witness. Any failed restoration discards the page.
        try:
            if not raw.FPDFPageObj_SetIsActive(obj, False) or not state(obj, False):
                raise ValueError("AMOUNT_WITNESS_CANNOT_DISABLE")
            return observe()
        finally:
            try:
                restored = raw.FPDFPageObj_SetIsActive(obj, True) and state(obj, True) and render() == before
            except Exception as exc:
                raise _WitnessRestoreError("AMOUNT_WITNESS_PAGE_RESTORE_FAILED") from exc
            if not restored:
                raise _WitnessRestoreError("AMOUNT_WITNESS_PAGE_RESTORE_FAILED")

    if not state(owner, True):
        return False
    on = render()
    off = temporarily_off(owner, on, render)
    gaps = []
    # Missing-owner evidence needs dark ink on a clear background; do not
    # weaken that independent geometric match. With PDFium's direct owner,
    # allow sufficient visible luminance contrast in either direction (e.g.
    # gray or reverse print). This is a visibility veto, not OCR or proof
    # that every stroke of a partially obscured glyph survived rendering.
    for left,top,right,bottom in rects:
        xs, ys = [], []
        for y in range(top,bottom):
            for x in range(left,right):
                i = (y-y0)*(x1-x0)+(x-x0)
                if not native_owner and off[i] < 245:
                    return False
                if (abs(on[i]-off[i]) >= 32 if native_owner
                        else on[i] < 60 and off[i]-on[i] >= 180):
                    xs.append(x); ys.append(y)
        if (len(xs)<3 or (max(xs)-min(xs)+1)<.6*(right-left)
                or (max(ys)-min(ys)+1)<.6*(bottom-top)):
            return False
        if native_owner:
            # A stencil digit can have a real blank band. A gap alone must
            # never reject it. Only bounded interior gaps with ink on both
            # sides can trigger a contribution check on a later painted path.
            present = sorted(set(ys))
            for last, first in zip(present, present[1:]):
                if first-last-1 >= max(3, math.ceil(.18*(bottom-top))):
                    gaps.append((left,last+1,right,first,"horizontal"))
            # Apply the same bounded lost-ink witness to vertical gaps.
            # A blank column by itself is not evidence of overpaint.
            present = sorted(set(xs))
            for last, first in zip(present, present[1:]):
                if first-last-1 >= max(3, math.ceil(.18*(right-left))):
                    gaps.append((last+1,top,first,bottom,"vertical"))
    if native_owner and gaps:
        from ctypes import cast, c_void_p, c_float
        address = cast(owner, c_void_p).value
        later = False
        checked = 0
        members = {}
        count = raw.FPDFPage_CountObjects(page)
        if not 0 <= count <= 4096:
            return False
        for k in range(count):
            obj = raw.FPDFPage_GetObject(page,k)
            if not obj:
                return False
            if cast(obj, c_void_p).value == address:
                later = True
                continue
            if not later or raw.FPDFPageObj_GetType(obj) != raw.FPDF_PAGEOBJ_PATH:
                continue
            bounds = [c_float() for _ in range(4)]
            if not raw.FPDFPageObj_GetBounds(obj, *(byref(v) for v in bounds)):
                return False
            l,b,r,t = [v.value for v in bounds]
            if not all(map(math.isfinite,(l,b,r,t))) or l>r or b>t:
                return False
            left,top,right,bottom = (math.floor(l*W/w),math.floor((h-t)*H/h),
                                     math.ceil(r*W/w),math.ceil((h-b)*H/h))
            # A lost band can be painted by several disjoint pieces. Include
            # every genuinely overlapping later path; the bounded counterfactual
            # recovery (not box coverage) must supply actual original glyph ink.
            probes = [(x,y,X,Y,axis) for x,y,X,Y,axis in gaps if
                      min(right,X)>max(left,x) and min(bottom,Y)>max(top,y)]
            if not probes or not state(obj, True):
                continue
            checked += 1
            if checked > 8:
                return False
            def recovered(probes=probes):
                without_path = render()
                without_both = temporarily_off(owner, without_path, render)
                for x,y,X,Y,axis in probes:
                    streak = 0
                    if axis == "horizontal":
                        lines = (range((row-y0)*(x1-x0)+x-x0,
                                       (row-y0)*(x1-x0)+X-x0) for row in range(y,Y))
                    else:
                        lines = (((row-y0)*(x1-x0)+col-x0 for row in range(y,Y))
                                 for col in range(x,X))
                    for line in lines:
                        found = any(abs(without_path[i]-without_both[i]) >= 32 for i in line)
                        streak = streak+1 if found else 0
                        if streak >= 3:
                            return True
                return False
            if temporarily_off(obj, on, recovered):
                return False
            for gap in probes:
                members.setdefault(gap, []).append(obj)
        # Two opaque paint objects can conceal one another: removing either
        # alone need not reveal any original ink. Group ONLY paths overlapping
        # the same missing band. Share equivalent groups between glyphs, and
        # cap nested crops on unusual pages instead of inferring a tax amount.
        groups = {}
        for gap, objects in members.items():
            if len(objects) > 1:
                ids = tuple(cast(obj, c_void_p).value for obj in objects)
                groups.setdefault(ids,(objects,[]))[1].append(gap)
        if sum(len(objects)+2 for objects,_ in groups.values()) > 24:
            return False
        for objects, group_gaps in groups.values():
            def without_stack(index):
                if index == len(objects):
                    return recovered(group_gaps)
                before = on if index == 0 else render()
                return temporarily_off(objects[index], before, lambda: without_stack(index+1))
            if without_stack(0):
                return False
    return True


def _plain_amount_without_char_owner(tp, glyphs, x0, x1, raw):
    """Compatibility path for PDFium without the char-to-object API.

    Accept only a whole ASCII amount, independently matched to one plain
    top-level black text object by *both* native text and its entire ink
    envelope. Never synthesize an owner for cross-boundary run detection.
    This is a source paint check, not proof of final rendered appearance.
    """
    from ctypes import byref, c_int, c_uint
    try:
        if not 1 <= len(glyphs) <= 16:
            return False
        token = "".join(char for char, _ in glyphs)
        if not re.fullmatch(r"[0-9,]+", token):
            return False
        boxes = [box for _, box in glyphs]
        extent = (min(b[0] for b in boxes), min(b[1] for b in boxes),
                  max(b[2] for b in boxes), max(b[3] for b in boxes))
        if not x0 < extent[0] < extent[2] < x1:
            return False
        page = tp.page
        if not 1 <= raw.FPDFPage_CountObjects(page) <= 4096 or raw.FPDFPage_GetAnnotCount(page) != 0:
            return False
        owner = None
        for obj in page.get_objects(max_depth=1, textpage=tp):
            if obj.type == raw.FPDF_PAGEOBJ_FORM:
                return False  # Do not infer a nested/transformed owner.
            bounds = obj.get_bounds()
            if not all(map(math.isfinite, bounds)) or bounds[0] > bounds[2] or bounds[1] > bounds[3]:
                return False
            if not _intersects(extent, bounds):
                continue
            if (owner is not None or obj.type != raw.FPDF_PAGEOBJ_TEXT
                    or any(abs(a-b) > 0.01 for a,b in zip(extent, bounds))
                    or not 2 < raw.FPDFTextObj_GetText(obj, tp, None, 0) <= 40
                    or obj.extract().strip(" ") != token):
                return False
            owner = obj
        if owner is None:
            return False
        active, rgba = c_int(), [c_uint() for _ in range(4)]
        clip = raw.FPDFPageObj_GetClipPath(owner)
        return bool(raw.FPDFPageObj_GetIsActive(owner, byref(active)) and active.value
                    and raw.FPDFTextObj_GetTextRenderMode(owner) == raw.FPDF_TEXTRENDERMODE_FILL
                    and raw.FPDFPageObj_CountMarks(owner) == 0 and not raw.FPDFPageObj_HasTransparency(owner)
                    # 0 paths can be a text clipping mask, not an empty clip.
                    # A negative count alone does not prove appearance.
                    and not (clip and raw.FPDFClipPath_CountPaths(clip) >= 0)
                    and raw.FPDFPageObj_GetFillColor(owner, *(byref(c) for c in rgba))
                    and [c.value for c in rgba] == [0, 0, 0, 255]
                    and _actual_amount_ink(page, owner, boxes, raw))
    except _WitnessRestoreError:
        raise
    except (AttributeError, ImportError, TypeError, ValueError, RuntimeError, OSError, OverflowError):
        return False


def _annotation_over_amounts(page, height, fields, raw):
    """Never initialize form actions to make a native-text amount readable.

    The bounded renderer does not draw interactive form fields. Even a
    blank-valued widget can paint an opaque appearance over the printed
    amount. Any annotation intersecting a protected field makes that field
    unverifiable; a resolved annotation elsewhere does not affect it.
    """
    from ctypes import byref
    all_keys = {k for k, *_ in fields}
    blocked = set()
    try:
        n = raw.FPDFPage_GetAnnotCount(page)
        if not 0 <= n <= 4096:
            return all_keys
        for i in range(n):
            annotation = raw.FPDFPage_GetAnnot(page, i)
            if not annotation:
                return all_keys
            try:
                rect = raw.FS_RECTF()
                if not raw.FPDFAnnot_GetRect(annotation, byref(rect)):
                    return all_keys
                box = (rect.left, height-rect.top, rect.right, height-rect.bottom)
                if (not all(map(math.isfinite,box)) or box[0] > box[2] or box[1] > box[3]):
                    return all_keys
                blocked.update(key for key, *field in fields if _intersects(box,field))
            finally:
                raw.FPDFPage_CloseAnnot(annotation)
    except (AttributeError, TypeError, ValueError, RuntimeError, OSError, OverflowError):
        return all_keys
    return blocked


_NAME_RECT = (252, 78, 405, 90)


def _plain_name_owner(tp, cells, raw):
    # Old PDFium: bind one complete ordinary native text object, not nearby ink.
    from ctypes import byref, c_uint
    boxes = [b for _, b, _, _ in cells]
    extent = (min(b[0] for b in boxes), min(b[1] for b in boxes),
              max(b[2] for b in boxes), max(b[3] for b in boxes))
    ordered = "".join(c for c, *_ in sorted(cells, key=lambda v: v[1][0]))
    if not 1 <= raw.FPDFPage_CountObjects(tp.page) <= 4096:
        return None
    owner = None
    for obj in tp.page.get_objects(max_depth=1, textpage=tp):
        if obj.type == raw.FPDF_PAGEOBJ_FORM:
            return None
        b = obj.get_bounds()
        if not all(map(math.isfinite, b)) or b[0] > b[2] or b[1] > b[3]:
            return None
        if not _intersects(b, extent):
            continue
        if (owner is not None or obj.type != raw.FPDF_PAGEOBJ_TEXT
                or any(abs(q-r) > .01 for q, r in zip(b, extent))
                or not 2 < raw.FPDFTextObj_GetText(obj, tp, None, 0) <= 164
                or obj.extract().replace(" ", "").replace("　", "") != ordered):
            return None
        clip = raw.FPDFPageObj_GetClipPath(obj)
        rgba = [c_uint() for _ in range(4)]
        if (raw.FPDFTextObj_GetTextRenderMode(obj) != raw.FPDF_TEXTRENDERMODE_FILL
                or raw.FPDFPageObj_CountMarks(obj) or raw.FPDFPageObj_HasTransparency(obj)
                or (clip and raw.FPDFClipPath_CountPaths(clip) >= 0)
                or not raw.FPDFPageObj_GetFillColor(obj, *(byref(x) for x in rgba))
                or [x.value for x in rgba] != [0, 0, 0, 255]):
            return None
        owner = obj
    return owner


def _name_has_outside_continuation(cells, outside, rect):
    """Veto a truncated recipient, never append omitted glyphs.

    Same-baseline characters of a selected source owner elsewhere in the
    native row invalidate its completeness. Separate owners are ambiguous
    at a horizontal edge only if adjacent. A nearby second baseline in
    the name column is also ambiguous if it is part of that owner, or
    aligned, ordinary-size ideographic text consistent with a wrapped name.
    Small reading notes and the known small-print income labels are not
    evidence of a second name. This does not certify arbitrary typography,
    unknown scripts, or every possible multi-line name arrangement.
    """
    if len(outside) > 256:
        return True
    left = min(cells, key=lambda c: c[1][0])
    right = max(cells, key=lambda c: c[1][2])
    ids = {cast(c[2], c_void_p).value for c in cells if c[2]}
    for char, box, owner, baseline in outside:
        midpoint = (box[0]+box[2])/2
        same_owner = owner and cast(owner, c_void_p).value in ids
        if rect[0] <= midpoint < rect[2]:
            # At most 18pt around the recognised name band is inspected.
            # Direct ownership alone can establish that the field omitted
            # part of its own source object. Across separate text objects
            # use only a manifest second, comparable-sized ideograph row.
            for cell in cells:
                _, b, selected_owner, selected_baseline = cell
                same_line_distance = (abs(baseline-selected_baseline) if baseline is not None else
                                      abs((box[1]+box[3]-b[1]-b[3])/2))
                if same_owner and selected_owner and (
                        cast(owner, c_void_p).value == cast(selected_owner, c_void_p).value
                        and same_line_distance <= 18):
                    return True
                h, inner_h = box[3]-box[1], b[3]-b[1]
                x_overlap = min(box[2], b[2])-max(box[0], b[0])
                y_gap = max(box[1], b[1])-min(box[3], b[3])
                if (unicodedata.name(char, "").startswith("CJK UNIFIED IDEOGRAPH-")
                        and 1 < same_line_distance <= 16
                        and h >= 8 and .78*inner_h <= h <= 1.3*inner_h
                        and x_overlap >= .5*min(box[2]-box[0], b[2]-b[0])
                        and y_gap <= 6):
                    return True
            continue
        anchor = left if midpoint < rect[0] else right
        same_row = (abs(baseline-anchor[3]) <= 1 if baseline is not None else
                    abs((box[1]+box[3]-anchor[1][1]-anchor[1][3])/2) <= 2)
        if not same_row:
            continue
        if same_owner:
            return True
        gap = anchor[1][0]-box[2] if midpoint < rect[0] else box[0]-anchor[1][2]
        if gap <= 4:
            return True
    return False

def _name_ink_ok(tp, cells, outside, rect, height, raw):
    # Only validate the logical slot currently being read. No text is filled,
    # guessed, logged or reassigned from its neighbour. Reject ambiguous rows.
    try:
        if not 1 <= len(cells) <= 40 or any(c is None for c in cells):
            return False
        if _annotation_over_amounts(tp.page, height, [('recipient', *rect)], raw):
            return False
        if max(c[3] for c in cells) - min(c[3] for c in cells) > 1:
            return False
        boxes = sorted((c[1] for c in cells), key=lambda b: b[0])
        if any(b[0] < rect[0] - .5 or b[2] > rect[2] + .5 for b in boxes):
            return False
        if any(min(a[2], b[2]) - b[0] >= .4 * min(a[2]-a[0], b[2]-b[0])
               for a,b in zip(boxes, boxes[1:])):
            return False
        if _name_has_outside_continuation(cells, outside, rect):
            return False
        direct = callable(getattr(raw, 'FPDFText_GetTextObject', None))
        fallback = None if direct else _plain_name_owner(tp, cells, raw)
        for _, box, owner, _ in cells:
            obj = owner if direct else fallback
            if not obj or not _actual_amount_ink(tp.page, obj, [box], raw, native_owner=True):
                return False
        return True
    except _WitnessRestoreError:
        raise
    except (AttributeError, ImportError, TypeError, ValueError, OSError, RuntimeError, OverflowError):
        return False


def glyphs(text_page, height, *, remark_spaces=None, g46_run_marks=None,
           g47_run_marks=None, amount_paint_check=None, name_paint_check=None, salary_slot=None):
    import pypdfium2.raw as raw
    salary_run = ([] if salary_slot is not None and
                  callable(getattr(raw, "FPDFText_GetTextObject", None)) else None)
    keep_runs = salary_run is not None or g46_run_marks is not None or g47_run_marks is not None
    get_text_object = getattr(raw, "FPDFText_GetTextObject", None) if keep_runs else None
    fallback_ink = {} if amount_paint_check is not None and not callable(
        getattr(raw, "FPDFText_GetTextObject", None)) else None
    # Bounding a group by field, and then by native owner, lets the final
    # bitmap witness distinguish visible digits from text merely extractable
    # behind another object. No PDF handles escape this page read.
    native_ink = {} if amount_paint_check is not None and fallback_ink is None else None
    if native_ink is not None:
        fields, failed = amount_paint_check
        failed.update(_annotation_over_amounts(text_page.page, height, fields, raw))
    count = text_page.count_chars()
    if not 0 <= count <= 100_000:
        raise ValueError("PDF_TEXT_OUTSIDE_SUPPORTED_RANGE")
    result = []
    layout_cells = {}
    pending_space = False
    generated_run_blanks = 0
    for index in range(count):
        code = raw.FPDFText_GetUnicode(text_page, index)
        if not 0 < code <= 0x10ffff:
            continue
        char = chr(code)
        generated = raw.FPDFText_IsGenerated(text_page, index) == 1
        if char.isspace():
            if generated and keep_runs:
                # PDFium may synthesize a blank for an unprinted TJ pen
                # adjustment. It is not a separator in the source text.
                generated_run_blanks += 1
            if remark_spaces is not None and char in (" ", "　", "\u00a0") and not generated:
                pending_space = True
            continue
        if generated:
            continue
        left, bottom, right, top = text_page.get_charbox(index)
        if (right <= left or top <= bottom or
                not all(map(math.isfinite, (left, bottom, right, top)))):
            continue
        center_y = height - (bottom+top)/2
        if pending_space and result and remark_spaces is not None:
            previous = result[-1]
            if (compact(previous[2]).isdigit() and compact(char).isdigit()
                    and abs(previous[1] - center_y) <= 3 and 0 < left - previous[4] <= 22):
                # Preserve an actual printed digit-to-digit separator as
                # independent evidence. It can veto G46, never join digits.
                remark_spaces.append(((previous[4] + left)/2, (previous[1] + center_y)/2,
                                      " ", previous[4], left))
        pending_space = False
        item = ((left+right)/2, center_y, char, left, right)
        result.append(item)
        if (salary_slot is not None and salary_slot[0] <= item[0] < salary_slot[1]
                and REGIONS["salary_gross"][1] <= center_y < REGIONS["salary_gross"][3]
                and char in _G46_RUN_SYMBOLS):
            # Ink edges of e.g. a narrow '1' leave side bearings. Ask PDFium
            # for this actual glyph's font-layout cell; do not invent a font
            # size or interpret an unrelated column's width as spacing.
            try:
                xl, _, xr, _ = text_page.get_charbox(index, loose=True)
                if math.isfinite(xl) and math.isfinite(xr) and xl <= item[0] < xr:
                    layout_cells[id(item)] = (xl, xr)
            except (AttributeError, TypeError, ValueError, RuntimeError, OSError, OverflowError):
                pass  # Unknown layout cannot justify separating an unexplained neighbor.
        if name_paint_check is not None:
            rect, cells, outside = name_paint_check
            inside_x = rect[0] <= item[0] < rect[2]
            inside = inside_x and rect[1] <= center_y < rect[3]
            # Include a narrow band around the row for out-of-column ink,
            # rather than demanding exact matching glyph heights.
            edge = ((not inside_x and rect[1]-2 <= center_y < rect[3]+2)
                    or (inside_x and not inside and rect[1]-18 <= center_y < rect[3]+18))
            if (inside and len(cells) <= 40) or (edge and len(outside) <= 256):
                from ctypes import byref, c_double
                x_origin, y_origin = c_double(), c_double()
                origin = (raw.FPDFText_GetCharOrigin(text_page, index, byref(x_origin), byref(y_origin))
                          and math.isfinite(y_origin.value))
                box = (left, bottom, right, top)
                if inside:
                    owner = _amount_paint_owner(text_page, index, raw)
                    cells.append((char, box, owner, y_origin.value) if origin else None)
                elif edge:
                    get_owner = getattr(raw, 'FPDFText_GetTextObject', None)
                    try:
                        owner = get_owner(text_page, index) if callable(get_owner) else None
                    except (AttributeError, TypeError, ValueError, RuntimeError, OSError, OverflowError):
                        owner = None
                    outside.append((char, box, owner, y_origin.value if origin else None))
        if amount_paint_check is not None:
            boxes, failed = amount_paint_check
            for key, left_x, top_y, right_x, bottom_y in boxes:
                if (top_y <= center_y < bottom_y and left_x <= item[0] < right_x
                        and key not in failed and re.fullmatch(r"[0-9,]+", compact(char))):
                    if fallback_ink is not None:
                        cell = fallback_ink.setdefault(key, [])
                        if len(cell) < 17:
                            cell.append((char, (left, bottom, right, top)))
                        continue
                    owner = _amount_paint_owner(text_page, index, raw)
                    cell = native_ink.setdefault(key, [])
                    if owner is None or len(cell) >= 16:
                        failed.add(key)
                    else:
                        cell.append((owner, (left, bottom, right, top)))
        marked_basic = (g46_run_marks is not None and char in _G46_RUN_SYMBOLS
                        and REGIONS["basic_reference"][1] <= center_y < REGIONS["basic_reference"][3])
        marked_adjustment = (g47_run_marks is not None and char in _G47_RUN_SYMBOLS
                             and REGIONS["income_adjustment"][1] <= center_y < REGIONS["income_adjustment"][3])
        marked_salary = (salary_run is not None and salary_slot[0] <= item[0] < salary_slot[1]
                         and char in _G46_RUN_SYMBOLS
                         and REGIONS["salary_gross"][1] <= center_y < REGIONS["salary_gross"][3])
        if marked_basic or marked_adjustment or marked_salary:
            # The optional native page handle is borrowed. Keep only an
            # in-call identity and never return it as source evidence.
            ident = cast(get_text_object(text_page, index), c_void_p).value if get_text_object else None
            marking = (index - generated_run_blanks, item, ident)
            if marked_salary:
                salary_run.append(marking)
            if marked_basic:
                g46_run_marks.append(marking)
            if marked_adjustment:
                g47_run_marks.append(marking)
    if native_ink or fallback_ink:
        fields, failed = amount_paint_check
        # A per-owner knockout can credit the same visible numeral twice.
        # For G04/G05/G06 also require separate digits in the fallback path.
        # Preserve the established native-owner G08 check unchanged.
        salary_owners = _salary_column_owners(result, salary_run, fields) if salary_run else ()
        g06 = next((box for k,*box in fields if k == "deductions_reference"), None)
        payroll = {k: box for k,*box in fields if k in (*_SALARY_TOTALS, "income_tax_withheld")}
        split = _salary_split_fragments(result, payroll, salary_slot, layout_cells) if salary_slot else set()
        for key, *box in fields:
            if key in failed:
                continue
            if key in split:
                failed.add(key)
            elif key in _SALARY_TOTALS:
                ink = region_glyphs(result, 0, box)
                if (overlapping_amount_digits(result, 0, box)
                        or (salary_run and (
                            _amount_cuts_connected_glyph(result, 0, box, ink, outside_only=True)
                            or _amount_run_crosses_edge(salary_run, 0, box, salary_columns=salary_owners)))):
                    # Never crop a printed amount to the in-cell suffix/prefix.
                    # Nor borrow an outside digit or infer a replacement.
                    failed.add(key)
            elif key == "income_tax_withheld" and native_ink:
                # G06 shares this edge with G08. On a proven same-owner
                # crossing, do not expose the displaced digit in the tax field,
                # even though that recipient is already held for the G06 read.
                if (overlapping_amount_digits(result, 0, box) or
                        (salary_run and g06 and _amount_run_crosses_edge(
                            salary_run, 0, box, salary_columns=salary_owners, only_neighbor=g06))):
                    failed.add(key)
    if native_ink:
        for key, cell in native_ink.items():
            if key in failed:
                continue
            by_owner = {}
            for owner, box in cell:
                by_owner.setdefault(cast(owner, c_void_p).value, (owner, []))[1].append(box)
            try:
                if not all(_actual_amount_ink(text_page.page, obj, boxes, raw, native_owner=True)
                           for obj, boxes in by_owner.values()):
                    failed.add(key)
            except _WitnessRestoreError:
                raise
            except (AttributeError, ImportError, TypeError, ValueError, RuntimeError, OSError, OverflowError):
                failed.add(key)
    if fallback_ink:
        boxes, failed = amount_paint_check
        for key, left_x, _, right_x, _ in boxes:
            if key in fallback_ink and key not in failed and not _plain_amount_without_char_owner(
                    text_page, fallback_ink[key], left_x, right_x, raw):
                failed.add(key)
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


# Only the native printed footer with adjacent vertical 寡婦 / ひとり親 /
# 勤労学生 labels can yield a marked-field candidate. It cannot establish
# tax eligibility, a local-tax assessment date, or the meaning of an empty box.
_RELIEF_LABELS = ("寡婦", "ひとり親", "勤労学生")
_RELIEF_MARKS = frozenset("○◯〇●✓✔☑■")



# A printed remark can disclose facts outside the ordinary salary-only
# calculation. This is a veto, never a legal finding or a new tax field.
# NTA withholding-slip instructions, item (18)(ホ)(ル)(ワ).
_REMARKS_SPECIAL = re.compile(
    r"(?:租税特別措置法|措置法|措法)(?:第)?41(?:条)?の3の12(?![0-9の])"
    r"|(?:租税特別措置法|措置法|措法)(?:第)?41(?:条)?の15の5(?:第)?1項適用"
    r"|所得金額調整控除(?:額|適用|:?[0-9])"
    r"|乙欄適用者"
    r"|租税条約(?:の規定)?(?:により|による|適用により|適用による)?(?:所得税(?:の)?)?(?:免除|免税)"
    r"|条約(?:第)?[0-9]{1,3}条(?:の[0-9]{1,3})?(?:(?:第)?[0-9]{1,3}項)?(?:に?該当|適用)"
)
_REMARKS_LABEL = re.compile(r"^\(摘要\)|^摘要(?::|$)")
_PENSION_REMARK_AMOUNT = re.compile(
    r"^公的年金等(?:に係る|の)雑所得(?:の金額|額)?:[ \t]*"
    r"([0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,12}(?:\.[0-9]{1,6}(?=万円))?)(?:万円|円)?[。.]?$"
)
_REMARKS_END = re.compile(r"^(?:新生命保険料|旧生命保険料|介護医療保険料|住宅借入金等特別控除可能額)")


def _remarks_lines(items):
    # Join glyphs on the same row, but do not invent a phrase by bridging
    # large visual gaps or concatenating the printed columns.
    rows = []
    for g in sorted(items, key=lambda g: (g[1], g[0])):
        if not rows or g[1] - rows[-1][0] > 3:
            rows.append((g[1], []))
        rows[-1][1].append(g)
    lines = []
    for y, glyph_row in rows:
        glyph_row.sort(key=lambda g: g[0])
        chunks = []
        previous_right = None
        for g in glyph_row:
            if previous_right is None or g[3] - previous_right > 14:
                chunks.append((g[3], []))
            chunks[-1][1].append(g[2])
            previous_right = g[4]
        lines.append((y, [(x, unicodedata.normalize("NFKC", "".join(chars))) for x, chars in chunks]))
    return lines


def remarks_review_flags(items, *, height, width, shift=None, slot_bounds=None, page=None):
    if shift is not None:
        # This window follows the already checked two-up grid only.
        left, right = slot_bounds
        lines = _remarks_lines(g for g in items
                               if max(left, shift + 26) <= g[0] < min(right, shift + 409)
                               and 202 <= g[1] < 253)
        bounds = (max(left, shift + 26), 202, min(right, shift + 409), 253)
        pension_lines = lines
    else:
        lines = _remarks_lines(g for g in items
                               if 0 <= g[0] < width and height * .12 <= g[1] <= height * .82)
        labels = [(y, x) for y, chunks in lines for x, text in chunks
                  if x <= width * .45 and _REMARKS_LABEL.match(text)]
        if len(labels) != 1:
            # In an already identified single slip, missing/duplicated labels
            # are not proof that a visible exception belongs to no one.
            # Use only explicit, same-line evidence from the body as a veto;
            # the ordinary printed adjustment heading is not entered evidence.
            unlocated = [(y, [(x, text) for x, text in chunks if width * .02 <= x <= width * .9])
                         for y, chunks in lines if height * .15 <= y <= height * .62]
            if _has_remarks_exception(unlocated, without_anchor=True):
                return ["UNSUPPORTED_WITHHOLDING_REMARKS_LAYOUT_REVIEW"]
            # No reliable title: do not call the lost text a remark. A painted
            # unreadable object in the same plausible body area prevents clearance.
            if page is not None and has_unavailable_native_text(page, height,
                    [(width * .02, height * .15, width * .9, height * .62)]):
                return ["UNSUPPORTED_NATIVE_BODY_TEXT_UNREADABLE"]
            return []
        start, left = labels[0]
        bottom = start + min(62, height * .1)
        for y, chunks in lines:
            if start + 4 < y < bottom and any(_REMARKS_END.match(text) for _, text in chunks):
                bottom = y
                break
        # A full-width opening parenthesis moves the ink of the recognized
        # title rightward of a normally aligned body start. The allowance
        # is local to this exact pension cue, not other remarks parsing.
        pension_lines = [(y, [(x, text) for x, text in chunks if left - 7 <= x < width * .97])
                         for y, chunks in lines if start - 2 <= y < bottom]
        bounds = (left - 7, start - 2, width * .97, bottom)
        lines = [(y, [(x, text) for x, text in chunks if left - 3 <= x < width * .97])
                 for y, chunks in lines if start - 2 <= y < bottom]
    hold = _has_remarks_exception(lines) or _has_positive_pension_remark(pension_lines)
    if hold:
        return ["UNSUPPORTED_WITHHOLDING_REMARKS_REVIEW"]
    if page is not None and has_unavailable_native_text(page, height, [bounds]):
        return ["UNSUPPORTED_WITHHOLDING_REMARKS_TEXT_UNREADABLE"]
    return []


def _has_positive_pension_remark(lines):
    # Pension miscellaneous income is outside this salary-only branch. A
    # positive explicit amount in a located remarks chunk is a veto only;
    # no merging across rows/columns and no amount or status is exported.
    return any((cue := _PENSION_REMARK_AMOUNT.fullmatch(
                   _REMARKS_LABEL.sub("", text, count=1).lstrip(": ").strip()))
               and re.search(r"[1-9]", cue[1]) is not None
               for _, chunks in lines for _, text in chunks)


def _has_remarks_exception(lines, *, without_anchor=False):
    def entered(text):
        # Short working notes are only cues within a located remarks field,
        # not ordinary printed "乙欄" labels elsewhere in the slip.
        if not without_anchor and re.fullmatch(
                r"乙欄(?:適用)?", _REMARKS_LABEL.sub("", text, count=1).lstrip(":")):
            return True
        for match in _REMARKS_SPECIAL.finditer(text):
            if (match.group() == "所得金額調整控除額"
                    and not re.match(r":? *[0-9]", text[match.end():])):
                continue
            return True
        return False
    previous = None
    for y, chunks in lines:
        for x, text in chunks:
            # The NTA's R8 remarks example appends "(調整)" after a name.
            # An exact printed token is only a review cue in a located
            # remarks field, not proof of the named person, amount, or eligibility.
            # Unlike a longer phrase, do not synthesize this short token across rows.
            if entered(text) or (not without_anchor and "(調整)" in text):
                return True
            # A wrapped statement can be a veto only across adjacent lines
            # in the same visual column. Never expose raw remark text.
            if previous is not None and 3 < y - previous[0] <= 15:
                for old_x, old_text in previous[1]:
                    if abs(old_x - x) <= 12 and entered(old_text + text):
                        return True
        previous = (y, chunks)
    return False


def _vertical_footer_labels(items, label):
    by_character = {char: [g for g in items if g[2] == char] for char in label}
    if any(len(group) > 96 for group in by_character.values()):
        return []
    result = []
    for start in by_character[label[0]]:
        last = start
        for char in label[1:]:
            matches = [g for g in by_character[char]
                       if abs(g[0] - start[0]) <= 3 and 3 <= g[1] - last[1] <= 33]
            if len(matches) != 1:
                break
            last = matches[0]
        else:
            result.append((start[0], start[1], last[1]))
    return result


def _intersects(box, target):
    return (min(box[2], target[2]) > max(box[0], target[0])
            and min(box[3], target[3]) > max(box[1], target[1]))


def _is_cell_rule(obj, geometry, box, raw):
    # An ordinary unfilled, straight cell outline can be about as small
    # as a large mark. Do not mistake its paper ruling for entered content.
    from ctypes import byref, c_float, c_int
    left, top, right, bottom = geometry
    if not (abs(left - box[0]) <= 2 and abs(right - box[2]) <= 2
            and top <= box[1] + 2 and bottom >= box[3] - 2):
        return False
    fill, stroke = c_int(), c_int()
    if (not raw.FPDFPath_GetDrawMode(obj, byref(fill), byref(stroke))
            or fill.value != raw.FPDF_FILLMODE_NONE or not stroke.value
            or raw.FPDFPath_CountSegments(obj) not in (4, 5)):
        return False
    points = []
    for index in range(raw.FPDFPath_CountSegments(obj)):
        segment = raw.FPDFPath_GetPathSegment(obj, index)
        x, y = c_float(), c_float()
        kind = raw.FPDF_SEGMENT_MOVETO if index == 0 else raw.FPDF_SEGMENT_LINETO
        if (not segment or raw.FPDFPathSegment_GetType(segment) != kind
                or not raw.FPDFPathSegment_GetPoint(segment, byref(x), byref(y))):
            return False
        points.append((x.value, y.value))
    return (len(set(points)) == 4
            and (len(points) == 4 or points[-1] == points[0])
            and all((a[0] == b[0]) != (a[1] == b[1])
                    for a, b in zip(points[:4], points[1:4] + points[:1])))


def _has_relief_graphics(page, height, boxes, *, short_horizontal_rule=None, ignored=frozenset()):
    # PDF paths, images and visible annotations can contain a mark with no
    # Unicode text. Their existence permits a review flag, not a classification.
    from ctypes import byref, c_int
    import pypdfium2.raw as raw
    path, img, form = raw.FPDF_PAGEOBJ_PATH, raw.FPDF_PAGEOBJ_IMAGE, raw.FPDF_PAGEOBJ_FORM
    for obj in page.get_objects(filter=[path, img, form], max_depth=1):
        if ignored and cast(obj.raw, c_void_p).value in ignored:
            continue
        left, bottom, right, top = obj.get_bounds()
        if not all(map(math.isfinite, (left, bottom, right, top))):
            return True
        geometry = (left, height - top, right, height - bottom)
        for box in boxes:
            if not _intersects(geometry, box):
                continue
            if obj.type == path:
                # Only thin axis-aligned rules (or the unfilled cell outline)
                # can be ignored. A diagonal check can cross a cell boundary.
                w, h = right - left, top - bottom
                if ((h <= 2.5 and w >= (box[2] - box[0]) * 0.8)
                        or (w <= 2.5 and h >= (box[3] - box[1]) * 0.8)):
                    continue
                # G26 fonts/amounts can occupy only part of the search band.
                # A short horizontal rule is ignored only if it is one stroke.
                if short_horizontal_rule is not None and h <= 2.5 and w >= short_horizontal_rule:
                    fill, stroke = c_int(), c_int()
                    if (raw.FPDFPath_CountSegments(obj) == 2
                            and raw.FPDFPath_GetDrawMode(obj, byref(fill), byref(stroke))
                            and fill.value == raw.FPDF_FILLMODE_NONE and stroke.value):
                        continue
                inset = (box[0] + 1.5, box[1] + 1.5, box[2] - 1.5, box[3] - 1.5)
                if not _intersects(geometry, inset) or _is_cell_rule(obj, geometry, box, raw):
                    continue
            return True
    count = raw.FPDFPage_GetAnnotCount(page)
    if count < 0:
        return True
    for i in range(count):
        annotation = raw.FPDFPage_GetAnnot(page, i)
        if not annotation:
            return True
        try:
            rect = raw.FS_RECTF()
            if not raw.FPDFAnnot_GetRect(annotation, byref(rect)):
                return True
            box = (rect.left, height - rect.top, rect.right, height - rect.bottom)
            if not all(map(math.isfinite, box)) or any(_intersects(box, b) for b in boxes):
                return True
        finally:
            raw.FPDFPage_CloseAnnot(annotation)
    return False


def _slot_boxes(boxes, slot_bounds):
    if slot_bounds is None:
        return boxes
    left, right = slot_bounds
    return [(max(x0, left), y0, min(x1, right), y1) for x0, y0, x1, y1 in boxes
            if max(x0, left) < min(x1, right)]


def has_unavailable_native_text(page, height, boxes, *, amount_x_domain=None):
    """Recognize one lost native-text signal in the caller's checked regions."""
    from ctypes import byref, c_float, c_uint
    import pypdfium2.raw as raw

    def matrix_of(obj):
        m = raw.FS_MATRIX()
        if not raw.FPDFPageObj_GetMatrix(obj, byref(m)):
            return None
        if (not all(map(math.isfinite, (m.a, m.b, m.c, m.d, m.e, m.f)))
                or m.a * m.d == m.b * m.c):
            return None
        return m

    def has_zero_alpha(getter, obj):
        r, g, b, alpha = c_uint(), c_uint(), c_uint(), c_uint()
        return getter(obj, byref(r), byref(g), byref(b), byref(alpha)) and alpha.value == 0

    def candidate_reaches_box(obj, font, x, y, linear):
        # A vanished horizontal CJK character can start outside an amount
        # rectangle even though its original ink overlaps the rectangle.
        # Use the object's font size, vertical font metrics and full affine
        # placement to bound ONE plausible em of ink. This only vetoes;
        # neither the missing character nor a tax value is reconstructed.
        size, asc, desc = c_float(), c_float(), c_float()
        if not raw.FPDFTextObj_GetFontSize(obj, byref(size)) or not math.isfinite(size.value):
            return True  # No measurable extent to clear this owned amount.
        if size.value == 0:
            return False
        em = abs(size.value)
        top = (max(em, asc.value) if raw.FPDFFont_GetAscent(font, em, byref(asc))
               and math.isfinite(asc.value) else em)
        below = (min(0, desc.value) if raw.FPDFFont_GetDescent(font, em, byref(desc))
                 and math.isfinite(desc.value) else -em)
        a, b, c, d = linear if size.value > 0 else tuple(-v for v in linear)
        corners = [(x + a*u + c*v, y - b*u - d*v)
                   for u in (0, em) for v in (below, top)]
        if not all(math.isfinite(z) for pt in corners for z in pt):
            return True
        # Separating axes of both convex quadrilaterals. Do not veto an
        # unrelated cell in the unused corner of a rotated/sheared AABB.
        for x0, y0, x1, y1 in boxes:
            cell = ((x0, y0), (x1, y0), (x0, y1), (x1, y1))
            for nx, ny in ((1,0), (0,1), (b,a), (d,c)):
                glyph_proj = [px*nx + py*ny for px,py in corners]
                cell_proj = [px*nx + py*ny for px,py in cell]
                if max(glyph_proj) <= min(cell_proj) or max(cell_proj) <= min(glyph_proj):
                    break
            else:
                return True
        return False

    fill_modes = (raw.FPDF_TEXTRENDERMODE_FILL, raw.FPDF_TEXTRENDERMODE_FILL_STROKE,
                  raw.FPDF_TEXTRENDERMODE_FILL_CLIP, raw.FPDF_TEXTRENDERMODE_FILL_STROKE_CLIP)
    stroke_modes = (raw.FPDF_TEXTRENDERMODE_STROKE, raw.FPDF_TEXTRENDERMODE_FILL_STROKE,
                    raw.FPDF_TEXTRENDERMODE_STROKE_CLIP, raw.FPDF_TEXTRENDERMODE_FILL_STROKE_CLIP)
    text_page = None
    try:
        for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_TEXT], max_depth=8):
            left, bottom, right, top = obj.get_bounds()
            if not all(map(math.isfinite, (left, bottom, right, top))):
                continue
            # A substituted font can omit the glyph entirely. The text
            # object survives, but its ink box then collapses to its origin.
            if left != right or bottom != top:
                continue
            local = matrix_of(obj)
            if local is None or abs(local.e - left) > 0.01 or abs(local.f - bottom) > 0.01:
                continue
            # A child's collapsed bbox is in its container coordinates,
            # not page coordinates. Apply each containing Form's full
            # affine transform exactly once, from innermost to outermost.
            x, ink_y = left, bottom
            a, b, c, d = local.a, local.b, local.c, local.d
            container = obj.container
            transform_valid = True
            for _ in range(obj.level):
                if container is None or (parent := matrix_of(container)) is None:
                    transform_valid = False
                    break
                x, ink_y = (parent.a * x + parent.c * ink_y + parent.e,
                            parent.b * x + parent.d * ink_y + parent.f)
                if amount_x_domain is not None:
                    a, b, c, d = (parent.a*a + parent.c*b, parent.b*a + parent.d*b,
                                  parent.a*c + parent.c*d, parent.b*c + parent.d*d)
                container = container.container
            if not transform_valid or container is not None or not all(map(math.isfinite, (x, ink_y))):
                continue
            y = height - ink_y
            inside = any(x0 <= x < x1 and y0 <= y < y1 for x0, y0, x1, y1 in boxes)
            if amount_x_domain is not None and not amount_x_domain[0] <= x < amount_x_domain[1]:
                continue
            if not inside and amount_x_domain is None:
                continue
            mode = raw.FPDFTextObj_GetTextRenderMode(obj)
            fills, strokes = mode in fill_modes, mode in stroke_modes
            if not (fills or strokes):
                continue
            if ((not fills or has_zero_alpha(raw.FPDFPageObj_GetFillColor, obj))
                    and (not strokes or has_zero_alpha(raw.FPDFPageObj_GetStrokeColor, obj))):
                continue
            font = raw.FPDFTextObj_GetFont(obj)
            if not font or raw.FPDFFont_GetIsEmbedded(font) != 0:
                continue
            # PDF font-descriptor bit 3 is Symbolic. Ordinary Latin or
            # embedded whitespace is not evidence that a mark disappeared.
            flags = raw.FPDFFont_GetFlags(font)
            if flags < 0 or not flags & 4:
                continue
            if text_page is None:
                text_page = page.get_textpage()
            if raw.FPDFTextObj_GetText(obj, text_page, None, 0) > 2:
                continue
            # This is a renderer coverage probe, not a guess at the lost
            # character. A normal Japanese font may have zero-width ink
            # for spaces. A missing core Japanese path makes that same
            # observation insufficient to decide the footer was unmarked.
            if any(not raw.FPDFFont_GetGlyphPath(font, ord(ch), 7)
                   for ch in "寡ひ勤○"):
                if inside or candidate_reaches_box(obj, font, x, y, (a, b, c, d)):
                    return True
        return False
    finally:
        if text_page is not None:
            text_page.close()


_NATIVE_FORM_SCAN_DEPTH = 8
_NATIVE_FORM_SCAN_OBJECTS = 4_096
_NATIVE_FORM_SCAN_LIMIT = "UNSUPPORTED_NATIVE_FORM_SCAN_LIMIT"
_NATIVE_FORM_SCAN_OWNERSHIP = "UNSUPPORTED_NATIVE_FORM_OWNERSHIP_UNVERIFIED"
_NATIVE_FORM_SCAN_BUDGET = "UNSUPPORTED_NATIVE_FORM_SCAN_BUDGET"


def native_form_scan_warnings(page, height, slot_bounds=None):
    """A bounded absence of observation does not certify a blank tax region."""
    from ctypes import byref, c_float
    import pypdfium2.raw as raw

    left, right = slot_bounds if slot_bounds is not None else (0, page.get_width())
    if not all(map(math.isfinite, (left, right, height))) or not (left < right and height > 0):
        return [_NATIVE_FORM_SCAN_OWNERSHIP]
    visited = 0

    def matrix(obj):
        value = raw.FS_MATRIX()
        if not raw.FPDFPageObj_GetMatrix(obj, byref(value)):
            return None
        m = value.a, value.b, value.c, value.d, value.e, value.f
        if not all(map(math.isfinite, m)) or m[0] * m[3] == m[1] * m[2]:
            return None
        return m

    def direct_rect_clip(obj, m):
        # Only an exposed, single rectangular clip of a top-level object
        # with identity matrix is accepted as a page-space exclusion.
        if m != (1, 0, 0, 1, 0, 0):
            return None
        clip = raw.FPDFPageObj_GetClipPath(obj)
        if not clip or raw.FPDFClipPath_CountPaths(clip) != 1:
            return None
        size = raw.FPDFClipPath_CountPathSegments(clip, 0)
        if size not in (4, 5):
            return None
        points = []
        closed = False
        for i in range(size):
            segment = raw.FPDFClipPath_GetPathSegment(clip, 0, i)
            x, y = c_float(), c_float()
            expected = raw.FPDF_SEGMENT_MOVETO if i == 0 else raw.FPDF_SEGMENT_LINETO
            if (not segment or raw.FPDFPathSegment_GetType(segment) != expected
                    or not raw.FPDFPathSegment_GetPoint(segment, byref(x), byref(y))
                    or not all(map(math.isfinite, (x.value, y.value)))):
                return None
            points.append((x.value, y.value))
            closed = bool(raw.FPDFPathSegment_GetClose(segment))
            if closed and i != size - 1:
                return None
        if size == 5:
            if points.pop() != points[0]:
                return None
        elif not closed:
            return None
        xs, ys = zip(*points)
        a, b, c, d = min(xs), min(ys), max(xs), max(ys)
        if (not a < c or not b < d or set(points) != {(a, b), (a, d), (c, b), (c, d)}
                or any((x == X) == (y == Y)
                       for (x, y), (X, Y) in zip(points, points[1:] + points[:1]))):
            return None
        return a, height - d, c, height - b

    def observed_frontier_has_placement(obj, parents):
        # Bounds already include this Form's own transform. A point/line
        # is usable for diagnosis, never proof of the full omitted extent.
        x0, y0, x1, y1 = [c_float() for _ in range(4)]
        if (not raw.FPDFPageObj_GetBounds(obj, byref(x0), byref(y0), byref(x1), byref(y1))
                or any(m is None for m in parents)
                or not (x0.value <= x1.value and y0.value <= y1.value)):
            return False
        for x, y in ((x0.value, y0.value), (x0.value, y1.value),
                     (x1.value, y0.value), (x1.value, y1.value)):
            for a, b, c, d, e, f in reversed(parents):
                x, y = a * x + c * y + e, b * x + d * y + f
            if not all(map(math.isfinite, (x, y))):
                return False
        return True

    def walk(container, size, level, parents, clip):
        nonlocal visited
        if size < 0:
            return _NATIVE_FORM_SCAN_OWNERSHIP
        for index in range(size):
            if visited >= _NATIVE_FORM_SCAN_OBJECTS:
                return _NATIVE_FORM_SCAN_BUDGET
            visited += 1
            obj = (raw.FPDFPage_GetObject(page, index) if container is None
                   else raw.FPDFFormObj_GetObject(container, index))
            if not obj:
                return _NATIVE_FORM_SCAN_OWNERSHIP
            kind = raw.FPDFPageObj_GetType(obj)
            if kind <= raw.FPDF_PAGEOBJ_UNKNOWN:
                return _NATIVE_FORM_SCAN_OWNERSHIP
            if kind != raw.FPDF_PAGEOBJ_FORM:
                continue
            m = matrix(obj)
            own_clip = direct_rect_clip(obj, m) if level == 0 else clip
            if own_clip is not None:
                a, b, c, d = own_clip
                if c <= left or right <= a or d <= 0 or height <= b:
                    continue  # proven outside this logical slip
            children = raw.FPDFFormObj_CountObjects(obj)
            if children < 0:
                return _NATIVE_FORM_SCAN_OWNERSHIP
            if children == 0:
                continue
            if level + 1 == _NATIVE_FORM_SCAN_DEPTH:
                # If the clip is unknown or spans slots, a native object
                # bounding point does not prove ownership or exclusion.
                if (m is None or not observed_frontier_has_placement(obj, parents)
                        or slot_bounds is not None and
                        (own_clip is None or own_clip[0] < left or own_clip[2] > right)):
                    return _NATIVE_FORM_SCAN_OWNERSHIP
                return _NATIVE_FORM_SCAN_LIMIT
            warning = walk(obj, children, level + 1, (*parents, m), own_clip)
            if warning:
                return warning
        return None

    warning = walk(None, raw.FPDFPage_CountObjects(page), 0, (), None)
    return [warning] if warning else []


def _missing_relief_boxes(groups):
    # Two complete, aligned fields can locate a missing neighbouring box.
    # A mark there may veto; this geometry cannot supply the missing label.
    result = set()
    for missing, group in enumerate(groups):
        if group:
            continue
        i, j = [index for index in range(3) if index != missing]
        for x0, top0, bottom0 in groups[i]:
            for x1, top1, bottom1 in groups[j]:
                gap = (x1 - x0) / (j - i)
                if (not 10 <= gap <= 32 or abs(top1 - top0) > 5
                        or abs(bottom1 - bottom0) > 5):
                    continue
                x = x0 + gap * (missing - i)
                y = max(bottom0, bottom1) + 3
                result.add((x - gap / 2, y, x + gap / 2, y + 17))
                if len(result) > 24:
                    return result
    return result


def _partial_relief_candidate(footer, groups, height, page, slot_bounds):
    # Missing or garbled anchors cannot identify a category. Still allow a
    # local mark to veto automatic treatment rather than silently assuming
    # the field is empty. A lone kana is too common to anchor even a veto.
    known = [(x - 8, bottom + 3, x + 8, bottom + 20)
             for group in groups[:2] for x, _, bottom in group]
    known.extend(_missing_relief_boxes(groups))
    known_boxes = _slot_boxes(known, slot_bounds)
    boxes = []
    for label in ("ひと", "勤労学"):
        boxes.extend((x - 8, top + 23, x + 8, top + 52)
                     for x, top, _ in _vertical_footer_labels(footer, label))
    orphan_starts = [(x, y) for x, y, char, _, _ in footer
                     if char == "寡" and height * 0.68 <= y < height - 42]
    if len(known_boxes) + len(boxes) + len(orphan_starts) > 24:
        return True  # conflicting/implausibly crowded footer evidence
    for x, y in orphan_starts:
        # Only an isolated vertical-style glyph, not a note containing
        # the same kanji in a horizontal word.
        if not any(0 < abs(s - x) < 12 and abs(t - y) <= 2
                   for s, t, _, _, _ in footer):
            boxes.append((x - 8, y + 13, x + 8, y + 52))
    boxes = _slot_boxes(boxes, slot_bounds)
    if not known_boxes and not boxes:
        return False
    for x, y, char, _, _ in footer:
        if any(x0 <= x < x1 and y0 <= y < y1 for x0, y0, x1, y1 in known_boxes):
            return True  # even unfamiliar ink in a fully established cell
        if ((compact(char) in _RELIEF_MARKS or compact(char) == "レ") and
                any(x0 <= x < x1 and y0 <= y < y1 for x0, y0, x1, y1 in boxes)):
            return True
    return page is not None and _has_relief_graphics(page, height, known_boxes + boxes)


def personal_relief_flags(items, *, height, slot_bounds=None, page=None):
    """Return fixed diagnostic codes only, never auto-confirmed field values."""
    footer = [g for g in items if g[1] >= height * 0.55
              and (slot_bounds is None or slot_bounds[0] <= g[0] < slot_bounds[1])]
    groups = [_vertical_footer_labels(footer, label) for label in _RELIEF_LABELS]
    matches = [(a, b, c) for a in groups[0] for b in groups[1] for c in groups[2]
               if 10 <= b[0] - a[0] <= 32 and 10 <= c[0] - b[0] <= 32
               and max(a[1], b[1], c[1]) - min(a[1], b[1], c[1]) <= 5
               and max(a[2], b[2], c[2]) - min(a[2], b[2], c[2]) <= 5]
    if len(matches) != 1:
        if matches or _partial_relief_candidate(footer, groups, height, page, slot_bounds):
            return ["UNSUPPORTED_AMBIGUOUS_PERSONAL_RELIEF_LAYOUT"]
        if page is not None:
            lower_slot = _slot_boxes([(0, height * 0.55, page.get_width(), height)], slot_bounds)
            if has_unavailable_native_text(page, height, lower_slot):
                return ["UNSUPPORTED_PERSONAL_RELIEF_TEXT_UNAVAILABLE"]
        return []
    labels = matches[0]
    gap = min(labels[1][0] - labels[0][0], labels[2][0] - labels[1][0])
    start_y = max(label[2] for label in labels) + 3
    boxes = _slot_boxes(
        [(x - gap / 2, start_y, x + gap / 2, start_y + 17) for x, _, _ in labels],
        slot_bounds)
    if page is not None and _has_relief_graphics(page, height, boxes):
        return ["UNSUPPORTED_PERSONAL_RELIEF_GRAPHIC_REVIEW"]
    seen = []
    for i, (x0, y0, x1, y1) in enumerate(boxes):
        tokens = [g for g in footer if y0 <= g[1] < y1 and g[3] < x1 and g[4] > x0]
        if not tokens:
            continue
        if (len(tokens) != 1 or compact(tokens[0][2]) not in _RELIEF_MARKS
                or tokens[0][3] < x0 or tokens[0][4] > x1 or i == 2):
            return ["UNSUPPORTED_AMBIGUOUS_PERSONAL_RELIEF_MARKS"]
        seen.append(i)
    if len(seen) > 1:
        return ["UNSUPPORTED_AMBIGUOUS_PERSONAL_RELIEF_MARKS"]
    if not seen:
        if page is not None and has_unavailable_native_text(page, height, boxes):
            return ["UNSUPPORTED_PERSONAL_RELIEF_TEXT_UNAVAILABLE"]
        return []
    return [("UNSUPPORTED_WIDOW_MARK_REVIEW", "UNSUPPORTED_SINGLE_PARENT_MARK_REVIEW")[seen[0]]]


def _blank_opposite_half(page, side, width, height):
    """Prove the *unused* half is empty before treating a last spread as one.

    This exception is intentionally narrower than ordinary two-up admission:
    simple native text/paths in an origin-zero, unrotated page only. Even
    invisible text, a full-width rule or a cropped XObject cannot stand in
    for an empty half. Rendering is a second veto, not sole evidence.
    """
    import pypdfium2.raw as raw
    try:
        if (page.get_rotation() != 0 or
                not all(tuple(box) == (0, 0, width, height) for box in
                        (page.get_bbox(), page.get_mediabox(), page.get_cropbox())) or
                raw.FPDFPage_GetAnnotCount(page) != 0):
            return False
        n = raw.FPDFPage_CountObjects(page)
        if not 1 <= n <= 4096:
            return False
        seen = 0
        for obj in page.get_objects(max_depth=1):
            seen += 1
            if obj.type not in (raw.FPDF_PAGEOBJ_TEXT, raw.FPDF_PAGEOBJ_PATH):
                return False
            left, bottom, right, top = obj.get_bounds()
            if (not all(math.isfinite(v) for v in (left,bottom,right,top))
                    or not 0 <= left <= right <= width or not 0 <= bottom <= top <= height
                    or (right >= width/2 if side == 0 else left <= width/2)):
                return False
        if seen != n:
            return False
        bitmap = page.render(scale=1, may_draw_forms=False)
        try:
            with bitmap.to_pil() as image:
                middle = image.width // 2
                box = (middle, 0, image.width, image.height) if side == 0 else (0, 0, middle, image.height)
                with image.crop(box) as other, other.convert("RGB") as rgb:
                    return all(lo == hi == 255 for lo, hi in rgb.getextrema())
        finally:
            bitmap.close()
    except (ValueError, RuntimeError, OSError, AttributeError):
        return False


class TerminalOrigin(float):
    """An exact spread origin on the narrowly recognized terminal singleton."""


def _terminal_glyph_visibility(page, text_page, path_boxes):
    """Veto unreadable native type, strike-through and absent digit ink.

    Narrow new print profile only; never infer a replacement value from
    raster pixels. Source authenticity and general visual OCR are not proved.
    """
    import pypdfium2.raw as raw
    from ctypes import byref
    count = text_page.count_chars()
    if not 0 < count <= 2500 or len(path_boxes) > 160:
        return False
    height = page.get_height()
    occupied, numbers = [], []
    for i in range(count):
        cp = raw.FPDFText_GetUnicode(text_page, i)
        if raw.FPDFText_IsGenerated(text_page,i) == 1:
            continue
        if not 0 < cp <= 0x10ffff:
            return False
        char = chr(cp)
        if char.isspace():
            continue
        matrix = raw.FS_MATRIX()
        if (not raw.FPDFText_GetMatrix(text_page, i, byref(matrix)) or
                not all(math.isfinite(v) for v in (matrix.a,matrix.b,matrix.c,matrix.d)) or
                matrix.a <= 0 or matrix.d <= 0 or abs(matrix.b) > 0.0001 or abs(matrix.c) > 0.0001):
            return False
        x,y,X,Y = text_page.get_charbox(i)
        if not all(math.isfinite(v) for v in (x,y,X,Y)) or X-x < 0.3 or Y-y < 0.3:
            return False
        # Compare actual transformed ink extents, not just the declared
        # font size. The test profile is a readable, horizontal form.
        numeric = char.isdecimal()
        if numeric and (X-x < 1.4 or Y-y < 3.2):
            return False
        box=(x,y,X,Y)
        if any(px0 < X and px1 > x and py0 < Y and py1 > y
               for px0,py0,px1,py1 in path_boxes):
            return False
        occupied.append((x,X,y,Y,i,numeric))
        if numeric:
            numbers.append(box)
    if not numbers:
        return False
    active=[]
    for x,X,y,Y,idx,numeric in sorted(occupied):
        active=[q for q in active if q[1]-x > 0.2]
        # Avoid reading multiple superimposed digit/text layers as one
        # salary field. Touching adjacent glyphs are not superimposition.
        if len(active)>160 or any((numeric or q[-1]) and min(Y,q[3])-max(y,q[2])>0.2
                                  and min(X,q[1])-x>0.2 for q in active):
            return False
        active.append((x,X,y,Y,idx,numeric))
    bitmap=page.render(scale=2,may_draw_forms=False)
    try:
        with bitmap.to_pil() as image, image.convert("L") as gray:
            for x,y,X,Y in numbers:
                box=(math.floor(x*2),math.floor((height-Y)*2),
                     math.ceil(X*2),math.ceil((height-y)*2))
                with gray.crop(box) as roi:
                    hist=roi.histogram()
                    if sum(hist[:128]) < 3 or hist[255] == 0:
                        return False
    finally:
        bitmap.close()
    return True


def _plain_terminal_ink(page, text_page):
    """New singleton read path only: require plain, opaque printed objects.

    Object location proves the number of templates, not the visibility of
    the numbers. White or invisible native text may still be extractable.
    Keep such a taxpayer as one review row without reading their amounts.
    This is a conservative supported print profile, not OCR or authenticity.
    """
    from ctypes import byref, c_float, c_int, c_uint
    import pypdfium2.raw as raw

    def black(getter, obj):
        rgba = [c_uint() for _ in range(4)]
        return (getter(obj, *(byref(c) for c in rgba)) and
                [c.value for c in rgba] == [0, 0, 0, 255])

    try:
        path_boxes = []
        for obj in page.get_objects(max_depth=1):
            active = c_int()
            clip = raw.FPDFPageObj_GetClipPath(obj)
            if (not raw.FPDFPageObj_GetIsActive(obj, byref(active)) or not active.value
                    or raw.FPDFPageObj_CountMarks(obj) != 0
                    or raw.FPDFPageObj_HasTransparency(obj)
                    or (clip and raw.FPDFClipPath_CountPaths(clip) > 0)):
                return False
            if obj.type == raw.FPDF_PAGEOBJ_TEXT:
                if (raw.FPDFTextObj_GetTextRenderMode(obj) != raw.FPDF_TEXTRENDERMODE_FILL
                        or not black(raw.FPDFPageObj_GetFillColor, obj)):
                    return False
            elif obj.type == raw.FPDF_PAGEOBJ_PATH:
                fill, stroke, width = c_int(), c_int(), c_float()
                if (not raw.FPDFPath_GetDrawMode(obj, byref(fill), byref(stroke))
                        or fill.value != raw.FPDF_FILLMODE_NONE or not stroke.value
                        or not black(raw.FPDFPageObj_GetStrokeColor, obj)
                        or not raw.FPDFPageObj_GetStrokeWidth(obj, byref(width))
                        or not 0 < width.value <= 1):
                    return False
                x,y,X,Y=obj.get_bounds()
                # Expand conservatively; close but nonintersecting rules
                # still qualify, a rule across a figure is not evidence.
                w=width.value/2
                path_boxes.append((x-w,y-w,X+w,Y+w))
            else:
                return False
        return _terminal_glyph_visibility(page,text_page,path_boxes)
    except (ValueError, RuntimeError, OSError, AttributeError):
        return False


def detect(page, text_page, *, terminal_after_pair=False):
    """Return native spread origin(s), None for legacy single, or reject."""
    width, height = page.get_size()
    if not 0 <= text_page.count_chars() <= 100_000:
        raise ValueError("PDF_TEXT_OUTSIDE_SUPPORTED_RANGE")
    text = compact(text_page.get_text_bounded())
    title_count = text.count(TITLE)
    repeated_grid = all(text.count(label) >= 2 for label in
                        ("支払金額", "所得控除の額の合計額", "源泉徴収税額"))
    halves = ((0, width/2), (width/2, width))
    last_single = title_count == 1 and not repeated_grid
    if title_count < 2 and not repeated_grid:
        if (not terminal_after_pair
                or abs(width-841.89) > 2 or abs(height-595.28) > 2):
            return None
        half_texts = tuple(compact(text_page.get_text_bounded(a, 0, b, height))
                           for a, b in halves)
        # A damaged final spread may have lost a title AND one of the
        # three repeated-grid labels. Independent repeated headings still
        # show two possible owners. Do not silently count it as one legacy
        # page, even if that legacy reader would mark its sole row HOLD.
        half_labels = tuple({label for label in LABELS if label in half}
                            for half in half_texts)
        if (all(len(found) >= 3 for found in half_labels)
                and len(half_labels[0] & half_labels[1]) >= 2):
            # Ordinary explanatory notes may repeat the same words in both
            # halves of one legacy form. Require actual corresponding grid
            # anchors in both halves, not just repeated free text.
            items_for_check = glyphs(text_page, height)
            partial_anchors = (((251, 90, 323, 102), "所得控除の額の合計額"),
                               ((332, 90, 406, 102), "源泉徴収税額"),
                               ((115, 169, 192, 181), "社会保険料等の金額"),
                               ((265, 318, 293, 322.5), "基礎控除の額"),
                               ((58, 255, 92, 260), "新生命保険料"),
                               ((130, 255, 162, 260), "旧生命保険料"))
            def matching_anchors(origin):
                return {label for (x0, y0, x1, y1), label in partial_anchors
                        if label in region(items_for_check, origin, (x0-3, y0, x1+3, y1))}
            if len(matching_anchors(0) & matching_anchors(width/2-2.8)) >= 2:
                raise ValueError("UNVERIFIED_TERMINAL_PARTIAL_PAIR")
        if not last_single:
            return None
        # Locate a complete native header in just one half. A portrait or
        # whole-page single with different geometry stays on the old route.
        occupied = [side for side, half_text in enumerate(half_texts)
                    if all(label in half_text for label in (TITLE, *LABELS))]
        if len(occupied) != 1:
            return None
        # Single-form machine field labels belong to a different reader.
        # On a lookalike spread, never choose one of two field namespaces.
        if re.search(r"G[0-9]{2}", text, flags=re.ASCII):
            raise ValueError("UNVERIFIED_TERMINAL_FIELD_LAYOUT")
        halves = (halves[occupied[0]],)
    elif (title_count != 2 or abs(width-841.89) > 2 or
            abs(height-595.28) > 2):
        raise ValueError("UNSUPPORTED_MULTIFORM_LAYOUT")
    items = glyphs(text_page, height)
    shifts = []
    for start, end in halves:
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
    if last_single and not _blank_opposite_half(page, occupied[0], width, height):
        # The recognized terminal template is present, but we cannot count
        # people safely. Never route an uncertain second half through the
        # unrestricted whole-page parser. This is a document structure
        # failure, not a zero limit or a confirmed one-person result.
        raise ValueError("UNVERIFIED_TERMINAL_OPPOSITE_HALF")
    return [TerminalOrigin(shifts[0])] if last_single else shifts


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


_G46_EDGE_DIGITS = frozenset("0123456789０１２３４５６７８９")
_G46_EDGE_SIGNS = frozenset("+-±−－＋–—△▲")
_G46_RUN_SYMBOLS = _G46_EDGE_DIGITS | _G46_EDGE_SIGNS | frozenset(",，")
_G47_ODD_EDGE = frozenset("?？*＊…")
_G47_RUN_SYMBOLS = _G46_RUN_SYMBOLS | _G47_ODD_EDGE


def _g47_edge_has_non_digit_ink(items, shift, box):
    # A sign, punctuation or unreadable/non-digit glyph with actual native
    # ink on both sides of either vertical edge vetoes the G47 read. Its
    # center can be outside the cell and its distance from a digit is
    # irrelevant. A wholly outside glyph, a different row, and the sibling
    # slip cannot provide or veto an amount through this check.
    left, top, right, bottom = box
    return any(top <= g[1] < bottom and g[2] not in _G46_EDGE_DIGITS
               and any(g[3] + 0.05 < edge < g[4] - 0.05
                       for edge in (shift + left, shift + right))
               for g in items)


def _amount_cuts_connected_glyph(items, shift, box, ink, *, outside_only=False):
    # region_glyphs assigns ownership by center. A numeric run clipped
    # across a vertical cell edge must not silently lose a digit or sign.
    # This is a veto only: no outside glyph supplies either amount.
    inside_digits = [g for g in ink if g[2] in _G46_EDGE_DIGITS]
    if not inside_digits:
        return False
    left, top, right, bottom = box
    edges = (shift + left, shift + right)
    tolerance = 0.05
    for g in items:
        if (not top <= g[1] < bottom
                or (outside_only and edges[0] <= g[0] < edges[1])
                or (g[2] not in _G46_EDGE_DIGITS and g[2] not in _G46_EDGE_SIGNS)
                or not any(g[3] + tolerance < x < g[4] - tolerance for x in edges)):
            continue
        # No inferred attachment to the next field or a different line.
        # Treat a close same-row physical join as ambiguous, even at equal x.
        if any(abs(g[1] - d[1]) <= 3.5 and
               max(g[3], d[3]) - min(g[4], d[4]) <= 4
               for d in inside_digits):
            return True
    return False


def _salary_split_fragments(items, columns, slot, layout_cells):
    """Veto a physically continuous fragment even across separate PDF objects.

    Legal adjacent columns may be closely set. If both sides have an entire
    coherent number inside their respective recognized rectangles, proximity
    alone cannot combine or veto them. Never borrow an external digit.
    """
    def close(a, b):
        if b[3] - a[4] <= 4:
            return True
        ac, bc = layout_cells.get(id(a)), layout_cells.get(id(b))
        if ac is None or bc is None:
            return True  # No advance evidence for separating this adjacent numeric fragment.
        # If the whitespace between the two *layout* cells cannot hold
        # even one of these actual glyph advances, refuse to infer that a
        # separately drawn, unexplained digit is a different amount.
        return bc[0] - ac[1] < min(ac[1] - ac[0], bc[1] - bc[0])

    profile = {}
    for key,box in columns.items():
        field = region_glyphs(items, 0, box)
        profile[key] = (field, len(field) <= 16 and g26_strict_amount(field) is not None)
    bad = set()
    for key, box in columns.items():
        field, complete = profile[key]
        if not field:
            continue
        for left, inner in ((True,field[0]), (False,field[-1])):
            if inner[2] not in _G46_EDGE_DIGITS:
                continue
            # G08 changes only if its shared left edge with G06 is involved.
            if key == "income_tax_withheld" and not left:
                continue
            edge = box[0] if left else box[2]
            exterior = (g for g in items if slot[0] <= g[0] < slot[1]
                        and box[1] <= g[1] < box[3] and abs(g[1]-inner[1]) <= 3.5
                        and ((g[0] < edge) if left else (g[0] >= edge)))
            near = (max if left else min)(exterior, key=lambda g:g[0], default=None)
            if (near is None or near[2] not in _G46_RUN_SYMBOLS
                    or not (close(near, inner) if left else close(inner, near))):
                continue
            other = next((k for k,rect in columns.items() if rect[0] <= near[0] < rect[2]), None)
            if key == "income_tax_withheld" and other != "deductions_reference":
                continue
            if other is not None and complete and profile[other][1]:
                continue
            bad.add(key)
    return bad


def _salary_column_owners(items, marks, fields):
    # For widely separated values in one native TJ, excuse the transition
    # only if the outside component accounts for its own complete recognized
    # column (not a fragment mixed into another owner's amount).
    columns = []
    for key, *box in fields:
        if key not in (*_SALARY_TOTALS, "income_tax_withheld"):
            continue
        lo, top, hi, bottom = box
        owned = [(idx, identity) for idx,g,identity in marks
                 if lo <= g[0] < hi and top <= g[1] < bottom]
        if not 1 <= len(owned) <= 16:
            continue
        identity = owned[0][1]
        if (identity is None or any(obj != identity for _,obj in owned)
                or any(b[0] != a[0]+1 for a,b in zip(owned, owned[1:]))):
            continue
        ink = region_glyphs(items, 0, box)
        if len(ink) == len(owned) and g26_strict_amount(ink) is not None:
            columns.append((lo, hi, identity))
    return columns


def _amount_run_crosses_edge(marks, shift, box, *, salary_columns=None, only_neighbor=None):
    left, _, right, _ = box
    lo, hi = shift + left, shift + right
    for (a_index, a, a_object), (b_index, b, b_object) in zip(marks, marks[1:]):
        # Only PDFium-generated blanks have been taken out of this ordinal.
        # An actual source space or unknown source glyph still breaks a run.
        if b_index != a_index + 1 or not (a[0] < b[0]) or abs(a[1] - b[1]) > 3.5:
            continue
        a_inside, b_inside = lo <= a[0] < hi, lo <= b[0] < hi
        if a_inside == b_inside:
            continue
        if only_neighbor is not None:
            other = b if a_inside else a
            if (a_object is None or a_object != b_object
                    or not only_neighbor[0] <= other[0] < only_neighbor[2]):
                continue
        if a_object is not None and b_object is not None:
            if a_object != b_object:
                continue
            if salary_columns is not None and b[3]-a[4] > 4:
                # Both fields must be wholly accounted for by this owner.
                # Otherwise the other column can accumulate a spilled digit
                # followed by a different object's real value.
                if all(any(x0 <= item[0] < x1 and identity == a_object
                           for x0,x1,identity in salary_columns) for item in (a,b)):
                    continue
            # Genuine adjacent glyphs of one source object cross this
            # cell edge even when an unprinted TJ move makes a wide gap.
        elif b[3] - a[4] > 4:
            # Without known object identity, preserve only the existing
            # conservative veto for immediately adjacent ambiguous ink.
            continue
        # Do not assign any outside glyph to either amount.
        return True
    return False


# Veto ambiguous marks in the known printed G09 region only. Nothing
# in this helper assigns eligibility or changes existing deduction amounts.
_SPOUSE_MARK_BOX = (31, 161, 85, 171)
_SPOUSE_MARK_WARNING = "INVALID_spouse_eligibility_flag"


def _spouse_mark_text_veto(items, shift, selected):
    if selected:
        marks = [g[2] for g in selected]
        # Use raw glyphs: NFKC can normalize ① and ² into ordinary digits.
        if not (len(marks) == 1 and marks[0] in ("0", "1", "０", "１")
                or all(c in ("○", "〇", "◯") for c in marks)):
            return True
    left, top, right, bottom = _SPOUSE_MARK_BOX
    left, right = left + shift, right + shift
    for g in items:
        if not top <= g[1] < bottom:
            continue
        # A word fragment with ink on both sides of a cell edge cannot
        # be made valid by omitting the glyph whose centre is outside.
        if any(g[3] + .05 < edge < g[4] - .05 for edge in (left, right)):
            return True
        # A tightly connected same-row fragment can leave a small gap
        # across the edge (e.g. a '?' just before a retained '1').
        # Ignore wholly outside, unrelated marks and other rows.
        if left <= g[0] < right:
            continue
        if any(abs(g[1] - k[1]) <= 2.5
               and max(g[3], k[3]) - min(g[4], k[4]) <= 2.0
               for k in selected):
            return True
    return False


def _spouse_mark_graphic_veto(page, height, shift, slot_bounds):
    left, top, right, bottom = _SPOUSE_MARK_BOX
    boxes = _slot_boxes([(left + shift, top, right + shift, bottom)], slot_bounds)
    # Reuse the existing conservative printed cell-rule exception. Unknown
    # paths/images/forms/annotations can veto only this person's flag; they
    # do not supply a numeric or legal status.
    try:
        if not boxes or _has_relief_graphics(page, height, boxes):
            return True
        # The shared rule exception also permits a long thin path through
        # the *interior* of a cell. Retain the outer rules and a full-height
        # vertical divider (possible printed subdivision), but a horizontal
        # interior line or a partial interior upright line is ambiguous.
        # This does not authenticate full-height dividers or reconstruct ink.
        import pypdfium2.raw as raw
        for obj in page.get_objects(filter=[raw.FPDF_PAGEOBJ_PATH], max_depth=1):
            l, b, r, t = obj.get_bounds()
            if not all(map(math.isfinite, (l, b, r, t))) or l > r or b > t:
                return True
            geometry = (l, height - t, r, height - b)
            for box in boxes:
                if not _intersects(geometry, box):
                    continue
                width, line_height = r-l, t-b
                mid_x, mid_y = (l+r)/2, height-(b+t)/2
                if ((line_height <= 2.5 and width >= .8*(box[2]-box[0])
                     and box[1]+1.5 < mid_y < box[3]-1.5)
                    or (width <= 2.5 and line_height >= .8*(box[3]-box[1])
                        and box[0]+1.5 < mid_x < box[2]-1.5
                        and (geometry[1] > box[1]+.75 or geometry[3] < box[3]-.75))):
                    return True
        return False
    except (AttributeError, TypeError, ValueError, RuntimeError, OSError, OverflowError):
        return True


def extract_regions(items, shift, *, digit_spaces=(), g46_run_marks=(), g47_run_marks=()):
    fields, flags = {}, []
    for key, box in REGIONS.items():
        if key == "social_insurance" and overlapping_amount_digits(items, shift, box):
            flags.append("INVALID_MULTIFORM_social_insurance")
            continue
        if key == "income_adjustment" and _g47_edge_has_non_digit_ink(items, shift, box):
            flags.append("INVALID_MULTIFORM_" + key)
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
        # The lower printed G26 total must itself be coherent, even when
        # the upper "included" field is blank. Never form an amount across
        # a printed separator or a geometrically disconnected digit run.
        if key == "social_insurance" and (
                region_glyphs(digit_spaces, shift, box)
                or g26_strict_amount(region_glyphs(items, shift, box)) is None):
            flags.append("INVALID_MULTIFORM_social_insurance")
            continue
        if key in ("basic_reference", "income_adjustment"):
            basic = key == "basic_reference"
            ink = region_glyphs(items, shift, box)
            # Do not let region() concatenate independent pieces of a
            # printed amount. Stay in this slip's fixed rectangle.
            if (region_glyphs(digit_spaces, shift, box)
                    or any(not re.fullmatch(r"[0-9０-９,，]", g[2]) for g in ink)
                    or g26_strict_amount(ink) is None
                    or _amount_cuts_connected_glyph(items, shift, box, ink)
                    or _amount_run_crosses_edge(g46_run_marks if basic else g47_run_marks,
                                                shift, box)):
                flags.append("INVALID_MULTIFORM_" + key)
                continue
        if not re.fullmatch(r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,12})", value):
            flags.append("INVALID_MULTIFORM_" + key)
            continue
        fields[key] = int(value.replace(",", ""))
    name = region(items, shift, _NAME_RECT, spaced=True)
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
    spouse_marks = region_glyphs(items, shift, _SPOUSE_MARK_BOX)
    if _spouse_mark_text_veto(items, shift, spouse_marks):
        flags.append(_SPOUSE_MARK_WARNING)
    if spouse_marks and not fields.get("spouse_deduction_reference"):
        flags.append("UNSUPPORTED_MULTIFORM_DEDUCTION_REVIEW")
    if any(fields.get(k, 0) for k in
           ("special_relative_deduction_reference", "income_adjustment")):
        flags.append("UNSUPPORTED_MULTIFORM_DEDUCTION_REVIEW")
    # The recognized two-up layout has an abbreviated Reiwa date in
    # separate year/month/day cells. Keep the existing downstream income
    # tax reconciliation and blank-possible-amount rules unchanged.
    fields.update(extract_modern_occupancy(items, shift, year, fields))
    return year, fields, name, flags


G26_INCLUDED_REVIEW = "UNSUPPORTED_G26_INCLUDED_AMOUNT_REVIEW"
G26_INCLUDED_UNVERIFIED = "UNSUPPORTED_G26_INCLUDED_AMOUNT_UNVERIFIED"


def g26_review_candidate(inner, total):
    """Separate a printed part and its whole; never add them or import them."""
    if not (type(inner) is int and type(total) is int and 0 <= inner <= total < 10**12):
        return G26_INCLUDED_UNVERIFIED, None
    return G26_INCLUDED_REVIEW, {
        "printed_total_including_small_business": total,
        "printed_small_business_included": inner,
        "social_insurance_difference_candidate": total - inner,
    }


def g26_strict_amount(items):
    """One continuous numeric line, not two numbers read as one."""
    items = sorted(items, key=lambda g: g[0])
    if (not items or max(g[1] for g in items) - min(g[1] for g in items) > 3.5):
        return None
    for left, right in zip(items, items[1:]):
        gap = right[3] - left[4]
        width = min(left[4] - left[3], right[4] - right[3])
        if width <= 0 or gap < -0.35 * width or gap > 4:
            return None
    literal = "".join(compact(g[2]) for g in items)
    if re.fullmatch(r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,12})", literal):
        amount = int(literal.replace(",", ""))
        if amount < 10**12:
            return amount
    return None


def _two_up_g26_review(items, shift, page, height, slot_bounds, total):
    # This profile applies only after detection of the existing known grid.
    # The upper band lies between the heading and the existing lower value.
    upper_box = (110, 181, 194, 193)
    upper = region_glyphs(items, shift, upper_box)
    marker = [g for g in upper if compact(g[2]) == "内"]
    ink = [g for g in upper if compact(g[2]) not in ("内", "千", "円")]
    graphic_boxes = _slot_boxes([(shift + 130, 181, shift + 194, 193)], slot_bounds)
    if _has_relief_graphics(page, height, graphic_boxes, short_horizontal_rule=35):
        return G26_INCLUDED_UNVERIFIED, None
    # A collapsed object's *source origin* has no readable ink box.
    # Do not infer its character or glyph centre from the neighbouring
    # amount's alignment or font. If its origin belongs to this slip's
    # fixed lower G26 cell, it can invalidate even a plausible clean total.
    # Use the existing half-open cell, never the adjacent remarks/columns.
    if total is not None:
        lower_box = REGIONS["social_insurance"]
        lower_ink = region_glyphs(items, shift, lower_box)
        if lower_ink and g26_strict_amount(lower_ink) == total:
            x0, y0, x1, y1 = lower_box
            boxes = _slot_boxes([(shift + x0, y0, shift + x1, y1)], slot_bounds)
            if has_unavailable_native_text(page, height, boxes):
                return G26_INCLUDED_UNVERIFIED, None
    if not ink:
        # A blank permanent "内/千/円" legend is not an entered amount.
        return None, None
    if (len(marker) != 1 or marker[0][0] - shift > 130
            or any(g[3] <= marker[0][4] or abs(g[1] - marker[0][1]) > 4 for g in ink)
            or any(compact(g[2]) in ("千", "円") for g in upper)):
        return G26_INCLUDED_UNVERIFIED, None
    lower = g26_strict_amount(region_glyphs(items, shift, REGIONS["social_insurance"]))
    if lower is None or total != lower:
        return G26_INCLUDED_UNVERIFIED, None
    return g26_review_candidate(g26_strict_amount(ink), lower)


def _g20_complete_heading_tokens(tp, heading, digit_positions, n):
    """All selected ink comes from complete, non-generated native tokens.

    A whitespace-separated token in a neighbouring cell is not part of
    this heading, even if the PDF uses the same native text object.
    """
    import pypdfium2.raw as raw
    positions = {v[5]: v[4] for v in heading}
    owners = set(positions.values())
    active = {}
    seen = set()

    def complete(token):
        inside = token.intersection(positions)
        digits = token.intersection(digit_positions)
        return ((not inside or inside == token)
                and (not digits or digits == digit_positions))

    for i in range(n):
        if raw.FPDFText_IsGenerated(tp, i) == 1:
            continue
        obj = raw.FPDFText_GetTextObject(tp, i)
        ident = cast(obj, c_void_p).value if obj else None
        if ident not in owners:
            continue
        cp = raw.FPDFText_GetUnicode(tp, i)
        if not 0 < cp <= 0x10ffff:
            return False
        token = active.setdefault(ident, set())
        if chr(cp).isspace():
            if not complete(token):
                return False
            token.clear()
        else:
            token.add(i)
            if i in positions:
                if positions[i] != ident:
                    return False
                seen.add(i)
    return seen == set(positions) and all(complete(t) for t in active.values())


def _g20_printed_slot_ok(page, tp, shift, height, slot_bounds):
    """Veto unverified ink in the recognized under-16 count/heading column.

    A blank on this *existing anchored grid* retains its original semantics.
    Do not infer a count from pixels or apply this geometry to other layouts.
    """
    from ctypes import byref, c_int, c_uint
    import pypdfium2.raw as raw
    rect = REGIONS["under16_count"]
    value_box = (shift+rect[0], rect[1], shift+rect[2], rect[3])
    label_box = (value_box[0], 126., value_box[2], value_box[1])
    owned = _slot_boxes([label_box, value_box], slot_bounds)
    if len(owned) != 2 or has_unavailable_native_text(page, height, owned, amount_x_domain=slot_bounds):
        return False
    def paper(bounds):
        x, y, X, Y = bounds
        return x, height-Y, X, height-y
    ink, figures, heading, heading_neighbors = [], [], [], []
    seen_object, selected_objects = set(), set()
    try:
        # This is the fixed landscape profile, not an unbounded rasterizer.
        w=page.get_width()
        if not (abs(w-841.89)<=2 and abs(height-595.28)<=2
                and math.ceil(3*w)*math.ceil(3*height)<=4_600_000):
            return False
        # A plain white paper background drawn before any protected source
        # mark cannot cover that mark. Only excuse *first paint* in its area.
        prior,backdrop=[],set()
        for nobj,obj in enumerate(page.get_objects(max_depth=1)):
            if nobj>=4096: return False
            b=paper(obj.get_bounds())
            if not all(map(math.isfinite,b)): return False
            hits=[(max(b[0],t[0]),max(b[1],t[1]),min(b[2],t[2]),min(b[3],t[3]))
                  for t in owned if _intersects(b,t)]
            if not hits: continue
            if (obj.type==raw.FPDF_PAGEOBJ_PATH and
                    not any(_intersects(p,h) for p in prior for h in hits)):
                fill,stroke=c_int(),c_int()
                rgba=[c_uint() for _ in range(4)]
                if (raw.FPDFPath_GetDrawMode(obj,byref(fill),byref(stroke)) and
                        fill.value!=raw.FPDF_FILLMODE_NONE and not stroke.value
                        and not raw.FPDFPageObj_HasTransparency(obj)
                        and raw.FPDFPageObj_GetFillColor(obj,*(byref(c) for c in rgba))
                        and [c.value for c in rgba]==[255,255,255,255]):
                    backdrop.add(cast(obj.raw,c_void_p).value)
            if len(prior)>256: return False
            prior.extend(hits)
        if _has_relief_graphics(page,height,owned,ignored=backdrop): return False
        n = tp.count_chars()
        if not 0 <= n <= 100_000: return False
        for i in range(n):
            cp = raw.FPDFText_GetUnicode(tp, i)
            if not 0 < cp <= 0x10ffff or raw.FPDFText_IsGenerated(tp, i) == 1:
                continue
            ch = chr(cp)
            if ch.isspace(): continue
            b = paper(tp.get_charbox(i))
            x,y,X,Y = b
            cx,cy=(x+X)/2,(y+Y)/2
            # A visually connected prefix/suffix may be painted in another
            # native text object. Look just beyond this heading's edges,
            # within this slip and row, not in the neighbouring slip.
            if (label_box[1] <= cy < label_box[3]
                    and slot_bounds[0] <= cx < slot_bounds[1]
                    and not label_box[0] <= cx < label_box[2]
                    and x < label_box[2]+8 and X > label_box[0]-8):
                if len(heading_neighbors) >= 128:
                    return False
                other = raw.FPDFText_GetTextObject(tp,i)
                heading_neighbors.append((x,X,cy,ch,cast(other,c_void_p).value if other else None))
            if not any(_intersects(b, area) for area in owned):
                continue
            obj = raw.FPDFText_GetTextObject(tp,i)
            if not obj: return False
            ident = cast(obj,c_void_p).value
            selected_objects.add(ident)
            m=raw.FS_MATRIX()
            if (not raw.FPDFText_GetMatrix(tp,i,byref(m))
                    or not all(map(math.isfinite,(m.a,m.b,m.c,m.d)))
                    or m.a<=0 or m.d<=0 or abs(m.b)>0.0001 or abs(m.c)>0.0001):
                return False
            if _intersects(b, value_box):
                # Never accept only the portion of a digit still inside the
                # value cell, or join different lines / distant fragments.
                if not (rect[0]+shift<=x<X<=rect[2]+shift and rect[1]<=cy<rect[3]
                        and X-x>=1.4 and Y-y>=3.2 and ch in "0123456789０１２３４５６７８９"):
                    return False
                figures.append((x,X,cy,ch,ident))
            elif X-x < .3 or Y-y < .3:
                return False
            elif label_box[0] <= cx < label_box[2] and label_box[1] <= cy < label_box[3]:
                if not (label_box[0] <= x < X <= label_box[2]
                        and label_box[1] <= y < Y <= label_box[3]):
                    return False
                heading.append((x, X, cy, ch, ident, i))
            if len(ink) >= 128: return False
            ink.append(b)
        # A bare numeral is not evidence for G20, even on a recognized
        # spread. Bind entered figures to this panel's printed heading;
        # an isolated number in the heading must not become a blank count
        # either. Never adopt a number from a neighbouring cell or slip.
        heading_numbers = [v for v in heading if compact(v[3]).isdecimal()]
        if figures or heading_numbers:
            label = compact("".join(v[3] for v in heading))
            if not re.fullmatch(r"16(?:歳未満(?:の?扶養親族(?:の?数)?)?人?)?", label):
                return False
            if len(heading_numbers) != 2:
                return False
            l, r = heading_numbers
            # Full-width CJK numerals have wider side bearings.
            max_gap = 6 if (l[3], r[3]) == ("１", "６") else 3
            if (l[3] not in ("1", "１") or r[3] not in ("6", "６") or l[4] != r[4]
                    or not -.2 <= r[0]-l[1] <= max_gap or abs(l[2]-r[2]) > 1
                    or not label_box[0] <= l[0] < r[1] <= label_box[2]
                    or not _g20_complete_heading_tokens(tp, heading, {l[5], r[5]}, n)):
                return False
            for v in heading:
                for u in heading_neighbors:
                    # For one object, the complete-token check above is
                    # stronger and distinguishes original whitespace. For
                    # separate objects no unprinted delimiter is assumed.
                    if v[4] == u[4] or abs(v[2]-u[2]) > 2:
                        continue
                    max_gap = 6 if any(unicodedata.east_asian_width(w[3]) in ("F","W") for w in (u,v)) else 3
                    if max(v[0]-u[1],u[0]-v[1]) <= max_gap:
                        return False
        figures.sort()
        if figures:
            s="".join(compact(v[3]) for v in figures)
            if not re.fullmatch(r"[0-9]{1,2}",s) or int(s)>30:
                return False
            if any(r[0]-l[1] < -.2 or r[0]-l[1] > 3 or abs(r[2]-l[2]) > 1
                   for l,r in zip(figures,figures[1:])):
                return False
        # Include native objects even if PDFium suppressed a duplicate glyph.
        for obj in page.get_objects(max_depth=1):
            b=paper(obj.get_bounds())
            if not all(map(math.isfinite,b)): return False
            if not any(_intersects(b, area) for area in owned): continue
            if obj.type != raw.FPDF_PAGEOBJ_TEXT:
                if cast(obj.raw,c_void_p).value in backdrop: continue
                # A thin stroke inside the value can be an extra (or the only)
                # printed count. Never drop it or silently convert it to zero.
                inner=(value_box[0]+1,value_box[1]+1,value_box[2]-1,value_box[3]-1)
                if _intersects(b,inner): return False
                # Graphics inside protected glyph ink cannot be trusted as
                # benign rules; e.g. a line through a still-dark digit.
                if any(_intersects(b,k) for k in ink): return False
                continue
            ident=cast(obj.raw,c_void_p).value
            if ident not in selected_objects:
                # A native object whose overall bounds span several cells can
                # legitimately print outside this cell. Do not certify it.
                return False
            active, rgba = c_int(), [c_uint() for _ in range(4)]
            clip=raw.FPDFPageObj_GetClipPath(obj)
            if (not raw.FPDFPageObj_GetIsActive(obj,byref(active)) or not active.value
                    or raw.FPDFTextObj_GetTextRenderMode(obj)!=raw.FPDF_TEXTRENDERMODE_FILL
                    or raw.FPDFPageObj_CountMarks(obj)!=0 or raw.FPDFPageObj_HasTransparency(obj)
                    or (clip and raw.FPDFClipPath_CountPaths(clip)>0)
                    or not raw.FPDFPageObj_GetFillColor(obj,*(byref(c) for c in rgba))
                    or [c.value for c in rgba]!=[0,0,0,255]):
                return False
            seen_object.add(ident)
        if selected_objects!=seen_object: return False
        if ink:
            bmp=page.render(scale=3,may_draw_forms=False)
            try:
                with bmp.to_pil() as image, image.convert("L") as gray:
                    for x,y,X,Y in ink:
                        box=(math.floor(x*3),math.floor(y*3),math.ceil(X*3),math.ceil(Y*3))
                        with gray.crop(box) as roi:
                            hist=roi.histogram()
                            if sum(hist[:128]) < 3 or hist[255]==0: return False
            finally:
                bmp.close()
        return True
    except (AttributeError, ValueError, RuntimeError, OSError, OverflowError, TypeError):
        return False


def _panel_spouse_income_veto(text_page, items, height, slot_bounds, proposed):
    """Accept no G43 amount from a printed label; veto an explicit disagreement."""
    from withholding_reader import _spouse_income_label_veto
    left, right = slot_bounds
    panel = text_page.get_text_bounded(left, 0, right, height)
    rule = r"^[ \u3000]*配偶者の合計所得[ \u3000]*[:：\t]"
    labelled = [line for line in panel.splitlines() if re.match(rule, line)]
    if not labelled and not any(g[2] == "配" and left <= g[3] < right for g in items):
        return None
    # PDFium clips at a panel edge; a matching numeric prefix is not a
    # complete amount. Only inspect runs whose label originates in this
    # panel; never use the neighbouring person's displayed amount.
    for y, chunks in _remarks_lines(items):
        for x, token in chunks:
            if not (left <= x < right and re.match(rule, token)):
                continue
            row = sorted((g for g in items if y <= g[1] <= y + 3 and g[3] >= x), key=lambda g:g[3])
            end = x
            for g in row:
                if g[3] - end > 14:
                    break
                end = max(end, g[4])
                if end >= right:
                    return "INVALID_LABELLED_spouse_income_reference"
    return _spouse_income_label_veto("\n".join(labelled), proposed)


def extract(page, text_page, shift):
    from municipality_hint import municipality_from_address
    width, height = page.get_size()
    remark_spaces = []
    g46_run_marks, g47_run_marks, nonpainting = [], [], set()
    paint_boxes = tuple((key, shift + x, y, shift + right, bottom)
                        for key in (*_SALARY_TOTALS, "income_tax_withheld", "basic_reference", "income_adjustment")
                        for x, y, right, bottom in (REGIONS[key],))
    name_rect = (shift + _NAME_RECT[0], _NAME_RECT[1], shift + _NAME_RECT[2], _NAME_RECT[3])
    name_cells, name_outside = [], []
    items = glyphs(text_page, height, remark_spaces=remark_spaces,
                   g46_run_marks=g46_run_marks, g47_run_marks=g47_run_marks,
                   amount_paint_check=(paint_boxes, nonpainting),
                   name_paint_check=(name_rect, name_cells, name_outside),
                   salary_slot=((0, width/2) if shift < width/4 else (width/2, width)))
    year, fields, name, flags = extract_regions(
        items, shift, digit_spaces=remark_spaces,
        g46_run_marks=g46_run_marks, g47_run_marks=g47_run_marks)
    if name:
        import pypdfium2.raw as raw
        if not _name_ink_ok(text_page, name_cells, name_outside, name_rect, height, raw):
            name = ""  # The existing reader flags this person's unverified identity.
    for key in sorted(nonpainting):
        fields.pop(key, None)  # Never substitute zero.
        if "INVALID_MULTIFORM_" + key not in flags:
            flags.append("INVALID_MULTIFORM_" + key)
    middle = width / 2
    slot_bounds = (0, middle) if shift < middle / 2 else (middle, width)
    if (_SPOUSE_MARK_WARNING not in flags
            and _spouse_mark_graphic_veto(page, height, shift, slot_bounds)):
        flags.append(_SPOUSE_MARK_WARNING)
    spouse_veto = _panel_spouse_income_veto(
        text_page, items, height, slot_bounds, fields.get("spouse_income_reference"))
    if spouse_veto:
        if "spouse_income_reference" in fields:
            # Removing an unverified G43 must not remove the need to
            # review this spouse's age, income and total deductions.
            flags.extend(("SPOUSE_AGE_AND_INCOME_REVIEW", "UNSUPPORTED_MULTIFORM_DEDUCTION_REVIEW"))
        fields.pop("spouse_income_reference", None)
        flags.append(spouse_veto)
    if not _g20_printed_slot_ok(page, text_page, shift, height, slot_bounds):
        fields.pop("under16_count", None)
        if "INVALID_MULTIFORM_under16_count" not in flags:
            flags.append("INVALID_MULTIFORM_under16_count")
    for key in ("basic_reference", "income_adjustment"):
        if "INVALID_MULTIFORM_" + key in flags:
            continue
        left, top, right, bottom = REGIONS[key]
        boxes = _slot_boxes([(shift + left, top, shift + right, bottom)], slot_bounds)
        if has_unavailable_native_text(page, height, boxes, amount_x_domain=slot_bounds):
            fields.pop(key, None)
            flags.append("INVALID_MULTIFORM_" + key)
    flags.extend(native_form_scan_warnings(page, height, slot_bounds))
    flags.extend(personal_relief_flags(
        items, height=height, slot_bounds=slot_bounds, page=page))
    flags.extend(remarks_review_flags(
        items + remark_spaces, height=height, width=width, shift=shift, slot_bounds=slot_bounds,
        page=page))
    g26_flag, g26_review = _two_up_g26_review(
        items, shift, page, height, slot_bounds, fields.get("social_insurance"))
    if g26_flag:
        flags = [f for f in flags if f != "BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW"]
        flags.append(g26_flag)
        fields.pop("social_insurance", None)
    # The recipient address is the upper-left row, never the employer row.
    # Only the existing municipality candidate escapes this function.
    # Unlike numerical boxes, mere membership in a 161pt-wide address
    # rectangle does not make two disjoint text runs a single locality.
    # Withhold the *whole hint* rather than joining or picking a side.
    address_glyphs = region_glyphs(items, shift, (68, 45, 229, 54))
    hint = None
    if (address_glyphs and
            max(g[1] for g in address_glyphs) - min(g[1] for g in address_glyphs) <= 3 and
            all(-1 <= right[3] - left[4] <= 5
                for left, right in zip(address_glyphs, address_glyphs[1:]))):
        hint = municipality_from_address(compact("".join(g[2] for g in address_glyphs)))
    return year, fields, name, flags, hint, g26_review
