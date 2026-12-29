"""Join restored effect keys to an explicit archive, resource rows and index paths."""
from pathlib import Path
from collections import Counter
import hashlib
import json
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/game-research"
OUT = ART / "managed-references"
sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent / "python")]
from network_probe import wire_fields, brief
from xls_probe import parse_record
import UnityPy


def sha(data):return hashlib.sha256(data).hexdigest()
def read(path):return json.loads(path.read_text(encoding="utf-8"))
def save(name,value):(OUT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


def main():
    source=read(ART/"network/summary.json")
    cab=Path(source["cab"])
    if sha(cab.read_bytes())!=source["cab_sha256"]:raise ValueError("Fixed archive CAB changed")
    env=UnityPy.load(str(cab));logical="assets/raw_resources/proto_bytes/game_effect_table_set_archive.bytes"
    obj=env.container[logical].deref()
    if obj.type.name!="TextAsset" or obj.byte_size>1024*1024:raise ValueError("Target type/size bound")
    raw=obj.get_raw_data();n=struct.unpack_from("<I",raw)[0];at=(4+n+3)&~3;size=struct.unpack_from("<I",raw,at)[0];end=at+4+size
    if raw[4:4+n]!=b"game_effect_table_set_archive" or (end+3)&~3 != len(raw) or any(raw[end:]):raise ValueError("TextAsset framing")
    data=raw[at+4:end];(OUT/"game_effect_table_set_archive.bytes").write_bytes(data)
    registry=read(OUT/"summary.json");keys={l["value"] for r in registry["records"] for l in r["links"] if l["value"] is not None}
    index=read(OUT/"effect-keys/LHYHResourceConfig-index.json")
    table=next(t for t in index["tables"] if t["name"]=="LHYHResourceConfig_Effect")
    resource_rows={r["key"]:r for r in table["rows"]}
    resource_data=(OUT/"effect-keys/LHYHResourceConfig.ddbl").read_bytes()
    if sha(resource_data)!=index["sha256"]:raise ValueError("Decoded resource table changed")
    paths=read(ART/"combat/asset-paths.json");path_map={p["path"]:p for p in paths}
    records=[];seen=set();stats=Counter()
    for ordinal,f in enumerate(wire_fields(data)):
        if (f["field"],f["wire"])!=(1,2):raise ValueError("Unreviewed effect root")
        fs=wire_fields(f["data"],f["value_offset"])
        key_field=next(q for q in fs if q["field"]==1)
        ks=wire_fields(key_field["data"],key_field["value_offset"])
        if len(ks)!=1 or (ks[0]["field"],ks[0]["wire"])!=(100,2):raise ValueError("Unreviewed effect key wrapper")
        inner=wire_fields(ks[0]["data"],ks[0]["value_offset"])
        if len(inner)!=1 or (inner[0]["field"],inner[0]["wire"])!=(1,2):raise ValueError("Unreviewed key value")
        key=inner[0]["data"].decode("utf-8");path_field=next(q for q in fs if q["field"]==2);literal=path_field["data"].decode("utf-8")
        if key in seen:raise ValueError("Duplicate effect key")
        seen.add(key)
        resource_key=literal+".prefab"
        rr=resource_rows.get(resource_key)
        full_path="assets/res/effect/"+resource_key.casefold()
        p=path_map.get(full_path)
        stats["resource_literal_key_exact_match" if rr else "resource_literal_key_unmatched"]+=1
        stats["fixed_prefix_casefold_suffix_index_match" if p else "fixed_prefix_casefold_suffix_index_unmatched"]+=1
        row={"ordinal":ordinal,"key":key,"key_value_offset":inner[0]["value_offset"],"literal_path":literal,
             "path_value_offset":path_field["value_offset"],"record_value_offset":f["value_offset"],"record_bytes":len(f["data"]),
             "record_sha256":sha(f["data"]),"resource_key_candidate":resource_key,"resource_row":rr,
             "resource_path_rule":"assets/res/effect/ + casefold(literal_path + .prefab)","index_path_match":p}
        if key in keys:
            row["raw_record_hex"]=f["data"].hex()
            row["wire_fields"]=[brief(q) for q in fs]
            if rr:
                row["raw_resource_row_hex"]=resource_data[rr["offset"]:rr["offset"]+rr["bytes"]].hex()
        records.append(row)
    matched=[r for r in records if r["key"] in keys]
    # Same-logic rows are a stronger candidate group than arbitrary scalar hits,
    # but the actual action reader/consumer still has not been recovered.
    action_index=read(ART/"xls-format/BattleAction-index.json")
    actions=(ART/"xls-format/decoded/BattleAction.ddbl").read_bytes()
    if sha(actions)!=action_index["sha256"]:raise ValueError("Decoded action source changed")
    actions_table=next(t for t in action_index["tables"] if t["name"]=="BattleAction_Action")
    shock=read(OUT/"ShockEffectConfig.json");shock_ids={r["Id"] for r in shock["shockEffectList"]}
    candidates=[];all_1000=0
    for r in actions_table["rows"]:
        segment=actions[r["offset"]:r["offset"]+r["bytes"]]
        parsed=parse_record(segment,actions_table["name"]);values={f["name"]:f["value"] for f in parsed["fields"]}
        v=values["word_vector0"] or []
        all_1000+=1000 in v
        if values["logic_id_candidate"]!=3631144:continue
        candidates.append({"id":r["id"],"decoded_offset":r["offset"],"row_sha256":sha(segment),"raw_hex":segment.hex(),
                           "fields":parsed["fields"],"single_vector0_value_matches_shock_config_id":len(v)==1 and v[0] in shock_ids})
    save("effect-archive.json",{"probe_sha256":sha(Path(__file__).read_bytes()),"source_cab":str(cab.relative_to(ROOT)),"source_cab_sha256":source["cab_sha256"],
        "logical_path":logical,"path_id":str(obj.path_id),"object_cab_offset":obj.byte_start,"object_sha256":sha(raw),
        "payload_cab_offset":obj.byte_start+at+4,"payload_bytes":size,"payload_sha256":sha(data),
        "records":records,"record_count":len(records),"all_key_wrapper_f100_f1":True,"stats":dict(stats),
        "restored_key_count":len(keys),"matched_restored_keys":len(matched),"unmatched_restored_keys":sorted(keys-seen),
        "restored_key_matches":matched,"action_logic_3631144_candidates":candidates,"actions_with_1000_in_vector0_across_all_logics":all_1000,
        "action_source_sha256":sha(actions),"resource_ddbl_sha256":sha(resource_data),
        "limits":["Observed nested key/path data, not a recovered generated schema, execution method or predicate.",
                  "Equal action parameters support candidate linkage only; source word_vector0 is a research alias.",
                  "Effect paths and resource indices do not prove actual prefab payloads were loaded or rendered.",
                  "Red-light effect onset, duration and runtime success/invulnerability windows remain separate."]})
    print(json.dumps({"effect_records":len(records),"matched_restored_keys":len(matched),"unmatched_restored_keys":sorted(keys-seen),"stats":dict(stats),
                      "same_logic_action_rows":len(candidates),"candidate_shock_id_rows":sum(c["single_vector0_value_matches_shock_config_id"] for c in candidates)},ensure_ascii=False))


if __name__=="__main__":main()
