# bingjian 共享贴图依赖研究

日期：2026-10-23（Asia/Shanghai）。范围仅为链剑 `wp_chainsword_bingjian` 候选的三张明确贴图，不据贴图名称推断稀有度、中文名或上线状态。

## 结论

三张贴图确实存在于当前安装文件，已从共同资源包精确导出为 1024×1024 RGBA PNG，同时保留全部 11 级 mip 的原始 BC7 字节。依据是 AppRes 索引的完整逻辑路径、解压 CAB 中相同容器路径、Texture2D pathID 和有效 m_StreamData 范围，非单纯关键词匹配。

导出位置：`artifacts/game-research/chain-sword-star/shared-textures/`。

- `wp_chainsword_bingjian_d.png`
- `wp_chainsword_bingjian_mask.png`
- `wp_chainsword_bingjian_nx.png`
- 各文件对应的 `.texture-data.bin`（完整 BC7 mip 链）
- `texture-preview.jpg`（三个 PNG 的并排缩略预览，非游戏最终渲染）

`_mask` 与 `_nx` 的通道含义、正常着色方式应结合材质和 shader 判断；没有把它们标为普通 RGB 成品图或擅自重建法线。

## 来源与范围证据

源文件（全程只读）：

`D:\Games\yjwj\Naraka\program\NarakaBladepoint_Data\StreamingAssets\c\o\common_item3_res`

- 源长度：1,243,271,168 bytes。
- 源 SHA256：`8f301a8c137c6ba0bdba87d1fba1c222d18eeee4587a6d4d8c4e69c7ca27ab90`。
- 流式计算源 MD5，与 AppRes 索引记录一致；源 SHA256 同样通过流式读取计算。
- CAB：`CAB-8921229b190bf27380d221b139588b6d`；635,696 bytes；解压总流偏移 0。
- CAB SHA256：`abda9b9040ba6caac7a6584e811a78874644272d5e61d5e8e6e2222338bbfe25`。
- resS：`CAB-8921229b190bf27380d221b139588b6d.resS`；1,965,205,440 bytes；解压总流偏移 635,696。
- 总解压长度 1,965,841,136 bytes；15,058 个块；节点连续覆盖，无空洞或重叠，最后压缩块恰好对应源文件结尾。

逻辑路径共同前缀为 `assets/res/item/weapon_total/chainsword/wp_chainsword_bingjian/materials/`。

| 文件 | Texture2D pathID | 对象 CAB 字节偏移 | 对象长度 | resS 字节偏移 | 流长度 |
|---|---:|---:|---:|---:|---:|
| wp_chainsword_bingjian_d.png | -2610321893294531355 | 272728 | 208 | 11534576 | 1398128 |
| wp_chainsword_bingjian_mask.png | 1258704059184800334 | 272936 | 212 | 12932704 | 1398128 |
| wp_chainsword_bingjian_nx.png | -3996029921540273802 | 273152 | 212 | 14330832 | 1398128 |

上述偏移全部为字节，resS 偏移不能直接用于原始压缩包。每个来源块的原文件偏移、压缩长度、解压流偏移、解压块 SHA256 见 `metadata-block-audit.json` 和 `textures-block-audit.json`。`texture-audit.json` 还保存对象 SHA256、原始纹理 SHA256、PNG SHA256、CAB 标识和 AppRes 完整路径对应信息；`directory-audit.json` 保存完整块目录和目标路径的索引偏移。

## 实现与资源使用

新脚本 `tools/game-research/skins/shared_textures.py` 复用既有 `skin_probe.py` 的已验证 AppRes 索引解析，不修改原动作解码器。

1. 先读取目录并核验整个源文件的流式指纹。
2. 确认元数据 CAB 仅约 636 KB、resS 约 1.97 GB。
3. 只解出元数据涉及的 5 个块，由 UnityPy 1.25.2 解析三个明确逻辑路径。
4. 根据三个 Texture2D 的 m_StreamData，只解出 33 个相交纹理块并截取明确范围。
5. 使用 UnityPy 的 BC7 转换产生 PNG，默认按 UnityPy 纹理导出的垂直翻转约定输出；原始字节没有改变。

实际解压块合计 4,893,568 bytes，读取这些块的有效压缩字节合计 4,011,860 bytes，所选单块最大 131,072 bytes。完整源文件只为 SHA256/MD5 顺序读取，未整包载入内存，未输出完整 resS。源码设置目录、单块、元数据/范围总内存等上限，并在长度、flags、填充、节点覆盖和源修改时间不一致时停止。

复现（工作目录 `E:\Documents\WorkSpace\TN`）：

```powershell
# 只核验指纹、读取块目录，不解出纹理。
& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' tools/game-research/skins/shared_textures.py

# 顺序处理元数据和目标三张纹理，写入上述隔离派生目录。
& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' tools/game-research/skins/shared_textures.py --export
```

## 集中验证与未完成项

本模块完成后进行一次集中验证，记录为 `verification.json`：

- 三份原始纹理和 PNG 的 SHA256 与导出审计一致。
- Pillow 完整 PNG 校验通过，三张均为 1024×1024。
- BC7（TextureFormat 25）每块 16 bytes，11 级 mip 链的预期长度为 1,398,128 bytes，与全部原始范围完全一致。
- RGB/alpha 统计有效；预览人工目视可见冰晶样式的展开贴图，无空白或统一坏色块。
- 原始源文件大小、最后修改时间保持不变。
- 未启动游戏、未加载或执行游戏 DLL、未修改安装文件。

本模块不确认“神品/红皮”、中文皮肤名、是否尚未上架；这些须由另行解析的皮肤配置行与模型/材质依赖对应。游戏 shader 的最终效果、动态特效与游戏内渲染也不在此次贴图导出验证中。
