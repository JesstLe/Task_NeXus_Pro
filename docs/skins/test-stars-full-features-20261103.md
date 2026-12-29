# 谪星动态参数与日式庭院进度

目标：完成妆发、载机、超频炽光与超载锋芒的可见参数响应及播放；保留自动应用、随机、自由漫游。根据用户新参考，将建筑街区改成樱花、朱红楼阁、富士山式远山与晚霞庭院，人物地面必须重新验证脚底无遮挡。

## 已完成资源定位与导出

- 妆发：16套 `hair_custom_data_01–16` typed配置；原始LOD0发丝Mesh的vertex color G携带0/1/2/4/8/16/32/64区域标记，配套HairIDs为位掩码。新增导出完整颜色、UV1、骨权重和bindpose，旧OBJ遗漏了这些信息。
- 载机：主体callback明确给出9个 `fx_ch_f_japan_yaodaoji_lv_ss2_01–09.prefab`；分别在5/c/5c851bafca6c83f7和f/6/f655df17fdf8e7aa。每个含不同部件、m_Pieces/m_Bones、3组姿态及idle/appear/thrust等动画和材质分组。
- 炽光：头发prefab实例loader明确关联 `fx_ch_f_japan_yaodaoji_hair02_02_lv_s16` 和 `fx_ch_f_japan_yaodaoji_hair_lv_s16`。源规则控制额外头发层/粒子的显隐。
- 锋芒：武器实例loader关联 `fx_wp_balade_saiboss`（高阶25个粒子发射器、4个网格层）和 `_01`（普通2个粒子发射器、5个网格层）；源0/1规则分别选择两组。
- `export_star_feature_prefabs.py` 已导出16个prefab图（含3个原主体）、236个含LOD的Mesh和146张实际引用贴图。仅5处CustomReflectionTex为CubeMap未按Texture2D读取，预览将使用场景环境反射；其余资源无未解析组件。
- 处理了明确的外部Mesh流：按所属bundle节点与offset/size定向读取，保留读前后来源stat校验。处理了DMAT `Terminus / FAKE_ASM` 空终止标记，并要求typed读取完整消费对象字节；没有执行游戏代码。

## 模块状态

1. 已连接原始顶点分区与16套挑染参数、发饰材质；新增真实运行时面部与16套妆容。
2. 已导入9套载机部件、3组姿态与源星格索引映射，并接上材质参数。
3. 已重建两组头发/武器特效的贴图层、发射器生命周期/曲线与播放；正在核验材质和粒子透明通道。
4. 已建参考风格庭院、更新镜头、按脚底实际顶点对齐地面；正进行最终写实渲染检查。
5. 待统一完成数值边界、0/1开关、帧间运动、重开与渲染对照验证，再打包交付。

仍须区分“恢复源数据”和“完成视觉实现”；不以任意颜色或虚构粒子冒充游戏源效果。

## 已实现的动态模块（进行中的渲染核验）

`compile_star_features.py` 已按原prefab实例挂点、LOD0网格、完整骨权重和bindpose编译56个网格层，其中47个载机部件，覆盖9套造型；204个真实ParticleSystem编译为批量网格发射器，总预分配容量1323粒子，未伪造替代发射器。源Default/Thrust/InAir姿态使用m_PoseGroups内kind=0四元数生成形态键，姿态切换决定推进/滞空发射器显隐。

`blender_build_star_features.py` 和 `tn_star_runtime.py` 已导入模型、分区发色、发饰、额外头发层、普通/高阶武器网格和粒子。原规则的载机索引按9个资源列表映射，炽光/锋芒采用0/1源规则切换。支持生命周期、初始速度/颜色/尺寸/旋转、形状、发射频率和burst、生命周期曲线、纹理动画、UV扰动/滚动及帧间更新。复杂Noise、专有Shader的层合成与参考值仍属于近似；不声称执行了原游戏渲染器。

渲染检查发现现代特效使用 `_Layer0/1MainTex/SecondTex` 与 `_MutatableProp` 四个颜色/透明槽，最初只识别通用MainTexture会产生不透明灰片。现已补上两层纹理、对应源rule颜色/Alpha、DistortTex及滚动参数，并按纹理黑区/Mask形成透明发光层。须使用修正后的图核验，不能沿用第一次灰片渲染。

## 妆容与运行时面部

完整面部另由 `ch_f_face_ui.prefab` 的AvatarMeshAsset运行时生成，包含4041顶点面部、842顶点眼睛、1126顶点睫毛。已定位到a/2/a2ddc57ac521814d并导出完整源顶点、UV、骨权重与材质。

e/5/e50ef81ba77ae51a中的 `avatar_face_custom_data_archive.bytes` 包含确切的 `female_asian_yaodaoji_ss2` 基础档与16套 `_01–16` 星格妆容。严格解析每档329个参数ID及成对float数值；原主体callback只覆盖列出的31个参数，其余取基础ss2档。`avatar_face_custom_config_data_archive` 提供参数到肤色/眉毛/眼影/睫毛/瞳色/唇色以及骨骼控制的映射。

`compile_star_face_geometry.py` 恢复76个Avatar骨骼及252个匹配的控制绑定，按完整父子关系、原始delta pose和稀疏权重生成16套面部形态。中性矩阵 `world * bindpose` 与单位矩阵最大误差为5.83e-7，确认了坐标与绑定次序，不是手工重捏脸。

AvatarFace_Cosmetic表把基础妆容物品ID映射到cosmetic archive键；已据此导出10个化妆资源条目、16张原始纹理，包括机械姬眉毛、眼影、睫毛、虹膜和皮肤细节。`blender_build_star_face.py` 已导入三件面部模型、16套形态键，并将原参数对应到材质节点；贴图区间使用AvatarFaceData的眉毛/眼影/唇部区域。该部分仍须以渲染核对贴花覆盖、肤色及眼睛位置。

## 写实布景迭代

已搭5层朱红楼阁，曲面瓦顶、屋脊、檐椽、栏杆和窗格，樱花使用独立五瓣花几何与曲线枝干；新增远山岩体/雪线及远景雾。地面物理上表面为Z=0，人物真实可见顶点最低点校准到Z=0.012，未放中央展台。

从Poly Haven公共API下载了5个明确CC0资产、13张贴图/环境图（约49MB），包括灰瓦、树皮、石路、岩石和4k晚霞HDR；来源及哈希保存在garden-assets/manifest.json，许可链接https://polyhaven.com/license。首轮渲染的树冠较稀、天空坐标不正确、远山峰顶出画；已提高花簇密度、弯曲枝干、增加远景林带，修正World使用Normal方向采样HDR，并调整远山及全景构图，待最终渲染核验。

## 材质与景深修正

`blender_polish_sakura.py` 根据实际通道数据修正BC5法线：RG为XY，重建正Z；NormalBentMap的BA属于额外弯曲法线，不能当普通法线B使用。眉毛和唇妆原图遮罩在R而不是Alpha，已修正；虹膜从原独立贴图重映射到原材质的IrisDail区域，避免只采样中央黑瞳。

粒子变色组全部声明 `applyFlags=1`，原Color32的Alpha字节为0。该组仅覆盖RGB，不能把0乘到粒子自身Alpha上；现保留原始发射器/生命周期透明包络，只按星格覆盖RGB。

庭院新增真实林地和草地PBR、摄影晚霞HDR、批量细草/落花、散布樱树林及更宽缓的侵蚀雪山。人物2米内不散布花瓣/草，地面不加展台。原摄影HDR是灰色暮色，已更换为 `qwantani_sunset_puresky`；新增资产仍通过Poly Haven API明确下载并记录哈希和CC0来源。

按用户新要求，侧栏已移除“当前还原范围”整块解释及其三行文字；实现限制仅在工程说明中记录。增加“妆发近景”和“载机背面”快捷视角。
