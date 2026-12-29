"""Resolve the 381 remaining collider configurations to their exact prefab cells.

Reuses the earlier strict object-graph reader in a process-local output folder.
Only explicitly saved paths are decoded. Scriptable method bodies are not run.
"""
from pathlib import Path
from collections import Counter
import argparse
import contextlib
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
COMBAT = ROOT / "artifacts/game-research/combat"
OUT = ROOT / "artifacts/game-research/projectile-prefabs"
sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent / "python")]
import action_probe
import collider_prefab_probe as graph
import compare_collider_archive as comparison
import UnityPy


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(name, value):
    (OUT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


def discover_and_decode():
    source = ROOT / "artifacts/game-research/collider-prefabs/remaining-archive-paths.json"
    manifest = read(source)
    index = (COMBAT/"appres-index.dat").read_bytes()
    if sha(index) != manifest["decoded_index_sha256"] or len(manifest["matches"]) != 381:
        raise ValueError("Fixed secondary candidate scope/index changed")
    selected, bundles = [], {}
    for name, found in manifest["matches"].items():
        if len(found) != 1:
            raise ValueError("Archive candidate path is missing/ambiguous")
        p = found[0]
        if p["bundle"] not in bundles:
            bundles[p["bundle"]] = action_probe.bundle_record(index,p["bundle"])
        rec = bundles[p["bundle"]]
        if rec["declared_size"] != p["declared_source_bytes"] or not any(a["path"]==p["path"] and a["index_data_offset"]==p["offset"] for a in rec["assets"]):
            raise ValueError("Selected path/offset is not in the fixed owning bundle")
        selected.append({"path":p["path"],"offset":p["offset"],"bundle":p["bundle"],"archive_name":name,"index_match_kind":p["match_kind"]})
    discovery = {"paths":selected,"bundles":list(bundles.values()),"source_manifest_sha256":sha(source.read_bytes()),
                 "decoded_index_sha256":sha(index),"scope":"381 exact saved paths; casefold candidate must be checked against actual prefabName"}
    write("discovery.json",discovery)
    directories = []
    for i,bundle in enumerate(discovery["bundles"]):
        directories.append(action_probe.decode_resource_bundle(graph.GAME,index,bundle["bundle"],4,True))
        if (i+1)%100==0:
            print(json.dumps({"directory_audits":i+1,"selected_bundles":len(bundles)}),flush=True)
    total = sum(d["total_decoded"] for d in directories)
    if total > 128*1024*1024:
        raise ValueError("Selected payload pool exceeds 128MiB total decoded bound")
    for i,directory in enumerate(directories):
        folder=COMBAT/directory["index_record"]["bundle"].split("/")[-1]
        saved=folder/"block-audit.json"
        if saved.exists():
            audit=read(saved)
            if audit["source_sha256"]==directory["source_sha256"] and all((folder/n["name"]).is_file() and sha((folder/n["name"]).read_bytes())==n["sha256"] for n in audit["nodes"]):
                continue
        action_probe.decode_resource_bundle(graph.GAME,index,directory["index_record"]["bundle"],4,False)
        if (i+1)%100==0:
            print(json.dumps({"decoded_bundles":i+1}),flush=True)
    print(json.dumps({"selected_prefabs":len(selected),"bundles":len(bundles),"source_bytes":sum(d["source_bytes"] for d in directories),"decoded_bytes":total}),flush=True)
    return discovery


def enhance():
    cells=read(OUT/"prefab-cells.json")
    scopes=read(OUT/"discovery.json")
    selected={p["path"]:p for p in scopes["paths"]}
    extra,schemas,root_types=[],{},Counter()
    (OUT/"schemas").mkdir(exist_ok=True)
    for cell in cells:
        assert cell["cell_tree"]["prefabName"]==selected[cell["path"]]["archive_name"]
        env=UnityPy.load(str(ROOT/cell["cab"]))
        objs={o.path_id:o for o in env.objects}
        scripts={o.path_id:o.read_typetree(check_read=True) for o in env.objects if o.type.name=="MonoScript"}
        root=objs[int(cell["root_object"]["path_id"])]
        root_tree=root.read_typetree(check_read=True)
        root_components=[]
        for cp in root_tree["m_Component"]:
            ptr=cp["component"]
            if ptr["m_FileID"]!=0:
                raise ValueError("Root component reference is external")
            obj=objs[ptr["m_PathID"]]
            if obj.type.name!="MonoBehaviour":continue
            t=obj.read_typetree(check_read=True)
            script=scripts.get(t["m_Script"]["m_PathID"]) if t["m_Script"]["m_FileID"]==0 else None
            label=script["m_ClassName"] if script else "unresolved_script"
            root_types[label]+=1
            root_components.append({"class":label,"script":script,"path_id":str(obj.path_id),"cab_offset":obj.byte_start,"bytes":obj.byte_size,"sha256":sha(obj.get_raw_data()),"tree":t})
            if label not in schemas and script and getattr(obj.serialized_type,"node",None):
                output=OUT/"schemas"/(label+".typetree.txt")
                output.write_text(obj.dump_typetree_structure(),encoding="utf-8")
                schemas[label]={"path":str(output.relative_to(ROOT)),"sha256":sha(output.read_bytes()),"cab":cell["cab"],"object_path_id":str(obj.path_id),"object_offset":obj.byte_start,"object_sha256":sha(obj.get_raw_data())}
        sweep=None
        ptr=cell["cell_tree"]["sweepVolumeCollider"]
        if ptr["m_PathID"]:
            if ptr["m_FileID"]!=0:raise ValueError("External sweep object needs explicit resolution")
            obj=objs[ptr["m_PathID"]]
            t=obj.read_typetree(check_read=True)
            script=scripts.get(t["m_Script"]["m_PathID"])
            if not script or script["m_ClassName"]!="SweepVolumeCollider":raise ValueError("Sweep pointer class differs")
            ids=[h["object"]["path_id"] for h in cell["hit_colliders"]]
            indices=[]
            for p in t["frameColliders"]:
                if p["m_FileID"]!=0 or str(p["m_PathID"]) not in ids:raise ValueError("Sweep collider not in hit_colliders")
                indices.append(ids.index(str(p["m_PathID"])))
            sweep={"path_id":str(obj.path_id),"cab_offset":obj.byte_start,"sha256":sha(obj.get_raw_data()),"tree":t,"frame_collider_indices_in_hit_colliders":indices}
            if "SweepVolumeCollider" not in schemas:
                output=OUT/"schemas/SweepVolumeCollider.typetree.txt"
                output.write_text(obj.dump_typetree_structure(),encoding="utf-8")
                schemas["SweepVolumeCollider"]={"path":str(output.relative_to(ROOT)),"sha256":sha(output.read_bytes()),"cab":cell["cab"],"object_path_id":str(obj.path_id),"object_offset":obj.byte_start,"object_sha256":sha(obj.get_raw_data())}
        extra.append({"name":cell["cell_tree"]["prefabName"],"path":cell["path"],"cab":cell["cab"],"root_components":root_components,"sweep":sweep})
    write("extra-components.json",extra)
    write("schemas.json",schemas)
    report=read(OUT/"summary.json")
    report.update({"wrapper_sha256":sha(Path(__file__).read_bytes()),"graph_helper_sha256":sha(Path(graph.__file__).read_bytes()),
                   "comparison_helper_sha256":sha(Path(comparison.__file__).read_bytes()),"root_component_classes":dict(root_types),
                   "sweep_objects":sum(bool(x["sweep"]) for x in extra),"schema_classes":list(schemas),
                   "scope":"381 projectile candidate roots and local collider references; casefold path identity checked against actual prefabName. No runtime method execution."})
    write("summary.json",report)
    print(json.dumps({"parsed_projectiles":len(cells),"sweep_objects":report["sweep_objects"],"root_classes":dict(root_types)}),flush=True)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--decode",action="store_true")
    ap.add_argument("--analyze",action="store_true")
    args=ap.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    if args.decode:discover_and_decode()
    if args.analyze:
        graph.OUT=OUT
        comparison.OUT=OUT
        with (OUT/"analysis-log.txt").open("w",encoding="utf-8") as log,contextlib.redirect_stdout(log):
            graph.analyze(read(OUT/"discovery.json"))
            comparison.main()
        enhance()


if __name__=="__main__":main()
