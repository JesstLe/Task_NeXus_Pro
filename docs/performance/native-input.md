# 原生输入链静态研究

更新：2026-10-23。当前增量是**输入 API 表面与普通 SDL 的可读短链**；主游戏输入采样实现、事件到战斗状态的消费者仍未恢复。

## 范围与复现

本轮枚举安装目录根级及 `NarakaBladepoint_Data/Plugins/x86_64` 的 137 个 `.dll/.exe/.sys` 文件名和大小，定向读取 22 个 allowlist 文件。文件名枚举不等于内容解析。反作弊模块和用途不明确的 libenvsdk 未纳入内容读取；未启动游戏、加载 DLL、访问进程或注入代码。源目录只读，产物写入工作区。

```powershell
& 'C:\Users\Administrator\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' tools/game-research/native_input_probe.py 'D:\Games\yjwj\Naraka\program' --write-docs
```

默认仅写 `artifacts/game-research/native-input/summary.json`；`--write-docs` 同时生成本记录与 `reference/entries-input-native.json`，不生成 portal、不修改其他条目。22 个源 SHA256 已固定在脚本中；源缺失或 hash 改变立即失败，不能沿用旧偏移。依赖复用 `tools/game-research/python` 的 pefile / Capstone，不执行目标文件。

产物记录工具版本、源 hash、PE machine、节表、完整普通/延迟导入、导出、有限 API 字符串命中、定向调用引用与必要的指令摘录。所有 RVA、磁盘偏移和首选 VA 明确区分。

## 主要发现

| 路径 | 已取得 | 未证明 |
| --- | --- | --- |
| 主 EXE + 3 个 GameAssembly + 3 个 UnityPlayer | PE 节表；所有 `.text` 的 `SizeOfRawData=0`；UnityPlayer 三版均保留 Raw Input / 消息循环导入 | VM 载荷中的采样函数、实际启用的 DLL 版本、运行时调用关系 |
| `SDL.dll` | machine `0x14c`（32 位）；7 个命名导出的有界指令图；PollEvent→PumpEvents/PeepEvents；缓存读取与计时分支 | 与 64 位主游戏进程的输入消费关系；真实加载者；间接事件后端 |
| 其他普通插件 | 文件指纹、导入/导出表；部分 `.text` 计时 IAT 引用和短例程 | 高频输入采样、延迟收益或战斗逻辑用途 |

### Unity 原生输入表面

`UnityPlayer.dll` 的 `GetRawInputData` 导入槽 RVA 为 `0x3c53ab8`，名称文件偏移为 `0x1c59f2`；`RegisterRawInputDevices` 分别为 `0x3c53aa8` / `0xf2463a`。这属于导入表证据，不是函数反汇编。Microsoft 的 [Raw Input 说明](https://learn.microsoft.com/en-us/windows/win32/inputdev/about-raw-input) 描述注册和 WM_INPUT 读取的一般 API 关系，不能替代游戏调用证据。

当前未取得注册 flags、目标设备、窗口、线程、处理频率、输入队列更新点及其与攻击/闪避/振刀状态机的关系。22 文件导入中未找到 XInput/DirectInput 命名入口；定向 XInputGetState/XInputGetKeystroke 字符串搜索未命中。SDL 的 `DirectInputCreateA` 字符串位于 `0x43286`，未追到实际解析/调用点。上述阴性结果不排除动态查找或受保护内容。

### SDL 可读调用链与架构边界

`SDL_PollEvent @ 0x6b70` 在 `0x6b76` 直接调用 `SDL_PumpEvents @ 0x6b20`，在 `0x6b99` 调用 `SDL_PeepEvents @ 0x67f0`。PumpEvents 在 `0x6b3e` 调用 `[eax+0x130]`，这是当前未解析的回调；`0x6b5f` 条件路径尾跳 `SDL_JoystickUpdate @ 0x2ba00`。未用猜测的函数名替代该回调。

`SDL_GetKeyState @ 0x6eb0` 可选写出 `0x143`，返回缓存 VA `0x68148980`；`SDL_GetMouseState @ 0x7ea0` 读全局 word/byte。它们的短函数体没有即时 OS 输入读取调用，缓存写入路径仍未知。

`SDL_GetTicks @ 0x3af20` 分支调用 timeGetTime 或 QPC；含 1000 常量和内部算术例程 `0x3c680`。`SDL_WaitEvent` 存在调用 SDL_Delay(10) 的等待分支，但不能把它解释为主游戏输入轮询周期。

虽然位于 x86_64 目录，SDL 本身为 32 位 PE；主 EXE 为 64 位。Microsoft 明确说明 [64 位进程不能直接加载 32 位 DLL 执行](https://learn.microsoft.com/en-us/windows/win32/winprog64/running-32-bit-applications)。选定的 22 个模块中未找到 SDL 静态/延迟导入者，SDL.dll 定向字符串仅命中它自身；同目录存在 32 位播放器也不证明它们使用 SDL。因此这里是安装文件中的可读输入库代码，尚非主游戏输入链证据。

### 计时导入的用途边界

`GfxReflexPluginWrapper.dll` 的 `.pdata` 范围 `[0x2194,0x2240)` 中，QPC 调用位于 RVA `0x21ea` / file offset `0x15ea`。整个短例程混合系统时间、PID、TID、QPC 和局部地址，生成值及其取反；含 `0x2b992ddfa232` 常量，表现为 CRT 安全 cookie 初始化形态。用途解释是模式推断，原始函数符号未知。不能把这样的 QPC 命中计入 Reflex 输入采样链或延迟改善证据。

## 指令边界与校验范围

- x64 普通模块只在文件可读 `.text` 中定向寻找 `FF 15/25 disp32`；从 `.pdata` RUNTIME_FUNCTION 开始解码并检查目标指令边界。未覆盖所有调用编码和动态函数指针，不声称穷尽。
- x86 SDL 从真实导出入口按条件跳转遍历，限制 2048 字节/512 条指令；函数调用不自动递归。间接目标未解、尾跳出窗口保留记录，不以首次 ret 猜整个函数范围。
- 主 EXE、UnityPlayer、GameAssembly 的 VM/保护节未反汇编。虚拟节没有磁盘字节时不让 RVA 回落到 PE 头伪造代码。
- 本批脚本成功核验 22 个固定指纹并输出 7 个 SDL 导出图；文档条目引用生成前检查真实 ID。没有运行目标 DLL 或游戏实机验证。

## 下一步

1. 获得同版本可合法使用的公开符号、普通构建或输入后端文档后，优先找 Unity Raw Input IAT 的实际可读调用者。
2. 若普通模块出现确定的 SDL 加载引用，沿该调用者核对角色；否则不把它连接到主游戏。SDL 内可继续定位 `+0x130` 回调赋值、缓存写入以及计时初始化。
3. 将原生采样事件连接到现有输入配置/跨状态缓存条目需要真实消费者代码；资源命名、DLL 导入、数值相似都不足以完成该连接。

## 固定文件指纹

下表仅为本轮 22 个实际读取文件；完整相对路径在 summary.json 和脚本 allowlist。插件名均位于 `NarakaBladepoint_Data/Plugins/x86_64`。

| 文件 | PE machine | SHA256 |
| --- | --- | --- |
| `NarakaBladepoint.exe` | `0x8664` | `d27d0b18497ee97aa7c2174d9f603b2fd325a5588c95cd914456247355eaf63a` |
| `GameAssembly.dll` | `0x8664` | `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0` |
| `GameAssembly_Super.dll` | `0x8664` | `cd82103e27c2a5ee4b74b7427e0601f70a9ddf0a332b44fa0d13e0b03bdf534c` |
| `GameAssembly_Super_IBT.dll` | `0x8664` | `50a4f3c99746f661ef986cda3daedefbf6800feebd8a78d257b38c032d4092d9` |
| `UnityPlayer.dll` | `0x8664` | `043cb9886e23dee9ba570236758d870311bf299f1fac9d1ea955fef92bb102da` |
| `UnityPlayer_LVB.dll` | `0x8664` | `b6bf577c6b65102f092fa62f714edda419b4b89c98dbfdb4a2ad4265b2556ddd` |
| `UnityPlayer_LVB_IBT.dll` | `0x8664` | `05525aa6bb31d0b4f9a5e2a5e37a5dd96b5e1cfcebe5d50acfa61fe2821b85d7` |
| `SDL.dll` | `0x14c` | `bd4042e365401dea5d83360f46fb5006df82ab341340889a0273e30095f538bd` |
| `LhyhPlugin.dll` | `0x8664` | `644e229fa0eb69e4bd9022e405f042c0f377231dfa523f8aece9d9f91af1d1fd` |
| `UnityClipboard.dll` | `0x8664` | `61227c3f75dc743d63e8f49c9399dfbb331ef0c2b9198ae2a038cc0d0dfee865` |
| `libOni.dll` | `0x8664` | `7e3a4686c0584875ceeaa104c6ba80d3c3c74a0d1561d113aa328da46f202854` |
| `XGamingRuntimeThunks.dll` | `0x8664` | `980ce5afbd9277698dbcdd0f20f18ffb29c351b525f27ec2e02b1288a27b0c9b` |
| `Microsoft_Xbox_Services_141_GDK_C_Thunks.dll` | `0x8664` | `01b474b568e0ef438af7cac43b197e262d694099d3d345366ec76f93af8a8bfa` |
| `MicroCloudSDK.dll` | `0x8664` | `f890269107c9064b5d17bc4142c2b503816b6a3fb7ad81ce7ae7fc9de91886a4` |
| `WinCC.dll` | `0x8664` | `03d1ba605b28fcd2f6eb73b9bbc46c6d67480ca797259d82293477818357182c` |
| `GfxReflexPluginWrapper.dll` | `0x8664` | `2ee74f7676867684ac783f6c9a86b6edff4f6eca6aa55ff1668ba85d6525d537` |
| `GfxPluginNVIDIAReflex.dll` | `0x8664` | `4fa395f4e0ed9af9354d43eed8e50d6aefb2a48df45a4c6b5749383f49e58764` |
| `CCVideoPlayer.exe` | `0x14c` | `f4527784267f57c0cf374b82d60e5fad7f62dbf49a758c8779f8793dbba6eef4` |
| `MLiveCCPlayer.dll` | `0x14c` | `f6d49c7489adcb17b82e124fc36c6b8421fe850746723addd259d02019b36358` |
| `MLiveCCPlayer64.dll` | `0x8664` | `90cf090dc131de64caf17ac27ea304059998bc12cb40ca0771eb8a5265ee4ffa` |
| `MLiveCCPlayerApp.exe` | `0x14c` | `1f29b2febf6705a8451ae9f9a0b7f0b5a6b820e68f15648c32d1b5d7a110e7cb` |
| `VideoPlayer.dll` | `0x14c` | `a666ce88faec11131789de04960f1ed1a12429bbea173ca5be8502022dc90892` |
