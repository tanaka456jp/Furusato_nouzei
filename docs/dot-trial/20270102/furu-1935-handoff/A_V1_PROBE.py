"""Exact differential evidence from physical PDF and downstream replay outputs."""
import json
from pathlib import Path
from test_native_life_g30_label import CHANGED, FLAG

def run():
    final={}
    for n in ("dedicated","formal","pr9"):
        old=json.loads(Path(f"OLD-{n}.json").read_text())
        new=json.loads(Path(f"NEW-{n}.json").read_text())
        assert old.keys()==new.keys() and len(old)==48
        changed={}
        unchanged={}
        for k in old:
            if k.split("-",1)[1] not in CHANGED:
                assert old[k]==new[k]
                unchanged[k]={"initial":new[k]["stages"][0][:3],
                              "auto":new[k]["single"][2]}
                continue
            assert old[k]["single"][2]=="AUTO_REFERENCE"
            assert new[k]["single"][0] is None and FLAG in new[k]["single"][1]
            assert new[k]["single"][2]=="HOLD"
            assert new[k]["field"] is None and FLAG in new[k]["warnings"]
            assert old[k]["auto"]=="AUTO_REFERENCE" and new[k]["auto"]=="HOLD"
            for a,b in zip(old[k]["stages"],new[k]["stages"],strict=True):
                assert a[0:2]==["PROVISIONAL","109000"]
                assert b[0:2]==["HOLD",""] and FLAG in b[3].split("|")
                assert b[4:]==["",False,""]
            changed[k]={"old":old[k]["stages"][0][:3],"new":new[k]["stages"][0][:3],
                        "new_replay":[s[:3] for s in new[k]["stages"][1:]],
                        "warning":FLAG}
        assert len(changed)==22 and len(unchanged)==26
        final[n]={"physical_multipage_observations":len(old),
                  "physical_single_pdf_observations":len(old),
                  "prior_false_provisional":len(changed),
                  "new_HOLD":len(changed),
                  "false_amount_suppressed_import_and_two_tsv":len(changed)*3,
                  "prior_single_auto_to_HOLD":len(changed),
                  "normal_byte_exact":len(unchanged),
                  "changed":changed,"unchanged":unchanged}
    return final

if __name__=="__main__":
    print(json.dumps(run(),ensure_ascii=False,indent=2))
