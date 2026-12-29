"""Validate whole-snapshot set reconstruction, word queries and input links."""
from collections import defaultdict
from pathlib import Path
import hashlib
import json
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/"artifacts/game-research"
OUT=ART/"state-sets"
sys.path.insert(0,str(Path(__file__).parent))
from state_set_model import reconstruct,compile_words,bitmap_contains
from network_probe import wire_fields


def read(path):return json.loads(path.read_text(encoding="utf-8"))
def sha(data):return hashlib.sha256(data).hexdigest()


def main():
    s=read(OUT/"summary.json");defs={r["set_hash"]:r for r in read(OUT/"definitions.json")};rows=read(OUT/"flat-states.json")
    memberships={int(k):set(v) for k,v in read(OUT/"state-memberships.json").items()};bm=read(OUT/"bitmaps.json")
    positions={int(k):v for k,v in bm["positions"].items()};words={int(k):v for k,v in bm["states"].items()}
    for key,name in [("probe_sha256","state_set_probe.py"),("model_sha256","state_set_model.py"),("wire_locator_sha256","global_event_probe.py")]:
        assert s[key]==sha(Path(__file__).with_name(name).read_bytes())
    cab_manifest=read(ART/"network/summary.json");cab=Path(cab_manifest["cab"])
    assert sha(cab.read_bytes())==cab_manifest["cab_sha256"]
    for source in s["sources"]:
        data=(ROOT/source["path"]).read_bytes();assert sha(data)==source["sha256"]
        with cab.open("rb") as stream:
            stream.seek(int(source["manifest"]["payload_cab_offset"],16));assert stream.read(source["bytes"])==data
    lookup=defaultdict(set)
    for r in rows:lookup[(r["layer_ordinal"],r["short_hash"])].add(r["state_hash"])
    model,passes=reconstruct(defs,lookup);saved={r["set_hash"]:set(r["state_hashes"]) for r in read(OUT/"reconstructed-sets.json")}
    expected=defaultdict(set)
    for state,tags in memberships.items():
        for tag in tags:expected[tag].add(state)
    expected_all={k:expected[k] for k in defs}
    assert model==saved==expected_all and len(model)==2327 and sum(len(v) for v in model.values())==683610
    assert passes=={"changed_passes":2,"stability_check_pass":3}
    assert s["model_counts"]=={"full_model_exact_sets":2327,"exclude_after_union_exact_sets":2327,"no_referenced_set_union_exact_sets":2181,"no_short_name_expansion_exact_sets":1563}
    assert len(words)==len(memberships)==20007 and len(positions)==451 and set(words)==set(memberships)
    by_word=[[tag for tag,i in positions.items() if i//32==word] for word in range(15)]
    for state,actual in words.items():
        # Independent bit assembly uses arithmetic sum and pow instead of the
        # model helper's bitwise OR; all 300105 saved words are compared.
        expected_words=[sum(2**(positions[tag]%32) for tag in tags if tag in memberships[state]) for tags in by_word]
        assert actual==expected_words==compile_words(memberships[state],positions)
        assert actual[-1]>>3==0
    # Re-read every saved flat state hash, short hash and direct motion ID from
    # raw protobuf records; the name dictionary is the same immutable payload.
    flat=next(x for x in s["sources"] if Path(x["path"]).stem=="all_flat_playable_animators_archive")
    data=(ROOT/flat["path"]).read_bytes()
    # Index real length-delimited records by start, without guessed ends.
    actual_by_offset={}
    for root in wire_fields(data):
        for layer in [f for f in wire_fields(root["data"],root["value_offset"]) if f["field"]==5]:
            for r in [f for f in wire_fields(layer["data"],layer["value_offset"]) if f["field"]==2]:actual_by_offset[r["value_offset"]]=r
    for row in rows:
        r=actual_by_offset[row["state_value_offset"]];fs=wire_fields(r["data"],r["value_offset"])
        assert sha(r["data"])==row["state_record_sha256"]
        assert next(f["unsigned_varint"]&0xffffffff for f in fs if f["field"]==1)==row["state_hash"]
        assert next(f["unsigned_varint"]&0xffffffff for f in fs if f["field"]==2)==row["short_hash"]
        assert str(next(f["unsigned_varint"] for f in fs if f["field"]==6))==row["motion_id"]
    assert len(rows)==57774 and s["direct_motion_id_counts"]=={"zero":4834,"matched":52940}
    assert s["blend_motion_id_counts"]=={"zero":4856,"matched":17025}
    assert s["all_action_id_scan"]["fully_consumed_nodes"]==80587 and not s["all_action_id_scan"]["matches"]
    assert s["alias_groups_exact_flat"]==963 and len(s["alias_group_differences"])==1
    configs=read(OUT/"input-config-links.json");guard=next(r for r in configs if r["class"]=="ActionBreakQueueConfig")
    cache=next(r for r in configs if r["class"]=="CrossStateInputCacheConfig")
    sys.path.insert(0,str(Path(__file__).parent/"python"))
    import UnityPy
    config_sources={}
    for config in configs:
        if config["source"] not in config_sources:
            source=Path(config["source"]);assert sha(source.read_bytes())==config["source_sha256"]
            env=UnityPy.load(str(source));config_sources[config["source"]]={str(o.path_id):o for o in env.objects}
        obj=config_sources[config["source"]][config["path_id"]]
        assert obj.byte_start==config["cab_offset"] and obj.read_typetree(check_read=True)==config["tree"]
    assert guard["set_hash_u32"]==3115106207 and guard["stored_bitmap_index"] is None
    assert set(guard["matched_state_hashes"])==model[3115106207] and len(model[3115106207])==44
    named_state_refs=[r for r in cache["references"] if r["field"] in ("StateFrom","StateTo")]
    assert len(named_state_refs)==30 and all(r["flat_state_matches"] for r in named_state_refs)
    assert len([r for r in cache["references"] if r["field"] in ("TagFrom","TagTo")])==8
    synthetic=[]
    def d(direct=(),short=(),layers=(),refs=(),exclude=()):
        return {"direct_states":list(direct),"short_hashes":list(short),"layer_ordinals":list(layers),"referenced_sets":list(refs),"excluded_states":list(exclude)}
    small={10:d([1],[42],[1],[20],[2]),20:d([2])};lx={(0,42):{90},(1,42):{2,3}}
    before,_=reconstruct(small,lx);after,_=reconstruct(small,lx,exclude_after=True)
    assert before[10]=={1,2,3} and after[10]=={1,3};synthetic.append("exclusion orders differ outside matching snapshot")
    cycle,_=reconstruct({10:d([5],refs=[20]),20:d([7],refs=[10])},{})
    assert cycle[10]==cycle[20]=={5,7};synthetic.append("positive reference cycle reaches least fixed point")
    assert 90 not in before[10];synthetic.append("layer ordinal selection discriminates aliases")
    try:reconstruct({1:d(refs=[2])},{})
    except ValueError:synthetic.append("unknown referenced set rejected")
    else:raise AssertionError("missing set accepted")
    pos={10:31,20:32,30:450};w=compile_words({10,20,30},pos)
    assert w[0]==0x80000000 and w[1]==1 and w[14]==4
    assert all(bitmap_contains(w,pos,k) for k in pos);synthetic.append("word boundary and last indexed bit")
    assert bitmap_contains(w,pos,999) is None;synthetic.append("missing bitmap index is unknown")
    indexed_tag=next(iter(positions));indexed_member=next(iter(model[indexed_tag]));cli=[]
    for tag,state,expected_bitmap in [(3115106207,guard["matched_state_hashes"][0],None),(indexed_tag,indexed_member,True)]:
        run=subprocess.run([sys.executable,"-X","utf8",str(Path(__file__).with_name("state_set_probe.py")),"--set-hash",str(tag),"--state-hash",str(state)],cwd=ROOT,capture_output=True,text=True,encoding="utf-8",check=True)
        value=json.loads(run.stdout);assert value["reconstructed_membership"] is True and value["stored_bitmap_membership"] is expected_bitmap
        cli.append(value)
    report={"passed":True,"validator_sha256":sha(Path(__file__).read_bytes()),"original_payload_slices":3,"reconstructed_sets":len(model),"matching_membership_pairs":683610,
            "independent_bitmap_word_comparisons":20007*15,"flat_state_record_checks":len(rows),"input_named_state_fields":len(named_state_refs),"input_config_source_rereads":len(configs),
            "synthetic_cases":synthetic,"cli_cases":cli,"limits":"Whole-snapshot data equivalence; synthetic operations and offline queries are not runtime game behavior or timing evidence."}
    (OUT/"validation.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"passed":True,"sets":len(model),"pairs":683610,"bitmap_words":20007*15,"flat_records":len(rows),"synthetic_cases":len(synthetic),"cli_cases":len(cli)}))


if __name__=="__main__":main()
