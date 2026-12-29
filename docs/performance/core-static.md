# 核心入口、文件地址和元数据静态复审

更新于2026-10-23，第十五阶段。原文件只读，不加载、执行、仿真游戏DLL，不启动游戏或注入。本批首次对六个核心变体的真实入口/可读TLS目标建立有界直接地址图，并对主GameAssembly的两处间接分发作版本固定的代数重建；核心玩法方法与准确窗口仍未恢复。

## 哪些原字节确实可获得

6个GameAssembly/UnityPlayer变体共1777个导出地址均位于RawSize=0的虚拟节。导出表本身有文件数据，但导出目标的磁盘方法体不可直接按RVA取出；导出列表也含数据标签，不能当1777个函数。必须区别RVA、preferred VA、文件offset及运行时生成内容。

严格文件映射器检查header、节范围、RawSize、文件尾和重叠；零raw节不返回文件偏移0，也不把MZ头当方法代码。映射规则参考[Microsoft PE格式](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format)；实际文件节表、源SHA和每个地址的结果另存，不据规范推断保护器的具体恢复方式。

全部1777个原导出name/ordinal/RVA及无文件字节原因已按文件纳入参考库代码块，可直接全文搜索导出标签。标签仍不等同已取得的函数体；没有将虚拟目标补成反汇编。

6个PE入口均有文件字节。GameAssembly三个变体的TLS callbacks指针均为0；UnityPlayer三个变体各有3条回调，第一条位于有原始字节的.vmp命名节，另外两条目标在无raw的.text。9条回调地址和结尾0均从原表复核，没有猜这些回调运行内容。

初轮9个可读根（6入口+3回调）得到78候选块、1022条指令。仅沿直接call/jmp地址追踪，call后的顺序位置保留为未验证返回续点；不把其后的随机/内联数据盲当执行代码。寄存器跳转、未明ret、解码异常和预算边界都明确记录。此轮没有预算截断，但间接目标仍是实际停止点，不称作控制流全部恢复。

## 主入口的第一处确定目标

GameAssembly.dll SHA256=09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0。PE入口RVA0x12409e61/file0x19261：push 0x55492443，随后call RVA0x197c5493。callee在读取[rsp+0x90]前有17次8字节保存，读取位置相对callee入口栈为+8，对应前一push的编码种子；没有假设call会按常规返回。

movabs rbx,0与movabs r11,0的立即数字段RVA0x197c54d7/0x197c5582均有DIR64重定位。以标准加载delta为符号，按bswap32/not/sub/bswap32、加高位常量及两个delta的加入/抵消，得到preferred源指针0x195451944，实际读取DWORD的RVA0x15451940/file0x3060d40，原值0x46bf736e。

xor/add/neg/not/neg按32位逐步投影后，偏移为557737；加到RVA0x197c5591的RIP相对锚，第一目标为0x1984d83a/file0x745cc3a。它有实际原字节，第一条为mov rbx,qword ptr [r9]。这是文件与指令投影支持的地址重建，不是已验证的运行时加载结果。

## 一次上下文传送与下一目标

已解目标读取保存栈首项、r9增加8；编码源指针先减1，从RVA0x1545193f读取byte0xa0，经当前整数rolling key及8位xor/ror/xor/rol/add，解出0x40。原指令mov qword ptr [rsp+rdx],rbx将8字节保存值放到scratch帧偏移0x40。该保存值来自前述relocated zero，即标准模型中的加载delta；分配0x180并16字节对齐的scratch区与原保存栈分别记录。

随后从RVA0x1545193b读取DWORD0x359fcb55，经实际xor/not/add/bswap/not和32位符号扩展得到264085，加到当前分发地址得到下一RVA0x1988dfcf。两处目标分别另取2块/51指令及3块/57指令。合并本阶段共1130个不同指令地址逐字节核对，未将它们命名为原C#方法。

entry_dispatch_model.py保存完整项目重建代码，entry_dispatch_probe.py固定原指令/常量/重定位和数据位置；参考库同时保留原反汇编与project_source标签。10段活跃寄存器写入范围检查包含部分寄存器覆写，核对被省略噪声不会在这些投影区间偷偷改动活跃值；右移/旋转、32位溢出、sign-extension和push/xor/pop对键的影响都保留。

5组加载delta（含负delta、高地址）在标准DIR64代数假设下保持两个RVA和槽0x40一致。没有观察真实ASLR加载，也没有排除实际外部加载路径中的其他写入或选用不同变体。rolling_key_hex只是64位整数的hex展示，不是内存地址。两个项目函数并非通用解保护器、游戏API或完整VM语义。

下一已知状态为：

```json
{
  "rsi_rva": "0x1988dfcf",
  "r10_current_rva": "0x1545193b",
  "rdi_key_hex": "0x195499c38",
  "r9_relative_to_saved_stack_start": 8,
  "scratch_frame_stores": [
    {
      "offset": "0x40",
      "bytes": 8,
      "value_symbol": "DIR64_load_delta"
    }
  ],
  "limits": "Key hex is an integer, not a memory address; other incoming values/flags and later branches remain unproven."
}
```

## 两份元数据的实际结构线索

普通与super global-metadata.dat分别92476000与80908000字节，沿用固定源SHA。共同段严格为offset20..399共380字节，offset400首次不同。首64KB同位相等38348/65536，整16字节块相等391/4096；首MB相等580682/1048576（约55.38%），整块6056/65536（约9.24%）。

两文件首MB各有65536个不同的对齐16字节块。前64KB按1..4096字节lag计算同位相等数，最高约0.00497，没有把统计相近当作密码类型识别。文件大小都能被400整除、共同段到400结束，也不足以证明400字节头或特定容器。

全文标准magic af1bb1fa及Assembly-CSharp/mscorlib/UnityEngine/System.String的ASCII/UTF16LE均未命中。首MB熵约7.9998，但高熵不能单独区分压缩、加密或自定义表示。初始格式假设参考[Il2CppDumper的Header字段](https://github.com/Perfare/Il2CppDumper/blob/master/Il2CppDumper/Il2Cpp/MetadataClass.cs)和[该工具的校验规则](https://github.com/Perfare/Il2CppDumper/blob/master/Il2CppDumper/Il2Cpp/Metadata.cs)，不是声称取得Unity原Reader。

每文件只明确试了单字节XOR、由magic强制的4字节重复key、以及16..31版本强制的8字节重复key共18个初始头候选。两份共36项未通过所查magic/有符号version/首string-literal范围约束。没有把其扩张成所有XOR或任意偏移/格式都被排除，没有解出标准元数据表或方法注册。

## 集中核验与可复现文件

```powershell
python -X utf8 tools/game-research/core_static_probe.py
python -X utf8 tools/game-research/entry_dispatch_probe.py
python -X utf8 tools/game-research/validate_core_static.py
python -X utf8 tools/game-research/build_core_static_reference.py
```

独立从DOS/PE/COFF/optional/section字段读取真实布局；1777导出目标、9回调及零结尾、1130原指令和72个相对转移位移、2个DIR64零字段、10段活跃写入、逐条宽度投影及5个delta代数检查通过。10个映射边界案例、两份原元数据及共同段/相等统计、明确初始头假设也集中核验，JSON无不安全64位整数。

ignored artifacts/game-research/core-static中六份PE JSON保留完整节/导出/TLS/候选指令图，metadata.json保存原400字节及所有统计/初始头候选；dispatch-reconstruction.json保存原指令投影、源DWORD/byte、重定位和两个模型结果，main-first/second-target.json保存新地址的完整候选块。summary/validation记录源指纹、工具、限制与输出SHA。可检索入口：[核心入口与元数据](reference/index.html#entry=core-static-scope)。页面验收另见reference/README.md。

## 未恢复与下一步

从已知RVA0x1988dfcf、编码源位置和rolling key继续有界数据流审查，未知初始寄存器、flags或间接目标不能补成常数。当前还没有原虚拟节内容、完整引导/变换、元数据Reader、方法注册、C#方法到地址映射或玩法消费者。

实际攻击、闪避、振刀、碰撞启用与服务器确认仍需后续代码；两处保护引导目标不提供任何战斗窗口或性能收益。Server/RPC名称也不表示服务端源码已取得。全链路目标继续进行，真实游戏仍暂缓、TN4.2交付ZIP保持原快照。
