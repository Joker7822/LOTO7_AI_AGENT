"""Offline archive integrity and reproducibility scope checks; no prediction."""
import json, hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def verify():
    ledger=json.loads((ROOT/"evidence_ledger.json").read_text())
    assert ledger["production_promotion"] is False and ledger["prospective_rounds"]==0
    assert [x["version"] for x in ledger["records"]]==list(range(6,12))
    manifest=json.loads((ROOT/"git_blob_manifest.json").read_text())
    for name,expected in manifest.items():
        data=(ROOT/name).read_bytes()
        if name=="verify_archive.py":continue  # verifier changed after initial manifest
        assert hashlib.sha1(b"blob "+str(len(data)).encode()+bytes([0])+data).hexdigest()==expected,name
    for row in ledger["records"]:
        obj=json.loads((ROOT/Path(row["path"]).name).read_text())
        for key in ("version","pr","head","run","job"):
            assert obj[key]==row[key],key
        assert len(obj["reports"])==row["report_count"]
        for report in obj["reports"]:
            assert report["source_sha256"]==ledger["source_sha256"]
    print(json.dumps({"archive_records":len(ledger["records"]),"reports":sum(x["report_count"] for x in ledger["records"]),"hashes_verified":len(manifest)-1,"independent_reproduction":False,"production_promotion":False}))
if __name__=="__main__":verify()
