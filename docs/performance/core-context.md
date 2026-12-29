# 入口上下文传送与静态边界

更新于2026-10-23，第十六阶段。原GameAssembly.dll SHA256=09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0。本批只读原始文件，以明确指令与数据流进行常量投影；没有加载、执行、仿真DLL，没有游戏运行或注入。

## 实际推进

从上一阶段的RVA0x1988dfcf、r10源位置0x1545193b、整数key0x195499c38、保存栈游标+8继续，新增18次传送。连同原先一次，共19个8字节源进入scratch槽。12个不同handler根中11个符合已审查规则，1个有条件分支而停止。本批675个不同原指令地址包含旧地址重叠，不能直接与上一阶段1130相加，也不能当作675个函数或恢复玩法方法。

“handler”“context_qword_transport_v1”和项目Python函数名均为研究命名；原游戏符号和VM类型尚未恢复。原反汇编、项目代码与JSON证据在[离线开发参考](reference/index.html#entry=core-context-scope)分别标注。

## 精确规则与约束

每步从r9指向位置取8字节，游标增加8；r10先减1取byte，经DL/DIL的8位xor、ror1、xor0xe、rol1、add0xef得目标帧字节偏移，DIL再xor该偏移。随后r10减4取DWORD，经xor EDI、not、add0x0bcb4cf8、bswap、not，按有符号32位扩展后加到RSI；push RDI/xor DWORD[rsp]/pop RDI更新rolling key。

只有全部关键指令、单条直接跳转链、9段活跃寄存器写入范围、5处显式内存与成对栈操作匹配时才套用公式。部分寄存器写入按整个寄存器族守卫，未建模内存、额外栈动作、条件边、潜在除法异常等会拒绝。死值计算不求值，未知寄存器/flags不伪造。

原字节有jmp rsi及push rsi;ret两种终点；后者只证明普通栈值代数中的目标和净SP变化0，不证明实际平台shadow stack/CET或变体选择兼容。所有投影以指令正常完成、原代码/数据未被其他运行路径改写为前提，不构成实际可达证明。

## 全部源与槽位

保存栈基准r9与scratch帧基准rsp分开。偏移单位均为byte，写入宽度均为8 bytes；19槽全在分配的0x180范围内，互不重叠。snapshot标识该push位置的值，不表示它等于入口初始寄存器。

| 保存栈源偏移 | 来源符号 | scratch偏移 | 字节数 |
| --- | --- | --- | --- |
| +0x00 | DIR64_load_delta | +0x40 | 8 |
| +0x08 | snapshot(r15@0x197c54d0) | +0x90 | 8 |
| +0x10 | snapshot(r10@0x197c54c3) | +0x30 | 8 |
| +0x18 | snapshot(r11@0x197c54c1) | +0x68 | 8 |
| +0x20 | snapshot(rbp@0x197c54ba) | +0x58 | 8 |
| +0x28 | snapshot(r8@0x197c54b8) | +0x70 | 8 |
| +0x30 | snapshot(r12@0x197c54b6) | +0xb0 | 8 |
| +0x38 | snapshot(r14@0x197c54ab) | +0x80 | 8 |
| +0x40 | snapshot(rcx@0x197c54aa) | +0x18 | 8 |
| +0x48 | snapshot(r13@0x197c54a2) | +0x00 | 8 |
| +0x50 | snapshot(rbx@0x197c54a1) | +0x28 | 8 |
| +0x58 | snapshot(pushfq@0x197c549f) | +0x38 | 8 |
| +0x60 | snapshot(rdi@0x197c549e) | +0xa0 | 8 |
| +0x68 | snapshot(rdx@0x197c549a) | +0x60 | 8 |
| +0x70 | snapshot(rsi@0x197c5499) | +0x08 | 8 |
| +0x78 | snapshot(r9@0x197c5494) | +0xa8 | 8 |
| +0x80 | snapshot(rax@0x197c5493) | +0x88 | 8 |
| +0x88 | entry_call_return_va(+DIR64_load_delta) | +0x98 | 8 |
| +0x90 | entry_seed_sign_extended_imm32 | +0xb8 | 8 |

前17项是callee实际push，保存栈+136恰好回到callee入口SP处，是entry call返回地址：RVA0x12409e6b，preferred VA0x192409e6b加加载delta，进入scratch+0x98。+144对应entry push imm32，经有符号扩展的种子0x55492443，进入scratch+0xb8。没有读取宿主内存或执行真实栈写入。

## 集中核验

从原DOS/PE/节字段独立读取布局，核对675个不同指令地址的RVA/file/VA/原字节与重新解码，42条相对转移边和108段活跃写入范围通过。18步byte/DWORD位置、原值、宽度溢出、key、后继与源值/槽位全部独立公式核对；6400个合成宽度案例覆盖byte、32位有符号边界和高位key。15个合成拒绝fixture覆盖8个活跃寄存器族的额外写入、未知内存、额外push、除法、预算截断、条件边、原字节与展示文本不符及缺少变换。

合成fixture不是游戏样本；原位核验也不是游戏运行验收。实际产物在artifacts/game-research/core-context，validation.json保存工具和所有输出SHA，summary.json保存原文件与前一阶段依赖SHA。

```powershell
python -X utf8 tools/game-research/context_transport_probe.py
python -X utf8 tools/game-research/validate_core_context.py
python -X utf8 tools/game-research/build_core_context_reference.py
```

## 停止点与下一步

```json
{
  "reason": "recipe_not_proven",
  "state": {
    "handler_rva": "0x19849521",
    "source_rva": "0x154518e1",
    "rolling_key_hex": "0x16ab23aa4",
    "saved_stack_offset": 152
  },
  "handler_file": "artifacts\\game-research\\core-context\\handlers\\rva-19849521.json",
  "recognition": {
    "supported": false,
    "reason": "unmodeled_call_or_conditional_edge"
  }
}
```

RVA0x19849521原字节已取得：下一段有64位源读取/变换、保存区写回和不同的32位后继变换，之后比较r9与rsp+0x140并出现ja；两侧包含push/ret或rep movsb及保存/恢复路径。静态候选图保存两侧原字节，排列不是执行顺序。识别器因条件边拒绝，不猜分支成立，也不将读出的qword命名为方法地址/密钥。

下一模块应先证明64位变换及保存区/帧地址范围、比较flags和路径选择，再考虑后继。完整加载/虚拟节填充、元数据Reader、方法注册与出刀/闪避/振刀消费者仍未恢复；没有服务端源码、判定窗口或性能收益证据。全链路目标继续，游戏运行仍暂缓，TN4.2便携ZIP保留原交付快照。
