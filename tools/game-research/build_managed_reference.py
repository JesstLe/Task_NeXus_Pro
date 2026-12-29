"""Publish restored managed-reference records and the parry-effect data chain."""
from pathlib import Path
import hashlib
import inspect
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/"artifacts/game-research"
OUT=ART/"managed-references"
DOC=ROOT/"docs/performance"
sys.path.insert(0,str(Path(__file__).parent))
from managed_reference_probe import parse_registry


def read(name):return json.loads((OUT/name).read_text(encoding="utf-8"))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def block(value,label):return {"language":"json","label":label,"sourceKind":"raw_excerpt","content":json.dumps(value,ensure_ascii=False,indent=2)}


def main():
    s,e,v=read("summary.json"),read("effect-archive.json"),read("validation.json")
    if not v["passed"] or v["validator_sha256"]!=sha(Path(__file__).with_name("validate_managed_references.py")):
        raise ValueError("Validation missing or stale")
    if s["probe_sha256"]!=sha(Path(__file__).with_name("managed_reference_probe.py")) or e["probe_sha256"]!=sha(Path(__file__).with_name("effect_archive_probe.py")):
        raise ValueError("Extraction/analysis changed")
    objects={r["class"]:r for r in s["records"]}
    trees={name:json.loads((ROOT/r["json_path"]).read_text(encoding="utf-8")) for name,r in objects.items()}
    def obj_evidence(name):
        r=objects[name]
        return [{"path":r["cab"],"sha256":s["cab_sha256"],"offset":hex(r["cab_offset"]),"detail":f"真实{name}，pathID={r['path_id']}，{r['bytes']}字节，对象raw SHA256={r['object_sha256']}；offset是CAB偏移，不是PE RVA。"},
                {"path":r["json_path"],"sha256":sha(ROOT/r["json_path"]),"detail":"字段和v1引用注册表完整恢复；旧失败快照仍保留。"}]
    archive_evidence=[{"path":"artifacts/game-research/managed-references/game_effect_table_set_archive.bytes","sha256":e["payload_sha256"],"detail":f"503526字节真实TextAsset载荷；原CAB payload offset={hex(e['payload_cab_offset'])}。wire位置属于此载荷。"},
                      {"path":e["source_cab"],"sha256":e["source_cab_sha256"],"offset":hex(e["object_cab_offset"]),"detail":f"TextAsset pathID={e['path_id']}；不是加载游戏程序集。"}]
    official={"title":"Unity官方TextDumper：v1 registry读取循环与Terminus","url":"https://github.com/Unity-Technologies/UnityDataTools/blob/main/TextDumper/TextDumperTool.cs"}
    issue={"title":"UnityPy上游问题347：v1 registry只读首项的不足","url":"https://github.com/K0lb3/UnityPy/issues/347"}
    common={"module":"命中表现与托管引用","sources":[{"title":"托管引用与振刀表现数据链报告","url":"../managed-references.md"}]}
    entries=[{**common,"id":"managed-registry-v1","title":"ManagedReferencesRegistry v1：补齐3个真实配置读取","kind":"format","status":"observed",
              "summary":"此前3个内嵌schema对象因只读首项而不足528/21584/2284字节。新增独立有界解析器读取类型三元组、StringPrimaryKey.value和精确Terminus，3个对象全部消费到原始末尾，共56条注册记录、58处引用字段；保留空类型、空字符串和字符串0的区别。",
              "code":[{"language":"python","label":"本项目的实际有界v1解析器；不是游戏反编译方法，也未修改UnityPy","sourceKind":"project_source","content":inspect.getsource(parse_registry)},
                       block([{k:r[k] for k in ("class","path_id","cab_offset","bytes","prefix_bytes","reference_count","exact_object_end")} for r in s["records"]],"3个真实对象的原字节边界与完整消费")],
              "evidence":obj_evidence("ShockEffectConfig")+obj_evidence("ChainAimConfig")+obj_evidence("HitExtraVisualConfig"),
              "relations":[{"label":"振刀表现配置","target":"shock-effect-config"},{"label":"命中表现结果","target":"hit-extra-visual-config"},{"label":"飞索配置","target":"chain-aim-config"}],
              "sources":common["sources"]+[official,issue],
              "unknowns":["仅支持真实观察到的StringPrimaryKey v1字段布局及空类型记录，未声称支持任意托管类或v2/v3。","前缀由未修改的UnityPy类型树读取，注册表自行解析；没有执行或加载游戏DLL。","托管引用数组索引是文件内部数据，不能当作函数地址、时间或网络ID。"]}]
    shock=trees["ShockEffectConfig"];shock_record=objects["ShockEffectConfig"]
    entries.append({**common,"id":"shock-effect-config","title":"ShockEffectConfig：5个振刀红光ID与StringPrimaryKey","kind":"type_reference","status":"observed",
                    "signature":"ShockEffectConfig / StringPrimaryKey — 真实MonoScript身份及内嵌字段；执行方法未知",
                    "summary":"shockEffectList保存Id=1000..1004、Comment与ShockFx托管引用。5个引用分别恢复为通用振刀红光3、通用跳跃、双节棍、双节棍跳跃和大佛红光键；shockMatAnimList为空。现在取得真实数据映射，仍没有启用或判定方法。",
                    "code":[block(shock,"528字节对象的完整解析；references.entries索引与ShockFx.id对应"),
                             {"language":"text","label":"ShockEffectConfig真实内嵌schema；包含duration/timeMode字段但对应列表为空","sourceKind":"raw_excerpt","content":(ROOT/shock_record["schema_path"]).read_text(encoding="utf-8")}],
                    "evidence":obj_evidence("ShockEffectConfig"),
                    "relations":[{"label":"5条动作的参数关联","target":"shock-action-data-chain"},{"label":"特效键到路径","target":"effect-key-path-archive"}],
                    "unknowns":["红光表现配置不等于振刀成功、可振刀、无敌或碰撞激活条件。","类型树中的duration/timeMode没有本对象的非空实例，不能从字段名补造时间值或单位。"]})
    hit=trees["HitExtraVisualConfig"];links={l["field_path"]:l for l in objects["HitExtraVisualConfig"]["links"]}
    hit_rows=[{**r,"restored_hitFx":links[f"hitExtraVisualDatas[{i}].hitFx"]["value"],"registry_empty_type":links[f"hitExtraVisualDatas[{i}].hitFx"]["empty_type"]} for i,r in enumerate(hit["hitExtraVisualDatas"])]
    entries.append({**common,"id":"hit-extra-visual-config","title":"HitExtraVisualConfig：命中结果到效果、声音及震屏参数","kind":"type_reference","status":"observed",
                    "summary":"18条hitExtraVisualDatas、1条commonHitReactionParams和1条HitShakeCameraParams完整恢复。hitResult=10的实际hitFx键为attack_parry，12/13对应attack_bounce；这些是表现配置中的具名字段和值，不把它们直接提升为成功判定枚举或执行函数。",
                    "code":[block(hit_rows,"全部18条原始结果/表现数据及已解析引用"),block({"commonHitReactionParams":hit["commonHitReactionParams"],"HitShakeCameraParams":hit["HitShakeCameraParams"],"references":hit["references"]},"公共受击、震屏及17条注册记录；空类型、空字符串和0分开保留")],
                    "evidence":obj_evidence("HitExtraVisualConfig"),"relations":[{"label":"表现键实际路径","target":"effect-key-path-archive"},{"label":"声音入口反汇编","target":"audio-postevent-chain"},{"label":"窗口证据缺口","target":"combat-window-evidence-gap"}],
                    "unknowns":["消费者如何得到hitResult、选择visualType、处理空/0引用及本地/远端声音，仍缺代码证据。","rDuration=0.10000000149011612是震屏参数值，不能解释为振刀或受击判定窗口。","attack_parry字符串存在不能独立证明hitResult=10的完整游戏枚举定义。"]})
    aim=trees["ChainAimConfig"];aim_scalar={k:v for k,v in aim.items() if k not in ("references","ChainAttachInfoList","ChainAttachPlayerInfoList")}
    entries.append({**common,"id":"chain-aim-config","title":"ChainAimConfig：瞄准与飞索命中反馈的真实数据","kind":"type_reference","status":"observed",
                    "summary":"21584字节chain_aim_config对象现已完整读取；34个托管引用全部指向有效注册下标。AimLockDuration、AimBLockDuration、锁定半径/距离、曲线、风障反馈、材质反馈及普通/爆头血效字段保留原名和值；未恢复瞄准/锁定更新方法。",
                    "code":[block(aim_scalar,"实际标量、曲线、风障反馈；没有推定单位"),block(objects["ChainAimConfig"]["links"],"34处具名字段路径、注册索引及值")],
                    "evidence":obj_evidence("ChainAimConfig"),"relations":[{"label":"链箭真实对象","target":"projectile-agent-types"},{"label":"Sweep引用","target":"projectile-sweep-gap"},{"label":"血效键归档","target":"effect-key-path-archive"}],
                    "unknowns":["字段名中的Duration不提供时钟、秒/帧、倍率或实际分支证据；不能据此给出输入触发或有效窗口。","风障字段和声音名只描述静态反馈，不能替代反弹条件、碰撞算法或服务器裁决代码。"]})
    selected=e["restored_key_matches"]
    entries.append({**common,"id":"effect-key-path-archive","title":"GameEffectTableSet：2378条键与路径的真实载荷","kind":"data_relation","status":"inferred",
                    "summary":"定向提取已有CAB中503526字节game_effect_table_set_archive。2378条记录的键结构均为f1.f100.f1 UTF-8字串；20个恢复键匹配成功，空字符串和0未匹配。按显式前缀/大小写/后缀规则，2374条路径在AppRes索引找到，4条缺失原因原样保留。",
                    "code":[block({"record_count":e["record_count"],"restored_key_count":e["restored_key_count"],"matched_restored_keys":e["matched_restored_keys"],"unmatched_restored_keys":e["unmatched_restored_keys"],"stats":e["stats"]},"所有记录、正负连接和规则分别记账"),
                             block([{k:r[k] for k in ("key","key_value_offset","literal_path","path_value_offset","record_value_offset","record_sha256","resource_row","index_path_match")} for r in selected],"20个具名键到路径、资源行和AppRes偏移；未把索引当作已读预制体")],
                    "evidence":archive_evidence+[{"path":"artifacts/game-research/managed-references/effect-archive.json","sha256":sha(OUT/"effect-archive.json"),"detail":"全量2378个记录及20个目标原始hex；f100业务类型解释来自对应，不是生成Reader。"}],
                    "relations":[{"label":"振刀配置到动作","target":"shock-action-data-chain"},{"label":"命中表现原字段","target":"hit-extra-visual-config"},{"label":"后续5个真实效果预制体","target":"parry-effect-scope"},{"label":"架刀/拼刀原始备注","target":"effect-parry-remarks"}],
                    "researchNotes":["另两份显式DDBL表ActorEffectConfig/LHYHResourceConfig合计28705行容器完整；没有把它们算成逐列业务schema恢复。","22个注册值与这两份表的主键直接匹配均为0；随后由特效归档路径连接LHYHResourceConfig_Effect，2378条中仅484条路径键精确匹配，不补造其余1894条。","AppRes缺失4条包含2个空路径和2个非空路径；缺失原因尚未证实。"],
                    "unknowns":["效果记录的匿名字段3/4/5/6尚未取得具名schema、单位及消费者；后续对f3.f11的真实中文备注另有观察。","本条保留第七阶段20个目标键的索引范围；后续已按其中7个键解析5个实际预制体，见parry-effect-scope，其余目标没有自动算作完成。"]})
    shock_links={l["index"]:l["value"] for l in shock_record["links"]}
    action_rows=[]
    for r in e["action_logic_3631144_candidates"]:
        f={x["name"]:x["value"] for x in r["fields"]};rid=f["word_vector0"][0];key=shock_links[rid-1000];effect_row=next(q for q in selected if q["key"]==key)
        action_rows.append({"action_id":r["id"],"label":f["text0"],"logic_id_candidate":f["logic_id_candidate"],"word_vector0":f["word_vector0"],
                            "shock_config_id":rid,"ShockFx_reference_value":key,"archive_literal_path":effect_row["literal_path"],"decoded_action_offset":r["decoded_offset"],"row_sha256":r["row_sha256"]})
    entries.append({**common,"id":"shock-action-data-chain","title":"5条振刀红光动作：参数、具名配置与资源路径关联","kind":"data_relation","status":"inferred",
                    "summary":"BattleAction中Logic候选3631144恰有5条动作，word_vector0分别为1000、1002、1001、1003、1004，均与ShockEffectConfig.Id对应。文本、地面/跳跃/武器分支、托管键和特效路径形成一致数据链；尚未取得动作消费者，不能称为完整调用链。",
                    "code":[block(action_rows,"全部5条真实动作及候选配置关联；word_vector0是研究字段别名"),block(e["action_logic_3631144_candidates"],"完整动作字段、解码偏移及原始hex；便于复核参数位置")],
                    "evidence":obj_evidence("ShockEffectConfig")+archive_evidence+[{"path":"artifacts/game-research/xls-format/decoded/BattleAction.ddbl","sha256":e["action_source_sha256"],"detail":"动作记录offset属于此decoded DDBL；实际Reader和3631144执行方法未恢复。"}],
                    "relations":[{"label":"真实ShockEffectConfig","target":"shock-effect-config"},{"label":"原有动作ID阴性结果","target":"action-links-scope"},{"label":"实际时窗缺口","target":"combat-window-evidence-gap"}],
                    "unknowns":["标签及参数同值不能证明调用、执行先后、触发时机或条件；记录状态为关联推断。","同一路径可供地面与跳跃配置使用，效果路径相同不证明全部参数或时序相同。","红光出现、振刀允许触发、振刀成功及无敌是不同事件，尚不能合并成一个时间窗口。"]})
    (DOC/"reference/entries-managed-references.json").write_text(json.dumps(entries,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    row_text="\n".join(f"| {r['action_id']} | {r['label']} | {r['shock_config_id']} | `{r['ShockFx_reference_value']}` | `{r['archive_literal_path']}` |" for r in action_rows)
    report=f"""# 托管引用恢复与振刀表现数据链

更新于2026-10-23，第七阶段。全部输入来自先前已解CAB，未启动游戏、执行游戏DLL或改写安装目录。没有把表现配置当作判定算法。

## 三个早期读取失败对象的原因和修复

早期structured-probe保留三个完整性失败：ShockEffectConfig预计528字节只读192，ChainAimConfig预计21584字节只读19400，HitExtraVisualConfig预计2284字节只读1256。原始内嵌schema均含ManagedReferencesRegistry version=1；现用UnityPy 1.25.2只读取schema列出的第一条ReferencedObject，之后实际还有同格式重复记录。

本项目新增独立有界解析器，逐条读取实际类型三元组与StringPrimaryKey.value，直到完整Terminus标记，严格验证UTF-8、长度、四字节零填充、条数上限和对象EOF。类型格式有Unity官方TextDumper读取循环与终止条件的支持；解析器没有复制成游戏方法，也没有修改局部UnityPy依赖。[Unity官方源码](https://github.com/Unity-Technologies/UnityDataTools/blob/main/TextDumper/TextDumperTool.cs)；[UnityPy上游问题347](https://github.com/K0lb3/UnityPy/issues/347)。

3个对象现均消费到原始末尾：注册条数分别5、34、17，共56条；实际引用字段分别5、34、19，共58处。空类型记录没有value字节，仍占下标；空字符串、字符串“0”和空类型分开保存，不擅自归并。仅支持这些真实观察到的v1 StringPrimaryKey布局，不推广任意托管类或v2/v3。旧失败快照保持原样，新证据在managed-references目录单独保存。

## 振刀红光配置与动作数据

ShockEffectConfig.shockEffectList有5行，Id=1000..1004，Comment为空，ShockFx.id依次0..4，shockMatAnimList为空。类型树中的duration/timeMode字段没有非空本地实例，不补造持续时间。

对全部13075条BattleAction_Action按已验证字节语法读取，同一Logic候选3631144恰有下列5条，word_vector0的单元素与5个ShockEffectConfig.Id一致：

| Action ID | 静态标签 | 配置ID候选 | 实际托管键 | 归档中的路径 |
| --- | --- | --- | --- | --- |
{row_text}

表中word_vector0和logic_id_candidate是研究别名，尚未恢复原列定义与执行方法。文本、分支与参数形成一致数据关联，状态为推断；不能升级成已恢复调用链。红光显示、可触发振刀、成功振刀和无敌的时点仍需实际消费者，不能互相替代。

## 特效键到资源索引

定向提取已有CAB内game_effect_table_set_archive，载荷503526字节、2378条记录，所有键的结构为记录f1.f100.f1的UTF-8文本。22个非空类型引用值中20个在归档精确找到；空字符串和字符串“0”未找到。全部20个目标都有资源路径索引，包括attack_parry→public/fx_battle_parry_001、attack_bounce→public/fx_battle_parry_002及上述5个红光键。

对全部2378条路径采用显式规则“assets/res/effect/ + casefold(路径 + .prefab)”得到2374条AppRes命中；4条未匹配保留，包括FadeIn/FadeOut的空路径与两个非空路径。资源路径命中不表示已经读出预制体或恢复其粒子/着色器行为。后续第八阶段已按其中7个键解析5个实际预制体，见[效果对象报告](parry-effects.md)，其余目标仍不自动计为完成。记录匿名字段3/4/5/6仍保留原wire与原始hex，不按数值猜时间；后续f3.f11的“架刀/拼刀”备注也另行记录。

另定向恢复ActorEffectConfig和LHYHResourceConfig共28705行DDBL容器。22个托管值直接与两表主键比较均为0；继续通过归档的字面路径，仅484条记录与LHYHResourceConfig_Effect的路径主键精确对应，1894条未对应，没有将此缺口抹平。这两份表没有新增完整逐列业务语法。主线累计17份DDBL表192758行容器证据，原有134092行完整字节语法数量未增加。

## 命中反馈与飞索配置

HitExtraVisualConfig含18条hitExtraVisualDatas、1条commonHitReactionParams、1条HitShakeCameraParams。hitResult=10实际引用attack_parry，12/13引用attack_bounce；15等分支含具名声音、visualType、applyTargetPos和offset。它们是表现选择的静态数据，不等于完整成功判定枚举。震屏rDuration=0.10000000149011612也不是振刀窗口。全部原字段、引用和对象偏移见JSON与开发参考。

ChainAimConfig含锁定Duration/半径/距离/曲线、风障反馈、材质反馈及普通/爆头血效。34个引用全部解析，blood_spike等真实键已连接特效路径。字段名没有证明时钟、秒/帧、运行时锁定分支、反弹算法或服务器权威性。

## 集中验证与复现

3个实际注册表逐条重新编码后与原始注册表段逐字节相等；独立按二进制字段重读5组Shock ID/引用下标；5个效果路径连接核验；16个合成边界案例通过，覆盖截断、错误版本、未知类型、非法UTF-8、非零填充、缺失终止、尾部字节、条数上限及越界引用。合成测试只验证研究工具，不是游戏行为证据。完整结果为validation.json。

```powershell
python -X utf8 tools/game-research/managed_reference_probe.py
python -X utf8 tools/game-research/effect_key_probe.py
python -X utf8 tools/game-research/effect_archive_probe.py
python -X utf8 tools/game-research/validate_managed_references.py
python -X utf8 tools/game-research/build_managed_reference.py
```

派生数据在ignored artifacts/game-research/managed-references。summary.json记录源CAB与原对象hash/offset、字段跨度、引用索引；各类JSON/raw.bin/schema分别保留；effect-archive.json保存全量键/路径和目标原字节。开发入口：[振刀表现配置](reference/index.html#entry=shock-effect-config)、[动作关联](reference/index.html#entry=shock-action-data-chain)。下一步可沿2374个明确资源路径点名后续实际效果对象，或继续寻找动作/命中消费者；核心执行、窗口与网络裁决仍未恢复。
"""
    (DOC/"managed-references.md").write_text(report,encoding="utf-8")
    print(json.dumps({"entries":len(entries),"restored_objects":s["restored_objects"],"reference_entries":s["full_registry_entries"],"action_candidates":len(action_rows)}))


if __name__=="__main__":main()
