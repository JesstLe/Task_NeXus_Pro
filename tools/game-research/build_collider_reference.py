"""Publish actual embedded collider schemas and qualified wire-field comparisons."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/game-research/collider-prefabs"
DOC = ROOT / "docs/performance"


def read(name):
    return json.loads((ART / name).read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def block(value, label):
    return {"language": "json", "label": label, "sourceKind": "raw_excerpt", "content": json.dumps(value, ensure_ascii=False, indent=2)}


def main():
    summary, comp, validation = read("summary.json"), read("comparisons.json"), read("validation.json")
    for result, script in [(summary, "collider_prefab_probe.py"), (comp, "compare_collider_archive.py")]:
        if result["probe_sha256"] != digest(Path(__file__).with_name(script)):
            raise ValueError("Saved extraction/comparison is stale")
    if not validation["passed"] or validation["script_sha256"] != digest(Path(__file__).with_name("validate_collider_evidence.py")):
        raise ValueError("Validation missing or stale")
    if comp["source_prefabs_sha256"] != digest(ART / "prefab-cells.json"):
        raise ValueError("Prefab snapshot changed")
    cells = read("prefab-cells.json")
    remaining = read("remaining-archive-paths.json")
    schemas = {s["class"]: s for s in read("schemas.json")}
    samples = [next(c for c in cells if c["cell_tree"]["prefabName"] == name)
               for name in ("fxattack_airattack_attack_01", "fxattack_male_saber_shock_02")]
    evidence = []
    for bundle in summary["bundles"]:
        evidence += [{"path": bundle["source"], "sha256": bundle["source_sha256"], "detail": f"普通FX资源包；{bundle['source_bytes']}字节，完整逐块LZ4/长度/填充/索引MD5校验。"},
                     {"path": bundle["cab"], "sha256": bundle["cab_sha256"], "detail": "序列化对象偏移属于此派生CAB；仅选择的对象图被完整读取。"}]
    archive = {"path": "artifacts/game-research/network/hit_runtime_collider_param_archive.bytes", "sha256": comp["archive_sha256"],
               "detail": "以下wire路径的偏移属于此载荷，不是CAB或PE RVA。外层字段1是配置记录，其内字段1是碰撞子记录。"}
    source_fields = ["outer.bodyPartGroup", "outer.EnableForceDumpColliderInfo", "outer.GenProxyHurtID"]
    geometry = {k:v for k,v in comp["candidate_field_counts"].items() if k.startswith("collider.") or k.startswith("transform.")}
    mapping = [
        {"path": "f1[n].f1[i].f1", "source_or_formula": "CapsuleCollider=>0; SphereCollider=>1", "comparisons": 25180},
        {"path": "f1[n].f1[i].f2/f3/f4", "source_or_formula": "Collider.m_Center.x/y/z", "comparisons": 25180},
        {"path": "f1[n].f1[i].f6", "source_or_formula": "Collider.m_Radius", "comparisons": 25180},
        {"path": "f1[n].f1[i].f7/f8", "source_or_formula": "CapsuleCollider.m_Height / m_Direction", "comparisons": 24711},
        {"path": "f1[n].f1[i].f9", "source_or_formula": "1 << Collider所属GameObject.m_Layer", "comparisons": 25180},
        {"path": "f1[n].f1[i].f10", "source_or_formula": "Collider所属GameObject.m_Name", "comparisons": 25180},
        {"path": "f1[n].f1[i].f11", "source_or_formula": "Collider所属GameObject与Cell根GameObject不同", "comparisons": 25180},
        {"path": "f1[n].f1[i].f12.f1/f2/f3", "source_or_formula": "Transform.m_LocalPosition.x/y/z", "comparisons": 25180},
    ]
    common = {"module": "碰撞对象与字段", "sources": [{"title": "碰撞预制体与字段恢复报告", "url": "../collider-prefabs.md"}]}
    entries = [{**common, "id": "collider-prefab-scope", "title": "8,260个FX碰撞预制体与直接对象引用", "kind": "research_map", "status": "observed",
                "summary": "按AppRes精确路径前缀和.prefab后缀定位9个普通资源包。8,260个根GameObject各有一个PlayerColliderCell，hit_colliders直接引用25,180个碰撞组件；全部本地PPtr解析与严格类型树读取成功。它们的prefabName也全部与碰撞归档配置名匹配。",
                "code": [block({"indexed_prefabs": summary["indexed_prefabs"], "parsed_cells": summary["parsed_root_cells"], "collider_types": summary["collider_types"], "read_objects": sum(b["read_objects"] for b in summary["bundles"]), "errors": summary["errors"]}, "实际对象图覆盖；未完整解析无关对象"),
                         block({"root": samples[0]["root_object"], "cell": samples[0]["cell_object"], "cell_tree": samples[0]["cell_tree"], "referenced_colliders": [{"object": h["object"], "tree": h["tree"]} for h in samples[0]["hit_colliders"]]}, "airattack的真实PPtr与胶囊字段；原始类型树字段")],
                "evidence": evidence, "relations": [{"label": "前阶段名称连接", "target": "catalog-hit-collider-join"}, {"label": "实际类字段", "target": "collider-cell-schema"}, {"label": "后续381条对象补齐", "target": "projectile-coverage"}],
                "unknowns": ["这批覆盖FX预制体对象图，未恢复游戏编译方法体或运行时调用顺序。", "本条保留第四阶段8260个FX对象的范围；其他381个配置已在后续投射物模块完成实际对象核验，参见projectile-coverage。"]}]
    code = []
    for label in ("PlayerColliderCell", "CollideCellAgent", "CapsuleCollider", "SphereCollider"):
        s = schemas[label]
        code.append({"language": "text", "label": label + " 的真实内嵌类型树；不是重建C#源码", "sourceKind": "raw_excerpt", "content": (ROOT / s["schema_path"]).read_text(encoding="utf-8")})
    entries.append({**common, "id": "collider-cell-schema", "title": "PlayerColliderCell / CollideCellAgent：真实字段与类型树", "kind": "type", "status": "observed",
                    "summary": "本地MonoScript确认两个类属于Assembly-CSharp.dll；配置对象携带真实内嵌类型树，字段名、类型与PPtr均可读取。PlayerColliderCell有hit_colliders、prefabName、bodyPartGroup、bodyBeAttackType、HitEventID、FriendHitEventID、moveAnchorOffset及interactiveCollisionOverride；CollideCellAgent直接引用playerColliderCell与SimpleAnimation。",
                    "signature": "PlayerColliderCell / CollideCellAgent — MonoScript类型身份与序列化字段；方法签名和可见性未知",
                    "code": code, "evidence": evidence[:2] + [item for s in schemas.values() for item in [
                        {"path": s["cab"], "sha256": s["cab_sha256"], "offset": hex(s["cab_offset"]), "detail": f"真实内嵌schema，源对象pathID={s['path_id']}，原对象SHA256={s['object_sha256']}。"},
                        {"path": s["schema_path"], "sha256": s["schema_sha256"], "detail": "由上述CAB对象导出的类型树文本；此文件没有赋CAB偏移。"}]],
                    "relations": [{"label": "归档几何对应", "target": "collider-wire-geometry"}, {"label": "实际SimpleAnimation引用", "target": "anim-simple-animation"}, {"label": "激活与判定缺口", "target": "collider-activation-gap"}],
                    "unknowns": ["类声明、访问修饰符、方法体及接口实现没有恢复；类型树不能冒充完整C#源文件。", "bodyPartGroup=4/9的具体枚举语义以及bodyBeAttackType含义仍未知。"]})
    entries.append({**common, "id": "collider-wire-geometry", "title": "碰撞wire字段与具名几何字段的全量对应", "kind": "field_map", "status": "inferred",
                    "summary": "按归档配置名与hit_colliders序号核对，25,180组的中心/半径、24,711组胶囊的高度/方向均逐字节一致。归档形状编号0与CapsuleCollider、1与SphereCollider一一对应。字段业务命名由全量数据对应支持，生成Reader源码仍未恢复。",
                    "code": [block(mapping, "wire字段路径与来源；序号从0起，浮点比较为float32原字节"), block(comp["shape_field1_cross_counts"], "两种实际形状，不外推其他未观察枚举"),
                             block({k:comp["candidate_field_counts"][k] for k in source_fields}, "外层字段7对应bodyPartGroup、6对应EnableForceDumpColliderInfo、9对应GenProxyHurtID，均8260/8260"),
                             block(geometry, "几何/名称/位置全量比较计数")],
                    "evidence": [archive] + evidence, "relations": [{"label": "来源类型树", "target": "collider-cell-schema"}, {"label": "局部变换与旋转", "target": "collider-wire-pose"}],
                    "researchNotes": ["外层f11的6个具名interactiveCollisionOverride字段也都在8,260配置上相等，且每个来源字段都有多个实际取值。", "保留所有反例，不将未命名字段10/11直接贴上enabled或受击类型标签。"],
                    "unknowns": ["尺寸是序列化局部值；未由运行时父级缩放/姿态/覆盖计算世界空间攻击范围，不给出米的保证。", "Layer索引、其位掩码与BattleAction中14/1参数属于不同来源；尚无消费者证明它们的语义关系。"]})
    rotations = comp["field13_degree_euler_to_local_quaternion_candidates"]
    rotation_code = """# 数据推断的等价表示，不是反编译出的游戏函数。
# 字段13的x/y/z按角度转换为三个轴四元数。
qx = (sin(radians(x)/2), 0, 0, cos(radians(x)/2))
qy = (0, sin(radians(y)/2), 0, cos(radians(y)/2))
qz = (0, 0, sin(radians(z)/2), cos(radians(z)/2))
q = quaternion_multiply(quaternion_multiply(qy, qx), qz)
# 与native Transform.m_LocalRotation归一化后比较，允许q与-q等价。
# 25180/25180的最大单分量误差 <= 1e-5；实测最大约1.39e-7。
# 375个多轴样本全部通过；另5种乘法顺序均有多轴反例。
"""
    entries.append({**common, "id": "collider-wire-pose", "title": "碰撞子消息：局部位置、子对象标记与旋转表示", "kind": "data_relation", "status": "inferred",
                    "summary": "子消息f12三分量与Transform.m_LocalPosition逐字节相等；f11与碰撞组件是否属于不同于Cell根的GameObject完全对应。f13按角度经qY*qX*qZ重建，与全部25,180个局部四元数在1e-5单分量阈值内等价，其中375个多轴样本区分了其余顺序。",
                    "code": [{"language": "text", "label": "据数据重建的旋转表示；不声称恢复原始导出器或消费者", "sourceKind": "pseudocode", "content": rotation_code}, block(rotations, "所有6种顺序的正负结果与实测误差")],
                    "evidence": [archive] + evidence[:2], "relations": [{"label": "几何字段", "target": "collider-wire-geometry"}, {"label": "时间边界约定", "target": "chain-timing-contract"}],
                    "unknowns": ["f11是由对象身份关系推断的标记，不是Collider.m_Enabled；后者有3,706个反例。", "数学等价和局部几何对应不证明世界空间更新、运行时激活或碰撞检测算法的实现。"]})
    rejected = {k:v for k,v in comp["candidate_field_counts"].items() if k.startswith("rejected.")}
    entries.append({**common, "id": "collider-activation-gap", "title": "已否定映射与判定时窗缺口", "kind": "note", "status": "unknown",
                    "summary": "碰撞几何已取得具名字段和全量数据对应，激活/失效时点仍未恢复。m_Enabled只是预制体序列化值；若干直接字段命名假设已被反例否定。第四阶段余下381条当时仅定位路径，后续投射物模块已补齐实际对象并闭合固定8641条归档集合。",
                    "code": [block(rejected, "已否定的字段假设与反例计数"), block({k:v for k,v in remaining.items() if k not in ("matches", "scope")}, "第四阶段历史路径候选快照；后续实际对象核验见projectile-coverage")],
                    "evidence": [archive, {"path": "artifacts/game-research/collider-prefabs/rejected-hypotheses.json", "sha256": digest(ART / "rejected-hypotheses.json"), "detail": "保留早期将f12当角度向量等失败假设。"}],
                    "relations": [{"label": "动作记录中的14/1参数", "target": "xls-action-records", "note": "暂未证明与本模块Layer字段有关。"}, {"label": "有效窗口缺口", "target": "combat-window-evidence-gap"}, {"label": "投射物后续结果", "target": "projectile-coverage"}],
                    "researchNotes": ["anim实际指向SimpleAnimation，后续已补齐120个片段的完整引用与运动轨道，见anim-simple-animation；仍缺激活消费者。", "381个候选随后已全部解码并取得真实Cell，新增816个碰撞引用；另有4186个实际MonoBehaviour的具名字段清单，消费者与窗口仍未知。"],
                    "unknowns": ["攻击、闪避、振刀的有效开始/结束、取消/缓存、网络补偿、服务端最终裁决仍缺执行方法证据。", "不能用CapsuleCollider半径、静态Layer、初始enabled或动画片段时长替代真实判定窗口。"]})
    (DOC / "reference/entries-collider-prefabs.json").write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    field_rows = "\n".join(f"| `{r['path']}` | {r['source_or_formula']} | {r['comparisons']:,} |" for r in mapping)
    bundles = "\n".join(f"| {b['bundle']} | {b['source_bytes']:,} | {b['target_prefabs']:,} | `{b['source_sha256']}` |" for b in summary["bundles"])
    text = f"""# 碰撞预制体、真实类型树与wire字段恢复

2026-10-23。目标安装目录只读，本阶段未启动游戏、加载游戏DLL或运行游戏代码。

## 范围和直接对象关系

按AppRes精确前缀`assets/res/effect/fxattack/`及`.prefab`后缀，定位9个普通资源包、8,260个预制体。它们全部具备一个根PlayerColliderCell；其hit_colliders通过本地PPtr直接引用25,180个组件：24,711个CapsuleCollider、469个SphereCollider。共有{sum(b['read_objects'] for b in summary['bundles']):,}个对象按严格类型树完整读取，目标对象图错误为0。包内其他对象仅枚举类型/位置，未宣称全部解析。

| 包 | 原始字节 | 目标预制体 | 原始SHA256 |
| --- | ---: | ---: | --- |
{bundles}

原包累计{sum(b['source_bytes'] for b in summary['bundles']):,}字节，派生CAB累计{sum(b['cab_bytes'] for b in summary['bundles']):,}字节。逐块LZ4、长度、4KiB零填充、索引MD5与文件末尾均校验；源/派生指纹和对象offset/pathID/raw hash保存于summary.json与prefab-cells.json。

## 真实类型、字段与引用

MonoScript确认PlayerColliderCell和CollideCellAgent属于Assembly-CSharp.dll。前者的真实类型树包含prefabName、bodyPartGroup、bodyBeAttackType、JustUseInActivity、moveAnchorOffset、HitEventID、FriendHitEventID、hit_colliders、sweepVolumeCollider和interactiveCollisionOverride；后者直接引用playerColliderCell、SimpleAnimation，另有EnableForceDumpColliderInfo及GenProxyHurtID。类型树来自资源内嵌数据，未生成IL2CPP替代schema。anim此前笼统称为Animator，现已按真实类型修正；完整引用及轨道见[后续动画报告](collider-animation.md)。

实际保存6份schema：PlayerColliderCell、CollideCellAgent、CapsuleCollider、SphereCollider、GameObject和Transform。类型树文字重读只统一换行符，另对保存文件字节hash复核；Windows的CRLF差异没有当作schema变化。字段类型和PPtr已取得，原C#方法、可见性与完整类源码未恢复。

## 与归档字段的对应

8,260个prefabName全部精确匹配hit_runtime_collider_param_archive的配置名；每条hit_colliders长度与归档重复字段长度都相等，再按原序号比较。wire路径中的n/i从0起；偏移属于提取后的wire载荷，CAB对象offset另存，两者不是PE RVA。

| wire路径 | 对应的具名字段或明确变换 | 样本数 |
| --- | --- | ---: |
{field_rows}

中心、半径、高度、方向和位置均保留原始float32或整数位模式比较。来源值有辨识力：半径154种、高度470种、方向3种，中心各轴分别669/373/893种值。数据对应不是仅靠全部为零的巧合。

外层f7与PlayerColliderCell.bodyPartGroup、f6与CollideCellAgent.EnableForceDumpColliderInfo、f9与GenProxyHurtID均8260/8260相等；GenProxyHurtID实际有15种值。外层f11子消息的6项interactiveCollisionOverride字段也全量相等，各字段都有多个取值。原Reader尚未取得，因此业务字段命名关联标为推断，原始名称/类型树及数值相等本身是观察事实。

## 旋转与已否定假设

子消息f12是局部位置的三分量，25,180组逐字节相等。f13的三分量按角度转换为轴四元数，乘法表达式qY*qX*qZ与全部局部Quaternion等价（归一化并允许q/-q；最大单分量阈值1e-5，实测最大约1.39e-7）。375个多轴样本全通过，其余5种顺序各有反例。该表示由全量数学比对支持，不冒充已恢复的导出函数。

最初把f12当Euler或把f13当位置，都有反例，记录在rejected-hypotheses.json。把f11当Collider.m_Enabled有3,706个反例；它与“Collider所属GameObject不同于Cell根GameObject”的布尔值全量对应。把外层f6当bodyBeAttackType有846个反例，正确的具名来源关联为EnableForceDumpColliderInfo；外层f9与JustUseInActivity也有28个反例。所有失败结果保留，不能因多数默认零相等就认定schema。

## 范围和时间的缺口

这些是静态局部尺寸、中心和姿态，不保证运行时世界范围或以米计量。父级缩放、动画、位置更新、启用/失效、覆盖、网络校正仍需消费者。Layer索引14、位掩码16384和BattleAction里的14/1来自不同字段域；没有消费代码，不能将它们等同为闪避/无敌层规则。

第四阶段结束时，归档其余381个配置名各找到一个预制体路径：380个精确basename，1个`wp_crossbow_yingziwushi3Discgun_bullet`仅由casefold匹配到路径，当时尚未读包或核验对象。后续第六阶段已全部解出381个实际Cell及816个碰撞引用，大小写特殊候选也由真实prefabName确认，两批合并严格覆盖固定8641条归档集合，见[投射物后续报告](projectile-prefabs.md)。本页保留8260个FX对象的独立范围。动画支路见[第五阶段报告](collider-animation.md)；实际消费者和有效窗口仍缺失。

## 集中验证与复现

本批18个源包/CAB指纹通过；6份schema从原对象重新生成文本并验证保存文件hash；airattack的两个非对称胶囊体独立读对象后，4项半径/高度字节与wire位置吻合。另核验21组完整对应关系具有多个原生取值，以及375个多轴旋转的顺序区分。报告为validation.json。没有真实游戏、世界空间或时间验收。

```powershell
python -X utf8 tools/game-research/collider_prefab_probe.py --discover
python -X utf8 tools/game-research/collider_prefab_probe.py --decode --analyze
python -X utf8 tools/game-research/compare_collider_archive.py
python -X utf8 tools/game-research/collider_schema_probe.py
python -X utf8 tools/game-research/validate_collider_evidence.py
python -X utf8 tools/game-research/build_collider_reference.py
```

完整派生数据位于ignored artifacts/game-research/collider-prefabs；可检索条目见[开发参考库](reference/index.html#entry=collider-prefab-scope)。PlayerColliderCell等是真实类型名，脚本函数名是本项目研究工具；运行时执行方法与精确判定窗口继续保留缺口。
"""
    (DOC / "collider-prefabs.md").write_text(text, encoding="utf-8")
    print(json.dumps({"entries": len(entries), "native_cells": len(cells), "colliders": sum(len(c["hit_colliders"]) for c in cells)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
