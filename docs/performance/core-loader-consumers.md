# 加载值消费者、DWORD来源与旧状态位

第三十一阶段，2026-10-23。原GameAssembly.dll SHA256 `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0`。沿第三十阶段冻结的七个条件终态继续，共85个命名效果实例：process attach 7步，其他三种通知U!=0各7步、U==0各19步。这里只使用原文件静态字节、纯整数公式和保存区字节字典，不执行DLL，不读取游戏进程内存。

## S+88为何可以确定读到DWORD零

Phase30 step10取S−1520，step11推入常量0x648，step12相加形成S+88。指针通过step14、49、58、79依次搬运，最终在S−1616；后五步不覆盖这个指针。它指向的低4B早在Phase27 step2由原`MOV DWORD PTR[RDX],EBX`写为0，此后各阶段均未覆盖。

S+88起初属于入口PUSHFQ快照，并不是初始零。该旧写入只改S+88..91；S+92..95仍保留旧来源。新root0x197aee35的`MOV EBX,DWORD PTR[RDX]`因此读取0，保存游标仅前进4B，写S−1612..−1609。此链不能解释成读取PE或metadata头。原图44条指令、历史指针/写入链和无覆盖审计见[开发条目](reference/index.html#entry=loader-consumers-read)。

新编码源RVA0x12b6952a、文件偏移0x77892a，原字节a4ce963c；按32位XOR/NOT/BSWAP/ROR/ADD/BSWAP得到有符号增量+340062。后继0x19801e93，key0xed5d1755，source0x12b6952e，saved S−1612，F S−2112。滚动key高32位保持；尾部PUSH RDI/RET在F−8留下后继VA。

## 4字节传送与旧状态位的数据链

零U路径从S+76读取通知X的低32位，按byte selector写F+40，游标前进4B；该槽在step4又被8B flags覆盖，因此它不是永久保存的通知字段。进程加载路径使用新的R10 DWORD transport将读到的零写F+48，另一新解出的DWORD零写F+52；第一写完成时相邻4B仍需保留，不能提前合并成8B清零。

非零U路径读取两份旧ADD32(~V,1) flags，零U路径读取旧ADD32(~X,0) flags；NOR64得到它们的取反值。后续常量0xfffffffffffff7ea等于64位~0x815，再经NOR得到旧ADD flags &0x815。

零U路径继续通过两次NAND形成Phase30 NOR32 flags &~0x815。step16把两项相加；因置位区间不相交，ADD结果等价OR，即 `(旧ADD32 flags &0x815) | (NOR32 flags &~0x815)`。step18将组合值写F+88（S−360）。掩码涉及bit0/2/4/11，即CF/PF/AF/OF；其余位来自另一份保存值。完整未知位和各次运算新产生的flags均保留，尚未证明后继POPFQ或玩法使用。

## 开发接口

| 本项目函数 | 作用 | 证据边界 |
| --- | --- | --- |
| recognize_r10_read32 | 按原图审查指针/值存活区、4B宽度和分发 | 指针必须在保存区字典中可证明，未知地址停止 |
| r10_read32_dispatch | 固定DWORD编码的纯整数变换 | 不执行原生代码；高32位key保留 |
| recognize_boundary / boundary_specs | NOR64和4B传送的独立形状/效果合同 | 严格区分JMP和PUSH/RET残留 |
| prepare_cases / run_stage | 继承七个终态、完整符号定义和加载条件 | 未知U/V的读前别名与flags定义不得丢失 |
| validate_loader_consumers | 原字节、来源、独立数学和字节覆盖核验 | 数学环境不是实际游戏内存取样 |

原函数地址、反汇编、研究工具代码、关联条目与文件SHA见[离线API文档](reference/index.html#entry=loader-consumers-scope)。这些工具函数不属于恢复出的游戏源码；未有符号的原入口只用地址/形状标识。

## 终态

| case | 步骤 | 停止原因 | 下一RVA | 源RVA | key | saved / F相对S，字节 |
| --- | --- | --- | --- | --- | --- | --- |
| dll-0-unonzero | 7 | no_reviewed_stage_recipe | 0x1984fcc5 | 0x18e58d4d | 0x198f15a73 | 56 / -448 |
| dll-0-uzero | 19 | no_reviewed_stage_recipe | 0x198d2be1 | 0x18e7c2ab | 0x198f07eb8 | 80 / -448 |
| dll-1 | 7 | no_reviewed_stage_recipe | 0x1984f460 | 0x12b6954f | 0xed5fddc4 | -1632 / -2112 |
| dll-2-unonzero | 7 | no_reviewed_stage_recipe | 0x1984fcc5 | 0x18e58d4d | 0x198f15a73 | 56 / -448 |
| dll-2-uzero | 19 | no_reviewed_stage_recipe | 0x198d2be1 | 0x18e7c2ab | 0x198f07eb8 | 80 / -448 |
| dll-3-unonzero | 7 | no_reviewed_stage_recipe | 0x1984fcc5 | 0x18e58d4d | 0x198f15a73 | 56 / -448 |
| dll-3-uzero | 19 | no_reviewed_stage_recipe | 0x198d2be1 | 0x18e7c2ab | 0x198f07eb8 | 80 / -448 |

## 验证与复现

原位核对2119个不同指令地址（含旧重叠及下一候选，不是函数数）。独立集中验证通过；完整计数、来源审计、拒绝样例与hash见[validation.json](../../artifacts/game-research/core-loader-consumers/validation.json)。

```powershell
python -X utf8 tools/game-research/loader_consumers_probe.py
python -X utf8 tools/game-research/validate_loader_consumers.py
python -X utf8 tools/game-research/build_loader_consumers_reference.py
```

完整映像/metadata还原、方法注册、攻击/闪避/振刀执行及准确窗口尚未取得。真实游戏验收继续暂缓；本阶段没有新增性能收益或输入到画面延迟实测。软件包及此前源包解码范围不变。
