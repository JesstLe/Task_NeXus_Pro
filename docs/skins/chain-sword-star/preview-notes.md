# 链剑神品 2312127：离线预览模块

最新更新：主刃已接入3段真实展示动作（54条TRS轨道/段、16骨骼GPU蒙皮），提供片段选择、播放与时间轴；配件静态，动作期间隐藏未绑定冰水层。详细实现和限制见[续查报告](continuation.md)。本文前两轮中“骨骼动画未恢复”是当时状态，完整人物动作与战斗粒子仍未恢复。

2026-10-23。配置身份依据主调查的 `name-evidence.md`；当前配置名为【占坑】。正式商品名称、上架状态不能由预览确认。工作目录保留原任务的 `chain-sword-star` 命名，页面已改为“链剑神品 · 2312127”。

## 已实现

- `tools/game-research/skins/build_preview.py` 读取派生的 `export/manifest.json`，生成 `artifacts/game-research/chain-sword-star/preview/index.html`。
- 内嵌 10 个原始网格与 1 个主刃/配件组合视图；主刃 pathID `-4571312367449093429`、配件 pathID `-7515988328550622986`。组合保留原始坐标，共 12,102 顶点、6,514 三角面，没有猜测 runtime 变换。
- 主体以原始 UV 使用已确认 `_MainTex` 对应的 `wp_chainsword_bingjian_d`，纹理 pathID `-2610321893294531355`。第一轮只保存并展示参数图；第二轮已将静态Shader证据确认的通道接入材质模式，具体范围见下文。
- 从主 CAB 的 `SkinnedMeshRenderer -> m_Mesh / m_Materials` 建立 5 个冰水 FX 网格的真实材质绑定；从导出材质读取 `_MainTexture`、`_SecondTexture`、`_MaskTexture`、`_DistortTexture`、ScaleOffset、Scroll、Tint、相关开关。提供关闭、原始几何线框、贴图参数近似三种状态；纹理滚动可手动播放/暂停。
- `preview_viewer.js` 是直接编写的 WebGL 查看器；模型、主色和 FX 纹理内嵌，不依赖 CDN，也不加载任何游戏 DLL。支持拖动、方向键、缩放、重置、保存当前 PNG。
- 47 张贴图（35 张原导出、3 张核心贴图、9 张共享效果贴图）的缩略图与联系表；5,127 条完整导出记录，可按类型、分支、名称、资源路径、pathID 筛选并打开导出文件。
- `bingjian-main-preview.png` 是较早生成的三视角软件渲染图，采用每面主色均值，仅适合辨认形状。`bingjian-rendered-preview.png` 则使用浏览器实际渲染截图，左右区分主体与 FX 参数近似。
- `preview/portable.html` 是用于下载包的独立单文件版本，保留同一查看器、内嵌几何与渲染贴图，移除素材清单/贴图画廊，隐藏 OBJ 导出链接并清除对应外部路径。`portable-audit.json` 的静态引用检查为 0 个外部依赖；未重复执行完整浏览器验收。

## 首轮集中验证

`verify_preview.cjs` 使用新建的独立无头 Chrome 上下文，不关闭或复用其他会话。实际 `file://` 打开验证通过：

- 15 张用于着色的纹理加载；无脚本异常、WebGL 错误或外网请求。
- 主体旋转、重置、5 个 FX 网格切换、纹理滚动与暂停通过。
- `zhulong` 对照不继承 `bingjian` 主色和 FX。
- 主网格 pathID 搜索精确命中 1 条；390px 移动端无页面横向溢出。
- 截图：`preview/browser-assembled.png`、`browser-fx.png`、`browser-mobile.png`、`webgl-main.png`、`webgl-fx.png`。
- 机器可读结果：`preview/browser-verification.json`。源 bundle SHA256、对象偏移、pathID、导出 OBJ/纹理 SHA256、采用的 FX 材质属性都记入 `preview/preview-audit.json`。

## 明确未完成与限制

完整专用 Shader、材质层组合/遮罩精确语义、游戏最终曝光、骨骼动画、粒子系统和运行时 prefab 变换未恢复。第一版 FX 加算亮部偏白，保存在 `preview/baseline-v1/`，后续修正见下文。不可称为游戏内最终画面。未启动游戏、未执行游戏 DLL，未修改安装目录。

## 第二轮：材质语义与 HDR 改进

用户明确要求继续接近游戏内效果后，本模块集中完成材质改进，没有扩展到未验证的主剑动画。

- 修复第一版的实际错误：`water_01` 使用 `_MainTex` / `_MainTexColor`，其 alpha 为 `0.070588`，RGB 混合为 `SrcAlpha / OneMinusSrcAlpha`；第一版统一走 `_MainTexture` 白色 fallback 和 `One` 源混合，造成了错误白片。现在按实际属性分流，并分别应用源 RGB/Alpha Blend 枚举。
- 增加独立“材质近似”模式，保留“主色贴图”“纯色网格”。默认主刃、配件按各自材质绘制，冰水叠层可关闭或切换线框。
- 使用半浮点离屏目标累加 HDR，再统一映射到显示色域，避免多个 HDR 叠层在 8 位缓冲内逐次截白。当前 tone map 是离线查看器的保色映射，不声称是游戏原最终调色。
- 主 Shader 的 D3D11 像素程序 `p4-578-kShaderGpuProgramDX11PixelSM50.asm.txt` 静态反汇编确认：`_nx.RG` 是法线 XY；`B` 控制 diffuse 与 F0 混合；`A` 参与 `1-(1-A)*GlossMapScale`；`_mask.B` 是 Matcap 权重，`A` 是 Volume 权重，`R` 用于吸收衰减及厚度。`G` 仅在 `_ScatterUseMask=1` 时参与，本材质为 0。
- 原 `_VolumeTexture` 的 alpha 用于视角 UV 偏移，二次采样结果乘 `VolumeColor * alpha * saturate(NdotV-VolumeShrinkStrength) * Gem.A`；已按该公式实现。Matcap 使用从 `common_character_res` 导出的真实 `crystal_common_04_d`，乘 `_SpecMatcapStr` 和 `Gem.B`。
- `_Color.rgb` 乘主色；`MainTex.A` 是原场景折射颜色混合，不能当作主材质透明度。原场景颜色缓冲不可用，因此没有伪造该折射 pass。`_SpecularModulate` 是环境高光的指数/阈值，不是 RGB tint，已去掉颜色乘法误用。
- Matcap UV 使用未受贴图扰动的几何法线；完整游戏顶点程序的投影仍未等价移植。主体依材质 `_Culling=2` 开启背面剔除，FX 按其 `_Cull` / `_Culling` 值切换。
- 实际可确认的 shader 通道公式与仍近似的部分写入 `preview/preview-audit.json`。仍近似：离线光照、全局 dielectric F0、直接光 BRDF、散射角度项、Matcap 投影、FX 层组合和最终曝光。不能据此声称 1:1 恢复。
- 另一路已提取 water appear/idle 真曲线，但属于 `fx..._16` 与 `fx..._15` 等另一组网格，且播放器状态为 disabled。本轮未将它们套用到名字相似的现有 5 个网格，也不声称游戏会自动按 appear→idle 播放。

第二轮最终集中验证通过：Chrome 实际启用半浮点 HDR；27 张用于渲染的纹理加载，5 个 FX 网格，纯色/主色/材质三模式、旋转、FX 开关、纹理滚动、搜索和 390px 移动端检查均通过，零脚本/WebGL 错误与零外网请求。实际截图与组合图已更新；`portable.html` 保留同一代码，静态外部引用检查为 0。中间曾遇到 GLSL 保留字 `packed` 的编译错误，已改名并重新完整通过，最终不是仅语法推定。

`highlight-comparison.json` 记录同尺寸 FX 截图中 RGB 三通道均不低于 250 的像素从 7,545 降到 0；这是截白改善的辅助证据，不是与游戏效果相符的量化结论。以最终 `browser-verification.json`、`preview-audit.json` 和 `bingjian-rendered-preview.png` 为本轮交付记录。

## 复现

```powershell
& 'C:/Users/Administrator/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe' tools/game-research/skins/build_preview.py
node tools/game-research/skins/verify_preview.cjs
& 'C:/Users/Administrator/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe' tools/game-research/skins/build_preview.py --compose-only
& 'C:/Users/Administrator/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe' tools/game-research/skins/build_preview.py --portable-only
```

可直接用浏览器打开 `preview/index.html`。素材下载链接需保留相邻的 `export/` 和 `shared-textures/` 目录。当前还提供仅 `127.0.0.1` 监听的临时 HTTP 预览：`http://127.0.0.1:8786/preview/index.html`；服务不是部署，不保证跨会话存续。
