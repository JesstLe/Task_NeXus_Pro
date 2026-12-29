"""Follow seven restored effect keys to five explicit prefab object subtrees."""
from pathlib import Path
from collections import Counter
import argparse
import bisect
import hashlib
import json
import re
import sys

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/"artifacts/game-research"
OUT=ART/"parry-effects"
GAME=Path(r"D:\Games\yjwj\Naraka\program")
sys.path[:0]=[str(Path(__file__).parent),str(Path(__file__).parent/"python")]
import action_probe
import UnityPy
from typetree_v1 import read_object_tree
KEYS={"attack_parry","attack_bounce","通用振刀红光3","通用振刀红光3跳跃","双节棍振刀红光3","双节棍振刀红光3跳跃","大佛振刀红光"}


def sha(data):return hashlib.sha256(data).hexdigest()
def read(path):return json.loads(path.read_text(encoding="utf-8"))
def save(name,value):(OUT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


def discover():
    archive_path=ART/"managed-references/effect-archive.json"
    archived=read(archive_path)
    targets=[r for r in archived["restored_key_matches"] if r["key"] in KEYS]
    if {r["key"] for r in targets}!=KEYS:raise ValueError("Explicit target key set changed")
    index=(ART/"combat/appres-index.dat").read_bytes()
    audit=read(ART/"combat/index-audit.json")
    if sha(index)!=audit["entry_sha256"]:raise ValueError("Fixed index changed")
    boundaries=[]
    for m in re.finditer(rb"\x20[0-9a-f]{32}\x20[0-9a-f]{32}",index):
        value,_,start=action_probe.read_index_string(index,m.end()+4)
        if re.fullmatch(r"[a-z0-9]/[a-z0-9]/[a-z0-9_]+",value):boundaries.append((start,value))
    starts=[s for s,b in boundaries];bundles={};rows=[]
    for target in targets:
        p=target["index_path_match"];offset=int(p["offset"],16)
        bundle=boundaries[bisect.bisect_right(starts,offset)-1][1]
        if bundle not in bundles:bundles[bundle]=action_probe.bundle_record(index,bundle)
        if not any(a["path"]==p["path"] and int(a["index_data_offset"],16)==offset for a in bundles[bundle]["assets"]):
            raise ValueError("Index owner/path/offset differ")
        rows.append({"key":target["key"],"path":p["path"],"index_offset":p["offset"],"bundle":bundle,
                     "effect_record_value_offset":target["record_value_offset"],"effect_record_sha256":target["record_sha256"]})
    result={"source_effect_archive_sha256":sha(archive_path.read_bytes()),"decoded_index_sha256":sha(index),"targets":rows,"bundles":list(bundles.values())}
    save("discovery.json",result)
    return index,result


def decode(index,discovery):
    info=[action_probe.decode_resource_bundle(GAME,index,b["bundle"],64,True) for b in discovery["bundles"]]
    if sum(x["total_decoded"] for x in info)>384*1024*1024:raise ValueError("Selected pool exceeds 384MiB decoded bound")
    for x in info:
        folder=ART/"combat"/x["index_record"]["bundle"].split("/")[-1];saved=folder/"block-audit.json"
        if saved.exists():
            audit=read(saved)
            if audit["source_sha256"]==x["source_sha256"] and all(sha((folder/n["name"]).read_bytes())==n["sha256"] for n in audit["nodes"]):continue
        action_probe.decode_resource_bundle(GAME,index,x["index_record"]["bundle"],64,False)
    return info


def analyze(discovery):
    bundles=[];prefabs=[];schemas={}
    (OUT/"objects").mkdir(exist_ok=True);(OUT/"schemas").mkdir(exist_ok=True)
    for bundle in discovery["bundles"]:
        folder=ART/"combat"/bundle["bundle"].split("/")[-1];audit=read(folder/"block-audit.json")
        nodes=[n for n in audit["nodes"] if not n["name"].endswith(".resS")]
        if len(nodes)!=1:raise ValueError("Expected one metadata CAB")
        cab=folder/nodes[0]["name"]
        if sha(cab.read_bytes())!=nodes[0]["sha256"]:raise ValueError("CAB differs from audit")
        env=UnityPy.load(str(cab));objects={o.path_id:o for o in env.objects}
        scripts={i:o.read_typetree(check_read=True) for i,o in objects.items() if o.type.name=="MonoScript"}
        cache={}
        def tree(obj):
            if obj.path_id not in cache:
                try:cache[obj.path_id]=read_object_tree(obj)
                except (ValueError,TypeError) as error:
                    schema=OUT/("failed-"+str(obj.path_id)+".typetree.txt")
                    schema.write_text(obj.dump_typetree_structure(),encoding="utf-8")
                    save("parse-failure.json",{"cab":str(cab.relative_to(ROOT)),"path_id":str(obj.path_id),"type":obj.type.name,
                                              "cab_offset":obj.byte_start,"bytes":obj.byte_size,"schema_path":str(schema.relative_to(ROOT)),"error":str(error)})
                    raise
            return cache[obj.path_id]
        def local(ptr):
            if ptr["m_FileID"]!=0 or ptr["m_PathID"] not in objects:raise ValueError("Unresolved subtree graph edge")
            return objects[ptr["m_PathID"]]
        unique_paths={r["path"] for r in discovery["targets"] if r["bundle"]==bundle["bundle"]}
        for logical in sorted(unique_paths):
            root=env.container[logical].deref()
            if root.type.name!="GameObject":raise ValueError("Target is not a GameObject")
            stack=[root];seen=set();go_rows=[];component_rows=[]
            while stack:
                go=stack.pop()
                if go.path_id in seen:raise ValueError("Duplicate/cyclic subtree")
                seen.add(go.path_id);t=tree(go);transform=None
                go_rows.append({"path_id":str(go.path_id),"cab_offset":go.byte_start,"tree":t,"sha256":sha(go.get_raw_data())})
                for cp in t["m_Component"]:
                    obj=local(cp["component"]);ct=tree(obj)
                    label=obj.type.name;script=None
                    if label=="MonoBehaviour":
                        sp=ct["m_Script"];script=scripts.get(sp["m_PathID"]) if sp["m_FileID"]==0 else None
                        label=script["m_ClassName"] if script else "unresolved_script"
                    if obj.type.name=="Transform":transform=ct
                    ref={"cab":str(cab.relative_to(ROOT)),"path_id":str(obj.path_id),"cab_offset":obj.byte_start,"bytes":obj.byte_size,
                         "type":obj.type.name,"class":label,"script":script,"sha256":sha(obj.get_raw_data())}
                    output=OUT/"objects"/(cab.name+"."+str(obj.path_id)+".json")
                    output.write_text(json.dumps(ct,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
                    ref["tree_path"]=str(output.relative_to(ROOT));component_rows.append(ref)
                    if label not in schemas and getattr(obj.serialized_type,"node",None):
                        schema=OUT/"schemas"/(label+".typetree.txt");schema.write_text(obj.dump_typetree_structure(),encoding="utf-8")
                        schemas[label]={**ref,"schema_path":str(schema.relative_to(ROOT)),"schema_sha256":sha(schema.read_bytes())}
                if transform is None:raise ValueError("Target GameObject has no Transform")
                for ptr in reversed(transform["m_Children"]):
                    child_transform=local(ptr);child=local(tree(child_transform)["m_GameObject"]);stack.append(child)
            prefabs.append({"path":logical,"keys":[r["key"] for r in discovery["targets"] if r["path"]==logical],
                            "cab":str(cab.relative_to(ROOT)),"cab_sha256":nodes[0]["sha256"],"root_path_id":str(root.path_id),
                            "game_objects":go_rows,"components":component_rows,"component_counts":dict(Counter(c["class"] for c in component_rows))})
        bundles.append({"bundle":bundle["bundle"],"source":audit["source"],"source_sha256":audit["source_sha256"],"source_bytes":audit["source_bytes"],
                        "total_decoded":audit["total_decoded"],"blocks":len(audit["blocks"]),"nodes":audit["nodes"],
                        "cab":str(cab.relative_to(ROOT)),"cab_sha256":nodes[0]["sha256"],"total_objects_in_cab":len(objects),"objects_read":len(cache)})
    save("prefabs.json",prefabs);save("schemas.json",schemas)
    report={"probe_sha256":sha(Path(__file__).read_bytes()),"container_helper_sha256":sha(Path(action_probe.__file__).read_bytes()),
            "typetree_v1_helper_sha256":sha(Path(__file__).with_name("typetree_v1.py").read_bytes()),"parse_complete":True,
            "source_bundles":bundles,"prefabs":len(prefabs),"restored_keys":len(discovery["targets"]),
            "game_objects":sum(len(p["game_objects"]) for p in prefabs),"components":sum(len(p["components"]) for p in prefabs),
            "component_counts":dict(sum((Counter(p["component_counts"]) for p in prefabs),Counter())),
            "limits":["Five selected prefab subtrees only; unrelated bundle objects not fully parsed.",
                      "External animation/material/nested-prefab references need explicit identity resolution.",
                      "Effect lifetime is not parry success, collision activation or invulnerability timing."]}
    save("summary.json",report)
    print(json.dumps({k:v for k,v in report.items() if k not in ("source_bundles","limits")},ensure_ascii=False))


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--decode",action="store_true");ap.add_argument("--analyze",action="store_true");args=ap.parse_args()
    OUT.mkdir(parents=True,exist_ok=True);index,discovery=discover()
    if args.decode:
        info=decode(index,discovery);print(json.dumps({"bundles":len(info),"source_bytes":sum(x["source_bytes"] for x in info),"decoded_bytes":sum(x["total_decoded"] for x in info)}),flush=True)
    if args.analyze:analyze(discovery)


if __name__=="__main__":main()
