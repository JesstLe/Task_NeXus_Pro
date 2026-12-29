# 栈值规则、地址来源与条件分支

更新于2026-10-23，第十七阶段。原GameAssembly.dll SHA256=09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0。原文件只读；没有游戏/DLL加载、执行、仿真、注入或宿主栈读取/写入。

## 实际推进范围

从RVA0x19849521的既有状态继续59步，编码源从RVA0x154518e1推进到0x15451782，共351字节。11次常量、9次scratch取值、10次64位加法/flags、18次原上下文传送、8次保存游标传送、3次间接写入，共69次项目符号状态写入。53个不同handler根中52个规则通过，下一根拒绝；本批2748个不同原指令地址包含旧地址与未选择分支，不直接累加此前数字。

handler与各规则名都是研究命名，不是原游戏函数符号。步骤、地址与指令数不等于业务方法恢复数。完整原字节、项目代码、source/file/RVA和逐步输入保存在artifacts/game-research/core-stack及[可检索参考](reference/index.html#entry=stack-value-scope)。

## 条件分支的地址证明

令S为mov r9,rsp时保存栈基准；原入口sub rsp,0x180和and rsp,-16确定F=S-384-(S mod16)。独立检查从基准捕获到第一分发的所有r9/rsp写入，除了分配/对齐及成对key push/pop没有其他写入；前一阶段19次传送也保持平衡。

后续push令r9=S+offset，比较r9与F+320。相减为offset+64+(S mod16)，不需要假定ABI或S的固定对齐。在当前28次状态，全部16余量差都严格正，原CMP到JA无flags写入，因此在正常、不回绕栈地址前提下CF=ZF=0，走taken候选。独立取3组高位地址×16余量×28次，共1344样例复核差值和CF/ZF。边界offset=-64不能在全部余量证明，-63可以；不把当前结论推广到任意后续状态。

原rep movsb备用路径完整保留，但没有执行或假定发生搬移。实际内存可写性、正常指令完成、平台push/ret防护兼容及游戏真实到达仍没有动态证据。

## 六类明确规则

1. constant_qword_push_v1：编码流减8读qword，经64位xor/rol/neg/dec/neg/bswap/ror得到常量并更新整数key；保存栈减8写值，再用原DWORD变换解后继。11次常量为0、8、8、8、16、8、24、0xffffffffffffffe0（有符号-32）、64、8、16。
2. frame_qword_push_v1：byte经CL/DIL和8位变换解帧偏移，从F+offset取完整已知符号qword并压入保存区；未知或部分覆盖的帧源不会伪造值。
3. stack_add64_flags_v1：读取r9和r9+8的两个qword，64位相加，结果写回+8；ADD到PUSHFQ无flags覆写，flags word写回r9。完整flags未知，加零时只记录CF/OF/AF为0。
4. saved_cursor_push_v1：复制旧r9，r9减8后压入带来源的S+offset表达式，再解DWORD后继。
5. stack_indirect_qword_store_v1：读r9的地址和r9+8的值，r9增加16，写ss:[rcx]。只有地址能追到S+对齐offset且与scratch区分离时才建立项目字典写入；不访问宿主内存。
6. context_qword_transport_v1：复用上一阶段审查的byte解槽/DWORD解后继，保存区游标增加8，写scratch；区间覆盖会使旧完整源失效。

每类关键指令、部分寄存器写入、指定内存及栈作用均守卫，不执行死值运算。额外memory/stack、活跃写入、flag改写和字节/文本不符拒绝。原反汇编与项目Python分别标记disassembly/project_source，不冒充原C#源码或任意VM解释器。

## 地址与值的来源

S和F两个地址域独立；帧offset单位byte，写入qword为8 bytes。x+0保留未知快照/加载delta，只有两项字面量或已知S+offset加固定64位常量才求值；其他加法保留表达式，RFLAGS不补成常数。初始状态深拷贝保存，避免被后续符号字典修改污染。

3次间接目标分别是S+160/168/176，写入来自原push位置的RCX/RDX/R8快照。没有将它们命名为原ABI参数或业务变量。原ss:前缀36保留；普通64位平坦SS地址前提参照固定[Intel SDM Volume1 253665-078US，3.4.2.1](https://cdrdv2-public.intel.com/671436/253665-sdm-vol-1.pdf)，不宣称此2022版是最新手册，也不据此断言游戏实际CPU/特殊地址mask模式。

| step | 项目规则 | 原handler RVA | 符号写入（byte偏移） | 下一RVA |
| --- | --- | --- | --- | --- |
| 0 | constant_qword_push_v1 | 0x19849521 | saved_stack_base+0x90=0x0 | 0x1986b130 |
| 1 | frame_qword_push_v1 | 0x1986b130 | saved_stack_base+0x88=DIR64_load_delta | 0x197b2f5f |
| 2 | stack_add64_flags_v1 | 0x197b2f5f | saved_stack_base+0x90=DIR64_load_delta; saved_stack_base+0x88=pushfq_after_add64(step2) | 0x1987a66f |
| 3 | context_qword_transport_v1 | 0x1987a66f | scratch_base+0xb8=pushfq_after_add64(step2) | 0x198bd501 |
| 4 | context_qword_transport_v1 | 0x198bd501 | scratch_base+0xc0=DIR64_load_delta | 0x198a49db |
| 5 | saved_cursor_push_v1 | 0x198a49db | saved_stack_base+0x90=saved_stack_base+0x98 | 0x197fd0a2 |
| 6 | context_qword_transport_v1 | 0x197fd0a2 | scratch_base+0xc8=saved_stack_base+0x98 | 0x198afbfd |
| 7 | frame_qword_push_v1 | 0x198afbfd | saved_stack_base+0x90=snapshot(rbp@0x197c54ba) | 0x1984d83a |
| 8 | context_qword_transport_v1 | 0x1984d83a | scratch_base+0xd0=snapshot(rbp@0x197c54ba) | 0x1984a1cc |
| 9 | frame_qword_push_v1 | 0x1984a1cc | saved_stack_base+0x90=snapshot(rsi@0x197c5499) | 0x1988dfcf |
| 10 | context_qword_transport_v1 | 0x1988dfcf | scratch_base+0xd8=snapshot(rsi@0x197c5499) | 0x19880446 |
| 11 | frame_qword_push_v1 | 0x19880446 | saved_stack_base+0x90=snapshot(rdi@0x197c549e) | 0x19848c65 |
| 12 | context_qword_transport_v1 | 0x19848c65 | scratch_base+0xe0=snapshot(rdi@0x197c549e) | 0x197cd53d |
| 13 | frame_qword_push_v1 | 0x197cd53d | saved_stack_base+0x90=snapshot(rbx@0x197c54a1) | 0x197ac057 |
| 14 | context_qword_transport_v1 | 0x197ac057 | scratch_base+0xe8=snapshot(rbx@0x197c54a1) | 0x198875ba |
| 15 | frame_qword_push_v1 | 0x198875ba | saved_stack_base+0x90=snapshot(rcx@0x197c54aa) | 0x1979c4d7 |
| 16 | saved_cursor_push_v1 | 0x1979c4d7 | saved_stack_base+0x88=saved_stack_base+0x90 | 0x1984048d |
| 17 | constant_qword_push_v1 | 0x1984048d | saved_stack_base+0x80=0x8 | 0x197a3dc9 |
| 18 | stack_add64_flags_v1 | 0x197a3dc9 | saved_stack_base+0x88=saved_stack_base+0x98; saved_stack_base+0x80=pushfq_after_add64(step18) | 0x198c9588 |
| 19 | context_qword_transport_v1 | 0x198c9588 | scratch_base+0x50=pushfq_after_add64(step18) | 0x198523b7 |
| 20 | constant_qword_push_v1 | 0x198523b7 | saved_stack_base+0x80=0x8 | 0x1988dc57 |
| 21 | stack_add64_flags_v1 | 0x1988dc57 | saved_stack_base+0x88=saved_stack_base+0xa0; saved_stack_base+0x80=pushfq_after_add64(step21) | 0x1988b4bd |
| 22 | context_qword_transport_v1 | 0x1988b4bd | scratch_base+0x20=pushfq_after_add64(step21) | 0x19825d9f |
| 23 | stack_indirect_qword_store_v1 | 0x19825d9f | saved_stack_base+0xa0=snapshot(rcx@0x197c54aa) | 0x197b6b66 |
| 24 | frame_qword_push_v1 | 0x197b6b66 | saved_stack_base+0x90=snapshot(rdx@0x197c549a) | 0x1986082d |
| 25 | saved_cursor_push_v1 | 0x1986082d | saved_stack_base+0x88=saved_stack_base+0x90 | 0x19851827 |
| 26 | constant_qword_push_v1 | 0x19851827 | saved_stack_base+0x80=0x8 | 0x1986f973 |
| 27 | stack_add64_flags_v1 | 0x1986f973 | saved_stack_base+0x88=saved_stack_base+0x98; saved_stack_base+0x80=pushfq_after_add64(step27) | 0x198ab71e |
| 28 | context_qword_transport_v1 | 0x198ab71e | scratch_base+0x10=pushfq_after_add64(step27) | 0x1988ecca |
| 29 | constant_qword_push_v1 | 0x1988ecca | saved_stack_base+0x80=0x10 | 0x198478bd |
| 30 | stack_add64_flags_v1 | 0x198478bd | saved_stack_base+0x88=saved_stack_base+0xa8; saved_stack_base+0x80=pushfq_after_add64(step30) | 0x197ce3af |
| 31 | context_qword_transport_v1 | 0x197ce3af | scratch_base+0xb8=pushfq_after_add64(step30) | 0x198acccf |
| 32 | stack_indirect_qword_store_v1 | 0x198acccf | saved_stack_base+0xa8=snapshot(rdx@0x197c549a) | 0x197a2616 |
| 33 | frame_qword_push_v1 | 0x197a2616 | saved_stack_base+0x90=snapshot(r8@0x197c54b8) | 0x198d1ed6 |
| 34 | saved_cursor_push_v1 | 0x198d1ed6 | saved_stack_base+0x88=saved_stack_base+0x90 | 0x19861aee |
| 35 | constant_qword_push_v1 | 0x19861aee | saved_stack_base+0x80=0x8 | 0x197d8b1d |
| 36 | stack_add64_flags_v1 | 0x197d8b1d | saved_stack_base+0x88=saved_stack_base+0x98; saved_stack_base+0x80=pushfq_after_add64(step36) | 0x1987a66f |
| 37 | context_qword_transport_v1 | 0x1987a66f | scratch_base+0x78=pushfq_after_add64(step36) | 0x1984e98d |
| 38 | constant_qword_push_v1 | 0x1984e98d | saved_stack_base+0x80=0x18 | 0x197d28cc |
| 39 | stack_add64_flags_v1 | 0x197d28cc | saved_stack_base+0x88=saved_stack_base+0xb0; saved_stack_base+0x80=pushfq_after_add64(step39) | 0x198bd501 |
| 40 | context_qword_transport_v1 | 0x198bd501 | scratch_base+0x98=pushfq_after_add64(step39) | 0x1979d2ea |
| 41 | stack_indirect_qword_store_v1 | 0x1979d2ea | saved_stack_base+0xb0=snapshot(r8@0x197c54b8) | 0x19870469 |
| 42 | frame_qword_push_v1 | 0x19870469 | saved_stack_base+0x90=snapshot(rbp@0x197c54ba) | 0x1989af0f |
| 43 | saved_cursor_push_v1 | 0x1989af0f | saved_stack_base+0x88=saved_stack_base+0x90 | 0x197fd0a2 |
| 44 | context_qword_transport_v1 | 0x197fd0a2 | scratch_base+0xc8=saved_stack_base+0x90 | 0x198856dd |
| 45 | saved_cursor_push_v1 | 0x198856dd | saved_stack_base+0x88=saved_stack_base+0x90 | 0x1987b2a0 |
| 46 | constant_qword_push_v1 | 0x1987b2a0 | saved_stack_base+0x80=0xffffffffffffffe0 | 0x198cee0e |
| 47 | stack_add64_flags_v1 | 0x198cee0e | saved_stack_base+0x88=saved_stack_base+0x70; saved_stack_base+0x80=pushfq_after_add64(step47) | 0x1984d83a |
| 48 | context_qword_transport_v1 | 0x1984d83a | scratch_base+0x98=pushfq_after_add64(step47) | 0x1988dfcf |
| 49 | context_qword_transport_v1 | 0x1988dfcf | scratch_base+0x98=saved_stack_base+0x70 | 0x197a9cb0 |
| 50 | constant_qword_push_v1 | 0x197a9cb0 | saved_stack_base+0x88=0x40 | 0x197e888d |
| 51 | saved_cursor_push_v1 | 0x197e888d | saved_stack_base+0x80=saved_stack_base+0x88 | 0x197ba5fc |
| 52 | constant_qword_push_v1 | 0x197ba5fc | saved_stack_base+0x78=0x8 | 0x198b3c7b |
| 53 | stack_add64_flags_v1 | 0x198b3c7b | saved_stack_base+0x80=saved_stack_base+0x90; saved_stack_base+0x78=pushfq_after_add64(step53) | 0x19848c65 |
| 54 | context_qword_transport_v1 | 0x19848c65 | scratch_base+0x20=pushfq_after_add64(step53) | 0x197eea6a |
| 55 | saved_cursor_push_v1 | 0x197eea6a | saved_stack_base+0x78=saved_stack_base+0x80 | 0x19854703 |
| 56 | constant_qword_push_v1 | 0x19854703 | saved_stack_base+0x70=0x10 | 0x197d3270 |
| 57 | stack_add64_flags_v1 | 0x197d3270 | saved_stack_base+0x78=saved_stack_base+0x90; saved_stack_base+0x70=pushfq_after_add64(step57) | 0x197ac057 |
| 58 | context_qword_transport_v1 | 0x197ac057 | scratch_base+0x50=pushfq_after_add64(step57) | 0x198a24f1 |

## 集中核验

2748个不同原指令地址的VA/RVA/file/原字节及重新解码、467条相对边记录（含未选分支候选）、477段活跃寄存器写入、38段保留flags范围通过。59步全部源byte/DWORD/qword原位、公式、key、地址、覆盖及最终状态独立重建，69次符号写入闭合。

9504项独立公式案例以不同分解核对位宽、符号扩展、最高位key和字节顺序；29个合成拒绝fixture覆盖额外活跃写入、未知内存/栈、截断、原字节与文本不符及保留flags被改。7项临界offset、不同frame契约、符号加零、地址加正/负常量、字面量回绕和未知表达式另核验。合成fixture与地址样例不是游戏运行证据。

```powershell
python -X utf8 tools/game-research/stack_value_probe.py
python -X utf8 tools/game-research/validate_stack_values.py
python -X utf8 tools/game-research/build_stack_value_reference.py
```

默认最多128步、允许1..1024，当前因新规则拒绝停止而非预算。validation.json固定所有输出SHA和独立工具版本，summary.json固定原源、前一阶段依赖与规则工具版本。

## 下一边界与未完成内容

```json
{
  "handler_rva": "0x198a24f1",
  "source_rva": "0x15451782",
  "rolling_key_hex": "0xfffffffe954028ee",
  "saved_stack_offset": 120
}
```

下一RVA0x198a24f1的46条原指令已取得，包含两项qword各NOT后AND、结果/PUSHFQ保存和新的DWORD后继变换。现有规则拒绝，不能按ADD形似套算；下一模块应逐宽度、flags和活跃写入审查新运算及后继。

完整引导、原虚拟节内容、元数据Reader、方法注册、玩法消费者、实际出刀/闪避/振刀窗口和联网裁决仍未恢复，没有性能收益证据。全链路目标继续；真实游戏仍暂缓，TN4.2便携ZIP维持既有交付快照。
