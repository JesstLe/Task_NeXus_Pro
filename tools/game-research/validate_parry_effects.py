"""Consolidated source/object/schema and regression validation for parry effects."""
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/"artifacts/game-research"
OUT=ART/"parry-effects"
sys.path[:0]=[str(Path(__file__).parent),str(Path(__file__).parent/"python")]
from typetree_v1 import read_object_tree
from animation_codec import decode_clip
import UnityPy


def read(path):return json.loads(path.read_text(encoding="utf-8"))
def sha(data):return hashlib.sha256(data).hexdigest()


def main():
    summary=read(OUT/"summary.json");analysis=read(OUT/"analysis.json");prefabs=read(OUT/"prefabs.json");schemas=read(OUT/"schemas.json")
    for result,key,script in [(summary,"probe_sha256","parry_effect_probe.py"),(summary,"container_helper_sha256","action_probe.py"),
                              (summary,"typetree_v1_helper_sha256","typetree_v1.py"),(analysis,"probe_sha256","analyze_parry_effects.py"),
                              (analysis,"codec_sha256","animation_codec.py")]:
        assert result[key]==sha(Path(__file__).with_name(script).read_bytes())
    assert summary["parse_complete"] and summary["prefabs"]==len(prefabs)==5
    assert analysis["prefabs_sha256"]==sha((OUT/"prefabs.json").read_bytes())
    objects={};hashes=[];blocks=0
    for bundle in summary["source_bundles"]:
        folder=ROOT/Path(bundle["cab"]).parent;audit=read(folder/"block-audit.json")
        assert audit["file_end_exact"] and audit["source_sha256"]==bundle["source_sha256"]
        for path,expected in [(Path(bundle["source"]),bundle["source_sha256"])]+[(folder/n["name"],n["sha256"]) for n in bundle["nodes"]]:
            assert sha(path.read_bytes())==expected;hashes.append({"path":str(path),"sha256":expected})
        env=UnityPy.load(str(ROOT/bundle["cab"]));objects[bundle["cab"]]={str(o.path_id):o for o in env.objects};blocks+=bundle["blocks"]
    assert len(hashes)==12 and blocks==2283
    component_count=0;schema_count=0;raw_spots=[]
    for prefab in prefabs:
        for go in prefab["game_objects"]:
            obj=objects[prefab["cab"]][go["path_id"]]
            assert sha(obj.get_raw_data())==go["sha256"] and read_object_tree(obj)==go["tree"]
        for c in prefab["components"]:
            obj=objects[c["cab"]][c["path_id"]];tree=read_object_tree(obj)
            assert sha(obj.get_raw_data())==c["sha256"] and tree==read(ROOT/c["tree_path"])
            component_count+=1
            if c["class"]=="EffectPlayer":
                raw=obj.get_raw_data()
                # Independent fixed prefix: empty m_Name and four empty event
                # arrays put playAction/duration at byte 48/52 in these objects.
                assert struct.unpack_from("<5i",raw,28)==(0,0,0,0,0)
                assert struct.unpack_from("<i",raw,48)[0]==tree["playAction"]==2
                assert struct.unpack_from("<f",raw,52)[0]==tree["duration"]
                raw_spots.append({"prefab":prefab["path"],"path_id":obj.path_id,"field":"duration","object_relative_offset":52,
                                  "cab_value_offset":obj.byte_start+52,"raw_float32_hex":raw[52:56].hex(),"value":tree["duration"]})
    assert component_count==131 and len(raw_spots)==5
    for label,schema in schemas.items():
        obj=objects[schema["cab"]][schema["path_id"]];path=ROOT/schema["schema_path"]
        assert sha(path.read_bytes())==schema["schema_sha256"] and obj.dump_typetree_structure()==path.read_text(encoding="utf-8")
        schema_count+=1
    assert schema_count==9
    # The new generic in-file-type-tree path is compared with the previous
    # independent StringPrimaryKey decoder on all three nonempty registries.
    old=read(ART/"managed-references/summary.json");env=UnityPy.load(str(ROOT/old["cab"]));older_objects={str(o.path_id):o for o in env.objects};regressions=[]
    for r in old["records"]:
        before=read(ROOT/r["json_path"]);after=read_object_tree(older_objects[r["path_id"]])
        assert {k:v for k,v in before.items() if k!="references"}=={k:v for k,v in after.items() if k!="references"}
        a,b=before["references"]["entries"],after["references"]["entries"]
        assert len(a)==len(b)==r["reference_count"]
        for one,two in zip(a,b):
            assert all(one[k]==two[k] for k in ["index","type","data","empty_type","object_relative_offset","end"])
        regressions.append({"class":r["class"],"registry_entries":len(a),"same_as_previous_decoder":True})
    endpoints=0
    for clip in analysis["clips"]:
        obj=objects[clip["cab"]][clip["path_id"]];tree=obj.read_typetree(check_read=True)
        assert sha(obj.get_raw_data())==clip["object_sha256"] and tree==read(ROOT/clip["tree_path"])
        decoded=decode_clip(tree)
        assert decoded==read(ROOT/clip["decoded_path"])
        assert all(c.get("within_tolerance",False) for c in decoded["endpoint_checks"])
        assert not decoded["events"];endpoints+=len(decoded["endpoint_checks"])
    assert len(analysis["clips"])==2 and endpoints==16 and len(analysis["clip_reference_fields"])==4
    binding_contexts=0;light_contexts=0
    for row in analysis["rows"]:
        for animation in row["animations"]:
            for b in animation["bindings"]:
                assert len(b["path_and_type_candidates"])==1;binding_contexts+=1
                if b["binding"]["binding"]["typeID"]==108:
                    assert b["path_and_type_candidates"][0]["native_field_crc32_candidates"]==["m_Intensity"];light_contexts+=1
    assert binding_contexts==8 and light_contexts==4
    records={r["key"]:r for p in analysis["rows"] for r in p["archive_records"]}
    assert records["attack_parry"]["remark"]=="架刀" and records["attack_bounce"]["remark"]=="拼刀"
    assert len(records)==7 and all(n==0 for n in analysis["effect_player_event_counts"].values())
    report={"passed":True,"validator_sha256":sha(Path(__file__).read_bytes()),"source_node_hash_checks":hashes,"audited_blocks":blocks,
            "component_source_rereads":component_count,"schemas_reproduced":schema_count,"independent_duration_spots":raw_spots,
            "v1_nonempty_regressions":regressions,"referenced_clips":2,"clip_endpoints":endpoints,"binding_contexts":binding_contexts,
            "archive_remark_discrimination":True,"limits":"Offline source/object/format evidence; no execution clock, successful parry, gameplay collision or invulnerability verification."}
    (OUT/"validation.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"passed":True,"source_node_hashes":len(hashes),"components":component_count,"schemas":schema_count,"independent_duration_spots":len(raw_spots),
                      "v1_regressions":len(regressions),"clip_endpoints":endpoints,"binding_contexts":binding_contexts}))


if __name__=="__main__":main()
