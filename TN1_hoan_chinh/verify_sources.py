"""Check bundled original CSV bytes and score input fields. No network."""
import csv, hashlib, json
from pathlib import Path
ROOT = Path(__file__).resolve().parent
def read(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))
def main():
    meta = json.loads((ROOT/"provenance.json").read_text(encoding="utf-8"))
    for item in read(ROOT/"source_manifest.csv"):
        p = ROOT/item["local_path"]
        assert hashlib.sha256(p.read_bytes()).hexdigest() == item["sha256"], p
    gold = {}
    for split in "ABC":
        p=ROOT/"sources/author/eval_datasets"/f"eval_dataset_{split.lower()}.csv"
        for r in read(p):
            k=(split,r["id"])
            assert k not in gold
            gold[k]=r.get("function_calls",r.get("expected_parse"))
    labels = {(r["split"],r["id"]):r["expected_parse"] for r in read(ROOT/"data/dataset_labels.csv")}
    assert gold == labels and len(gold)==180
    originals = {}
    for model, info in meta["source_models"].items():
        for split,name in zip("ABC",info["files"]):
            p=ROOT/"sources"/info["origin"]/"eval_results"/name
            for r in read(p):
                k=(model,split,r["id"])
                assert k not in originals and (split,r["id"]) in gold
                originals[k]=tuple(r[f] for f in ("expected_parse","generated_parse","user_input","conversation_history"))
    snapshot={}
    for r in read(ROOT/"data/scoring_snapshot.csv"):
        k=(r["model"],r["split"],r["id"])
        assert k not in snapshot
        snapshot[k]=tuple(r[f] for f in ("expected_parse","generated_parse","user_input","conversation_history"))
    assert originals==snapshot and len(snapshot)==1080
    print("OK: 21 original CSV files, 180 gold labels, 1080 log rows match snapshot.")
if __name__=="__main__": main()
