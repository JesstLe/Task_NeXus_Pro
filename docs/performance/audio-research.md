# 声音与动作反馈链研究

2026-10-23 第二阶段。原安装目录只读；使用已解玩法 CAB 与普通 `AkSoundEngine.dll`，没有加载或调用游戏 DLL。

## 已取得的链路

1. `StateSetSoundConfig` 的两个配置项分别把 StateSet `1228661203`、`1698899533` 与事件名 `gman_saw_attack_charge_idle_02`、`move_scuff_long` 放在同一记录。两项 StateSet 数值也精确出现在 `anim_state_set_archive` 的记录字段1，载荷偏移分别为 `700768`、`700854`，完整记录已经保存。这里只证明整数相等，未证明外键、同一对象或消费关系；条件枚举和运行触发时机也未恢复。
2. `ReferenceSoundConfig` 中“拼架刀音效”对应 `gman_all_break_hurt`；“振刀闪红”对应 `ui_system_guide_flash_red`，备注明确是“新手引导振刀闪红”。不能把提示资源当作实际振刀判定。
3. `SoundRedirect` 记录条件、优先级和后缀；`audio_config_pc` 记录内存池、设备、RTPC 等静态字段。字段名和值已读出，枚举/单位/运行时覆盖与效果分别保留未知，不据此盲目调参。
4. `AkSoundEngine.dll` 的原生导出可读。数值、窄字符、宽字符 `PostEvent` 包装链最终共享 `RVA 0x78EA0` 下游。字符串版本调用 `GetIDFromString`，再转发所得32位值；这些是直接指令支持的局部边。

## 原生函数与算法边界

DLL SHA256：`c99b877750890af46e6e5dfde67d9f98811f9697bdecf911f5e8760d15795373`。

| 入口 | RVA | 当前证据 |
| --- | --- | --- |
| `CSharp_GetIDFromString__SWIG_0` | `0xB020` | 调用 `0x77D70`，AL 非零时尾跳宽字符版本；检查条件含义未知 |
| `CSharp_PostEvent__SWIG_3` | `0xB230` | 参数搬运及调用数值版本 |
| `CSharp_PostEvent__SWIG_7` | `0xB470` | 参数搬运及调用宽字符版本 |
| `AK::SoundEngine::GetIDFromString` 窄字符导出 | `0x76DE0` | 5个相邻 unwind 片段，局部条件/拷贝/小写与哈希指令 |
| 同名宽字符导出 | `0x76EF0` | 3个相邻片段，字符转换及相同哈希核心 |
| 数值 / 窄字符 / 宽字符 `PostEvent` | `0x78DD0` / `0x79030` / `0x79110` | 局部原始指令、直接调用边与共享下游 |

短 ASCII 名称的哈希核心：A-Z 变小写，初值 `0x811C9DC5`，每字节先乘 `0x01000193`（32位截断）再异或。参考库提供实际汇编、范围受限的重建伪代码和示例计算值；没有执行原生库比对，不宣称完整 ABI、长字符串或异常路径等价。

窄字符路径的拷贝计数为 `min(strlen+1,259)`，缓冲区参数为 260；宽字符路径限制输入为至多 258 个 UTF-16 单元、转换输出容量为 259 字节。重建伪代码只覆盖两条路径共同支持的无 NUL、长度至多 258 的 ASCII 名称；UTF-16 单元数不能直接当作 UTF-8 字节数。

宽字符调用在 `RVA 0x76F70`，其 RIP 相对 IAT 槽 `0x1F20C8` 实际导入为 `KERNEL32!WideCharToMultiByte`。前方指令写入 `ECX=0xFDE9`（65001，UTF-8）、`EDX=0`、输入长度 `R9D`，栈上传输出容量 `0x103`。这证明所选路径的 API 与参数；并非泛化的 Unicode 小写算法。API 的输入长度以字符计、输出容量以字节计，失败返回 0，不能把两者混为一个长度上限。[Microsoft 参数说明](https://learn.microsoft.com/en-us/windows/win32/api/stringapiset/nf-stringapiset-widechartomultibyte)

单个 `.pdata RUNTIME_FUNCTION` 可能只是函数片段。初看窄字符哈希入口的第一条范围只到 null 返回路径，分支实际跳入下一个片段。因此脚本显式连接已审查的5/3个相邻片段，避免把截断的空指针检查冒充完整函数。

独立只读复核逐项核对了 8 个入口共 394 条指令的原始字节、导出 RVA 与 `.pdata` 边界，以及 4 个配置对象的原始字节哈希和严格类型树结果，全部一致。窄字符片段范围为 `[0x76DE0,0x76EEA)`，宽字符为 `[0x76EF0,0x77029)`；这是本轮审查覆盖范围，不由片段相邻直接推断整个 C++ 函数的所有语义。复核记录为 `artifacts/game-research/audio/independent-review.json`。

## 未恢复的执行边

游戏动作代码读取 StateSetSoundConfig → 判断条件与覆盖 → 调用音频包装器，这条边仍缺方法体证据。`0x78EA0` 下游的队列和设备处理、事件何时真正发声、与命中确认或渲染之间的延迟也未验证。声音支路不能给出攻击/闪避/振刀窗口。

## 复现与产物

```powershell
python tools/game-research/audio_probe.py
python tools/game-research/build_audio_reference.py
node tools/game-research/build_reference.mjs
```

`audio_probe.py` 固定源 DLL 与派生 CAB 指纹，4份配置按内嵌类型树严格读完，8个目标函数保留原始字节、RVA、文件偏移与分段边界。`build_audio_reference.py` 仅从证据构建文档和数值对应记录。

完整派生产物在 ignored `artifacts/game-research/audio/`；可维护条目在 `reference/entries-audio.json`。可检索入口：[参考库](reference/index.html)。
