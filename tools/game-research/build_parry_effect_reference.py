"""Publish selected effect object evidence with separate timing domains."""
from pathlib import Path
import hashlib
import inspect
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/"artifacts/game-research"
OUT=ART/"parry-effects"
DOC=ROOT/"docs/performance"
sys.path.insert(0,str(Path(__file__).parent))
from typetree_v1 import read_object_tree


def read(name):return json.loads((OUT/name).read_text(encoding="utf-8"))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def block(value,label):return {"language":"json","label":label,"sourceKind":"raw_excerpt","content":json.dumps(value,ensure_ascii=False,indent=2)}


def main():
    s,a,v,schemas=read("summary.json"),read("analysis.json"),read("validation.json"),read("schemas.json")
    if not v["passed"] or v["validator_sha256"]!=sha(Path(__file__).with_name("validate_parry_effects.py")):
        raise ValueError("Validation missing or stale")
    for result,key,script in [(s,"probe_sha256","parry_effect_probe.py"),(s,"typetree_v1_helper_sha256","typetree_v1.py"),(a,"probe_sha256","analyze_parry_effects.py")]:
        if result[key]!=sha(Path(__file__).with_name(script)):raise ValueError("Source analysis changed")
    evidence=[]
    for b in s["source_bundles"]:
        evidence+=[{"path":b["source"],"sha256":b["source_sha256"],"detail":f"明确点名普通资源包；{b['source_bytes']}字节，{b['blocks']}块完整验证。"},
                   {"path":b["cab"],"sha256":b["cab_sha256"],"detail":"以下对象offset以此派生CAB为坐标域；无游戏代码执行。"}]
    common={"module":"振刀与架刀效果对象","sources":[{"title":"效果对象、播放配置与时间边界报告","url":"../parry-effects.md"}]}
    compact=[]
    for row in a["rows"]:
        p=row["effect_player"]
        compact.append({"path":row["path"],"keys":row["keys"],"player_object":row["player_object"],
                        "native_fields":{k:p[k] for k in ("FxPrefabName","playAction","duration","fadeOutDuration","fadeInDuration","cullingDistanceBand","MaxActiveParticles","m_Enabled")},
                        "component_reference_counts":row["component_reference_counts"],
                        "particle_lengthInSec_values":sorted({r["lengthInSec"] for r in row["particles"]}),
                        "clip_local_ranges":[{k:c[k] for k in ("clip_name","clip_local_start","clip_local_stop","role")} for c in row["animations"]]})
    entries=[{**common,"id":"parry-effect-scope","title":"7个效果键 → 5个真实预制体：131个组件完整读取","kind":"research_map","status":"observed",
              "summary":"沿7个已恢复效果键点名4个普通资源包，完整核验88719360字节源文件、2283块及286902292字节派生数据。只解析5个目标子树的51个GameObject、131个组件，其中5个EffectPlayer、32个ParticleSystem；未把整包解码当作整包对象解析。",
              "code":[block({"source_bundles":[{k:b[k] for k in ("bundle","source_bytes","total_decoded","blocks","total_objects_in_cab","objects_read")} for b in s["source_bundles"]],
                             "prefabs":s["prefabs"],"game_objects":s["game_objects"],"components":s["components"],"component_counts":s["component_counts"]},"包字节、对象表和实际目标子树分别计数"),block(compact,"5个真实EffectPlayer与分别保存的播放器、粒子、片段数据")],
              "evidence":evidence,"relations":[{"label":"上游动作和特效键","target":"shock-action-data-chain"},{"label":"播放器类型与生命周期","target":"effect-player-lifetime"},{"label":"术语和原始备注","target":"effect-parry-remarks"}],
              "unknowns":["只覆盖这5个目标子树；材料、纹理等外部引用和其他预制体未全部研究。","类型、值与PPtr是资源证据，游戏事件触发和核心判定方法没有因此恢复。"]}]
    player_schema=schemas["EffectPlayer"]
    entries.append({**common,"id":"effect-player-lifetime","title":"EffectPlayer真实字段：持续、事件、粒子与动画引用","kind":"type_reference","status":"observed",
                    "signature":"EffectPlayer — Assembly-CSharp.dll MonoScript；实际字段已读，播放/释放方法体未知",
                    "summary":"5个EffectPlayer的duration分别约0.84、0.84、0.20、0.30、0.55，fadeOutDuration均为1.5，playAction均为2；这些均是具名表现配置值。events/enterEvents/exitEvents/fadingEvents全为空，v1注册表也为空；没有由它们取得振刀成功或启用时点。",
                    "code":[{"language":"text","label":"EffectPlayer的真实内嵌类型树；不是完整C#声明","sourceKind":"raw_excerpt","content":(ROOT/player_schema["schema_path"]).read_text(encoding="utf-8")},
                             block(compact,"各效果的真实字段；duration保持原float32值，不改称毫秒窗口"),
                             {"language":"python","label":"研究工具按原文件ref_types读取v1；本批EffectPlayer注册表为空，另以3个非空旧对象回归","sourceKind":"project_source","content":inspect.getsource(read_object_tree)}],
                    "evidence":evidence+[{"path":player_schema["schema_path"],"sha256":player_schema["schema_sha256"],"detail":"源对象身份、CAB位置及原字节hash见schema manifest。"}],
                    "relations":[{"label":"SimpleAnimation与局部时间","target":"parry-effect-animation"},{"label":"初始v1注册表恢复","target":"managed-registry-v1"},{"label":"核心窗口仍缺消费者","target":"combat-window-evidence-gap"}],
                    "unknowns":["没有playAction=2的原枚举声明、duration的实际读取/倍率/时钟或释放方法。","播放器duration、fadeOutDuration、粒子lengthInSec/startLifetime和clip局部时间来自不同字段域，不能互换。","空事件列表不证明运行时没有外部触发或动态注入的逻辑。"]})
    binding_samples=[{"path":r["path"],"animations":r["animations"]} for r in a["rows"] if r["animations"]]
    clip_evidence=[{"path":c["cab"],"sha256":c["cab_sha256"],"offset":hex(c["cab_offset"]),"detail":f"AnimationClip pathID={c['path_id']}；原对象SHA256={c['object_sha256']}。"} for c in a["clips"]]
    entries.append({**common,"id":"parry-effect-animation","title":"红光SimpleAnimation：局部缩放、灯光与片段时域","kind":"data_relation","status":"inferred",
                    "summary":"通用和双节棍红光的2个SimpleAnimation通过4处字段引用闭合到2个真实clip。片段局部终点分别约0.1666667与0.2333333，和EffectPlayer.duration约0.20/0.30不同。2份clip的16个端点重建通过；8个绑定上下文均唯一匹配本地路径/类型，灯光attribute的唯一原字段CRC32候选是m_Intensity。",
                    "code":[block(a["clips"],"2个实际片段的绑定、局部范围、原hash和端点数值验证"),block(binding_samples,"4处存储字段引用与8个实际子树绑定上下文")],
                    "evidence":clip_evidence,"relations":[{"label":"播放器配置时域","target":"effect-player-lifetime"},{"label":"曲线编解码方法","target":"anim-streamed-codec"},{"label":"事件与窗口缺口","target":"anim-activation-gap"}],
                    "researchNotes":["两份clip的m_Events均为空；只观察到局部缩放和Light标量轨道，没有给出攻击激活或成功判定事件。","2个Animator和2个SimpleAnimation的初始m_Enabled均为0；EffectPlayer又直接引用这些动画。初始值和引用不能代替实际开启调用。"],
                    "unknowns":["attribute=898800009到m_Intensity由实际原字段CRC32唯一对应推断，消费代码仍未恢复。","片段局部时长、播放器duration、粒子寿命都不是准确振刀/无敌窗口。"]})
    remarks=[r for row in a["rows"] for r in row["archive_records"]]
    entries.append({**common,"id":"effect-parry-remarks","title":"attack_parry是“架刀”备注；与振刀红光分开记录","kind":"data_relation","status":"observed",
                    "summary":"效果归档真实f3.f11备注：attack_parry为“架刀”，attack_bounce为“拼刀”；另5个键的备注明确是振刀红光。英文parry字样不能独立当作成功振刀证据。地面/跳跃可共用同一红光prefab，但对应匿名向量字段原字节不同，不能据路径相同推断配置或时序完全相同。",
                    "code":[block(remarks,"7条效果记录的真实备注、wire偏移、整数与向量原位模式；向量不赋单位")],
                    "evidence":[{"path":"artifacts/game-research/managed-references/game_effect_table_set_archive.bytes","sha256":sha(ART/"managed-references/game_effect_table_set_archive.bytes"),"detail":"备注偏移属于效果归档TextAsset载荷，不是CAB或PE地址。"}],
                    "relations":[{"label":"hitResult到表现键","target":"hit-extra-visual-config"},{"label":"振刀红光动作关联","target":"shock-action-data-chain"}],
                    "unknowns":["中文备注不是完整HitResult枚举源码，也未给出架刀/拼刀/振刀的触发、胜负和联网裁决实现。","记录f3.f5的三组float32向量仍只保留结构与位模式，没有原schema或消费者来确认坐标、覆盖算法或单位。"]})
    prefabs=read("prefabs.json")
    interactive=next(c for p in prefabs for c in p["components"] if c["class"]=="InteractiveColliderObj")
    interactive_tree=json.loads((ROOT/interactive["tree_path"]).read_text(encoding="utf-8"))
    entries.append({**common,"id":"effect-interactive-collider","title":"InteractiveColliderObj：效果中的水/风交互字段","kind":"type_reference","status":"observed",
                    "summary":"attack_bounce预制体的EffectPlayer.effectComponents直接引用一个InteractiveColliderObj，保存lifeTime=0.25、radius=1.5、colliderFlag=3、waterRadialPower=5及windRadialPower=5等字段。未发现本子树内PlayerColliderCell或CapsuleCollider，不能把这个交互对象按名称认定为战斗判定体。",
                    "code":[block({"object":interactive,"tree":interactive_tree},"实际效果组件与完整字段；不将lifeTime换算为判定时窗")],
                    "evidence":evidence[:2],"relations":[{"label":"战斗Cell具名字段","target":"collider-cell-schema"},{"label":"实际EffectPlayer引用","target":"effect-player-lifetime"}],
                    "unknowns":["colliderFlag=3没有原枚举，水/风参数也未连接实际消费者；不推导伤害、无敌层或检测算法。","这个子树内没有战斗Cell不证明游戏其他位置不会动态建立碰撞对象。"]})
    (DOC/"reference/entries-parry-effects.json").write_text(json.dumps(entries,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    table="\n".join(f"| {' / '.join(r['keys'])} | {r['native_fields']['duration']:.9g} | {', '.join(str(v) for v in r['particle_lengthInSec_values'])} | {', '.join(str(c['clip_local_stop']) for c in r['clip_local_ranges'] if c['role']=='m_Clip') or '无直接片段'} |" for r in compact)
    report=f"""# 振刀红光、架刀与拼刀效果对象研究

更新于2026-10-23，第八阶段。只读原始安装目录，不运行游戏或执行游戏DLL。

## 精确资源范围

从上一阶段7个效果键出发，按已核验AppRes记录定位4个普通资源包，源文件88,719,360字节、2283块，完整解码286,902,292字节（4份CAB和4份resS）。只读取5个目标预制体子树：51个GameObject、131个组件，含5个EffectPlayer、32个ParticleSystem、32个ParticleSystemRenderer、2个Animator、2个SimpleAnimation、3个Light、3个LX22AdditionalLightData及1个InteractiveColliderObj。没有将包内其他对象表条目当作已完整解析。

全部目标对象按本地PPtr和真实GameObject/Transform子树读取，9份真实schema留存。EffectPlayer原库读取在空v1注册表终止标记上失败，新建process-local读取器按原文件ref_types处理，既不修改UnityPy，也不替换旧证据。5个实际注册表均为空；非空分支使用前阶段3个StringPrimaryKey对象的全部56条注册记录作回归，不能据此声称已经验证非空AudioEvent数据。

## 三种行为名称的原始证据

game_effect_table_set_archive记录内f3.f11真实备注是：attack_parry=“架刀”，attack_bounce=“拼刀”。另外5个明确振刀红光键仍分别是通用地面/跳跃、双节棍地面/跳跃和大佛红光。不能仅凭英文parry就把HitExtraVisualConfig.hitResult=10、架刀表现、振刀成功判定混为一条执行逻辑；备注也不是完整业务枚举源码。

这些目标确已解析真实预制体。地面和跳跃可共享同一资源路径，但其归档匿名向量字段原位模式不同；共享prefab不代表覆盖参数或时序相同。整数、float32位模式、字段路径和偏移保存在analysis.json，没有给未知向量补造坐标或单位。

## EffectPlayer与各自时间域

以下为真实静态值。duration来自EffectPlayer，lengthInSec来自不同粒子系统，clip终点来自片段局部坐标。没有将它们改称判定窗口，也未从名字推定duration的运行时单位、倍率或开始点。

| 效果键 | EffectPlayer.duration原值 | 粒子lengthInSec不同取值 | 直接clip局部终点 |
| --- | ---: | --- | --- |
{table}

EffectPlayer还保存playAction、fadeOutDuration、fadeInDuration、cullingDistanceBand、MaxActiveParticles和粒子/动画/渲染/灯光引用。5个playAction均为2、fadeOutDuration均为1.5；原枚举、启动、更新、暂停、释放与覆盖逻辑没有方法体。events、enterEvents、exitEvents、fadingEvents全为空，不足以建立实际触发或失效时点。

32个ParticleSystem的looping均为false，startDelay/startLifetime包含真实MinMaxCurve模式；全部字段保留，不把scalar在非单常量模式下直接当最终寿命。2个Animator和2个SimpleAnimation的初始m_Enabled均为0，但EffectPlayer明确引用这些动画，仍需代码证明何时启用。

## 局部缩放和灯光轨道

2个SimpleAnimation通过m_Clip及m_States共4处字段引用，闭合到2个同CAB的真实AnimationClip。每个clip有4个标量：根相对路径上的localScale候选3分量，以及Light标量1分量。8个绑定上下文的路径CRC32和组件类型均唯一对应；灯光attribute=898800009在实际Light字段集合中唯一匹配m_Intensity的CRC32。映射标为关联推断，没有冒充原生属性调用。

16个片段端点用既有编解码器重建，均在明确容差内与保存值相等；m_Events均为空。通用红光片段终点约0.1666667，而EffectPlayer.duration约0.20；双节棍分别约0.2333333与0.30。两套设置本就不同，不能选一个看似合理的数字当振刀有效时间。

## InteractiveColliderObj的边界

拼刀效果内，EffectPlayer.effectComponents直接指向一个InteractiveColliderObj，lifeTime=0.25、radius=1.5、colliderFlag=3，另有waterRadialPower=5、windRadialPower=5等具名字段。该子树没有PlayerColliderCell或CapsuleCollider。不能仅因名称含Collider就认定它是角色伤害判定体，也不能将lifeTime解释为拼刀或无敌窗口。实际交互消费者和枚举未取得。

## 集中核验与复现

12个源包/派生节点hash一致；5个子树的131个组件逐一从源复读，9份schema重现；EffectPlayer.duration在原对象固定前缀的byte52独立核验5次；v1读取器在前阶段3个非空真实注册表回归一致；2份clip的16个端点、8个绑定上下文及原始中文备注区分均通过。validation.json明确保留无运行时/真实游戏验证的限制。

```powershell
python -X utf8 tools/game-research/parry_effect_probe.py --decode --analyze
python -X utf8 tools/game-research/analyze_parry_effects.py
python -X utf8 tools/game-research/validate_parry_effects.py
python -X utf8 tools/game-research/build_parry_effect_reference.py
```

ignored artifacts/game-research/parry-effects保存完整来源指纹、索引归属、对象pathID/CAB偏移/raw hash、字段JSON、schema和片段曲线。初始原库读取失败记录保留为parse-failure.json，最终summary.parse_complete=true和validation.passed=true分别记录后续补齐及复核，失败快照没有冒充当前状态。入口：[开发参考库](reference/index.html#entry=parry-effect-scope)。下一步仍需动作/命中消费者或同版本可读方法映射，以连接实际触发、成功条件、闪避/无敌窗口与网络裁决。
"""
    (DOC/"parry-effects.md").write_text(report,encoding="utf-8")
    print(json.dumps({"entries":len(entries),"prefabs":s["prefabs"],"components":s["components"]}))


if __name__=="__main__":main()
