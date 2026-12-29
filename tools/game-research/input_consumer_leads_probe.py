"""Bounded re-read of existing input/action evidence; never loads game code.

This module reads one already extracted ordinary CAB, frozen JSON evidence, one
event payload and one decoded DDBL. It neither scans the installation nor
disassembles protected modules. Only the new report directory and its Markdown
companion are written. Field aliases in the DDBL remain aliases, not source APIs.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import sys

BASE = Path(__file__).resolve().parents[2]
RESEARCH = BASE / "artifacts/game-research"
OUT = RESEARCH / "input-consumer-leads"
DOC = BASE / "docs/performance/input-consumer-leads.md"
CAB_NAME = "CAB-51bb9f485c2ef7121c1548b6fc4e670b"
CAB_REL = f"combat/a89c86ec6df2a5d1/{CAB_NAME}"
CAB_SHA = "f6e06ef65ff07cf78b1e87c14a6661edfa18227047bb4a6f12fdfbcc66c0a17d"
FROZEN = {
    "combat-structured/structured-probe.json": "3e51c7c84ac42caf4d0f2caf2533cd30deab03ce78d20dbf2d7ab6bb6daa0936",
    "combat-structured/summary.json": "e97d42e3787cfde0b565a6b2a75ebc3752c2ed9d5eac917ba3c4e8e79fe05512",
    "combat-structured/monobehaviour-script-links.json": "91d8e0fc403f7034bf2c155a6beda5765130fc14a4f237019bb44ae0708c0cb7",
    "state-sets/input-config-links.json": "9b4403ae5827b9ddd0ca658b3294515db138b031a9739180d3aa247d85860dfb",
    "state-sets/summary.json": "a9da2e8c9ae7738195f63f2075805466aa189b9deddfa0dfc25572e865644f42",
    "action-links/summary.json": "db89a7172dae101beb97d55782db765d6be3e307104060feac43a5189c9a1e45",
    "schema/scripts.json": "10dee4946d489b3080b9cc4e6df6f79b025e61011815f09c0cafd8e5c2f55642",
    "schema/summary.json": "45fcfc125b2507d675d431557eacc0bd0673683c9b2c8df71c087b07ec294169",
    "global-events/summary.json": "83660c3bac5ba2e0417a83c59738ae704cafeb4aa55125ec9212a56ea9c0787b",
    "global-events/events.json": "a4d1abd302095b53ffd34ddf00e514a4d8ec03419f39275a8b5bc388bf202cea",
    "global-events/edges.json": "6f21f8e94b2ee19003c9e42654c6746d369802e1be96baa3dfc9450e34835dde",
    "global-events/referenced-actions.json": "44c07ed97750c0a139ce33c0211357742dafd2a07d2743b52bd1b654f691e102",
    "xls-format/BattleAction-records.json": "7299253a994ddd1e60dc82e720f92db2df8cace15b115b174a1f4f31e35c9346",
    "xls-format/row-links.json": "91965a552009160a2677f991a9bf585ea3327e7f1cf66265cb7a8305a84e5087",
    "native-input/summary.json": "ea74782f8b71716b92fe43c0717094ccd315de39af98a098a64f97175bbeee57",
    CAB_REL: CAB_SHA,
    "combat/global_battle_action_event_archive.bytes": "b48ed685eaaeef269a1bc4d4a27cb2a98be286d0cd4ce980b859edc6b69a8914",
    "xls-format/decoded/BattleAction.ddbl": "eb5ebb6b65ed512c6776644727c1d2f439535c824b6556b89e9f01b4a6236af4",
}
TARGETS = [
    (-4900778118229796970, 5165459557012595082, "DeviceInputConfig", "inputconfig.asset"),
    (8322858256506176295, 1837414810371742443, "ActionBreakQueueConfig", "actionbreakqueueconfig.asset"),
    (901337601927478837, -1798814918392357398, "CrossStateInputCacheConfig", "cross_state_input_cache_config.asset"),
]
inputs: dict[str, dict] = {}
checks: list[dict] = []


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def check(name: str, condition: bool, **details) -> None:
    if not condition:
        raise AssertionError(f"{name}: {details}")
    checks.append({"name": name, "passed": True, **details})


def read(rel: str) -> bytes:
    path = RESEARCH / rel
    data = path.read_bytes()
    if rel in FROZEN:
        assert digest(data) == FROZEN[rel], f"frozen input changed: {rel}"
    inputs[rel] = {"path": path.relative_to(BASE).as_posix(), "bytes": len(data), "sha256": digest(data)}
    return data


def load(rel: str):
    return json.loads(read(rel).decode("utf-8"))


def plain(value):
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [plain(v) for v in value]
    if isinstance(value, (bytes, bytearray)):
        return {"byte_length": len(value), "sha256": digest(bytes(value))}
    return value


def pptrs(value, path=""):
    if isinstance(value, dict):
        if set(value) == {"m_FileID", "m_PathID"}:
            yield path, value
        else:
            for k, v in value.items():
                yield from pptrs(v, f"{path}.{k}" if path else k)
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from pptrs(v, f"{path}[{i}]")


def varint(data: bytes, at: int, end: int):
    start, result = at, 0
    for shift in range(0, 70, 7):
        assert at < end
        byte = data[at]
        at += 1
        result |= (byte & 127) << shift
        if not byte & 128:
            assert result < 1 << 64 and at - start <= 10
            return result, at
    raise AssertionError("unterminated uint64")


def wire(data: bytes, start: int, end: int):
    """Independent bounded wire walk of the single selected event/extension."""
    rows, at = [], start
    while at < end:
        tag_at = at
        tag, at = varint(data, at, end)
        number, wt = tag >> 3, tag & 7
        assert number > 0
        if wt == 0:
            value_at = at
            value, at = varint(data, at, end)
        elif wt == 2:
            length, at = varint(data, at, end)
            value_at, value = at, data[at:at + length]
            at += length
        elif wt in (1, 5):
            size = {1: 8, 5: 4}[wt]
            value_at, value = at, data[at:at + size]
            at += size
        else:
            raise AssertionError(f"unsupported wire type {wt}")
        assert at <= end and len(rows) < 64
        rows.append({"number": number, "wire_type": wt, "tag_offset": tag_at,
                     "value_offset": value_at, "value_end": at, "value": value})
    assert at == end
    return rows


def main():
    report = load("combat-structured/structured-probe.json")
    prior = load("combat-structured/summary.json")
    script_links = load("combat-structured/monobehaviour-script-links.json")
    links = load("state-sets/input-config-links.json")
    state_summary = load("state-sets/summary.json")
    action_summary = load("action-links/summary.json")
    schema = load("schema/summary.json")
    schema_scripts = load("schema/scripts.json")
    events_summary = load("global-events/summary.json")
    events = load("global-events/events.json")
    edges = load("global-events/edges.json")
    referenced = load("global-events/referenced-actions.json")
    records = load("xls-format/BattleAction-records.json")
    row_links = load("xls-format/row-links.json")
    native = load("native-input/summary.json")
    cab = read(CAB_REL)
    source = next(f for f in report["files"] if Path(f["path"]).name == CAB_NAME)
    check("ordinary_cab_fixed_identity", source["sha256"] == CAB_SHA and source["size"] == len(cab))
    index = {o["path_id"]: o for o in source["objects"]}
    check("cab_object_bound", source["object_count"] == 1184 and len(index) <= 1184)
    sys.path.insert(0, str(Path(__file__).with_name("python")))
    import UnityPy  # serialized data parser; no game assembly import
    env = UnityPy.load(cab)
    objects = {o.path_id: o for o in env.objects}
    check("independent_parser_object_count", len(objects) == 1184)
    container_saved = load(f"combat-structured/{CAB_NAME}.1.AssetBundle.json")["tree"]
    container_raw = plain(objects[1].read_typetree(check_read=True))
    check("assetbundle_original_full_tree_reread", container_raw == container_saved)
    bundle_obj = objects[1]
    check("assetbundle_original_location", bundle_obj.byte_start == index[1]["byte_start"] == 488304
          and bundle_obj.byte_size == index[1]["byte_size"] == 90160)
    bundle_geometry = {"path_id": 1, "cab_offset": bundle_obj.byte_start,
                       "cab_offset_hex": hex(bundle_obj.byte_start), "bytes": bundle_obj.byte_size,
                       "raw_sha256": digest(cab[bundle_obj.byte_start:bundle_obj.byte_start + bundle_obj.byte_size])}
    container = container_raw["m_Container"]
    check("assetbundle_container_bound", len(container) == 872)
    config_rows = []
    for object_id, script_id, expected_class, filename in TARGETS:
        saved = load(f"combat-structured/{CAB_NAME}.{object_id}.MonoBehaviour.json")
        obj, script = objects[object_id], objects[script_id]
        tree = plain(obj.read_typetree(check_read=True))
        script_tree = plain(script.read_typetree(check_read=True))
        check(f"{expected_class}_original_tree_reread", tree == saved["tree"])
        check(f"{expected_class}_script_pptr", tree["m_Script"] == {"m_FileID": 0, "m_PathID": script_id})
        check(f"{expected_class}_original_script_identity", script_tree["m_ClassName"] == expected_class
              and script_tree["m_AssemblyName"] == "Assembly-CSharp.dll"
              and script_tree == index[script_id]["script"])
        key = "assets/res/gameplayconfig/" + filename
        entry = [value for name, value in container if name == key]
        check(f"{expected_class}_unique_container_key", len(entry) == 1)
        entry = entry[0]
        check(f"{expected_class}_container_target", entry["asset"] == {"m_FileID": 0, "m_PathID": object_id})
        preloads = container_raw["m_PreloadTable"][entry["preloadIndex"]:entry["preloadIndex"] + entry["preloadSize"]]
        check(f"{expected_class}_preload_two_objects", entry["preloadSize"] == 2
              and {r["m_PathID"] for r in preloads} == {object_id, script_id}
              and all(r["m_FileID"] == 0 for r in preloads))
        geometry = {}
        for label, o in [("object", obj), ("script", script)]:
            original = index[o.path_id]
            check(f"{expected_class}_{label}_original_location", o.byte_start == original["byte_start"]
                  and o.byte_size == original["byte_size"])
            chunk = cab[o.byte_start:o.byte_start + o.byte_size]
            geometry[label] = {"path_id": o.path_id, "cab_offset": o.byte_start,
                               "cab_offset_hex": hex(o.byte_start), "bytes": o.byte_size,
                               "raw_sha256": digest(chunk)}
        config_rows.append({"class": expected_class, "assembly": script_tree["m_AssemblyName"],
                            "namespace": script_tree["m_Namespace"], "source": inputs[CAB_REL],
                            **geometry, "container_key": key, "container_entry": entry,
                            "preload_records": preloads, "tree": tree,
                            "evidence_level": "original_serialized_data_and_PPtr_reread; no_method_body"})
    # Only already exported full trees are checked. Unknown custom bytes in the
    # other 432 MB objects are explicitly outside this negative result.
    reverse_refs, full_count = [], 0
    targets = {r[0] for r in TARGETS}
    for f in report["files"]:
        origin_name = Path(f["path"]).name.lower()
        externals = f.get("assets", [{}])[0].get("externals", [])
        for o in f["objects"]:
            if o["type"] != "MonoBehaviour" or o.get("parse_status") != "full":
                continue
            full_count += 1
            assert full_count <= 869
            tree = load("combat-structured/" + o["tree_file"])["tree"]
            for field, ref in pptrs(tree):
                fid, pid = ref["m_FileID"], ref["m_PathID"]
                resolved = origin_name if fid == 0 else (
                    Path(externals[fid - 1]).name.lower() if 0 < fid <= len(externals) else None)
                if resolved == CAB_NAME.lower() and pid in targets:
                    reverse_refs.append({"source_file": origin_name, "path_id": o["path_id"],
                                         "field": field, "target": ref})
    check("exported_full_MB_reverse_PPtr_coverage", full_count == 869 and reverse_refs == [], full_trees=full_count)
    check("MB_header_and_script_link_count", len(script_links) == 1301 and prior["resolved_script_links"] == 1297)
    class_candidates = {"Gen_DoBattleAction", "Gen_DoBattleActionWithTarget", "BattleActionAssetGroup",
                        "GlobalBattleActionEventConfig", "Gen_BattleAction", "ReaderGlobalBattleActionEventArchive",
                        "Gen_BattleAction_BinaryReader", "GenBindingGlobalBattleActionEventArchive"}
    candidate_rows = []
    for f in report["files"]:
        if Path(f["path"]).name != "globalgamemanagers.assets":
            continue
        for o in f["objects"]:
            s = o.get("script", {})
            if s.get("m_ClassName") in class_candidates:
                instances = [r for r in script_links if r["script_file"] == "globalgamemanagers.assets"
                             and r["script_path_id"] == o["path_id"]]
                candidate_rows.append({"class": s["m_ClassName"], "namespace": s["m_Namespace"],
                                       "assembly": s["m_AssemblyName"], "source": "globalgamemanagers.assets",
                                       "source_sha256": f["sha256"], "path_id": o["path_id"],
                                       "file_offset": o["byte_start"], "bytes": o["byte_size"],
                                       "selected_instance_count": len(instances),
                                       "evidence_level": "prior_MonoScript_identity_only; file_offset_is_not_method_RVA"})
    check("named_consumer_candidates_no_selected_instances", len(candidate_rows) == 9
          and all(r["selected_instance_count"] == 0 for r in candidate_rows))
    check("schema_reader_identity_crosscheck", all(any(c["path_id"] == int(s["path_id"])
          and c["file_offset"] == s["byte_start"] and c["class"] == s["class"] for c in candidate_rows)
          for s in schema_scripts if s["class"] in {"Gen_BattleAction_BinaryReader", "GenBindingGlobalBattleActionEventArchive"}))
    # Independently decode the original selected wire record, then independently
    # read DDBL id/string/logic-slot bytes; never interpret Logic IDs as functions.
    payload = read("combat/global_battle_action_event_archive.bytes")
    ddbl = read("xls-format/decoded/BattleAction.ddbl")
    event = next(r for r in events if r["ordinal"] == 28)
    check("selected_event_geometry", (event["tag_offset"], event["value_offset"], event["bytes"]) == (3602, 3605, 257))
    outer = wire(payload, event["tag_offset"], event["value_offset"] + event["bytes"])
    check("selected_event_outer_tag_and_raw_hash", len(outer) == 1 and outer[0]["number"] == 1
          and outer[0]["wire_type"] == 2 and outer[0]["value_offset"] == 3605
          and digest(outer[0]["value"]) == event["record_sha256"])
    body = wire(payload, 3605, 3862)
    ext = [r for r in body if r["number"] == 100 and r["wire_type"] == 2]
    check("selected_event_exact_extension", len(ext) == 1)
    ext = ext[0]
    ext_fields = wire(payload, ext["value_offset"], ext["value_end"])
    check("selected_event_record_fields", next(r["value"] for r in body if r["number"] == 1) == 128
          and next(r["value"] for r in body if r["number"] == 3) == event["record_field3_raw_unsigned"])
    comment = next(r for r in body if r["number"] == 2)
    check("selected_event_original_comment", comment["value_offset"] == event["comment_value_offset"]
          and comment["value"].decode("utf-8") == event["comment"])
    actions = next(t["records"] for t in records["tables"] if t["name"] == "BattleAction_Action")
    logics = next(t["records"] for t in records["tables"] if t["name"] == "BattleAction_ActionLogic")
    event_edges = [r for r in edges if r["event_ordinal"] == 28]
    expected = [(3605853, 3631171, 1), (3606009, 3631092, 1), (3605940, 3631364, 4)]
    check("event28_exact_three_edges", len(event_edges) == 3)
    chains = []
    for action_id, logic_id, wire_no in expected:
        edge = next(r for r in event_edges if r["unsigned_value"] == action_id)
        w = next(r for r in ext_fields if r["wire_type"] == 0 and r["value"] == action_id)
        check(f"action_{action_id}_wire_original", w["number"] == wire_no
              and all(w[k] == edge[k] for k in ["tag_offset", "value_offset", "value_end"])
              and payload[w["value_offset"]:w["value_end"]].hex() == edge["raw_varint_hex"])
        row = next(r for r in actions if r["id"] == action_id)
        raw = ddbl[row["offset"]:row["offset"] + row["bytes"]]
        independent_id, chars = struct.unpack_from("<II", raw)
        text_end = 8 + chars * 2
        label = raw[8:text_end].decode("utf-16-le")
        independent_logic = struct.unpack_from("<I", raw, text_end)[0]
        reference = next(r for r in referenced if r["id"] == action_id)
        check(f"action_{action_id}_ddbl_original", independent_id == action_id and label == edge["action_label"]
              and independent_logic == logic_id == edge["logic_id_candidate"]
              and raw.hex() == reference["raw_hex"] and digest(raw) == row["sha256"] == edge["action_row_sha256"]
              and row["offset"] == edge["decoded_action_offset"] == reference["decoded_offset"])
        logic = next(r for r in logics if r["id"] == logic_id)
        logic_raw = ddbl[logic["offset"]:logic["offset"] + logic["bytes"]]
        check(f"logic_{logic_id}_is_only_id_not_code", logic["bytes"] == 4
              and struct.unpack("<I", logic_raw)[0] == logic_id and digest(logic_raw) == logic["sha256"]
              and len(logic["fields"]) == 1 and logic["fields"][0]["name"] == "row_id")
        chains.append({"edge": edge, "action": {"id": action_id, "label": label,
                      "decoded_offset": row["offset"], "bytes": row["bytes"], "sha256": row["sha256"],
                      "logic_slot_offset_in_row": text_end, "logic_slot_decoded_offset": row["offset"] + text_end,
                      "logic_id_candidate": independent_logic},
                      "logic_row": {"id": logic_id, "decoded_offset": logic["offset"], "bytes": 4,
                                    "sha256": logic["sha256"], "raw_hex": logic_raw.hex()},
                      "evidence_level": "exact_byte_data_reference; no_dispatch_or_call_proof"})
    action_relation = next(r for r in row_links if r["source_table"] == "BattleAction_Action")
    check("prior_action_logic_full_table_relation_scope", action_relation["matched_rows"] == 13075
          and action_relation["distinct_target_ids"] == 678 and action_relation["target_row_count"] == 701)
    check("prior_schema_negative_scope", schema["scope"]["full_monobehaviours"] == 869
          and schema["scope"]["script_candidates"] == 677 and schema["findings"]["script_candidates_with_instances"] == 0)
    check("prior_global_event_relation_scope", len(events) == 2041 and len(edges) == 6120
          and events_summary["unique_action_ids"] == 3474 and events_summary["native_type_crc_hits"] == [])
    check("prior_flat_action_negative_scope", state_summary["all_action_id_scan"] == {
        "action_ids": 13075, "logic_ids": 701, "fully_consumed_nodes": 80587, "matches": [],
        "max_depth": 12, "max_nodes_per_animator": 250000})
    check("prior_selected_action_negative_scope", len(action_summary["targets"]) == 12
          and action_summary["aggregate"]["files"] == 16
          and action_summary["aggregate"]["raw_pattern_occurrences"] == 0
          and action_summary["aggregate"]["matched_interpretations"] == 0
          and action_summary["aggregate"]["files_with_limits"] == [])
    sdl = next(r for r in native["files"] if r["file"].lower().endswith("/sdl.dll"))
    unity = next(r for r in native["files"] if r["file"] == "UnityPlayer.dll")
    raw_imports = [r for r in unity["imports"] if r["name"] in {"GetRawInputData", "RegisterRawInputDevices"}]
    check("prior_native_input_scope", len(native["selected_files"]) == 22
          and sdl["machine"] == "0x14c" and unity["machine"] == "0x8664"
          and native["sdl_importers_in_allowlist"] == [] and len(raw_imports) == 2)
    # Reopen every evidence input after parsing; this verifies the reported
    # hashes describe the same immutable inputs, including all 869 JSON trees.
    for rel, meta in inputs.items():
        reread = (RESEARCH / rel).read_bytes()
        assert len(reread) == meta["bytes"] and digest(reread) == meta["sha256"], rel
    check("all_input_second_read_unchanged", True, files=len(inputs))
    check("no_consumer_body_claim", True, recovered_consumer_functions=0, recovered_window_units=0)
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {"inputs": sorted(inputs.values(), key=lambda x: x["path"])}
    manifest_path = OUT / "inputs.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    summary = {
        "schema": 1, "passed": True, "probe_sha256": digest(Path(__file__).read_bytes()),
        "scope": "bounded_existing_data_references; ordinary_CAB_readonly; no_game_or_DLL_execution_or_protected_code_analysis",
        "input_manifest": {"path": manifest_path.relative_to(BASE).as_posix(), "sha256": digest(manifest_path.read_bytes()), "count": len(inputs)},
        "assetbundle": {"source": inputs[CAB_REL], **bundle_geometry, "container_entries": len(container)},
        "configs": config_rows, "reverse_reference_audit": {"exported_full_MB_trees": full_count,
            "all_MB_headers": len(script_links), "resolved_script_links": 1297, "unparsed_custom_MB_bodies": 432,
            "target_object_PPtr_matches": reverse_refs, "assetbundle_direct_entries": 3,
            "boundary": "only full exported trees; runtime loads, strings, keys and unparsed custom bodies are not rejected"},
        "event": {**event, "source": inputs["combat/global_battle_action_event_archive.bytes"], "chains": chains},
        "named_consumer_metadata": candidate_rows,
        "prior_search_scope": {"schema": schema["scope"], "schema_findings": schema["findings"],
            "flat_action_scan": state_summary["all_action_id_scan"], "selected_action_scan": action_summary["aggregate"],
            "native": {"selected_files": 22, "sdl_machine": sdl["machine"], "main_unity_machine": unity["machine"],
                       "main_unity_raw_imports": raw_imports, "sdl_importers_in_allowlist": []},
            "all_event_action_edges": 6120, "unique_event_action_ids": 3474, "direct_logic_matches": 0,
            "event_type_crc_candidates": 45984, "event_type_crc_matches": 0,
            "all_action_rows_with_logic_slot_match": 13075, "distinct_logic_ids_used": 678,
            "logic_rows": 701, "scope_provenance": "frozen prior artifacts; this run did not repeat whole scans"},
        "state_links": [{k: r[k] for k in ["class", "path_id", "set_hash_u32", "stored_bitmap_index", "reconstructed_state_count"]}
                        for r in links if r["class"] == "ActionBreakQueueConfig"],
        "checks": checks,
        "conclusion": {"more_direct_gameplay_data_than_new_loader_variants": True,
            "actual_action_config_consumer_function_recovered": False,
            "consumer_priority": ["three exact gameplayconfig resource keys -> typed config cache/field",
                                  "event ordinal28/f100 -> action slots -> missing Logic-ID dispatcher",
                                  "Reader/GenBinding metadata -> schema/read/dispatch mapping, only if readable definitions become available"],
            "unproved": ["resource-key loader and runtime owner", "input-bit enum mapping", "time units and update-clock",
                         "Logic-ID dispatch function", "f100 condition/effect order and combination", "attack/dodge/parry decision windows"]},
    }
    summary_path = OUT / "summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    DOC.write_text(document(summary), encoding="utf-8")
    print(json.dumps({"passed": True, "checks": len(checks), "inputs": len(inputs),
                      "summary_sha256": digest(summary_path.read_bytes()), "probe_sha256": summary["probe_sha256"]}, ensure_ascii=False))


def document(s):
    config_table = "\n".join(f"| `{r['class']}` | `{r['object']['path_id']}` / `{r['object']['cab_offset_hex']}` / {r['object']['bytes']} B | `{r['script']['path_id']}` / `{r['script']['cab_offset_hex']}` | `{r['container_key']}` |" for r in s["configs"])
    event_table = "\n".join(f"| `{r['edge']['wire_path']}` | `{r['action']['id']}` | {r['action']['label']} | `{r['action']['decoded_offset']}` | `{r['action']['logic_id_candidate']}` / `{r['logic_row']['decoded_offset']}` |" for r in s["event"]["chains"])
    candidates = "\n".join(f"| `{r['namespace'] + '.' if r['namespace'] else ''}{r['class']}` | `{r['path_id']}` | `{hex(r['file_offset'])}` | `{r['assembly']}` | {r['selected_instance_count']} |" for r in s["named_consumer_metadata"])
    return f"""# 输入与动作配置消费入口：有界数据引用调查

本批取得了比增加加载器变体更接近玩法的证据：真实资源键→配置对象→脚本类型，以及事件字段→BattleAction行→Logic ID槽。**尚未取得任何实际消费函数、调用边或通用攻击/闪避/振刀窗口。** 本文的“入口”指待核对的精确数据锚点。

只读取既有结构化产物、已提取普通CAB、事件payload及已解码DDBL；不遍历游戏安装目录、不运行游戏/DLL、不分析保护代码。所有旧产物保持不变。

## 1. 优先级最高：三个真实资源键与脚本PPtr

同一CAB：`{CAB_NAME}`，SHA256 `{CAB_SHA}`，3,106,332 B。原CAB独立重读3个完整MonoBehaviour、3个MonoScript和AssetBundle完整类型树。

| 原始脚本类 | 配置对象pathID / CAB文件偏移 / 大小 | 脚本pathID / CAB文件偏移 | 精确AssetBundle容器键 |
|---|---|---|---|
{config_table}

三个脚本的`m_AssemblyName`均为`Assembly-CSharp.dll`，namespace为空。`InputConfig`是对象名，类型是`DeviceInputConfig`；不得将其称为已经恢复的`InputConfigSet`类。偏移均为序列化文件位置，不是方法RVA。

`AssetBundle(pathID=1, CAB offset=0x77370)`的`m_Container`有872项。三项的`asset`均精确指向对应对象；其preloadSize均为2，preload范围恰好是该配置对象与其脚本。它们证明资源装载目录引用，不证明已经调用配置。

具体字段锚点：

- `DeviceInputConfig.Dodge.Name="Guard"`、`PositiveButton="left shift"`；`LightAttack.Name="NormalAttack"`、`PositiveButton="mouse 0"`。这是打包配置，不是本轮玩家运行绑定。
- `ActionBreakQueueConfig.checkStateInfo.setHash=-1179861089`（low32=`3115106207`）已连到44个显式状态和`common_dodge_*`动画名；`NewQuickShockKeyInterval=60.0`、`JumpQuickShockInterval=0.763199985...`、`comboInputInterval=0.20000000298...`为float，时间单位、消费时钟与QuickShock实际动作映射仍未知。
- `CrossStateInputCacheConfig.UseNewConfigEnable=1`，`AllCacheItems[7]`的`TagFrom/TagTo=878108615`、`KeepCacheType=33026`、`KeepCacheMaxTime=0.60000002384...`。State域和Tag域必须分开，不能用同值代替枚举/读取证明。

本批逐个读取既有869个完整MB树，并依据每个来源文件的externals解析真实`m_FileID/m_PathID`对。**没有其他MB直接PPtr指向这三个配置对象**；明确反向引用来自AssetBundle的3个容器项。总MB标准头1301、脚本已解析1297；另432个自定义正文未解析，因此阴性不覆盖它们、运行时按键加载或字符串查找。

下一最小可复验动作：以这3个完整资源键为查询锚点，在已经取得的可读资源加载/缓存定义中确认返回对象的保存字段和类型，再核对首次读取上述字段的位置。若没有可读定义，应记录“消费方缺失”并停止，不继续凭类名扩张加载变体。本批现有完整MB树中没有这样的持有者。

证据等级：原始序列化字段、真实PPtr、精确资源目录引用，**不含方法体或调用证明**。

## 2. 正向玩法数据链：event28 → 三条Action → 三个Logic槽

事件源`combat/global_battle_action_event_archive.bytes`，SHA256 `{s['event']['source']['sha256']}`。ordinal28的外层tag offset=3602、正文offset=3605、257 B，record SHA256 `{s['event']['record_sha256']}`。本批从payload独立解析外层、record和f100扩展的wire边界、字段号、整数与原注释，未借用旧边表作解码器。

| 精确wire路径 | Action ID | 原行标签 | DDBL行偏移（十进制） | 后继Logic槽 / Logic行偏移 |
|---|---|---|---|---|
{event_table}

`f100.f1`的两值分别位于payload 3609、3614，`f100.f4`值位于3619；原`do:`注释分别把前两项放在前段、后一项放在后段。本批独立读DDBL的u32行ID、UTF-16标签、紧随字符串的u32槽，并校验行原字节与指纹。三个Logic行各自**只有4 B行ID**，没有函数名、参数schema或实现代码。不能把Logic ID当代码地址，也不能把前后注释认定为AND、短路、先后调用或条件执行语义。

这条链指向PVP天赋怒气相关附加事件，不是基础振刀判定窗口。它比名称搜索更强，因为有逐字节wire引用、表行与原注释相互核对；仍然只是数据层关联。

下一最小可复验动作：固定`f100`、`field3_low32=2614148375`及3个Logic ID，查可读的`GenBindingGlobalBattleActionEventArchive`字段定义与Logic-ID注册/分发表。必须取得实际成员定义/注册项或读取指令才能把f1/f4改名、连接消费函数；不得再做无目标的全ID扫描。

## 3. 精确的Reader/调用候选身份与缺口

下列都是既有`globalgamemanagers.assets`中的MonoScript元数据，不含方法体；两个同名`Leihuo.ReaderGlobalBattleActionEventArchive`是两个独立对象，尚未证明为什么重复。

| 脚本身份 | pathID | 文件偏移 | 程序集 | 当前7个序列化文件中的关联实例 |
|---|---|---|---|---|
{candidates}

下一最小可复验动作：优先固定`Gen_BattleAction_BinaryReader`（pathID9170）的真实Reader字段顺序，以及`Gen_DoBattleAction`/`Gen_DoBattleActionWithTarget`的可读定义或注册记录。先核对实际内容是否存在；MonoScript里记录`XlsCode.dll`不等于本地已取得该程序集的方法体。如果只剩元数据，这条路径应明确停在元数据边界。

## 已搜索与没有搜索的边界

- 旧输入/状态工作已完成set→state→animation的数据链接。全13,075个Action ID及701个Logic ID在flat状态组80,587个完整wire候选中的直接unsigned匹配为零；本批没有重复该扫描。
- 旧action-links的7个Action ID与5个Logic值在11个战斗归档、5个网络归档中直接varint/LE32/LE64和有界嵌套/packed候选均为零。这不是未引用或不存在的证明。
- 旧global-events全2041事件有6120个扩展整数与3474个Action ID关联，直接Logic匹配为零。73个field3值对45,984种类名CRC候选无命中，故不重复CRC猜测。
- 旧schema范围为549,450资源路径、128个payload/42,772,703 B、869个完整MB树、677个Reader/Binding候选；无descriptor/schema或候选实例。27个code-extension路径只完成分类，未解析其内容；本批不扩展到这些资源。
- 本批新增确认的是3个原CAB脚本PPtr/容器键、869完整树的目标PPtr阴性、event28的3条原字节链及9个具名元数据对象的实例阴性；**没有**新执行路径样例。
- 原生输入报告只确认UnityPlayer的`GetRawInputData`/`RegisterRawInputDevices`导入。SDL为32位PE，22个允许检查的模块没有SDL静态/延迟导入者；可读的SDL轮询链尚未接上64位主游戏。QPC字符串或CRT初始化引用不能补足动作消费函数。

## 复验与结果

运行一次：

```powershell
& 'C:\\Users\\Administrator\\.cache\\codex-runtimes\\codex-primary-runtime\\dependencies\\python\\python.exe' -X utf8 tools/game-research/input_consumer_leads_probe.py
```

结果`passed=true`，{len(s['checks'])}项一致性检查；3配置、3脚本、1原AssetBundle独立复读；869个既有完整MB树PPtr核对；1事件/3Action/3Logic行原字节复核。每个输入都在处理后重新打开校验指纹，无输入变化。这里的passed只证明数据引用调查的一致性，不表示游戏执行验收通过。

- [结构化结果](../../artifacts/game-research/input-consumer-leads/summary.json)
- [完整输入指纹清单](../../artifacts/game-research/input-consumer-leads/inputs.json)
- [有界复验脚本](../../tools/game-research/input_consumer_leads_probe.py)
- 关联旧报告：[动作集合](state-sets.md)、[全局事件](global-events.md)、[字段定义调查](schema-research.md)、[原生输入边界](native-input.md)。

建议将下一阶段目标改为**真实字段读取或ID注册/分发的一条可核验边**。当前已有更直接的玩法数据证据；新增通用加载变体本身不能填补这个缺口。
"""


if __name__ == "__main__":
    main()
