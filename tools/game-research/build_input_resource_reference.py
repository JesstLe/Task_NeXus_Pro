"""Publish the frozen repeated input-resource mapping without claiming new code."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
OUT = ROOT / "artifacts/game-research/input-resource-index"
OUTPUT = ROOT / "docs/performance/reference/entries-input-resource-index.json"


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def local(path):
    path = Path(str(path).replace("\\", "/"))
    return path if path.is_absolute() else ROOT / path


def block(value, label):
    content = json.dumps(value, ensure_ascii=False, indent=2)
    assert len(content.encode("utf-8")) <= 200000
    return {"language": "json", "sourceKind": "raw_excerpt", "label": label, "content": content}


def rows_blocks(rows, label):
    # This frozen manifest has exactly12 small records; keep all of them.
    return [block(rows, label)]


def source_blocks(path, label):
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    result, pending, first, size = [], [], 1, 0
    for number, line in enumerate(lines, 1):
        line_bytes = len(line.encode("utf-8"))
        assert line_bytes <= 180000
        if pending and size + line_bytes > 180000:
            result.append({"language": "python", "sourceKind": "project_source",
                           "label": f"{label}，原行{first}..{number - 1}", "content": "".join(pending)})
            pending, first, size = [], number, 0
        pending.append(line)
        size += line_bytes
    if pending:
        result.append({"language": "python", "sourceKind": "project_source",
                       "label": f"{label}，原行{first}..{len(lines)}", "content": "".join(pending)})
    assert "".join(c["content"] for c in result) == path.read_text(encoding="utf-8")
    return result


def evidence(path, detail):
    return {"path": path.relative_to(ROOT).as_posix(), "sha256": sha(path), "detail": detail}


def relations(*pairs):
    return [{"label": label, "target": target} for label, target in pairs]


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe-sha256", required=True)
    parser.add_argument("--summary-sha256", required=True)
    args = parser.parse_args()
    probe, summary_path = TOOLS / "input_resource_index_probe.py", OUT / "summary.json"
    assert len(args.probe_sha256) == len(args.summary_sha256) == 64
    assert sha(probe) == args.probe_sha256 and sha(summary_path) == args.summary_sha256
    summary = read(summary_path)
    assert summary["passed"] is True and summary["probe_sha256"] == args.probe_sha256
    assert summary["relation_repeated"] is True and summary["new_consumer_edges"] == 0
    assert summary["new_readable_registration_materials"] == 0
    assert len(summary["targets"]) == 3 and len(summary["record"]["assets"]) == 232
    assert all(c["passed"] is True for c in summary["checks"])
    manifest_ref = summary["input_manifest"]
    manifest_path = local(manifest_ref["path"])
    assert sha(manifest_path) == manifest_ref["sha256"]
    manifest = read(manifest_path)
    assert len(manifest["inputs"]) == manifest_ref["count"] == 12
    seen = set()
    for row in manifest["inputs"]:
        path = local(row["path"])
        identity = str(path.resolve()).lower()
        assert identity not in seen
        seen.add(identity)
        assert path.stat().st_size == row["bytes"] and sha(path) == row["sha256"], row["path"]
    raw_index = ROOT / "artifacts/game-research/combat/appres-index.dat"
    assert str(raw_index.resolve()).lower() in seen
    with raw_index.open("rb") as stream:
        stream.seek(int(summary["record"]["start"], 16))
        record_raw = stream.read(summary["record"]["bytes"])
    assert hashlib.sha256(record_raw).hexdigest() == summary["record"]["full_record_sha256"]
    observations = summary["exact_path_observations"]
    assert len(observations) == 9 and all(not r["exists"] for r in observations[:7])
    assert [r["bytes"] for r in observations[7:]] == [92476000, 80908000]
    assert len(summary["registration_material_path_searches"]) == 6
    assert all(not r["asset_path_hits"] and not r["inventory_path_hits"]
               for r in summary["registration_material_path_searches"])
    assert summary["decompression_link"]["status"] == "inherited_prior_complete_block_audit; not_redecoded_by_this_probe"
    assert all(r["new_native_loading_or_registration_edge"] is False for r in summary["targets"])
    source_docs = [
        {"title": "索引与注册材料缺口报告", "url": "../input-resource-index.md"},
        {"title": "最终结构化记录及232个路径", "url": "../../../artifacts/game-research/input-resource-index/summary.json"},
        {"title": "12个完整输入指纹", "url": "../../../artifacts/game-research/input-resource-index/inputs.json"},
        {"title": "完整本项目复验代码", "url": "../../../tools/game-research/input_resource_index_probe.py"},
        {"title": "本条参考构建器", "url": "../../../tools/game-research/build_input_resource_reference.py"},
        {"title": "沿用的71块完整压缩审计", "url": "../../../artifacts/game-research/combat/a89c86ec6df2a5d1/block-audit.json"},
    ]
    for source in source_docs:
        assert (OUTPUT.parent / source["url"]).resolve().exists()
    entry = {
        "id": "input-resource-index-scope", "module": "输入与动作消费入口",
        "title": "AppRes三键记录复核：重复既有映射，新增消费边0",
        "kind": "data_relation", "status": "observed",
        "summary": "同一AppRes记录的232个长度前缀UTF-8路径完整消费，三个目标分别位于ordinal0/18/64，真实MD5字段匹配同版本1,421,312B原bundle；原CAB容器及配置树一致。relation_repeated=true、new_consumer_edges=0；旧71块解压审计沿用，本批没有重新解压。具名材料路径索引0命中，7个精确程序集/清单位置不存在，2份metadata只stat不读内容。",
        "code": [
            block(summary, "全部最终原始记录/偏移/MD5/3目标/缺口/259项检查；不删阴性和继承边界"),
            block({"offset_domain": summary["record"]["offset_domain"], "start": summary["record"]["start"],
                   "bytes": summary["record"]["bytes"], "sha256": summary["record"]["full_record_sha256"],
                   "raw_hex": record_raw.hex()}, "完整原AppRes记录原字节，包含两个ASCII字段、长度、包路径和232个资产路径"),
            *source_blocks(probe, "完整本项目有界索引复验代码；不是永劫无间加载器或Reader源码"),
            *rows_blocks(manifest["inputs"], "12个输入长度和完整SHA闭包；构建前重新核验全部文件"),
            *source_blocks(Path(__file__), "完整本条项目参考构建器；按明确冻结SHA发布"),
        ],
        "evidence": [
            evidence(summary_path, "明确冻结的passed结果，只验证数据一致性；新增函数/注册边0"),
            evidence(manifest_path, "12输入完整闭包，包括原ZIP、data、原bundle、CAB、旧目录与报告"),
            evidence(probe, "完整项目探针，未启动游戏/DLL/进程或重复native36字符串查询"),
            evidence(ROOT / "artifacts/game-research/combat/a89c86ec6df2a5d1/block-audit.json", "原71块解压关系的既有审计，本批明确沿用"),
        ],
        "sources": source_docs,
        "relations": relations(("既有AppRes资源映射", "combat-resource-index"),
                               ("原CAB/PPtr与配置", "input-consumer-config"),
                               ("三PE精确可见性边界", "input-consumer-native"),
                               ("事件→Action→Logic缺口", "input-consumer-event"),
                               ("Reader字段/方法缺失", "schema-generated-reader-gap"),
                               ("初始化层最新停止点", "logic-next"),
                               ("玩法窗口证据缺口", "combat-window-evidence-gap")),
        "unknowns": [
            "首个32字符十六进制字段和bundle ID算法仍未知；原MD5内容一致不等于恢复了游戏哈希调用。",
            "七个缺失位置及旧路径索引阴性不能排除包内、其他命名、运行时生成或其他模块中的材料。",
            "两metadata本批仅核对存在/大小；旧非标准头结论不冒充本批重解码。",
            "索引→bundle→对象关联不证明加载或配置消费；没有新增实际代码执行边、判定窗口或性能收益。",
        ],
    }
    assert all(len(c["content"].encode("utf-8")) <= 200000 for c in entry["code"])
    OUTPUT.write_text(json.dumps([entry], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"entries": 1, "code_blocks": len(entry["code"]), "input_hashes_verified": 12,
                      "max_code_block_utf8_bytes": max(len(c["content"].encode("utf-8")) for c in entry["code"]),
                      "output_sha256": sha(OUTPUT), "builder_sha256": sha(Path(__file__))}))


if __name__ == "__main__":
    main()
