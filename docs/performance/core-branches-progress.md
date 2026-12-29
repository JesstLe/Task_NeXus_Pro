# 第二十一阶段实现记录

2026-10-23。第二十一阶段31份151条/9项页面通过；第二十阶段旧工具与输出冻结。

- 本轮从32个case.frontier.alternatives继续，保留X==1/X!=1及16个F几何，原安装目录只读，不运行游戏或DLL。
- 新增branch_constraints.py：只约束已知CF/OF和条件ZF；其余flags保留独立未知位。X==1时只固定RDX低32位1，高32位未知；X!=1仅保留不等条件，不猜数值。运行时ImageBase与DIR64 delta采用既有来源关系。
- 新增branch_stream_probe.py复用冻结的具名原位规则和统一字节模型，记录分支、帧移动、原输入/输出与停止原因。只接受明确preferred+delta形式的源流重设，不解释任意指令。
- 全部32情况各推进44步，每条21传送/21frame push/1常量/1ADD，共1408条件实例，不是1408函数。step19首选常量分别0x198e50f1a、0x198e61591，step21加delta，最终压至S-80；各F没有在本批44步中再次搬移。
- 新增layout_switch_model.py，固定49/54原指令全序列，恢复两段真实寄存器契约变化。两DIR64字段0x197d6024/0x19871722均raw0/type10；不将它们当运行时0。
- X==1：原0x198b9184取源指针，R11先减4读0x18e50f16/5d0350d6，R8=S-72；RBX分发到0x198006ad，key0x198e7a960，当前源游标R11=ImageBase+0x18e50f16。
- X!=1：原0x198cfb21取源指针，R8先读0x18e61591/88e3d597后加4，R11=S-72；RBP分发到0x197d2c02，key0x167100152，当前源游标R8=ImageBase+0x18e61595。
- validate_branch_streams.py集中通过1646原指令（含下一候选）、238边、245活跃范围、15flags、103固定profile指令；32×16环境的37248初态cell、22528步/值读、45568store、512布局转换，2048位收窄、50布局公式边界和16拒绝fixture通过。
- build_branch_reference.py生成core-branches.md及5参考。31份151条、0断链、离线交互9/9通过：artifacts/reference-verification/2026-10-23T03-06-37-540Z/report.json；额外查看新布局1440/390px截图，无页面溢出或控件重叠。855源指纹一致，软件ZIP SHA仍99f8111e2626ff3345c0283af3f6f8f757fd80b1510f089e9673c71c2f331451。
- 下一步从各case.frontier.post_memory和next_contract继续，保留32情况与原S坐标。倒向根50条、正向根62条原指令已保存，不能套旧R10倒向/RSI分发公式；需要分别审查新R8/R11保存游标、源方向和RBX/RBP分发。完整引导/Reader/方法注册及玩法执行/窗口仍是目标缺口。
