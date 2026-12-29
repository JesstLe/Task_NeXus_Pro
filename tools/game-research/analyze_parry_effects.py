"""Separate prefab effect lifetimes, particle settings, clips, and archive fields."""
from pathlib import Path
from collections import Counter
import hashlib
import json
import struct
import sys
import zlib

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/"artifacts/game-research"
OUT=ART/"parry-effects"
sys.path[:0]=[str(Path(__file__).parent),str(Path(__file__).parent/"python")]
from animation_codec import decode_clip
from network_probe import wire_fields
import UnityPy


def read(path):return json.loads(path.read_text(encoding="utf-8"))
def sha(data):return hashlib.sha256(data).hexdigest()
def save(name,value):(OUT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


def main():
    scope=read(OUT/"summary.json");prefabs=read(OUT/"prefabs.json")
    archive_path=ART/"managed-references/game_effect_table_set_archive.bytes";data=archive_path.read_bytes()
    archive=read(ART/"managed-references/effect-archive.json")
    if sha(data)!=archive["payload_sha256"]:raise ValueError("Effect payload changed")
    by_key={r["key"]:r for r in archive["restored_key_matches"]}
    rows=[];clips={};environments={};clip_links=[]
    (OUT/"clips").mkdir(exist_ok=True)
    for p in prefabs:
        players=[c for c in p["components"] if c["class"]=="EffectPlayer"]
        if len(players)!=1:raise ValueError("Expected one EffectPlayer")
        player=read(ROOT/players[0]["tree_path"])
        saved_components={c["path_id"]:c for c in p["components"]}
        # Verify explicitly stored local references against the selected subtree.
        component_refs={}
        for field in ["particles","animations","renderers","lights","effectComponents"]:
            resolved=[]
            for ptr in player[field]:
                if ptr["m_FileID"]!=0 or str(ptr["m_PathID"]) not in saved_components:
                    raise ValueError("EffectPlayer reference outside selected local subtree")
                resolved.append(saved_components[str(ptr["m_PathID"])]["class"])
            component_refs[field]=dict(Counter(resolved))
        particles=[]
        for c in p["components"]:
            if c["class"]!="ParticleSystem":continue
            t=read(ROOT/c["tree_path"])
            particles.append({"object":c,"lengthInSec":t["lengthInSec"],"looping":t["looping"],"playOnAwake":t["playOnAwake"],
                              "simulationSpeed":t["simulationSpeed"],"useUnscaledTime":t["useUnscaledTime"],
                              "startDelay":t["startDelay"],"startLifetime":t["InitialModule"]["startLifetime"],
                              "maxNumParticles":t["InitialModule"]["maxNumParticles"],"emission_enabled":t["EmissionModule"]["enabled"]})
        selected_records=[]
        for key in p["keys"]:
            ar=by_key[key];fs=wire_fields(data[ar["record_value_offset"]:ar["record_value_offset"]+ar["record_bytes"]],ar["record_value_offset"])
            f3=next(f for f in fs if f["field"]==3);inner=wire_fields(f3["data"],f3["value_offset"])
            comment=next(f for f in inner if f["field"]==11)
            vec=next(f for f in inner if f["field"]==5);vectors=[]
            for vf in wire_fields(vec["data"],vec["value_offset"]):
                fields=wire_fields(vf["data"],vf["value_offset"])
                vectors.append({"field":vf["field"],"value_offset":vf["value_offset"],"components":[{"field":x["field"],"raw_hex":x["raw_hex"],"float32_interpretation":struct.unpack("<f",bytes.fromhex(x["raw_hex"]))[0]} for x in fields]})
            selected_records.append({"key":key,"record_value_offset":ar["record_value_offset"],"remark_field_path":"record.f3.f11",
                                     "remark":comment["data"].decode("utf-8"),"remark_value_offset":comment["value_offset"],
                                     "f3_integer_fields":[{"field":x["field"],"value":x["unsigned_varint"],"offset":x["offset"]} for x in inner if x["wire"]==0],
                                     "f3_f5_vector_candidates":vectors})
        animations=[]
        for c in p["components"]:
            if c["class"]!="SimpleAnimation":continue
            t=read(ROOT/c["tree_path"])
            if p["cab"] not in environments:
                env=UnityPy.load(str(ROOT/p["cab"]));environments[p["cab"]]={str(o.path_id):o for o in env.objects}
            objects=environments[p["cab"]]
            go_by_id={g["path_id"]:g for g in p["game_objects"]}
            path_candidates={}
            def walk_go(go_id,relative,visited):
                if go_id in visited:raise ValueError("Cyclic animation subtree")
                visited=visited|{go_id};go=go_by_id[go_id]
                components=[saved_components[str(cp["component"]["m_PathID"])] for cp in go["tree"]["m_Component"]]
                path_candidates.setdefault(zlib.crc32(relative.encode("utf-8")),[]).append({"relative_path":relative,"go_path_id":go_id,"components":components})
                transform=next(cp for cp in components if cp["class"]=="Transform")
                for pointer in read(ROOT/transform["tree_path"])["m_Children"]:
                    if pointer["m_FileID"]!=0:raise ValueError("External animation hierarchy edge")
                    ct=read(ROOT/saved_components[str(pointer["m_PathID"])]["tree_path"]);child_id=str(ct["m_GameObject"]["m_PathID"])
                    name=go_by_id[child_id]["tree"]["m_Name"]
                    walk_go(child_id,relative+"/"+name if relative else name,visited)
            walk_go(str(t["m_GameObject"]["m_PathID"]),"",set())
            refs=[("m_Clip",t["m_Clip"])]+[(f"m_States[{i}].clip",s["clip"]) for i,s in enumerate(t["m_States"])]
            for role,ptr in refs:
                if ptr["m_FileID"]!=0 or str(ptr["m_PathID"]) not in objects:raise ValueError("Animation external needs explicit resolution")
                obj=objects[str(ptr["m_PathID"])];identity=(p["cab"],str(obj.path_id))
                if obj.type.name!="AnimationClip":raise ValueError("Expected actual referenced clip")
                if identity not in clips:
                    ct=obj.read_typetree(check_read=True);decoded=decode_clip(ct)
                    label=Path(p["cab"]).name+"."+str(obj.path_id)
                    raw_tree=OUT/"clips"/(label+".tree.json");decoded_path=OUT/"clips"/(label+".decoded.json")
                    raw_tree.write_text(json.dumps(ct,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
                    decoded_path.write_text(json.dumps(decoded,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
                    clips[identity]={"cab":p["cab"],"cab_sha256":p["cab_sha256"],"path_id":str(obj.path_id),"cab_offset":obj.byte_start,
                                     "bytes":obj.byte_size,"object_sha256":sha(obj.get_raw_data()),"name":ct["m_Name"],"start":decoded["start"],
                                     "stop":decoded["stop"],"scalar_count":decoded["scalar_count"],"bindings":decoded["bindings"],
                                     "events":decoded["events"],"endpoint_checks":decoded["endpoint_checks"],
                                     "tree_path":str(raw_tree.relative_to(ROOT)),"decoded_path":str(decoded_path.relative_to(ROOT))}
                clip=clips[identity]
                bindings=[]
                for binding in clip["bindings"]:
                    b=binding["binding"];matches=[]
                    for candidate in path_candidates.get(b["path"],[]):
                        for cp in candidate["components"]:
                            if int(objects[cp["path_id"]].type)!=b["typeID"]:continue
                            native=read(ROOT/cp["tree_path"])
                            matches.append({"relative_path":candidate["relative_path"],"component":cp,
                                            "native_field_crc32_candidates":[k for k in native if zlib.crc32(k.encode("utf-8"))==b["attribute"]]})
                    bindings.append({"binding":binding,"path_and_type_candidates":matches})
                animations.append({"role":role,"clip_path_id":clip["path_id"],"clip_name":clip["name"],"clip_local_start":clip["start"],"clip_local_stop":clip["stop"],"bindings":bindings})
                clip_links.append({"prefab":p["path"],"player":c["path_id"],"role":role,"pointer":ptr,"resolved":clip["path_id"],"cab":p["cab"]})
        rows.append({"path":p["path"],"keys":p["keys"],"player_object":players[0],"effect_player":player,"component_reference_counts":component_refs,
                     "particles":particles,"animations":animations,"archive_records":selected_records})
    save("analysis.json",{"probe_sha256":sha(Path(__file__).read_bytes()),"prefabs_sha256":sha((OUT/"prefabs.json").read_bytes()),
                          "codec_sha256":sha(Path(__file__).with_name("animation_codec.py").read_bytes()),"rows":rows,"clips":list(clips.values()),
                          "clip_reference_fields":clip_links,"effect_player_event_counts":{k:sum(len(r["effect_player"][k]) for r in rows) for k in ["events","enterEvents","exitEvents","fadingEvents"]},
                          "limits":["Archive f3.f11 strings are observed remarks; they are not complete enum or combat predicate definitions.",
                                    "Vector float interpretations are unassigned candidates, not clocks or world-space transforms.",
                                    "Player duration, particle length and clip local time are distinct static settings, no success window inferred."]})
    print(json.dumps({"players":len(rows),"particles":sum(len(r["particles"]) for r in rows),"clips":len(clips),"clip_field_references":len(clip_links),
                      "player_durations":[[r["keys"],r["effect_player"]["duration"]] for r in rows],
                      "clip_ranges":[[c["name"],c["start"],c["stop"],c["scalar_count"]] for c in clips.values()]},ensure_ascii=False))


if __name__=="__main__":main()
