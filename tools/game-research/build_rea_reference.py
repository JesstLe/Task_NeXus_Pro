"""Publish verified REA component results and a static Ghidra seed handoff."""
from pathlib import Path
import hashlib
import json
import struct

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'artifacts/game-research/rea'
DOC = ROOT / 'docs/performance'


def read(p):
    return json.loads(p.read_text(encoding='utf-8'))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def block(v, label):
    return {'language': 'json', 'label': label, 'sourceKind': 'raw_excerpt', 'content': json.dumps(v, ensure_ascii=False, indent=2)}


def evidence(p, detail):
    return {'path': str(p.relative_to(ROOT)).replace('\\', '/'), 'sha256': sha(p), 'detail': detail}


def main():
    s = read(OUT / 'summary.json')
    assert s['acceptance_passed'] and s['probe']['sha256'] == sha(ROOT / s['probe']['path'])
    for item in s['evidence']:
        assert sha(ROOT / item['path']) == item['sha256']
    manifest = read(OUT / 'source-manifest.json')
    assert sha(ROOT / 'tools/game-research/rea-source-lock.json') == manifest['lock_sha256']
    for item in manifest['files']:
        p = OUT / 'upstream-source' / item['path']
        data = p.read_bytes()
        assert sha(p) == item['sha256']
        assert hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest() == item['github_blob_sha1']
    for item in manifest['compiled']:
        assert sha(ROOT / item['output']) == item['sha256']
    tar = OUT / 'downloads/rea-agents-6.7.0.tgz'
    assert sha(tar) == s['released_package']['tar_sha256']

    # Derive the import seed coordinates from a fresh, manually checked PE header.
    source = read(ROOT / 'artifacts/game-research/core-branches/summary.json')['source']
    raw = Path(source['path']).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == source['sha256']
    pe = struct.unpack_from('<I', raw, 0x3c)[0]
    assert raw[pe:pe+4] == b'PE\0\0' and struct.unpack_from('<H', raw, pe+4)[0] == 0x8664
    count, optional_size = struct.unpack_from('<H', raw, pe+6)[0], struct.unpack_from('<H', raw, pe+20)[0]
    optional = pe+24
    assert struct.unpack_from('<H', raw, optional)[0] == 0x20b
    image_base = struct.unpack_from('<Q', raw, optional+24)[0]
    sections = [struct.unpack_from('<8sIIII', raw, optional+optional_size+40*i) for i in range(count)]
    roots = [struct.unpack_from('<I', raw, optional+16)[0], 0x198b9184, 0x198cfb21, 0x198006ad, 0x197d2c02]
    seeds = []
    for rva in roots:
        matches = [(name, raw_at+rva-start) for name, virtual_size, start, raw_size, raw_at in sections
                   if raw_size and start <= rva and rva+16 <= start+raw_size]
        assert len(matches) == 1
        name, at = matches[0]
        assert at+16 <= len(raw)
        seeds.append({'rva': hex(rva), 'preferred_va': hex(image_base+rva), 'kind': 'code', 'file_offset': hex(at),
                      'section': name.rstrip(b'\0').decode('ascii'), 'original16_hex': raw[at:at+16].hex()})
    seed_text = '# Static code candidates; not function boundaries or gameplay methods.\n'+''.join(f"{row['preferred_va']}\tcode\n" for row in seeds)
    (OUT / 'ghidra-seeds.tsv').write_text(seed_text, encoding='utf-8')
    handoff = {'source': source, 'image_base': hex(image_base), 'seeds': seeds,
               'seed_file_sha256': sha(OUT / 'ghidra-seeds.tsv'), 'import_performed': False,
               'limitations': 'Five file-backed code candidates from published Phase21; code seeds deliberately do not declare function boundaries, names or native gameplay bodies. No Ghidra import or decompilation performed.'}
    (OUT / 'ghidra-handoff.json').write_text(json.dumps(handoff, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    pin = manifest['commit']
    common = {'module': '外部静态分析工具', 'sources': [
        {'title': 'REA接入与实测报告', 'url': '../rea-assessment.md'},
        {'title': '固定提交中的上游IL2CPP文档', 'url': f'https://github.com/morluto/rea/blob/{pin}/docs/il2cpp-metadata.md'},
        {'title': '本地完整结果与指纹', 'url': '../../../artifacts/game-research/rea/summary.json'}]}

    def upstream(path, label):
        return {'language': 'typescript', 'label': label+'；上游REA代码，非游戏源码；MIT', 'sourceKind': 'external_source',
                'content': (OUT / 'upstream-source' / path).read_text(encoding='utf-8')}

    entries = [{**common, 'id': 'rea-tool-scope', 'title': 'REA接入实测：发布版命令缺失，源码组件能解析标准metadata',
        'kind': 'research_map', 'status': 'observed',
        'summary': '隔离安装REA 6.7.0，实测IL2CPP命令为COMMAND_NOT_FOUND。固定提交9eb829ac中的8个解析/领域模块与1个合成fixture逐文件Git blob/SHA核对后转译；5版本正例与5错误输入通过。两份游戏metadata均因unrecognized-magic拒绝，游戏解码数仍0。',
        'code': [block(s, '实际运行记录；验收通过是组件交叉检查通过，不是游戏解密成功')],
        'evidence': [evidence(OUT / 'summary.json', '只读组件检查、包版本、原文件前后SHA与命令退出码'), evidence(tar, '固定6.7.0 tar；SHA512与所用registry元数据一致，不声称完成独立签名/来源认证')],
        'relations': [{'label': '组件函数与原代码', 'target': 'rea-metadata-api'}, {'label': 'Ghidra现状和种子交接', 'target': 'rea-ghidra-handoff'}, {'label': '原方法恢复缺口', 'target': 'core-method-gap'}],
        'unknowns': ['这是固定上游组件的直接调用，不是完整main版CLI或MCP验收。', '错误magic不证明特定加密算法，也不证明游戏或服务端方法不存在。', '没有新增游戏方法名、战斗窗口、解包bundle或动态性能收益。']},
        {**common, 'id': 'rea-metadata-api', 'title': 'REA静态metadata API：readIl2cppMetadata、头部验证与分段读取',
        'kind': 'external_tool_api', 'status': 'observed',
        'summary': 'readIl2cppMetadata(Buffer, options)返回标准metadata的images/types/methods及成员；readIl2cppMetadataSteps提供相同解码的Generator。observeIl2cppMetadataHeaderPrefix区分短头、其他magic与IL2CPP。此处完整代码属于MIT上游工具，不是永劫无间恢复源码。',
        'code': [upstream('src/il2cpp/Il2cppMetadataFile.ts', '完整metadata解析器：readHeader、checkSections、记录/所有权与公开API'),
                 upstream('src/domain/il2cpp/il2cppMetadataHeaderPrefix.ts', '原始文件头身份观察'),
                 upstream('src/il2cpp/Il2cppMetadataFormat.ts', '结构化拒绝原因与索引读取'),
                 block(read(OUT / 'controls.json'), '上游合成样本和错误输入检查；不属于游戏数据')],
        'evidence': [evidence(OUT / 'source-manifest.json', '固定提交、逐文件Git blob与SHA、TypeScript编译器和转译输出SHA'), evidence(OUT / 'upstream-source/LICENSE', '保留MIT许可')],
        'relations': [{'label': '接入结论', 'target': 'rea-tool-scope'}, {'label': '现有非标准metadata', 'target': 'core-method-gap'}],
        'unknowns': ['版本24/27/29/31/39只通过合成样本，不冒充多版本真实Unity实机验证。', 'readIl2cppMetadataForLinking相关出口保留于完整原文件，本模块没有测试原生地址关联或生成玩法方法映射。']},
        {**common, 'id': 'rea-ghidra-handoff', 'title': 'Ghidra准备：5个原位代码种子、RVA与首选VA分开',
        'kind': 'research_gap', 'status': 'unknown',
        'summary': 'REA doctor --provider ghidra显示GHIDRA_INSTALL_DIR未配置。由原PE重新核对ImageBase和节表，准备5个已发布入口/布局的file-backed code种子，未导入、未反编译；code不宣称函数边界。',
        'code': [block(s['commands'], '发布版命令与Ghidra readiness实际结果'), block(handoff, '手工PE布局重核与完整种子坐标'),
                 {'language': 'text', 'label': '可交接的Ghidra种子；尚未运行导入', 'sourceKind': 'project_source', 'content': seed_text}],
        'evidence': [evidence(OUT / 'doctor-ghidra.json', '当前明确缺少provider配置；不据此声称系统所有位置均无Ghidra'), evidence(OUT / 'ghidra-handoff.json', '源DLL哈希、ImageBase、原字节与首选VA'), evidence(OUT / 'ghidra-seeds.tsv', '只声明code，无游戏函数名猜测')],
        'relations': [{'label': '已发布两套寄存器布局', 'target': 'branches-layout-switch'}, {'label': 'REA接入实测', 'target': 'rea-tool-scope'}],
        'unknowns': ['原生反编译仍需实际Ghidra/JDK/provider导入和查询验收；本次没有运行。', '反编译器输出不会自动补齐无原位字节的虚拟节、非标准metadata或缺失的间接边。', '全链路目标继续；出刀/闪避/振刀执行与准确判定窗口仍未恢复。']}]
    (DOC / 'reference/entries-rea.json').write_text(json.dumps(entries, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    rows = '\n'.join(f"| {Path(o['path']).parts[-3]} | {o['bytes']} | {o['magic_le_hex']} | {o['result']['reason']} |" for o in s['game_inputs'])
    report = f'''# REA工具接入与静态检查报告

2026-10-23。用户提供[REA](https://github.com/morluto/rea)后完成本模块。固定仓库提交`{pin}`，固定npm包`6.7.0`。本地直接调用经过审阅的标准metadata解析组件，未执行游戏或DLL，未附加进程，未改写游戏文件。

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
{rows}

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

保持上游TS源码不变，仅用项目现有TypeScript {manifest['typescript']['version']}转译为ES2022模块。逐文件原blob SHA1、SHA256和输出SHA保留；静态导入只允许固定文件图、zod 4.4.3及node:path，无动态导入/require。这里是受控组件调用，不是完整main版构建、类型检查或MCP会话验收。

## 原生分析交接

REA的Windows Ghidra接口需要符合版本的Ghidra与JDK。当前Node 24.11.1满足其要求，doctor未发现已配置的Ghidra provider。已存在JDK 21的路径是环境观察，尚未作为REA provider运行验证。

[ghidra-seeds.tsv](../../artifacts/game-research/rea/ghidra-seeds.tsv)保存5个已发布原位入口/布局的首选VA，全部由本次重新读取原PE ImageBase与节表换算；[handoff](../../artifacts/game-research/rea/ghidra-handoff.json)保留RVA、原始file offset、节名和16字节原文。kind仅为code，没有伪造函数边界、名字或调用关系。Ghidra导入、反编译、间接边解析均未运行。

后续使用同一原DLL、明确Ghidra版本和种子时，仍要单独核验导入身份、原位字节和输出边界。反编译器的伪代码不自动解决已知虚拟节无raw字节、保护层跳转和非标准metadata；普通插件、已知入口或可访问原代码可以作为交叉分析入口。

## 复现

依赖隔离在ignored artifacts目录，没有全局安装或改写任何Agent配置。安装时使用ignore-scripts、omit=optional、no-audit、no-fund。npm包tar SHA256为`{s['released_package']['tar_sha256']}`；SHA512与所用registry元数据一致。官方npm registry直连在本次环境返回ECONNRESET，实际下载走现有npmmirror配置；没有声称完成官方签名或供应链来源认证。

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
'''
    (DOC / 'rea-assessment.md').write_text(report, encoding='utf-8')
    print(json.dumps({'entries': len(entries), 'seeds': len(seeds), 'controls': s['controls']['passed'], 'game_metadata_decoded': s['decoded_game_metadata'], 'report': str(DOC / 'rea-assessment.md')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
