# 冰剑动画与粒子离线复原调查

本模块只读取现有 4 个解包目录及 `export/manifest.json`，筛选 `source_paths` 含 `bingjian` 的对象，没有启动游戏、执行游戏 DLL 或修改安装文件。目标皮肤仍是配置 ID `2312127`、显示名 `【占坑】` 的链剑神品；名称证据见 `name-evidence.md`。

## 已恢复的数据

- 5 个 AnimationClip，55 个 binding、132 条标量通道；全部通过 CRC32 路径匹配到节点，再由引用 clip 的 MonoBehaviour 所在节点验证归属，55 个 binding 均存在正确播放器下的目标。
- 原始 stream 系数、常量通道和 30 Hz 采样结果；132 条通道起止值与 `m_ValueArrayDelta` 校验值的误差全部为 0。
- 199 个节点的父子关系及 Unity 原始 local position / rotation / scale。
- 4 个 Animator、3 个可解析动画播放器、87 个 ParticleSystem 及对应 Renderer。
- 基于序列化发射率、Burst、寿命、大小、初始颜色的 4 秒简易出生调度；可复现演示种子为 `2312127`，共 790 个出生事件。这是参数驱动的有限预览，不是游戏真实随机序列。

数据输出目录：`artifacts/game-research/chain-sword-star/render-research/animations/`。

## 动画来源与目标

5 个 clip 均位于已解 CAB `CAB-79e35a0f6f0fba1e2f932ff217124750`，原包 `9/5/952497cdcce33617`。下列偏移是 CAB 对象偏移，不是压缩安装包中的磁盘偏移。

| Clip | Path ID | CAB 对象偏移 | 时长 | 内容 |
| --- | --- | --- | --- | --- |
| `fx_wp_chainsword_bingjian_02_idle` | -4279002004968762701 | 0x1a0c28 | 1 秒 | 3 个 `_DirDissolveProgress` 常量，0.17 / 0 / 0 |
| `fx_wp_chainsword_bingjian_02_pre` | -2401228178120560727 | 0x1a1580 | 1.1666666 秒 | 同 3 个节点的溶解进度曲线 |
| `fx_wp_chainsword_bingjian_water_appear` | -6120918236770446066 | 0x1a2018 | 0.5 秒 | 两个 MeshRenderer 的 `_LiquidEdgeColor`，alpha 从 0 到 1 |
| `fx_wp_chainsword_bingjian_water_idle` | -8239874166532899254 | 0x1a2ac8 | 1 秒 | 同两个材质的恒定 RGBA |
| `Take 001` | 8493810720597253388 | 0x444fc8 | 2 秒，循环 | `fx_wp_chainsword_bingjian_23` 下 11 个节点的 TRS，33 bindings |

`_02` 的 3 个目标相对于播放器是 `qd_a/fx_bingjing01a`、`qd_a/fx_shui_01a`、`qd_a/fx_shui_02a`。`Take 001` 的真实实例在 `fx_wp_chainsword_bingjian_02/fx_wp_chainsword_bingjian_02/qd_a/fx_wp_chainsword_bingjian_23`；同包还有 FBX 导入对象，所以不能只依赖 `Bone001` 等名字。`clips.json` 中 `targets[].player_matched=true` 已排除错误实例。

材质属性恢复方法：binding 的 attribute 低 28 位与实际材质属性名的 CRC32 对比。`0x819968b2` 唯一匹配 `_DirDissolveProgress`；`0x48aa8dd2` 至 `0x78aa8dd2` 与 `_LiquidEdgeColor` 匹配，依次对应 RGBA。结合实际材质颜色与常量值检查，属性解释一致。没有用相似文件名把轨道套到主展示模型。

水动画确切绑定如下，均在上述 CAB：

| 相对节点 | Transform ID | Mesh ID / 名称 | Material ID / 名称 |
| --- | --- | --- | --- |
| `chainsword_02/fx_wp_chainsword_bingjian_16` | 1231774169406536756 | -5403710463424709037 / `fx_wp_chainsword_bingjian_016` | -7294473046971414100 / `fx_wp_chainsword_bingjian_031` |
| `chainsword_11/fx_wp_chainsword_bingjian_15` | -7042813170131110961 | 2229741742274188314 / `fx_wp_chainsword_bingjian_15` | 630277229942863295 / `fx_wp_chainsword_bingjian_032` |

这两个 Mesh 已有原始 OBJ 导出，路径可从每个 `target.render_components[].references[].object.exports` 直接读取。出现片段保持 RGB 约 `(1.77255, 2.26931, 2.99608)`，alpha 的采样值来自原始曲线，不应以任意线性淡入替代原始曲线。

## 播放状态证据与限制

| MonoBehaviour Path ID | 所在对象 | 序列化状态 |
| --- | --- | --- |
| -1207518020782365824 | `fx_wp_chainsword_bingjian_02` 内层根 | enabled=1，Default→idle，appear→pre，PlayAutomatically=1 |
| 1647463631280725913 | `.../qd_a/fx_wp_chainsword_bingjian_23` | enabled=1，Default→Take 001，PlayAutomatically=1 |
| -5171542366822724079 | `fx_wp_chainsword_bingjian_water_ui` 内层根 | **enabled=0**，Default→water_idle，appear→water_appear，PlayAutomatically=1 |

水特效的 Animator 也为 enabled=0。两段水动画可供离线手动播放，但文件没有证明游戏运行时何时启用它们，不能把人为串联 appear→idle 宣称为已恢复实机时序。

主展示 `wp_presentation_chainsword_bingjiancut` 的 Animator ID `-7181769625937879975` 位于 CAB `CAB-cf8240d6690d8e2a0e4d94aaf4833439`，Controller 指针为 0，Avatar 为外部 fileID 16 / pathID `6403373494924081881`。目前未恢复它的完整展示动作、游戏控制脚本或过场调度。`Take 001` 属于独立特效模型，不能冒充主剑动画。

## 粒子

87 个系统分布：`_01` 6 个、`_02` 16 个、`_03_ui` 7 个、`_ice_ui` 23 个、`_ui` 9 个、`_water_ui` 26 个。它们是独立效果 prefab；本模块没有证明全部同时挂载到主展示剑。

`particles.json` 保存完整 Initial / Shape / Emission / Size / Rotation / Color / UV / Velocity 等模块、Renderer、节点、来源。`emission-preview.json` 保存条件性出生调度：

- 读取原始 startDelay、duration、loop、simulationSpeed、rate、Burst 概率与数量、maxNumParticles；初始寿命、大小、速度与旋转来自配置曲线或上下界。
- 两常量发射率在演示中取中值，初始随机参数用固定 Python 种子抽样；原始上下界保留在 `rate_bounds`。
- 以“该发射器在 t=0 被启用”为条件，不推断实际游戏启用时刻。此次 87 个系统在各自 prefab 的静态节点层级均 active。
- 未实现 Unity 随机序列、发射累积器相位、prewarm、形状采样、速度与力积分、subemitter、碰撞、噪声、粒子纹理动画或 shader 绘制。不要把出生事件本身当作完整粒子仿真。

例如水 UI 的泡泡配置 rate=1/s，寿命区间按原配置抽样；烟雾配置 rate 上界=4/s，具体中值同时取其下界；发光星点常见上界=1.2/s。应读取每个节点完整参数，不能把一个数套用全部发射器。

## 使用与验证

`animation_research.py` 生成 `clips.json`、`nodes.json`、`players.json`、`animators.json`、`particles.json`、`summary.json`；`animation_research_emission.py` 生成出生调度。脚本只写上述输出目录。

前端播放可按 `clip.times` 和 `track.values` 取值，轨道属性见 `resolved_property`，选择 `targets[].player_matched=true` 的节点。节点坐标仍是 Unity 坐标；既有 OBJ 导出已反转 X，渲染器须对节点位置与旋转采用相同坐标系转换。不要额外把同一层父子矩阵应用两次。

本模块统一验证了：stream 完整消费、索引范围、binding 标量宽度总和、dense 数组长度、通道起止值、全部目标的播放器相对路径、粒子 rate 模式及出生参数解析。没有运行游戏验收。

读取格式参考：[AssetStudio AnimationClip 源码](https://github.com/Perfare/AssetStudio/blob/master/AssetStudio/Classes/AnimationClip.cs)。粒子曲线/颜色/形状枚举参考 [Unity 官方 C# 源码](https://github.com/Unity-Technologies/UnityCsReference/blob/master/Modules/ParticleSystem/Managed/ParticleSystemEnums.cs)。这两项仅解释序列化格式，不是本皮肤游戏表现的证据。
