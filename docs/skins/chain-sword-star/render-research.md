# 链剑冰晶主材质的静态 Shader 证据

日期：2026-10-23。本轮目标是为本地预览提供实际通道和渲染状态依据。源安装只读，未启动游戏、执行 Shader 或加载游戏 DLL。以下公式来自编译后的 D3D11 字节码静态数据流，不是恢复出的完整 HLSL 源码，也不代表与游戏画面完全等效。

## 精确对象与来源

`wp_chainsword_bingjian_01_ui` 材质的 `m_Shader` 为 fileID 2 / pathID `1425148498618512780`，外部 CAB 为 `CAB-9fccbd5598a9de4edd5c3477ae34ca13`。逻辑路径为 `assets/1stparty/packageext/lwrp/shaders/lx22/charactersss/lx22standardcharacterclothicelianjian.shader`，实际内部名为 `LX22/General/Charactor/LX22_Standard_Character_Cloth_IceLianJian`。

| 字段 | 值 |
|---|---|
| 源包 | `5/b/5b3ef4d003274edb` |
| 源 SHA256 | `9a9031ade522512cb1cf9a32cbe7bc9afa630ffccfe45693c8884f579d00f5e4` |
| CAB 对象偏移 / 长度 | 7,870,128 / 3,597,904 bytes |
| 对象 SHA256 | `8d4ced37c30c3f0f3bd9dfb73536e9e998630ae55fe42bab81f7af47ea4580be` |
| 材质关键词 | `_USE_MATCAP_SPECULAR _USE_VOLUME_TEX` |
| 确切主变体 | VS blob 2 / PS blob 578，global keywords 为空 |
| PS DXBC SHA256 | `fab52bf8e3a51cdbc086c26b7b63a79c7ac5e67416cd6fdfc36a3401220825e0` |

输出目录：`artifacts/game-research/chain-sword-star/render-research/`。包含原始对象、完整类型树、材质原值、渲染状态、编译程序目录、精确变体 DXBC 与汇编、寄存器映射和 `channel-evidence.json` 行号摘录。

Shader 的唯一显式依赖是 fileID 1 / pathID 17，对应 `library/unity default resources`；只读取本 CAB 的外部引用表，没有自动加载该依赖对象。见 `declared-dependency-evidence.json`。

## 已确认的通道

寄存器绑定来自序列化类型树：`_MainTex=t9`、`_NormalSpecMap=t10`、`_GemParamMap=t11`、`_SpecMatcap=t12`、`_VolumeTexture=t13`。下表行号均指 `programs/p4-578-kShaderGpuProgramDX11PixelSM50.asm.txt`。

| 输入 | 实际用途 | 证据行 |
|---|---|---|
| `_NormalSpecMap.RG` | 切线法线 XY：`xy=(RG*2-1)*BumpScale`，`z=sqrt(1-min(dot(xy,xy),1))` | 93–111 |
| `_NormalSpecMap.B` | `diffuse=(1-B)*albedo`，`F0=lerp(globalF0Scalar,albedo,B)`；具有金属度式 F0/漫反射混合作用 | 119–122 |
| `_NormalSpecMap.A` | `roughness=1-(1-A)*GlossMapScale`，后续进入反射 cube LOD 与 BRDF 平方项 | 102–107、182–187 |
| `_GemParamMap.R` | `exp(-R*ScatterAbsorbtion)`；另参与折射位移/厚度计算 | 123–125、141–154 |
| `_GemParamMap.G` | 散射权重 `lerp(1,G,ScatterUseMask)`，当前材质 `ScatterUseMask=0` | 358–360 |
| `_GemParamMap.B` | matcap 权重：`matcap.rgb*SpecMatcapStr*B` | 138–140 |
| `_GemParamMap.A` | 体积纹理贡献权重 | 126–136、167 |
| `_MainTex.A` | 折射分支中 `lerp(refractedScene.rgb,rawMainTex.rgb,A)`；不是最终透明度 | 165–166 |
| `_Color.a` | 最终输出 alpha；本材质为 1 | 589 |

`albedo = MainTex.rgb * _Color.rgb`，本材质 `_Color.rgb=(0.5,0.5,0.5)`。这个调制先作用于 albedo/F0 分支；折射分支使用原始 `MainTex.rgb`，随后乘 `_RefractionStrength`。不能把上述局部分支公式当作完整最终像素公式。

`_SpecularModulate=(1.09,0.99,1)` 不是 RGB 高光色。PS 210–218 行为：`k=max(pow(max(dot(environmentSpecular,(.3,.5,.2)),0),x)-y,0)`，再用 `k` 调制环境高光。该变体没有读取 z。

体积纹理的局部计算为：

```text
volumeUV = baseUV * VolumeTextureParam.xy + Time.y * VolumeTextureParam.zw
a0 = sample(VolumeTexture, volumeUV).a
uv1 = volumeUV - normalize(viewDirectionTangent).xy * VolumeStrength * a0
v = sample(VolumeTexture, uv1)
volume = v.rgb * VolumeColor.rgb * v.a
         * saturate(NdotV - VolumeShrinkStrength) * GemParamMap.a
```

UV 动画见 VS blob 2 第 78–80 行。当前 `VolumeTextureParam=(4.67,6,.02,.02)`、`VolumeStrength=.24`、`VolumeShrinkStrength=.73`、`VolumeColor.rgb=(6.77935,15.88170,33.89676)`。`_ScatterColor.rgb=(47.93726,50.31038,95.87451)`，这些是高动态范围值，不应作为普通 0–1 色值直接截断。matcap UV 由顶点阶段的观察坐标与几何法线生成，当前变体没有用采样后的法线贴图重新生成 matcap UV。

## 状态与解析边界

主 Pass `ForwardLit` 的序列化状态是颜色 `ONE/ZERO`、ZWrite 1、ZTest 4；Cull 从 `_Culling` 取值，本材质为 2。材质禁用了 `Stealth` 与 `SHADOWCASTER`。完整状态及其他 Pass 保留在 `shader-render-states.json`。冰体的透视感包含场景纹理折射，不应仅靠降低最终透明度来模拟。

UnityPy 原始导出器未正确处理这个 Shader 的两个压缩程序段，初次报 `16516 is not a valid ShaderGpuProgramType`。已按 `(offset,size,segment)` 表恢复全部 1,376 个程序条目，校验两个解压段共 24,462,828 bytes、每条边界/哈希及无空洞无重叠的精确覆盖。只对局部关键词完全一致的四个变体（VS 2/290、PS 578/866）调用系统 `C:\Windows\System32\d3dcompiler_47.dll` 的 `D3DDisassemble`。未执行编译字节码；系统 DLL 指纹和输出哈希见 `disassembly-audit.json`。

`bingjian-main-shader.readable.shader.txt` 保留属性、状态和程序说明，但包含 DXBC 不支持反编译的提示，不能称为可复编译源码。当前确定的是静态采样、通道与局部公式；游戏全局光照、反射探针、摄像机场景纹理、曝光/色调映射、动画与完整 FX 没有还原或逐帧对照。预览依据这些数据改进，仍属离线重建。

集中验证 `verification.json` 已通过原始对象/段/程序/确切变体 DXBC 与反汇编的长度及 SHA256 校验。复现工具为 `render_shader.py`、`disassemble_shader.py`、`finalize_shader_evidence.py`；前两者先提取和静态反汇编，最后一者验证派生证据并更新汇总，不扩扫其他皮肤。
