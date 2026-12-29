# 第二十六阶段实现记录

2026-10-23。Phase25模型/引擎/探针/validator与产物冻结，36份174条、页面9/9。完整48条件及父S/F继续保留。

- 已完成layout_chain_model.py、layout_chain_engine.py、layout_chain_probe.py：原49/48指令的两个新倒向源切换、R10 frame/ADD、reverse DWORD常量和RDI固定锚点decoder。旧阶段文件未改；支持两种源方向、4B存储、两个低32位key更新，新增ADD操作数/位宽来源定义。
- 48条件全保留：R10各6步、U!=0 reverse各29步、U==0 RDI各73步，共1728后继实例，另32切换。未知U与原几何保留，没有新外部读取；自然停于新DWORD/间接DWORD形状，未耗256步预算。
- R10原false36指令保存RDI目标、flags，复制256B并在新F执行RET；旧F−8 key、新F−8暂存及post-copy RET分别记录。48条件续流尚未触发该false分支，另16个synthetic_only用例刻意单步，8种人造下移96B、8种80B，完全分开记账。
- validate_layout_chain.py集中通过：3255原指令、397边、483活跃区间、26 flags、23既定元数据修正；512切换、27648条件步骤，另256合成步骤/复制/RET；595328初态字节、27136值读、57088存储、8704 JA、256 DWORD/锚点、1024 ADD定义、7950公式边界和60拒绝fixture。合成值不是游戏内存。
- 已生成[技术报告](core-layout-chain.md)与6条参考。37份180条、0断链，[页面9/9](../../artifacts/reference-verification/2026-10-23T05-29-21-689Z/report.json)；切换/DWORD锚点/合成修复3条的1440/390px截图已查看，页面无横向溢出及控件重叠，见[专项记录](../../artifacts/reference-verification/2026-10-23T05-29-21-689Z/layout-chain-views.json)。
- 855源指纹（445原始/410派生）重核一致；402显式容器6164块及另142 metadata-only头目录范围不变。软件ZIP未覆盖。Phase26模型/引擎/探针/validator及core-layout-chain、core-layout-chain-fixtures产物冻结。
- 下一：R10 0x198c1eb1/源0x12b75362为新DWORD常量；reverse 0x198b49c0/源0x18e58dba为间接DWORD读，地址需证明；RDI 0x1988b768/源0x18e7c362为另一DWORD常量。完整Reader/方法注册、玩法执行和准确窗口仍缺；真实游戏暂缓，链剑独立线程未触碰。
