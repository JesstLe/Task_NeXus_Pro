"""Publish Phase39 only against an explicitly frozen validator and output closure.

This builder never runs the producer, validator or original DLL. The two required
SHA arguments prevent an earlier exploratory probe from becoming a final report.
"""
from pathlib import Path
import argparse
import json

from build_dword_read_reference import read, sha, block, evidence, assembly

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
OUT = ROOT / 'artifacts/game-research/core-loader-logic'
DOC = ROOT / 'docs/performance'
VALIDATOR = TOOLS / 'validate_loader_logic.py'


def chunks(rows, label):
    """Keep every record, splitting only between records."""
    result, batch = [], []
    for row in rows:
        if batch and len(block(batch + [row], label)['content']) > 180000:
            result.append(block(batch, f'{label}，第{len(result) + 1}组'))
            batch = []
        batch.append(row)
        assert len(block(batch, label)['content']) <= 200000, 'Record needs explicit documented subdivision'
    if batch:
        result.append(block(batch, f'{label}，第{len(result) + 1}组'))
    return result


def source_blocks(path, label):
    """Include complete project source, with bounded consecutive line chunks."""
    lines = path.read_text(encoding='utf-8').splitlines(keepends=True)
    result, pending, first = [], [], 1
    for number, line in enumerate(lines, 1):
        assert len(line) <= 180000, str(path)
        if pending and sum(map(len, pending)) + len(line) > 180000:
            result.append({'language': 'python', 'sourceKind': 'project_source',
                           'label': f'{label}，原文件行{first}..{number - 1}', 'content': ''.join(pending)})
            pending, first = [], number
        pending.append(line)
    if pending:
        result.append({'language': 'python', 'sourceKind': 'project_source',
                       'label': f'{label}，原文件行{first}..{len(lines)}', 'content': ''.join(pending)})
    return result


def url(path, base='../../../'):
    return base + str(path).replace('\\', '/')


def links(*items):
    return [{'label': label, 'target': target} for label, target in items]


def event_records(case):
    records = []
    for index, event in enumerate(case['events']):
        assert event['event_index'] == index
        assert event['kind'] in ('named_effect', 'source_handoff')
        rows = case['steps'] if event['kind'] == 'named_effect' else case['source_handoffs']
        records.append({'case_id': case['id'], 'event': event, 'record': rows[event['index']]})
    return records


def carried_boundaries(partition):
    result = []
    for category, key, file_key, hash_key in (
        ('callback', 'carried_callback_boundaries', 'handler_file', 'handler_sha256'),
        ('native', 'carried_native_boundaries', 'handler_file', 'handler_sha256'),
        ('old_return', 'carried_returns', 'return_report_file', 'return_report_sha256'),
    ):
        for row in partition[key]:
            assert sha(ROOT / row['parent_file']) == row['parent_sha256']
            assert sha(ROOT / row[file_key]) == row[hash_key]
            assert row['additional_named_steps'] == 0
            result.append({'category': category, 'id': row['id'], 'path': row[file_key],
                           'sha256': row[hash_key], 'parent_file': row['parent_file'],
                           'parent_sha256': row['parent_sha256'], 'additional_named_steps': 0})
    assert len(result) == 7
    return result


def audit_blocks(validation):
    """Do not silently omit a later structured audit or combine unlike negatives."""
    ignored = {'outputs_sha256', 'independent_helpers'}
    result = []
    for name, value in validation.items():
        if name in ignored or isinstance(value, (bool, int, float, str)) or value is None:
            continue
        result.extend(chunks(value, name) if isinstance(value, list) else [block(value, name)])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--validator-sha256', required=True)
    parser.add_argument('--validation-sha256', required=True)
    args = parser.parse_args()
    assert len(args.validator_sha256) == len(args.validation_sha256) == 64
    assert sha(VALIDATOR) == args.validator_sha256, 'Validator is not the explicitly frozen version'
    assert sha(OUT / 'validation.json') == args.validation_sha256, 'Validation changed after freeze'
    summary, validation, partition = (read(OUT / name) for name in ('summary.json', 'validation.json', 'partition.json'))
    assert validation['passed'] and validation['validator_sha256'] == args.validator_sha256
    for item in summary['helper_hashes'] + summary['dependencies'] + validation['independent_helpers']:
        assert sha(ROOT / item['path']) == item['sha256'], item['path']
    for path, digest in validation['outputs_sha256'].items():
        assert sha(ROOT / path) == digest, path
    assert summary['schema'] == partition['schema'] == 2
    assert partition['parent_active_cases'] == partition['active_partitions'] == 3
    cases = [read(ROOT / meta['path']) for meta in summary['cases']]
    assert len(cases) == 3
    for case, meta in zip(cases, summary['cases']):
        assert sha(ROOT / meta['path']) == meta['sha256']
        assert case['schema'] == 2 and case['mode'] == case['frontier']['mode']
        assert case['initial_mode'] == case['initial']['mode']
        assert case['initial']['refinement_audit']['new_predicate_replacements'] == 0
        assert not case['initial']['refinement_audit']['verified_ancestor_replay_only']
    totals = {'ordinary': sum(len(c['steps']) for c in cases),
              'handoffs': sum(len(c['source_handoffs']) for c in cases),
              'events': sum(len(c['events']) for c in cases)}
    assert totals['ordinary'] == summary['total_conditional_step_instances']
    assert totals['handoffs'] == summary['fixed_source_handoff_instances']
    assert totals['events'] == summary['ordered_event_instances'] == totals['ordinary'] + totals['handoffs']
    carried = carried_boundaries(partition)
    rows = [{'case_id': c['id'], 'record': row} for c in cases for row in c['steps']]
    by_recipe = {}
    for tagged in rows:
        by_recipe.setdefault(tagged['record']['recipe'], []).append(tagged)
    assert 'logic_rsi_add64_v1' in by_recipe and 'logic_r10_nand32_v1' in by_recipe
    add = [x for x in rows if x['record']['named_operation'] in ('add', 'add32')]
    nand = by_recipe['logic_r10_nand32_v1']
    new_helpers = sorted({ROOT / item['path'] for item in summary['helper_hashes']
                          if Path(item['path']).name.startswith('loader_logic_')})
    assert TOOLS / 'loader_logic_probe.py' in new_helpers
    graph = lambda row: read(ROOT / row['handler_file'])['graph']
    representatives = {recipe: group[0]['record'] for recipe, group in by_recipe.items()}
    new_representatives = {recipe: row for recipe, row in representatives.items() if recipe.startswith('logic_')}
    proof_records = []
    for recipe, row in new_representatives.items():
        handler = read(ROOT / row['handler_file'])
        assert sha(ROOT / row['handler_file']) == row['handler_sha256']
        assert handler['recognition']['supported'] and handler['recognition']['recipe'] == recipe
        proof_records.append({'recipe': recipe, 'handler_file': row['handler_file'],
                              'handler_sha256': row['handler_sha256'], 'proof': handler['recognition']})
    original = {**summary['source'], 'detail': '原DLL只读；条件具名数据效果、固定原位profile与纯整数decoder，不执行DLL、游戏或进程内存访问。'}
    scalar_counts = {k: value for k, value in validation.items() if isinstance(value, (bool, int, float, str))}
    negative_groups = {k: len(value) for k, value in validation.items()
                       if k.endswith('negative_fixtures') and isinstance(value, list)}
    state_rows = [{'id': c['id'], 'condition': c['condition'], 'constraints': c['constraints'],
                   'initial_mode': c['initial_mode'], 'final_mode': c['mode'],
                   'refinement_audit': c['initial']['refinement_audit'], 'frontier': c['frontier']}
                  for c in cases]
    stop_paths = [Path(path) for path in validation['outputs_sha256'] if 'core-loader-logic-stop-fixtures/' in path]
    stop_cases = [read(ROOT / path) for path in stop_paths if path.parent.name == 'cases']
    assert len(stop_cases) == 3
    stop_excerpts = [{'id': c['id'], 'synthetic_only': True, 'initial_state': c['initial']['state'],
                      'S_mod16': c['S_mod16'], 'events': c['events'], 'frontier': c['frontier'],
                      'memory_unchanged': c['initial']['memory'] == c['final_memory'],
                      'definitions_unchanged': c['initial']['symbol_definitions'] == c['symbol_definitions']}
                     for c in stop_cases]
    common = {'module': '混合宽度算术与初始化数据消费者', 'sources': [
        {'title': '第三十九阶段报告', 'url': '../core-loader-logic.md'},
        {'title': '本批最终自然状态与计数', 'url': '../../../artifacts/game-research/core-loader-logic/summary.json'},
        {'title': '最终集中验收', 'url': '../../../artifacts/game-research/core-loader-logic/validation.json'},
        {'title': '三个活动条件与七条旧边界', 'url': '../../../artifacts/game-research/core-loader-logic/partition.json'},
        *[{'title': '完整自然case：' + c['id'], 'url': url(meta['path'])} for c, meta in zip(cases, summary['cases'])],
        *[{'title': '沿用边界：' + item['category'] + '/' + item['id'], 'url': url(item['path'])} for item in carried],
        *[{'title': '本项目源文件：' + p.name, 'url': url(p.relative_to(ROOT))} for p in new_helpers],
        {'title': '本项目独立validator完整实现', 'url': '../../../tools/game-research/validate_loader_logic.py'},
        *[{'title': '人工零提交控制：' + path.name, 'url': url(path)} for path in stop_paths],
    ]}
    summary_excerpt = {k: value for k, value in summary.items() if k not in ('cases', 'helper_hashes', 'dependencies')}
    audit = evidence(OUT / 'validation.json', '最终validator、所有父证据/模型/原位字节、数学效果与完整输出哈希闭包')
    all_events = [record for case in cases for record in event_records(case)]
    new_sources = [code for p in new_helpers if p.name not in ('loader_logic_model.py', 'loader_logic_probe.py')
                   for code in source_blocks(p, '本项目精确识别器/纯decoder ' + p.name)]
    entries = [
        {**common, 'id': 'logic-scope', 'title': f"混合宽度算术及保存区消费者：{totals['ordinary']}普通步骤、{totals['events']}有序事件",
         'kind': 'research_map', 'status': 'observed',
         'summary': f"三个自然条件从上一冻结终态继续，最终提交{totals['ordinary']}个普通具名步骤和{totals['handoffs']}次固定源交接，共{totals['events']}事件；七条旧边界只沿用哈希。本批没有新增U/V条件收窄、任意native解释器或游戏内存数据。",
         'code': [block(summary_excerpt, '最终自然结果，首轮探针不是最终计数'), block(scalar_counts, '最终验收标量'),
                  block(negative_groups, '顶层各组负例分别计数'), block(carried, '七条旧边界沿用，不增加原生审核'),
                  *source_blocks(TOOLS / 'loader_logic_model.py', '本项目新旧固定规则聚合'),
                  *source_blocks(TOOLS / 'loader_logic_probe.py', '本项目父状态/条件/字节与证据哈希准备')],
         'evidence': [original, audit],
         'relations': links(('上一缺口', 'stream-next'), ('ADD64与ADD32', 'logic-add'), ('NAND32', 'logic-nand'),
                            ('flags与死scratch', 'logic-flags'), ('完整事件及消费者', 'logic-events'), ('后继边界', 'logic-next')),
         'unknowns': ['条件静态步骤与原指令地址都不是游戏方法数，也不是实际运行轨迹。',
                      '当前仍为DLL加载/通知初始化层，没有恢复战斗动作执行函数或准确窗口。',
                      '完整映像/metadata、真实游戏性能和触发延迟验收仍未完成。']},
        {**common, 'id': 'logic-add', 'title': '45条RSI ADD64及实际ADD32消费者：位宽、flags和目的分别保存',
         'kind': 'algorithm_reconstruction', 'status': 'inferred',
         'summary': '新RSI0x1987678a完整45条/140B固定形状从S+48的0x10和S+56的S+72地址产生S+88，ADD64 flags另存S+48。后续ADD32按其真实四字节操作、游标和flags单独核验，不套用64位算术。完整原位及逐实例结果以下列最终记录为准。',
         'code': [*[assembly(graph(row), '原ADD图 ' + recipe) for recipe, row in new_representatives.items()
                    if any(x['record']['recipe'] == recipe for x in add)],
                  *chunks(add, '全部ADD64/ADD32原字节读取、算术效果、目的与完整后继'),
                  *[code for p in new_helpers if 'rsi' in p.name or 'add32' in p.name
                    for code in source_blocks(p, '本项目具名ADD/相关保存区模型 ' + p.name)]],
         'evidence': [original, audit], 'relations': links(('算术flags时刻', 'logic-flags'), ('保存区消费者与事件', 'logic-events'), ('本批范围', 'logic-scope')),
         'unknowns': ['32位值写入不会将相邻未知四字节补零；完整flags不等于六个已知算术位。',
                      'S+88是符号保存栈地址，未被命名为游戏对象、metadata字段或玩法时间。',
                      '相同数字结果不消除U/V条件或完整memory/definitions差异。']},
        {**common, 'id': 'logic-nand', 'title': '97行NAND32原图：0x0f7038d0变为0xf08fc72f，4B结果与8B flags分开',
         'kind': 'algorithm_reconstruction', 'status': 'inferred',
         'summary': '0x19896371完整97行/342B与taken63行/225B分别固定。两个原DWORD经NOT/OR产生NAND32，saved−1620→−1624，flags8B写new、结果4B写new+8；JA差168。BSWAP R8W未定义scratch不参与结果或分发，原NEG/DEC/NEG/NOT解码链逐步mod32核对。',
         'code': [assembly(graph(nand[0]['record']), '原完整97行图；false修复未启用'),
                  *chunks(nand, '实际NAND32实例：原DWORD、4B/8B效果、分支和后继'),
                  *source_blocks(TOOLS / 'loader_logic_nand_model.py', '本项目原位profile、死值边界和独立纯decoder')],
         'evidence': [original, audit], 'relations': links(('flags与BSWAP16边界', 'logic-flags'), ('后续初始化数据流', 'logic-events'), ('后继未知', 'logic-next')),
         'unknowns': ['整个false arm出现在原图中不代表其修复效果被执行或提交。',
                      '0x0f7038d0仅按RVA映射会落到无raw的.vmp0；地址样整数还不足以证明一个实际映像读取。',
                      '没有将位运算或初始化值解释为攻击、闪避、振刀判定。']},
        {**common, 'id': 'logic-flags', 'title': 'PUSHFQ取值时刻、低位写入和未定义死scratch的完整证明',
         'kind': 'methodology', 'status': 'inferred',
         'summary': 'RSI ADD64在MOVSX/XCHG/结果MOV/NOT之后、TEST/CWD之前保存flags；CWD只写DX。NAND32在BSWAP16之后、RCR/INC之前保存OR32 flags；结果已先写出，MOV R8D再全覆盖scratch。每个新profile的完整checkpoints、guards、原指令、flags spans与寄存器修正均保留。',
         'code': [*chunks(proof_records, '每个新形状的完整识别proof，不删除原instruction records或guards'),
                  *new_sources, *audit_blocks(validation), *chunks(stop_excerpts, '三个人工停止控制：F对齐、0事件及状态/内存/定义不变')],
         'evidence': [original, audit], 'relations': links(('ADD位宽', 'logic-add'), ('NAND32', 'logic-nand'), ('事件结果与源字节', 'logic-events')),
         'unknowns': ['Capstone regs_access/eflags元数据需按隐式寄存器、部分寄存器和架构语义核对，不把遗漏当无读写。',
                      '不为BSWAP16或其他未定义目的选择数值；只证明最终具名效果不依赖该scratch。',
                      '非算术系统flags保持未知，normal completion等条件继续保留。']},
        {**common, 'id': 'logic-events', 'title': '保存区写入与完整有序数据流：原图、字节、公式及后继相互连接',
         'kind': 'algorithm_reconstruction', 'status': 'inferred',
         'summary': 'events仍是schema2顺序的权威来源。新0x19799a7d保存区QWORD写固定39条/125B，先读8B目的指针与8B值再推进saved16B；SIB的RIZ表示无索引。完整三case每个效果附handler/hash、输入/输出mode/state、source_reads/value_reads与effects，未知或外部目的不提交。',
         'code': [*chunks(all_events, '三自然case完整有序事件与对应记录'),
                  *[assembly(graph(row), '新实际具名消费者原图 ' + recipe)
                    for recipe, row in new_representatives.items() if recipe != 'logic_r10_nand32_v1'
                    and not any(x['record']['recipe'] == recipe for x in add)],
                  block({k: value for k, value in partition.items() if not k.startswith('carried_')}, '活动父域及条件继承，无新refinement'),
                  *[code for p in new_helpers if 'store' in p.name
                    for code in source_blocks(p, '本项目严格S相对QWORD写与纯decoder ' + p.name)]],
         'evidence': [original, audit], 'relations': links(('原有schema2与总event bound', 'stream-events'), ('原有限五路注册', 'stream-registry'), ('ADD数据流', 'logic-add'), ('后继', 'logic-next')),
         'unknowns': ['普通builtin source_reset仍归普通步骤；不重复计为source_handoff。',
                      '本批自然进展与上一阶段单列的历史祖先replay不相加，也不把已注册路线当实际到达。',
                      '每次完整状态相等与否包含条件、mode、memory和definitions，不能只比较数值cursor/key。']},
        {**common, 'id': 'logic-next', 'title': '三个最终停止状态与七条旧边界：候选未提交，初始化层仍有缺口',
         'kind': 'research_map', 'status': 'unknown',
         'summary': '以下保存本批最终集中验证后的三条件终态、原候选图和精确拒绝原因，使用最终产物而非首轮探针的位置。七旧边界保持原报告哈希；没有新增原生尾部运行、无raw映像读取或玩法执行证据。',
         'code': [*chunks(state_rows, '全部三条最终条件、约束、状态、拒绝原因与原图引用'),
                  *[assembly(graph(c['frontier']), '最终未提交候选 ' + c['id']) for c in cases],
                  block(carried, '七旧边界引用及零新增具名步骤'),
                  *source_blocks(VALIDATOR, '本项目独立验证完整源码；不冒充原游戏源码')],
         'evidence': [original, evidence(OUT / 'summary.json', '最终三条自然终态'), audit],
         'relations': links(('本批范围', 'logic-scope'), ('主入口初始化身份', 'entry-role-scope'), ('全链路缺口', 'chain-coverage'), ('玩法窗口缺口', 'combat-window-evidence-gap')),
         'unknowns': ['标准DLL加载与x64 ABI条件下这条链属于加载/通知初始化；没有证明新地址对应战斗方法。',
                      '原.text/.vmp0等关键节无raw，完整映像/metadata、方法注册与准确动作窗口仍缺。',
                      '没有游戏/DLL执行、服务器源码、FPS提升或触发速度实机收益证据。']},
    ]
    for entry in entries:
        for code in entry['code']:
            assert len(code['content']) <= 200000, (entry['id'], code['label'])
    report = render_report(summary, validation, partition, cases, carried, totals, by_recipe,
                           new_helpers, args.validation_sha256, negative_groups)
    (DOC / 'reference/entries-core-loader-logic.json').write_text(json.dumps(entries, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (DOC / 'core-loader-logic.md').write_text(report, encoding='utf-8')
    print(json.dumps({'entries': len(entries), **totals, 'carried_boundaries': len(carried),
                      'report': 'docs/performance/core-loader-logic.md',
                      'max_code_block_chars': max(len(code['content']) for entry in entries for code in entry['code'])}, ensure_ascii=False))


def render_report(summary, validation, partition, cases, carried, totals, by_recipe, helpers, validation_sha, negatives):
    table = '\n'.join(f"| [{c['id']}]({url(m['path'], '../../')}) | {len(c['steps'])} | {len(c['source_handoffs'])} | {len(c['events'])} | {c['initial_mode']} → {c['mode']} | {c['frontier']['state']['handler_rva']} | {c['frontier']['state']['source_cursor_rva']} | {c['frontier']['state']['rolling_key_hex']} | {c['frontier']['state']['saved_cursor_offset_from_S']} / {c['frontier']['state']['frame_offset_from_S']} |"
                      for c, m in zip(cases, summary['cases']))
    recipes = '\n'.join(f"| {recipe} | {len(rows)} | {rows[0]['record']['named_operation']} | {rows[0]['record']['operand_bytes']} / {rows[0]['record']['value_bytes']} | [{rows[0]['record']['input_state']['handler_rva']}]({url(rows[0]['record']['handler_file'], '../../')}) |"
                        for recipe, rows in by_recipe.items())
    helper_links = '\n'.join(f"- [{p.name}]({url(p.relative_to(ROOT), '../../')})" for p in helpers)
    fixture_links = '\n'.join(f"- [{Path(path).name}]({url(path, '../../')})" for path in validation['outputs_sha256']
                              if 'core-loader-logic-stop-fixtures/cases/' in path)
    scalar = {k: value for k, value in validation.items() if isinstance(value, (bool, int, float, str))}
    scalar_text = json.dumps(scalar, ensure_ascii=False, indent=2)
    return f'''# 混合宽度算术、flags保存和初始化数据消费者

第三十九阶段，2026-10-24。最终自然三条件提交{totals['ordinary']}个普通具名步骤、{totals['handoffs']}次固定源交接，共{totals['events']}个有序事件。首轮6步仅是开发中间结果；本报告和六条参考以最终集中验证的产物为准。原GameAssembly.dll SHA256 `{summary['source']['sha256']}`，原目录只读，没有加载DLL、启动游戏或读取进程内存。

## 本批范围与最终状态

从第三十八阶段三个活动终态继续，完整U/V条件、V读取前字节别名、符号definitions及已知memory继承，没有新增谓词收窄或分区。原两条非零U callback、三条无raw目标原生交接和两条旧返回共{len(carried)}边界只核对旧证据哈希，不重新运行或增加新的原生审核。上一阶段单列的历史祖先replay不计为本批自然进展。

| 完整自然case | 普通步骤 | 固定handoff | 总events | 入口→终态mode | 下一RVA | 源RVA | key | saved / F相对S，byte |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
{table}

`events`按event_index引用steps或source_handoffs，保持冻结schema2事件循环和五路有限注册，不引入任意native解释器。普通builtin source_reset仍是普通步骤，不重复计算handoff。完整事件索引和原字节效果见[logic-events](reference/index.html#entry=logic-events)。

| 本项目recipe | 自然实例 | 具名operation | operand / value字节 | 原完整handler图 |
| --- | --- | --- | --- | --- |
{recipes}

这些函数与recipe名来自本项目研究工具，不作为原游戏函数名或完整源码。四个新固定形状的整图行数45+97+39+88={sum(row['graph_instructions'] for row in validation['new_shape_audits'])}，包含未启用false arm，不是方法数量。{validation['distinct_native_addresses']}个原指令地址则是本批全部已达/终态图的地址并集，二者口径不同。原汇编代码块保留RVA/file offset/raw bytes；项目Python源码另作project_source，原图、识别proof、纯decoder、公式、每步source_reads/value_reads/effects及后继可以互相追溯。

## RSI ADD64与后续保存区写入

0x1987678a新45条/140B固定profile从S+48读整数0x10、S+56读S+72符号保存区地址，结果S+88写S+56，ADD64 flags写S+48。MOVSX RDX,R8W、XCHG DX,DX、结果MOV及NOT DL不改flags；PUSHFQ先保存ADD64结果，TEST/CWD及其后scratch在保存之后。CWD只写DX，最终MOV EDX完全覆盖RDX后才进入已核对的DWORD解码链。

PUSH R8/栈低DWORD XOR/POP R8维持key高32位：中间SAR R8B/ROL R8D只改scratch寄存器，不改变已经压入栈的旧key。只有核对原XOR/BSWAP/INC/ROR3/ADD0x16dd51ef/ROR2字节链完全一致才复用旧纯decoder。

## RSI保存区QWORD写入

0x19799a7d固定39条/125B，先从旧saved读8B目的指针与saved+8读8B值，再将saved推进16B，最后写完整QWORD。原`48 89 4c 25 00`的REX.W=1、REX.X=0、SIB index=4/base=5、disp8=0，表示RBP+0，RIZ不是一个未知运行时寄存器。只有目的地址严格证明为saved_stack_base加偏移才提交，外部/未知目的不尝试写入。

BSR EBX,R13D可能在R13D为零时产生未定义目的，但下一条MOV EBX,[RSI]立即零扩展并全覆盖RBX，紧接XOR改写flags，没有保存值/地址/key/target消费者读取BSR结果。本形状没有额外PUSHFQ/POPFQ数据快照。独立纯decoder按XOR/NOT/NEG/BSWAP/DEC/NOT/ROR1核对；terminal PUSH R11/RET在F−8保留的是目标地址。完整原图、逐实例源/目的值及后继见[保存区与事件参考](reference/index.html#entry=logic-events)。

两条自然RSI路径均把原RBX快照`rbx@0x197c54a1`写到S+88，覆盖那里的原PUSHFQ快照，然后分别继续压入QWORD字面量0x18f6de625和原DIR64加载delta。完整条件仍分别保存；未知RBX没有被替换为一个实机值。

## R10 ADD32消费者

0x1979ab69原图88行/321B、taken54行/204B，两个DWORD输入经ADD EAX,ECX，saved减4后将4B sum写new+8、独立8B flags写new。EAX的零扩展不是8B内存写入；完整false arm保持禁用。

BSWAP CX发生在右DWORD已经被ADD消费之后，不改flags也不影响EAX结果；PUSHFQ先保存ADD32 flags，后BSR RCX,R15及CH/RCX scratch都不能改该快照。最终MOV ECX,[R10]全覆盖RCX，再按XOR/DEC/XOR0x1bdb5f16/ROL3/NOT的独立纯decoder分发。实际两操作数、32位sum与CF/PF/AF/ZF/SF/OF来源、目的覆盖和当前JA几何见[ADD参考](reference/index.html#entry=logic-add)，不套用64位算术或猜测未定义scratch。

自然attach路径在此计算0xf08fc72f+0，仍得0xf08fc72f，4B写S−1612、flags8B写S−1620；随后flags运往F+64，再由已审cursor-push将S−1612地址压入保存区。后续还未取得完整的映像地址消费者，不能据此把该数值命名为.vmp0读取结果。

## R10 NAND32、部分寄存器与原始解码链

0x19896371原图97行/342B、taken路径63行/225B分别核对完整raw/location/signature/边。两次4B输入都是0x0f7038d0，NOT32(left)、NOT32(right)、OR32得0xf08fc72f；保存游标−1620→−1624，flags8B写new，结果4B写new+8，几何差168、JA taken。false arm虽存在原图中，其修复保持禁用。

结果在BSWAP R8W之前已写出。BSWAP16未定义目的不参与计算，并且不改flags；PUSHFQ保存OR32 flags，后RCR/INC不能改变该已保存字。最终MOV R8D完整覆盖scratch后，分发decoder依次执行XOR/NEG/DEC/NEG/NOT，每步mod2^32，其等价式为`~((word ^ key_low32)+1) mod2^32`。原DWORDRVA0x123fcb6b/file0xbf6b、字节bef2489d解出83805，后继0x198aaace、key0x162b70d42。完整证据见[logic-nand](reference/index.html#entry=logic-nand)。

## 原始flags、混合宽度与数据流边界

32位与64位的SF/CF/OF和覆盖范围分别核对，AF等未定义位保持未知，其余系统flags也不补零。BSWAP16目的或其他死scratch不选择任意代表值；证明的是具名写入/flags/分发不依赖其值。Capstone的隐式寄存器与eflags元数据不能独立代替架构语义；原checkpoints、live guards、retained_flags_spans及register_effect_adjustments完整放入[logic-flags](reference/index.html#entry=logic-flags)。

保存区写入只在地址严格证明为S相对且所需字节可得时提交。4B结果和8B flags不能扩大成16B或给未知邻字节补零。候选false修复、新外部地址或缺字节读取失败时停止；未提交候选不是最终memory。三条件即使部分数字state相同，也保留U/V条件、mode、完整memory、definitions和历史来源。

0x0f7038d0按RVA映射落入.vmp0虚拟区，但该节raw_size为0；一个像地址的DWORD目前仍需后续真实load-base相加与间接消费者证据，不能仅凭映射命名为某个初始化字段或宣称取得映像内容。

## 开发接口、验证与复现

| 本项目接口 | 合同 | 边界 |
| --- | --- | --- |
| recognize_rsi_add / rsi_add_specs | RSI ADD64完整45条profile | 原decoder同链才复用add_dispatch |
| recognize_nand32 / nand_specs / nand32_dispatch | R10 NAND32，4B结果与8B flags | 整图与taken分别核对，false修复不启用 |
| recognize_store / store_specs / store_dispatch | RSI严格S相对QWORD写 | 先读指针和值再推进saved16，未知目的停止 |
| recognize_add32 / add32_specs / add32_dispatch | R10 ADD32及独立flags | 32位加法，原88行图仅选54行taken |
| recognize_following / recipe_specs | 新旧固定profile聚合 | 唯一精确匹配才接纳，旧规则保持冻结 |
| validate_loader_logic | 独立原字节/公式/事件与字节状态审核 | 数学环境与实机数据分开，最终哈希闭包必需 |

本批不重复上一阶段祖先重投影或原生尾部样例。独立验证原位字节、完整父证据、实际新形状、数学公式、宽度/flags、事件衔接、条件/别名保留和所有输出哈希闭包。数学环境不是实际游戏U/V取值，也不是U/V空间穷举；synthetic或损坏fixture与自然事件分别统计。各组顶层负例：`{json.dumps(negatives, ensure_ascii=False)}`，结构化audit及其子组完整保留在validation和flags参考中。

{validation['base_sample_attempts']}个自然数学环境尝试接受{validation['accepted_mathematical_samples']}个、因已知读前字节别名不相容拒绝{validation['alias_incompatible_samples_rejected']}个，核验{validation['ordered_event_sample_checks']}个数学有序事件；{validation['formula_boundary_cases']}项decoder公式边界检查独立计数。{len(validation['shape_negative_fixtures'])}项shape是真实recognizer拒绝，{len(validation['schema_negative_fixtures'])}项schema由独立schema检查拒绝，{len(validation['output_oracle_negative_fixtures'])}项损坏输出仅由oracle拒绝，不能合并称为producer拒绝。三个人工stop控制另外执行，不计自然步骤：NAND32与ADD32均将new saved放到F+320，保持F的16字节对齐，JA相等false且未审修复停止；保存区写入删除目的指针字节后停止。三者均0事件，state/mode/memory/definitions与精确fixture初始值保持一致，没有将候选修复写入终态。

完整人工控制文件：

{fixture_links}

最终validator SHA256 `{validation['validator_sha256']}`，validation SHA256 `{validation_sha}`，输出闭包{len(validation['outputs_sha256'])}份。

```json
{scalar_text}
```

新项目源文件：

{helper_links}

集中复现为`loader_logic_probe.py`→`validate_loader_logic.py`→`build_loader_logic_reference.py --validator-sha256 <明确冻结SHA> --validation-sha256 <明确冻结SHA>`。builder只读取已通过且完整闭包匹配的产物，不执行验证器或原生代码。[最终summary](../../artifacts/game-research/core-loader-logic/summary.json)、[validation](../../artifacts/game-research/core-loader-logic/validation.json)、[完整父域/边界](../../artifacts/game-research/core-loader-logic/partition.json)及六条参考保留完整链接；页面验收由单独实现记录记录，本文不把生成文件当作界面验收。

## 后继与实际游戏目标

当前最终未提交候选的完整原图、精确拒绝原因与三条件状态见[logic-next](reference/index.html#entry=logic-next)。本批仍研究标准DLL加载/x64 ABI条件下的初始化与通知链，尚未关联到出刀、闪避、振刀的执行函数。原.text/.vmp0等无raw内容、完整映像与metadata、方法注册、准确有效/取消/无敌窗口都未恢复；没有服务器源码、实际游戏FPS或触发延迟收益证据。
'''


if __name__ == '__main__':
    main()
