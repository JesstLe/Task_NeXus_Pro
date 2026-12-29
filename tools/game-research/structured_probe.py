"""只读探测普通 Unity 资源结构；不运行游戏、DLL、IL2CPP 或类型树生成器。

依赖仅放在本目录 ignored python/；输出固定到 ignored combat-structured/。
缺失自定义类型树时只保留标准 MonoBehaviour 头，不猜字段或判定时长。
"""
from __future__ import annotations

import argparse
import collections
import datetime
import gc
import hashlib
import json
from pathlib import Path
import re
import sys

BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).with_name("python")))
OUTPUT = BASE / "artifacts/game-research/combat-structured"
SELECTED = ["globalgamemanagers", "globalgamemanagers.assets", "resources.assets",
            "sharedassets0.assets", "level0"]
INTERESTING = {"InputManager", "TimeManager", "PhysicsManager", "MonoScript", "MonoBehaviour", "TextAsset",
               "AnimatorController", "AnimatorOverrideController", "AnimationClip", "GameObject", "AssetBundle"}
PATTERN = re.compile(r"attack|dodge|parry|counter|deflect|charge|hitbox|hurtbox|invulner|"
                     r"input.?cache|input.?buffer|cancel.?window|break.?queue|combo|combat|collision|damage|protocol|network|rpc|"
                     r"振刀|闪避|蓄力|攻击|无敌|判定|弹反", re.I)


def sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def simple(value):
    """只把已解析结构转成 JSON；大字节块只记长度及指纹。"""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (bytes, bytearray)):
        return {"byte_length": len(value), "sha256": hashlib.sha256(value).hexdigest()}
    if isinstance(value, dict):
        return {str(key): simple(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [simple(item) for item in value]
    if hasattr(value, "file_id") and hasattr(value, "path_id"):
        return {"m_FileID": value.file_id, "m_PathID": value.path_id}
    return str(value)


def write_json(name: str, value):
    # TextAsset 的 surrogateescape 字符按 JSON 转义保留；先完整写副本再替换，避免失败截断报告。
    target = OUTPUT / name
    content = json.dumps(simple(value), ensure_ascii=True, indent=2)
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(target)


def field_matches(value, prefix="", hits=None):
    """仅搜索已成功解析的字段路径/短字符串，绝不把二进制字符串当结构。"""
    if hits is None:
        hits = []
    if len(hits) >= 100:
        return hits
    if isinstance(value, dict):
        for key, item in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            if PATTERN.search(str(key)):
                hits.append({"field": path, "value": simple(item) if not isinstance(item, (dict, list)) else "<structured>"})
            field_matches(item, path, hits)
            if len(hits) >= 100:
                break
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            field_matches(item, f"{prefix}[{index}]", hits)
            if len(hits) >= 100:
                break
    elif isinstance(value, str) and len(value) < 1000 and PATTERN.search(value):
        hits.append({"field": prefix, "value": value[:500]})
    return hits


def pointer(value):
    if value is None:
        return None
    if isinstance(value, dict):
        return {"m_FileID": value.get("m_FileID"), "m_PathID": value.get("m_PathID")}
    return {"m_FileID": getattr(value, "file_id", None), "m_PathID": getattr(value, "path_id", None)}


def probe_file(path: Path, unitypy):
    record = {"path": str(path), "size": path.stat().st_size, "sha256": sha256(path),
              "objects": [], "errors": [], "changed": False}
    before_stat = path.stat()
    # 由原文件只读加载，不调用 save/patch 或任何反序列化的游戏方法。
    try:
        env = unitypy.load(str(path))
    except Exception as error:
        record["errors"].append({"stage": "load", "error": f"{type(error).__name__}: {error}"})
        return record
    objects = list(env.objects)
    record["object_count"] = len(objects)
    record["type_counts"] = dict(collections.Counter(obj.type.name for obj in objects))
    record["assets"] = []
    for assets in env.files.values():
        record["assets"].append({"name": getattr(assets, "name", None),
                                 "unity_version": getattr(assets, "unity_version", None),
                                 "format_version": getattr(getattr(assets, "header", None), "version", None),
                                 "enable_type_tree": getattr(assets, "_enable_type_tree", None),
                                 "externals": [getattr(ref, "path", None) for ref in getattr(assets, "externals", [])]})
    native_types = set()
    for obj in objects:
        kind = obj.type.name
        node = getattr(getattr(obj, "serialized_type", None), "node", None)
        base = {"path_id": obj.path_id, "type": kind, "class_id": obj.class_id,
                "byte_size": obj.byte_size, "byte_start": obj.byte_start,
                "embedded_type_tree": node is not None}
        if kind not in INTERESTING:
            continue
        tree = None
        try:
            if kind == "MonoBehaviour" and node is None:
                # 标准头只用于脚本关联，后面自定义字节没有类型树时不解释。
                head = obj.parse_monobehaviour_head()
                base.update({"parse_status": "standard_header_only",
                             "m_Name": getattr(head, "m_Name", None),
                             "m_Script": pointer(getattr(head, "m_Script", None)),
                             "m_GameObject": pointer(getattr(head, "m_GameObject", None)),
                             "limitation": "没有内嵌自定义类型树；未解析游戏字段或方法"})
            else:
                # check_read=True 保证没有把标准头误标成完整对象解析。
                tree = obj.read_typetree(check_read=True)
                base.update({"parse_status": "full", "m_Name": tree.get("m_Name"),
                             "fields": list(tree)})
                if kind == "MonoScript":
                    base["script"] = {key: simple(value) for key, value in tree.items()
                                      if key in {"m_Name", "m_ClassName", "m_Namespace", "m_AssemblyName", "m_ExecutionOrder", "m_PropertiesHash"}}
                if kind == "MonoBehaviour":
                    base["m_Script"] = pointer(tree.get("m_Script"))
                if kind == "TextAsset":
                    # UnityPy 用 surrogateescape 包装二进制 TextAsset；还原字节，不把它宣称为源码。
                    payload = tree.get("m_Script", b"")
                    if isinstance(payload, str):
                        payload = payload.encode("utf-8", "surrogateescape")
                    if isinstance(payload, (bytes, bytearray)):
                        filename = f"{path.name}.{obj.path_id}.TextAsset.bin"
                        (OUTPUT / filename).write_bytes(payload)
                        base["payload"] = {"file": filename, "length": len(payload),
                                           "sha256": hashlib.sha256(payload).hexdigest(),
                                           "prefix_hex": payload[:32].hex(), "semantic_schema": "unknown"}
                hits = field_matches(tree)
                if hits:
                    base["combat_field_matches"] = hits
                if kind in {"InputManager", "TimeManager", "PhysicsManager", "AssetBundle"} or hits or (kind == "MonoBehaviour" and node is not None):
                    filename = f"{path.name}.{obj.path_id}.{kind}.json"
                    write_json(filename, {"source": str(path), "path_id": obj.path_id,
                                          "embedded_type_tree": node is not None,
                                          "tree": tree})
                    base["tree_file"] = filename
                if kind not in native_types or (kind == "MonoBehaviour" and node is not None):
                    try:
                        structure = obj.dump_typetree_structure()
                        filename = f"{path.name}.{obj.path_id}.{kind}.typetree.txt"
                        (OUTPUT / filename).write_text(structure, encoding="utf-8")
                        base["type_tree_file"] = filename
                    except Exception as error:
                        base["type_tree_dump_error"] = str(error)
                    native_types.add(kind)
        except Exception as error:
            base["parse_status"] = "failed"
            base["error"] = f"{type(error).__name__}: {error}"
        record["objects"].append(base)
    after_stat = path.stat()
    record["source_unchanged"] = (before_stat.st_size == after_stat.st_size and
                                  before_stat.st_mtime_ns == after_stat.st_mtime_ns and
                                  record["sha256"] == sha256(path))
    del objects, env
    gc.collect()
    return record


def summarize(report):
    """只关联已经解析的 PPtr，不从类型名称推导方法或判定语义。"""
    files = {Path(item["path"]).name.lower(): item for item in report["files"]}
    scripts = {(filename, item["path_id"]): item for filename, source in files.items()
               for item in source.get("objects", []) if item["type"] == "MonoScript"}
    links = []
    for filename, source in files.items():
        externals = source.get("assets", [{}])[0].get("externals", [])
        for item in source.get("objects", []):
            if item["type"] != "MonoBehaviour":
                continue
            ref = item.get("m_Script") or {}
            file_id, path_id = ref.get("m_FileID"), ref.get("m_PathID")
            script_file = filename if file_id == 0 else (
                Path(externals[file_id - 1]).name.lower() if isinstance(file_id, int) and 0 < file_id <= len(externals) else None)
            script = scripts.get((script_file, path_id))
            links.append({"source_file": filename, "path_id": item["path_id"], "m_Name": item.get("m_Name"),
                          "script_file": script_file, "script_path_id": path_id,
                          "script": script.get("script") if script else None,
                          "parse_status": item["parse_status"], "byte_size": item["byte_size"]})
    write_json("monobehaviour-script-links.json", links)
    selected_names = {"BlockParryAgent", "BlockParryAgentManager", "ChargeActionTransParam",
                      "Gen_ComboConfig_BinaryReader", "Gen_BlockParryAgentPropDefine"}
    selected_scripts = []
    for (filename, path_id), item in scripts.items():
        if item["script"].get("m_ClassName") in selected_names:
            selected_scripts.append({"source_file": filename, "path_id": path_id, "byte_start": item["byte_start"],
                                     "script": item["script"], "tree_file": item.get("tree_file"),
                                     "referencing_instances_in_selected_files": [
                                         {"source_file": link["source_file"], "path_id": link["path_id"]}
                                         for link in links if link["script_file"] == filename and link["script_path_id"] == path_id]})
    input_path = OUTPUT / "globalgamemanagers.2.InputManager.json"
    input_axes = json.loads(input_path.read_text(encoding="utf-8"))["tree"]["m_Axes"] if input_path.exists() else []
    bindings = [{"array_index": index, **axis} for index, axis in enumerate(input_axes)
                if axis["m_Name"] in {"NormalAttack", "HeavyAttack", "Guard", "Jump", "Dodge", "Sprint", "Crouch", "OffHandAttack"}]
    summary = {"parser": report["parser"], "parser_version": report["parser_version"],
               "files": [{"name": Path(item["path"]).name, "sha256": item["sha256"],
                          "object_count": item.get("object_count"), "assets": item.get("assets"),
                          "type_counts": item.get("type_counts"),
                          "parse_status_counts": dict(collections.Counter(o["parse_status"] for o in item.get("objects", []))),
                          "source_unchanged": item.get("source_unchanged")} for item in report["files"]],
               "input_axis_count": len(input_axes), "input_bindings": bindings,
               "selected_scripts": selected_scripts,
               "monobehaviour_total": len(links), "resolved_script_links": sum(link["script"] is not None for link in links),
               "text_assets": [{"source_file": name, "path_id": obj["path_id"], "name": obj.get("m_Name"),
                                "byte_size": obj["byte_size"], "parse_status": obj["parse_status"], "payload": obj.get("payload")}
                               for name, source in files.items() for obj in source.get("objects", []) if obj["type"] == "TextAsset"],
               "limitations": [
                               "类型树覆盖按文件区分；未生成 IL2CPP 类型树。" + "；".join(
                                   f"{Path(source['path']).name}: embedded_type_tree="
                                   f"{','.join(str(asset.get('enable_type_tree')) for asset in source.get('assets', [])) or 'unknown'}, "
                                   f"MonoBehaviour 状态={dict(collections.Counter(obj['parse_status'] for obj in source.get('objects', []) if obj['type'] == 'MonoBehaviour'))}"
                                   for source in report["files"]),
                               "MonoScript 是类/程序集引用元数据，不包含方法体或自定义字段定义。",
                               "输入轴是打包静态映射；不能证明本轮运行绑定、按键组合逻辑或动作判定窗口。",
                               "未取得攻击前摇/有效帧/后摇、闪避无敌帧或振刀判定窗口。"]}
    write_json("summary.json", summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path(r"D:\Games\yjwj\Naraka\program\NarakaBladepoint_Data"))
    parser.add_argument("--summarize-only", action="store_true", help="只从已经导出的结构生成关联摘要")
    parser.add_argument("--input", type=Path, action="append", help="显式读取已解出的普通 CAB；可重复")
    parser.add_argument("--extend", action="store_true", help="保留原报告并增加显式 CAB，不重读原始根级文件")
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    if args.summarize_only:
        summarize(json.loads((OUTPUT / "structured-probe.json").read_text(encoding="utf-8")))
        return
    import UnityPy
    from importlib.metadata import version
    report = {"generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "parser": "UnityPy", "parser_version": version("UnityPy"),
              "source_docs": "https://github.com/K0lb3/UnityPy/blob/master/README.md#monobehaviour",
              "scope": "普通 Unity 序列化资源；不加载游戏 DLL、不生成 IL2CPP 类型树、不解保护包", "files": []}
    if args.extend:
        report["files"] = json.loads((OUTPUT / "structured-probe.json").read_text(encoding="utf-8"))["files"]
    paths = args.input or [args.data_dir / filename for filename in SELECTED]
    for path in paths:
        path = path.resolve()
        record = probe_file(path, UnityPy)
        report["files"] = [item for item in report["files"] if item["path"] != str(path)]
        report["files"].append(record)
        write_json("structured-probe.json", report)
        print(json.dumps({"file": path.name, "object_count": record.get("object_count"),
                          "type_counts": record.get("type_counts"), "errors": record.get("errors"),
                          "source_unchanged": record.get("source_unchanged")}, ensure_ascii=False), flush=True)
    summarize(report)


if __name__ == "__main__":
    main()
