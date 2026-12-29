# V条件分区、源交接与加载续流

第三十四阶段，2026-10-23至24。七个冻结父条件分为八个活动状态与两条沿用返回；本批提交405个具名效果步骤，另列7次固定源前缀。原GameAssembly.dll SHA256 `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0`。原游戏目录只读；标准DLL加载、x64 ABI、正常完成、flat64/不回绕及映像与栈分离等条件继续保留。

## 父域分区与V读取约束

三个U!=0父状态各拆为V==1/V!=1，六条活动路径各44步；通知0且U==0切换后32步，attach继续109步。通知2/3且U==0的两条已审返回沿用第三十三阶段原报告及哈希，新增具名步骤为0。7次固定前缀、405个具名步骤和两条沿用返回分别计数，不把条件分区当成实机分支。

V是原`U+0x118`条件DWORD快照，并非实测值。先前32位NAND结果满足 `~((~V32+1) mod 2^32) mod 2^32 = V32−1`，所以从其逻辑flags提取的反ZF恰好为`V32!=1`。每个V分区只替换该完整表达式的5个精确节点，涉及S−392、S−368、S−80三个8B单元；原U条件、V定义、完整flags定义及读取前保存区字节别名均不改。

独立核验从每case原有16个基环境开始，仅为目标V的未知字节选择满足分区的数学值。已知保存字节始终优先；若别名已经迫使V落入相反分区，就拒绝该样例并记录已知字节mask，不改U、已有字节或原定义。128次尝试接受113、拒绝15；113个样例不是U/V穷举。本批只出现0或4个已知别名字节，1..3未在当前基环境出现，原定义仍完整继承。这些样例用于核验等价性，不是游戏取值分布。完整before/after、接受/拒绝及mask见[API条目](reference/index.html#entry=loader-resume-vsplit)。

## 两个真实源消费者与寄存器交接

0x197eab94的42条固定profile消费S−80的8B指针、推进saved8B，将其放入R11；RDI以扣除DIR64 delta后的preferred VA作为key，R11减4读取原DWORD，分发使用RBX和PUSH/RET。0x197f732b的38条profile把原RDI源布局交给R10倒向读取、R9保存游标、RDI key、RSI目标并JMP RSI。它与R10正向布局的R11 key/RDI目标不同，不能按源寄存器名字近似处理。

两者原DIR64字段分别为RVA0x197d6024与0x197c5582，均在PE重定位表中为type10且原8B全零。规范化key保持高32位，F不变，原生栈净变化为0。PUSH/RET在F−8留下目标指针；JMP在F−8留下更新后的key。

| 条件 | 保存指针的preferred VA，未加Δ | 原DWORD RVA / file offset | 原字节 | 下一RVA | 新key |
| --- | --- | --- | --- | --- | --- |
| U!=0, V==1 | 0x198e58bfe | 0x18e58bfa / 0x6a67ffa | b9025ee4 | 0x198c1c65 | 0x198eb37cc |
| U!=0, V!=1 | 0x198e58b18 | 0x18e58b14 / 0x6a67f14 | df8248c0 | 0x198626d5 | 0x198ed4dba |
| 通知0, U==0 | 0x19545c606 | 0x1545c602 / 0x306ba02 | 93a4b346 | 0x1988dfcf | 0x195494c38 |

六个V分区实例与通知0的一次交接均保留原位图、文件偏移、指针来源、DIR64、解码增量与F−8前后值，见[源交接参考](reference/index.html#entry=loader-resume-source)。源消费者成立并不证明已恢复metadata或玩法方法。

## R10倒向布局的四种旧效果

通知0且U==0进入0x1988dfcf后，23次QWORD上下文搬运、常量/帧读取/ADD64各3次，共32步。首步读取RVA0x1545c601的operand8d及0x1545c5fd的DWORD57043137，解出frame offset152、key_after_operand0x195494ca0、delta−283498、下一0x19848c65/key0x16ab2e036；saved−72→−64。

`classic_dispatch`复用冻结纯整数decoder，`recognize_classic`保留完整`legacy_proof`，显式规范selected blocks、conditional candidates、flags spans及字段名。旧`first_context_transfer`的`stored_symbol=saved_DIR64_relocation_delta`只描述最初搬运，适配器去掉该泛化错误标签，实际值始终来自当前保存区。首步仍搬运delta是当前数据来源的结果，不是给所有搬运指定同一内容。

本批只启用实际出现的四类，未启用cursor-push，也未套用旧false-arm repair。所有已提交自然JA均为taken，没有新增false-arm修复；validator的21个repair profile只表示固定字节审查，不是新增修复执行。精确32步、四种原图及本项目代码见[经典布局参考](reference/index.html#entry=loader-resume-classic)。

## attach的DWORD读取与JMP尾

0x197f7647先取8B指针S+88，再由`MOV EBX,[RDX]`默认段编码8b1a只读4B零，无SS前缀；saved−1616→−1612，结果仅覆盖4B，原S+92..95的flags高32位保持。原编码DWORD位于RVA0x123f174b/file0xb4b，字节f437e43d，独立公式解出704231，下一0x198a352e/key0xedda44a9。JMP RDI在F−8留下key，与旧PUSH/RET形状互斥。本批3次SS前缀编码检查属于后续旧QWORD读取，不能混称。

attach共继续109步，第56个具名步骤复用已有R10正向source reset，从RVA0x18e7c5f1/file0x6a8b9f1读daddc31a，解出75027，下一0x198c1ab3/key0x198e6e0e2。全部109步骤索引与完整case链接见[DWORD参考](reference/index.html#entry=loader-resume-read)。保存区零值不能命名成玩法开关或性能优化结果。

## 精确终态与下一缺口

下表所有路径均停在`no_reviewed_stage_recipe`；下一候选图已保存，候选效果尚未提交。RVA与file offset分开记录，saved/F的单位为byte，均非游戏帧或时间。

| case完整产物 | 步骤 | mode | 下一RVA | 源RVA | key | saved / F相对S，byte |
| --- | --- | --- | --- | --- | --- | --- |
| [dll-0-unonzero-veq1](../../artifacts/game-research/core-loader-resume/cases/dll-0-unonzero-veq1.json) | 44 | reverse | 0x1979a9f8 | 0x18e58b18 | 0xfffc2ccf | -80 / -448 |
| [dll-0-unonzero-vne1](../../artifacts/game-research/core-loader-resume/cases/dll-0-unonzero-vne1.json) | 44 | reverse | 0x1989245f | 0x18e58a32 | 0x1a2c | -80 / -448 |
| [dll-0-uzero](../../artifacts/game-research/core-loader-resume/cases/dll-0-uzero.json) | 32 | r10_reverse | 0x1979c4d7 | 0x1545c550 | 0x16072fe45 | 64 / -448 |
| [dll-1](../../artifacts/game-research/core-loader-resume/cases/dll-1.json) | 109 | r10_forward | 0x19821a82 | 0x18e7c703 | 0x178bdcdb | -1616 / -2112 |
| [dll-2-unonzero-veq1](../../artifacts/game-research/core-loader-resume/cases/dll-2-unonzero-veq1.json) | 44 | reverse | 0x1979a9f8 | 0x18e58b18 | 0xfffc2ccf | -80 / -448 |
| [dll-2-unonzero-vne1](../../artifacts/game-research/core-loader-resume/cases/dll-2-unonzero-vne1.json) | 44 | reverse | 0x1989245f | 0x18e58a32 | 0x1a2c | -80 / -448 |
| [dll-3-unonzero-veq1](../../artifacts/game-research/core-loader-resume/cases/dll-3-unonzero-veq1.json) | 44 | reverse | 0x1979a9f8 | 0x18e58b18 | 0xfffc2ccf | -80 / -448 |
| [dll-3-unonzero-vne1](../../artifacts/game-research/core-loader-resume/cases/dll-3-unonzero-vne1.json) | 44 | reverse | 0x1989245f | 0x18e58a32 | 0x1a2c | -80 / -448 |

- V==1的0x1979a9f8出现新prefix，静态候选为转R10正向布局；需按新整段profile审查，当前reverse合同不能直接继续。
- V!=1的0x1989245f与既有terminal source-switch原形相同，候选转RDI倒向布局。本模块引擎未接后续mode切换，不能把重遇入口当相同状态或循环。
- 通知0的0x1979c4d7为cursor-push候选，先保存旧游标地址而非该地址内容；现adapter只启四种旧效果。原图存在256B复制的false arm，但本case没有提交栈修复。
- attach的0x19821a82为SS QWORD读取候选。拒绝原因是`unreviewed_undefined_bswap_destination`：BSWAP DX后多了XADD DH,DL，再由MOV EDX完整覆盖。未定义值/flags向外部sink的传递需要单独审查，不能绕过guard。

两条沿用返回本批只核对旧report、parent与哈希，没有新的返回投影：原报告证明固定POP/POPFQ/RET尾部，返回槽S+152内容未知，未观测成功返回；POPFQ不是原入口完整RFLAGS。完整候选与拒绝原因见[停止边界](reference/index.html#entry=loader-resume-next)。

## 开发接口与复现

| 本项目接口 | 输入/输出及作用 | 关键边界 |
| --- | --- | --- |
| fork_v(parent) | 两个带v_split条件的memory/audit | 仅完整反ZF节点替换，V/完整flags/读前别名保留 |
| recognize_switch / switch_dispatch | 原候选图→固定profile；preferred key+DWORD→解码与下一合同 | 两profile、原位/字节/DIR64核验，调用方证明保存指针 |
| recognize_classic / classic_specs | R10倒读原图→四类规范化proof/具名效果 | legacy_proof保留，false-arm repair禁用 |
| recognize_read / read_specs | R10正向DWORD默认段读取/JMP新形 | 8B地址、4B值/写入、JMP尾互斥 |
| prepare_cases / run_stage | 七父域→8活动+2沿用→具名效果 | 原DLL只读，后续mode切换未自动提交 |
| validate_loader_resume | 原字节+独立整数公式+影子字节字典核验 | 数学环境拒绝冲突别名，不冒充取得实际U/V |

这些函数名及recipe名属于本项目研究工具，未作为原游戏函数名或恢复出的业务源码。原反汇编、工具代码及关联入口见[开发参考](reference/index.html#entry=loader-resume-scope)。复现按顺序运行`loader_resume_probe.py`、`validate_loader_resume.py`、`build_loader_resume_reference.py`；最后两个步骤要求父指纹与完整闭包一致。旧模块冻结，新模型不执行DLL、通用指令模拟或进程内存操作。

## 集中验收与剩余目标

validator SHA256 `55fb7e14dedf9b487dec84748d59d0a57c2ce44d3d64974d3cfd0261d94d6f03`。5350个原指令地址包含已有重叠、固定前缀和下一候选，不是游戏方法数；114786个公式检查、38个拒绝样例通过。完整数学环境接受/拒绝、源交接、精确读写及计数见[validation](../../artifacts/game-research/core-loader-resume/validation.json)。页面验收由主线程记录在[实现记录](core-loader-resume-progress.md)。

完整映像/metadata、方法注册、攻击/闪避/振刀执行与准确有效窗口仍未恢复。本批没有真实游戏性能、端到端输入延迟或服务端实现证据；目标继续保持。
