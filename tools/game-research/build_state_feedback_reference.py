"""Publish field-addressed feedback and motion correction data, with gaps."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/game-research"
OUT = ART / "state-feedback"
DOC = ROOT / "docs/performance"
TOOLS = Path(__file__).parent


def read(name):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def block(value, label):
    return {"language": "json", "label": label, "sourceKind": "raw_excerpt", "content": json.dumps(value, ensure_ascii=False, indent=2)}


def evidence(name, detail):
    path = OUT / name
    return {"path": str(path.relative_to(ROOT)), "sha256": sha(path), "detail": detail}


def main():
    s, v = read("summary.json"), read("validation.json")
    if not v["passed"] or v["validator_sha256"] != sha(TOOLS / "validate_state_feedback.py") or s["probe_sha256"] != sha(TOOLS / "state_feedback_probe.py"):
        raise ValueError("Validation missing or stale")
    for name, expected in v["outputs_sha256"].items():
        if sha(OUT / name) != expected:
            raise ValueError("Validated output changed: " + name)
    native = read("native-objects.json")
    by_class = {r["class"]: r for r in native}
    native_ev = [{"path": r["source"], "sha256": r["source_sha256"], "offset": hex(r["cab_offset"]),
                  "detail": f"实际{r['class']} pathID={r['path_id']}，{r['bytes']}字节，object SHA256={r['object_sha256']}；字段相对位置加该CAB offset即为CAB字段地址。"} for r in native]
    common = {"module": "状态反馈与运动校正", "sources": [{"title": "状态反馈、字段原位和运动校正报告", "url": "../state-feedback.md"}]}
    scope = {k: s[k] for k in ("objects", "leaf_field_traces", "set_link_counts", "known_set_member_counts", "effect_references", "different_effect_keys", "effect_archive_matches", "sound_events", "input_feedback_joins")}
    entries = [{**common, "id": "state-feedback-scope", "title": "状态反馈和运动校正：4个原生配置、12337处字段原位", "kind": "research_map", "status": "observed",
                "summary": "完整复读StateSetSound/Effect/Visual和MotionWarpingRuntimeData四个真实对象，并按实际内嵌类型树定位12337处标量/字符串原字节。两个声音集合连接226/8状态，一个非零效果集合连接55状态；32次效果名引用全匹配效果归档。Visual的两个值未匹配，15个效果setId为0，缺口原样保留。",
                "code": [block(scope, "真实对象、字段原位及各自关联范围"),
                         {"language": "python", "label": "本项目字段追踪器，按原内嵌类型树读取；不是游戏方法", "sourceKind": "project_source", "content": (TOOLS / "typetree_trace.py").read_text(encoding="utf-8")}],
                "evidence": native_ev + [evidence("native-objects.json", "完整实际树、12337字段路径/type/offset/hex及数组count原位"), evidence("validation.json", "4原对象复读、全部字段位、原关系和CLI集中核验")],
                "relations": [{"label": "输入缓存到声音配置", "target": "state-feedback-sound-chain"}, {"label": "效果集合与资源", "target": "state-feedback-effect-links"}, {"label": "Visual未匹配项", "target": "state-feedback-visual-gap"}, {"label": "运动校正矩阵", "target": "motion-warp-data"}],
                "unknowns": ["类型树/数据引用不等于消费者执行或状态变化触发。", "字段值、时间名、事件名及运动区间均不自动提供攻击/无敌/振刀窗口。"]}]
    sets = read("set-links.json")
    sounds = read("sound-links.json")
    sound_obj = by_class["StateSetSoundConfig"]
    sound_sets = [r for r in sets if r["class"] == "StateSetSoundConfig"]
    compact_sets = [{k: val for k, val in r.items() if k not in ("state_hashes", "named_states", "direct_motion_names")} | {"state_count": len(r["state_hashes"]), "motion_samples": r["direct_motion_names"][:8]} for r in sound_sets]
    entries.append({**common, "id": "state-feedback-sound-chain", "title": "两个滑铲缓存状态 → 8状态声音集合 → move_scuff_long", "kind": "data_relation", "status": "inferred",
                    "summary": "CrossStateInputCache的item0/1 StateFrom=3372505573/1275979626，都是声音集合1698899533的8个成员之一；其配置事件名move_scuff_long按已核对的短ASCII原生哈希模型得到2122520017。另一个集合1228661203含226状态，事件gman_saw_attack_charge_idle_02得到2086396862，并保留ConditionType/TriggerWeaponType=114等条件，未简化为通用触发规则。",
                    "code": [block(read("input-feedback-links.json"), "两个真实缓存字段与原状态成员关系连接；不是调用边"), block(compact_sets, "两个集合的原值、数量和实际动画名样本"),
                             block(sounds, "两条完整声音配置与32位名称ID模型结果"),
                             block([x for x in sound_obj["trace"] if x["path"].endswith("SoundParam.eventName")], "事件名称的对象相对原位置；加CAB对象offset可定位字符串字段")],
                    "evidence": [e for e in native_ev if "StateSetSoundConfig" in e["detail"]] + [evidence("set-links.json", "两个集合全成员与实际动画/名字"), evidence("input-feedback-links.json", "两个缓存状态的交集"), evidence("sound-links.json", "实际声音字段与有边界的名称ID结果")],
                    "relations": [{"label": "缓存State/Tag字段", "target": "input-state-guard-links"}, {"label": "原生GetIDFromString反汇编", "target": "audio-string-id"}, {"label": "PostEvent后续局部链", "target": "audio-postevent-chain"}, {"label": "原声音配置研究", "target": "audio-state-sounds"}],
                    "unknowns": ["状态成员关系与配置同值不能证明声音在进入/退出时触发，也不能证明缓存消费先后。", "事件ID来自已有短ASCII模型及原生片段字节核验，当前没有运行PostEvent、查证bank加载或设备输出。", "FadeOutTime、VoxelSwitchTickInternal及条件枚举原样保留，实际单位、过滤逻辑与调度函数尚未连接。"]})
    effects = read("effect-links.json")
    effect_obj = by_class["StateSetEffectConfig"]
    underwater = next(r for r in sets if r["class"] == "StateSetEffectConfig" and r["known_set"])
    underwater_fx = next(r for r in effects if r["set_id"] != 0)
    effect_summary = [{"item": i, "id": r["id"], "condition": r["condition"], "setId": r["setId"], "weaponSkinList": r["weaponSkinList"],
                       "effect_count": len(r["effectConfigs"]), "mat_animation_count": len(r["matAnimConfigs"]), "render_hide_count": len(r["renderHideConfigs"])} for i, r in enumerate(effect_obj["tree"]["stateSetEvent"])]
    entries.append({**common, "id": "state-feedback-effect-links", "title": "效果配置16项：32次资源连接与55状态水下集合", "kind": "data_relation", "status": "inferred",
                    "summary": "StateSetEffectConfig共16项。前15项setId=0，包含武器外观列表、材质动画和隐藏参数，不能硬接集合；末项setId=1060969106匹配55个水下状态，fxName水下通用气泡特效精确匹配归档键及underwater路径。全部32次fxName引用（26个不同键）都匹配效果归档；30项wrappedAnimName和实际延迟字段分别保留。",
                    "code": [block(effect_summary, "完整16项身份/条件/分组；id不作为跨配置类的全局ID"),
                             block({"set": underwater, "effect": underwater_fx}, "水下实际集合全55成员、动画名字与精确效果记录"),
                             block(effect_obj["tree"]["stateSetEvent"][:2], "前两项实际皮肤/材质/隐藏字段，setId=0含义未知，不当作已启用"),
                             block([{ "item": r["item"], "fxName": r["config"]["fxName"], "literal_path": r["archive"]["literal_path"], "record_value_offset": r["archive"]["record_value_offset"]} for r in effects], "32条实际资源连接；两个手部键可能同路径，不强制一对一")],
                    "evidence": [e for e in native_ev if "StateSetEffectConfig" in e["detail"]] + [evidence("effect-links.json", "32条完整config与原效果归档记录/offset/hash"), evidence("set-links.json", "非零集合与原始55状态关系独立核对")],
                    "relations": [{"label": "效果归档与原表现数据链", "target": "shock-action-data-chain"}, {"label": "全量状态/标签名称", "target": "animation-state-tag-names"}],
                    "unknowns": ["setId=0、condition、weaponTagStatus及playType枚举的消费者/启用逻辑仍未知。", "wrappedAnimName不等于fxName，材质动画读取与呈现函数未恢复；delayTime/hideTime不改称战斗有效窗口。", "配置ID1000等值按类型命名空间记录，不因其他配置出现相同数字就自动关联。", "本轮连接的是效果归档原位及索引路径，没有为32项新解包预制体或验证粒子播放。"]})
    visual = by_class["StateSetVisualConfig"]
    entries.append({**common, "id": "state-feedback-visual-gap", "title": "Visual配置两个stateSet未匹配：保留原字段与缺口", "kind": "research_gap", "status": "unknown",
                    "summary": "实际StateSetVisualConfig有两项stateSet：167044934与-144039886（low32=4150927410），均不在2327个已重建集合定义中。字段实际是motRadiusScaler、sepRadiusScaler、sepDisScaler、simWeightScaler，不能仅凭类名解释为渲染效果、碰撞半径或可用性能开关。",
                    "code": [block(visual["tree"], "完整实际Visual配置；无猜测的集合映射"), block([r for r in sets if r["class"] == "StateSetVisualConfig"], "两个非零未匹配项均保持known_set=false、state_hashes=null")],
                    "evidence": [e for e in native_ev if "StateSetVisualConfig" in e["detail"]] + [evidence("set-links.json", "非零值与原集合定义全量比较，无强行补齐")],
                    "relations": [{"label": "已取得的集合原始定义", "target": "state-set-reconstruction"}, {"label": "完整对象与字节地址", "target": "state-feedback-scope"}],
                    "unknowns": ["可能的其他数据域、生成版本、加载开关和实际消费者均未确认；不选择其中一种当作结论。", "Scalar字段的对象、坐标、单位及应用公式尚未恢复，不拿静态值实施游戏调参。"]})
    warps, groups = read("motion-warp-links.json"), read("motion-warp-groups.json")
    selected = [r for r in warps if r["animation"]["name"] == "male_unarmed_ceiling_dodge_front_01"]
    warp_obj = by_class["MotionWarpingRuntimeData"]
    item = selected[0]["item"]
    entries.append({**common, "id": "motion-warp-data", "title": "运动校正数据：178个动画 × 6个bodySize的完整1068记录", "kind": "data_relation", "status": "inferred",
                    "signature": "state_feedback_probe.py --clip-name NAME [--body-size INT] — 本项目静态配置查询",
                    "summary": "1068条(clipHash,bodySize)键无重复，严格覆盖178动画×6种bodySize，64位ID均匹配动画字典非零字段组。每动画的startTime/endTime、totalRotationY、MatchBones在六种body间相同，totalOffset逐位均非全同，12组MatchBonePos有区别。命名含101 male、69 female、8 zombie；8个dodge均为ceiling_dodge，不能推广成地面闪避/振刀窗口。",
                    "code": [block(s["warp"], "完整矩阵、相等/不同字段及命名范围；关键字次数不冒充运行类型"), block(selected[:2], "同一ceiling dodge在两种bodySize的实际配置：运动区间单位及算法未确认"),
                             block([r for r in warp_obj["trace"] if r["path"].startswith(f"allData[{item}].")], "该实际记录的全部字段原位/原hex；clipHash以字符串保精度"),
                             {"language": "powershell", "label": "只读查询静态运动校正数据", "sourceKind": "project_source", "content": "python -X utf8 tools/game-research/state_feedback_probe.py --clip-name male_unarmed_ceiling_dodge_front_01 --body-size 90001"}, block(v["cli_cases"], "无body/指定body/不存在body三种CLI查询，分别6/1/0条")],
                    "evidence": [e for e in native_ev if "MotionWarpingRuntimeData" in e["detail"]] + [evidence("motion-warp-links.json", "全1068个实际配置、int64原位和动画记录offset/hash"), evidence("motion-warp-groups.json", "178个完整六体型键组和逐字段等价核对")],
                    "relations": [{"label": "两组动画ID的原始区别", "target": "animation-id-domains"}, {"label": "另一个动态转换姿态配置", "target": "dynamic-transition-config-links"}, {"label": "状态转换匿名字段限制", "target": "transition-wire-fields"}],
                    "unknowns": ["startTime/endTime是运动校正配置名，未取得实际时间单位、消费公式或分支；不计算或宣称攻击/无敌/振刀窗口。", "bodySize编号、MatchBones整数、位置/旋转坐标空间和单位未命名；不从近似差值补造体型缩放公式。", "名称主要涉及wall/beam/climb，8个ceiling dodge是特定命名样本；178动画不是全游戏动作。", "配置与动态转换各自有原字段，尚未证明两者的调用顺序、混合算法或联网确认关系。"]})
    (DOC / "reference/entries-state-feedback.json").write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report = """# 状态反馈、字段原位和运动校正配置

更新于2026-10-23，第十四阶段。复用4个实际配置对象、状态集合、动画字典及效果归档；不新增游戏资源解包，不启动游戏或执行游戏DLL。本批取得更具体的静态引用和原字节位置，未恢复配置消费者或准确战斗窗口。

## 原生对象和字段地址

同一CAB-51bb9f485c2ef7121c1548b6fc4e670b，SHA256=f6e06ef65ff07cf78b1e87c14a6661edfa18227047bb4a6f12fdfbcc66c0a17d，4个实际对象：

| 类型 | pathID | CAB offset | 字节 |
| --- | --- | --- | --- |
| StateSetSoundConfig | 2197781511685136223 | 0x15bb58 | 296 |
| StateSetEffectConfig | 7477043277082411637 | 0x15ac60 | 3828 |
| StateSetVisualConfig | -876540322546143694 | 0x15bc80 | 96 |
| MotionWarpingRuntimeData | 8562471871579344345 | 0x19d698 | 56080 |

typetree_trace.py使用实际内嵌类型树遍历普通结构/数组，标量和字符串调用已安装解析器；不修改库或补造schema。12337处叶字段和所有数组count覆盖原对象全部字节，独立struct/UTF-8复读通过，与严格完整类型树相等。原类型、路径、相对offset/end、hex和值保留在native-objects.json；路径写法是项目地址记号，不冒充C#原签名。

字段CAB地址=对象CAB offset+object_relative_offset，不是PE RVA。例如两个SoundParam.eventName字段相对对象92和184，包含字符串长度与对齐；内容本身在长度前缀后4字节。64位pathID/clipHash均以字符串保存。

## 输入缓存状态与声音集合

跨状态缓存item0/1的StateFrom低32位3372505573/1275979626，都属于集合1698899533。该集合全部8个状态对应common_sprint_slide及slide_in系列实际动画名，声音配置事件move_scuff_long；这是缓存字段→集合成员→配置事件的数据关系，没有证明缓存处理调用声音，也没有证明进入/退出的执行顺序。

另一个声音集合1228661203有226个状态，事件gman_saw_attack_charge_idle_02，实际SoundConditions保留ConditionType=2、TriggerWeaponType=114等字段。不能简化为226个状态都无条件播放锯类声音。两个集合的完整成员从anim_state_set_archive原状态到集合关系独立核对，与重建结果完全相等。

事件名按已有AkSoundEngine短ASCII哈希模型得到2086396862与2122520017。原GetIDFromString片段RVA=0x76de0、file offset=0x761e0及完整DLL指纹再次核对；没有加载或调用DLL。该32位名称算法与仍未知的64位动画ID函数分开处理。未验证bank加载、PostEvent实际调用、混音队列或设备输出。

两条完整声音配置保留FadeOutTime=0/0.5、VoxelSwitchTickInternal约0.3、switchGroup=material_general、switchParam=ice及SupportTickVoxelSwitches中的shuiyin等实际值。枚举、单位、状态过滤和消费逻辑仍未知；不把FadeOutTime改称可操作时长或延迟收益。

## 效果配置及55状态水下集合

StateSetEffectConfig有16项，id=1000..1015。前15项setId=0，实际含weaponSkinList、condition/weaponTagStatus、粒子/材质动画和隐藏参数；当前集合定义没有0，不给零值虚构集合或启用条件。末项setId=1060969106精确对应55个水下状态，fxName水下通用气泡特效对应归档键，路径battle/_common/underwater/fx_sw_underwater_fast_up_dodge_qipao04。

16项共32次fxName引用、26个不同键，全部匹配效果归档。每条归档原记录hash、键与路径字符串偏移、原CAB payload切片独立复核。左右手不同键可能指向同一路径，未强制一对一。另有30个matAnimConfigs、10个不同wrappedAnimName，和实际renderHideConfigs分别保留，没有把材质动画名当粒子键，也没有在本轮解析全部材质动画消费者。

delayTime、duration、hideTime及timeMode是原字段和值，尚无完整读取/更新函数。特效播放延迟、材质隐藏与碰撞/振刀判定属于不同证据问题。id按配置类记录，不因其他类也出现1000就认定同一个全局对象。

## Visual的两个未匹配项

StateSetVisualConfig的stateSet=167044934及-144039886（low32=4150927410）均未匹配2327个已恢复集合定义；输出保留known_set=false、state_hashes=null。它们也没有因字段名包含StateSet就被强行解释为已知集合。

实际参数是motRadiusScaler、sepRadiusScaler、sepDisScaler、simWeightScaler。没有消费者时，不仅凭Visual类名解释成渲染特效、碰撞半径、移动避让公式或性能选项；其他数据域、生成版本或加载状态等原因仍未知。

## 运动校正的完整矩阵和实际范围

MotionWarpingRuntimeData共1068个无重复(clipHash,bodySize)键，严格覆盖178个动画×6个bodySize：90001/90005/90006/91001/91002/91004各178条。所有64位clipHash原位都匹配动画字典非零字段组，未和flat直接/混合引用ID组混用。

178组中，startTime、endTime、totalRotationY、MatchBones在六个bodySize间全部相等；totalOffset每组都非逐位全同，不能把微小float差异直接解释为显著体型行为。12组MatchBonePos不同；72条记录具有非空MatchBones，整数骨骼编号及坐标空间未取得正式定义。

原动画名字分布为male 101、female 69、zombie 8。关键字attack/shock/parry/hurt都为0；8个dodge均为male/female_unarmed_ceiling_dodge四方向命名。wall/beam/climb等名字提供定位线索，但不是已确认运行类别或通用动作覆盖。

例如male_unarmed_ceiling_dodge_front_01、bodySize=90001配置startTime=0.25、endTime约0.58000004，以及totalOffset和MatchBonePos。这里只记录运动校正区间，没有推导0.33秒可操作/无敌期，也没有把其推广为地面闪避。全批startTime最小0、endTime最大约1.9616065；仅凭这些字段还不能认定秒、帧或归一化时间。

```powershell
python -X utf8 tools/game-research/state_feedback_probe.py --clip-name male_unarmed_ceiling_dodge_front_01
python -X utf8 tools/game-research/state_feedback_probe.py --clip-name male_unarmed_ceiling_dodge_front_01 --body-size 90001
```

同一名字不筛body得到6条，90001得到1条，查询本矩阵不存在的bodySize=1得到0条。只读保存快照，不读取内存或执行运动校正。零结果只表示此矩阵没有记录，不扩大为游戏不支持该body。

## 集中核验与复现

```powershell
python -X utf8 tools/game-research/state_feedback_probe.py
python -X utf8 tools/game-research/validate_state_feedback.py
python -X utf8 tools/game-research/build_state_feedback_reference.py
```

4个原对象完整树和12337字段原字节、3个集合226/8/55原成员、2个Visual未匹配与15个效果零值、32个效果原记录、原生声音getter片段、2个声音名模型、2条输入缓存成员连接、1068个运动配置及完整178×6矩阵通过集中核验。3项CLI分别6/1/0条，所有新JSON检查64位精度。配置与关系核验不等于实际播放、消费者分支、战斗窗口或性能收益。

全量派生输出在ignored artifacts/game-research/state-feedback：native-objects.json含完整树/schema/逐字段原位，set-links.json含全部集合成员及未匹配项，sound-links/effect-links/input-feedback-links含具名引用，motion-warp-links/groups含全部记录及六体型对照。summary/validation保留源指纹、依赖、计数、输出hash及限制。可检索入口：[状态反馈与运动校正](reference/index.html#entry=state-feedback-scope)，页面验收另见reference/README.md。

## 未恢复与下一步

需要实际消费者解释状态条件过滤、声音触发/重定向、效果与材质更新，以及运动校正的数据选择、坐标转换和应用公式。具名字段和原位置使定位更具体，但原生函数调用、准确攻击/闪避/振刀有效窗口和网络确认尚未恢复。全链路目标继续进行；真实游戏仍暂缓，软件交付ZIP不覆盖。
"""
    # Coordinates are generated from the actual objects rather than trusting
    # manually transcribed table values.
    for cls in ("StateSetSoundConfig", "StateSetEffectConfig", "StateSetVisualConfig", "MotionWarpingRuntimeData"):
        obj = by_class[cls]
        rows = report.splitlines()
        for i, line in enumerate(rows):
            if line.startswith("| " + cls + " |"):
                rows[i] = f"| {cls} | {obj['path_id']} | {hex(obj['cab_offset'])} | {obj['bytes']} |"
        report = "\n".join(rows) + "\n"
    (DOC / "state-feedback.md").write_text(report, encoding="utf-8")
    print(json.dumps({"entries": len(entries), "objects": 4, "fields": s["leaf_field_traces"], "warp_records": s["warp"]["records"]}))


if __name__ == "__main__":
    main()
