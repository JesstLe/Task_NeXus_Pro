# 第二十九阶段实现记录

2026-10-23。Phase28 的工具与产物冻结。本阶段先审计入口身份，纠正研究方向，再建立附加调用条件下的状态；不重复生成旧 48 条通用投影。

- 原 PE 为 AMD64 DLL，入口 RVA 0x12409e61。已将入口 push/call、参数保存前的无覆盖区间、17 次 push 与 S 的关系固定为可复核证据。
- 仅在标准 Windows DLL 加载及 x64 ABI 条件下，X 可绑定为 fdwReason；RCX 保存值为模块加载基址，R8 保存值为入口 lpvReserved，S mod16=0。不能把 RDX 高 32 位或 lpvReserved 强行置零，也不能断言实际启动器必然采用这条调用路径。
- 已复读主 DLL 的导出与 TLS 原位，准备 7 个条件加载上下文：process attach 一项，其他三个通知各分 U==0/U!=0。保留读取前栈字节别名和全部旧定义，只细化状态；全部标记 continuation_projected=false，新增后继步数为0。
- 新增 entry_role_model/probe、validate_entry_role 和 build_entry_role_reference。61原指令、35次参数活跃检查、17 push、152B关系、503导出槽/502非零/1零槽与原TLS检查通过；7×16环境共71680字节、1808定义、8128嵌套表达式等价通过。V在两模型共96次读检查中66无栈别名/30四字节命中；8拒绝fixture通过。
- 导出名称表有一项3100B非ASCII原文，目标EAT为0；先前1024B假设被原文件否定，改为在明确上限内定位NUL并记录长度/指纹，不解成函数名。其余502项逐名/ordinal/目标验证。此前1777是六PE合计，不是主DLL导出数量。
- [技术报告](core-entry-role.md)与5条参考已生成，40份196条、0断链，[页面9/9](../../artifacts/reference-verification/2026-10-23T06-33-56-523Z/report.json)；参数绑定、S对齐、7状态三个条目各1440/390px截图已人工查看，无页面横向溢出或控件重叠，见[专项记录](../../artifacts/reference-verification/2026-10-23T06-33-56-523Z/entry-role-views.json)。
- 855源指纹（445原始/410派生）重核一致；402显式容器6164块与另142 metadata-only目录范围不变。软件ZIP SHA256重核为99f8111e2626ff3345c0283af3f6f8f757fd80b1510f089e9673c71c2f331451。
- 本阶段模型/探针/validator及core-entry-role产物冻结。下一模块从7个准备状态出发审查R10游标压栈、reverse DWORD传送、RDI NOR32，目标为映像/metadata还原、Reader与方法注册。旧48广义情况仍可单独引用，但不称为标准加载器全部实际路径。实际启动器调用链、U/V读取、原方法注册、攻击/闪避/振刀消费者、精确窗口与真实游戏验收仍缺；链剑线程未触碰。
