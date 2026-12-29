# SimpleAnimation、碰撞轨道与时间证据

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
python -X utf8 tools/game-research/action_probe.py "D:\Games\yjwj\Naraka\program" --index-only --bundle 1/d/1da8480e2b562771 --bundle 9/1/91f2e84fc2b885bc --bundle 9/d/9dce33325d2bca9f --max-bundle-mib 1
python -X utf8 tools/game-research/collider_animation_probe.py
python -X utf8 tools/game-research/validate_collider_animation.py
python -X utf8 tools/game-research/build_animation_reference.py
```

完整派生证据在ignored artifacts/game-research/collider-animation及cab-directories。可检索入口：[开发参考库](reference/index.html#entry=anim-simple-animation)。下一步从动作状态/HitGroup及真实消费者寻找激活条件，保留这批动画支路的阴性边界。
