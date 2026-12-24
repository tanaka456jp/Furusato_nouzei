"""Independent legal-category test design. Synthetic ordinary R8/R9 cases only.

The independent oracle computes possible legal categories from every completion,
rather than using the candidate's three-valued branch implementation.
No taxpayer document reading, no I/O outside test outputs, no levy/limit model.
"""
from itertools import product

OTHER='unmarried_other'; DIV='divorced_husband'; WID='widowed_husband'
MAR='married'; MISS='missing_spouse'
SCOPES={'national_deduction':'2026-12-31','resident_deduction':'2026-12-31','resident_exemption':'2027-01-01'}
AMOUNTS={'none':(0,0),'widow':(270_000,260_000),'single_parent':(350_000,300_000)}
BASE_CHILD=dict(is_child=True,same_livelihood=True,aggregate_after_loss=0,claimed_elsewhere=False)
BASE_FACTS=dict(subject_key='a'*32,reviewed_parent_role=None,assessment_date='2026-12-31',ordinary_resident=True,facts_reviewed=True,
                aggregate_income=1_200_000,marital_status=OTHER,female=True,
                deemed_marriage=False,has_confirmed_dependent=False,
                children_complete=True,children=[BASE_CHILD])
SOURCES=[
 'https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/1170.htm',
 'https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/1171.htm',
 'https://www.nta.go.jp/users/gensen/2026kiso/pdf/0026005-024.pdf',
 'https://www.city.kyoto.lg.jp/gyozai/page/0000354723.html',
 'https://www.city.kyoto.lg.jp/gyozai/page/0000028135.html',
 'https://www.city.kyoto.lg.jp/gyozai/page/0000028121.html',
 'https://www.city.osaka.lg.jp/zaisei/page/0000384130.html',
 'https://www.city.akashi.lg.jp/zaimu/shiminzei_ka/siminzeikojin/r9zeiseikaisei.html',
 'https://www.city.kyoto.lg.jp/gyozai/page/0000028147.html'
]
def complete(v,vals): return vals if v is None else (v,)
def child_options(c):
 """Strict legal existential child test; not the taxpayer's own dependent test."""
 return {child and livelihood and aggregate<=620_000 and not claimed
         for child,livelihood,aggregate,claimed in product(
             complete(c['is_child'],(False,True)),complete(c['same_livelihood'],(False,True)),
             complete(c['aggregate_after_loss'],(0,620001)),complete(c['claimed_elsewhere'],(False,True)))}
def roster_options(children, complete_roster):
 # Every unobserved child is represented by one unknown existence bit.
 options={any(ls) for ls in product(*(child_options(c) for c in children))}
 if not complete_roster:options.add(True)
 return options
def outcomes(facts):
 """Only inputs admitted to the ordinary rule subset; missing spouse out of scope."""
 if facts['marital_status']==MISS:return {'unsupported'}
 possible=set()
 for marital,female,de_facto,aggregate,dependent,has_child in product(
   complete(facts['marital_status'],(MAR,OTHER,DIV,WID)),
   complete(facts['female'],(False,True)),
   complete(facts['deemed_marriage'],(False,True)),
   complete(facts['aggregate_income'],(0,5000001)),
   complete(facts['has_confirmed_dependent'],(False,True)),
   roster_options(facts['children'],facts['children_complete'])):
  # Complete-world ordered disjoint sets, strict threshold at upper edge.
  single=(marital!=MAR and not de_facto and aggregate<=5000000 and has_child)
  widow=(not single and female and not de_facto and aggregate<=5000000
         and (marital==WID or (marital==DIV and dependent)))
  possible.add('single_parent' if single else 'widow' if widow else 'none')
 return possible

def expected(facts):
 options=outcomes(facts)
 return next(iter(options)) if len(options)==1 and 'unsupported' not in options else None
