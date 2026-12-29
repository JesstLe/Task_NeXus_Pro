"""Recover state/motion links, exact set reconstruction and stored bitmaps."""
from collections import Counter,defaultdict
from pathlib import Path
import argparse
import hashlib
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/"artifacts/game-research"
OUT=ART/"state-sets"
sys.path.insert(0,str(Path(__file__).parent))
from network_probe import wire_fields
from global_event_probe import locate
from state_set_model import reconstruct,compile_words,bitmap_contains


def read(path):return json.loads(path.read_text(encoding="utf-8"))
def sha(data):return hashlib.sha256(data).hexdigest()
def save(name,value):(OUT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
def u32(n):
    if n<0 or n>0xffffffffffffffff or n>>32 not in (0,0xffffffff) or (n>>32==0xffffffff and not n&0x80000000):raise ValueError("Not a zero/sign-extended 32-bit bit pattern")
    return n&0xffffffff
def fields(r):return wire_fields(r["data"],r["value_offset"])
def one(fs,n,w):
    values=[f for f in fs if f["field"]==n and f["wire"]==w]
    if len(values)!=1:raise ValueError(f"Missing/ambiguous f{n} wire{w}")
    return values[0]


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--set-hash",type=int);ap.add_argument("--state-hash",type=int);args=ap.parse_args()
    if args.set_hash is not None:
        if not -0x80000000<=args.set_hash<=0xffffffff or (args.state_hash is not None and not -0x80000000<=args.state_hash<=0xffffffff):raise ValueError("Hash must fit signed or unsigned 32 bits")
        sets={r["set_hash"]:r for r in read(OUT/"reconstructed-sets.json")};key=args.set_hash&0xffffffff;row=sets.get(key)
        result={"scope":"Saved static reconstruction, not live game state","set_hash_u32":key,"known_set":row is not None}
        if row:
            result["members"]=len(row["state_hashes"])
            if args.state_hash is not None:
                state=args.state_hash&0xffffffff;result["state_hash_u32"]=state;result["reconstructed_membership"]=state in row["state_hashes"]
                bm=read(OUT/"bitmaps.json");positions={int(k):v for k,v in bm["positions"].items()};words=bm["states"].get(str(state))
                result["stored_bitmap_membership"]=bitmap_contains(words,positions,key) if words is not None else None
        print(json.dumps(result,ensure_ascii=False,indent=2));return
    OUT.mkdir(parents=True,exist_ok=True)
    manifest=read(ART/"combat/target-archives.json");sources={}
    for name in ["all_flat_playable_animators_archive","animation_info_archive","anim_state_set_archive"]:
        record=next(r for r in manifest if r["name"]==name);path=ART/"combat"/(name+".bytes");data=path.read_bytes()
        if sha(data)!=record["sha256"]:raise ValueError("Fixed payload differs")
        sources[name]={"path":str(path.relative_to(ROOT)),"sha256":sha(data),"bytes":len(data),"manifest":record,"data":data}
    animation_map={}
    for r in wire_fields(sources["animation_info_archive"]["data"]):
        if r["field"]!=1:continue
        fs=fields(r);key=one(fs,1,0)["unsigned_varint"]
        if key in animation_map:raise ValueError("Duplicate animation ID")
        animation_map[key]={"id":str(key),"name":one(fs,2,2)["data"].decode("utf-8"),"value_offset":r["value_offset"],"record_sha256":sha(r["data"])}
    flat_rows=[];by_layer_short=defaultdict(set);by_short=defaultdict(set);animators=[];direct_counts=Counter();blend_counts=Counter()
    action_ix=read(ART/"xls-format/BattleAction-index.json")
    action_ids={r["id"] for t in action_ix["tables"] if t["name"]=="BattleAction_Action" for r in t["rows"]}
    logic_ids={r["id"] for t in action_ix["tables"] if t["name"]=="BattleAction_ActionLogic" for r in t["rows"]}
    negative_nodes=0;negative_hits=[]
    flat_data=sources["all_flat_playable_animators_archive"]["data"]
    for ai,r in enumerate(wire_fields(flat_data)):
        fs=fields(r);name=one(fs,1,2)["data"].decode("utf-8");layers=[f for f in fs if f["field"]==5 and f["wire"]==2]
        if len(layers)!=len([f for f in fs if f["field"]==2]) or len(layers)!=len([f for f in fs if f["field"]==3]):raise ValueError("Parallel layer arrays differ")
        animators.append({"name":name,"ordinal":ai,"layer_records":len(layers),"source_value_offset":r["value_offset"]})
        hits,stats,_=locate(r,flat_data,action_ids,logic_ids,12,250000);negative_nodes+=stats.get("fully_consumed_candidate_nodes",0);negative_hits+=hits
        for li,layer in enumerate(layers):
            lfs=fields(layer);keys=[u32(f["unsigned_varint"]) for f in lfs if f["field"]==1];values=[f for f in lfs if f["field"]==2]
            if len(keys)!=len(values):raise ValueError("Layer key/value array lengths differ")
            for si,state in enumerate(values):
                z=fields(state);full=u32(one(z,1,0)["unsigned_varint"]);short=u32(one(z,2,0)["unsigned_varint"])
                if keys[si]!=full:raise ValueError("Parallel state key differs from record")
                motion=one(z,6,0)["unsigned_varint"];clip=animation_map.get(motion)
                direct_counts["zero" if not motion else "matched" if clip else "unmatched"]+=1
                leaves=[]
                for node in [f for f in z if f["field"]==7 and f["wire"]==2]:
                    nf=fields(node);mid=one(nf,9,0)["unsigned_varint"];target=animation_map.get(mid)
                    blend_counts["zero" if not mid else "matched" if target else "unmatched"]+=1
                    leaves.append({"node_value_offset":node["value_offset"],"motion_id":str(mid),"animation":target})
                flat_rows.append({"animator":name,"animator_ordinal":ai,"layer_ordinal":li,"state_ordinal":si,"state_hash":full,"short_hash":short,
                                  "state_value_offset":state["value_offset"],"state_record_sha256":sha(state["data"]),"motion_id":str(motion),"animation":clip,"blend_nodes":leaves})
                by_layer_short[(li,short)].add(full);by_short[short].add(full)
    top=wire_fields(sources["anim_state_set_archive"]["data"]);groups=defaultdict(list)
    for r in top:groups[r["field"]].append(r)
    definitions={};state_tags={};words={};aliases={}
    for r in groups[1]:
        fs=fields(r);key=u32(one(fs,1,0)["unsigned_varint"]);values=defaultdict(list)
        for f in fs:
            if f["wire"]!=0 or f["field"] not in range(1,7):raise ValueError("Unreviewed definition field")
            values[f["field"]].append(u32(f["unsigned_varint"]))
        if key in definitions:raise ValueError("Duplicate set key")
        definitions[key]={"set_hash":key,"source_value_offset":r["value_offset"],"record_sha256":sha(r["data"]),
                          "direct_states":values[2],"short_hashes":values[3],"referenced_sets":values[4],"layer_ordinals":values[5],"excluded_states":values[6]}
    for number,target in [(2,state_tags),(3,words),(5,aliases)]:
        for r in groups[number]:
            fs=fields(r);key=u32(one(fs,1,0)["unsigned_varint"])
            if key in target or any(f["wire"]!=0 or f["field"] not in (1,2) for f in fs):raise ValueError("Unreviewed map field")
            target[key]=[u32(f["unsigned_varint"]) for f in fs if f["field"]==2]
    order=[u32(r["unsigned_varint"]) for r in groups[4]]
    if len(set(order))!=len(order):raise ValueError("Bitmap order duplicates")
    positions={key:i for i,key in enumerate(order)};expected=defaultdict(set)
    for state,tags in state_tags.items():
        for tag in tags:expected[tag].add(state)
    reconstructed,passes=reconstruct(definitions,by_layer_short)
    after,after_passes=reconstruct(definitions,by_layer_short,exclude_after=True)
    without_refs,_=reconstruct(definitions,by_layer_short,include_references=False)
    without_shorts,_=reconstruct(definitions,by_layer_short,use_short=False)
    model_counts={"full_model_exact_sets":sum(reconstructed[k]==expected[k] for k in definitions),
                  "exclude_after_union_exact_sets":sum(after[k]==expected[k] for k in definitions),
                  "no_referenced_set_union_exact_sets":sum(without_refs[k]==expected[k] for k in definitions),
                  "no_short_name_expansion_exact_sets":sum(without_shorts[k]==expected[k] for k in definitions)}
    bitmap_exact=sum(compile_words(state_tags[k],positions,len(v))==v for k,v in words.items())
    mismatched_aliases=[{"short_hash":k,"stored_members":v,"flat_members":sorted(by_short[k])} for k,v in aliases.items() if set(v)!=by_short[k]]
    configs=[];structured=read(ART/"combat-structured/structured-probe.json")
    for file in structured["files"]:
        scripts={o["path_id"]:o["script"]["m_ClassName"] for o in file["objects"] if o.get("script")}
        for obj in file["objects"]:
            cls=scripts.get((obj.get("m_Script") or {}).get("m_PathID"))
            if obj["type"]!="MonoBehaviour" or cls not in ("ActionBreakQueueConfig","CrossStateInputCacheConfig"):continue
            t=read(ART/"combat-structured"/obj["tree_file"])["tree"];item={"class":cls,"source":file["path"],"source_sha256":file["sha256"],"path_id":str(obj["path_id"]),"cab_offset":obj["byte_start"],"tree":t}
            if cls=="ActionBreakQueueConfig":
                key=t["checkStateInfo"]["setHash"]&0xffffffff;members=reconstructed[key]
                item.update(set_hash_u32=key,stored_bitmap_index=positions.get(key),reconstructed_state_count=len(members),
                            matched_state_hashes=sorted(members),direct_animation_names=sorted({r["animation"]["name"] for r in flat_rows if r["state_hash"] in members and r["animation"]}))
            else:
                refs=[]
                for i,row in enumerate(t["AllCacheItems"]):
                    for field in ("StateFrom","TagFrom","StateTo","TagTo"):
                        if not row[field]:continue
                        key=row[field]&0xffffffff;matched=[r for r in flat_rows if r["state_hash"]==key]
                        refs.append({"item":i,"field":field,"raw_value":row[field],"low32":key,"flat_state_matches":len(matched),
                                     "stored_membership_row":key in state_tags,"animation_names":sorted({r["animation"]["name"] for r in matched if r["animation"]})})
                item["references"]=refs
            configs.append(item)
    save("definitions.json",list(definitions.values()));save("flat-states.json",flat_rows);save("state-memberships.json",{str(k):v for k,v in state_tags.items()})
    save("reconstructed-sets.json",[{"set_hash":k,"state_hashes":sorted(v)} for k,v in reconstructed.items()])
    save("bitmaps.json",{"positions":positions,"states":words});save("input-config-links.json",configs)
    report={"probe_sha256":sha(Path(__file__).read_bytes()),"model_sha256":sha(Path(__file__).with_name("state_set_model.py").read_bytes()),
            "wire_locator_sha256":sha(Path(__file__).with_name("global_event_probe.py").read_bytes()),
            "sources":[{k:v for k,v in item.items() if k!="data"} for item in sources.values()],"animators":animators,
            "flat_state_records":len(flat_rows),"distinct_flat_state_hashes":len({r["state_hash"] for r in flat_rows}),
            "direct_motion_id_counts":dict(direct_counts),"blend_motion_id_counts":dict(blend_counts),
            "set_definitions":len(definitions),"state_membership_rows":len(state_tags),"saved_membership_pairs":sum(len(v) for v in state_tags.values()),
            "model_counts":model_counts,"fixed_point":passes,"exclude_after_union_fixed_point":after_passes,
            "bitmap_positions":len(positions),"bitmap_rows":len(words),"bitmap_word_lengths":dict(Counter(len(v) for v in words.values())),"bitmap_rows_exact":bitmap_exact,
            "alias_groups":len(aliases),"alias_groups_exact_flat":len(aliases)-len(mismatched_aliases),"alias_group_differences":mismatched_aliases,
            "all_action_id_scan":{"action_ids":len(action_ids),"logic_ids":len(logic_ids),"fully_consumed_nodes":negative_nodes,"matches":negative_hits,"max_depth":12,"max_nodes_per_animator":250000},
            "input_config_summary":[{k:v for k,v in item.items() if k not in ("tree","matched_state_hashes","direct_animation_names","references")} for item in configs],
            "limits":["Data-equivalent offline reconstruction; no recovered native runtime method.","Both exclusion orders match this snapshot; their original evaluation order remains unproven.",
                      "451 indexed sets do not cover all 2327 sets; missing bitmap index is unknown, not false.","Motion names, input configuration and state membership do not establish exact activation windows or timing units."]}
    save("summary.json",report)
    print(json.dumps({k:report[k] for k in ["flat_state_records","distinct_flat_state_hashes","direct_motion_id_counts","blend_motion_id_counts","set_definitions","saved_membership_pairs","model_counts","bitmap_positions","bitmap_rows_exact","alias_groups_exact_flat","input_config_summary"]},ensure_ascii=False))


if __name__=="__main__":main()
