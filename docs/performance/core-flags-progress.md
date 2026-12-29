# 第十九阶段实现记录

2026-10-23。目标仍为完整离线链路；原安装目录只读，不执行/仿真DLL，不访问宿主栈。

- 新增 `flag_flow_model.py` 与 `flag_flow_probe.py`，从第十八阶段不可变终态继续；补充NAND64与一处可证明AH写入失效的LAHF qword读取，跨阶段新符号使用phase19名称。
- 新增 `word_trace_memory.py`，在前阶段字节区间API上明确支持2字节写入，未修改被冻结的旧工具。
- 已推进69步/84次符号写入（83次8B、1次2B），50不同根，2594原指令地址；原WORD公式解出6，SHR64读取该值并将掩码后的bit6变成0/1。
- 已确认常量0xfffffffffffff7ea对应0x815的64位反掩码，另有0xffffffffffffffbf对应bit6反掩码；不将完整未知flags设常数。
- LAHF新增“所有模型输出/数据/地址/key均有活跃守卫，完整EAX kill，非零SHR重定状态flags”的审查；不依赖“AH完全未读”假设。新脚本保留原指令和省略witness，未改旧阶段工具。另有一处16位BSWAP CX结果未定义但按Intel不改flags，受守卫结果失效后独立通过，旧通用拒绝不变。
- 当前frontier：RVA0x1984a1cc，源RVA0x15451583，整数key0xfffffffe955f1578，保存游标-56。下一push到-64使JA差=0..15，余数0走搬移、其他taken；必须保持条件，不默认某个ABI对齐。
- SHR结果规范化为extract(not(opaque(pushfq_after_nand32(phase18_step25))),6,1)。已重新回放第十八阶段step19/21/25，确认~X→-X→X-1（32位），取反ZF后等价于X!=1；X保持原RDX push快照低32位未知，不命名为ABI参数或玩法条件。
- 新增flag_boundary_audit.py：原34条搬移/分发指令精确检查，16余数分两类；a=0时newF=oldF-64，RCX256/CLD/REP MOVSB，其他F不变。正帧投影保留物理旧尾部，未知源擦掉目的旧知识；不包含负偏移瞬时push槽或完整flags，不是可恢复原生状态。
- validate_flag_flow.py集中通过：2594指令、407边、462活跃范围、37flags、4省略原指令；32组2688写入、279公式、8220代数/谓词、17408掩码、73728部分读、48重叠复制、16对齐及33拒绝fixture。发现宽源写入窄cell后精确读取携带高位，已在本阶段WordTraceMemory.get截断，旧工具未变。
- build_flag_flow_reference.py生成最终core-flags.md与7条参考；最新29份141条、0断链、离线交互9/9通过，验收artifacts/reference-verification/2026-10-23T02-27-18-195Z/report.json。查看1440px/390px截图未见页面溢出或控件重叠。855源指纹一致，便携ZIP SHA仍99f8111e2626ff3345c0283af3f6f8f757fd80b1510f089e9673c71c2f331451。
- 下一条件后继：RVA0x19880446、源0x1545157e、key0xfffffffe955c77aa、游标-64；原位图已存conditional-next-handler.json。尚未按两类F几何继续，完整引导/Reader/注册/玩法消费者及准确窗口未恢复；全链路目标保持进行中。链剑素材由独立线程负责，本模块未读写其产物。
