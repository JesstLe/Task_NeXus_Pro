"""Publish the closed saved collider archive without claiming recovered methods."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/game-research/projectile-prefabs"
DOC = ROOT / "docs/performance"


def read(name):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def block(value, label):
    return {"language": "json", "label": label, "sourceKind": "raw_excerpt", "content": json.dumps(value, ensure_ascii=False, indent=2)}


def main():
    summary, coverage, search, validation = [read(n + ".json") for n in ("summary", "coverage", "consumer-search", "validation")]
    comp, extra, schemas = read("comparisons.json"), read("extra-components.json"), read("schemas.json")
    if not validation["passed"] or validation["validator_sha256"] != sha(Path(__file__).with_name("validate_projectile_evidence.py")):
        raise ValueError("Validation missing or stale")
    if summary["wrapper_sha256"] != sha(Path(__file__).with_name("projectile_prefab_probe.py")):
        raise ValueError("Extraction script changed")
    if coverage["analyzer_sha256"] != sha(Path(__file__).with_name("analyze_projectile_evidence.py")):
        raise ValueError("Analysis script changed")
    if summary["error_count"] or not coverage["set_equality"]:
        raise ValueError("Cannot publish a closed object set")
    samples = [next(e for e in extra if e["name"] == n) for n in validation["independent_prefab_samples"][:3]]
    evidence = [{"path": "artifacts/game-research/projectile-prefabs/" + n, "sha256": sha(OUT / n), "detail": detail} for n, detail in [
        ("summary.json", "381个源包/CAB的完整SHA256及对象读取范围。"),
        ("coverage.json", "两批实际Cell与固定8641条归档配置集合严格相等；不是全游戏碰撞体清单。"),
        ("validation.json", "集中复读源指纹、schema、4个独立对象样本与阴性定位范围。")]]
    sample_sources = []
    for sample in samples:
        bundle = next(b for b in summary["bundles"] if b["cab"] == sample["cab"])
        sample_sources += [{"path": bundle["source"], "sha256": bundle["source_sha256"], "detail": "原始安装资源只读；完整源包hash。"},
                           {"path": bundle["cab"], "sha256": bundle["cab_sha256"], "detail": "以下对象offset属于这个派生CAB；pathID以CAB身份为作用域。"}]
    common = {"module": "投射物与消费者定位", "sources": [{"title": "投射物与命中消费者研究报告", "url": "../projectile-prefabs.md"}]}
    entries = [{**common, "id": "projectile-coverage", "title": "381个投射物预制体补齐：固定碰撞归档对象集合闭合", "kind": "research_map", "status": "observed",
                "summary": "读取381个显式目标包9,592,832字节，逐块解出14,833,014字节（381个CAB及3个resS）；381个Cell新增816个碰撞引用。两批共8641个不同prefabName与固定归档名称集合严格相等，共25996个碰撞组件；不外推为全游戏全部碰撞体或完整代码恢复。",
                "code": [block({k:v for k,v in coverage.items() if k not in ("sweep_counterexamples", "field5_nonempty_examples")}, "固定归档、实际对象与具名形状的准确范围"),
                         block({"source_bundles": len(summary["bundles"]), "source_bytes": sum(b["source_bytes"] for b in summary["bundles"]),
                                "root_component_classes": summary["root_component_classes"], "zero_parse_errors": summary["error_count"] == 0}, "新增目标包和根脚本范围")],
                "evidence": evidence + sample_sources,
                "relations": [{"label": "前阶段FX对象", "target": "collider-prefab-scope"}, {"label": "新增几何复核", "target": "projectile-geometry-extension"}, {"label": "实际脚本类型", "target": "projectile-agent-types"}],
                "unknowns": ["路径中大小写不同的弩箭候选，已由真实Cell.prefabName与归档名字节一致确认；不是只凭casefold作最终认定。", "8641只覆盖这一份已保存碰撞归档；角色身体、环境或其他生成资源不自动包含在此计数。", "命中归档名字、碰撞对象和业务函数属于不同证据层，集合闭合没有恢复启用/失效代码。"]}]
    schema_blocks = [{"language": "text", "label": label + "真实内嵌类型树；不是完整C#源码", "sourceKind": "raw_excerpt", "content": (ROOT / schemas[label]["path"]).read_text(encoding="utf-8")}
                     for label in ("RangeAttackAgent", "ChainAgent", "ActorEnvironmentColliderCell")]
    chain = next(c for c in samples if c["name"] == "chain_arrow_base")
    sniper = next(c for c in samples if c["name"] == "device_sniper_bullet_01")
    small_components = [{"name": c["name"], "components": [r for r in c["root_components"] if r["class"] in ("RangeAttackAgent", "ChainAgent", "ActorEnvironmentColliderCell")]} for c in (chain, sniper)]
    entries.append({**common, "id": "projectile-agent-types", "title": "RangeAttackAgent / ChainAgent：真实字段与对象引用", "kind": "type_reference", "status": "observed",
                    "signature": "RangeAttackAgent / ChainAgent / ActorEnvironmentColliderCell — Assembly-CSharp.dll的MonoScript类型；方法体与方法签名未知",
                    "summary": "380个投射物根含RangeAttackAgent，另1个链箭根含ChainAgent及ActorEnvironmentColliderCell。实际字段提供绳索、表现和碰撞引用；380个RangeAttackAgent的animDatas与rangeAgentFxGroups均为空。没有将类名当作射击、反弹或命中执行函数。",
                    "code": schema_blocks + [block(small_components, "链箭与狙击弹原对象字段、pathID、CAB偏移及对象hash")],
                    "evidence": evidence[:1] + sample_sources[:4],
                    "relations": [{"label": "实际Cell字段", "target": "collider-cell-schema"}, {"label": "Sweep对象", "target": "projectile-sweep-gap"}, {"label": "消费者查找范围", "target": "hitgroup-consumer-search"}],
                    "unknowns": ["ChainAgent.ShootInDistance=0.05000000074505806是具名序列化值，单位和运行时用途未取得；不能称为50毫秒。", "HitDataLayer=0、partValue=9没有取得枚举定义，不能直接映射攻击、无敌或振刀层。", "Root上的ActorWeaponVisualCell与RangeAttackAgent不是已恢复的完整类声明、继承关系或方法集。"]})
    geometry = {k:v for k,v in comp["candidate_field_counts"].items() if k.startswith(("collider.", "transform.")) or k == "candidate.collider.different_game_object_to_f11"}
    entries.append({**common, "id": "projectile-geometry-extension", "title": "新增816组几何对应与5条额外命中名", "kind": "field_map", "status": "inferred",
                    "summary": "新增813个CapsuleCollider与3个SphereCollider，中心、半径、局部位置、层位掩码、对象名和子对象标记在归档中全部对应；胶囊高度/方向全量相等。固定归档f5有5个非空命中名且全部存在于HitGroup名表；仍未取得生成Reader字段定义。",
                    "code": [block(geometry, "新增816组字段逐位/值比较；未将默认常量等同业务定义"),
                             block(comp["shape_field1_cross_counts"], "新增实际形状编号核对"),
                             block(coverage["field5_nonempty_examples"], "f5非空的5个真实字符串与HitGroup载荷偏移；它们不是Cell.HitEventID"),
                             block(comp["field13_degree_euler_to_local_quaternion_candidates"], "本批没有多轴旋转，六种顺序均等价；不能用于独立辨别乘法顺序")],
                    "evidence": evidence[:2] + [{"path": "artifacts/game-research/projectile-prefabs/comparisons.json", "sha256": sha(OUT / "comparisons.json"), "detail": "映射推断来自具名字段与wire值比较；wire offset属于归档载荷。"}],
                    "relations": [{"label": "原有全量字段映射", "target": "collider-wire-geometry"}, {"label": "多轴顺序区分证据", "target": "collider-wire-pose"}, {"label": "命中名表关联", "target": "catalog-hit-collider-join"}],
                    "researchNotes": ["f3低32位与f2 UTF-8 CRC32的8641次相等是对已有数据关联的复核，不宣称恢复了运行时hash函数。", "f10在8641条中恒为1；即使与某些初始m_Enabled同值，也无法据常量确认语义。", "新增381个根没有CollideCellAgent；不能用它们的默认0反过来证明FX分支f6/f9字段来源。"],
                    "unknowns": ["f5看起来是另一组命中名引用，但选择条件、合并方式、执行先后及用途未知。", "局部尺寸、静态序列化enabled和Layer值不提供世界空间攻击范围或准确有效时窗。"]})
    entries.append({**common, "id": "projectile-sweep-gap", "title": "SweepVolumeCollider.frameColliders与链箭局部引用", "kind": "type_reference", "status": "observed",
                    "summary": "链箭Cell.sweepVolumeCollider唯一指向真实SweepVolumeCollider；frameColliders的3个本地CapsuleCollider依序是hit_colliders中的[1,2,3]。该配置的归档f5为空，直接否定将f5解释为这组frameColliders的候选映射。没有从frame字样推导刷新周期或窗口。",
                    "code": [{"language": "text", "label": "SweepVolumeCollider真实类型树：frameColliders是PPtr<$CapsuleCollider>数组", "sourceKind": "raw_excerpt", "content": (ROOT / schemas["SweepVolumeCollider"]["path"]).read_text(encoding="utf-8")},
                             block(coverage["sweep_counterexamples"], "真实对象offset、PPtr顺序与空f5反例")],
                    "evidence": sample_sources[0:2] + [{"path": schemas["SweepVolumeCollider"]["path"], "sha256": schemas["SweepVolumeCollider"]["sha256"], "detail": "保存文件hash独立于CAB对象raw hash；文本换行按通用换行读取。"}],
                    "relations": [{"label": "ChainAgent字段", "target": "projectile-agent-types"}, {"label": "激活与窗口缺口", "target": "anim-activation-gap"}],
                    "unknowns": ["该类型的更新方法、采样位置、是否以及如何扫描体积、启用/失效与排除条件都没有方法体证据。", "数组下标不是毫秒、帧编号或帧数；不能从3个引用推导3帧判定。", "本批381个配置中仅1个非空sweep引用；其他批次或运行时生成对象的范围另计。"]})
    locator_evidence = [{"path": r["source"], "sha256": r["source_sha256"], "offset": hex(r["object_offset"]),
                         "detail": f"MonoScript {r['script']['m_Namespace']}.{r['script']['m_ClassName']}，pathID={r['path_id']}，对象原字节SHA256={r['object_sha256']}；没有方法体。"} for r in search["target_type_locators"]]
    entries.append({**common, "id": "hitgroup-consumer-search", "title": "HitGroup与BlockParry消费者：定位结果及未恢复边界", "kind": "research_map", "status": "unknown",
                    "summary": "9272个实际命中名与549450条资源路径的basename逐一核对，无精确/仅casefold对应；5种显式目录段也无匹配。新增381个CAB的4186个MonoBehaviour均严格读取，15个实际类中没有所查HitGroup/BlockParry类实例。全局资源可定位9个目标MonoScript对象，但仍没有对应方法体或具名业务schema。",
                    "code": [block({k:search[k] for k in ("index_paths_checked", "hit_names_checked", "exact_hit_basename_paths", "casefold_only_hit_basename_paths", "literal_folder_token_paths", "projectile_bundle_mono_behaviours", "projectile_bundle_class_counts", "projectile_exact_consumer_class_hits", "saved_standard_header_links_checked", "saved_standard_header_links_matching_target_types")}, "查找方式、实际范围、正负结果分别保留"),
                             block(search["target_type_locators"], "真实类身份和原文件字节范围；Reader名称不等于Reader实现")],
                    "evidence": locator_evidence + [{"path": "artifacts/game-research/projectile-prefabs/consumer-search.json", "sha256": sha(OUT / "consumer-search.json"), "detail": "所有类字段清单、源hash及阴性范围；未遍历全部游戏包。"}],
                    "relations": [{"label": "命中归档原结构", "target": "catalog-hit-collider-join"}, {"label": "核心窗口缺口", "target": "combat-window-evidence-gap"}, {"label": "输入与执行链", "target": "chain-overview"}],
                    "unknowns": ["HitDataGroupScriptableObject、HitDataGroup、HitDataTagScriptableObject、ReaderHitGroupDataArchive等名称只证明类型身份。", "BlockParryAgent、BlockParryAgentManager、Gen_BlockParryAgentPropDefine的对象偏移不是编译函数RVA。", "没有同名资源路径不证明原对象被删除、逻辑不在客户端或服务端分离；压缩归档、不同命名及生成数据仍可能存在。", "下一步需取得同版本可读字段定义或明确消费者，再解释HitGroup匿名字段；攻击/闪避/振刀核心执行与精确窗口继续保留缺口。"]})
    (DOC / "reference/entries-projectile-prefabs.json").write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    class_rows = "\n".join(f"| `{k}` | {v} |" for k,v in search["projectile_bundle_class_counts"].items())
    locator_rows = "\n".join(f"| `{r['script']['m_Namespace']}.{r['script']['m_ClassName']}` | `{r['path_id']}` | `{hex(r['object_offset'])}` |" for r in search["target_type_locators"])
    report = f"""# 投射物碰撞对象与命中消费者定位

更新于2026-10-23，第六阶段。原始目录只读，没有启动游戏或执行游戏DLL。

## 本阶段结果

先前381条路径候选现在全部完成源包指纹、逐块解码、严格对象读取与名称确认。381个显式资源包合计9,592,832字节，424个数据块解出14,833,014字节，包含381份CAB（10,610,478字节）及3份resS。只有点名的包被解码，没有遍历全安装目录内容。

| 范围 | Cell配置 | 胶囊 | 球 | 碰撞组件引用 |
| --- | ---: | ---: | ---: | ---: |
| 前阶段FX预制体 | 8260 | 24711 | 469 | 25180 |
| 新增投射物/链箭 | 381 | 813 | 3 | 816 |
| 合并后固定归档覆盖 | 8641 | 25524 | 472 | 25996 |

两批prefabName无重复，其集合与已保存hit_runtime_collider_param_archive的8641个名字严格相等。这只闭合该归档的对象来源，不代表全游戏全部碰撞体、完整源码或执行链。大小写特殊的wp_crossbow_yingziwushi3Discgun_bullet，已经由CAB内真实Cell.prefabName精确确认，路径casefold不再是唯一证据。

## 字段和关联

新增816组中心、半径、局部位置、层位掩码、对象名和子对象标记与归档全量对应；813个胶囊的高度/方向相等。映射路径沿用[前阶段字段说明](collider-prefabs.md)。本批没有多轴旋转，六种顺序均可解释816组结果；乘法顺序区分仍依靠前阶段375个多轴样本，不能拿新样本重复声称独立证明。

归档f3低32位与f2 UTF-8 CRC32、f4与HitGroup命中名的8641次相等，复核了既有关联。f5有5个非空字符串，全部在HitGroup名字中找到；其原字段路径、偏移、原对象HitEventID/FriendHitEventID与sweep引用保存在coverage.json。5个真实Cell的两个EventID均为空，不能把f5命名成它们。尚不清楚额外命中名的选择、合并、执行先后和用途。

f10在8641条中恒为1；默认enabled相等不能确定它的业务语义。新增381个根没有CollideCellAgent，默认0不能独立确认FX分支中f6/f9的来源。Layer、局部几何和初始enabled都不提供世界空间范围、无敌或振刀时窗。

## 真实类型和链箭Sweep引用

380个根含RangeAttackAgent，另1个chain_arrow_base根含ChainAgent及ActorEnvironmentColliderCell。9份原生内嵌schema保存于projectile-prefabs/schemas，均从原对象重新生成核验。schema是序列化字段，不是完整C#类声明、方法签名、继承或执行代码。

RangeAttackAgent有RangeStatusAnimData数组animDatas、EnableRopeEffect、RopeEffectPath、RopeLinkNode、ropeAttachActorNode、AttachTransform与rangeAgentFxGroups；380个实例中animDatas及rangeAgentFxGroups均为空，3个启用了绳索效果配置。ChainAgent保存meshNode、HasShootInAnim、ChainEffectId、ShootInDistance、FastTransform、HitDataLayer。ShootInDistance=0.05000000074505806没有时间单位证据，不能称为50毫秒。

chain_arrow_base的Cell.sweepVolumeCollider指向真实SweepVolumeCollider（pathID=-3179878807451444047，CAB offset=14672）。其frameColliders实际类型为PPtr<$CapsuleCollider>数组，3个引用依序是Cell.hit_colliders中的[1,2,3]；ActorEnvironmentColliderCell.colliders则保存全部4个引用。归档同一配置的f5为空，否定了将f5解释成这个数组的候选映射。没有扫描体积算法、采样频率、刷新方法、激活条件或窗口证据，3个引用不能推成3帧。

## 消费者查找的实际范围

对381份CAB中的全部4186个MonoBehaviour完成严格读取。以下是实际实例类计数；包内对象范围不等于每个预制体根子树：

| 类 | 实例数 |
| --- | ---: |
{class_rows}

全部9272个HitGroup名与549450条已保存AppRes路径的basename作精确与casefold比较，均无同名结果；显式目录段/hitgroup/、/hit_group/、/hitdata/、/hit_data/、/hitconfig/也无匹配。已保存的1301条标准头脚本链接中没有所查目标类型实例。本批15个实际类中也没有目标HitGroup/BlockParry实例。这只排除指定查找表示和范围，不能证明消费者不在客户端、配置仅在服务端、原对象已删除或其他编码不存在。

globalgamemanagers.assets中定位了9个目标MonoScript，指纹与原字节范围均保留。以下偏移属于原始序列化资源，不是PE RVA或方法地址：

| 类型 | pathID | 对象offset |
| --- | --- | --- |
{locator_rows}

Reader/Binding/Agent名称只证明类型身份，没有恢复对应读取器、振刀状态机或调用关系。继续研究需要同版本可读字段定义或明确消费者，不能将匿名float或片段终点直接贴上前摇/有效段/后摇。

## 集中验证和复现

本批765个源包/派生节点SHA256、9份schema重现、4个独立预制体样本的{len(validation['independent_geometry_spots'])}项几何字节、链箭PPtr顺序及空f5反例、9个MonoScript原字节范围均通过。完整记录为validation.json；没有游戏运行、网络、时序或性能收益验收。研究工具函数名不冒充游戏原函数。

```powershell
python -X utf8 tools/game-research/projectile_prefab_probe.py --decode --analyze
python -X utf8 tools/game-research/analyze_projectile_evidence.py
python -X utf8 tools/game-research/validate_projectile_evidence.py
python -X utf8 tools/game-research/build_projectile_reference.py
```

完整派生数据在ignored artifacts/game-research/projectile-prefabs；summary.json记录全部源包/CAB完整指纹，prefab-cells.json保存381个Cell对象图，bundle-monobehaviours.json保存4186个具名实际实例，comparisons.json保留对应和失败假设，consumer-search.json记录查找边界与类型定位。另见[开发参考库](reference/index.html#entry=projectile-coverage)。攻击、闪避、振刀执行方法和准确窗口仍未恢复，完整目标保持进行中。
"""
    (DOC / "projectile-prefabs.md").write_text(report, encoding="utf-8")
    print(json.dumps({"entries": len(entries), "fixed_archive_configs": coverage["native_cells"], "new_prefabs": summary["parsed_root_cells"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
