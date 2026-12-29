# 云庆神品红皮候选调查

2026-10-23。用户新增目标：当前更新包可能预埋的云庆神品红皮。沿用只读安装目录和工作区派生导出的边界。

## 目前可确认的配置

- `FashionConfig_FashionBody` 的 `3403512` 是“厌虚”，行内明确写“云庆专属”；名称后的u16品质值为4（极品）。这条记录用于确认34035xx角色外观族，不能当作神品交付。
- 同族唯一品质5（神品）记录为 `3403513`，名称仍为“【占坑】”。引用 `ActorTemp 1210949`，其主体part为 `10519`。
- `ActorVisualPart 10519` 的两条主体路径仍是 `ch_m_hunni_caoyuan/ch_m_hunni_caoyuan_lv_b0` 和 `ch_m_ming_haoxia/ch_m_ming_haoxia_lv_b0`。这是明显的占坑引用，不能把这两套通用身体当成云庆红皮。
- 同族其他默认身体配置指向 `ch_m_taotie`，结合“云庆专属”和饕餮剧情，构成继续检查taotie资源族的依据。

行偏移、原始行SHA256、名称/品质位置、ActorTemp与全部part记录保存于 `yunqing/identity-evidence.json`。品质值5与已有 `ItemQualityResource_QualityRef` 神品行交叉对照；所有读取的解码行指纹均与上一轮已验证目录一致。当前配置名、上线名称和时间没有进一步推定。

## 新定位并导出的资源

索引中 `taotie|taotei|toatie|yunqing` 共1943条路径，212个包。它们只是候选集合；其中包含普通角色、通用技能和UI头像，不能全部当作红皮资源。

明确存在的ss0资源族包含：

- `lx22standardcharacterclothtaotiess0.shader` 与 `ch_m_taotie_lv_ss0_distort.shadergraph`。
- `fx_ch_m_taotie_lv_ss0` 战斗/展示两套效果prefab。
- `state1`、`state1_to_state2`、`state2`、`state2_to_state1` 四段动画。
- 变身、钩索、周身、三种拖尾和专属击败效果路径。
- `ch_m_taotie_lv_ss0_ghost_remesh.asset`，以及面具、鞋、裤子线条特效模型。

本轮精确选择主效果、UI效果、ghost重网格和distort材质，读取它们的本地预加载依赖。来自包 `5/c/5c851bafca6c83f7`；源大小91,066,368 bytes。源SHA256、CAB节点、对象范围、按需解压块指纹和外部引用均在 `yunqing/export/audit.json`。

实际导出892个对象：228 GameObject、228 Transform、168 ParticleSystem、168 ParticleSystemRenderer、53 MonoBehaviour、21 Material、11 Texture2D、9 Mesh、4 AnimationClip、2 Animator。战斗/展示两个效果prefab各84个粒子系统，是两个实例图，不是168种独立效果。9个网格全部通过导出：3个ghost重网格LOD和6个面具/鞋/裤子线条特效网格；11张纹理全部导出PNG。

2个自定义MonoBehaviour缺少引用类型树，保留原始bin与错误。尚未恢复其运行时逻辑，也未模拟这些粒子或形态切换动画。没有把它们当作完整红皮时装模型。

## 主体模型仍未确认

补查角色主包 `a/c/ac415d1ddc0a1ff2` 的s0导入网格和实际材质对象：`body02`网格为22,263顶点，存在明确Renderer/Material指针，但其主材质使用 `lhmstandardcharacterclothadvanced_88a3bc2e.shader`。这不足以把s0直接归为本次ss0神品，故未交付它冒充目标红皮。

角色主包的7条独立索引材质和其余未单独索引的Material对象一并核对；列表分别记录于 `core-material-index.json` 和下次可复用的目录审计。完整时装身体和材质仍未确认。

## 2026-10-23 追加：神品配置与ss展示的直接关联

精确读取 `cutscene_fashion_ss_taotie.prefab`，其 ActorConfigs 的 player1/ExtraParam 为 `1210949`，与神品 `3403513` 引用的 ActorTemp 一致。现在可以确认神品占坑配置与 taotie ss 展示之间有直接关联；不能再描述为两者完全没有关联。证据保存于 `yunqing/cutscene-link.json`。

该展示仍按 ActorTemp 动态装载玩家身体。对场景内11个 SkinnedMeshRenderer 的全部外部网格和材质指针进行46个声明依赖内的限定追踪，11个网格和4个材质均已解析，未遗漏引用。但材质名为 `fx_mechbeacon_cyber_01/02/03/04`，不能据此认定这些场景网格就是神品角色身体。结果位于 `yunqing/body-trace.json`，复现脚本为 `tools/game-research/skins/yunqing_body_trace.py`。

只读查看安装目录旁的更新包头部，当前大包为 NVPF 容器，内部有 FPTH 段、路径记录及 VCDIFF 差分头。尚未实现或验证补丁解析器，也未从补丁恢复新身体。用户随后要求公开模型预览，先保存调查进度，优先完成独立脱敏网站。

## 验证与下一步

集中检查本轮已导出OBJ的面/UV/法线索引、PNG完整性、892个记录的对象范围及源指纹，并校验交付ZIP。目标安装始终只读；没有启动游戏、修改安装文件或执行游戏DLL。

复现：先复用索引按 `taotie|taotei|toatie|yunqing` 生成 `yunqing/candidate-paths.json`，再运行 `tools/game-research/skins/yunqing_probe.py`。该脚本只写 `yunqing/`。主调查的链剑、蓝梦和拳刃目标继续保留，新增目标没有替换原任务。

后续继续追时装主体和材质替换关系；需要实际对象/配置关联后，才能称为“云庆红皮完整模型已找到”。

## 2026-10-23 继续调查：实际专用材质与更新包目录

对 taotie/toatie/taotei 的模型、prefab及材质涉及的82个包，开始检查包内所有 Material 对象，包括没有独立资源路径的FBX内嵌材质。第一轮81包、5547个材质对象中，发现 `d/6/d639b8d5a09b6687` 的 `ch_ornament_hat_taotie_saibodoumao_01` 实际引用 `lx22standardcharacterclothtaotiess0.shader`（Shader pathID `-472636185917219721`）。因此已不只是孤立着色器：赛博兜帽配件有实际网格、材质和纹理。该配件包8个Mesh、2个Material、14个Texture2D及1个Texture2DArray，模型包围盒约为兜帽尺寸，不能当成完整身体。

第一轮还有1包的超大AssetBundle预加载目录超过16 MiB单次读取限制，正通过仅扫描已验证对象表、跳过该预加载目录的方式补查；原安全读边界不放宽。更广的英雄/武器主体与配件范围3781包正在进行，不把未扫描范围写成不存在。

`patch_catalog.py` 已结构化遍历8.54 GB NVPF更新包：19137条文件指纹记录、13581条操作记录，按声明长度精确到达文件末尾，未执行或应用差分。4155条kind=0记录的目标文件均已存在；云庆主角色包、特效共享包、Shader共享包和AppRes.info的当前MD5均等于目录中的第二个指纹。证据表明这几个目标已是该补丁的目标版本，未发现另一套尚未落盘的对应新文件。目录在 `yunqing/patch-catalog.json`；具体操作语义仍仅按观测记录，不把kind值武断映射为已验证的官方格式定义。

## 本轮全包扫描结果

已完成当前索引和磁盘完全对应的16247个资源包、84885个Material对象的扫描，最终0失败，覆盖共享包、场景包、效果包及内嵌材质。云庆专用身体Shader的实际材质引用仍只有赛博兜帽这一条，未找到可确认的完整时装身体/材质闭环。因此本轮没有向公开网站添加云庆模型。

最初19包失败是CAB `.resource` 资源节点命名不在原白名单。实际节点已检查，扩展为明确的 `.resS|.resource` 后补查全部成功；它们没有额外目标材质。`d8c3353ca601fff7` 的超大预加载目录采用跳过目录、继续扫描完整对象表中的Material的方法完成，没有放宽16 MiB单次读取和128 MiB按需解压工作量边界，也没有把跳过预加载目录写成跳过材质。

最终审计为 `material-scan/all-indexed-audit.json`、`material-scan/global-summary.json`；所有实际材质按包保存在 `material-scan/bundles/`。结束时再次核验安装版AppRes SHA256与来源一致。直接配置→ss过场关联也已回填到 `identity-evidence.json` 生成逻辑，避免后续复跑恢复为早期“完全未关联”的旧结论。

可执行复现：`python tools/game-research/skins/material_reference_scan.py --scope all-indexed`，失败补跑加 `--retry-failures`，再执行 `python tools/game-research/skins/summarize_material_scan.py`。已完成包按来源指纹复用，避免重复读取同一批数据。

## 已恢复部件预览（用户追加授权）

用户明确要求先展示已找到的兜帽、残影和特效，因此不再以缺少完整身体为由阻止部件预览。新增 `yunqing_preview_assets.py`、`yunqing_scene.py`、`build_yunqing_data.py`、`build_yunqing_page.py`，发布目录只接收匿名派生数据。

- 导出两片LOD0兜帽、最高LOD残影、所需特效网格、28个材质和47张纹理。依赖中的圆柱网格是粒子发射网格，不是隐藏身体。
- 解析展示prefab的84个粒子系统；另一个战斗实例不重复叠加。四段原始动画的全部绑定均解析成功，保留形态开关、切换位移和原始挂点姿态。
- 两个零时长状态片段以4秒预览窗口模拟粒子；两个切换片段保持原始1.3秒、1.4秒。按30Hz烘焙发射、寿命、颜色、大小、旋转、速度及序列帧UV。随机数固定，便于复核。
- 兜帽网格本身使用角色空间Z向上坐标，使用自身prefab的负90度X旋转。集中预览纠正了重复套用头骨矩阵导致横向偏移，以及后缀匹配误取切换片段的问题。
- 网页提供组合/兜帽/残影/特效、材质/白模/线框、四段形态、播放与进度、残影透明度、旋转、缩放、截图和全屏。页面标记“已恢复部件 · 非完整时装”。
- 限制：完整主体未找到，动态布料、残影顶点形变和场景折射未完整复原；Noise/Trail/SubEmitter/Collision/CustomData以及部分速度空间行为仍未完整实现。不能声称游戏内全效果还原。

私有对象对应表、源指纹和未支持模块在 `yunqing/preview-assets/`；网站不包含这些记录。用户新增自有服务器部署要求，已开始连接检查；SSH在密码校验前断开，尚未修改服务器或停止Naumi。后续部署状态写入 `public-viewer.md`。

继续追踪得到BoneSync内的精确主体路径 `assets/res/prefab/actor_visual_part/ch_m_taotie/ch_m_taotie_lv_ss0.prefab`。在再次校验源索引指纹后，当前549450条路径中精确匹配为0；找到9条同族效果prefab，但不能代替该主体。证据为 `preview-assets/body-skeleton-followup.json`。这证明效果设计有明确主体挂接目标，仍不能据此宣称已取到完整模型。

特效预览进一步分开场景折射遮罩与发光材质，避免直接显示原始白色遮罩；场景采样只包含本预览，不是游戏场景。保留反向Fresnel区间，另提供四段连续循环。集中浏览器检查修复了切换为白模/独立特效时采样到当前渲染目标的反馈问题。
