"""Differential of physical native PDF reads and two actual unchanged editor replays."""
import json
from pathlib import Path
from test_native_life_g31_g34_labels import CHANGED

def run():
    final={}
    for n in ("dedicated","formal","pr9"):
        old=json.loads(Path(f"OLD-{n}.json").read_text())
        new=json.loads(Path(f"NEW-{n}.json").read_text())
        assert old.keys()==new.keys() and len(old)==112
        changed={};unchanged={}
        for k in old:
            _,tag,name=k.split("-",2)
            if name not in CHANGED:
                assert old[k]==new[k],(n,k,old[k],new[k])
                unchanged[k]={"initial":new[k]["stages"][0][:3],"single":new[k]["single"][2]}
                continue
            flag="UNSUPPORTED_"+tag+"_UNPARSED_AMOUNT"
            assert old[k]["single"][2]=="AUTO_REFERENCE",(n,k,old[k])
            assert new[k]["single"][0] is None and flag in new[k]["single"][1]
            assert new[k]["single"][2]=="HOLD"
            assert new[k]["field"] is None and flag in new[k]["warnings"]
            assert old[k]["auto"]=="AUTO_REFERENCE" and new[k]["auto"]=="HOLD"
            for a,b in zip(old[k]["stages"],new[k]["stages"],strict=True):
                assert a[0]=="PROVISIONAL" and a[1].isdigit(),(n,k,a)
                assert b[0:2]==["HOLD",""] and flag in b[3].split("|"),(n,k,b)
                assert b[4:]==["",False,""],(n,k,b)
            changed[k]={"old":old[k]["stages"][0][:3],"new":new[k]["stages"][0][:3],
                        "new_replay":[s[:3] for s in new[k]["stages"][1:]],"warning":flag}
        assert len(changed)==56 and len(unchanged)==56
        final[n]={"physical_multipage":112,"physical_single":112,
                  "old_false_provisional":len(changed),"new_HOLD":len(changed),
                  "import_and_two_tsv_HOLD":3*len(changed),
                  "single_old_auto_to_HOLD":len(changed),
                  "normal_byte_exact":len(unchanged),"changed":changed,"unchanged":unchanged}
    return final

if __name__=="__main__":print(json.dumps(run(),ensure_ascii=False,indent=2))
