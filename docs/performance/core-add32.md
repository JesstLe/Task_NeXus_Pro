# ADD32、条件读取值与等于1的状态位

第二十八阶段，2026-10-23。原GameAssembly.dll SHA256 `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0`；安装目录只读。沿Phase27冻结48状态继续，完整保留U/V、读取前S字节别名、logical_flags32及旧ADD定义。没有实际采集U/V、加载DLL或运行游戏。

## 本阶段结果

R10各24步、U!=0 reverse各6步、U==0 RDI各4步，共544后继条件实例，另16次源重设。27个后继layout/root组合；1521不同原指令地址包括旧重叠和下一候选，不能称为1521个新增游戏函数。没有新增外部读取。

最具体的新关系是：U+0x118处条件读取的V，经~V+1和下一NAND32得到V−1，该OR保存的ZF等价V==1。这里只确认数据/状态位关系；尚未证明之后哪个高层分支消费它，更未确认业务字段名、读取成功或任何攻击/振刀窗口。

## 开发API与原汇编

所有以下名字属于本项目研究工具，不是恢复的原C#方法。完整原bytes/RVA/file offset、关联在[离线API](reference/index.html#entry=add32-scope)。实现：[add32_model.py](../../tools/game-research/add32_model.py)、[add32_engine.py](../../tools/game-research/add32_engine.py)、[add32_probe.py](../../tools/game-research/add32_probe.py)。

| 项目函数 | 输入 / 返回 | 行为与边界 |
| --- | --- | --- |
| recognize_switch(graph) | 原图→48指令profile或拒绝 | 新R10前缀，包含低8位scratch被MOV R10,R8完整覆盖的事实 |
| switch_dispatch(preferred64,word32) | → normalized key、offset/sign32、后继/key | 复用既定R10源切换公式，新前缀/原DWORD/DIR64字段独立核验 |
| recognize_add32(graph,mode) | reverse/rdi_reverse原图→proof或拒绝 | 真实DWORD输入、ADD/4B结果/8B flags、PUSHFQ时刻、JA与寄存器区间 |
| reverse_add32_dispatch / rdi_add32_dispatch | key64,word32,targetRVA→key64、offset、后继 | 两套原DWORD变换分别实现，低32位key更新/高32位保持 |
| ADD32具名效应 | saved字节字典/操作数→新字典/定义 | saved−4，结果DWORD写saved+8，flags qword写saved；addition_flags32携带operand/result term与bits=32 |
| zero_flag_predicate | flags定义/提取term→关联或None | 支持已证32/64位加法/逻辑结果的ZF；不把完整flags改成0/1 |

## V路径的等值信息

令V为Phase27那次DWORD读取在正常完成时的32位值，仍受读取前已知S字节别名约束：

```text
A = (~V + 1) mod 2^32 = (-V) mod 2^32
B = NAND32(A,A) = ~A mod 2^32 = (V - 1) mod 2^32
ZF_ADD = 1 iff V == 0
CF_ADD = 1 iff V == 0
OF_ADD = 1 iff V == 0x80000000
ZF_NAND = 1 iff V == 1
```

reverse step0原输入为父NAND结果~V32和原DWORD常量1；结果−V32写S+76..79，ADD flags写S+68..75。step1搬走flags；step2压S+76指针；step3从该S地址读4B−V，再写第二份；step4原NAND32两输入都为−V，结果V−1写S+76，另一次OR flags写S+68；step5搬走这次flags。

32份ADD实际输入结构与16份后继双输入结构逐一核对。不是仅因为几个数值样例相同就认定同源。两次flags不同；Phase27第一次~V的ZF等价V==UINT32_MAX，当前ADD的ZF等价V==0，当前后继NAND的ZF等价V==1，不能混为一谈。

## 32位flags和原X路径

ADD32的CF按a+b是否超过2^32−1，OF按有符号同号相加变号，SF取结果bit31，ZF按32位结果为0，PF按低8位偶校验，AF按低4位进位。完整flags系统/控制位仍未赋实机值。

U==0的RDI路径输入为原RDX低32位X的~X32和常量0，结果~X不变，CF/OF/AF=0，ZF等价X==UINT32_MAX。这里仍在父B=X!=1条件内，X和U/V来源没有被替换。原CWDE写RAX属于scratch并被word load覆盖，没有错误套用只修正CWD/CDQ/CQO的元数据规则。原ADC等flags破坏发生于PUSHFQ之后，不改变已保存到栈内的flags。

## R10新源重设

新入口RVA0x1979fea6共48指令，签名`461c9ad86b00f1e847ab7fcc6d174feb931f4e04f4ada780a7aa5d6f95850694`。从保存区读首选VA0x198e7112e+delta，先有R10B scratch，后MOV R10,R8全覆盖；原零DIR64字段0x198af591装载后为delta并抵消，原DWORD来自RVA0x18e7112e。分发到0x19891874/key0x1671933fa，R10源变为0x18e71132，R9保存游标加8，F保留各自几何。

## 精确终态与下一环节

R10下一0x19871923/源0x18e711b0为新游标压栈；reverse下一0x198c39b3/源0x18e58d8b为DWORD运输；RDI下一0x198952bf/源0x18e7c31a为新NOR32。三者未投影，不能套用qword运输或其它decoder。V==1信息如何被后续消费仍待定位。

| case | 已提交步数 | 下一RVA | 保存游标相对S / B | F相对S / B |
| --- | --- | --- | --- | --- |
| b0-a00 | 24 | 0x19871923 | -1600 | -2112 |
| b1-a00-uz0 | 6 | 0x198c39b3 | 76 | -448 |
| b1-a00-uz1 | 4 | 0x198952bf | 72 | -448 |
| b0-a01 | 24 | 0x19871923 | -1600 | -2145 |
| b1-a01-uz0 | 6 | 0x198c39b3 | 76 | -465 |
| b1-a01-uz1 | 4 | 0x198952bf | 72 | -465 |
| b0-a02 | 24 | 0x19871923 | -1600 | -2146 |
| b1-a02-uz0 | 6 | 0x198c39b3 | 76 | -466 |
| b1-a02-uz1 | 4 | 0x198952bf | 72 | -466 |
| b0-a03 | 24 | 0x19871923 | -1600 | -2147 |
| b1-a03-uz0 | 6 | 0x198c39b3 | 76 | -467 |
| b1-a03-uz1 | 4 | 0x198952bf | 72 | -467 |
| b0-a04 | 24 | 0x19871923 | -1600 | -2148 |
| b1-a04-uz0 | 6 | 0x198c39b3 | 76 | -468 |
| b1-a04-uz1 | 4 | 0x198952bf | 72 | -468 |
| b0-a05 | 24 | 0x19871923 | -1600 | -2149 |
| b1-a05-uz0 | 6 | 0x198c39b3 | 76 | -469 |
| b1-a05-uz1 | 4 | 0x198952bf | 72 | -469 |
| b0-a06 | 24 | 0x19871923 | -1600 | -2150 |
| b1-a06-uz0 | 6 | 0x198c39b3 | 76 | -470 |
| b1-a06-uz1 | 4 | 0x198952bf | 72 | -470 |
| b0-a07 | 24 | 0x19871923 | -1600 | -2151 |
| b1-a07-uz0 | 6 | 0x198c39b3 | 76 | -471 |
| b1-a07-uz1 | 4 | 0x198952bf | 72 | -471 |
| b0-a08 | 24 | 0x19871923 | -1600 | -2120 |
| b1-a08-uz0 | 6 | 0x198c39b3 | 76 | -456 |
| b1-a08-uz1 | 4 | 0x198952bf | 72 | -456 |
| b0-a09 | 24 | 0x19871923 | -1600 | -2153 |
| b1-a09-uz0 | 6 | 0x198c39b3 | 76 | -473 |
| b1-a09-uz1 | 4 | 0x198952bf | 72 | -473 |
| b0-a10 | 24 | 0x19871923 | -1600 | -2154 |
| b1-a10-uz0 | 6 | 0x198c39b3 | 76 | -474 |
| b1-a10-uz1 | 4 | 0x198952bf | 72 | -474 |
| b0-a11 | 24 | 0x19871923 | -1600 | -2155 |
| b1-a11-uz0 | 6 | 0x198c39b3 | 76 | -475 |
| b1-a11-uz1 | 4 | 0x198952bf | 72 | -475 |
| b0-a12 | 24 | 0x19871923 | -1600 | -2156 |
| b1-a12-uz0 | 6 | 0x198c39b3 | 76 | -476 |
| b1-a12-uz1 | 4 | 0x198952bf | 72 | -476 |
| b0-a13 | 24 | 0x19871923 | -1600 | -2157 |
| b1-a13-uz0 | 6 | 0x198c39b3 | 76 | -477 |
| b1-a13-uz1 | 4 | 0x198952bf | 72 | -477 |
| b0-a14 | 24 | 0x19871923 | -1600 | -2158 |
| b1-a14-uz0 | 6 | 0x198c39b3 | 76 | -478 |
| b1-a14-uz1 | 4 | 0x198952bf | 72 | -478 |
| b0-a15 | 24 | 0x19871923 | -1600 | -2159 |
| b1-a15-uz0 | 6 | 0x198c39b3 | 76 | -479 |
| b1-a15-uz1 | 4 | 0x198952bf | 72 | -479 |

## 集中核验与复现

1521原指令、169相对边、220活跃区间、11段flags、1处既定sign-extension元数据修正、4个旧修复profile实例及1份SIB检查通过。48×16数学环境：8704步骤、585088初态字节、9472值读、18432存储、1792 JA；256源重设、256继承别名、256 V的CF/ZF/OF、256 V==1/ZF、256原X+0、512 S内DWORD读取。32输入结构/16双输入结构、9算术边界、85新分发公式边界及51拒绝fixture通过。

```powershell
python -X utf8 tools/game-research/add32_probe.py
python -X utf8 tools/game-research/validate_add32.py
python -X utf8 tools/game-research/build_add32_reference.py
```

每case默认256步、允许1..2048，实际自然停于新形状而非耗预算。输出/工具SHA在[validation](../../artifacts/game-research/core-add32/validation.json)，case列表在[summary](../../artifacts/game-research/core-add32/summary.json)。模型继承正常完成/原编码字节不变/flat64等条件，V仍保持原字节别名约束；数学样例不是游戏数据。完整Reader/方法注册、玩法函数/准确窗口和服务器实现仍缺，真实游戏和性能收益验收继续暂缓，软件ZIP未覆盖。
