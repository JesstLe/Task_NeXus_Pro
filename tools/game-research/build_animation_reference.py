"""Publish verified SimpleAnimation references and qualified motion reconstruction."""
from pathlib import Path
from collections import Counter
import hashlib
import inspect
import json
from animation_codec import parse_stream, evaluate_stream
from action_probe import header_total_relation

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/game-research/collider-animation"
DOC = ROOT / "docs/performance"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def block(value, label):
    return {"language":"json","label":label,"sourceKind":"raw_excerpt","content":json.dumps(value,ensure_ascii=False,indent=2)}


def main():
    summary, clips, players, validation = [read(ART/name) for name in ("summary.json","clips.json","players.json","validation.json")]
    if summary["probe_sha256"] != sha(Path(__file__).with_name("collider_animation_probe.py")) or summary["codec_sha256"] != sha(Path(__file__).with_name("animation_codec.py")):
        raise ValueError("Saved animation analysis is stale")
    if not validation["passed"] or validation["script_sha256"] != sha(Path(__file__).with_name("validate_collider_animation.py")):
        raise ValueError("Validation missing or stale")
    if summary["unresolved_references"] or summary["clip_decode_errors"]:
        raise ValueError("Do not publish a closed reference chain with unresolved edges")
    evidence = [item for b in summary["source_bundles"] for item in [
        {"path":b["source"],"sha256":b["source_sha256"],"detail":"普通资源包；完整源指纹与索引MD5/块长度/零填充/EOF已核验。"},
        {"path":b["cab"],"sha256":b["cab_sha256"],"detail":"对象offset属于派生CAB；PPtr以CAB身份+pathID解析，不跨文件猜同一ID。"}]]
    saber = next(p for p in players if p["name"]=="fxattack_male_saber_shock_02")
    saber_ref = next(c for c in saber["clips"] if c["role"]=="m_Clip")
    sample = next(c for c in clips if c["object"]["sha256"]==saber_ref["clip"]["sha256"])
    motion = read(ROOT/sample["decoded_json"])
    times = [motion["start"], (motion["start"]+motion["stop"])/2, motion["stop"]]
    sampled = [{"clip_local_time":t,"scalar_values":[evaluate_stream(c,t) for c in motion["stream"]["channels"]]} for t in times]
    flags = {name:dict(Counter(str(p["tree"][name]) for p in players)) for name in ("m_need_use_v2","m_PlayAutomatically","m_AnimatePhysics","m_CullingMode","m_WrapMode")}
    codec_sources = [
        {"title":"AssetStudio AnimationClip原始实现：streamed/dense/constant数据布局","url":"https://github.com/Perfare/AssetStudio/blob/master/AssetStudio/Classes/AnimationClip.cs"},
        {"title":"AssetStudio ModelConverter原始实现：Transform绑定与相对路径hash","url":"https://github.com/Perfare/AssetStudio/blob/master/AssetStudioUtility/ModelConverter.cs"}]
    common = {"module":"碰撞动画与时间","sources":[{"title":"SimpleAnimation与碰撞轨道报告","url":"../collider-animation.md"}]}
    entries = [{**common,"id":"anim-simple-animation","title":"CollideCellAgent.anim → SimpleAnimation → AnimationClip","kind":"type_reference","status":"observed",
                "summary":"实际类型树是PPtr<$SimpleAnimation>，并非Animator。8,260个agent中7,600个anim为空、660个指向本地SimpleAnimation；全部660个播放器的m_Clip与m_States引用共1,320条，去重后120份AnimationClip已完整解析。",
                "signature":"SimpleAnimation — Assembly-CSharp.dll中的实际MonoScript类型；方法体未知",
                "code":[{"language":"text","label":"真实SimpleAnimation内嵌类型树","sourceKind":"raw_excerpt","content":(ART/"SimpleAnimation.typetree.txt").read_text(encoding="utf-8")},
                         block({"animation":saber["animation"],"tree":saber["tree"],"clip_reference":saber_ref},"saber示例的真实跨CAB PPtr；片段名称与预制体名称不同"),block(flags,"660个实际播放器的序列化标记分布")],
                "evidence":evidence,"relations":[{"label":"来源agent与对象图","target":"collider-cell-schema"},{"label":"曲线数据","target":"anim-streamed-codec"},{"label":"剩余时序缺口","target":"anim-activation-gap"}],
                "unknowns":["m_need_use_v2有119个1/541个0，分支实现未取得。","自动播放为1、AnimatePhysics为0等标记不能代替实际启动、暂停、倍率、时钟或Update方法证据。","7,600个空anim不意味着对应碰撞无效，也不证明没有其他激活路径。"]}]
    entries.append({**common,"id":"anim-streamed-codec","title":"AnimationClip流式标量：边界、系数与重建验证","kind":"format","status":"observed",
                    "summary":"120份实际引用片段的streamed/dense/constant标量布局和binding宽度全部完整消费，共966个标量通道。按系数重建的1,932个端点与m_ValueArrayDelta保存值在绝对1e-4+相对1e-5容差内吻合；6,920个非零导数相邻段通过数值连续性核对。",
                    "code":[{"language":"python","label":"研究工具的真实有界流解析器；不是游戏源码","sourceKind":"project_source","content":inspect.getsource(parse_stream)},
                             {"language":"python","label":"系数多项式重建；未声称与游戏全部采样/边界行为等价","sourceKind":"project_source","content":inspect.getsource(evaluate_stream)},
                             block(summary["counts"],"全部片段的绑定、端点、连续性及事件计数")],
                    "evidence":[{"path":"artifacts/game-research/collider-animation/summary.json","sha256":sha(ART/"summary.json"),"detail":"完整片段/源文件指纹另列；所有节点和数据错误保留。"}],
                    "relations":[{"label":"绑定到实际几何对象","target":"anim-collider-motion"}],"sources":common["sources"]+codec_sources,
                    "unknowns":["负最大float的首帧和+inf尾帧按原位模式保留；研究重建的哨兵处理不是已恢复的运行时实现。","系数重建使用双精度计算与明确容差，不能宣称与原生引擎逐位采样一致。","dense端点不在精确样本网格时明确不评估，不擅自四舍五入成通过。"]})
    nontrans = Counter(tuple(b["native_field_crc32_candidates"]) for p in players for c in p["clips"] for b in c["binding_targets"] if b["binding"]["typeID"]!=4)
    entries.append({**common,"id":"anim-collider-motion","title":"相对路径绑定与动态胶囊高度轨道","kind":"data_relation","status":"inferred",
                    "summary":"340个不同片段绑定在1,320条实际片段引用中形成2,348个绑定上下文，每个路径CRC32+组件类型都在播放器子树中唯一匹配。50条非Transform绑定的attribute=3094524615，对其实际CapsuleCollider字段求CRC32时唯一候选为m_Height。其余绑定为位置、四元数旋转、Euler旋转和缩放。",
                    "code":[block({"all_context_path_candidates":summary["binding_target_candidate_counts"],"nontransform_native_property_candidates":{str(k):v for k,v in nontrans.items()}},"完整上下文匹配计数；字段名由有限原生字段集合的CRC32匹配推断"),
                             block({"clip_name":sample["name"],"object":sample["object"],"clip_local_start":sample["start"],"clip_local_stop":sample["stop"],"bindings":sample["bindings"],"reconstructed_samples":sampled},"名含shock的实际效果位移样本；时间属于片段局部坐标")],
                    "evidence":[{"path":sample["object"]["cab"],"sha256":sample["object"]["cab_sha256"],"offset":hex(sample["object"]["cab_offset"]),"detail":f"AnimationClip对象pathID={sample['object']['path_id']}，原字节SHA256={sample['object']['sha256']}。"}],
                    "relations":[{"label":"静态碰撞几何","target":"collider-wire-geometry"},{"label":"对象局部姿态","target":"collider-wire-pose"},{"label":"时窗缺口","target":"anim-activation-gap"}],
                    "sources":common["sources"]+codec_sources,
                    "unknowns":["绑定路径和property解释是数据/格式推断；SimpleAnimation应用这些曲线的代码分支尚未恢复。","胶囊高度或局部缩放变化不能直接当作启用/禁用；有效时窗需结合实际碰撞消费者。","fxattack_male_weapon_attack_shock_01的0..0.6333333是效果片段局部范围，不能定名为振刀窗口。"]})
    directory = read(ROOT/"artifacts/game-research/cab-directories/summary.json")
    extra = [b for b in summary["source_bundles"] if b["bundle"] in {v["bundle"] for v in directory["found"].values()}]
    entries.append({"module":"资源解析","id":"format-small-bundle-total","title":"外部CAB定位与小目录总长变体","kind":"format","status":"observed",
                    "summary":"从满足路径与flags条件的16,247条bundle索引记录中按动画路径优先，仅检查142个包的有界头/目录，读取1,167,360字节元数据就找齐3个精确CAB身份。随后仅解出3个16KiB包，补齐原先20个对象/40条字段引用缺口；元数据扫描与完整源hash/块解压分别记账。",
                    "code":[block([{k:b[k] for k in ("bundle","source_bytes","source_sha256","cab","cab_sha256")} for b in extra],"3个后续完整指纹与逐块验证的目标包"),
                             {"language":"python","label":"研究工具新增的两个有界总长关系；未放松MD5、块长度、填充或EOF","sourceKind":"project_source","content":inspect.getsource(header_total_relation)},
                             block(validation["header_relations"],"17个已完整解包样本的头部关系复核")],
                    "evidence":evidence[-6:]+[{"path":"artifacts/game-research/cab-directories/summary.json","sha256":sha(ROOT/"artifacts/game-research/cab-directories/summary.json"),"detail":"142个包只读元数据，未逐块解码；这142个不能算作完整指纹/内容解析。"}],
                    "relations":[{"label":"最初资源容器样本","target":"combat-bundle-format"},{"label":"闭合后的片段引用","target":"anim-simple-animation"}],
                    "unknowns":["第二种总长声明仅限已观察的小目录关系，原游戏导出器代码未恢复。","本次只检查142条，未宣称全部16,247个包目录都通过。"],"sources":common["sources"]})
    entries.append({**common,"id":"anim-activation-gap","title":"效果轨道已恢复，碰撞激活窗口仍无直接证据","kind":"note","status":"unknown",
                    "summary":"这120份已解析片段中只有Transform轨道和胶囊高度候选轨道，没有m_Enabled候选绑定，m_Events全部为空。这个阴性结果排除了将当前轨道或片段终点直接当作启用/失效窗口的做法；实际激活可能走其他代码路径，但实现未知。",
                    "code":[block({"known_binding_groups":{k:v for k,v in summary["counts"].items() if k.startswith("binding:")},"events":summary["counts"]["events"],"m_Enabled_property_crc32":3305885265,"within_current_bindings":False},"有限范围阴性证据，不外推到全部角色动画或游戏逻辑")],
                    "relations":[{"label":"窗口证据约定","target":"chain-timing-contract"},{"label":"静态enabled反例","target":"collider-activation-gap"},{"label":"客户端命中类型","target":"network-server-hit-types"}],
                    "unknowns":["SimpleAnimation.Play/Stop/Update等实际方法签名、调用者与实现均未恢复；这里的动词只是后续定位方向。","片段的局部时间源与游戏战斗时钟、暂停/倍率、状态取消及服务器裁决之间的关系未知。","没有执行游戏、游戏DLL、输入自动化或网络动作验证。"],
                    "researchNotes":["下一步从HitGroupData/动作状态选择和实际消费者寻找激活条件；不再从本批空启用轨道推窗口。","其余381个投射物资源可先选择有辨识力的小样本，检查是否存在不同的命中/激活实现。"]})
    (DOC/"reference/entries-collider-animation.json").write_text(json.dumps(entries,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    text = f"""# SimpleAnimation、碰撞轨道与时间证据

2026-10-23。安装目录只读。复用9个FX包并新增3个精确定位的普通动画包；不启动游戏或执行游戏DLL。

## 类型修正与直接引用

CollideCellAgent真实类型树中的anim是`PPtr<$SimpleAnimation>`，其目标MonoScript也确认是Assembly-CSharp.dll中的SimpleAnimation。前阶段报告将其笼统称为Animator，现已修正；这条路径没有发现AnimatorController引用。

8,260个agent的anim中7,600个为空、660个指向本地SimpleAnimation。m_Clip及m_States.clip共有1,320条字段引用，去重后120个实际AnimationClip；全部引用已按CAB身份、外部表fileID和pathID解析，未猜测同名或相同pathID对象。

660个播放器中m_need_use_v2为1的119个、为0的541个；m_PlayAutomatically全部1，m_AnimatePhysics/m_CullingMode/m_WrapMode全部0。字段和值直接可读，原方法体和更新时钟未恢复，标记不等于运行行为验证。

## 补齐外部CAB与小包格式

最初9个包能取得116个不同片段，另20个对象的40条clip字段引用指向3个未知CAB。目标CAB名不在AppRes解压data的字符串中，也不存在于当时已解目录；四个实际片段不能仅按预制体basename定位。

根据索引首资源路径按动画优先，只检查满足路径与flags条件的16,247条bundle记录中的142个头/目录，读取1,167,360字节元数据，找齐3个精确CAB身份。完整日志记录每个metadata-only读取；没有把它们写成已读完整文件或逐块解压。

之后仅解出3个16,384字节源包，共96,256字节CAB。它们采用声明总长=源长+30-目录零填充的变体。原解析器只接受源长+30，已新增第二个有界关系；3个新包依然检查完整源hash/索引MD5、每块解压长度、零填充和EOF。17个完整样本中14个为原关系、3个为小目录变体。

## 曲线布局和解析

120个片段共340个不同binding、966个标量通道。streamed段的每帧保存float32时刻、key数，每key保存通道索引与4个float32系数。所有帧/键边界完整消费，重复或越界通道、截断、NaN时刻等拒绝。负最大float和+inf哨兵按原bit保存，不作为正常采样帧。

研究重建按`((a*dt+b)*dt+c)*dt+d`计算流式标量，常量段原样读取；dense端点只在精确样本网格上核验，不假定插值。所有1,932个start/stop值都与m_ValueArrayDelta保存值在`1e-4+1e-5*abs(expected)`容差内吻合；6,920个非零导数相邻段通过连续性检查。另2,071段导数系数全零，仅记录为阶跃/常量候选，不把每段都叫作跳变。

流布局和Transform绑定维度对照[AssetStudio AnimationClip原始实现](https://github.com/Perfare/AssetStudio/blob/master/AssetStudio/Classes/AnimationClip.cs)与[ModelConverter原始实现](https://github.com/Perfare/AssetStudio/blob/master/AssetStudioUtility/ModelConverter.cs)。本项目保留Unity序列化局部坐标，不套用FBX导出时的轴翻转；数值重建也不声称与原生引擎所有边界/逐位采样等价。

## 绑定到实际碰撞对象

在1,320条片段引用中，2,348个binding上下文的相对路径CRC32和组件类型都在各自SimpleAnimation子树中唯一匹配。不同片段的binding分类如下：

| typeID / attribute | 格式对照或候选属性 | 不同binding |
| --- | --- | ---: |
| 4 / 1 | localPosition | 226 |
| 4 / 2 | localRotationQuaternion | 46 |
| 4 / 3 | localScale | 4 |
| 4 / 4 | localEulerAngles | 14 |
| 136 / 3094524615 | CapsuleCollider.m_Height的唯一原生字段CRC32候选 | 50 |

50条高度绑定在全部引用中形成172个上下文；每个上下文均唯一匹配实际CapsuleCollider的m_Height字段hash。属性名解释仍标为格式/数据推断，C#消费方法尚未恢复。

saber预制体实际引用名为fxattack_male_weapon_attack_shock_01的片段，其本地范围0..0.6333333254；这是一段碰撞效果位移轨道，不是已确认振刀判定。完整原始键、系数、指纹、绑定路径及重建样本保存在clips/与players.json。

## 激活窗口的阴性结果

这120个片段没有m_Enabled候选绑定，m_Events全部为空，原显式float曲线列表也为空（曲线数据在优化标量段）。因此当前路径没有给出碰撞启用/失效的直接时点；不能从片段长度、位移终点、高度变化、自动播放标记或空anim推断攻击有效窗口。

这不证明游戏不存在启用逻辑。实际状态选择、SimpleAnimation更新、暂停/倍率、取消/缓存、网络校正与服务端裁决仍缺消费者方法体。不能由动画m_SampleRate替代战斗tick或屏幕帧率。

## 集中验证与产物

本批156项案例通过：120个真实片段重解与端点复核、17个实际头部关系、流边界/重复索引/NaN/维度错误反例、合成多项式/哨兵/dense非网格控制，以及实际saber对象的SimpleAnimation类型与跨CAB PPtr独立复核。合成案例仅验证工具，不充当游戏证据。见validation.json。

```powershell
python -X utf8 tools/game-research/cab_directory_probe.py
# 仅对命中目标解包；工具会完整核验三个源包
python -X utf8 tools/game-research/action_probe.py "D:\\Games\\yjwj\\Naraka\\program" --index-only --bundle 1/d/1da8480e2b562771 --bundle 9/1/91f2e84fc2b885bc --bundle 9/d/9dce33325d2bca9f --max-bundle-mib 1
python -X utf8 tools/game-research/collider_animation_probe.py
python -X utf8 tools/game-research/validate_collider_animation.py
python -X utf8 tools/game-research/build_animation_reference.py
```

完整派生证据在ignored artifacts/game-research/collider-animation及cab-directories。可检索入口：[开发参考库](reference/index.html#entry=anim-simple-animation)。下一步从动作状态/HitGroup及真实消费者寻找激活条件，保留这批动画支路的阴性边界。
"""
    (DOC/"collider-animation.md").write_text(text,encoding="utf-8")
    print(json.dumps({"entries":len(entries),"players":len(players),"clips":len(clips),"validation_cases":validation["case_count"]},ensure_ascii=False))


if __name__ == "__main__":
    main()
