"""Follow CollideCellAgent -> SimpleAnimation -> clip PPtrs in fixed offline CABs."""
from pathlib import Path
from collections import Counter, defaultdict
import hashlib
import json
import sys
import zlib

ROOT = Path(__file__).resolve().parents[2]
PRE = ROOT / "artifacts/game-research/collider-prefabs"
OUT = ROOT / "artifacts/game-research/collider-animation"
sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent / "python")]
import UnityPy
from animation_codec import decode_clip


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "clips").mkdir(exist_ok=True)
    scope = read(PRE / "summary.json")
    cells = read(PRE / "prefab-cells.json")
    bundles = list(scope["bundles"])
    # Exact missing CAB identities were located by the metadata-only probe.
    # Only their three explicitly matched full block audits are added here.
    directory_summary = ROOT / "artifacts/game-research/cab-directories/summary.json"
    if directory_summary.exists():
        for cab_key, found in read(directory_summary)["found"].items():
            folder = ROOT / "artifacts/game-research/combat" / found["bundle"].split("/")[-1]
            audit = read(folder / "block-audit.json")
            node = next(n for n in audit["nodes"] if n["name"].casefold() == cab_key)
            if audit["source"] != found["source"]:
                raise ValueError("Additional CAB owner differs from exact directory match")
            bundles.append({"bundle": found["bundle"], "source": audit["source"], "source_sha256": audit["source_sha256"],
                            "source_bytes": audit["source_bytes"], "cab": str((folder/node["name"]).relative_to(ROOT)),
                            "cab_sha256": node["sha256"], "cab_bytes": node["bytes"]})
    environments, sources, caches = {}, {}, {}
    for b in bundles:
        path = ROOT / b["cab"]
        if sha(path.read_bytes()) != b["cab_sha256"]:
            raise ValueError("Fixed source CAB changed")
        key = path.name.casefold()
        env = UnityPy.load(str(path))
        environments[key] = {"objects": {o.path_id: o for o in env.objects}, "env": env}
        sources[key] = b
        caches[key] = {}

    def tree(key, obj):
        if obj.path_id not in caches[key]:
            caches[key][obj.path_id] = obj.read_typetree(check_read=True)
        return caches[key][obj.path_id]

    def ref(key, owner, ptr):
        if ptr["m_PathID"] == 0:
            return None
        target_key = key
        external_path = None
        if ptr["m_FileID"]:
            i = ptr["m_FileID"] - 1
            if not 0 <= i < len(owner.assets_file.externals):
                raise ValueError("PPtr fileID exceeds source external table")
            external_path = owner.assets_file.externals[i].path
            target_key = external_path.rsplit("/", 1)[-1].casefold()
        if target_key not in environments:
            return {"unresolved_external": external_path, "target_cab": target_key, "target_path_id": str(ptr["m_PathID"])}
        obj = environments[target_key]["objects"].get(ptr["m_PathID"])
        if obj is None:
            return {"unresolved_object": True, "target_cab": target_key, "target_path_id": str(ptr["m_PathID"])}
        return target_key, obj

    def identity(key, obj):
        return {"cab": sources[key]["cab"], "cab_sha256": sources[key]["cab_sha256"], "path_id": str(obj.path_id),
                "type": obj.type.name, "cab_offset": obj.byte_start, "bytes": obj.byte_size, "sha256": sha(obj.get_raw_data())}

    def hierarchy(key, animation, root_ptr):
        resolved = ref(key, animation, root_ptr)
        if not isinstance(resolved, tuple):
            raise ValueError("Animation GameObject unresolved")
        go_key, root_go = resolved
        rt = tree(go_key, root_go)
        transforms = []
        for cp in rt["m_Component"]:
            target = ref(go_key, root_go, cp["component"])
            if isinstance(target, tuple) and target[1].type.name == "Transform":
                transforms.append(target)
        if len(transforms) != 1:
            raise ValueError("Animation root Transform ambiguous")
        result = defaultdict(list)
        visited = set()

        def walk(tkey, transform, relative, depth):
            if depth > 128 or len(visited) > 4096 or (tkey, transform.path_id) in visited:
                raise ValueError("Invalid/unbounded animation hierarchy")
            visited.add((tkey, transform.path_id))
            tt = tree(tkey, transform)
            gkey, go = ref(tkey, transform, tt["m_GameObject"])
            gt = tree(gkey, go)
            component_types = []
            for cp in gt["m_Component"]:
                obj = ref(gkey, go, cp["component"])
                if isinstance(obj, tuple):
                    component_types.append({"type_id": int(obj[1].type), "type": obj[1].type.name, "path_id": str(obj[1].path_id), "cab_key": obj[0]})
            result[zlib.crc32(relative.encode("utf-8"))].append({"relative_path": relative, "transform_path_id": str(transform.path_id),
                                                               "game_object_path_id": str(go.path_id), "component_types": component_types})
            for cp in tt["m_Children"]:
                ckey, child = ref(tkey, transform, cp)
                cgt_key, cgo = ref(ckey, child, tree(ckey, child)["m_GameObject"])
                name = tree(cgt_key, cgo)["m_Name"]
                walk(ckey, child, relative + "/" + name if relative else name, depth+1)
        walk(*transforms[0], "", 0)
        return result

    players, clip_objects, unresolved, null_count = [], {}, [], 0
    schema_saved = False
    for cell in cells:
        key = Path(cell["cab"]).name.casefold()
        for agent in cell["agents"]:
            ptr = agent["tree"]["anim"]
            if not ptr["m_PathID"]:
                null_count += 1
                continue
            agent_obj = environments[key]["objects"][int(agent["object"]["path_id"])]
            target = ref(key, agent_obj, ptr)
            if not isinstance(target, tuple):
                unresolved.append({"name": cell["cell_tree"]["prefabName"], "edge": "agent.anim", "detail": target})
                continue
            akey, animation = target
            at = tree(akey, animation)
            skey, script = ref(akey, animation, at["m_Script"])
            st = tree(skey, script)
            if animation.type.name != "MonoBehaviour" or st["m_ClassName"] != "SimpleAnimation":
                raise ValueError("anim edge is not the actual SimpleAnimation type")
            if not schema_saved:
                (OUT / "SimpleAnimation.typetree.txt").write_text(animation.dump_typetree_structure(), encoding="utf-8")
                schema_saved = True
            paths = hierarchy(akey, animation, at["m_GameObject"])
            record = {"name": cell["cell_tree"]["prefabName"], "agent": agent["object"], "animation": identity(akey, animation),
                      "script_identity": st, "tree": at, "clips": []}
            refs = [("m_Clip", at["m_Clip"])] + [(f"m_States[{i}].clip", s["clip"]) for i,s in enumerate(at["m_States"])]
            for role, cp in refs:
                resolved = ref(akey, animation, cp)
                if not isinstance(resolved, tuple):
                    unresolved.append({"name": record["name"], "edge": role, "detail": resolved})
                    continue
                ckey, clip = resolved
                if clip.type.name != "AnimationClip":
                    raise ValueError("Clip pointer targets different class")
                ident = (ckey, clip.path_id)
                clip_objects[ident] = clip
                ct = tree(ckey, clip)
                bindings = []
                for binding in ct["m_ClipBindingConstant"]["genericBindings"]:
                    candidates = paths.get(binding["path"], [])
                    typed = [n for n in candidates if any(c["type_id"] == binding["typeID"] for c in n["component_types"])]
                    property_candidates = set()
                    if binding["typeID"] != 4:
                        def scalar_paths(value, prefix=""):
                            if isinstance(value, dict):
                                if set(value) == {"m_FileID", "m_PathID"}:
                                    return
                                for name, part in value.items():
                                    yield from scalar_paths(part, prefix + "." + name if prefix else name)
                            elif isinstance(value, (int, float, bool)):
                                yield prefix
                        for candidate in typed:
                            for component in candidate["component_types"]:
                                if component["type_id"] != binding["typeID"]:
                                    continue
                                owner = environments[component["cab_key"]]["objects"][int(component["path_id"])]
                                property_candidates.update(p for p in scalar_paths(tree(component["cab_key"], owner))
                                                           if zlib.crc32(p.encode("utf-8")) == binding["attribute"])
                    bindings.append({"binding": binding, "path_crc32_candidates": candidates, "type_compatible_candidates": typed,
                                     "native_field_crc32_candidates": sorted(property_candidates)})
                record["clips"].append({"role": role, "source_pointer": cp, "clip": identity(ckey, clip), "clip_name": ct["m_Name"], "binding_targets": bindings})
            players.append(record)
    clips, errors = [], []
    for (key, path_id), obj in clip_objects.items():
        try:
            t = tree(key, obj)
            decoded = decode_clip(t)
            raw_path = OUT / "clips" / (Path(sources[key]["cab"]).name + "." + str(path_id) + ".tree.json")
            raw_path.write_text(json.dumps(t, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
            output = raw_path.with_name(raw_path.name.replace(".tree.json", ".decoded.json"))
            output.write_text(json.dumps(decoded, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
            clips.append({"object": identity(key,obj), "name": decoded["name"], "start": decoded["start"], "stop": decoded["stop"],
                          "sample_rate": decoded["sample_rate"], "scalar_count": decoded["scalar_count"],
                          "bindings": decoded["bindings"], "events": decoded["events"], "explicit_float_curve_count": len(decoded["explicit_float_curves"]),
                          "endpoint_checks": decoded["endpoint_checks"], "continuity_checks": decoded["continuity_checks"],
                          "stream_frames": len(decoded["stream"]["frames"]), "storage": {"stream": len(decoded["stream"]["channels"]), "dense": decoded["dense"]["m_CurveCount"], "constant": len(decoded["constant"])},
                          "tree_json": str(raw_path.relative_to(ROOT)), "tree_json_sha256": sha(raw_path.read_bytes()),
                          "decoded_json": str(output.relative_to(ROOT)), "decoded_json_sha256": sha(output.read_bytes())})
        except (ValueError,KeyError) as error:
            errors.append({"object": identity(key,obj), "error": str(error)})
    write("players.json", players)
    write("clips.json", clips)
    counters = Counter()
    for c in clips:
        for b in c["bindings"]:
            counters["binding:" + str(b["binding"]["typeID"]) + ":" + str(b["binding"]["attribute"])] += 1
        for check in c["endpoint_checks"]:
            counters["endpoint_not_evaluated" if "not_evaluated" in check else "endpoint_passed" if check["within_tolerance"] else "endpoint_different"] += 1
        for check in c["continuity_checks"]:
            counters["continuity_not_evaluated" if "not_evaluated" in check else "continuity_stepped_candidate" if check["stepped_candidate"] else "continuity_passed" if check["within_tolerance"] else "continuity_different"] += 1
        counters["events"] += len(c["events"])
        counters["explicit_float_curves"] += c["explicit_float_curve_count"]
    targets = Counter(len(b["type_compatible_candidates"]) for p in players for c in p["clips"] for b in c["binding_targets"])
    report = {"probe_sha256": sha(Path(__file__).read_bytes()), "codec_sha256": sha(Path(__file__).with_name("animation_codec.py").read_bytes()),
              "source_prefabs_sha256": sha((PRE / "prefab-cells.json").read_bytes()), "source_bundles": bundles,
              "agent_anim_null": null_count, "simple_animation_players": len(players), "unique_referenced_clips": len(clip_objects),
              "decoded_clips": len(clips), "unresolved_references": unresolved, "clip_decode_errors": errors, "counts": dict(counters),
              "binding_target_candidate_counts": dict(targets), "scope": "Fixed 8260 agent anim pointers and all their clip/state references; no game code execution or activation-window inference"}
    write("summary.json", report)
    print(json.dumps({k:v for k,v in report.items() if k not in ("source_bundles", "unresolved_references", "clip_decode_errors")}
                     | {"unresolved_reference_count": len(unresolved), "clip_decode_error_count": len(errors)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
