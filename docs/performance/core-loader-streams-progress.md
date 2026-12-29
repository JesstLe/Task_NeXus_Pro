# 第三十八阶段实现记录

2026-10-24。第三十七阶段66自然步骤、两条非零U返回及两人工4B临界几何已验收，48份241条页面9/9通过。下一从三个活动终态继续，七条新旧边界沿用；旧阶段全部冻结。

## 当前三个缺口

- 通知0/U!=0/V!=1停0x19868617，已审42条RSI源交接。S−88为0x198e5955f+Δ，当前条件与原U==0不同，完整memory/defs必须保留，不称循环。
- RSI停0x198569b3，新39条ADD64变体；S+48为8、S+56为S+64地址，候选和为S+72。旧数学/decoder常量相同，但旧规则强制BSR DX,BP及MOVSXD scratch，此图无BSR、另有MOVSX RDX,CX，需要精确新shape。
- attach停0x198b9ba6，新102行DWORD帧图；数学/4B宽度/JA尾与先前99行profile相同，但新整图不匹配。只可增加已审原位变体，不放宽旧整体签名；4B几何修复继续保留。

## 有限换流表与顺序事件

建议将下列五项已审固定profile作为独立表，由`(input_mode,root_rva)`唯一分派。原recipe、完整proof、原字节/位置/边/guard及纯decoder全部复用，不猜寄存器或接受未知root。

| RVA | 输入mode | 输出mode | 源 / 保存 / key / 目标 | source bias / 读后推进 | 尾 |
| --- | --- | --- | --- | --- | --- |
| 197eab94 | reverse | reverse | R11 / R8 / RDI / RBX | −4 / 0 | PUSH RBX/RET |
| 197f732b | rdi_reverse | r10_reverse | R10 / R9 / RDI / RSI | −4 / 0 | JMP RSI |
| 1979a9f8 | reverse | r10_forward | R10 / R9 / R11 / RDI | 0 / +4 | PUSH RDI/RET |
| 1989245f | reverse | rdi_reverse | RDI / R8 / R11 / R9 | −4 / 0 | JMP R9 |
| 19868617 | r10_reverse | rsi_reverse | RSI / RDI / R8 / R11 | −4 / 0 | JMP R11 |

全部saved+8、F不动。每事件须重新证明保存8B指针=P+Δ、原DLL版本、raw-zero DIR64/type10和实际文件DWORD，检查结束后原子提交mode、source/key/target、saved与F−8。JMP留key，PUSH/RET留目标；高32来自规范化P。失败不改变状态，不补零，不尝试猜布局。

新循环需显式逐事件input_mode/output_mode；initial.mode保留开始mode，case.mode/frontier.mode表达最终mode。handler缓存用(mode,root)，seen至少包括mode/state/memory，考虑defs摘要。普通具名steps保持原口径，换流另放source_handoffs，events索引给出权威顺序；独立validator沿events验证连续性，不假定普通steps总是相邻。总事件上限覆盖两类事件；旧普通source_reset不可重复计入registry。原生返回/无raw目标仍单列，不扩为任意RET/JMP或CPU解释器。

独立验收需覆盖五profile输入mode/raw/位置/边/公式、跨布局有序链、完整U/V/flags/读前别名继承、错误DIR64/source/bias/高32/F−8等拒绝样例，以及失败前零提交。同mode换流也应是有效事件。此处只是下一阶段设计依据，尚无新registry/engine实现或探针，不能计为已恢复代码。

## 实现与首轮探针

有限五route registry和schema2事件引擎已实现于新文件。普通`steps`保留原口径，`source_handoffs`单列，`events`引用两数组并给出权威顺序。每记录均含input/output mode；case.mode/frontier.mode为最终mode，initial.mode保留起始。seen摘要覆盖mode/state/memory/definitions，handler缓存仍按(mode,root)。总事件上限同时约束普通效果和换流。

`project_source_handoff`只准备结果，不改state/memory；版本、profile合同、唯一保存指针、DIR64/type10/raw0、固定字段文件偏移、原DWORD及key高32全部通过后才由循环一次提交。失败不增加成功事件、不改mode或F−8。两个既有普通source_reset规则仍计普通steps，未混入有限registry。

新RSI39指令ADD64变体、新102行DWORD帧变体各自独立固定原位签名，没有放宽旧规则；确认decoder原链一致才复用旧纯公式，false修复仍禁用。字段映射另补必须等于profile声明的file offset后重跑，统计不变。

自然三case已提交34普通步骤+1换流=35事件：通知0/V!=1从R10倒源转RSI后30步、原RSI3步、attach1步；0新增外部读取。另从已验证Phase36祖先完整状态重投影，93普通步夹两次换流，共95事件，顺序为RDI倒→R10倒→RSI倒。历史重投影单独保存在core-loader-streams-replay，不计作新的自然进展，不伪称实机执行或完整状态合并。集中独立validator尚在进行；当前不能称整批验收完成。

## 集中验收与冻结

最终独立验收通过。自然48个基环境尝试接受47、别名冲突拒绝1，514普通数学步骤+15换流检查=529数学事件；历史重投影16尝试接受15、拒绝1，1395普通+30换流=1425数学事件。81900整数公式通过；自然原地址1256、自然/replay并集2809分别计数，控制helper的217条原指令记录单列，不冒充新的自然地址或游戏方法。

五路最小S字典pure prepare正控均通过，其中同mode有效事件1项。95项prepare拒绝、25项registry拒绝与1项dispatcher拒绝合121；30项损坏输出仅由独立oracle拒绝，未声称producer拒绝、未用monkeypatch。300项输入state/memory/proof不变性检查完成。另6schema及10shape拒绝样例，所有类别分账。

独立integration将max_events限制为1，验证只提交1次换流、0普通步即停止；缺少保存指针时0事件、mode/state/defs/memory完全不变。上限0和2049拒绝，两个builtin普通source_reset仍只计普通步骤。二审补强了op/宽度/JA记录绑定、handoff.result完整坐标、natural/replay精确父来源锚定，随后重跑，无producer变更。116输出哈希含16个control evidence引用及bound/failure真实产物，父工具/证据闭包完整；七旧边界只按hash沿用，没有重采样。

validator SHA256：`0b952da64a032497c4332b9853e849a34ab0e47701927e218b82a5061a62b2a7`；validation SHA256：`2886a89118ab431f7981c34aa7becafc21cc3f723c2ec457ce4ef235c6e01cfe`。

新增[报告](core-loader-streams.md)和6条开发参考；当前49份247条、0未解析关联。[最终页面验收](../../artifacts/reference-verification/2026-10-24T07-47-34-991Z/report.json)9/9通过，247条深链接/代码原文、搜索、筛选、关联、本地资料、复制、窄屏、安全文本及无外部请求完成。events/registry/RSI/DWORD四条1440/390px共8张截图已逐张查看，无页面横向溢出或控件重叠，见[专项记录](../../artifacts/reference-verification/2026-10-24T07-47-34-991Z/loader-stream-views.json)。

855份源指纹再次一致，402完整bundle/6164块及软件包保持快照，142头/目录另计。Phase38新模型/registry/engine/probe/validator/control audit及自然/replay/bound产物冻结；下一只写新文件，已准备两个原位模型但尚未投影，见[第三十九阶段入口](core-loader-logic-progress.md)。完整映像/metadata、玩法方法和准确窗口仍未恢复，未宣称目标完成。
