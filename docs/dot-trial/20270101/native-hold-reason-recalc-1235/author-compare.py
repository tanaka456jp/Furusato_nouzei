"""Synthetic actual TSV compare (multiple independent chunks)."""
import itertools,json
from test_batch_native_guidance_recalc import source,edit_roundtrip
from bulk_salary_only import NATIVE_REVIEW_REASONS
codes=list(NATIVE_REVIEW_REASONS)
# Restrict both baseline and candidate to the *formal* fixed code inventory.
items=[]
for c in codes:
    for fmt in ("PDF_TEXT","PDF_PAGE_SELECTED"):
        items.append(("known-"+fmt,source([c],fmt=fmt)))
        items.append(("known-plus-unknown-"+fmt,source([c,"UNSUPPORTED_UNKNOWN_SYNTHETIC"],fmt=fmt)))
    for fmt in ("STRUCTURED_JSON","STRUCTURED_TEXT","TEXT_LABELS"):
        items.append(("nonpdf-"+fmt,source([c],fmt=fmt)))
for a,b in itertools.combinations(codes,2):
    items.append(("pair",source([a,b])))
for c in ("UNSUPPORTED_G26_INCLUDED_AMOUNT_UNVERIFIED",
          "UNSUPPORTED_G26_INCLUDED_AMOUNT_REVIEW","UNSUPPORTED_G26_UNPARSED_AMOUNT"):
    items.append(("missing-g26",source([c],missing=("social_insurance",))))
    items.append(("other-missing",source([c],missing=("social_insurance","salary_reference"))))
items.extend([("normal",source()),("unknown",source(["UNSUPPORTED_UNKNOWN_SYNTHETIC"])),
              ("other-missing",source(missing=("salary_reference",))),
              ("g46-missing",source(["UNSUPPORTED_G46_UNPARSED_AMOUNT"],missing=("basic_reference",)))])
out=[]
for i in range(0,len(items),40):
    chunk=items[i:i+40]
    rows=edit_roundtrip([x[1] for x in chunk])
    out.extend({"class":label,"row":row} for (label,src),row in zip(chunk,rows,strict=True))
print(json.dumps(out,ensure_ascii=True))
