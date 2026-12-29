# 链剑新神品与新谪星素材离线研究

日期：2026-10-23。安装目录 `D:\Games\yjwj\Naraka\program` 只读。

## 首轮结果与查看入口

新增目标[云庆神品红皮](yunqing.md)：已确认3403513神品占坑记录，并提取taotie_ss0的9个特效网格、11张纹理及4段形态切换动画；它与神品ID的直接绑定和完整时装主体仍待确认。链剑、蓝梦和拳刃目标继续保留。

战斗特效新增[独立播放器](../../../artifacts/game-research/chain-sword-star/battle/preview.html)：三组特效可单次播放、重播和拖动时间轴，接入52个系统的有限参数实现、22个原始网格与70张纹理。完整噪声/拖尾/自定义顶点流等仍待恢复；“火龙卷云”与新皮肤的直接绑定尚未确认。详见[战斗播放进度](battle-playback.md)。

最新续查见[展示动作、招式特效与新谪星](continuation.md)：预览已接入主刃3段真实展示动作，新增动作选择、播放和时间轴。主刃蒙皮已验证，配件静态，动作模式暂隐藏未绑定的冰水层。另确认3个战斗特效prefab及52个粒子系统，完整招式粒子播放仍待完成。拳刃105个材质和蓝梦尾巴6个内嵌材质已补查，尚未确认新谪星身份。

当前交付包的大小、SHA256和CRC状态以 `deliverables/chain-sword-bingjian.package-audit.json` 为准；下文早期交付大小是历史记录。

| 目标 | 结论 | 可查看产物 |
| --- | --- | --- |
| 链剑新神品 | 已确认本地神品条目 `2312127`，【占坑】→`bingjiancut`；正式名/投放时间未知 | 主体、配件、冰水网格、贴图、材质和相关特效配置已导出；装配预览可旋转 |
| 蓝梦新谪星 | 已确认 `ch_ornament_lanmeng_s_zhexingweiba` Shader预埋；外观ID/名称/完整模型尚未确认 | Shader原字节、可读属性树及精确对象审计 |
| 拳刃新谪星 | 本轮没有找到可确认的名称—ID—新谪星模型链 | 保留全拳刃配置与候选清单，不把麒麟魄/叩心当作新谪星 |

- [独立离线预览](../../../artifacts/game-research/chain-sword-star/preview/portable.html)：原始网格、真实UV与贴图；已接入有Shader证据的冰晶材质通道，支持旋转、缩放和冰水纹理滚动。另有[完整素材查看器](../../../artifacts/game-research/chain-sword-star/preview/index.html)。
- [模型和贴图下载包](../../../artifacts/game-research/chain-sword-star/deliverables/chain-sword-bingjian.zip)。
- [名称与ID证据](name-evidence.md)、[共享贴图提取](shared-textures.md)、[预览方法与验收](preview-notes.md)、[Shader证据](render-research.md)、[动画调查](animation-research.md)、[蓝梦与拳刃谪星调查](new-stars.md)。

预览不是游戏实机截图。第一版水效发白已修正；新版加入原始法线、参数图、体积纹理和晶体反射，主刃已接入3段展示骨骼动作。完整Shader、场景折射、光照、人物与配件运动、粒子行为尚未移植，不能据此断言最终实机外观或1:1还原。

## 游戏内材质效果还原（本轮材质模块已完成）

用户进一步要求还原游戏内效果。本轮继续从原始材质、编译后 Shader、贴图和动画数据取证，目标是改进可离线查看的预览；未取得同一皮肤的游戏实机参照，不能量化相似度或宣称 1:1。

- 已定位主体专用 Shader `LX22/General/Charactor/LX22_Standard_Character_Cloth_IceLianJian`，pathID `1425148498618512780`，原始对象 3,597,904 bytes。双压缩段按其段索引解析后共 1,376 个子程序，当前材质关键词精确匹配 4 个变体。Windows 系统反汇编器只读取编译字节以取得指令，不加载游戏 DLL、不运行游戏着色器。
- 已确认主体真实 `_SpecMatcap` 为 `crystal_common_04_d`，来自 `common_character_res` / `CAB-9b19aaab47b044427b948ab46df5762f` / pathID `1045274947501177865`。256×256 BC7 贴图已精确提取，源包和导出 PNG 指纹见 `render-research/matcap/texture-audit.json`。
- 第一版 water_01 使用了不适用的属性名和混合方式：它使用 `_MainTex`、`_MainTexColor.a = 0.070588…`，以及 SrcAlpha / OneMinusSrcAlpha。已按各实际材质的属性分支修正，避免白色回退纹理覆盖主刃；HDR在半浮点目标累加后统一映射显示。
- 已依据实际DXBC指令接入 `_NormalSpecMap` 的RG法线、B漫反射/F0混合、A粗糙度，以及 `_GemParamMap` 的反射/体积/吸收权重。Matcap使用几何法线，主体和FX按实际Cull值绘制；仍使用近似的光照、BRDF、Matcap投影、FX层组合与最终色调映射。
- 已提取 5 个 AnimationClip、87 个 ParticleSystem，动画路径/属性均已匹配。水出现片段为 0.5 秒，但其播放器和 Animator 均禁用，且目标是独立特效对象。因此“存在片段”不等于“已恢复游戏展示时序”，本轮不把该曲线错误套到主展示网格。
- 材质预览、最终浏览器集中验收、截图和独立HTML已完成。原始主贴图模式和 `preview/baseline-v1/` 保留供对照。最终HTML内嵌模型和纹理；外部静态依赖为0。交付脚本同时包含7个OBJ、原始材质/纹理、动画曲线和Shader通道证据，并逐文件记录SHA256。
- 最新ZIP为27,605,162 bytes、58个文件，CRC通过；57个载荷的长度/SHA256逐一核对通过，内含HTML和截图与最终预览逐字节相同。包SHA256为 `3f16aef4e74a6788e6198ebaa077ffe34844a5633297f65fb32bf18792ea0e82`。本机临时HTTP的额外终端HEAD检查受套接字权限限制，故最终交付以可直接离线打开的HTML为准；文件协议浏览器验收不受此影响。

后续仍需完整游戏光照、后处理、骨骼与粒子驱动才能进一步接近实机。源 Shader 的可读状态/反汇编不是原始可复编译工程，不能直接当作 Unity 工程导入即得到完整效果。

## 研究边界与当前状态

- 复用 `tools/game-research/action_probe.py` 对当前资源容器的有界 LZ4 解码，不启动游戏、不执行游戏 DLL。
- 所有新增派生字节、模型、贴图、预览输出到 ignored `artifacts/game-research/chain-sword-star/`；脚本位于 `tools/game-research/skins/`。
- 用户已澄清：链剑目标为更新包可能预埋、尚未正式上架的新红皮／神品；另需寻找英雄蓝梦及武器拳刃的新谪星。原目录名沿用，不能继续把链剑目标叫作谪星。
- 已验证 AppRes 中 2,226 条 chainsword/zhexing 路径属于 218 个包。索引出现超过10,000条路径的包、`packages/`路径、`c/o/common_item3_res` 等共享包；独立脚本已适配，未修改主线程脚本。
- 已解包 `bingjian` 核心模型和冰／水特效。配置证据：`WeaponSkin_WeaponSkin` ID 2312127 显示名是【占坑】，同 ID 的 `WeaponSkin_WeaponSkinReplace` 包含 `wp_presentation_chainsword_bingjiancut`；品质字段值5对应 `ItemQualityResource_QualityRef` 的【神品】。正式显示名与上线状态仍不能从占坑条目推定。
- 对照 ID 2312113 名为【断昼吟】，资源是 `zhulong`。两者不能混为同一款。
- 候选路径偏移属于 AppRes.info ZIP 解压后的 `data`，不是原始 ZIP 文件偏移。对象偏移属于对应派生 CAB。
- 首批导出已完成：4个目标包的相关资源及本包预加载依赖，共5,127个对象，91个OBJ、35个PNG、5,067个JSON以及原始对象字节。另恢复了12个使用独立X/Y/Z压缩流的特效网格，逐轴与序列化AABB交叉验证；其自定义压缩法线未还原。60个自定义行为对象未完整解析，保留原字节与错误。
- 共享包 `common_item3_res` 解压总量约1.966GB，但CAB元数据仅635,696字节。采用目标范围解码，已经导出 bingjian 主贴图 `_d`、`_mask`、`_nx`，无需把整个包加载进内存。
- 已额外精确导出 `common_effect_res` 中UI冰／水材质直接引用的9张共享特效贴图，记录于 `preview-textures/`。
- 集中校验：91个OBJ的顶点、面、UV索引均通过；38张首批PNG校验通过；4个源包SHA-256重算一致；ZIP CRC通过。记录为 `validation.json`。
- 最新装配预览已验收：独立Chrome以file协议实际打开；半浮点HDR、三种显示模式、旋转、缩放、5个FX网格、纹理滚动、搜索、390px移动布局通过；27张渲染纹理载入，0外网请求，0WebGL错误。详见 `preview/browser-verification.json`。
- 蓝梦谪星尾巴Shader的引用核查现已覆盖全部453条索引蓝梦材质/72包，0解析失败、0直接引用；这仍不能证明整个客户端没有目标皮肤，完整模型身份仍未确认。详见 `new-stars/verification.json`。
- 未解决项：蓝梦/拳刃新谪星完整映射；游戏运行时动画、粒子和完整自定义着色器；60个自定义行为对象的完整结构。不能把局部导出当作完整游戏逻辑恢复。

## 链剑首批模型

主网格 `m_-1361945933@wp_chainsword_bingjian_01`，pathID `-4571312367449093429`，11,998顶点、6,376三角面；同包有配件和冰／水特效网格。

- 包：`d/7/d76238beb9fde3c5`；源8,716,288字节；SHA-256：`8b4289d7fd94f73ac197ef2f88c57f05b1bcd234e91bd244879ea5594ab7f439`。
- CAB：`CAB-cf8240d6690d8e2a0e4d94aaf4833439`。
- OBJ是绑定姿态局部网格，X轴翻转并反转三角面绕序；不包含游戏运行时材质效果。
- 每个对象的CAB偏移、pathID、直接路径／预加载依赖来源和导出清单均位于 `export/manifest.json`。源与派生字节指纹由对应 `block-audit.json` 记录。

## 复现入口

Python：`C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe`。

```powershell
& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' tools/game-research/skins/skin_probe.py --discover
& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' tools/game-research/skins/export_assets.py --folder d76238beb9fde3c5 --folder 952497cdcce33617 --folder 17bd775d0b1ada8d --folder f6e51cc7b8dbcfe8
& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' tools/game-research/skins/shared_textures.py --export
& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' tools/game-research/skins/preview_textures.py
& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' tools/game-research/skins/build_preview.py
& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' tools/game-research/skins/package_chain.py
& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' tools/game-research/skins/validate_exports.py
```

脚本读取旧索引前会重新核验当前 AppRes.info 和派生 data 的 SHA-256；包解压会核验索引声明大小、MD5、每块边界、零填充和解压总量。大包先 `--bundle a/b/hash --directory-only` 查看大小，再顺序解出。
