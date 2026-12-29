# 永劫无间离线反汇编与配置逻辑核验报告

后续研究已扩展到动作表 DDBL、原生输入、声音反馈和字段定义调查。本报告保留初始配置与 Reflex 取证阶段；最新条目见 [开发参考库](reference/index.html)，当前进展与缺口见 [研究目标](research-goal.md)。

**研究日期：2026-10-23 · 目标版本：2026-10-20-21-00 · 结论状态：部分静态链路已确认**

本报告交付的是可复核的配置与二进制证据、一个 Reflex 插件接口的指令解读，以及它对 TN 实现取舍的影响。**没有恢复永劫无间完整源代码，也没有恢复游戏层的 Reflex 枚举转换或 worker 线程池算法。**

安装目录：`D:\Games\yjwj\Naraka\program`。本轮补充检查重新计算了全部 15 个研究文件的 SHA-256，均与第一轮 `probe.json` 一致。最新核验时间（UTC）：`2026-10-22T19:25:30.465220+00:00`。

## 1. 取得了什么

| 研究问题 | 实际成果 | 证据边界 |
| --- | --- | --- |
| Reflex 插件如何传参？ | 从 153 字节导出函数恢复参数搬运、44 字节结构体布局、可用性检查和返回分支；另核验 22 字节 wrapper | 属于普通原生 DLL 的小范围反汇编，不是游戏 C# 源码恢复 |
| 最终调用哪个 NVIDIA 接口？ | 内部适配层加载 `0xAC1CA9E0`，与官方 `NvAPI_D3D_SetSleepMode` 接口编号一致；随后转发上下文与结构体指针 | 形成有直接指令支持的静态识别；没有执行驱动调用 |
| 游戏 `reflexMode=0/1/2` 的含义？ | 本地值为 `1`；同版本系列 Streamline SDK 的枚举为 0/1/2 | 游戏 JSON 到 SDK 参数的转换仍未知，不能把 SDK 枚举当成已证实的游戏枚举 |
| 插帧配置叫什么？ | 确认 `enableDlssG`，并确认实际 FSR3 键存在 `enbale...` 拼写 | 字段和值已确认，运行时读取、覆盖顺序和效果尚未确认 |
| 两个启动线程键怎样作用？ | 确认位置和值；发现 Intel 型号级 worker 数建议文件 | 没有恢复线程池创建、上下限、输入采样时点或建议文件的读取链 |
| 主程序和 metadata 可否直接标准解析？ | 已识别非标准 metadata 头、高熵样本，以及主 DLL 空原始节／`.vmp*` 载荷布局 | 尚未恢复自定义格式、保护载荷或方法映射；不能据此断言配置无效 |

本文用“**事实**”表示本地文件字节或官方定义可直接支持的内容；“**推断**”表示根据多项证据得到的解释；“**未知**”表示还没有连接起来的调用链或运行时行为。伪代码由指令归纳，变量名和类型是说明用途的重建名称，不是原作者源代码。

## 2. 方法、来源与可复现性

检查对象分三层：配置原文、PE 节和导出表、目标函数附近的 x86-64 指令。主文件以 SHA-256 固定版本；目标字符串采用 ASCII 与 UTF-16LE 精确匹配；metadata 熵只计算各文件前 1 MiB，单位为 bit/byte。字符串未命中只适用于这些编码、拼写和受检文件。

| 证据编号 | 本地位置 | 用途 |
| --- | --- | --- |
| E01 | `artifacts/game-research/probe.json` | 15 文件指纹、PE 节、metadata 头、目标字符串偏移和首次反汇编 |
| E02 | `artifacts/game-research/report-evidence.json` | 本轮 15 文件指纹复核、逐条指令 bytes/RVA/文件偏移、片段指纹、版本和配置行号 |
| E03 | `tools/game-research/probe.py` | 第一轮只读探针脚本；不加载游戏 DLL |
| E04 | `docs/performance/game-research.md` | 初始调研摘要和范围记录 |
| E05 | 本报告附录文件指纹 | 独立于构建产物的版本定位表 |

E01 文件本身的 SHA-256：`b237db80c1d93be8c911c9f86b3bad436044b6af495cd2da8cb79f9e3173d870`。E02 为本地忽略产物，报告正文已内嵌必要证据；移动 HTML 后仍可阅读。原始游戏二进制和完整派生代码未复制到仓库。

工具：Python `3.12.10`、pefile `2024.8.26`、Capstone distribution `5.0.9`；该 wheel 的 Python binding 自报 `5.0.7`，核心 API 自报 `(5, 0, 1280)`。保留真实版本差异，不把包名版本和绑定版本混为一谈。依赖位于项目的 `tools/game-research/python/`。[工具来源见 S5、S6。](#10-公开来源)

第一轮探针复现命令：

```powershell
python tools/game-research/probe.py "D:\Games\yjwj\Naraka\program"
```

命令读取指定文件并更新项目忽略目录中的 JSON，不执行游戏、插件或驱动代码。研究期间没有启动游戏、注入进程、操作反作弊模块或修改游戏文件；官方网页查询只涉及公开接口文档，没有上传本地游戏内容。

## 3. 配置与 worker 建议文件

### 3.1 画质配置的直接字节证据

文件：`NarakaBladepoint_Data/QualitySettingsData.txt`，1,398 字节。JSON 对象为 `/l22SystemQualitySetting`。偏移为键名第一个 ASCII 字节的位置，从文件起点按 0 计数，不是 JSON 字符索引。

| JSON 字段 | 本地原值 | 键名偏移 | 类型 |
| --- | --- | --- | --- |
| `reflexMode` | `1` | `0x391` | 整数 |
| `enableDlssG` | `true` | `0x1D5` | 布尔 |
| `enbaleFSR3FrameInterpolation` | `false` | `0x2B1` | 布尔 |
| `lxFsr3Mode` | `1` | E01 selected_fields | 整数 |
| `frameBoostDlssG` | `0` | E01 selected_fields | 整数 |
| `frameTargetDlssG` | `120` | E01 selected_fields | 整数 |
| `frameRateLimit` | `-1` | E01 selected_fields | 整数 |
| `vSyncCount` | `0` | E01 selected_fields | 整数 |

**事实：**FSR3 字段是 `enbaleFSR3FrameInterpolation`，其中 `enbale` 是安装文件的真实拼写。程序应修改已经存在的键，不能自动新增一个“纠正拼写”的键并把写入成功视为游戏采纳。

**未知：**没有恢复 JSON 反序列化后到渲染设置的调用链；没有证明上述整数的所有合法值、设置之间的覆盖次序或当前渲染后端是否读取每一字段。目录中的 FG/Reflex 组件名称与字段共同提供实现线索，不能替代运行时效果证据。

### 3.2 启动配置

文件：`NarakaBladepoint_Data/boot.config`，813 字节。

```text
第  7 行，键偏移 0x08B：customized-thread-max=8
第 28 行，键偏移 0x2ED：input-worker-thread=1
```

从字面可以提出“worker 数上限”及“输入 worker 开关”的研究假设，但**字面名称不是算法证据**。本次没有找到它们的解析函数、消费点、默认回退、覆盖来源或线程对象，不能确认 `1` 是布尔开关、计数还是其他约定。

### 3.3 CPU 型号级 worker 数

`NarakaBladepoint_Data/StreamingAssets/IntelCPU.cfg` 共 399 字节，标题为 `Intel CPU Preset Worker Thread Counts`，列格式说明为 `CPUBrand, Recommended number of worker threads`。这是一份可直接读取的建议表。

| 文件行号 | CPU 型号 | 建议 worker 数 |
| --- | --- | ---: |
| 9 | 12th Gen Intel(R) Core(TM) i9-12900K | 7 |
| 10 | 12th Gen Intel(R) Core(TM) i7-12700K | 8 |
| 11 | 12th Gen Intel(R) Core(TM) i5-12600K | 5 |
| 14 | 13th Gen Intel(R) Core(TM) i9-13900K | 7 |
| 17 | Intel(R) Core(TM) Ultra 7 1003H | 5 |
| 20 | Intel(R) Core(TM) Ultra 9 285K | 7 |
| 21 | Intel(R) Core(TM) Ultra 5 230F | 5 |

**推断：**该表的值不表现为简单的“逻辑核心数减一”公式，设计意图更接近型号调优。**未知：**没有证据把此文件直接连接到 `customized-thread-max`，也未确认当前运行路径一定读取这份表。不能将表中的建议直接等同于当前生效的线程数。

## 4. Reflex：指令、参数布局与伪代码

### 4.1 定位与地址约定

目标文件：`NarakaBladepoint_Data/Plugins/x86_64/GfxPluginNVIDIAReflex.dll`。

| 项目 | 值 |
| --- | --- |
| SHA-256 | `4fa395f4e0ed9af9354d43eed8e50d6aefb2a48df45a4c6b5749383f49e58764` |
| 导出名 | `NvReflex_Plugin_SetSleepMode` |
| PE 首选 ImageBase | `0x180000000` |
| 函数入口 RVA / 文件偏移 | `0x1CB0` / `0x10B0` |
| 片段范围 | RVA `0x1CB0`–`0x1D48`，含末尾 `ret`，共 153 字节 |
| 片段 SHA-256 | `9c5045970d3129b5ce1087d44fffcee8589a05e923f1ec92f9ec32bfc2931133` |

RVA 是相对于模块映像基址的地址。文件偏移定位磁盘上的字节；它与 RVA 不应混用。这里把 Capstone 解码基址设为 RVA，因此指令中的直接跳转／调用目标也显示为 RVA。首选 VA 可由 `ImageBase + RVA` 算出，但并未观测实际加载地址或 ASLR 后地址。

### 4.2 导出函数原始指令

下面是本次实际文件的 153 字节片段，列依次为 **RVA、机器码、助记符、操作数**。

```asm
00001CB0  40 53                         push    rbx
00001CB2  55                            push    rbp
00001CB3  56                            push    rsi
00001CB4  57                            push    rdi
00001CB5  48 83 ec 68                   sub     rsp, 0x68
00001CB9  48 8b 05 b0 93 00 00          mov     rax, qword ptr [rip + 0x93b0]
00001CC0  48 33 c4                      xor     rax, rsp
00001CC3  48 89 44 24 50                mov     qword ptr [rsp + 0x50], rax
00001CC8  41 0f b6 e9                   movzx   ebp, r9b
00001CCC  41 0f b6 f0                   movzx   esi, r8b
00001CD0  8b fa                         mov     edi, edx
00001CD2  0f b6 d9                      movzx   ebx, cl
00001CD5  e8 46 f5 ff ff                call    0x1220
00001CDA  48 85 c0                      test    rax, rax
00001CDD  74 51                         je      0x1d30
00001CDF  80 3d 44 94 00 00 00          cmp     byte ptr [rip + 0x9444], 0
00001CE6  74 48                         je      0x1d30
00001CE8  33 c9                         xor     ecx, ecx
00001CEA  48 8d 54 24 20                lea     rdx, [rsp + 0x20]
00001CEF  48 89 4c 24 20                mov     qword ptr [rsp + 0x20], rcx
00001CF4  48 89 4c 24 28                mov     qword ptr [rsp + 0x28], rcx
00001CF9  48 89 4c 24 30                mov     qword ptr [rsp + 0x30], rcx
00001CFE  48 89 4c 24 38                mov     qword ptr [rsp + 0x38], rcx
00001D03  48 89 4c 24 40                mov     qword ptr [rsp + 0x40], rcx
00001D08  89 4c 24 48                   mov     dword ptr [rsp + 0x48], ecx
00001D0C  48 8b c8                      mov     rcx, rax
00001D0F  c7 44 24 20 2c 00 01 00       mov     dword ptr [rsp + 0x20], 0x1002c
00001D17  88 5c 24 24                   mov     byte ptr [rsp + 0x24], bl
00001D1B  40 88 74 24 25                mov     byte ptr [rsp + 0x25], sil
00001D20  89 7c 24 28                   mov     dword ptr [rsp + 0x28], edi
00001D24  40 88 6c 24 2c                mov     byte ptr [rsp + 0x2c], bpl
00001D29  e8 52 0c 00 00                call    0x2980
00001D2E  eb 03                         jmp     0x1d33
00001D30  83 c8 ff                      or      eax, 0xffffffff
00001D33  48 8b 4c 24 50                mov     rcx, qword ptr [rsp + 0x50]
00001D38  48 33 cc                      xor     rcx, rsp
00001D3B  e8 b0 44 00 00                call    0x61f0
00001D40  48 83 c4 68                   add     rsp, 0x68
00001D44  5f                            pop     rdi
00001D45  5e                            pop     rsi
00001D46  5d                            pop     rbp
00001D47  5b                            pop     rbx
00001D48  c3                            ret
```

关键事实：`0x1CC8`–`0x1CD2` 保存输入寄存器；`0x1CD5` 调用尚未进一步恢复的辅助函数，返回空值或全局标志为 0 时走 `0x1D30` 返回 `-1`；`0x1CEF`–`0x1D08` 清零连续 44 字节；`0x1D0F` 写入版本常量；`0x1D17`–`0x1D24` 写入四个参数；`0x1D29` 调用 `0x2980`。

函数前后还含寄存器保存、栈空间和保护值检查。本报告不从这些编译器生成指令推断游戏业务逻辑。

### 4.3 由 ABI 与结构定义还原参数

Microsoft x64 ABI 的前四个整数／指针参数依次位于 `RCX`、`RDX`、`R8`、`R9`。这与入口保存低字节／32 位参数的指令相符。[S1]

| 结构偏移 | 写入宽度／值 | 来源 | 与公开 NVAPI V1 定义的对应 |
| --- | --- | --- | --- |
| `+0x00` | 32 位 `0x0001002C` | 指令立即数 | 版本 1、结构大小 `0x2C = 44` |
| `+0x04` | 8 位 | 第 1 参数 `CL → BL` | `bLowLatencyMode` |
| `+0x05` | 8 位 | 第 3 参数 `R8B → SIL` | `bLowLatencyBoost` |
| `+0x08` | 32 位 | 第 2 参数 `EDX → EDI` | `minimumIntervalUs` |
| `+0x0C` | 8 位 | 第 4 参数 `R9B → BPL` | `bUseMarkersToOptimize` |
| 其他位置 | 清零 | 44 字节初始化 | 对齐空间和保留字段 |

表中“偏移、宽度、来源”来自本地指令；字段名与单位来自 NVIDIA `NV_SET_SLEEP_MODE_PARAMS_V1` 定义。字段顺序、写入宽度和 44 字节大小共同支持该结构识别。[S2]

**解读伪代码；省略编译器栈保护和寄存器保存：**

```c
int32_t reconstructed_SetSleepMode(
    uint8_t low_latency, uint32_t minimum_interval_us,
    uint8_t boost, uint8_t use_markers)
{
    void* context = helper_at_0x1220();  // 具体获取过程未恢复
    if (context == NULL || global_flag_at_0xB12A == 0)
        return -1;

    byte params[44] = {0};
    write_u32(params + 0x00, 0x0001002C);
    params[0x04] = low_latency;
    params[0x05] = boost;
    write_u32(params + 0x08, minimum_interval_us);
    params[0x0C] = use_markers;
    return adapter_at_0x2980(context, params);
}
```

这段函数没有读取 JSON，也没有一个接受游戏 `reflexMode` 枚举的参数。即便第 1 参数曾来自某个模式值，其转换仍发生在本片段以外。

### 4.4 新增证据：识别下游 NVAPI 接口

同一 DLL 中 `0x2980` 的小型适配层读取缓存的函数指针；缓存为空时，经函数指针查询编号 `0xAC1CA9E0`；随后把上游传入的两个参数放回 `RCX`、`RDX` 并间接调用。下面只列关键连续区间，两个区间之间有省略；完整 193 字节局部记录保存在 E02。

```asm
000029AD  48 8b 1d 74 ba 00 00          mov     rbx, qword ptr [rip + 0xba74]
000029B4  48 85 db                      test    rbx, rbx
000029B7  75 29                         jne     0x29e2
000029B9  48 8b 05 c8 87 00 00          mov     rax, qword ptr [rip + 0x87c8]
000029C0  48 85 c0                      test    rax, rax
000029C3  74 16                         je      0x29db
000029C5  b9 e0 a9 1c ac                mov     ecx, 0xac1ca9e0
000029CA  ff d0                         call    rax
000029CC  48 89 05 55 ba 00 00          mov     qword ptr [rip + 0xba55], rax
000029D3  48 8b d8                      mov     rbx, rax
000029D6  48 85 c0                      test    rax, rax
000029D9  75 07                         jne     0x29e2
000029DB  b8 fd ff ff ff                mov     eax, 0xfffffffd
000029E0  eb 48                         jmp     0x2a2a

; 下列为另一个连续区间，中间的指令未在报告中展开
00002A03  48 8b d7                      mov     rdx, rdi
00002A06  48 8b ce                      mov     rcx, rsi
00002A09  ff d3                         call    rbx
```

NVIDIA 官方 `nvapi_interface.h` 将 **`0xAC1CA9E0` 对应为 `NvAPI_D3D_SetSleepMode`**。[S3] 结合上一节的参数结构，可以把 `0x2980` 静态识别为该接口的适配调用路径。这比只看导出函数名更强，但仍不是该接口已在当前游戏会话执行的证据。

```text
游戏 JSON reflexMode
    └─ 转换／分支／调用位置：未知
         └─ NvReflex_Plugin_SetSleepMode(low, interval, boost, markers)
              └─ 44 字节 NV_SET_SLEEP_MODE_PARAMS_V1
                   └─ 0x2980 适配层 → 编号 0xAC1CA9E0
                        └─ NvAPI_D3D_SetSleepMode（官方接口表对应）
```

### 4.5 Wrapper 的可用性分支

文件：`NarakaBladepoint_Data/Plugins/x86_64/GfxReflexPluginWrapper.dll`。同名导出 RVA `0x16F0`、文件偏移 `0xAF0`。22 字节片段 SHA-256：`1e925aa4c827bc7a0f6c2ad071dab73cf8955ca660db88cca3415b412926388b`。

```asm
000016F0  80 3d 41 40 00 00 00          cmp     byte ptr [rip + 0x4041], 0
000016F7  75 06                         jne     0x16ff
000016F9  b8 ff ff ff ff                mov     eax, 0xffffffff
000016FE  c3                            ret
000016FF  48 ff 25 e2 3f 00 00          jmp     qword ptr [rip + 0x3fe2]
```

```c
// 结构性解读；全局标志的设置流程未在本片段中恢复。
if (global_flag_at_0x5738 == 0)
    return -1;
tail_call(function_pointer_at_0x56E8, original_arguments);
```

**事实：**存在条件失败和间接转发路径。**推断：**这是 wrapper 的就绪／可用性门控。DLL 文件存在本身不能证明该分支当前放行，更不能证明当前渲染后端采用此路径。

### 4.6 为什么仍不能把游戏值 2 直接叫作 Boost

本地 `sl.reflex.dll` 的 PE 文件版本为 `2.7.2.0`；其名称字符串 `slReflexSetOptions`、`slReflexSleep` 的文件偏移分别为 `0x23220`、`0x23210`（E02）。公开 Streamline **v2.7.2** 的 `sl_reflex.h` 确有枚举 `eOff`、`eLowLatency`、`eLowLatencyWithBoost`，按 C/C++ 顺序分别取 0、1、2。[S4]

SDK 定义解决了“SDK 怎么表示模式”，没有解决“游戏怎样保存和转换模式”。本次未找到 `QualitySettingsData.reflexMode → sl::ReflexMode` 或 `reflexMode → low_latency / boost` 的读取与转换代码。因此游戏值 `2` 的含义保持未知；TN 保留现有值 `1`，不自动强制写 `2`。

## 5. 主 DLL 与 metadata：实际结构

### 5.1 文件组合与普通托管源文件

安装目录中存在三份 `GameAssembly*.dll`、三份 `UnityPlayer*.dll` 和两份 `il2cpp_data*/Metadata/global-metadata.dat`。目录检索未找到游戏 `.cs`、`.pdb` 或 `Assembly-CSharp.dll`。**推断：**该安装采用 IL2CPP 原生构建的结构，不能按普通托管程序集直接读取游戏 IL。

以下表来自 E01 的 PE 节头。所谓“原始大小 0”是 `SizeOfRawData=0`，不等于该 RVA 在运行时永远没有代码。

| 文件 | PE 入口 RVA | `.text/.rdata` 原始字节数 | 主要有文件载荷的节 | 节 RVA | 文件偏移 | 载荷字节数 |
| --- | --- | --- | --- | --- | --- | ---: |
| `GameAssembly.dll` | `0x12409e61` | 0 / 0 | `.vmp1` | `0x123f1000` | `0x400` | 132,133,888 |
| `GameAssembly_Super.dll` | `0x1427768b` | 0 / 0 | `.vmp1` | `0x140dc000` | `0x400` | 113,412,608 |
| `GameAssembly_Super_IBT.dll` | `0x1b0658cc` | 0 / 0 | `.vmp2` | `0x14f68000` | `0x400` | 121,719,808 |
| `UnityPlayer.dll` | `0x320c71e` | 0 / 0 | `.vmp1` | `0x2d31000` | `0x600` | 18,713,600 |
| `UnityPlayer_LVB.dll` | `0x44f98ef` | 0 / 0 | `.vmp2` | `0x3750000` | `0x400` | 19,731,968 |
| `UnityPlayer_LVB_IBT.dll` | `0x3f8e23c` | 0 / 0 | `.vmp3` | `0x3cbf000` | `0x400` | 21,972,480 |

**事实：**以上六份主 DLL 的原始 `.text/.rdata` 都是空节，有数据的大节名称为 `.vmp*`。**推断：**存在打包／保护转换，原始代码布局不能直接从空节导出。单凭节名无法完整确定保护版本、具体编码、运行时重建过程或全部算法。没有执行任何展开、注入或反作弊绕过操作。

### 5.2 两份 metadata 头

| 项目 | 普通 metadata | super metadata |
| --- | --- | --- |
| 文件字节数 | `92,476,000` | `80,908,000` |
| 头 4 字节 | `33 25 CA 57` | `B3 E0 F3 57` |
| 前 1 MiB Shannon 熵 | `7.9998481887` | `7.9998131941` |
| 全文件标准 magic 搜索 | `AF 1B B1 FA` 未命中 | `AF 1B B1 FA` 未命中 |
| 常见明文名字 | 4 项均未命中 | 4 项均未命中 |

头部各 32 字节原样：

```text
normal: 33 25 CA 57 4C EC 35 72 2D 38 AF 99 EF 82 3E 60
        79 00 06 88 56 43 68 BA 2E D2 FF 99 DF 5A 89 8F
super : B3 E0 F3 57 68 86 18 72 E9 F4 42 9A 5F 0E 05 63
        49 FE A1 88 56 43 68 BA 2E D2 FF 99 DF 5A 89 8F
```

“4 项名字”指 `Assembly-CSharp`、`mscorlib`、`UnityEngine`、`System.String`。高熵意味着样本字节分布接近均匀，**不能单独证明使用某种加密，更不能确定密钥或解码算法**。

标准 Il2CppDumper 解析器先读取 32 位 sanity 并比较 `0xFAB11BAF`，不匹配会拒绝输入。[S7] 本地文件头不满足这个前置条件；本次没有仅仅“改 magic”后伪称恢复，也没有取得类型定义、方法 RVA 或字段默认值表。

### 5.3 目标字符串检索覆盖与限制

E01 对 15 个指定文件检索了以下 6 个精确键，分别采用 ASCII 与 UTF-16LE：`reflexMode`、`enableDlssG`、`enbaleFSR3FrameInterpolation`、`enableFSR3FrameInterpolation`、`customized-thread-max`、`input-worker-thread`。

画质／boot 配置命中如第 3 节；六个主 DLL 和两份 metadata 中没有这些明文命中。前一轮还对 `globalgamemanagers`、`globalgamemanagers.assets`、`resources.assets`、`StreamingAssets/performance.json` 做过目标扫描，但它们不在 E01 的 15 文件指纹表中，本报告不把该补充扫描提升为可跨版本复现的主要证据。

未命中可能有多种原因，例如字符串编码、分段、压缩、保护转换或消费代码位于其他资源。本轮没有区分这些可能性，所以没有从“搜不到”推导“游戏不读取此配置”。

## 6. 对 TN 算法与产品行为的实际影响

下表记录本地 TN 实现的选择，属于 **TN 自己的实现决策**，不应包装成“逆向获得的永劫源码算法”。

| 领域 | TN 当前取舍 | 依据与不能声称的内容 |
| --- | --- | --- |
| Reflex | 保留配置原值，不把 `2` 硬编码为游戏开启加 Boost | 插件和 SDK 已理解，游戏枚举转换仍缺失；不能声称强制 Boost 必然降延迟 |
| DLSS / FSR3 插帧 | 通过预览差异和备份提供关闭候选；兼容已存在的 FSR3 键拼写 | 字段存在已确认；写文件成功不是运行时采纳，更不是 FPS/延迟收益 |
| 启动线程键 | 不自动改 `customized-thread-max` 或 `input-worker-thread` | 没有线程池消费代码或基准测量；拒绝用核心数量公式替代证据 |
| 进程调度 | baseline、AboveNormal、每物理核一个逻辑线程的 CPU Sets 仍是待测候选 | 这些来自 Windows 进程控制与实际拓扑，不是游戏线程池算法；不把最忙线程猜作主线程 |
| 可逆性 | 会话记录实际原值，游戏文件保留原件及 hash，冲突时报错 | 降低试验副作用的工程机制，不构成性能改进证明 |
| 结果判断 | 需要相同场景的可核验对照结果 | 本轮未运行游戏，未测得帧时间、输入延迟或 FPS 提升 |

实现定位：`src-tauri/src/game_profile.rs` 的 `plan` 与文件事务；`src-tauri/src/performance.rs` 的会话候选／原值恢复；`src-tauri/src/watchdog.rs` 的既有调度正确性修复。反汇编没有提供证据支持“任意 CPU 全局关闭 SMT”“随机绑定主线程”“清缓存必然提帧”等结论。

## 7. 已完成与仍缺少的内容

**已完成：**关键配置的实际拼写、值和偏移；两个普通插件导出函数的精确指令；Reflex V1 参数布局；NVAPI 接口编号交叉核验；同版本 Streamline 枚举定义；主 DLL 和 metadata 结构边界；15 文件 hash 复核；TN 保留／候选／拒绝猜测的决策依据。

**尚未恢复：**游戏 JSON 的类型定义与枚举转换；`reflexMode` 各值的实际分支；两个 boot 键的读取和线程池算法；IntelCPU.cfg 的消费点；自定义 metadata 格式；主程序保护载荷中的业务方法；运行时渲染路径与驱动调用结果。

继续核验若要提升这些结论，关键缺口是“字段的读取／转换／消费链”以及经授权的可恢复同场景测量；把更多文件列出来、套用 SDK 常量或只看到 API 返回成功，都不能填补这些缺口。本报告不包含完整游戏源码、全量反编译输出或游戏性能验收结论。

## 8. 文件指纹附录

以下均为安装目录下的相对路径。全部 15 项已在本轮重新读取并比对一致；任何游戏更新后均应重新核验偏移和结论。

| 文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `version.txt` | 16 | `87fe4f20c9bfae79d7e17963b1793c4fe2561cda753924a51446cc668c71d643` |
| `NarakaBladepoint_Data/QualitySettingsData.txt` | 1,398 | `e7587f97945b41cb9a9f3236190eb89dafcfb615bbee747fea4a6cbd484f5650` |
| `NarakaBladepoint_Data/boot.config` | 813 | `a387ab3415f2c07ae42ec497e8c7455df4081100592e282ea372dc6f6231efe4` |
| `NarakaBladepoint_Data/StreamingAssets/IntelCPU.cfg` | 399 | `7cfdeaec2ff02407187b668184dc3c4cb72379ea53b10b8c4dc034fb1d094c8e` |
| `GameAssembly.dll` | 132,146,168 | `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0` |
| `GameAssembly_Super.dll` | 113,424,888 | `cd82103e27c2a5ee4b74b7427e0601f70a9ddf0a332b44fa0d13e0b03bdf534c` |
| `GameAssembly_Super_IBT.dll` | 121,732,096 | `50a4f3c99746f661ef986cda3daedefbf6800feebd8a78d257b38c032d4092d9` |
| `UnityPlayer.dll` | 18,727,416 | `043cb9886e23dee9ba570236758d870311bf299f1fac9d1ea955fef92bb102da` |
| `UnityPlayer_LVB.dll` | 19,745,272 | `b6bf577c6b65102f092fa62f714edda419b4b89c98dbfdb4a2ad4265b2556ddd` |
| `UnityPlayer_LVB_IBT.dll` | 21,985,792 | `05525aa6bb31d0b4f9a5e2a5e37a5dd96b5e1cfcebe5d50acfa61fe2821b85d7` |
| `NarakaBladepoint_Data/il2cpp_data/Metadata/global-metadata.dat` | 92,476,000 | `9582efc7c89ea5cfdb502e0c75c899b512db985180acbd31abed7d4695310a96` |
| `NarakaBladepoint_Data/il2cpp_data_super/Metadata/global-metadata.dat` | 80,908,000 | `2aeb323117a2ea5387f973e6d3d264d1fefe8b37d625ff84aa145c8f5383e97d` |
| `NarakaBladepoint_Data/Plugins/x86_64/GfxReflexPluginWrapper.dll` | 27,640 | `2ee74f7676867684ac783f6c9a86b6edff4f6eca6aa55ff1668ba85d6525d537` |
| `NarakaBladepoint_Data/Plugins/x86_64/GfxPluginNVIDIAReflex.dll` | 49,440 | `4fa395f4e0ed9af9354d43eed8e50d6aefb2a48df45a4c6b5749383f49e58764` |
| `sl.reflex.dll` | 198,112 | `c5c5619f41570d83a5f14cfa3584e7c360cd49b8ab2bbe2fe5a56d097c7fef8e` |

## 9. 片段定位附录

| 片段 | 文件 | RVA / 文件偏移 | 本地保存范围 | 片段 SHA-256 |
| --- | --- | --- | --- | --- |
| `plugin_export` | `GfxPluginNVIDIAReflex.dll` | `0x1cb0` / `0x10b0` | 153 字节 | `9c5045970d3129b5ce1087d44fffcee8589a05e923f1ec92f9ec32bfc2931133` |
| `wrapper_export` | `GfxReflexPluginWrapper.dll` | `0x16f0` / `0xaf0` | 22 字节 | `1e925aa4c827bc7a0f6c2ad071dab73cf8955ca660db88cca3415b412926388b` |
| `nvapi_adapter` | `GfxPluginNVIDIAReflex.dll` | `0x2980` / `0x1d80` | 193 字节 | `13bc562cde612c4ec9ec79abd4d7052702f7465e4d53347896b670881132c274` |

报告中的 helper 名称只标识地址。本文没有给未知辅助函数补写业务含义。E02 记录的指令文件偏移可以与十六进制查看器逐字节核验；本报告没有要求或使用游戏运行时内存。

## 10. 公开来源

所有公开网页访问用于解释格式和 SDK 语义；它们不包含本地游戏证据。访问日期：2026-10-23。引用采用原始官方文档或开源项目，不采用论坛配置传言。

- **S1** [Microsoft x64 calling convention](https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention?view=msvc-170)：前四个整数／指针参数寄存器约定。
- **S2** [NVIDIA NVAPI 结构定义与 SetSleepMode 声明](https://docs.nvidia.com/nvapi/nvapi_8h_source.html)：公开页 `NV_SET_SLEEP_MODE_PARAMS_V1`，源码标注约 17529–17578 行；用于字段顺序、类型及接口形态核验。
- **S3** [NVIDIA 官方 nvapi_interface.h](https://raw.githubusercontent.com/NVIDIA/nvapi/main/nvapi_interface.h)：`NvAPI_D3D_SetSleepMode` 对应 `0xac1ca9e0`；本次读取版本约第 361 行。该 main 链接可变，报告已保留所用编号事实。
- **S4** [NVIDIA Streamline v2.7.2 sl_reflex.h](https://raw.githubusercontent.com/NVIDIA-RTX/Streamline/v2.7.2/include/sl_reflex.h)：第 30–38 行枚举；固定版本比对本地文件版本 `2.7.2.0`，不等同于证明游戏映射。
- **S5** [Capstone 官方发布](https://github.com/capstone-engine/capstone/releases)：反汇编工具来源。
- **S6** [pefile 项目](https://github.com/erocarrera/pefile)：PE 解析工具来源。
- **S7** [Il2CppDumper Metadata.cs](https://raw.githubusercontent.com/Perfare/Il2CppDumper/master/Il2CppDumper/Il2Cpp/Metadata.cs)：构造函数先校验 `0xFAB11BAF`；用于说明标准解析入口条件。

---

报告仅包含必要的小范围指令、结构摘要和本地指纹。HTML 使用自包含样式，无外部脚本、字体、图片或分析服务；可离线打开，浏览器打印可保存为 PDF。
