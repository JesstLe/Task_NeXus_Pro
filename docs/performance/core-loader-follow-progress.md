# 第三十阶段实现记录

2026-10-23。上一阶段已完成入口身份与7个标准加载条件状态，属于实际进展。Phase28/29及旧证据冻结，本阶段用新模块推进，游戏目录只读。

- 已审查三个实际后继：R10游标压栈0x19871923、reverse DWORD传送0x198c39b3、RDI NOR32 0x198952bf。原宽度、游标变化、key位宽和数据/保存/分发寄存器活跃区间分别守卫。
- 新增 loader_follow_model/engine/probe、validate_loader_follow 和 build_loader_follow_reference。新engine从冻结Phase28复制为独立模块，新增NOR32、4B transport与已知source-reset逐次准备；旧helpers及Phase28/29产物不改。新helper清单完整纳入继承的Phase28规则。
- 七状态共100后继实例：process attach一条85步；其他三通知在U!=0下各3步、U==0下各2步。原DWORD运输读写4B/保存游标+4，将V−1写F+0；后两次复制的是ADD32(~V,1) flags，不能误认成后来V==1的NAND flags。NOR32两份~X恢复通知X，通知0的ZF=1、2/3的ZF=0；尚无后续控制流消费者。
- process attach step54复用48原指令reset，实际pointer=0x192b69484+delta，从RVA0x12b69484读新DWORD；DIR64原字段和key抵消独立核验。随后19项传送带真实来源，最终到0x197aee35新间接DWORD候选；其他两路到0x1979f6c2/0x198c561d。三处均因新形状自然停止，非256步预算耗尽。
- 仅沿7个条件状态继续，保留标准加载/正常完成假设、RDX高位、lpvReserved、U/V与读取前S字节别名。NOR32消费的仍是原通知X关系，不预命名玩法意义。
- 集中核验已通过：2442原指令含旧重叠/下一候选、308边、356活跃范围、26 flags、18既有修复profile和48 reset原指令；112环境中71680初始字节、1600步骤、1616值读、3312存储、800 JA、48 V−1传送/48通知NOR32/16 source-reset。3132公式边界及19拒绝fixture通过。当前续流没有false复制实例；没有新增外部读取变量。
- [技术报告](core-loader-follow.md)和5条参考已生成；当前参考库41份数据、201条、0未解析关联。[离线页面集中验收9/9](../../artifacts/reference-verification/2026-10-23T06-51-41-028Z/report.json)通过，全部201条深链接/代码原文、搜索/筛选、关联/本地资料、复制、窄屏、安全文本及无外部请求均已核验。另逐张查看DWORD传送、通知NOR32、源重设三个条目的1440/390px共6张截图，无页面横向溢出或控件重叠，见[专项记录](../../artifacts/reference-verification/2026-10-23T06-51-41-028Z/loader-follow-views.json)。
- 独立只读复核另核对227条选中指令与原DLL字节，覆盖两个R10 cursor、reverse DWORD传送、RDI NOR32及source-reset；未发现实质正确性问题。7状态继承及3条U!=0路径的V读前别名快照保留，没有新增未知读取。此复核不等于真实加载执行证明。
- 855项既有源指纹（445原游戏文件、410派生节点）一致；402份显式bundle/6164块完整解码范围不变，另142份头/目录定位独立记账。TN4.2便携ZIP重新核对SHA256仍为`99f8111e2626ff3345c0283af3f6f8f757fd80b1510f089e9673c71c2f331451`。
- Phase30模型/引擎/探针/validator及core-loader-follow产物冻结，后续另建模块。下一边界分别为process-attach的`r10_forward:0x197aee35`（source `0x12b6952a`、key `0xed58270b`、saved S−1616、F−2112），U!=0的`reverse:0x1979f6c2`（source `0x18e58d7c`、key `0x198fbc7de`、saved S+64、F−448），U==0的`rdi_reverse:0x198c561d`（source `0x18e7c311`、key `0x198e9f560`、saved S+76、F−448）。三者仅有下一候选原字节/图，未提交其效果。完整映像/metadata还原、方法注册及玩法执行窗口仍缺。
