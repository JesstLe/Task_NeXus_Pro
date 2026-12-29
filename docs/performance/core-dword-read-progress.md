# 第二十七阶段实现记录

2026-10-23。Phase26模型与产物冻结，37份180条、页面9/9。48条件和未知U来源继续保留。

- 已完成dword_read_model.py、dword_read_engine.py、dword_read_probe.py：两个新DWORD常量、严格S DWORD间接写入/读取、任意地址条件DWORD加载及两种32位NAND。两个低32位key更新、4B值/8B指针/8B flags及12B消耗分别保留，logical_flags32明确bits=32。
- 48条件全保留：R10各24步、reverse非零各5步、RDI零各10步，共624实例。两种新常量均解码0；R10证明向S+88写4B零，未知外部写入不投影。没有实机U/V或读取成功结论。
- 非零路原MOV RVA0x198b49c5的地址为U+0x118，每case保留一个32位条件V与读取前S字节字典，合计16条件实例。已知S别名字节逐byte约束V，其它字节保守未知；没有假设未知地址属于映像/栈外或与S独立。V复制到两个DWORD槽后NAND(V,V)=~V32，ZF等价V==UINT32_MAX；另一RDI NAND消费原X而非V。
- validate_dword_read.py集中通过：1894原指令、293边、277活跃区间、22 flags、7既定元数据修正、17原修复profile实例、2原SIB；9984步骤、585088初态字节、10496值读、20736存储、7424 JA、512 DWORD常量、256严格S写、256 V定义、768 S读、512 NAND/ZF、256 V消费者、480公式边界和64拒绝fixture。0/1/2/3/4个别名字节均覆盖；另51别名fixture、3隔离检查，所有样例非实机数据。
- 已生成[技术报告](core-dword-read.md)与6条API参考。38份186条、0断链，[页面9/9](../../artifacts/reference-verification/2026-10-23T05-52-00-960Z/report.json)，条件读取/消费者/零写入3条的1440/390px截图已查看，无页面横向溢出或控件重叠，见[专项记录](../../artifacts/reference-verification/2026-10-23T05-52-00-960Z/dword-read-views.json)。
- 855源指纹（445原始/410派生）重核一致；402显式容器6164块及另142 metadata-only头目录范围不变。软件ZIP未覆盖。Phase27模型/引擎/探针/validator及core-dword-read产物冻结，后续另建模块并保留conditional_dword_read/logical_flags32定义，不能丢掉别名约束。
- 下一：R10 0x1979fea6/源0x12b753dc是新源重设前缀；reverse 0x198350c8/源0x18e58da5、RDI 0x19845e36/源0x18e7c32b是不同ADD32候选，尚未投影。完整Reader/方法注册、玩法执行和准确窗口仍缺；真实游戏暂缓，链剑独立线程未触碰。
