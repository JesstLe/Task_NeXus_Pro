# 永劫无间关键配置的离线证据核验

更新：2026-10-23。安装路径：`D:\Games\yjwj\Naraka\program`；`version.txt` 为 `2026-10-20-21-00`。

本次只读离线检查配置、PE 结构、IL2CPP 元数据和两个普通 Reflex 插件的少量目标指令。不加载或执行游戏 DLL，不启动游戏，不注入、不读写运行时进程，不操作反作弊模块，也未上传任何游戏文件。用户已允许离线研究自定义格式/混淆；没有把非标准 magic 直接视为禁止研究，但也不能凭它猜出枚举或线程算法。

## 当前可用于产品决策的结论

| 项目 | 本地直接证据 | 确定程度与处理 |
| --- | --- | --- |
| `reflexMode` | JSON `/l22SystemQualitySetting/reflexMode` 当前为整数 `1`，键字节偏移 `0x391` | 字段及原值已确认；游戏层 `0/1/2` 到 SDK 参数的转换尚未确认。保留原值，不将 `2` 自动解释成“开启+Boost”。 |
| `enableDlssG` | 同对象中的布尔值 `true`，偏移 `0x1D5`；同目录存在 `nvngx_dlssg.dll`、`sl.dlss_g.dll` | 配置字段和 FG 组件存在已确认；没有取得受保护游戏代码的读取/应用调用链。仅作为可预览、可恢复的待测候选，不宣称离线证明运行时生效。 |
| FSR3 插帧 | 实际键拼写为 `enbaleFSR3FrameInterpolation`，布尔值 `false`，偏移 `0x2B1`；`lxFsr3Mode=1` | 必须兼容已存在的真实拼写，不能擅自改为正确英文键；同样没有运行时生效证明。 |
| `customized-thread-max` | `boot.config` 第 7 行、偏移 `0x8B` 当前为 `8`；安装包附带 `StreamingAssets/IntelCPU.cfg` 的型号级 worker 线程建议 | 已确认配置存在；没有确认此键控制哪个线程池、是否被运行时覆盖、有效范围及与 IntelCPU.cfg 的连接。不能用“逻辑核减一/物理核数”推导自动值。 |
| `input-worker-thread` | `boot.config` 第 28 行、偏移 `0x2ED` 当前为 `1` | 已确认键和值；尚未获得其线程生命周期、优先级、输入采样时点与延迟收益证据。保留原值。 |

## 已获得的插件调用证据

`GfxPluginNVIDIAReflex.dll` 是可直接解析的普通 PE。`NvReflex_Plugin_SetSleepMode` 导出入口 RVA `0x1CB0`、文件偏移 `0x10B0`。少量指令显示：

- 首参数低字节写入结构体偏移 `+4`，第三参数低字节写入 `+5`。
- 第二个 32 位参数写入 `+8`，第四参数低字节写入 `+12`。
- 结构体头写入 `0x1002C`，然后调用 RVA `0x2980`。

该布局与 NVIDIA 公开 `NV_SET_SLEEP_MODE_PARAMS_V1` 对应：`bLowLatencyMode`、`bLowLatencyBoost`、`minimumIntervalUs`、`bUseMarkersToOptimize`。结合官方字段定义，可以确认此插件接口接受独立的低延迟/Boost/帧间隔参数；它没有直接接收一个游戏 JSON `reflexMode` 整数。因此仍缺少**游戏字段到插件参数的转换代码**，不能从 SDK 枚举直接证明游戏枚举。

`GfxReflexPluginWrapper.dll` 同名导出入口 RVA `0x16F0`、文件偏移 `0xAF0`；它检查插件已加载状态，未加载时返回 `-1`，成功路径为间接跳转。不能把 DLL 文件存在解释为该渲染路径当前已启用。

本地 `sl.reflex.dll` 文件版本为 `2.7.2.0`，包含 `slReflexSetOptions`、`slReflexSleep` 等名称。NVIDIA 官方 Streamline `ReflexMode` 的枚举顺序是 `eOff=0`、`eLowLatency=1`、`eLowLatencyWithBoost=2`；这是**SDK 定义**，并非本次已经验证的游戏 JSON 定义。

官方依据：

- [NVIDIA NVAPI SleepMode 字段](https://docs.nvidia.com/nvapi/struct___n_v___s_e_t___s_l_e_e_p___m_o_d_e___p_a_r_a_m_s.html)：低延迟、Boost、最小帧间隔是不同参数；Boost 请求较高 GPU 时钟，不保证每种负载均有收益。
- [NVIDIA Streamline Reflex 头文件](https://github.com/NVIDIA-RTX/Streamline/blob/main/include/sl_reflex.h)：SDK 枚举和选项结构。

## Worker 线程建议的本地证据

`StreamingAssets/IntelCPU.cfg` 的标题为 Intel CPU Preset Worker Thread Counts，内容列出：

| CPU 型号 | 文件中的建议 worker 数 |
| --- | ---: |
| i9-12900K | 7 |
| i7-12700K | 8 |
| i5-12600K | 5 |
| i9-13900K | 7 |
| Core Ultra 7 1003H | 5 |
| Core Ultra 9 285K | 7 |
| Core Ultra 5 230F | 5 |

这些值不是简单的总逻辑核数公式。文件标题及数字是直接证据，但尚不能断言该文件的建议会直接写到 `customized-thread-max`，也不能断言当前版本一定读取它。对于新的游戏内候选，需要先补齐读取链或用用户明确授权的可恢复配置 A/B 测量验证；本轮没有进行游戏实测。

## 元数据与主程序结构

- 安装为 IL2CPP：三份 `GameAssembly*.dll`、三份 `UnityPlayer*.dll`、两份 `global-metadata.dat`；没有检索到 `Assembly-CSharp.dll`、游戏 `.cs` 或 `.pdb` 文件。
- 两份 metadata 头 4 字节分别为 `33 25 CA 57`、`B3 E0 F3 57`，文件内未发现标准 IL2CPP magic `AF 1B B1 FA`。第一 MiB 字节熵分别约 `7.999848`、`7.999813`；没有明文 `Assembly-CSharp`、`mscorlib`、`UnityEngine`、`System.String` 或目标配置字段。
- [Il2CppDumper 的标准解析器](https://github.com/Perfare/Il2CppDumper/blob/master/Il2CppDumper/Il2Cpp/Metadata.cs) 在构造函数首先检查 `0xFAB11BAF`。本地数据不能直接交给标准头解析器得到字段/方法映射；本次未将它的错误当作已经完成反编译。
- `GameAssembly.dll` 中 `.text`、`il2cpp`、`.rdata` 等节原始文件大小为 0，载荷在 `.vmp1`；UnityPlayer 同样将原 `.text/.rdata` 留空，载荷集中 `.vmp*`。普通 PE 导出/反汇编不能直接恢复这些原节里的配置处理逻辑。
- 对元数据和六个主 DLL 做了目标字符串的 ASCII/UTF-16 精确扫描，未检出五个配置字段；另扫 `globalgamemanagers`、`globalgamemanagers.assets`、`resources.assets`、`StreamingAssets/performance.json`，同样无目标明文。
- 以上说明需要额外的离线格式/保护层分析才能继续，而不是证明这些配置无效。本轮尚未恢复自定义元数据格式或保护载荷，未宣称获得游戏源代码。

## 工具、复现和输出

- Python `3.12.10`；pefile `2024.8.26`；下载的 Capstone distribution `5.0.9`，该 wheel 自报 Python binding `5.0.7`，底层 API 版本 `(5, 0, 1280)`，如实保留这一版本差异。
- 依赖仅存于项目 `tools/game-research/python/`，通过 pip 下载官方开源发布，不安装系统包。来源：[Capstone releases](https://github.com/capstone-engine/capstone/releases)、[pefile](https://github.com/erocarrera/pefile)。
- 可复现脚本：`python tools/game-research/probe.py "D:\Games\yjwj\Naraka\program"`。
- 逐文件原始结果与少量指令放在被忽略的 `artifacts/game-research/probe.json`；仓库仅保存此摘要和只读脚本，不复制游戏二进制或完整游戏代码。

## 文件指纹

指纹对应本次实际读到的文件；后续游戏更新必须重新核验，不能跨版本沿用枚举或偏移。

| 相对安装目录的文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `version.txt` | 16 | `87fe4f20c9bfae79d7e17963b1793c4fe2561cda753924a51446cc668c71d643` |
| `NarakaBladepoint_Data/QualitySettingsData.txt` | 1398 | `e7587f97945b41cb9a9f3236190eb89dafcfb615bbee747fea4a6cbd484f5650` |
| `NarakaBladepoint_Data/boot.config` | 813 | `a387ab3415f2c07ae42ec497e8c7455df4081100592e282ea372dc6f6231efe4` |
| `NarakaBladepoint_Data/StreamingAssets/IntelCPU.cfg` | 399 | `7cfdeaec2ff02407187b668184dc3c4cb72379ea53b10b8c4dc034fb1d094c8e` |
| `GameAssembly.dll` | 132146168 | `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0` |
| `GameAssembly_Super.dll` | 113424888 | `cd82103e27c2a5ee4b74b7427e0601f70a9ddf0a332b44fa0d13e0b03bdf534c` |
| `GameAssembly_Super_IBT.dll` | 121732096 | `50a4f3c99746f661ef986cda3daedefbf6800feebd8a78d257b38c032d4092d9` |
| `UnityPlayer.dll` | 18727416 | `043cb9886e23dee9ba570236758d870311bf299f1fac9d1ea955fef92bb102da` |
| `UnityPlayer_LVB.dll` | 19745272 | `b6bf577c6b65102f092fa62f714edda419b4b89c98dbfdb4a2ad4265b2556ddd` |
| `UnityPlayer_LVB_IBT.dll` | 21985792 | `05525aa6bb31d0b4f9a5e2a5e37a5dd96b5e1cfcebe5d50acfa61fe2821b85d7` |
| `NarakaBladepoint_Data/il2cpp_data/Metadata/global-metadata.dat` | 92476000 | `9582efc7c89ea5cfdb502e0c75c899b512db985180acbd31abed7d4695310a96` |
| `NarakaBladepoint_Data/il2cpp_data_super/Metadata/global-metadata.dat` | 80908000 | `2aeb323117a2ea5387f973e6d3d264d1fefe8b37d625ff84aa145c8f5383e97d` |
| `NarakaBladepoint_Data/Plugins/x86_64/GfxReflexPluginWrapper.dll` | 27640 | `2ee74f7676867684ac783f6c9a86b6edff4f6eca6aa55ff1668ba85d6525d537` |
| `NarakaBladepoint_Data/Plugins/x86_64/GfxPluginNVIDIAReflex.dll` | 49440 | `4fa395f4e0ed9af9354d43eed8e50d6aefb2a48df45a4c6b5749383f49e58764` |
| `sl.reflex.dll` | 198112 | `c5c5619f41570d83a5f14cfa3584e7c360cd49b8ab2bbe2fe5a56d097c7fef8e` |
