# 第二十二阶段实现记录

2026-10-23。本模块集中核验完成，详见[第二十二阶段报告](core-layouts.md)。前阶段工具与输出冻结；REA工具模块单独记录。

- 从32个post_memory/next_contract继续，分别保留R11倒读/R8保存/RBX分发与R8正读/R11保存/RBP分发；不把寄存器显示名简单替换后沿用旧公式。
- 新增layout_transport_model.py：明确单链或具名JA候选路径，关键数据/地址/key、部分寄存器族写入、栈作用、保存flags和内存宽度守卫。两套明确byte偏移与DWORD分发公式分开，只进行固定规则/整数计算，不解释任意原生指令。
- 新增layout_transport_probe.py，32情况独立保存原读写、key、来源、分发残留和停止点，原安装目录只读。
- 已继续两套传送、常量qword、frame qword、ADD64及倒向游标压栈。倒向16情况各63步、正向16情况各28步，共1456个条件实例、9类实际规则。47个到达layout/root组合，含下一候选2692原指令地址；不当作1456个函数。
- 新增layout_terminal_model.py：倒向63步后原47指令切换至RDI倒源/R11 key/R8保存游标/R9分发，DIR64字段0x198dbbf3由独立PE表确认为type10/raw0；下一RVA0x197b9389、源0x18e7fa72、key0x1670a2d0f、游标S-80，各16种F几何和post_memory保留。
- 正向28步后原MOV实际读取0x18f7038d0+delta，对应RVA0xf7038d0属于raw size=0的.vmp0。保存指针来源和读取前状态，不补零、不读取进程、不提交此load。
- Capstone5.0.7把CWD/CDQ/CQO的累加器保守列为defs；仅三个确切编码的写集合按Intel定义修正，原bytes和Capstone输出保留。98/4898/6698/9f的真实活跃写入仍守卫，不改变冻结旧模块。
- 用户提供REA后新增独立工具交叉检查模块，见[REA接入报告](rea-assessment.md)。npm6.7.0没有IL2CPP命令；固定main源码组件完成5标准版本/5错误输入检查，两份游戏metadata均拒绝于magic。REA检查没有新增玩法方法或准确窗口，本模块的独立核验另行完成。
- 新增validate_layout_transports.py：2692原指令、351边、427活跃区间、23flags、9处写集合调整；23296步骤、23040读取、47872存储、8960 JA、256新布局、31050边界公式、49拒绝fixture与6字面编码集中通过。build_layout_reference.py生成报告及5条参考。
- 离线参考库33份159条、0断链、交互9/9通过，见[页面验收](../../artifacts/reference-verification/2026-10-23T03-58-44-380Z/report.json)。新布局/虚拟读取1440与390px截图已查看，无横向溢出或控件重叠。模块工具与所用原证据从此冻结，后续另建续流模块。
- 待继续：RDI/R11/R9新契约后的规则与虚拟区未知读取路径；完整引导、Reader/方法注册及玩法执行/准确窗口仍缺。真实游戏继续暂缓，TN4.2软件ZIP不变。
