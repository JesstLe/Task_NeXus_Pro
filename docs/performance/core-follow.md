# 条件未知读取与RDI源布局续流

第二十三阶段，2026-10-23。原GameAssembly.dll SHA256 `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0`，安装目录只读。上阶段实际缺失的虚拟源值仍未取得；本阶段以变量表示条件结果，推导原代码的后续数据关系。

## 实际范围

保留32情况（两类X×16种S mod16）。新RDI布局各97步，原正向布局各11步，共1728个条件步骤实例；67个到达layout/root组合，3630个不同原指令地址，含旧重叠与两个下一候选，不能累加为全新的3630个函数。

正向每case只引入一次未知外部qword变量，16个case共16个条件读取实例。这里没有获取新的真实内存值、游戏方法或战斗窗口。全部原编码读取、显式值读取、覆盖前值、状态、F/S几何与终态保存在[summary列出的32个case](../../artifacts/game-research/core-follow/summary.json)。

## 缺失数据的条件语义

原RVA0x19892fab的MOV读取地址0x18f7038d0+delta，对应.vmp0虚拟区没有raw文件字节。这一事实不变。项目用`external_qword_snapshot(phase23_b1_a0_step0)`表示这一次读取正常完成时的任意64位结果，以下记U。U不是采集数据，也没有赋实际值。

每个读取实例有自己的变量、原地址表达式、原MOV位置和宽度。未来同址读取默认是另一个新变量，不能擅自认为内容不变。任意值数学样例与原游戏数据分开；对U取0、1、全1或高位值只检查模型关系，不推定游戏真的出现过这些值。正常完成、普通平坦64位与映像/栈存储域分开是明确条件，未做进程读取、DLL执行或游戏运行。

X仍是最初原RDX push快照的低32位，B=X!=1是旧路径条件；U来自本次64位虚拟区读取。没有证据把X与U等同，也不将U命名为某个玩法状态或配置字段。

## U的原代码消费者

| 正向step | 原关系 | 数据证据 |
| --- | --- | --- |
| 0 | 外部qword正常完成时的结果记U，写入S+72 | 原MOV、地址来源、未采集标记保留 |
| 1 | S+72的U传入F+112 | 固定frame字节偏移，不是时间 |
| 2/3 | 从F+112分别压入S+72/S+64 | 同一已保存值的两次复制，不是两次外部读取 |
| 4 | NOT U、NOT U、AND，得~U；保存flags | 原64位逻辑及保存位置分别核验 |
| 5 | 移走该次flags，留下~U | 不把完整flags设常数 |
| 6 | 压入原保存游标地址S+72 | 明确S相对地址来源 |
| 7 | SS:[S+72]读取~U，写至S+64 | 普通平坦SS条件；统一字节字典保持别名 |
| 8 | NOT ~U、NOT ~U、AND，结果还原U | AST确认为原opaque节点，并非猜测U |
| 9/10 | 分别传送第二次flags和U | 各自保留原来源 |

两次NOR的值构成`NOR(U,U)=~U`与`NOR(~U,~U)=U`的64位恒等式，所有U都成立。首段ZF条件是U==UINT64_MAX，次段ZF条件是U==0；CF/OF均为0、AF未定义，完整RFLAGS仍未知，不能把两个保存word混同。这一层只证明底层数据关系，没有证明玩法意义或实机可达。

## RDI/R11/R8/R9布局的97步

源RDI倒向，key为R11，保存游标R8，目标R9，帧RSP。五种明确原形状分别审查：qword传送、常量qword压栈、frame qword压栈、ADD64保存flags、保存游标地址压栈。没有只替换旧寄存器显示名。

传送的8位NEG/DEC/NOT链化简为`1-(operand XOR key_low8)`；frame压栈另一条NEG/DEC/NOT链化简为`operand XOR key_low8`。两者均模2^8，不能互用。原DWORD解码公式各自保留；更新低8/低32 key时保留其余位，32位结果符号扩展加当前handler RVA。

常量0x18f6de770及后续0x18f6de772等仍沿实际保存的DIR64 delta形成加载后地址，不能只由地址数字猜功能。所有保存值、原来源和帧覆盖在case中保留。凡已提交JA，都另按实际F/S比较证明为true；10752个数学环境比较中最小正差104 byte，本阶段没有新帧搬移。false原搬移图保留但未投影。

## 项目API

| 函数/规则 | 实际作用 | 边界 |
| --- | --- | --- |
| recognize_follow / review_layout | 固定具名指令、活跃写入、宽度、flags及边审查 | 原图/候选路径，不是通用解释器 |
| rdi_dispatch | RDI qword传送的byte/DWORD公式 | 源-5、保存游标+8 byte |
| rdi_constant_dispatch | RDI常量qword与新DWORD公式 | 源-12、保存游标-8 byte |
| rdi_frame_dispatch | RDI frame偏移与DWORD公式 | 源-5、保存游标-8 byte |
| rdi_add_dispatch | RDI ADD64后的DWORD分发 | 值/flags单独记录，保存游标不变 |
| rdi_cursor_dispatch | 压栈S相对地址后的DWORD分发 | 源-4、保存游标-8 byte |
| external_snapshot | 为单次读取构造未知结果节点 | 不做读取，不生成实际数据 |
| indirect_forward_dispatch | 原外部读取后的独立DWORD分发 | 不依赖U的数值 |
| forward_nor_dispatch | 正向NOR后的独立DWORD分发 | 值/flags按64位逻辑分别保留 |
| forward_cursor_dispatch / forward_stack_read_dispatch | 保存地址压栈、显式S相对读取后的分发 | SS条件和统一字节别名保留 |

这些函数名均由项目命名，不是恢复出的游戏C#函数名。完整项目代码、相关原反汇编与关联在[离线API条目](reference/index.html#entry=follow-rdi-rules)。

## 精确下一状态

| 条件 | 下一handler RVA | 源RVA | key | 保存游标 |
| --- | --- | --- | --- | --- |
| X==1 | 0x19890990 | RDI:0x18e7f84e | R11:0x178f41d0 | R8:S-16 |
| X!=1 | 0x197f4c8c | R8:0x18e6165f | RDI:0xe8627d44 | R11:S+80 |

前者出现新的64位逻辑原形状，后者出现WORD输入、低16位key更新及2B保存写入。当前未套用旧规则；全部原字节和停止状态已保存，下一需按真实宽度与角色继续，不能把WORD当8B或整64位key更新。

| B=X!=1 | S mod16 | 本阶段已提交步数 | F相对S（byte） | 条件外部读取实例 |
| --- | --- | --- | --- | --- |
| 0 | 0 | 97 | -448 | 0 |
| 1 | 0 | 11 | -448 | 1 |
| 0 | 1 | 97 | -465 | 0 |
| 1 | 1 | 11 | -465 | 1 |
| 0 | 2 | 97 | -466 | 0 |
| 1 | 2 | 11 | -466 | 1 |
| 0 | 3 | 97 | -467 | 0 |
| 1 | 3 | 11 | -467 | 1 |
| 0 | 4 | 97 | -468 | 0 |
| 1 | 4 | 11 | -468 | 1 |
| 0 | 5 | 97 | -469 | 0 |
| 1 | 5 | 11 | -469 | 1 |
| 0 | 6 | 97 | -470 | 0 |
| 1 | 6 | 11 | -470 | 1 |
| 0 | 7 | 97 | -471 | 0 |
| 1 | 7 | 11 | -471 | 1 |
| 0 | 8 | 97 | -456 | 0 |
| 1 | 8 | 11 | -456 | 1 |
| 0 | 9 | 97 | -473 | 0 |
| 1 | 9 | 11 | -473 | 1 |
| 0 | 10 | 97 | -474 | 0 |
| 1 | 10 | 11 | -474 | 1 |
| 0 | 11 | 97 | -475 | 0 |
| 1 | 11 | 11 | -475 | 1 |
| 0 | 12 | 97 | -476 | 0 |
| 1 | 12 | 11 | -476 | 1 |
| 0 | 13 | 97 | -477 | 0 |
| 1 | 13 | 11 | -477 | 1 |
| 0 | 14 | 97 | -478 | 0 |
| 1 | 14 | 11 | -478 | 1 |
| 0 | 15 | 97 | -479 | 0 |
| 1 | 15 | 11 | -479 | 1 |

## 集中核验与复现

3630原指令地址、523相对边、598活跃区间、48段flags和23处既定sign-extension元数据调整核对通过。32情况×16个数学环境，27648步骤公式、25344值读、58624字节shadow存储、10752 JA、256条件快照、256符号NOR/两ZF关系和256 S相对读取通过；15660新公式边界、40个拒绝fixture与3项快照隔离检查通过。初始快照分别接入上一阶段post_memory或读取前final_memory，旧证据和工具指纹保持一致。

```powershell
python -X utf8 tools/game-research/conditional_follow_probe.py
python -X utf8 tools/game-research/validate_conditional_follow.py
python -X utf8 tools/game-research/build_follow_reference.py
```

每case默认128步，允许1..1024；实际因后续新形状停止，未耗预算。完整输出/工具SHA见[validation](../../artifacts/game-research/core-follow/validation.json)。结果是在明确条件下的静态投影，没有采集U、执行游戏、模拟任意原生指令或取得玩法窗口。全链路目标继续，真实游戏仍暂缓，TN4.2软件ZIP保持原快照。
