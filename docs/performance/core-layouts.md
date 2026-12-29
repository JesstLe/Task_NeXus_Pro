# 新布局续流、寄存器写集合与虚拟区读取

第二十二阶段，2026-10-23。固定原GameAssembly.dll SHA256 `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0`。只读安装文件，不加载/执行/仿真DLL，不读取进程或宿主栈。原代码、项目数学API及正常完成条件分开。

## 实际范围

继续上一阶段全部32条件（X两类×S mod16的16种余量）。X==1各63步，X!=1各28步，共1456个条件步骤实例，9类实际规则。不是1456个函数或帧。到达47个不同layout/root组合；主图2628个不同原指令地址，含下一新布局候选共2692个，重叠按地址去重。

已提交步骤包含两套qword传送、常量qword压栈、frame qword压栈、ADD64，以及倒向游标压栈。每个case保存原encoded byte/DWORD/qword、key、显式读取/存储、覆盖前值、F/S坐标、条件和完整所建模终态。

终点分开：X==1又进入一次47原指令的布局切换，单独保存16份条件后内存/下一契约，不混入上述63步；X!=1定位到需要未知虚拟区值的原MOV，停在读取前。没有新增bundle解码、玩法方法名或有效判定窗口。

## 项目API与原效应

| 项目函数 | 明确输入/作用 | 单位/边界 |
| --- | --- | --- |
| recognize_layout / review_layout | 原有界图、两种明确角色；关键指令、活跃部分寄存器族、内存宽度、栈和边审查 | 项目规则名，不是原游戏方法 |
| decode_transport | layout、64位key、8位operand、32位word、当前RVA | 输出帧偏移为byte，源移动倒向-5/正向+5 |
| decode_constant | 各布局独立64位字面量与32位分发变换 | 源移动-12/+12，保存游标-8 byte |
| decode_frame | 各布局独立byte偏移、qword frame读和32位分发 | 源移动-5/+5，保存游标-8 byte |
| decode_add | 各布局独立DWORD分发；两qword相加/保存flags在数据层单独记录 | 源移动-4/+4，保存游标不变 |
| decode_cursor | 明确倒向角色的保存游标地址压栈与DWORD分发 | 压入S+offset，源-4、保存游标-8 byte |
| reviewed_write_families | 三个明确sign-extension编码的保守defs修正 | 不求值原生寄存器 |
| recognize_terminal / terminal_dispatch | 固定47原指令序列及下一源指针/key/分发 | 版本固定，RVA与首选VA分开 |

完整源码及相关原反汇编在[离线API条目](reference/index.html#entry=layouts-recipes)，[summary](../../artifacts/game-research/core-layouts/summary.json)列出全部32份case与指纹。字典只是所建模字节，不是完整原生栈或机器状态。

两套布局的byte/DWORD解码器分别审查，没有只换显示寄存器名。byte操作模2^8、word分发模2^32、常量模2^64；DWORD符号扩展后加当前handler RVA。DIL只改变key低8位，栈上DWORD XOR只改变key低32位，均保留其余位。

## 保存值与delta的真实来源

前19次传送从S-72到S+72依次读取qword，把源区值放到两套不同帧槽；源包括原保存快照、S相对地址和已保存DIR64 delta。step19两分支均解得常量0，step20从各自帧slot72/80取delta，step21执行ADD64。结果为未知delta，不能把delta+0写成0；CF/OF/AF可约束为0，其余完整PUSHFQ仍未知。step22/23分别保存flags与结果。

倒向step24的0x19545d971和step28的0x198e7fa76分别加同一delta。后者经后续原传送/压栈成为S-88栈顶，实际被新的源切换段消费。正向step24为0x18f7038d0，加delta后成为下一间接读取的地址；这些数字是首选VA常量，不凭数值命名玩法函数或参数。

本批全部原JA的比较是保存游标与F+320；560个实际条件实例在16个数学环境检查8960次，差均正，最小40 byte。全部16种F几何独立保留，本批没有新帧搬移；false分支原rep movsb指令仍保存，未执行，也未把旧布局修复公式直接复用。不能将这类栈边界条件解释为战斗窗口。

## Capstone保守写集合的明确修正

本机Capstone5.0.7对6699、99、4899分别报告累加器和数据寄存器为implicit defs。Intel的定义保持累加器不变，仅将其符号扩展到数据寄存器，flags不变。[Intel SDM 253666-082US，CWD/CDQ/CQO，PDF p425](https://cdrdv2-public.intel.com/812383/253666-sdm-vol-2a.pdf#page=426)

新模块只对三个字面编码修正写集合，保留原始Capstone输出、原字节和审查采用的族；结果数值仍未知。9处原位调整、全部live spans和6个字面编码检查通过。98/4898/6698实际写累加器，AL/CDQE插入活跃qword范围会被拒绝；没有修改Capstone或冻结旧工具。

98/4898/6698/9f仅按明确编码允许，真实写入仍进入区间审查。本批遇到的LAHF在后续明确全RAX写入前失效，算式不依赖该临时值；正常完成及64位模式支持该指令为条件，未做CPUID或实机执行验证。

## 倒向终点：47指令切换到RDI/R11/R9

RVA0x1989245f先取S-88的0x198e7fa76+delta到RDI，R8前进8至S-80。标准DIR64字段RVA0x198dbbf3在文件为8字节0；加载差值消去后R11得到首选VA作为key。RDI减4，从原RVA0x18e7fa72读取DWORD。

该DWORD先XOR低32 key，再BSWAP、减0x64d001b3、ROR1、NOT、DEC；结果符号扩展加原LEA锚点0x198dbc10。新key为首选VA XOR zero_extend(结果)。字段的type10/raw0由独立PE表重核；全部47条采用固定原序列签名`c38b6a629d662b1825676a09e24e8d2410095fa913d6ee5baf4cb362381660ce`，不泛化任意指令解释。

| 新角色 | 条件后值 |
| --- | --- |
| 源寄存器 | RDI，倒向，RVA0x18e7fa72+实际ImageBase |
| 滚动key | R11=0x1670a2d0f（64位整数） |
| 保存游标 | R8=S-80 |
| 分发目标 | R9，下一RVA0x197b9389 |
| 帧 | RSP，保持各case原F几何 |

case.frontier的post_memory保留一次F-8 key残留覆盖，next_contract和下一原图分别保存。这不是完整CPU快照；不能继续把R11视为源、RDI视为key或RBX视为分发目标。256个数学环境核验该切换的读取、公式、角色和后内存。

## 正向终点：实际消费无raw虚拟区的地址

正向step24、26形成0x18f7038d0+delta，step27仅把flags搬走，使S+72留有该指针。原RVA0x19892f9f将指针读到R9，原RVA0x19892fab执行`49 8b 19 / mov rbx, qword ptr [r9]`，随后准备写回保存槽。

对应首选VA0x18f7038d0、RVA0xf7038d0位于.vmp0虚拟区，节raw size=0。这个8字节源没有磁盘原值；没有补零、读取进程或执行DLL。case.frontier.uncommitted_indirect_read保存完整地址表达式、原MOV、PE范围与停止点，此load未计入28个已提交步骤。

虚拟区初始化/还原后的内容及该数据的职责仍未知，不能由本地原文件推断具体值、服务端归属或玩法判定。后续若保留未知load结果做条件静态追踪，应继续标明正常完成前提，不能冒充实读值。

## 32情况保留表

| B=X!=1 | S mod16 | 已提交步数 | F相对S，byte | 停止原因 |
| --- | --- | --- | --- | --- |
| 0 | 0 | 63 | -448 | register_contract_changed |
| 1 | 0 | 28 | -448 | indirect_source_without_original_file_bytes |
| 0 | 1 | 63 | -465 | register_contract_changed |
| 1 | 1 | 28 | -465 | indirect_source_without_original_file_bytes |
| 0 | 2 | 63 | -466 | register_contract_changed |
| 1 | 2 | 28 | -466 | indirect_source_without_original_file_bytes |
| 0 | 3 | 63 | -467 | register_contract_changed |
| 1 | 3 | 28 | -467 | indirect_source_without_original_file_bytes |
| 0 | 4 | 63 | -468 | register_contract_changed |
| 1 | 4 | 28 | -468 | indirect_source_without_original_file_bytes |
| 0 | 5 | 63 | -469 | register_contract_changed |
| 1 | 5 | 28 | -469 | indirect_source_without_original_file_bytes |
| 0 | 6 | 63 | -470 | register_contract_changed |
| 1 | 6 | 28 | -470 | indirect_source_without_original_file_bytes |
| 0 | 7 | 63 | -471 | register_contract_changed |
| 1 | 7 | 28 | -471 | indirect_source_without_original_file_bytes |
| 0 | 8 | 63 | -456 | register_contract_changed |
| 1 | 8 | 28 | -456 | indirect_source_without_original_file_bytes |
| 0 | 9 | 63 | -473 | register_contract_changed |
| 1 | 9 | 28 | -473 | indirect_source_without_original_file_bytes |
| 0 | 10 | 63 | -474 | register_contract_changed |
| 1 | 10 | 28 | -474 | indirect_source_without_original_file_bytes |
| 0 | 11 | 63 | -475 | register_contract_changed |
| 1 | 11 | 28 | -475 | indirect_source_without_original_file_bytes |
| 0 | 12 | 63 | -476 | register_contract_changed |
| 1 | 12 | 28 | -476 | indirect_source_without_original_file_bytes |
| 0 | 13 | 63 | -477 | register_contract_changed |
| 1 | 13 | 28 | -477 | indirect_source_without_original_file_bytes |
| 0 | 14 | 63 | -478 | register_contract_changed |
| 1 | 14 | 28 | -478 | indirect_source_without_original_file_bytes |
| 0 | 15 | 63 | -479 | register_contract_changed |
| 1 | 15 | 28 | -479 | indirect_source_without_original_file_bytes |

## 集中核验与复现

2692个不同原指令地址（含重叠和下一候选）、351条相对边、427个活跃区间、23段flags和9处sign-extension写集合调整复核通过。32情况×16环境，23296步骤公式、23040值读取、47872字节shadow存储、8960 JA和256新布局后置条件通过；31050公式边界、49个合成拒绝fixture和6字面编码检查通过。合成fixture不属于原游戏证据，整数/字节计算不是原生指令仿真或实机运行。

```powershell
python -X utf8 tools/game-research/layout_transport_probe.py
python -X utf8 tools/game-research/validate_layout_transports.py
python -X utf8 tools/game-research/build_layout_reference.py
```

每case默认最多128步，允许1..1024。本批分别因角色变更/缺少虚拟源原值结束，未耗预算。全部输出、验证器和独立工具SHA在[validation](../../artifacts/game-research/core-layouts/validation.json)。完整引导、metadata Reader、原方法注册及输入/攻击/闪避/振刀的实际执行与准确窗口仍未恢复，全链路目标继续；真实游戏验收暂缓，TN4.2软件包保持原快照。
