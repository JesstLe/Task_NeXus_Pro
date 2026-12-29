# DWORD读写、条件地址与32位NAND消费者

第二十七阶段，2026-10-23。原GameAssembly.dll SHA256 `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0`；安装目录只读，Phase26证据逐哈希核对。没有加载DLL、启动游戏或采集U/V。

## 结果和明确范围

48父条件及几何全保留：R10各24步、U!=0的reverse各5步、U==0的RDI各10步，共624条件步骤实例。32个到达layout/root组合，1894个不同原指令地址含旧重叠与下一候选，不能作为新增函数数量。

非零路径各定义一个32位条件读取变量V，合计16个条件实例，均actual_data_read=false。V只在原读取正常完成时定义，未验证正常完成或真实地址/内容。U仍为原未知qword，X仍为最初RDX快照低32位，三者来源分开。完整Reader/方法注册、玩法执行函数、准确窗口和服务器实现仍缺；真实游戏暂缓，软件ZIP未覆盖。

## 开发API和原代码

以下为本项目函数/recipe名，不是恢复的游戏C#方法。原汇编保留RVA、file offset、bytes、活跃区间/flags和边；完整关联在[离线API参考](reference/index.html#entry=dword-read-scope)。实现：[dword_read_model.py](../../tools/game-research/dword_read_model.py)、[dword_read_engine.py](../../tools/game-research/dword_read_engine.py)、[dword_read_probe.py](../../tools/game-research/dword_read_probe.py)。

| 项目函数 / recipe | 参数与返回 | 行为与限制 |
| --- | --- | --- |
| recognize_r10_dword / r10_dword_dispatch | 原图或key64/operand32/word32/targetRVA → proof或value32/key/后继 | 新R10常量解码0；两个低32位key XOR，保存游标−4 |
| recognize_rdi_dword / rdi_dword_dispatch | 同上 | 新RDI常量解码0；偏移链NEG/DEC/NEG/DEC保留并独立化简 |
| recognize_r10_write32 / write32_dispatch | 原图或key64/word32/targetRVA → proof或key/后继 | 从保存区读8B指针+4B值，游标+12，向已证S地址写4B；未知外部写入不投影 |
| recognize_reverse_read32 / read32_dispatch | 原图或key64/word32/targetRVA → proof或key/后继 | 任意地址条件读4B，保存游标+4并写DWORD；地址/成功未证 |
| conditional_dword_snapshot(label,pointer,site,memory) | → 32位value及conditional_dword_read定义 | 保存读取前S字典；已知别名字节固定对应结果字节，其它字节保守未知 |
| recognize_reverse_saved32 / reverse_saved32_dispatch | 原图或key/word/target → proof或后继 | SS:[R10]读4B，严格S地址与现有字节，保存游标+4 |
| recognize_rdi_saved32 / rdi_saved32_dispatch | 同上 | 8b442500按原SIB解释为RBP+0，无index；读写值4B |
| recognize_nand32(graph,mode) / reverse_nand32_dispatch / rdi_nand32_dispatch | 原图或key/word/target → proof或后继 | DWORD/DWORD NOT/OR；游标−4、结果4B/flags8B，保留32位SF/ZF |

## R10把DWORD零写向S+88

R10 step0解码DWORD0，保存游标由S−1608减4到S−1612。step1原frame槽8取到S+88指针，压8B至S−1620。step2读8B该指针和其后4B零值，保存游标加12回S−1608，然后向[S+88]写4B零。对16种几何均核对，256次数学写入检查通过。未覆盖的相邻字节保留，不能把这次写入放大为8B或把S+88命名为游戏字段。

## U+0x118条件读取与别名约束

reverse原MOV RVA0x198b49c5从[RSi]读DWORD。此前完整数据链给出的地址term是U+0x118（byte偏移），U!=0；类型、地址域和可读性未知。不能据此命名对象字段或假装取得值。

V为正常完成条件下的uint32抽象结果，term保留低32位mask。定义携带**目的写入前**完整S字节字典：对于每个地址U+0x118+j，若它与已有S字节相同，该V字节必须等于读取前字节；未建模字节保守未知。这里没有假定U指向映像、栈之外或与已知字节独立。其它内存域仍无数值结论，读取失败路径未验收。

独立合成环境覆盖0/1/2/3/4个已知别名字节：本批256条件读取数学检查中，169无已知S别名、84全4B已知、1/2/3B各1个；另51个稀疏字节fixture覆盖所有数量，3个深复制/标识隔离检查通过。样例U/V和别名地址不是游戏内存采样，也不证明地址正常可读。

## V的真实后继消费者

非零case的步骤为：

1. 条件DWORD V写S+72..75，保存游标S+68→S+72。
2. 压入S+72地址到S+64。
3. 从SS:[S+72]读4B V，保存游标+4为S+68，写S+68..71。
4. 从S+68和S+72分别读DWORD，两输入相同；NOT/OR得到NAND32(V,V)=~V mod2^32。新保存游标S+64；结果4B写S+72..75，flags8B写S+64..71。
5. 把flags搬到原frame槽，保存游标回S+72。

OR的CF/OF=0、AF未定义，SF来自结果bit31，ZF=1等价V==0xFFFFFFFF。256次V消费者及其精确符号形状、两路合计512次同输入NAND/ZF检查通过。另一RDI路径的NAND输入来自原RDX低32位X，结果~X32；它不是V或U。完整flags未补零，新的logical_flags32定义保留bits=32和result term。

## 已证S读取与下一边界

RDI两次DWORD读取只在S相对地址/4B已存在时投影；原8b442500的SIB index4且无REX.X，解释为RBP+0，32位值/默认64位地址。reverse显式SS前缀单独保留，以flat64正常完成为条件，没有读取实机段配置。768次严格S读取通过。

下一R10入口0x1979fea6（源0x12b753dc）出现新源重设前缀；reverse的0x198350c8（源0x18e58da5）、RDI的0x19845e36（源0x18e7c32b）是不同ADD32候选。尚未投影，不套用ADD64或旧切换前缀。全部条件自然停于这些新形状，未耗256步预算。

| case | 已提交步数 | 条件读取变量数（非实际读取） | 下一RVA | 保存游标相对S / B | F相对S / B |
| --- | --- | --- | --- | --- | --- |
| b0-a00 | 24 | 0 | 0x1979fea6 | -1760 | -2112 |
| b1-a00-uz0 | 5 | 1 | 0x198350c8 | 72 | -448 |
| b1-a00-uz1 | 10 | 0 | 0x19845e36 | 72 | -448 |
| b0-a01 | 24 | 0 | 0x1979fea6 | -1760 | -2145 |
| b1-a01-uz0 | 5 | 1 | 0x198350c8 | 72 | -465 |
| b1-a01-uz1 | 10 | 0 | 0x19845e36 | 72 | -465 |
| b0-a02 | 24 | 0 | 0x1979fea6 | -1760 | -2146 |
| b1-a02-uz0 | 5 | 1 | 0x198350c8 | 72 | -466 |
| b1-a02-uz1 | 10 | 0 | 0x19845e36 | 72 | -466 |
| b0-a03 | 24 | 0 | 0x1979fea6 | -1760 | -2147 |
| b1-a03-uz0 | 5 | 1 | 0x198350c8 | 72 | -467 |
| b1-a03-uz1 | 10 | 0 | 0x19845e36 | 72 | -467 |
| b0-a04 | 24 | 0 | 0x1979fea6 | -1760 | -2148 |
| b1-a04-uz0 | 5 | 1 | 0x198350c8 | 72 | -468 |
| b1-a04-uz1 | 10 | 0 | 0x19845e36 | 72 | -468 |
| b0-a05 | 24 | 0 | 0x1979fea6 | -1760 | -2149 |
| b1-a05-uz0 | 5 | 1 | 0x198350c8 | 72 | -469 |
| b1-a05-uz1 | 10 | 0 | 0x19845e36 | 72 | -469 |
| b0-a06 | 24 | 0 | 0x1979fea6 | -1760 | -2150 |
| b1-a06-uz0 | 5 | 1 | 0x198350c8 | 72 | -470 |
| b1-a06-uz1 | 10 | 0 | 0x19845e36 | 72 | -470 |
| b0-a07 | 24 | 0 | 0x1979fea6 | -1760 | -2151 |
| b1-a07-uz0 | 5 | 1 | 0x198350c8 | 72 | -471 |
| b1-a07-uz1 | 10 | 0 | 0x19845e36 | 72 | -471 |
| b0-a08 | 24 | 0 | 0x1979fea6 | -1760 | -2120 |
| b1-a08-uz0 | 5 | 1 | 0x198350c8 | 72 | -456 |
| b1-a08-uz1 | 10 | 0 | 0x19845e36 | 72 | -456 |
| b0-a09 | 24 | 0 | 0x1979fea6 | -1760 | -2153 |
| b1-a09-uz0 | 5 | 1 | 0x198350c8 | 72 | -473 |
| b1-a09-uz1 | 10 | 0 | 0x19845e36 | 72 | -473 |
| b0-a10 | 24 | 0 | 0x1979fea6 | -1760 | -2154 |
| b1-a10-uz0 | 5 | 1 | 0x198350c8 | 72 | -474 |
| b1-a10-uz1 | 10 | 0 | 0x19845e36 | 72 | -474 |
| b0-a11 | 24 | 0 | 0x1979fea6 | -1760 | -2155 |
| b1-a11-uz0 | 5 | 1 | 0x198350c8 | 72 | -475 |
| b1-a11-uz1 | 10 | 0 | 0x19845e36 | 72 | -475 |
| b0-a12 | 24 | 0 | 0x1979fea6 | -1760 | -2156 |
| b1-a12-uz0 | 5 | 1 | 0x198350c8 | 72 | -476 |
| b1-a12-uz1 | 10 | 0 | 0x19845e36 | 72 | -476 |
| b0-a13 | 24 | 0 | 0x1979fea6 | -1760 | -2157 |
| b1-a13-uz0 | 5 | 1 | 0x198350c8 | 72 | -477 |
| b1-a13-uz1 | 10 | 0 | 0x19845e36 | 72 | -477 |
| b0-a14 | 24 | 0 | 0x1979fea6 | -1760 | -2158 |
| b1-a14-uz0 | 5 | 1 | 0x198350c8 | 72 | -478 |
| b1-a14-uz1 | 10 | 0 | 0x19845e36 | 72 | -478 |
| b0-a15 | 24 | 0 | 0x1979fea6 | -1760 | -2159 |
| b1-a15-uz0 | 5 | 1 | 0x198350c8 | 72 | -479 |
| b1-a15-uz1 | 10 | 0 | 0x19845e36 | 72 | -479 |

## 集中核验与复现

1894原指令、293相对边、277活跃区间、22 flags、7处既定sign-extension元数据修正、17个旧literal修复profile实例及2份原SIB检查通过。48×16数学环境检查9984步骤、585088初态字节、10496值读、20736存储、7424 JA；512 DWORD常量、256 S+88写入、256 V定义、768 S读取、512 NAND/ZF、256 V消费者，480新公式边界及64拒绝fixture通过。

```powershell
python -X utf8 tools/game-research/dword_read_probe.py
python -X utf8 tools/game-research/validate_dword_read.py
python -X utf8 tools/game-research/build_dword_read_reference.py
```

每case默认256步、允许1..2048。[summary](../../artifacts/game-research/core-dword-read/summary.json)列全部case；[validation](../../artifacts/game-research/core-dword-read/validation.json)列原位/整数/别名核验和工具/输出SHA。模型以正常完成、原字节不变、flat64、无异步改写等既有条件继续；本阶段不确认未知地址域，也未运行任意原生指令、读取host内存、取得游戏动作函数或测量性能收益。
