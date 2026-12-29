# 第三十九阶段加载逻辑与实际保存区消费者

2026-10-24。本阶段最终集中验收已通过，六条参考已生成，页面合并验收见文末。以下先保留准备与首探的历史记录：第三十八阶段冻结时为自然35事件、历史重投影95事件分账，49份247条页面9/9；本阶段在新文件准备原位形状，没有改动该批producer、旧模型或产物。

## RSI ADD64的45指令变体

两个RSI条件路径同停0x1987678a，五个数值state字段相同，但U条件、完整memory和definitions不同，不合并case或称循环。保存区S+48为0x10、S+56为S+72地址，若原ADD64效果正常完成则结果为S+88、flags留S+48。

新增`loader_logic_rsi_model.py`固定45条/140B完整profile。MOVSX RDX,R8W、XCHG DX,DX、结果MOV及NOT DL都不破坏ADD64 flags；PUSHFQ先保存，之后TEST/CWD及RDX scratch才出现。CWD只写DX，不写RAX，MOV EDX,[RSI]最终完整覆盖RDX。SAR R8B/ROL R8D在PUSH/POP R8之间，保存key仅由DWORD栈XOR更新。确认原DWORD解码链与旧纯公式相同才复用，未计算scratch值。原45行bytes/fileoffset及原DLL全SHA已静态核对；首轮数据效果投影见下，尚未经集中验证。

## R10 NAND32的97指令新形

attach停0x19896371，两个4B输入均0x0f7038d0，候选NAND32结果0xf08fc72f。保存游标应−4到S−1624；flags8B在新saved，结果4B在new+8，当前几何差168B。这里的32与8B flags宽度不同，不能套64位SF或扩大结果写入。

新增`loader_logic_nand_model.py`固定97行/342B整图和63行/225B taken路径，false修复禁用。BSWAP R8W在结果保存后、PUSHFQ前且不改flags；后RCR/INC发生在flags保存后，MOV R8D完整覆盖scratch再解码。独立纯decoder按实际XOR/NEG/DEC/NEG/NOT逐步mod32计算，等价式括号为`~((word ^ key_low32)+1) mod2^32`。原DWORDRVA0x123fcb6b/file0xbf6b，字节bef2489d，仅整数候选解到0x198aaace/key0x162b70d42；该原始模型准备结果现已用于首轮投影，尚未经集中验证，未执行原生代码。

本阶段已接入新聚合器并复用冻结有序事件循环，继续保留三个活动条件、七条边界、完整U/V/flags/读前别名及4B几何修复。完整映像/metadata、玩法函数和准确窗口仍缺，原游戏目录只读。

## 首轮探针与当时边界（历史记录，6步时未集中验收）

新聚合器与探针已接入冻结有序事件循环。三个活动条件各投影2个普通步骤，共6事件，无新增源交接或外部读取。两条RSI路径停在0x19799a7d，R10路径停在0x1979ab69；完整状态、条件与字节存储分别保存在core-loader-logic产物中，不因部分数值相同合并条件。

两份准备模型的原DLL指纹、原位字节、flags保存区间、混合宽度和decoder已完成独立只读复核。下一候选分别为保存区QWORD写与ADD32；尚未接入效果，也未集中验收。上述6步属于条件静态投影，不代表游戏执行或性能收益，不计入已发布247条参考库的验收成果。

## 最终模块验收

后续已接入RSI saved_write64与R10 ADD32两个实际消费者，最终三个活动条件各5步，共15普通事件，0换流、0新增外部读取；七旧边界按指纹沿用。RSI先由ADD64得到S+88，再将旧RBX快照写入该地址，8B写覆盖旧flags槽；完整值及两条不同U条件分别保留。R10的NAND32结果0xf08fc72f后续参与ADD32，4B结果与8B flags独立处理。

四个新原位形状的整图分别45/97/39/88条，共269条记录；当前图集673个不同原生地址不是方法数。独立原位字节、完整父/输出闭包、48数学环境尝试（接受47、1别名冲突拒绝）、235数学事件、49014 decoder公式、533存储核验通过。12个shape真实拒绝、4个schema拒绝、9个仅oracle损坏输出拒绝分别统计；三个独立人工stop控制为两个4B几何equal/false和一个缺失保存区目的指针，均0事件且state/mode/memory/definitions不变。

首轮人工几何fixture因未满足F的16字节对齐被既有geometry检查拒绝；修正为保持原F对齐、只搬移两DWORD测试操作数和人工saved游标，未改产品或冻结引擎。二审另补终态recognition与已核验原图全等，以及fixture初值/对齐绑定。修正后集中验证通过，最终validator SHA256 `e441d5324bad5518b05eebb90af2a2d5eda53c827f8bea66a0de79981dae446e`，validation SHA256 `12b84a1ca700b23f40235e5904368b89624a5a2d7f28424573b4f3f9e9b9d4fc`。

终态RSI为0x197e8af8，R10为0x198a6116，精确未接纳图和状态保留。[最终报告](core-loader-logic.md)、[validation](../../artifacts/game-research/core-loader-logic/validation.json)及六条logic参考已生成。原游戏目录只读；完整映像/metadata、玩法执行函数和准确窗口仍未恢复。

## 输入消费线索与最终页面验收

并行调查新增三条输入消费参考：真实InputConfig对象通过m_Script连接DeviceInputConfig，另两个breakqueue/cache对象及三个AssetBundle容器键/预加载对象原位复读；event28的三wire值→三Action行→三个只有4B ID的Logic行核对。57checks与888既有数据输入指纹通过。三原生PE共155556328B，六精确名称/键×两编码36组合全部0命中，xref未启动；仅覆盖明确磁盘字节，不能排除间接/受保护/运行时消费者。细节见[独立调查](input-consumer-leads.md)。

参考库最终51份256条、0断链，[页面9/9](../../artifacts/reference-verification/2026-10-24T08-26-40-745Z/report.json)通过；五条1440/390px共10张截图已逐张查看，布局无横向溢出或控件重叠，[专项记录](../../artifacts/reference-verification/2026-10-24T08-26-40-745Z/loader-logic-input-views.json)。首次页面检查发现原生结果把schema/时间等逐字段拆块影响阅读，生成器改为先展示结果与范围，再集中保留完整元数据；修改后重建与最终9/9重新通过，冻结调查数据未改。

855项既有源指纹复核一致，402完整bundle/6164块与142份仅头/目录范围分账；软件ZIP重核仍为5932780B、SHA256 `99f8111e2626ff3345c0283af3f6f8f757fd80b1510f089e9673c71c2f331451`。本阶段producer/validator/产物冻结；后续优先取得实际配置字段读取或Logic-ID注册/分发边，同时保留两个加载终态继续研究。整体全链路目标保持进行中。
