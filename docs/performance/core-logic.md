# 位运算、混合宽度与符号地址来源

更新于2026-10-23，第十八阶段。GameAssembly.dll SHA256=09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0。原目录只读；无游戏/DLL加载、执行、仿真、注入或宿主栈读写。所有内存字样都指项目符号区间和纯数学shadow。

## 这轮恢复的具体内容

从RVA0x198a24f1继续30步，源RVA0x15451782到0x154516f2，共144字节编码流。13类规则实际出现，其中8类新增；36次符号写入为28次8B和8次4B。31个不同根中30个通过，1504个不同原指令地址核对，包含旧地址重叠和未选分支，不直接累加以前数量，也不是玩法方法数。

8类新规则为NOR64/flags、间接qword读、保存游标重设、DWORD常量、间接DWORD读、NAND32/flags、ADD32/flags和DWORD帧传送。原反汇编、项目规则代码、全量byte/DWORD/qword输入及下一状态见[可检索参考](reference/index.html#entry=logic-value-scope)与core-logic/steps.json，函数名明确属于项目研究API。

## 有来源的地址恒等式

原两个相同S+144输入分别NOT后AND，即NOR64：~(x|x)=~x。随后加64，再经相同值NOR得到~(~x+64)=x-64（modulo2^64），还原为S+80；没有给S猜测实际数值。原mov r9,[r9]读取这一符号地址，将保存游标从+136重设为+80。该状态对既有F=S-384-(S mod16)的比较差为144..159，全部16余量仍使JA taken；原RSP基准没有因此改变。

NAND32来自两个DWORD各NOT后OR，即~(a&b)的32位结果，与NOR64分开。ADD32也按32位截断，不能保留虚构高32位或沿用64位SF。逻辑运算CF/OF清零、AF未定义；结果可求值时才填SF/ZF/PF，完整flags仍未知。规范依据：[Intel SDM 2A AND Flags Affected，PDF第179页](https://cdrdv2.intel.com/v1/dl/getContent/671199)与[2B OR Flags Affected，PDF第172页](https://cdrdv2.intel.com/v1/dl/getContent/671241)。这些规范约束不是游戏运行证据。

## 字节区间与部分覆盖

旧阶段保存的是完整qword。当前原代码把DWORD常量1压到S+76，随后出现不对齐的8B读写和4B间接读取，必须按真实宽度处理。新disjoint_byte_spans_v1快照每项含bytes/value；store只修改相交区间并保留左右片段，get以extract/concat_le组合已有字节，遇空缺返回None。from_dump深拷贝恢复，避免跨阶段快照被修改。所有64位字面量保留hex字符串。

SymbolicMemory.get(offset,size=8)支持1..8字节数学读取，store(offset,size,value)仅接受本批已审查的4/8B写入；base为S/F域名而非宿主地址。原不对齐访问只证明静态地址/宽度，不证明实际页可写、alignment checking或异常兼容。

3次间接DWORD读来源为S+168、S+72、S+76；其中S+168连接原RDX push位置快照的低32位，继续保留opaque/extract。没有把它猜成某Windows加载原因或设为1。明确的常量1来自编码流的独立DWORD公式，与未知RDX值不是同一证据。

| step | 项目规则 | 原handler RVA | 符号写入宽度/域 | 下一RVA |
| --- | --- | --- | --- | --- |
| 0 | stack_nor64_flags_v1 | 0x198a24f1 | saved_stack_base+0x80 / 8B; saved_stack_base+0x78 / 8B | 0x198c9588 |
| 1 | context_qword_transport_v1 | 0x198c9588 | scratch_base+0x50 / 8B | 0x198dc94b |
| 2 | stack_add64_flags_v1 | 0x198dc94b | saved_stack_base+0x88 / 8B; saved_stack_base+0x80 / 8B | 0x1988b4bd |
| 3 | context_qword_transport_v1 | 0x1988b4bd | scratch_base+0x58 / 8B | 0x1983b95d |
| 4 | saved_cursor_push_v1 | 0x1983b95d | saved_stack_base+0x80 / 8B | 0x197d82a0 |
| 5 | stack_indirect_qword_load_v1 | 0x197d82a0 | saved_stack_base+0x80 / 8B | 0x1981b7ec |
| 6 | stack_nor64_flags_v1 | 0x1981b7ec | saved_stack_base+0x88 / 8B; saved_stack_base+0x80 / 8B | 0x198ab71e |
| 7 | context_qword_transport_v1 | 0x198ab71e | scratch_base+0x50 / 8B | 0x1986fc7e |
| 8 | saved_cursor_reset_v1 | 0x1986fc7e | 游标重设，无存储 | 0x198b62f6 |
| 9 | saved_cursor_push_v1 | 0x198b62f6 | saved_stack_base+0x48 / 8B | 0x197ce3af |
| 10 | context_qword_transport_v1 | 0x197ce3af | scratch_base+0xc8 / 8B | 0x198c4b07 |
| 11 | constant_dword_push_v1 | 0x198c4b07 | saved_stack_base+0x4c / 4B | 0x198861ba |
| 12 | frame_qword_push_v1 | 0x198861ba | saved_stack_base+0x44 / 8B | 0x19849521 |
| 13 | constant_qword_push_v1 | 0x19849521 | saved_stack_base+0x3c / 8B | 0x197b2f5f |
| 14 | stack_add64_flags_v1 | 0x197b2f5f | saved_stack_base+0x44 / 8B; saved_stack_base+0x3c / 8B | 0x1987a66f |
| 15 | context_qword_transport_v1 | 0x1987a66f | scratch_base+0x10 / 8B | 0x197e09ec |
| 16 | stack_indirect_dword_load_v1 | 0x197e09ec | saved_stack_base+0x48 / 4B | 0x197b4d92 |
| 17 | saved_cursor_push_v1 | 0x197b4d92 | saved_stack_base+0x40 / 8B | 0x197af204 |
| 18 | stack_indirect_dword_load_v1 | 0x197af204 | saved_stack_base+0x44 / 4B | 0x1987e806 |
| 19 | stack_nand32_flags_v1 | 0x1987e806 | saved_stack_base+0x48 / 4B; saved_stack_base+0x40 / 8B | 0x198bd501 |
| 20 | context_qword_transport_v1 | 0x198bd501 | scratch_base+0x58 / 8B | 0x198a6eb6 |
| 21 | stack_add32_flags_v1 | 0x198a6eb6 | saved_stack_base+0x4c / 4B; saved_stack_base+0x44 / 8B | 0x197fd0a2 |
| 22 | context_qword_transport_v1 | 0x197fd0a2 | scratch_base+0x10 / 8B | 0x198a49db |
| 23 | saved_cursor_push_v1 | 0x198a49db | saved_stack_base+0x44 / 8B | 0x197ed98e |
| 24 | stack_indirect_dword_load_v1 | 0x197ed98e | saved_stack_base+0x48 / 4B | 0x197dc419 |
| 25 | stack_nand32_flags_v1 | 0x197dc419 | saved_stack_base+0x4c / 4B; saved_stack_base+0x44 / 8B | 0x1984d83a |
| 26 | context_qword_transport_v1 | 0x1984d83a | scratch_base+0x38 / 8B | 0x1983b400 |
| 27 | context_dword_transport_v1 | 0x1983b400 | scratch_base+0x48 / 4B | 0x197e23b4 |
| 28 | frame_qword_push_v1 | 0x197e23b4 | saved_stack_base+0x48 / 8B | 0x1986b130 |
| 29 | frame_qword_push_v1 | 0x1986b130 | saved_stack_base+0x40 / 8B | 0x198dba7c |

## 集中核验结果

1504不同原指令地址、240相对边记录、276活跃寄存器写入范围、20段保留flags通过原位检查。全部30步原数据、位宽公式、key、来源和后继独立核对；32组数学环境按逐字节shadow重放36写入，共1152次存储检查，完整终态字节覆盖/值一致，没有调用游戏代码。

6675公式案例、3072代数案例、5184部分覆盖/跨段读取检查、54个合成拒绝fixture通过。拒绝覆盖额外活跃写入、未知内存/栈、预算截断、展示文本与原字节不符、保留flags改写和16位BSWAP未定义宽度；区间恢复的深拷贝与原地址切片重组也核验。独立DWORD公式初次常数分解发现一处少1，已按not/dec/neg/not精确修为-x-3；原逐指令投影无需变更。

```powershell
python -X utf8 tools/game-research/stack_logic_probe.py
python -X utf8 tools/game-research/validate_stack_logic.py
python -X utf8 tools/game-research/build_stack_logic_reference.py
```

默认256步、允许1..2048，当前在新规则处停止，未耗预算。summary记录源/工具/前阶段依赖，validation固定全部输出SHA和独立工具。sourceKind区分disassembly、project_source及原JSON证据，数学fixture不充当实际游戏运行证明。

## 下一状态及未恢复内容

```json
{
  "handler_rva": "0x198dba7c",
  "source_rva": "0x154516f2",
  "rolling_key_hex": "0xfffffffe6ab7d524",
  "saved_stack_offset": 64
}
```

原RVA0x198dba7c的49指令已取得：R11/R8两qword读取、各NOT后OR、结果/PUSHFQ及新DWORD变换。尚未审查其64位形状与后继，不能用NOR64/NAND32公式替代。下一步沿此固定输入及区间快照继续；恢复入口逻辑仍不等于取得元数据Reader、原生方法注册或战斗消费者。

完整引导、虚拟节、metadata Reader、出刀/闪避/振刀方法、碰撞有效窗口和服务端裁决仍未知。目标保持全链路；游戏运行仍暂缓，TN4.2便携ZIP保留原快照，没有本阶段性能收益证据。
