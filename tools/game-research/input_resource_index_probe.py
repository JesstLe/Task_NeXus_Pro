"""Bounded AppRes record -> existing bundle/CAB/object identity recheck.

This deliberately records a repeated data association, not a new loading caller.
It reads one exact AppRes record, one explicitly selected original bundle and one
already extracted ordinary CAB; it does not decode protected metadata or code.
"""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import re
import struct
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/game-research"
OUT = ART / "input-resource-index"
DOC = ROOT / "docs/performance/input-resource-index.md"
GAME = Path(r"D:\Games\yjwj\Naraka\program")
BUNDLE = "a/8/a89c86ec6df2a5d1"
CAB = "CAB-51bb9f485c2ef7121c1548b6fc4e670b"
KEYS = {
    "assets/res/gameplayconfig/actionbreakqueueconfig.asset": (0, 8322858256506176295, "ActionBreakQueueConfig"),
    "assets/res/gameplayconfig/inputconfig.asset": (18, -4900778118229796970, "DeviceInputConfig"),
    "assets/res/gameplayconfig/cross_state_input_cache_config.asset": (64, 901337601927478837, "CrossStateInputCacheConfig"),
}
FROZEN = {
    "combat/index-audit.json": "f6a5acd1a43024737d3d895e03c1e0e73312e32bb4cef32f798f26c1b9ac4eca",
    "combat/appres-index.dat": "c514892ddfd4324febcfed11e86f87d8844295ffbc7e7e6efc1264f6c7273dd2",
    "combat/asset-paths.json": "9a9d0880d2024fe819ab92d0ac7ff259d6d258cb1ddf3882e35cf1feb87d321d",
    "combat/focused-paths.json": "2a138069f30edfcd629405cd5f9dc773e26d4e9d1383d87c6c350f87b111394d",
    "combat/inventory.json": "3d8a577a152230549229a31342724e71430696aca076d0b9abe6cfd81e963f41",
    "combat/a89c86ec6df2a5d1/block-audit.json": "f25762bb6d3bbe6803828f3dcb2708c3e7d45382ffe9ef3f1883c26a380747ff",
    "input-consumer-leads/summary.json": "2218ddb896948b4733723eeb0201bc5d3f4892ed866671ba5bf9bbe0c5837342",
    "core-static/summary.json": "e1bf68916ac8a6537f03a390dfd21ceed0a015e4400137590c50a5a7bf7e9807",
    "combat/a89c86ec6df2a5d1/" + CAB: "f6e06ef65ff07cf78b1e87c14a6661edfa18227047bb4a6f12fdfbcc66c0a17d",
    "combat-structured/" + CAB + ".1.AssetBundle.json": "f3c17a6b1341094b2c6b03edca97b954de79c956403e9765426e1d690ae7c46d",
}
inputs, checks = {}, []


def sha(data):
    return hashlib.sha256(data).hexdigest()


def path_text(path):
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)


def read_bytes(path, expected=None):
    data = path.read_bytes()
    assert expected is None or sha(data) == expected, path
    inputs[str(path)] = {"path": path_text(path), "bytes": len(data), "sha256": sha(data)}
    return data


def read(rel):
    return json.loads(read_bytes(ART / rel, FROZEN[rel]).decode("utf-8"))


def check(name, condition, **details):
    assert condition, (name, details)
    checks.append({"name": name, "passed": True, **details})


def encode_length(value):
    out = bytearray()
    while value >= 128:
        out.append((value & 127) | 128)
        value >>= 7
    out.append(value)
    return bytes(out)


def index_string(data, at, end):
    begin, length = at, 0
    for shift in range(0, 35, 7):
        assert at < end
        byte = data[at]
        at += 1
        length |= (byte & 127) << shift
        if byte < 128:
            break
    else:
        raise ValueError("bounded 7bit length exceeded")
    assert length <= 4096 and at + length <= end
    assert data[begin:at] == encode_length(length)
    value = data[at:at + length].decode("utf-8", "strict")
    return {"prefix_offset": hex(begin), "value_offset": hex(at), "bytes": length,
            "prefix_hex": data[begin:at].hex(), "value": value}, at + length


def exact_path_observation(relative):
    path = GAME / relative
    return {"path": str(path), "exists": path.exists(), "is_file": path.is_file(),
            "bytes": path.stat().st_size if path.is_file() else None,
            "method": "exact_path_stat_only; content_not_read"}


def main():
    index_audit = read("combat/index-audit.json")
    block_audit = read("combat/a89c86ec6df2a5d1/block-audit.json")
    paths = read("combat/asset-paths.json")
    focused = read("combat/focused-paths.json")
    inventory = read("combat/inventory.json")
    leads = read("input-consumer-leads/summary.json")
    core = read("core-static/summary.json")
    saved_bundle = read("combat-structured/" + CAB + ".1.AssetBundle.json")["tree"]
    data = read_bytes(ART / "combat/appres-index.dat", FROZEN["combat/appres-index.dat"])
    zip_path = Path(index_audit["source"])
    original_zip = read_bytes(zip_path, index_audit["sha256"])
    with zipfile.ZipFile(io.BytesIO(original_zip)) as archive:
        members = archive.infolist()
        check("original_AppRes_one_data_member", len(members) == 1 and members[0].filename == "data"
              and members[0].file_size == 53157531 and members[0].compress_type == 8)
        unpacked = archive.read("data")  # Python's ZIP CRC check is active.
        check("original_AppRes_data_equals_saved_index", unpacked == data and members[0].CRC == 0x71AA0BDF)
    start, end = 0x1B99CD5, 0x1B9DB24
    first, at = index_string(data, start, end)
    second, at = index_string(data, at, end)
    size_offset, declared = at, struct.unpack_from("<I", data, at)[0]
    at += 4
    bundle, at = index_string(data, at, end)
    trailer_offset = at
    sentinel, flags, count = struct.unpack_from("<iiH", data, at)
    at += 10
    header_end = at
    check("bounded_record_header_syntax", first["bytes"] == second["bytes"] == 32
          and re.fullmatch(r"[0-9a-f]{32}", first["value"]) is not None
          and re.fullmatch(r"[0-9a-f]{32}", second["value"]) is not None
          and bundle["value"] == BUNDLE and bundle["bytes"] == 20
          and (declared, sentinel, flags, count) == (1421312, -1, 2, 232))
    assets = []
    for ordinal in range(count):
        item, at = index_string(data, at, end)
        check(f"record_asset_{ordinal}_valid_path", item["value"].startswith("assets/"))
        assets.append({"ordinal": ordinal, **item})
    check("complete_232_path_record_consumption", at == end)
    old = block_audit["index_record"]
    check("old_complete_record_is_same_mapping", old["bundle"] == BUNDLE
          and old["index_data_bundle_offset"] == bundle["value_offset"] and old["asset_count"] == count
          and old["index_record_end"] == hex(end)
          and old["index_hash_first_unknown_semantics"] == first["value"]
          and old["index_hash_second_md5"] == second["value"]
          and [{"path": r["value"], "index_data_offset": r["value_offset"]} for r in assets] == old["assets"])
    original_bundle_path = Path(block_audit["source"])
    original_bundle = read_bytes(original_bundle_path, block_audit["source_sha256"])
    source_md5 = hashlib.md5(original_bundle).hexdigest()
    check("same_version_original_bundle_second_hash_MD5", declared == len(original_bundle)
          == block_audit["source_bytes"] and source_md5 == second["value"])
    raw_cab = read_bytes(ART / "combat/a89c86ec6df2a5d1" / CAB,
                         FROZEN["combat/a89c86ec6df2a5d1/" + CAB])
    node = next(r for r in block_audit["nodes"] if r["name"] == CAB)
    check("inherited_decompression_node_identity", node["offset"] == 0
          and node["bytes"] == len(raw_cab) == 3106332 and node["sha256"] == sha(raw_cab))
    sys.path.insert(0, str(Path(__file__).with_name("python")))
    import UnityPy
    objects = {o.path_id: o for o in UnityPy.load(raw_cab).objects}
    current_bundle = objects[1].read_typetree(check_read=True)
    # JSON normalization keeps Unity list-pairs and saved tuple-pairs comparable.
    check("original_CAB_AssetBundle_full_tree_reread", json.loads(json.dumps(current_bundle)) == saved_bundle)
    check("original_CAB_bundle_identity", current_bundle["m_Name"] == BUNDLE)
    targets = []
    for key, (ordinal, object_id, class_name) in KEYS.items():
        matches = [r for r in assets if r["value"] == key]
        check(f"{class_name}_unique_record_key", len(matches) == 1 and matches[0]["ordinal"] == ordinal)
        item = matches[0]
        old_path = [r for r in paths if r["path"] == key]
        old_focus = [r for r in focused if r["path"] == key]
        check(f"{class_name}_saved_indexes_match_original", len(old_path) == len(old_focus) == 1
              and old_path[0]["offset"] == item["value_offset"] and old_path[0]["prefix_offset"] == item["prefix_offset"]
              and old_focus[0]["candidate_bundle"] == BUNDLE and old_focus[0]["bundle_marker_offset"] == bundle["value_offset"])
        entries = [entry for name, entry in current_bundle["m_Container"] if name == key]
        check(f"{class_name}_original_container_target", len(entries) == 1
              and entries[0]["asset"] == {"m_FileID": 0, "m_PathID": object_id})
        config = next(r for r in leads["configs"] if r["class"] == class_name)
        original_tree = objects[object_id].read_typetree(check_read=True)
        check(f"{class_name}_original_object_and_prior_identity", original_tree == config["tree"]
              and entries[0] == config["container_entry"])
        targets.append({"class": class_name, "index_record_path": item, "container_entry": entries[0],
                        "object": config["object"], "script": config["script"], "script_pptr": original_tree["m_Script"],
                        "relation_repeated_from": "combat-resource-index / previous block-audit / input-consumer-config",
                        "new_native_loading_or_registration_edge": False})
    check("fixed_existing_path_index_bounds", len(paths) == 549450 and len(inventory) == 52736)
    material_terms = ["XlsCode.dll", "Assembly-CSharp.dll", "Gen_BattleAction_BinaryReader",
                      "Gen_BattleAction", "Gen_DoBattleAction", "ReaderGlobalBattleActionEventArchive"]
    material_search = []
    for term in material_terms:
        asset_hits = [r for r in paths if term.casefold() in r["path"].casefold()]
        file_hits = [r for r in inventory if term.casefold() in r["path"].casefold()]
        material_search.append({"term": term, "method": "casefold_literal_substring_in_existing_path_indexes_only",
                                "asset_path_hits": asset_hits, "inventory_path_hits": file_hits})
    check("no_named_material_in_saved_path_indexes", all(not r["asset_path_hits"]
          and not r["inventory_path_hits"] for r in material_search))
    exact_paths = ["XlsCode.dll", "Assembly-CSharp.dll", "NarakaBladepoint_Data/Managed",
                   "NarakaBladepoint_Data/Managed/XlsCode.dll", "NarakaBladepoint_Data/Managed/Assembly-CSharp.dll",
                   "NarakaBladepoint_Data/ScriptingAssemblies.json", "NarakaBladepoint_Data/scriptingassemblies.json",
                   "NarakaBladepoint_Data/il2cpp_data/Metadata/global-metadata.dat",
                   "NarakaBladepoint_Data/il2cpp_data_super/Metadata/global-metadata.dat"]
    observations = [exact_path_observation(p) for p in exact_paths]
    check("seven_exact_assembly_or_manifest_paths_absent", all(not r["exists"] for r in observations[:7]))
    check("two_known_metadata_paths_still_present_size_only", [r["bytes"] for r in observations[7:]] == [92476000, 80908000])
    check("no_path_observation_changed_during_probe", observations == [exact_path_observation(p) for p in exact_paths])
    for source, meta in inputs.items():
        assert sha(Path(source).read_bytes()) == meta["sha256"], source
    check("all_input_hashes_reopened_unchanged", True, files=len(inputs))
    record = {"start": hex(start), "end": hex(end), "bytes": end - start,
              "header_end": hex(header_end), "header_raw_hex": data[start:header_end].hex(),
              "full_record_sha256": sha(data[start:end]),
              "first_ascii_hex32_field": {**first, "semantics": "unknown; no_hash_algorithm_claim"},
              "second_ascii_hex32_field": {**second, "same_version_source_bundle_MD5_verified": True},
              "declared_source_size": {"offset": hex(size_offset), "bytes": 4, "encoding": "uint32_little_endian", "value": declared},
              "bundle_path": bundle, "trailer": {"offset": hex(trailer_offset), "raw_hex": data[trailer_offset:header_end].hex(),
              "sentinel_i32": sentinel, "flags_i32": flags, "path_count_u16": count}, "assets": assets,
              "offset_domain": "uncompressed_AppRes_data; neither ZIP_file_offset_nor_CAB_offset"}
    OUT.mkdir(parents=True, exist_ok=True)
    manifest_path = OUT / "inputs.json"
    manifest_path.write_text(json.dumps({"schema": 1, "inputs": sorted(inputs.values(), key=lambda r: r["path"])},
                                       ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    summary = {"schema": 1, "passed": True, "probe_sha256": sha(Path(__file__).read_bytes()),
               "input_manifest": {"path": path_text(manifest_path), "sha256": sha(manifest_path.read_bytes()), "count": len(inputs)},
               "relation_repeated": True, "new_consumer_edges": 0, "new_readable_registration_materials": 0,
               "record": record, "targets": targets,
               "original_bundle": {"path": str(original_bundle_path), "bytes": len(original_bundle), "sha256": sha(original_bundle), "MD5": source_md5},
               "decompression_link": {"status": "inherited_prior_complete_block_audit; not_redecoded_by_this_probe", "node": node,
                                       "original_bundle_and_extracted_CAB_hashes_currently_rechecked": True},
               "registration_material_path_searches": material_search, "exact_path_observations": observations,
               "prior_metadata_boundary": {"source": "artifacts/game-research/core-static/summary.json", "files": core["metadata_files"],
                    "scope": "prior_nonstandard_metadata_report_only; current_metadata_content_not_rehashed_or_reparsed"},
               "checks": checks,
               "limits": ["Repeats an already established index/bundle/object relation; no new loading caller or registration edge.",
                          "The first32-character hexadecimal field and opaque bundle ID algorithm remain unknown.",
                          "A matching source MD5 is a content identity check, not a recovered runtime hashing call.",
                          "Saved52736-file inventory excludes Plugins/DownloadCache/il2cpp_data/super; no recursive installation scan was performed.",
                          "Seven exact missing paths do not prove absence of all packaged/encoded/runtime registration material.",
                          "No native36-pattern repeat, metadata decoding, protected code analysis, skin research or game/DLL/process execution."]}
    summary_path = OUT / "summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    DOC.write_text(document(summary), encoding="utf-8")
    print(json.dumps({"passed": True, "checks": len(checks), "inputs": len(inputs), "relation_repeated": True,
                      "new_consumer_edges": 0, "summary_sha256": sha(summary_path.read_bytes()), "probe_sha256": summary["probe_sha256"]}))


def document(s):
    rows = "\n".join(f"| `{r['class']}` | {r['index_record_path']['ordinal']} | `{r['index_record_path']['prefix_offset']}` / `{r['index_record_path']['value_offset']}` | {r['index_record_path']['bytes']} / `{r['index_record_path']['prefix_hex']}` | `{r['object']['path_id']}` |" for r in s["targets"])
    observations = "\n".join(f"| `{Path(r['path']).relative_to(GAME).as_posix()}` | {'存在' if r['exists'] else '不存在'} | {r['bytes'] if r['bytes'] is not None else '—'} |" for r in s["exact_path_observations"])
    return f"""# 输入资源索引复核与注册材料缺口

本批只复核一条已知AppRes记录和三个精确键。**这是既有索引→bundle→对象映射的重复验证，新增消费函数/原生加载边/注册边均为0。** 没有把新偏移记录当成新的执行链进展。

## 原始索引字段

原`AppRes.info`为单`data`条目的ZIP，5,804,915 B，SHA256 `4dcfa82586c2d0348d3e8fc82d7533f84bdca33344ade6113bdec575195d1471`。本批重新解ZIP并校验CRC，得到53,157,531 B，与已保存`appres-index.dat`逐字节相等；SHA256 `c514892ddfd4324febcfed11e86f87d8844295ffbc7e7e6efc1264f6c7273dd2`。

以下偏移全部属于解压后的data，不能用作ZIP磁盘偏移或CAB对象偏移。

| 字段位置 | 原始语法与值 | 当前含义 |
|---|---|---|
| `0x1b99cd5` | 7bit长度`20`，随后32B ASCII `bca1e8f0a76222465518d3d8480d7280` | 未知；不猜哈希算法 |
| `0x1b99cf6` | 7bit长度`20`，随后32B ASCII `c37f368a463553bfefc43b7c733ab4b9` | 与同版本原bundle的完整MD5相等 |
| `0x1b99d17` | 4B LE u32 = 1,421,312 | 与原bundle长度相等 |
| `0x1b99d1b` | 7bit长度`14`，随后20B `a/8/a89c86ec6df2a5d1` | 实际包相对路径；ID生成算法未知 |
| `0x1b99d30` | LE i32 -1、i32 2、u16 232 | 保存原数值，不替第二项发明业务枚举 |
| `0x1b99d3a..0x1b9db24` | 232个7bit长度+UTF-8路径 | 完整消费到该记录末尾，无截断 |

原bundle SHA256 `fdf9415cc5acbfe62057ec4c4df5646633a8d47e47c293443117d2b6943281bc`。MD5只是同版本原数据的身份检验；没有恢复游戏计算或使用该字段的函数。

## 三键到对象的精确关联

| 原脚本类 | 此记录内ordinal | 长度前缀偏移 / 路径偏移 | UTF-8长度 / 原前缀hex | CAB对象pathID |
|---|---|---|---|---|
{rows}

原CAB `{CAB}` 长3,106,332 B，SHA256 `f6e06ef65ff07cf78b1e87c14a6661edfa18227047bb4a6f12fdfbcc66c0a17d`。本批独立复读其AssetBundle完整类型树，三个`m_Container.asset`精确PPtr及三个对象完整树与上批冻结结果相等。

**原压缩bundle→CAB解压关系沿用先前完整71块审计，本批没有再次解码全部压缩块。** 本批重新核对原bundle/CAB指纹、完整232路径记录、三个旧asset-paths/focused-paths记录和原CAB键/对象。这条映射在旧`combat-resource-index`与`block-audit.json`中已存在；没有发现额外注册结构。

## 转查XlsCode/GenReader材料

现有549,450个资源路径和52,736文件清单中，对`XlsCode.dll`、`Assembly-CSharp.dll`、`Gen_BattleAction_BinaryReader`、`Gen_BattleAction`、`Gen_DoBattleAction`、`ReaderGlobalBattleActionEventArchive`作明确的大小写折叠字面子串查询，均0条。查询只针对路径文本，不是文件内容或方法定义。旧文件清单排除了Plugins、DownloadCache、il2cpp_data和super，不能推广为全安装缺失。

只对下列9个明确位置查询存在性，没有递归扫描：

| 精确位置（相对program） | 本次状态 | 文件字节数 |
|---|---|---|
{observations}

后两份metadata仅核对存在与大小，本批没有读取其内容、重算其SHA或重试解码。原`core-static`与REA报告的非标准头部/未恢复注册结果只作为旧边界引用，不当作本批新恢复事实。七个缺失路径不排除包内、其他模块、不同命名或运行时生成的注册内容。

现有`Gen_BattleAction_BinaryReader`/`Gen_DoBattleAction`等材料仍停留在上批公开的MonoScript元数据。资源目录、MD5与类名不足以得到实际字段读取、Logic-ID注册/分发代码；此分支当前没有更直接的新玩法执行证据。

## 复验

```powershell
& 'C:\\Users\\Administrator\\.cache\\codex-runtimes\\codex-primary-runtime\\dependencies\\python\\python.exe' -X utf8 tools/game-research/input_resource_index_probe.py
```

`passed=true`，{len(s['checks'])}项检查；所有{len(inputs)}个输入在完成后重新读取SHA无变化。该passed只对应有界数据/来源一致性。没有重复三PE的36组合字符串查询，没有研究皮肤、运行游戏/DLL、访问进程或新增保护代码分析。

- [完整结构化记录及232路径](../../artifacts/game-research/input-resource-index/summary.json)
- [输入指纹闭包](../../artifacts/game-research/input-resource-index/inputs.json)
- [完整有界项目代码](../../tools/game-research/input_resource_index_probe.py)
- 既有证据：[三配置与消费入口边界](input-consumer-leads.md)、[早期资源映射](combat-research.md)、[原Reader缺口](schema-research.md)。
"""


if __name__ == "__main__":
    main()
