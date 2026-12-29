# 第二十四阶段实现记录

2026-10-23。上一阶段34份164条、页面9/9；原工具和输出冻结。

- 已完成mixed_width_model.py、named_recipe_engine.py与mixed_width_probe.py：按真实RDI/正向角色核对NAND/NOR、WORD/低16位key、1B shift count、保存区6B调整、S相对qword加载、游标复位与固定29指令false修复；不解释任意原生指令。
- 32情况完整保留。RDI各91步，正向各59步，共2400条件实例，自然停于两个新源/寄存器切换形状，未耗256步预算。B0保存区顶是0x192b752d6+delta；B1以P=uint64(U==0)、M=P−1选择0x198e6187a或0x198e61794+delta。U没有实际读取，源选择结构与两个mask值分别验证。
- 原WORD值6写S+78..79，保留低6字节；后续从该处仅读count一字节，SHR结果8B覆盖旧WORD。RDI复位到S−0x640后原false profile复制256B：首搬移1520/1536B，后两次64/80B，各case保持不同S/F几何。
- validate_mixed_width.py集中通过：5175原指令、666边、877活跃区间、69 flags、34既定元数据修正；38400步骤、40704值读、84480存储、20736 JA、768复制；256 WORD覆盖/零谓词/复位，512源选择、32结构等式、97036公式边界（含65536 WORD输入）、74拒绝fixture。合成样例不是游戏值。
- 已生成[技术报告](core-mixed.md)、5条API参考与代码关联。35份169条、0断链，[离线页面9/9](../../artifacts/reference-verification/2026-10-23T04-55-23-786Z/report.json)；WORD/帧修复/源选择3条的1440/390px截图均已查看，无页面横向溢出或控件重叠，[专项记录](../../artifacts/reference-verification/2026-10-23T04-55-23-786Z/mixed-views.json)。
- finalize_evidence重新核对855项（445原始/410派生）全部一致；402完整目标容器6164块及另外142个metadata-only头目录的记账范围不变；TN4.2软件ZIP没有覆盖。本阶段model/engine/probe/validator与core-mixed产物冻结，后续另建模块。
- 未完成：下一RVA0x198a493b与0x198bcde3的新契约、U两个条件下的后续编码源。完整Reader/方法注册、玩法执行和准确窗口仍缺，真实游戏暂缓。链剑皮肤独立线程未触碰。
