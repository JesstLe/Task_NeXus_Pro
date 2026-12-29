# 第二十八阶段实现记录

2026-10-23。Phase27模型/产物冻结，38份186条、页面9/9。全部48条件与V读取前S字节约束继续保留。

- 已完成add32_model.py、add32_engine.py、add32_probe.py：新R10 source reset全48原指令profile、DIR64原字段和两个ADD32规则。结果4B/flags8B/保存游标−4、PUSHFQ时刻与32位状态位单独核对；addition_flags32保留operand/result term和bits=32，旧helper不改。
- 48条件全保留：R10各24步、reverse非零各6步、RDI零各4步，共544后继实例，另16次源重设。完整继承V读取前S字节别名，未新增外部读取或收窄U/V真实值。
- 非零路原输入~V和1，ADD32得到−V，后继两份−V的NAND32得到V−1，保存ZF等价V==1。ADD的CF/ZF等价V==0，OF等价V==0x80000000；与父~V的ZF不同。另一条仍为~X+0，CF/OF/AF=0，没有把X当V。未证明之后哪个控制流/玩法消费此ZF。
- validate_add32.py集中通过：1521原指令、169边、220活跃区间、11 flags、1既定元数据修正、4旧修复profile及1原SIB；8704步骤、585088初态字节、9472值读、18432存储、1792 JA、256源重设/继承别名/V状态位/V==1/原X+0、512 S读；32 ADD输入与16双输入结构、9算术边界、85新公式边界、51拒绝fixture通过。
- 已生成[技术报告](core-add32.md)与5条参考。39份191条、0断链，[页面9/9](../../artifacts/reference-verification/2026-10-23T06-05-48-696Z/report.json)；V==1/flags位宽/源重设3条1440/390px截图已查看，无页面横向溢出或控件重叠，见[专项记录](../../artifacts/reference-verification/2026-10-23T06-05-48-696Z/add32-views.json)。
- 855源指纹（445原始/410派生）重核一致；402显式容器6164块及另142 metadata-only头目录范围不变；软件ZIP未覆盖。Phase28模型/引擎/探针/validator及core-add32产物冻结，后续保持conditional_dword_read/logical_flags32/addition_flags32定义，不能丢失别名或位宽。
- 下一：R10 0x19871923/源0x18e711b0是新游标压栈；reverse 0x198c39b3/源0x18e58d8b是DWORD运输；RDI 0x198952bf/源0x18e7c31a是新NOR32。下一消费者/解码尚未审查。U/V真实值、完整Reader/方法注册、玩法执行和准确窗口仍缺；真实游戏暂缓，链剑独立线程未触碰。
