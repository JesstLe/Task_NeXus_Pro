# 链剑展示动作、招式特效与新谪星续查

2026-10-23。本轮只读安装目录，延续原始素材证据，不启动游戏或执行游戏DLL。

## 新版预览

`preview/portable.html` 和 `index.html` 新增“链剑原始展示动作”：show 1秒、idle 2秒、loop 4秒，可以选择、播放或拖动时间轴。默认仍是绑定姿态，切换动作会自动选择主刃与配件组合及材质模式。

三段实际 AnimationClip 来自独立包 `0/8/08dcb3b0998762a6`、`6/4/64a05eb21f5c2eee`、`7/4/7449e91466366bea`，此前仅处理了独立FX动画，尚未读取这三段。本轮每段恢复54条武器TRS轨道，与展示prefab骨骼CRC路径对应；14条人物Animator轨道未应用。主刃11998个顶点的原始骨骼索引、权重、16个bind pose和层级矩阵用于GPU蒙皮，并对X轴镜像作一致转换。

验证包括权重和、骨骼索引边界、矩阵有限值、绑定姿态矩阵接近单位矩阵，最大误差0.0001491。按原始30Hz采样，共213帧骨骼矩阵。镜头按完整片段包围盒取景，不改动动画轨迹。脚本为 `skin_motion.py`，数据及审计为 `continuation/skin-motion.json`、`motion-verification.json`。

当前仅主刃蒙皮已验证；配件保持静态。动作模式隐藏未接入蒙皮的5个冰水层，避免静态层错误覆盖运动的主刃。完整人物动作、根运动、战斗粒子、运行时启用时序和场景折射仍未恢复。预览手动重复播放不代表游戏自动触发顺序。

集中浏览器验收包含三段片段切换、拖动、播放、实际渲染像素变化，以及原有27张纹理、5个FX、移动布局和零WebGL错误/外网请求。记录为 `preview/browser-verification.json`。GIF为实际WebGL截图采样，不是AI生成或推测动作。

## 链剑招式特效的实际对象

三个含bingjian的战斗prefab均已定位到 `4/d/4d1215d4c7ef117a` 并读取真实对象和本地preload依赖：

| 资源名称 | ParticleSystem数量 | 材质数量 |
| --- | ---: | ---: |
| fx_battle_chainsword_attack_shock_light_01_bingjian_1 | 13 | 12 |
| fx_battle_male_chainsword_attack_hold_light_01_bingjian | 22 | 11 |
| fx_battle_sword_shock_270_01_bingjian_1 | 17 | 8 |

共52个粒子系统；29个去重材质。粒子、Renderer、Transform、材质完整JSON均保存到 `continuation/objects/4d1215d4c7ef117a/`，包含原始颜色、发射、形状、尺寸、速度及纹理指针。三个自定义MonoBehaviour因缺失引用类型结构未完整解析，保留原始bin与SHA256。资源名称不能直接等同已确认中文招式名称或具体触发帧，不能把52个系统全部同时叠在展示剑上冒充实机招式。

下一步需要恢复这三处行为结构、共享FX纹理、发射形状与运动积分，并建立招式事件触发关系；当前未提供完整战斗粒子播放。

## 蓝梦与拳刃

本轮读取117条明确路径、50个包、472个目标/本地预加载对象，包级失败为0；上述3个自定义对象解析不完整。脚本为 `continuation_probe.py`、`summarize_continuation.py`，完整源包指纹、对象范围和解压块记录在 `continuation/audit.json`。

- 拳刃：新增检查105个武器材质，解析其真实Shader指针，并在共享Shader CAB的对象表中反查逻辑路径。使用通用角色、毛发、晶体及现有liuliantu等Shader，未得到可确认新谪星的直接链。通用 `_CustomDyeColor` 属性本身不能证明谪星身份；索引未发现punch/qilin/zhenmo专属mutatable目录Shader，但这不是客户端全局不存在该皮肤的证明。
- 蓝梦：补查xingxiuweiba、lantuweiba的FBX及prefab内嵌材质，以覆盖不单独列为.mat的对象。共6个材质，均未引用已确认的zhexingweiba Shader。已有49表/14263行配置中也未找到这三个尾巴资源字符串的直接身份关系。完整皮肤名、ID、模型链仍未确认，不能将两种现有尾巴当作新谪星。

当前证据可继续支持“蓝梦谪星尾巴Shader已预埋”，不能支持“新谪星本体已找到”。既有RareSkinPreview/RareSkinCaptureConfig表也在此前解码范围内，本轮未将重复查表当作新增命中。
