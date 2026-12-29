"""Follow restored StringPrimaryKey values into two explicitly named tables."""
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/game-research"
OUT = ART / "managed-references/effect-keys"
sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent / "python")]
import UnityPy
from xls_probe import decode
from battle_catalog_probe import parse_indexed, CAB, CAB_SHA, PARSER_SHA, MASK_SHA


def sha(data):return hashlib.sha256(data).hexdigest()
def read(path):return json.loads(path.read_text(encoding="utf-8"))


def main():
    if sha(CAB.read_bytes()) != CAB_SHA or sha(Path(__file__).with_name("xls_probe.py").read_bytes()) != PARSER_SHA:
        raise ValueError("Frozen input/parser changed")
    mask = (ART / "xls-format/shared-mask-constant.bin").read_bytes()
    if sha(mask) != MASK_SHA:raise ValueError("Frozen salt changed")
    keys = {l["value"] for r in read(ART / "managed-references/summary.json")["records"] for l in r["links"] if l["value"] is not None}
    OUT.mkdir(parents=True,exist_ok=True)
    env = UnityPy.load(str(CAB))
    reports = []
    for stem in ("actoreffectconfig", "lhyhresourceconfig"):
        path = "assets/raw_resources/xls-bytes/" + stem + ".bytes"
        obj = env.container[path].deref()
        if obj.type.name != "TextAsset" or obj.byte_size > 8*1024*1024:raise ValueError("Explicit size/type bound")
        raw=obj.get_raw_data();n=struct.unpack_from("<I",raw)[0];name=raw[4:4+n].decode("ascii");at=(4+n+3)&~3
        size=struct.unpack_from("<I",raw,at)[0];end=at+4+size
        if name.lower()!=stem or (end+3)&~3 != len(raw) or any(raw[end:]):raise ValueError("TextAsset frame differs")
        payload=raw[at+4:end];data,key=decode(payload,name,mask);index=parse_indexed(data,name)
        (OUT/(name+".ddbl")).write_bytes(data)
        (OUT/(name+"-index.json")).write_text(json.dumps(index,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        matches=[]
        for table in index["tables"]:
            for row in table["rows"]:
                if row["key"] in keys:
                    v=data[row["offset"]:row["offset"]+row["bytes"]]
                    matches.append({"table":table["name"],"key_encoding":table["key_encoding"],"key":row["key"],"offset":row["offset"],
                                    "bytes":row["bytes"],"row_sha256":sha(v),"raw_hex":v.hex()})
        reports.append({"name":name,"cab":str(CAB.relative_to(ROOT)),"cab_sha256":CAB_SHA,"path_id":str(obj.path_id),
                        "object_offset":obj.byte_start,"object_sha256":sha(raw),"payload_cab_offset":obj.byte_start+at+4,
                        "payload_sha256":sha(payload),"decoded_sha256":sha(data),"decoded_bytes":len(data),
                        "total_rows":index["total_rows"],"tables":[{"name":t["name"],"rows":t["row_count"],"key_encoding":t.get("key_encoding")} for t in index["tables"]],
                        "exact_key_matches":matches,"exact_file_consumption":index["exact_file_consumption"]})
    report={"probe_sha256":sha(Path(__file__).read_bytes()),"registry_summary_sha256":sha((ART/"managed-references/summary.json").read_bytes()),
            "keys":sorted(keys),"targets":reports,"limits":"Exact DDBL key equality; not a recovered consumer, timing unit, or method invocation."}
    (OUT/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"keys":len(keys),"targets":[{"name":r["name"],"rows":r["total_rows"],"tables":r["tables"],"key_matches":len(r["exact_key_matches"])} for r in reports]},ensure_ascii=False))


if __name__=="__main__":main()
