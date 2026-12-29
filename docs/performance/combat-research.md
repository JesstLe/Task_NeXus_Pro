# 永劫无间动作链离线研究记录

更新：2026-10-23。版本标记：2026-10-20-21-00。安装目录只读，未启动游戏、加载游戏DLL、注入进程或修改原件。

后续进展：本文保留首轮资源定位与 Danlu 排除过程。三份 XLS 的周期 XOR、DDBL 容器及行结构现已恢复，并在两份独立对照上校验，共 27,048 行；详见 [XLS 格式恢复](xls-format.md)。本页下文“尚未解码”描述的是当时的研究阶段。

已建立从AppRes资源目录到普通包、CAB对象和真实配置字段的证据链；尚未恢复完整战斗执行代码，也未证实攻击、闪避、振刀的通用判定窗口。后续检索请使用[本地API式参考库](reference/index.html)。

## 1. 扫描范围与定向深入

最初只枚举Data中52,736个文件的路径和大小（排除Plugins、DownloadCache、il2cpp_data及super），对14个显式选择的普通配置／根级Unity资源做目标字符串扫描。没有把约96GB目录全部读取、反汇编或反编译。

随后解压AppRes.info中的data目录，只沿资源名关联深入5个包：输入玩法配置、少量普通配置、一个动画分片、动作proto归档和XLS表。大包先核验目录总量，再流式逐块解压。未研究反作弊模块，未再次粗扫主保护DLL或metadata。

| 包相对StreamingAssets路径 | 原文件字节 | 已核验块数 | 解压字节 | 原件SHA-256 |
| --- | ---: | ---: | ---: | --- |
| `a/8/a89c86ec6df2a5d1` | 1,421,312 | 71 | 5,540,028 | `fdf9415cc5acbfe62057ec4c4df5646633a8d47e47c293443117d2b6943281bc` |
| `8/7/878e0777f8c80044` | 208,896 | 8 | 332,248 | `7ae723e777ebff39c9cbb5cb8ae0d34114fe26bf7cd662091c1aa155b63fc9d5` |
| `0/2/024c31a42ea70a3f` | 17,145,856 | 220 | 21,786,944 | `e9bbde2ece0a0cf3395f0f3c56e2c4643b2369b768bd137414cf9ec258a3059a` |
| `e/5/e50ef81ba77ae51a` | 179,773,440 | 2240 | 284,560,060 | `e9db4a1f9b80c49f916fff12c7bd8decb04cb55403478ecbc16c60da2d66e9a4` |
| `f/a/fab72152d7112058` | 69,201,920 | 789 | 101,193,260 | `06adbbe7740a65529d3c97549f2cb433b70a459c6c042928da5aeee0752f001f` |

目录ZIP原件SHA-256：`4dcfa82586c2d0348d3e8fc82d7533f84bdca33344ade6113bdec575195d1471`；解压data SHA-256：`c514892ddfd4324febcfed11e86f87d8844295ffbc7e7e6efc1264f6c7273dd2`。所有AppRes偏移均属于解压后的data，不是压缩ZIP的原始偏移。

## 2. 已恢复的输入与缓存字段

字段由CAB内嵌类型树确认；下面JSON是配置原文的结构化摘录，不是反编译出的游戏方法。

### InputConfig

```json
{
  "Dodge": {
    "Name": "Guard",
    "PositiveButton": "left shift",
    "Gravity": 1000.0,
    "Dead": 0.0010000000474974513,
    "Sensitivity": 1000.0
  },
  "LightAttack": {
    "Name": "NormalAttack",
    "PositiveButton": "mouse 0",
    "Gravity": 1000.0,
    "Dead": 0.0010000000474974513,
    "Sensitivity": 1000.0
  },
  "HeavyAttack": {
    "Name": "HeavyAttack",
    "PositiveButton": "mouse 1",
    "Gravity": 1000.0,
    "Dead": 0.0010000000474974513,
    "Sensitivity": 1000.0
  }
}
```

对象：`CAB-51bb9f485c2ef7121c1548b6fc4e670b`，pathID `-4900778118229796970`，CAB偏移 `0x10B040`，长度1172字节。Gravity、Dead、Sensitivity是输入轴参数，不能当判定时长。

### ActionBreakQueueConfig

```json
{
  "DiffAttackShockEnable": 1,
  "NewQuickShockKeyInterval": 60.0,
  "JumpQuickShockInterval": 0.7631999850273132,
  "InputQueueItemList": [
    {
      "motionInput": 33026,
      "motionInterval": 5.0,
      "comboInputQueue": [
        64
      ],
      "comboInterval": 0.0,
      "shockBreaktype": 0
    },
    {
      "motionInput": 33026,
      "motionInterval": 5.0,
      "comboInputQueue": [
        1
      ],
      "comboInterval": 0.0,
      "shockBreaktype": 0
    },
    {
      "motionInput": 33024,
      "motionInterval": 5.0,
      "comboInputQueue": [
        1,
        64
      ],
      "comboInterval": 0.20000000298023224,
      "shockBreaktype": 0
    },
    {
      "motionInput": 0,
      "motionInterval": 5.0,
      "comboInputQueue": [
        1,
        64
      ],
      "comboInterval": 0.20000000298023224,
      "shockBreaktype": 16384
    }
  ],
  "checkStateInfo": {
    "setHash": -1179861089
  },
  "comboInputInterval": 0.20000000298023224,
  "QuickShockConfig": {
    "EnableShockHeroStatus": [
      3,
      2
    ]
  }
}
```

对象pathID `8322858256506176295`，CAB偏移 `0x90320`，252字节。Interval项由类型树明确为float；motionInput、comboInputQueue元素和shockBreaktype为SInt64。60、0.7632、0.2的单位、消费者和枚举映射没有恢复；QuickShock与中文振刀的完整链路尚未证实。

### CrossStateInputCacheConfig

```json
[
  {
    "StateFrom": 0,
    "TagFrom": 878108615,
    "StateTo": 0,
    "TagTo": 878108615,
    "KeepCacheType": 33026,
    "KeepCacheMaxTime": 0.6000000238418579
  },
  {
    "StateFrom": 0,
    "TagFrom": -635822784,
    "StateTo": 0,
    "TagTo": 1223430848,
    "KeepCacheType": 268468482,
    "KeepCacheMaxTime": 0.6000000238418579
  }
]
```

对象pathID `901337601927478837`，CAB偏移 `0x183590`，768字节。8条AllItems、19条AllCacheItems。KeepCacheMaxTime类型是float，但无单位元数据。

0.6两条Tag数值与animation_info名字CRC32相同：878108615↔dinner_hurt，-635822784↔dinner_hurt_lie，1223430848↔dinner_getup。这是关联推断；没有恢复哈希调用方法，不能将0.6称为闪避无敌时间或振刀窗口。完整数值对应及偏移保存在state-hash-links.json。

## 3. 动画样本与判定窗口的区别

| AnimationClip | CAB偏移 | pathID | m_SampleRate | m_StartTime / m_StopTime | m_Events |
| --- | --- | --- | ---: | --- | --- |
| `female_saber_attack_heavy_02_recover` | `0x51f7d8` | `-4599233872496162108` | 30.0 | 0.0 / 1.000000238418579 | 空数组 |
| `male_ka_parry_02` | `0xb55f50` | `2668180580683942473` | 30.0 | 0.0 / 1.5000001192092896 | 空数组 |
| `male_bow_dodge_back_double_soul_01` | `0x601368` | `4576268084447190315` | 30.0 | 0.0 / 1.0 | 空数组 |

源CAB：`CAB-941288add7ce8a5772a70ca8e701ed6b`；SHA-256：`b238b90b372fe358cd11096a334c74d9426576c761bb0c6dc2da3ad343633607`。

Unity官方API把frameRate定义为关键帧采样率、length定义为动画长度（秒）；本地读取的是序列化m_SampleRate与肌肉片段时间字段，适用动画时间轴。播放速度、混合、运行时变速和动作状态选择仍未知。因此1.5不能称为1.5秒振刀有效期，30也不能称为游戏逻辑tick率。3个样本m_Events为空，不代表其他动画或独立动作事件表也为空。

## 4. 动作归档与尚缺的schema

下表仅是点名提取的TextAsset；每项都有资源路径、pathID、CAB载荷偏移、长度和指纹。没有把wire结构解析冒充.proto字段名或执行逻辑。

| 名称 | 载荷字节 | CAB载荷偏移 | SHA-256 |
| --- | ---: | --- | --- |
| `anim_state_set_archive` | 8,103,962 | `0x9947068` | `8f426a7fe20483170018084580c9e1963e3955ad21cf7bc1b807e16c0e81046b` |
| `character_stereo_dodge_config_archive` | 492 | `0xb0b3a30` | `ed757fd244240ecbb9dc74c9428c77e02b93be2f9867b96d620c8b7c2990f5a9` |
| `charge_action_trans_param_archive` | 38,586 | `0xb0c1b94` | `08a0ac692bb57abd8575ceaf29eeb96ba239f1aebf5491589cf9df59f444ff21` |
| `combo_graph_archive` | 3,539,585 | `0xb0d525c` | `d761a4cf2d857201539597de1d679934f40c9de342020452089206ba5bdcd7af` |
| `global_battle_action_event_archive` | 385,101 | `0xc661af4` | `b48ed685eaaeef269a1bc4d4a27cb2a98be286d0cd4ce980b859edc6b69a8914` |
| `hero_skill_state_set_config_archive` | 44,543 | `0xc7aa87c` | `7aa9a7b0a59e52fee4363647a1cd942fc1c80a17499bd731a9584e309a02a180` |
| `state_set_effect_archive` | 3,168 | `0x1024e900` | `781a5e2561671fc65ab59d40d7aed868a19df36df75a2c7c78940dd7d795e316` |
| `all_flat_playable_animators_archive` | 3,466,931 | `0x95f8994` | `dfdafbdedd1b29a4491323eef7412adc204c87f1505fbaaf5961932e4f1ea1a3` |
| `animation_info_archive` | 10,270,566 | `0xa1018a8` | `2ee85fb03dd72ec63c2053524944dbe7beb21606428fa726c2a65d6506b2fa0e` |
| `animator_transition_archive` | 576,178 | `0xaacd034` | `d619639658c9452e2a6b8f27242b9550215f35c5173dabf855166dd148512b9b` |
| `animator_transition_ex_archive` | 3,130,455 | `0xab59b10` | `d7aacda86d022132c225a5eab62fe59b1cca303073dec3c83fc3ff1af75a93a0` |

anim_state_set、转换、连招、全局事件等载荷可以按protobuf wire完整消费，但缺少schema。wire type5可能是float/fixed32/sfixed32，wire type2可能是字符串/bytes/消息/packed数组；不得因数字看起来像时间就赋予秒或帧的含义。

首轮将 BattleAction、HitAction、ComboConfig 从 XLS 包原样取出，当时编码尚未恢复；随后已完成 [DDBL 格式恢复](xls-format.md)。表和行标签仍不能单独证明某条攻击或命中规则。

## 4.1 普通辅助 DLL 与 reader 的补查结论

本轮只点名检查DanluDecrypt.dll、LhyhPlugin.dll、lib_burst_generated.dll、FuxiEndInference.dll的普通PE节与导出，四者CLR目录均为0；没有加载或执行这些模块。LhyhPlugin的可见导出是D3D纹理/设备/同步辅助，Burst符号多数无语义名称，Fuxi导出是推理API。没有从这些符号取得动作表schema或战斗执行方法。

DanluDecrypt.dll SHA-256：`2812f353c839312405bd69520218c4bb0c33dedf0a2650c1dc2f3531043688a0`，文件19,176字节。导出`decrypt_from_buffer_to_buffer`位于RVA`0x1000`/文件`0x400`，magic常量位于RVA`0x3170`/文件`0x1970`，内容为`encrypt_rc4_file`加NUL。

```asm
RVA 0x106d / file 0x46d  4c 8b 0d 94 2f 00 00  mov r9, qword ptr [rip + 0x2f94]
RVA 0x1090 / file 0x490  0f b6 10  movzx edx, byte ptr [rax]
RVA 0x10e7 / file 0x4e7  46 8b 74 20 01  mov r14d, dword ptr [rax + r12 + 1]
RVA 0x10ec / file 0x4ec  48 8d 58 05  lea rbx, [rax + 5]
RVA 0x1113 / file 0x513  41 b8 80 00 00 00  mov r8d, 0x80
RVA 0x1122 / file 0x522  e8 59 01 00 00  call 0x1280
RVA 0x1127 / file 0x527  49 8d 14 34  lea rdx, [r12 + rsi]
RVA 0x1136 / file 0x536  e8 a5 00 00 00  call 0x11e0
RVA 0x1261 / file 0x661  42 32 14 1f  xor dl, byte ptr [rdi + r11]
RVA 0x1310 / file 0x710  41 0f be 04 11  movsx eax, byte ptr [r9 + rdx]
```

以下是静态重建伪代码，不是恢复出的原始源码或已验证的XLS读取器：

```c
// 静态重建的主体流程；省略错误输出/栈保护，不是游戏源代码。
// 原始 C/C++ 完整签名未恢复，变量名由研究者命名。
*out_length = 0;
if (input == null || c_string(input) != "encrypt_rc4_file") return null;
length = read_u32_le(input + 0x10);
key = input + 0x14;       // 后续状态初始化收到 key_length = 0x80
cipher = input + 0x94;
output = allocate(length);
state_init_at_RVA_1280(state, key, 0x80);
stream_xor_at_RVA_11E0(state, cipher, length, output);
*out_length = length;
return output;
// 256字节状态、交换与XOR呈RC4形态；0x1310使用movsx读取key字节，
// 因此没有把完整算法偷换成未经边界核验的通用RC4库调用。
```

| 原样目标载荷 | 原始字节数 | 开头magic匹配 | 全文magic位置 |
| --- | ---: | --- | --- |
| `BattleAction` | 1,092,118 | 否 | 未找到 |
| `ComboConfig` | 50,456 | 否 | 未找到 |
| `HitAction` | 11,158 | 否 | 未找到 |

因此在 Danlu 排查阶段未用该导出解码三份载荷。该排除结果只针对三份原样载荷与此导出要求的格式，不能证明 Danlu 与游戏其他资源无关。后续已通过另一周期 XOR 规则恢复容器和行结构；逐列业务 schema 与消费者仍未确认。

MonoScript里的Gen_ComboConfig_BinaryReader与XlsCode.dll证明类型身份存在，不等于reader方法体已经恢复。当前更直接的下一步是寻找对应的字段描述符或方法映射，验证编码后的完整边界和引用关系；在此之前，核心攻击/闪避/振刀消费方法、时间单位与执行条件仍为空缺。

复现：`python tools/game-research/danlu_probe.py D:\Games\yjwj\Naraka\program`。探针先固定DLL及目标载荷指纹，再进行只读反汇编/头部匹配；DLL指纹改变会停止使用固定RVA。完整指令与工具版本在`artifacts/game-research/combat/danlu-static.json`，四个普通DLL清单在`auxiliary-pe.json`。

## 5. 已确认、关联推断与缺口

| 环节 | 当前证据 | 缺口 |
| --- | --- | --- |
| 输入采样 | InputConfig真实对象及默认绑定 | 采样方法、线程、时点、运行时改键覆盖 |
| 输入队列/缓存 | 类型树字段、列表、原始数值 | 读取方法、时间单位、队列消费/清空边界 |
| 动作状态/转换 | 动作proto载荷、部分名字与整数关系 | schema、动作ID/枚举、具体选择与转换方法 |
| 出刀/闪避/振刀判定 | 相关配置与样本动画存在 | 有效区间开始/结束、优先级、取消与无敌条件 |
| 碰撞/命中/网络 | 同包已定位hit/collider归档，交由相应研究模块 | 对象schema与真实执行链，客户端/服务器确认边界 |
| 可见反馈 | 3个AnimationClip完整字段；另有全局动作事件archive | 事件消费、渲染反馈与判定时点间的关系 |

当前没有可以可信公布的通用攻击、闪避或振刀窗口帧数。需要补齐具体武器/角色/状态分支、时间字段单位、消费者以及命中/无敌条件。教程视频、音效名、菜单文案、类名和动画长度都不能单独替代这些证据。

## 6. 复现与证据文件

```powershell
python tools/game-research/action_probe.py D:\Games\yjwj\Naraka\program --index-only --bundle a/8/a89c86ec6df2a5d1
python tools/game-research/action_probe.py D:\Games\yjwj\Naraka\program --index-only --max-bundle-mib 256 --directory-only --bundle e/5/e50ef81ba77ae51a
```

工具：Python3.12.10、UnityPy1.25.2，lz4版本见本地依赖元数据。自编只读解析器是研究工具源码，不是恢复出的游戏源码。原始派生文件全部留在ignored artifacts/game-research/combat和combat-structured；仓库只保存报告、参考条目与解析脚本。

- `index-audit.json`：ZIP/解压目录指纹与CRC。
- `<bundle>/block-audit.json`：索引记录、源文件SHA-256、块位置/长度/哈希、CAB指纹。
- `target-archives.json` / `target-xls.json`：点名TextAsset身份及载荷偏移。
- `animation-samples.json`：3个AnimationClip字段与对象位置。
- `combat-structured/*.MonoBehaviour.json`和`.typetree.txt`：真实配置字段和类型来源。
- `reference/entries-combat.json` / `entries-reflex.json`：面向后续研究的API式条目。

## 7. 公开格式依据

- [UnityPy官方资源解析器](https://github.com/K0lb3/UnityPy)：Unity序列化对象与内嵌类型树解析；并不自动知道游戏自定义逻辑。
- [LZ4官方块格式](https://github.com/lz4/lz4/blob/dev/doc/lz4_Block_format.md)：只用于压缩块结构校验。
- [Protocol Buffers wire编码](https://protobuf.dev/programming-guides/encoding/)：字段号、wire类型及边界；schema缺失时的语义限制。
- [Unity AnimationClip.frameRate](https://docs.unity3d.com/2019.4/Documentation/ScriptReference/AnimationClip-frameRate.html)及[length](https://docs.unity3d.com/2019.4/Documentation/ScriptReference/AnimationClip-length.html)：采样率和动画长度的公开定义。
