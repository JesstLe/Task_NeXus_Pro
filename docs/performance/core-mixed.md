# 混合宽度、条件源选择与RDI帧修复

第二十四阶段，2026-10-23。继承上一阶段已冻结证据；原GameAssembly.dll SHA256 `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0`。安装目录只读，没有加载DLL、启动游戏或取得进程内存。

## 结果与边界

两类X×16种S mod16全部保留：RDI倒向源各91步，正向源各59步，共2400条件步骤实例。97个到达的布局/入口组合，5175个不同原指令地址（含旧重叠与下一候选），不能当作5175个恢复的游戏函数。

本阶段没有新增外部读取。上一阶段单次条件快照U仍未知，但其NOR结果flags的ZF被后继实际提取，最终参与两个编码源的选择。完整Reader/方法注册、出刀/闪避/振刀执行函数和准确判定窗口仍缺。真实游戏继续暂缓；TN4.2软件ZIP保持原快照。

## 开发API与原始代码

以下函数名为本项目研究工具命名，不是游戏恢复出的C#方法。真实原始代码以各case的handler_file指向反汇编，保留RVA、file offset、bytes、相对边、活跃寄存器区间和flags约束。[离线参考](reference/index.html#entry=mixed-scope)提供完整实现、反汇编与关联。

| 项目函数 / recipe | 参数与结果 | 原位行为与限制 |
| --- | --- | --- |
| recognize_mixed(graph, mode) | 原图、rdi_reverse/forward → supported proof或拒绝 | 新规则加冻结旧规则，歧义拒绝；不解释任意原生指令 |
| nand_dispatch / rdi_nand64_flags_v1 | key64, word32, targetRVA → offset32/sign32、key64、后继RVA | 两NOT/OR，结果NAND64；RDI倒源/R11 key/R8保存/R9分发 |
| word_dispatch / forward_constant_word_v1 | key64, operand16, word32, targetRVA → value16、key、后继 | XOR DI,CX只改低16位；保存游标减2，写WORD |
| saved_dispatch / rdi_saved_qword_load_v1 | key64, word32, targetRVA → key、后继 | RBP保存地址的qword加载；原488b5c2500的SIB index=4且REX.X=0，RBP+0，无实际index |
| shift_dispatch / forward_shr64_bytecount_v1 | key64, word32, targetRVA → key、后继 | 值读8B，CL只读1B；保存游标减6；SHR count&63，原count=6 |
| rdi_nor_dispatch / rdi_nor64_flags_v1 | key64, word32, targetRVA → key、后继 | 两NOT/AND，NOR64；不能误套NAND |
| forward_nand_dispatch / forward_nand64_flags_v1 | key64, word32, targetRVA → key、后继 | 正向两NOT/OR；分别保留JMP与PUSH/RET残留 |
| reset_dispatch / rdi_saved_cursor_reset_v1 | key64, word32, targetRVA → key、后继 | R8=[R8]，需证明S相对地址；JA false才允许固定29指令修复 |
| recognize_forward_saved_ret / forward_saved_qword_ret_v1 | 原图 → 证明或拒绝 | 显式S相对qword加载；复用先前DWORD公式，另核对PUSH RBP/RET |
| review_reset_repair(graph, selected) | 选定JA的false后继 → literal29 profile | SHA `1907b29a27f7bfb9ed908efd0c5bd8a7c395f557a2fbaac7c699e0a599dc6937`；异形分支拒绝 |
| run_stage(...) | 先前已验收case、具名规则 → 新case/steps/frontier | 单一S相对稀疏字节字典；同址重叠保留；无host内存访问 |
| zero_flag_predicate(value, definitions) | ZF提取及原flags定义 → 关联注记或None | 保留原term；只在logical result的ZF明确时关联零测试 |

实现：[mixed_width_model.py](../../tools/game-research/mixed_width_model.py)、[named_recipe_engine.py](../../tools/game-research/named_recipe_engine.py)、[独立核验](../../tools/game-research/validate_mixed_width.py)。RIZ是反汇编显示名，no-index解释依据[Intel SDM Vol2A的SIB表](https://cdrdv2-public.intel.com/812383/253666-sdm-vol-2a.pdf#page=49)，并由原编码字段单独验证。

## WORD、字节计数和ZF的实际消费者

正向step0写WORD值6到S+78..79，旧S+72..77保留。key低16位先XOR，再按原DWORD规则更新低32位；更高位保持。

原NOR flags来自上一阶段U→~U→U的第二次NOR，其ZF恰为U==0。当前复制、NOR与mask链得到flags & 0x40。step8从S+78只读一字节count=6，SHR得到P=uint64(U==0)，保存游标S+70减6变为S+64，结果8B写S+72..79，覆盖前面的WORD；flags写S+64..71。这里的6不是帧数。

SHR count>1时OF未定义，AF未定义；逻辑操作AF未定义，CF/OF=0。完整RFLAGS保留未知位，不能与已知ZF或P直接等同。

## 条件源选择的结构等式

所有操作为64位；delta为DIR64装载差值，未赋真实数值：

```text
P = uint64(U == 0)
M = (P - 1) mod 2^64
source_va = ((~M & 0x198e6187a) + (M & 0x198e61794) + delta) mod 2^64
```

P=1时M=0，选择首选VA0x198e6187a（RVA0x18e6187a）；P=0时M=UINT64_MAX，选择首选VA0x198e61794（RVA0x18e61794）。32份终态结构逐一核对，正向的两种mask值均独立验证，另512次数学源选择交叉检查通过。样例不是实际读取U；不能选定其中一个作为真实路径。

## 29条指令的帧修复

RDI链最初两值均S+8，NAND得~(S+8)，再加0x648，NOR同值后得到(S+8)−0x648 = S−0x640。原R8=[R8]把保存游标复位为S−1600；JA false进入固定29条原指令。

```text
old_F = RSP
new_F = align_down(saved_cursor - 128, 16) - 256
RSP = new_F
push current_encoded_source_pointer
pushfq  # 算术flags来自原SUB aligned_destination, 256，RVA0x197aa45e
CLD
copy 256 bytes forward from old_F to new_F
popfq
pop encoded_source_pointer
jmp R9
```

上面为数据效应摘要，全部原29指令在case.steps[8].handler_file原图。第一搬移16情况中2种下移1536B、14种下移1520B；之后两次帧push又分别下移64/80B。48次条件搬移保留原始几何、临时source/flags保存、旧F−8 key残留以及未知源孔洞。复制必须把目的区未知对应字节清除，且旧物理帧仍在同一S字节字典；768次独立影子复制通过。256为复制字节数。

## 精确后继与尚未完成部分

RDI停在RVA0x198a493b，保存区顶指针等价首选VA0x192b752d6+delta；原图候选将切换到R10源、R9保存、R11 key、RDI分发。正向停在RVA0x198bcde3，R8新源来自上面的U条件。两个新契约尚未验收，不继续假定旧寄存器角色；这是自然新形状边界，非256步预算耗尽。

| B=X!=1 | S mod16 | 已提交步数 | 保存游标相对S / B | F相对S / B |
| --- | --- | --- | --- | --- |
| 0 | 0 | 91 | -1768 | -2112 |
| 1 | 0 | 59 | -80 | -448 |
| 0 | 1 | 91 | -1768 | -2145 |
| 1 | 1 | 59 | -80 | -465 |
| 0 | 2 | 91 | -1768 | -2146 |
| 1 | 2 | 59 | -80 | -466 |
| 0 | 3 | 91 | -1768 | -2147 |
| 1 | 3 | 59 | -80 | -467 |
| 0 | 4 | 91 | -1768 | -2148 |
| 1 | 4 | 59 | -80 | -468 |
| 0 | 5 | 91 | -1768 | -2149 |
| 1 | 5 | 59 | -80 | -469 |
| 0 | 6 | 91 | -1768 | -2150 |
| 1 | 6 | 59 | -80 | -470 |
| 0 | 7 | 91 | -1768 | -2151 |
| 1 | 7 | 59 | -80 | -471 |
| 0 | 8 | 91 | -1768 | -2120 |
| 1 | 8 | 59 | -80 | -456 |
| 0 | 9 | 91 | -1768 | -2153 |
| 1 | 9 | 59 | -80 | -473 |
| 0 | 10 | 91 | -1768 | -2154 |
| 1 | 10 | 59 | -80 | -474 |
| 0 | 11 | 91 | -1768 | -2155 |
| 1 | 11 | 59 | -80 | -475 |
| 0 | 12 | 91 | -1768 | -2156 |
| 1 | 12 | 59 | -80 | -476 |
| 0 | 13 | 91 | -1768 | -2157 |
| 1 | 13 | 59 | -80 | -477 |
| 0 | 14 | 91 | -1768 | -2158 |
| 1 | 14 | 59 | -80 | -478 |
| 0 | 15 | 91 | -1768 | -2159 |
| 1 | 15 | 59 | -80 | -479 |

## 集中核验与复现

原字节/Capstone文本、666相对边、877活跃区间、69段flags、34处既定sign-extension元数据修正、26个literal29 profile和3个no-index SIB检查通过。32×16数学环境检查38400步骤、40704值读、84480存储、20736 JA、768次复制、256次WORD部分覆盖/零谓词/游标复位；97036公式边界（含全部65536 WORD输入）与74个拒绝fixture通过。

```powershell
python -X utf8 tools/game-research/mixed_width_probe.py
python -X utf8 tools/game-research/validate_mixed_width.py
python -X utf8 tools/game-research/build_mixed_reference.py
```

默认每case256步，允许1..2048。[summary](../../artifacts/game-research/core-mixed/summary.json)列全部case；[validation](../../artifacts/game-research/core-mixed/validation.json)保存工具/输出SHA。依赖前阶段冻结证据和本地Python/Capstone。结论以正常完成、flat64无回绕、无异步改写、映像/栈域分开为条件；没有通用指令仿真、实机游戏验收或输入延迟/帧数提升测量。
