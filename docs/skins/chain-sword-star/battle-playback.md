# 链剑战斗粒子单次播放还原

2026-10-23。只读游戏安装资源。本轮产物为 `artifacts/game-research/chain-sword-star/battle/preview.html`，可直接离线打开，三个预制体独立选择、播放、重播、拖动时间轴、旋转和缩放。

## 已接入

- 3个实际bingjian战斗prefab，52个粒子系统及对应Renderer、Transform和材质；先前提取的29个去重材质继续使用。
- 8个本地网格、14个明确外部引用网格；另有1个由查看器构造的Billboard四边形。外部网格仅在该包声明的65个依赖中查找CAB并按pathID读取，全部命中。没有拿其他网格代替缺失目标。
- 56张精确引用的共享FX纹理和14张本地纹理，共70张；已检查所有目标材质纹理指针均能在导出集中找到。原始Mesh、UV与纹理进入WebGL绘制。
- 发射rate/Burst概率与次数、startDelay、simulationSpeed、寿命、初始位置/尺寸/旋转/速度、重力、颜色/透明度随生命周期渐变、尺寸和旋转曲线、基础速度曲线与纹理图集帧动画。形状包含圆、球、锥、体积锥及Mesh发射的有限实现。
- 原始层级TRS用于粒子空间变换，统一处理Unity坐标X镜像。RGB/Alpha混合枚举沿用原材质；Shader层组合继续采用离线近似。

| 资源片段 | 系统 | 出生事件 | 最后粒子结束时间 |
| --- | ---: | ---: | ---: |
| attack_shock_light_01_bingjian_1 | 13 | 65 | 约0.82秒 |
| attack_hold_light_01_bingjian | 22 | 124 | 约1.19秒 |
| sword_shock_270_01_bingjian_1 | 17 | 116 | 约1.61秒 |

上述时间以各发射器在t=0激活、固定演示随机种子、只播放一个发射周期为条件。不是恢复出的游戏角色招式时间轴。暂时没有把三套效果同时挂载到展示剑上，也没有人为把它们串成连招。

## 实际限制

未恢复Noise、Trail、SubEmitter、自定义顶点流、完整粒子Shader、orbital/radial速度、速度限制/阻力模块、精确Mesh表面面积采样、拉伸Billboard和游戏随机序列。Mesh形状当前按顶点采样，不等于Unity所有placement模式；锥形采样也仅是有限重建。真实空间速度/Renderer对齐尚未完全等价。52个系统都有播放数据，但不能称为52个系统的全部行为已1:1复现。

52个系统中20个启用速度限制、7个启用VelocityModule、5个启用Noise、1个Trail、1个SubEmitter、30个CustomDataModule，因而缺失模块仍可能明显影响画面。三个行为脚本的引用类型结构还未解析；无法据此确定运行时启用条件和招式事件帧。

## 火龙卷云与绑定证据

用户指出“火龙卷云”后核对了[官方2026年4月29日公告](https://www.yjwujian.cn/news/update/20260421/33456_1297086.html)：火龙卷云是链剑纵击蓄力招式的魂玉变化。不能根据新材质是冰水色就排除它，因为皮肤可以改变魂玉效果外观。

本地已解码 `WeaponSkin_SkinBattleEffect` ID10039明确写“断昼吟”改变“地龙滚堂刹”，这是旧zhulong皮肤的证据。当前bingjian的三组战斗资源尚无直接中文魂玉名/明确事件ID连接到火龙卷云，不能把英文文件名直接翻译成火龙卷云。需继续追纵击蓄力魂玉事件、皮肤特效替换表及未解析行为数据。

## 谪星续查

增加了此前未覆盖的RareItem与RedTipRareItem配置读取，复用已验证XOR种子，分别恢复28行及18行数值键记录；头部、行ID、行长、表结束边界通过。RareItem_Const为字符串键结构，本轮不强行按数值行解释。

这46行未出现蓝梦/拳刃名称资源字符串，逐字节查找已知蓝梦34027xx及拳刃2313000–2313031范围也没有命中。它们不是新谪星身份的证据；完整模型与新谪星ID仍未确认。记录位于 `new-stars/extra-configs/`，此结果不代表整个客户端不存在新皮肤。

## 验证与复现

`battle/browser-verification.json`：3片段、70纹理、多个时间点、实际可见粒子、重播/暂停、390px布局、零脚本/WebGL错误、零外网请求。已目视检查实际浏览器截图，修复了初版未切到FX材质分支导致仅显示纯色网格的问题。此验收确认离线播放器可运行，不是游戏画面对照验收。

复现顺序：`skin_probe.py --bundle 4/d/4d1215d4c7ef117a`、`battle_assets.py`、`battle_meshes.py`、`bake_battle.py`、`build_battle_preview.py`、`node tools/game-research/skins/verify_battle.cjs`。只执行脚本名时使用本项目已有Python运行时。

下次还原重点：确认火龙卷云实际事件链，解开自定义顶点流/行为结构，恢复orbital速度、限速、噪声与拖尾，并将已确认的招式动作与对应特效同步。
