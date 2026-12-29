# REA工具接入与静态检查报告

2026-10-23。用户提供[REA](https://github.com/morluto/rea)后完成本模块。固定仓库提交`9eb829aca34be36ff112826337996f6139f82eff`，固定npm包`6.7.0`。本地直接调用经过审阅的标准metadata解析组件，未执行游戏或DLL，未附加进程，未改写游戏文件。

## 结果

REA有助于统一静态解析、原生分析入口和证据保存。本次已经接入固定源码组件，完成10个控制检查与2份游戏文件的交叉检查。**游戏metadata成功解码数仍为0；没有新增游戏执行函数或判定窗口。**

发布版与main版必须分开：隔离安装的6.7.0实际返回`COMMAND_NOT_FOUND`，尚无文档中的`inspect-il2cpp-metadata`命令。不能因为README存在命令，就声称本地发布包支持。实际命令、退出码、JSON错误和readiness在[summary](../../artifacts/game-research/rea/summary.json)。

| 范围 | 本次状态 | 依据 |
| --- | --- | --- |
| npm 6.7.0 CLI | 可运行；IL2CPP命令不存在 | 实际退出码1 / COMMAND_NOT_FOUND |
| 固定main提交的纯metadata组件 | 已调用并核验 | 8个解析/领域模块、1个合成fixture逐文件Git blob/SHA相符 |
| 标准metadata控制样本 | 5正例、5预期拒绝通过 | 24/27/29/31/39版本；错误magic、版本、截断、越界和owner |
| 两份游戏metadata | 均在头部拒绝 | 见下表，原文件前后SHA一致 |
| REA Ghidra provider | 未配置，未做原生反编译 | doctor明确报告GHIDRA_INSTALL_DIR未设置 |
| Ghidra代码种子交接 | 5项已生成，未导入 | 原DLL和PE头重新核对，全部有原位字节 |

## 游戏文件观察

| 文件分组 | 字节数 | 首DWORD（little endian） | 组件结果 |
| --- | --- | --- | --- |
| il2cpp_data | 92476000 | 0x57ca2533 | unrecognized-magic |
| il2cpp_data_super | 80908000 | 0x57f3e0b3 | unrecognized-magic |

标准magic为0xFAB11BAF。`observeIl2cppMetadataHeaderPrefix`识别为other-magic，`readHeader`在解码任何section/方法表前抛出`Il2cppMetadataFormatFailure`，kind=unsupported、reason=unrecognized-magic。未通过header时不把接下来4字节标为metadata版本。

这与既有非标准头部调查相互印证；错误头不证明具体加密算法、数据是否位于某一服务端，或游戏没有相关方法。当前需要继续追真实Reader/还原路径，不能通过强行改magic或版本制造虚假方法表。

## 组件开发参考

| 原函数 | 输入/返回 | 关联代码与状态 |
| --- | --- | --- |
| observeIl2cppMetadataHeaderPrefix | Uint8Array → unavailable-magic / other-magic / il2cpp联合类型 | domain/il2cpp/il2cppMetadataHeaderPrefix.ts；直接参与本次调用 |
| readIl2cppMetadata | Buffer, options → metadata字段/行 | il2cpp/Il2cppMetadataFile.ts；本次主要入口 |
| readIl2cppMetadataSteps | Buffer, options → Generator，最终返回同一metadata | 同一原解析器；同步入口消费其steps |
| readHeader / checkSections | 内部头解析及范围、重叠检查 | 同一原解析器；不是游戏方法 |
| readIl2cppMemberTables / readIl2cppMembers | 成员表宽度、计数及名称/owner | il2cpp/Il2cppMetadataMembers.ts；本次正例覆盖部分成员 |
| readIl2cppMetadataForLinking | metadata与原生关联所需事实 | 完整源码中保留；本次没有验收原生地址链接 |

完整上游代码、关联组件和MIT许可保存在[固定源文件清单](../../artifacts/game-research/rea/source-manifest.json)，必要代码已收入[离线API条目](reference/index.html#entry=rea-metadata-api)。所有这些函数属于REA工具，**不属于恢复出的永劫无间源码**。

保持上游TS源码不变，仅用项目现有TypeScript 5.9.3转译为ES2022模块。逐文件原blob SHA1、SHA256和输出SHA保留；静态导入只允许固定文件图、zod 4.4.3及node:path，无动态导入/require。这里是受控组件调用，不是完整main版构建、类型检查或MCP会话验收。

## 原生分析交接

REA的Windows Ghidra接口需要符合版本的Ghidra与JDK。当前Node 24.11.1满足其要求，doctor未发现已配置的Ghidra provider。已存在JDK 21的路径是环境观察，尚未作为REA provider运行验证。

[ghidra-seeds.tsv](../../artifacts/game-research/rea/ghidra-seeds.tsv)保存5个已发布原位入口/布局的首选VA，全部由本次重新读取原PE ImageBase与节表换算；[handoff](../../artifacts/game-research/rea/ghidra-handoff.json)保留RVA、原始file offset、节名和16字节原文。kind仅为code，没有伪造函数边界、名字或调用关系。Ghidra导入、反编译、间接边解析均未运行。

后续使用同一原DLL、明确Ghidra版本和种子时，仍要单独核验导入身份、原位字节和输出边界。反编译器的伪代码不自动解决已知虚拟节无raw字节、保护层跳转和非标准metadata；普通插件、已知入口或可访问原代码可以作为交叉分析入口。

## 复现

依赖隔离在ignored artifacts目录，没有全局安装或改写任何Agent配置。安装时使用ignore-scripts、omit=optional、no-audit、no-fund。npm包tar SHA256为`20958a66dba1a011e50a486beb9463a343128ed368c984f94065362c13f51f90`；SHA512与所用registry元数据一致。官方npm registry直连在本次环境返回ECONNRESET，实际下载走现有npmmirror配置；没有声称完成官方签名或供应链来源认证。

在已有本地依赖与固定源文件时：

```powershell
node tools/game-research/rea_metadata_probe.mjs
python -X utf8 tools/game-research/build_rea_reference.py
```

固定源文件缺失时，可用`node tools/game-research/rea_metadata_probe.mjs --fetch-sources`按[rea-source-lock.json](../../tools/game-research/rea-source-lock.json)下载并校验固定文件。依赖准备示例（首次在仓库根执行）：

```powershell
New-Item -ItemType Directory -Force artifacts/game-research/rea/downloads | Out-Null
npm.cmd pack rea-agents@6.7.0 --ignore-scripts --pack-destination artifacts/game-research/rea/downloads --silent
npm.cmd install --prefix artifacts/game-research/rea/runtime ./artifacts/game-research/rea/downloads/rea-agents-6.7.0.tgz --omit=optional --ignore-scripts --no-audit --no-fund --save-exact
node tools/game-research/rea_metadata_probe.mjs --fetch-sources
```

项目现有TypeScript由当前checkout的依赖提供；包tar、lock文件、source-manifest与每次输出SHA一起保留。更换版本/提交需要重新审查和验收，不能覆盖此快照冒充同一结果。

## 与主线进度的关系

本模块属于新增工具交叉检查。形成本报告时，最近已发布的核心证据为第二十一阶段；当时第二十二阶段仅有各19次传送草稿，未计入REA工具模块的已验收结果。后续主线进度另见[第二十二阶段报告](core-layouts.md)及[实现记录](core-layouts-progress.md)，本REA快照不替代主线核验。全链路目标继续，真实游戏验收仍暂缓，TN4.2便携包保持原交付快照。
