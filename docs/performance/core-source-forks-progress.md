# 第二十五阶段实现记录

2026-10-23。上一阶段35份169条、页面9/9及core-mixed模型/产物已冻结；沿完整32终态继续，保留原S/F与未知U。

- 已完成source_fork_model.py、source_fork_probe.py、fork_recipe_engine.py：RVA0x198a493b/0x198bcde3的46/52原指令完整profile，原relative edges，DIR64字段0x198af591/0x19871722与3个编码源的原DWORD逐一保留。B0进入R10源/R9保存/R11 key/RDI目标的新布局；B1重设R8源和RDI key。
- P=uint64(U==0)在B1的16父case各拆两条件。只收窄完全相同的P节点，每case仅3个cell表达式变化；U、flags整字、其它位及定义仍保留。全部分支有独立ID，未把U==0条件表述为真实观察。
- 48次源切换后，R10各20步（19传送+1常量），两种正向U条件各44步，共1728后继实例。新R10 constant的NOT/NEG/INC/NOT/NEG等价x+3；JMP/RET分别保留F−8 key/目标残留，已提交JA都证明true，false R10修复未投影。
- validate_source_forks.py集中通过：2464原指令、270边、353活跃区间、16 flags、2既定元数据修正，768切换契约、512收窄等价、585088初始字节、27648后继步骤、27392值读、55808存储、11520 JA、7920公式边界、10收窄fixture与29拒绝fixture。数学样例不是实机内存数据。
- 已发布[技术报告](core-source-forks.md)与5条API参考。36份174条、0断链，[页面9/9](../../artifacts/reference-verification/2026-10-23T05-10-44-649Z/report.json)；源切换/谓词/R10规则3条的1440/390px截图全部已查看，页面无横向溢出和控件重叠，见[专项记录](../../artifacts/reference-verification/2026-10-23T05-10-44-649Z/source-fork-views.json)。
- 855源指纹（445原始/410派生）重核一致，402完整目标容器6164块与另142 metadata-only目录头范围不变；TN4.2软件ZIP未覆盖。Phase25模型/引擎/探针/validator与core-source-forks产物冻结，后续另建模块。
- 下一：R10的RVA0x19835c6f/源0x12b75345为新frame形状；U!=0的0x197dd002准备源0x198e58e5e+delta，U==0的0x1988e09b准备源0x198e7c4de+delta，两个新切换契约尚未验收。完整Reader/方法注册、玩法执行和准确窗口仍缺；真实游戏继续暂缓，链剑独立线程未触碰。
