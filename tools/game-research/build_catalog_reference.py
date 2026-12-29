"""Publish the fixed targeted catalog expansion; no unpacking or game execution."""
from pathlib import Path
import hashlib
import inspect
import json
from battle_catalog_probe import parse_indexed
from analyze_battle_catalog import parse_generated

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/game-research/battle-catalog"
DOC = ROOT / "docs/performance"


def read(name):
    return json.loads((ART / name).read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def excerpt(value, label):
    return {"language": "json", "label": label, "sourceKind": "raw_excerpt", "content": json.dumps(value, ensure_ascii=False, indent=2)}


def main():
    scope = read("summary.json")
    analysis = read("analysis.json")
    validation = read("validation.json")
    for report, script in [(scope, "battle_catalog_probe.py"), (analysis, "analyze_battle_catalog.py")]:
        if report["probe_sha256"] != digest(Path(__file__).with_name(script)):
            raise ValueError("Saved analysis does not match current script")
    if not validation["passed"] or validation["script_sha256"] != digest(Path(__file__).with_name("validate_battle_catalog.py")):
        raise ValueError("Validation missing or stale")
    if len(scope["targets"]) != 10 or not all(t["exact_file_consumption"] for t in scope["targets"]):
        raise ValueError("Incomplete target decoding; do not publish complete scope")
    targets = scope["targets"]
    index_rows = sum(t["total_rows"] for t in targets)
    grammar_rows = sum(g["exactly_parsed_rows"] for g in analysis["grammars"] if g["full_table_grammar"])
    selected = read("selected-generated-records.json")
    fx = read("fx-hit-name-joins.json")
    attack = read("attack-hit-name-joins.json")
    fx_sample = next((r for r in fx["rows"] if "male_sword_attack" in r["row_key"]), fx["rows"][0])
    hit_sample = next((r for r in attack["matches"] if r["row_key"] == fx_sample["row_key"] and r["hit_name_match"]),
                      next(r for r in attack["matches"] if r["hit_name_match"]))

    source = {"path": "D:\\Games\\yjwj\\Naraka\\program\\NarakaBladepoint_Data\\StreamingAssets\\f\\a\\fab72152d7112058",
              "sha256": "06adbbe7740a65529d3c97549f2cb433b70a459c6c042928da5aeee0752f001f",
              "detail": "本次没有重新解压；复用已严格解出的同版本CAB。"}
    evidence = [source, {"path": scope["source_cab"], "sha256": scope["source_cab_sha256"],
                            "detail": "目录500项仅对象元数据；仅10份点名TextAsset读取/解码。所有CAB偏移属于此派生文件。"},
                {"path": "artifacts/game-research/battle-catalog/summary.json", "sha256": digest(ART / "summary.json"),
                 "detail": "逐表原始/解后指纹、对象/载荷偏移、行边界与数量。"}]
    common = {"module": "动作表与资源关联", "sources": [{"title": "扩展恢复过程与边界", "url": "../battle-catalog.md"}]}
    relations = [{"label": "研究总览", "target": "chain-overview", "note": "本模块恢复的是数据结构与数值/名称关系。"}]
    entries = [{**common, "id": "catalog-scope", "title": "十份动作相关表的定向恢复范围", "kind": "research_map", "status": "observed",
                "summary": f"复用500项目录后点名读取10份TextAsset，原对象合计19,612,124字节。{index_rows:,}行全部通过DDBL容器与重复键校验，其中{grammar_rows:,}行另外恢复完整字节语法。没有遍历解释500张表。",
                "code": [excerpt([{ "name": t["name"], "rows": t["total_rows"], "bytes": t["payload_bytes"], "decoded_sha256": t["decoded_sha256"]} for t in targets], "10份实际目标；具体子表与行索引保留在artifacts")],
                "evidence": evidence, "relations": relations + [{"label": "扩展键格式", "target": "catalog-index-keys"}, {"label": "生成行语法", "target": "catalog-generated-grammar"}],
                "unknowns": ["多数扩展业务表目前只验证容器与行索引，尚未恢复全部列。", "字段语义、消费者和游戏执行函数仍需独立证据。"]}]
    entries.append({**common, "id": "catalog-index-keys", "title": "DDBL：32位、64位与UTF-16行键变体", "kind": "format", "status": "observed",
                    "summary": "前五份样本只出现32位键；扩展表还存在64位bit键与长度前缀UTF-16键。解析器分别尝试三种有界语法，仅接受索引字节完整消费、逐行重复键一致、行长度精确抵达下一表/EOF且结果唯一的候选。",
                    "signature": "parse_indexed(data, expected_name) — 本项目研究工具，非游戏源函数",
                    "code": [{"language": "python", "label": "实际研究工具源码；字段别名不冒充游戏schema", "sourceKind": "project_source", "content": inspect.getsource(parse_indexed)}],
                    "evidence": evidence + [{"path": "artifacts/game-research/battle-catalog/validation.json", "sha256": digest(ART / "validation.json"), "detail": "30项集中案例；含三个键族的截断、尾随和索引/载荷不一致反例，以及五份旧样本的逐行边界/hash兼容复核。"}],
                    "relations": [{"label": "最初32位键格式", "target": "xls-ddbl-container", "note": "原格式结论仅适用于当时样本；新变体另行收录。"}],
                    "unknowns": ["64位键以十进制字符串保存原bit模式，符号性与实际hash算法未知。它们不是已确认的Unity pathID。", "不同布局的出现不证明游戏版本变化；本次来自同一已固定CAB。"]})
    entries.append({**common, "id": "catalog-generated-grammar", "title": "动画与攻击生成表：完整行语法", "kind": "format", "status": "observed",
                    "summary": f"AutoAnimationClip、AutoAnimatorStates与AutoAnimTrackAnalysis五个有载荷子表共{grammar_rows:,}行全部精确抵达行尾。32位槽保留原bit模式，原始字段名/类型与单位尚未取得。",
                    "signature": "parse_generated(raw, table) — 本项目字节语法解析器",
                    "code": [{"language": "python", "label": "实际解析函数；word/byte/tail等均为研究工具别名", "sourceKind": "project_source", "content": inspect.getsource(parse_generated)}, excerpt(analysis["grammars"], "全表完整消费结果")],
                    "evidence": evidence, "relations": [{"label": "动画归档编号关联", "target": "catalog-animation-join"}, {"label": "攻击/碰撞名称关联", "target": "catalog-hit-collider-join"}],
                    "unknowns": ["AutoAnimationClip为固定65字节行，但其中不对齐的32位槽仅作为字节布局，不证明原始C++ struct排布。", "AutoAnimatorStates最后2字节已统一记录为16位bit槽，原始类型/枚举未知；早期两个可空标记假设在1,046行失败后已否定。", "AttackAnimInfo中9个32位槽不能擅自命名为前摇、有效段、后摇或秒。"]})
    entries.append({**common, "id": "catalog-animation-join", "title": "生成动画表 → archive编号与三个真实AnimationClip", "kind": "data_relation", "status": "observed",
                    "summary": "74,752条64位键中，74,286条与animation_info_archive外层字段1记录的内层字段1整数精确匹配，可取得字段2的真实动画名；466条未匹配。三份独立AnimationClip严格类型树读取又确认：生成行word0与各自m_StopTime的float32字节完全相同。",
                    "code": [excerpt(analysis["animation_join_counts"], "完整匹配与差异计数，不去掉阴性结果"), excerpt(validation["clip_checks"], "三个真实AnimationClip的独立字节核验；仅证明这些样本的值相等"), excerpt(selected["clip_samples"], "包含parry/dodge样本的原始槽值；浮点显示未被命名为战斗窗口")],
                    "evidence": evidence + [{"path": "artifacts/game-research/combat/animation_info_archive.bytes", "sha256": analysis["animation_archive_sha256"], "detail": "字段1的101,657个编号记录全部按wire完整解析；字段2另有37,518条命名记录，不混入整数连接。"},
                                             {"path": validation["clip_cab"], "sha256": validation["clip_cab_sha256"], "detail": "只读取原先三个已定位对象的类型树与原字节；对象offset/pathID/hash见摘录。"}],
                    "relations": [{"label": "原动画样本", "target": "combat-animation-samples"}, {"label": "判定窗口契约", "target": "chain-timing-contract"}],
                    "unknowns": ["38,697条已连接记录的DDBL word0与archive字段3位模式不同；未归因为量化、覆盖或版本差异。", "三个m_StopTime对应不能外推所有列，更不能将male_ka_parry_02的1.5000001解释为振刀有效期。", "没有恢复动画状态选择、播放倍率、取消条件或战斗时钟消费者。"]})
    entries.append({**common, "id": "catalog-hit-collider-join", "title": "攻击生成记录 → 命中名 → 碰撞配置", "kind": "data_relation", "status": "observed",
                    "summary": "攻击生成表的9,131次命中名引用中9,130次精确出现在hit_group_data_archive。3,970条AttackFxInfo含6,566个真实hitId/high/low/far字典；hitId去掉固定fxattack/前缀后全部匹配碰撞归档字段2。碰撞归档全部8,641条记录的字段4命中名也都存在于命中归档。",
                    "code": [excerpt({"attack_reference": hit_sample, "fx_reference": fx_sample}, "真实记录的关联位置；同名/变换匹配不是执行调用边"), excerpt({"attack": analysis["attack_hit_name_counts"], "fx": analysis["fx_literal_counts"], "hit_name_crc32": analysis["hit_crc32_same_ordinal_checks"], "collider_name_crc32": analysis["collider_crc32_vs_field3_low32"]}, "全表关系计数与CRC32候选的低32位吻合")],
                    "evidence": evidence + [{"path": "artifacts/game-research/network/hit_group_data_archive.bytes", "sha256": analysis["hit_archive_sha256"], "detail": "外层字段1/2/3各9,272项；字段2的UTF8名称CRC32与同ordinal字段1低32位全部吻合。按序关联为数据证据，未取得Reader。"},
                                             {"path": "artifacts/game-research/network/hit_runtime_collider_param_archive.bytes", "sha256": analysis["collider_archive_sha256"], "detail": "8,641个外层字段1子消息；实际字段2/4名称及字段1碰撞子记录位置均保留。字段2名称CRC32与字段3低32位全部吻合。"}],
                    "relations": [{"label": "命中归档", "target": "network-hit-group-data-archive"}, {"label": "碰撞归档", "target": "network-hit-runtime-collider-param-archive"}, {"label": "后续碰撞几何字段恢复", "target": "collider-wire-geometry"}, {"label": "业务/时间缺口", "target": "catalog-semantic-gaps"}],
                    "unknowns": ["唯一未匹配的攻击引用：male_mortar_attack_01_soul_01 → hit_male_mortar_attack_01_soul_01_straight_1。不能据此断言资源损坏或从未使用。", "hitId字符串的前缀移除是明确记录的候选数据变换，尚未恢复游戏加载器实现。", "碰撞形状和几何字段的后续恢复见collider-wire-geometry；high/low/far量纲、判定时间与服务器裁决仍未证实。"]})
    entries.append({**common, "id": "catalog-semantic-gaps", "title": "扩展表的排除结果与执行语义缺口", "kind": "note", "status": "unknown",
                    "summary": "新数据链覆盖了名称和编号，执行函数、条件选择、几何字段定义及判定时间仍需消费者。保留旧假设失败、未匹配记录和数值不一致，不将这些情况自动解释成客户端/服务端分工。",
                    "code": [excerpt(analysis["state_name_crc_candidates"], "AutoAnimatorStates键/text0的UTF8 CRC32与状态归档字段1低32位均未匹配"), excerpt({"cases": validation["case_count"], "real_clip_checks": len(validation["clip_checks"])}, "集中验证范围")],
                    "evidence": evidence, "relations": [{"label": "schema调查", "target": "schema-search-scope"}, {"label": "旧动作ID定位的阴性结果", "target": "action-links-scope"}],
                    "researchNotes": ["下一步沿已匹配hitId精确查AppRes路径、对应碰撞/特效对象及同版本Reader字段定义。", "将完整字节消费、数值相等、运行时加载、方法调用和联网判定分别举证。", "BattleScriptConfig现有BasicConfig中可读键为回流剧本次数等玩法配置；表名Script没有证明存在可执行源码。"],
                    "unknowns": ["AutoAnimatorStates的23,092个key和23,092个text0 CRC32候选均未命中；这只排除这些具体转换/字段的连接。", "本模块没有真实游戏运行、网络时序、性能收益或输入延迟证据。"]})
    (DOC / "reference/entries-battle-catalog.json").write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    rows = "\n".join(f"| {t['name']} | {t['payload_bytes']:,} | {t['total_rows']:,} |" for t in targets)
    grammar_table = "\n".join(f"| {g['table']} | {g['total_rows']:,} | {g['exactly_parsed_rows']:,} |" for g in analysis["grammars"])
    text = f"""# 动作、动画与碰撞表的扩展恢复

2026-10-23。沿已解出的同一个XLS CAB定向扩展；原安装目录只读，没有运行游戏或DLL。

后续进展：碰撞预制体的真实类型树和8,260条配置的几何字段对应已取得，见[碰撞字段恢复](collider-prefabs.md)。本文保留生成表与归档名称连接阶段，后文的几何缺口按该阶段理解。

## 范围与结果

读取500项容器目录的路径/对象元数据后，明确选择下列10份TextAsset。它们的原对象合计19,612,124字节，实际载荷合计{sum(t['payload_bytes'] for t in targets):,}字节。没有批量解码其余490份。本次{index_rows:,}行全部通过容器校验；加上此前五表，累计164,053行容器校验，其中新增{grammar_rows:,}行完整行语法。

| 表 | 载荷字节 | 行数 |
| --- | ---: | ---: |
{rows}

来源CAB：`{scope['source_cab']}`，SHA256 `{scope['source_cab_sha256']}`。周期掩码沿用此前冻结的575字节常量，未用新表重新拟合。每个源对象offset、载荷offset、原始/解后hash在`summary.json`；行偏移属于解码后DDBL，wire偏移属于各自归档载荷，均不是PE RVA。

## 新的键格式

AutoAnimationClip索引项是8字节bit键+4字节行长度；AutoAnimatorStates、AutoAnimTrackAnalysis以及BattleScriptConfig的BasicConfig使用长度前缀UTF-16键。此前`row_count*8`规则只适用32位键样本。初次四份解析失败已定位为键格式扩展，未改变既有五表解析器。

新解析器对32位、64位和UTF-16三种候选分别检查：索引区完整消费、键唯一、行长度求和精确到下表/EOF、每行开头重复原始键字节。只接受唯一候选。零offset目录保持无载荷状态；空表不虚构可推知键类型。

## 完整行语法

以下都是研究工具别名，原始字段名和消费者未恢复。32位槽保持原bit模式；浮点显示不自动带时间单位。

```text
text = u32 utf16_units + utf16le[utf16_units]
S = u8 nullable_flag; flag=1时为u32 count + text[count]，flag=0无载荷
AnimClipInfo = word64 key + word32[9] + byte + word32[5]  # 全部65字节
MaxStateMachineConf = text key + S + text + word16
AttackAnimInfo = text key + word32[9] + word32 + S
ConditionAttackAnimInfo = text key + text + text + word32[9] + word32 + S
AttackFxInfo = text key + text
```

| 子表 | 全部行 | 完整消费 |
| --- | ---: | ---: |
{grammar_table}

AutoAnimatorStates尾部最初试作两个可空标记，在1,046行失败；核实23,092行尾部均为固定2字节后，以不赋枚举含义的16位bit槽完整读取。该失败假设已否定。

## 动画编号和真实片段

74,752条AnimClipInfo键有74,286条与`animation_info_archive`外层字段1记录内层字段1整数精确吻合；101,657条这类归档记录均有字段2的真实动画名。466条生成表键未匹配，保留在`animation-id-joins.json`。这些键与原先三个Unity pathID都不相等，不把两者混用。

三份独立AnimationClip重新严格解析后，生成行word0与`m_MuscleClip.m_StopTime`的float32字节完全相同：female_saber_attack_heavy_02_recover为1.0000002384；male_ka_parry_02为1.5000001192；male_bow_dodge_back_double_soul_01为1.0。只证明这三个样本的对应，不能将片段终点当作攻击/闪避/振刀有效期。

另外38,697条已连接记录的生成word0与归档字段3位模式不同，不能略去这项差异或未经证据归因为量化/倍率/覆盖。完整正负结果与位置均保存。

## 攻击名称到命中/碰撞记录

AttackAnimInfo及ConditionAttackAnimInfo的文本向量共出现9,131次命中名，9,130次精确出现在`hit_group_data_archive`的字段2。唯一未匹配项是`male_mortar_attack_01_soul_01`引用`hit_male_mortar_attack_01_soul_01_straight_1`。

命中归档的字段1/2/3各9,272项：字段2名称的UTF8 CRC32与同ordinal字段1低32位全部吻合。保留ordinal、原始varint和字段3位置，未宣称恢复该读取器或通用hash算法。

3,970条AttackFxInfo字符串通过有界`ast.literal_eval`作数据解析，2,805行是单字典，1,165行是逗号分隔字典tuple，共6,566项，真实键为`hitId/high/low/far`。未用eval执行内容。hitId直接与命中名均不匹配；明确去掉前缀`fxattack/`后，6,566项全部与碰撞归档字段2精确匹配。

碰撞归档8,641条记录中，字段2名称CRC32与字段3低32位全部吻合，字段4命中名也全部出现在命中归档。其字段1各碰撞子消息的偏移、长度、hash已保存，形状与数值单位仍未知。high/low/far保留原字符串，不擅自解释成米、秒或判定范围。

本模块由此建立数据关联路径：生成攻击名 → 文本命中名 → 命中归档；生成特效hitId → 明确前缀变换 → 碰撞归档字段2 → 字段4命中名。运行时加载、条件选择、碰撞检测算法及网络确认仍缺消费者方法体。

## 反例、阴性结果与验证

集中30项通过：10份新表基线、5份旧表的逐行边界/hash兼容检查、三种键族的9个容器损坏反例、3种生成行的6个截断/尾随反例。另有3份真实AnimationClip对象的严格类型树与word0字节核验。报告为`validation.json`。

AutoAnimatorStates全部23,092个key与23,092个text0的UTF8 CRC32候选，都没有命中状态归档字段1低32位；不将这条阴性结果泛化为状态归档无关或服务端专用。BattleScriptConfig的BasicConfig可见回流剧本次数等玩法键，未取得可执行脚本源码。

## 复现与产物

```powershell
python -X utf8 tools/game-research/battle_catalog_probe.py --directory-only
python -X utf8 tools/game-research/battle_catalog_probe.py
python -X utf8 tools/game-research/analyze_battle_catalog.py
python -X utf8 tools/game-research/validate_battle_catalog.py
python -X utf8 tools/game-research/build_catalog_reference.py
```

使用本地Python3.12.14、UnityPy1.25.2及标准库。`raw/decoded/indices`、完整行索引、动画ID正负连接、攻击命中名连接、特效碰撞名连接、CRC候选失败和验证全部位于ignored `artifacts/game-research/battle-catalog/`。脚本固定CAB、旧解析器和575字节常量的指纹，输入变化即报错。

开发参考入口：[离线参考库](reference/index.html#entry=catalog-scope)。下一步沿真实hitId查AppRes资源路径、对应碰撞/特效对象和同版本Reader字段定义。核心动作执行函数、条件分支、精确判定窗口与服务器职责继续保留缺口。
"""
    (DOC / "battle-catalog.md").write_text(text, encoding="utf-8")
    print(json.dumps({"entries": len(entries), "new_container_rows": index_rows, "new_grammar_rows": grammar_rows}, ensure_ascii=False))


if __name__ == "__main__":
    main()
