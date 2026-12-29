# 帧几何、原地搬移与编码流条件分支

第二十阶段，2026-10-23。原GameAssembly.dll SHA256 `09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0`。原安装目录只读，未执行/加载/仿真DLL、未访问宿主栈。项目函数/符号名称与原反汇编区分。

## 这轮实际恢复了什么

从上一阶段RVA0x1984a1cc之前的已提交终态出发，分别保留全部16个S mod16；每种各3步frame push，共48个带条件步骤实例，仅有3个已提交handler位置，不能说成48个不同函数。各路径搬移一次后到达原RVA0x198850b2。

这次取得前阶段X!=1值的实际消费者：它通过64位掩码选两个首选VA，再加DIR64 delta，形成栈顶源指针。原source switch取此指针，更新R10/RDI并从新编码流分发。两类X×16几何共32个条件后继均保留，未指定实际X。

## 统一字节坐标与三步搬移

原F域和S域现在放入同一S相对坐标的稀疏字节字典，保持真实地址重叠。搬移时原物理字节保持原地址，目的未知源清除旧知识，未补零；模型也记录已审查的key/target/PUSHFQ和分发残留槽。普通push/pop平衡不代表内存字节没变化；jmp尾留下更新key，push RSI/RET尾留下目标指针。

偏移均byte，初始F=S-384-a（a=S mod16）。三步保存游标分别到S-64、S-72、S-80。16种情况均恰一次复制256B，搬移时机和距离如下：

| S mod16 | 搬移step（0起） | F下移byte | 最终F相对S |
| --- | --- | --- | --- |
| 0 | 0 | 64 | -448 |
| 1 | 1 | 80 | -465 |
| 2 | 1 | 80 | -466 |
| 3 | 1 | 80 | -467 |
| 4 | 1 | 80 | -468 |
| 5 | 1 | 80 | -469 |
| 6 | 1 | 80 | -470 |
| 7 | 1 | 80 | -471 |
| 8 | 1 | 64 | -456 |
| 9 | 2 | 80 | -473 |
| 10 | 2 | 80 | -474 |
| 11 | 2 | 80 | -475 |
| 12 | 2 | 80 | -476 |
| 13 | 2 | 80 | -477 |
| 14 | 2 | 80 | -478 |
| 15 | 2 | 80 | -479 |

余数0与8是在比较相等时搬移64B；其余14种因R9更低，CF=1，搬移80B。搬移后的F明确变化，后续比较按实际F计算，未套用旧unchanged-frame契约。每条完整初态、逐步读取、原数据、写入和终态在[summary.json](../../artifacts/game-research/core-geometry/summary.json)列出的case文件中。

## 0/1值的原始消费者

前阶段X保留为RVA0x197c549a的RDX push快照低32位，B=uint64(X!=1)。此前计算得到M=B-1 modulo2^64，选址为：

```text
preferred = (~M & 0x19545148e) + (M & 0x195451574)
loaded_pointer = preferred + DIR64_load_delta  (modulo2^64)
```

B=0即X==1时preferred为0x195451574；B=1即X!=1时为0x19545148e。原RVA0x198850b2的34指令读取栈顶到R8、将R9加8，再R10=R8，进入原共享尾部RVA0x197c557d：

```text
RDI = R10 - DIR64_load_delta
RSI = runtime_image_base + 0x197c5591
R10 -= 4
word = DWORD[R10]
n = 1 - ((word XOR low32(RDI)) + 0x2bfd132e)   (modulo2^32)
RDI ^= zero_extend(n)
RSI += sign_extend(n)
JMP RSI
```

原movabs R11,0立即数字段RVA0x197c5582、8字节raw0，经手工PE目录解析再次确认type10/DIR64。[Microsoft PE Format](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#base-relocation-types)规定DIR64对64位字段应用基址差，因此正常重定位前提下为delta，不能忽略而设运行时R11=0。公式消除delta，得到首选VA作为新的64位整数key。

| 条件 | 新读取DWORD RVA / raw hex | 下一handler RVA | 更新key | 新保存游标 |
| --- | --- | --- | --- | --- |
| X==1 | 0x15451570 / 818eb246 | 0x1987a66f | 0x1954e45aa | -72 |
| X!=1 | 0x1545148a / 3b4a4741 | 0x197ce3af | 0x195459a90 | -72 |

两条下一根都取得原位图，并匹配此前context_qword_transport形状；本阶段尚未沿32个条件后继继续提交步骤。每个case.frontier.alternatives包含完整条件后统一字节快照、帧偏移、key、来源读取与下一状态。X的实际含义仍未知，不能将本引导代码称作振刀/闪避判断或直接命名为Windows加载参数。

## 集中核验

6份原位图（4个到达根及2个下一候选）共342不同原指令地址、50相对边、57活跃写入、3段保留flags。数字含旧重叠及未选候选，不直接累加函数数。

16情况各16数学环境，独立逐字节检查2560次存储、256次实际路径复制、768个对齐分支；2560个任意flags相关位/正负delta检查通过。96个稀疏复制fixture覆盖未知空洞、部分区间与16/64/80/128/256/272B位移，10个负例拒绝未知指针、活跃写入、额外内存/栈、预算截断和非法余数/帧。完整[validation.json](../../artifacts/game-research/core-geometry/validation.json)记录源、工具与所有输出SHA。

```powershell
python -X utf8 tools/game-research/geometry_probe.py
python -X utf8 tools/game-research/validate_geometry.py
python -X utf8 tools/game-research/build_geometry_reference.py
```

这些是原文件固定规则和纯整数/字节字典检查，不是原生指令仿真、动态游戏观测或完整机器快照。未知flags、非建模寄存器和周围内存保留缺口。

## 下一路径

继续32个条件后继时同时保存X==1/X!=1与各自F几何，不能因共享原handler形状就合并路径；只约束相关flags bit，完整flags不可置常数。下一从两类context传送继续，优先追编码流终止/返回、原方法注册及metadata读取的实际消费者。

完整引导、虚拟节、metadata Reader、方法注册、输入/攻击/闪避/振刀函数、碰撞有效窗口和网络/服务器确认仍缺。没有新增游戏包解码或运行，TN4.2便携ZIP保持已交付快照，全链路目标继续。
