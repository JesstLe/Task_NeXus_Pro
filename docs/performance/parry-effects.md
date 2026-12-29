# 振刀红光、架刀与拼刀效果对象研究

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
| attack_parry | 0.840000033 | 1.0, 5.0 | 无直接片段 |
| attack_bounce | 0.840000033 | 0.15000000596046448, 1.0, 5.0 | 无直接片段 |
| 通用振刀红光3跳跃 / 通用振刀红光3 | 0.200000003 | 0.800000011920929, 1.0 | 0.1666666716337204 |
| 双节棍振刀红光3跳跃 / 双节棍振刀红光3 | 0.300000012 | 0.800000011920929, 1.0 | 0.23333333432674408 |
| 大佛振刀红光 | 0.550000012 | 0.800000011920929, 1.0 | 无直接片段 |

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
