"""Prepare Phase40 reference only from explicitly frozen offline evidence.

No probe or validator is run here. Current exploratory counts never become
published results without both exact validator and validation SHA arguments.
"""
from pathlib import Path
import argparse
import json

from build_dword_read_reference import read, sha, block, evidence, assembly
from build_loader_logic_reference import chunks, source_blocks, url, links, event_records, carried_boundaries, audit_blocks

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
OUT = ROOT / 'artifacts/game-research/core-loader-init'
DOC = ROOT / 'docs/performance'
VALIDATOR = TOOLS / 'validate_loader_init.py'
PRIOR = ROOT / 'artifacts/game-research/core-loader-logic'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--validator-sha256', required=True)
    parser.add_argument('--validation-sha256', required=True)
    args = parser.parse_args()
    assert len(args.validator_sha256) == len(args.validation_sha256) == 64
    assert sha(VALIDATOR) == args.validator_sha256
    assert sha(OUT / 'validation.json') == args.validation_sha256
    summary, validation, partition = (read(OUT / name) for name in ('summary.json', 'validation.json', 'partition.json'))
    assert validation['passed'] and validation['validator_sha256'] == args.validator_sha256
    for item in summary['helper_hashes'] + summary['dependencies'] + validation['independent_helpers']:
        assert sha(ROOT / item['path']) == item['sha256'], item['path']
    for path, digest in validation['outputs_sha256'].items():
        assert sha(ROOT / path) == digest, path
    assert summary['schema'] == partition['schema'] == 2
    cases = [read(ROOT / meta['path']) for meta in summary['cases']]
    assert len(cases) == partition['parent_active_cases'] == partition['active_partitions'] == 3
    for case, meta in zip(cases, summary['cases']):
        assert sha(ROOT / meta['path']) == meta['sha256']
        assert case['schema'] == 2 and case['mode'] == case['frontier']['mode']
        assert case['initial_mode'] == case['initial']['mode']
    carried = carried_boundaries(partition)
    ordinary = sum(len(c['steps']) for c in cases)
    handoffs = sum(len(c['source_handoffs']) for c in cases)
    events = sum(len(c['events']) for c in cases)
    assert (ordinary, handoffs, events) == (summary['total_conditional_step_instances'],
        summary['fixed_source_handoff_instances'], summary['ordered_event_instances'])
    assert events == ordinary + handoffs
    origin = read(OUT / 'origin-audit.json')
    assert origin == validation['origin_audit']
    assert origin['tracked_value_added_to_B_through_phase39'] is False
    assert origin['tracked_value_indirect_image_read_or_write_through_phase39'] is False
    old_records = origin['direct_origin_and_consumer_records']
    assert len(old_records) == 11
    for item in origin['evidence_files']:
        assert sha(ROOT / item['path']) == item['sha256'], item['path']
    graph = lambda row: read(ROOT / row['handler_file'])['graph']
    rows = [{'case_id': c['id'], 'record': row} for c in cases for row in c['steps']]
    recipes = {}
    for tagged in rows:
        recipes.setdefault(tagged['record']['recipe'], []).append(tagged)
    new_helpers = sorted({ROOT / item['path'] for item in summary['helper_hashes'] + validation['independent_helpers']
                          if Path(item['path']).name.startswith('loader_init_')})
    assert new_helpers
    fixture_paths = [Path(path) for path in validation['outputs_sha256']
                     if any(folder in path for folder in ('core-loader-init-read-fixtures/', 'core-loader-init-geometry-fixtures/'))]
    fixture_cases = [read(ROOT / path) for path in fixture_paths if path.parent.name == 'cases']
    assert len(fixture_cases) == 5
    control_excerpts = [{'id': c['id'], 'initial_mode': c['initial_mode'], 'final_mode': c['mode'],
                         'S_mod16': c['S_mod16'], 'initial_state': c['initial']['state'],
                         'events': c['events'], 'steps': c['steps'],
                         'frontier': {k: value for k, value in c['frontier'].items() if k != 'recognition'},
                         'memory_unchanged': c['final_memory'] == c['initial']['memory'],
                         'definitions_unchanged': c['symbol_definitions'] == c['initial']['symbol_definitions']}
                        for c in fixture_cases]
    original = {**summary['source'], 'detail': '原DLL只读。字面量来源、S相对数据效果与映像指针分别取证；没有原生执行或进程内存访问。'}
    common = {'module': '初始化地址与保存区读取', 'sources': [
        {'title': '第四十阶段报告', 'url': '../core-loader-init.md'},
        {'title': '最终自然summary', 'url': '../../../artifacts/game-research/core-loader-init/summary.json'},
        {'title': '最终独立验收', 'url': '../../../artifacts/game-research/core-loader-init/validation.json'},
        {'title': '三个活动条件与旧边界', 'url': '../../../artifacts/game-research/core-loader-init/partition.json'},
        {'title': '完整独立来源审计，仅截至Phase39', 'url': '../../../artifacts/game-research/core-loader-init/origin-audit.json'},
        *[{'title': '完整自然case：' + c['id'], 'url': url(meta['path'])} for c, meta in zip(cases, summary['cases'])],
        *[{'title': '旧边界：' + row['category'] + '/' + row['id'], 'url': url(row['path'])} for row in carried],
        *[{'title': '历史来源：' + str(path.relative_to(ROOT)), 'url': url(path.relative_to(ROOT))}
          for path in sorted({ROOT / row['case_file'] for row in old_records})],
        *[{'title': '新项目源码：' + path.name, 'url': url(path.relative_to(ROOT))} for path in new_helpers],
        *[{'title': '人工读取/几何控制：' + path.name, 'url': url(path)} for path in fixture_paths],
        {'title': '独立validator完整源码', 'url': '../../../tools/game-research/validate_loader_init.py'},
    ]}
    scalar = {k: value for k, value in validation.items() if isinstance(value, (bool, int, float, str))}
    negatives = {k: len(value) for k, value in validation.items() if k.endswith('negative_fixtures') and isinstance(value, list)}
    evidence_rows = [original, evidence(OUT / 'validation.json', '最终validator、父链及所有输出哈希闭包')]
    summary_excerpt = {k: value for k, value in summary.items() if k not in ('cases', 'helper_hashes', 'dependencies')}
    rsi = [row for row in rows if row['record']['input_mode'] == 'rsi_reverse']
    r10 = [row for row in rows if row['record']['input_mode'] == 'r10_forward']
    representatives = {name: group[0]['record'] for name, group in recipes.items()}
    expected_new = {'init_rsi_add64_v1', 'init_r10_saved_read32_v1', 'init_rsi_saved_cursor_push_v1', 'init_r10_nand32_v1'}
    assert expected_new <= set(representatives)
    proofs = {name: read(ROOT / row['handler_file'])['recognition']
              for name, row in representatives.items() if name in expected_new}
    for name, proof in proofs.items():
        assert proof['supported'] and proof['recipe'] == name
    pointer_rows = []
    for c in cases:
        if c['initial_mode'] != 'rsi_reverse':
            continue
        first, moved = c['steps'][0], c['steps'][2]
        assert first['recipe'] == 'init_rsi_add64_v1'
        result = first['effects'][0]['value']['term']
        assert result == {'op': 'add', 'args': [{'op': 'const', 'hex': '0x18f6de625'}, {'op': 'opaque', 'symbol': 'DIR64_load_delta'}]}
        assert moved['effects'][0]['offset_from_S'] == -256 and moved['effects'][0]['bytes'] == 8
        pointer_rows.append({'id': c['id'], 'raw_ADD': first, 'frame_transport': moved,
                             'symbolic_rewrite': '0x18f6de625+DIR64_load_delta = B+0x0f6de625, B=0x180000000+DIR64_load_delta',
                             'image_indirect_access_committed': False})
    entries = [
        {**common, 'id': 'init-scope', 'title': f'初始化续链：{ordinary}普通步骤、{events}有序事件',
         'kind': 'research_map', 'status': 'observed',
         'summary': f'三个自然条件最终提交{ordinary}个普通步骤、{handoffs}次固定源交接；七旧边界另列。四个新形状整图42/40/78/88，selected42/40/39/54；248整图记录不是方法数。完整来源审计仅截至Phase39，本批新NAND32恢复原DWORD也不代表映像读取。',
         'code': [block(summary_excerpt, '最终范围'), block(scalar, '验收标量'), block(negatives, '各负例组分别计数'),
                  block(carried, '七条旧边界沿用'),
                  *[code for path in new_helpers if path.name in ('loader_init_model.py', 'loader_init_probe.py')
                    for code in source_blocks(path, '本项目新模块聚合/父状态准备 ' + path.name)]],
         'evidence': evidence_rows, 'relations': links(('上一终态', 'logic-next'), ('原始DWORD来源', 'init-origin'),
            ('RSI算术', 'init-rsi'), ('保存区DWORD读', 'init-read32'), ('映像指针证据', 'init-pointer'), ('后继', 'init-next')),
         'unknowns': ['初始化链的条件静态投影不是游戏运行记录。', '完整映像/metadata与玩法执行/准确窗口仍待恢复。']},
        {**common, 'id': 'init-origin', 'title': '0x0f7038d0的完整来源：文件DWORD解码、S内复制、NAND32与ADD32',
         'kind': 'algorithm_reconstruction', 'status': 'inferred',
         'summary': '该值首次在Phase36 step84从原流ec92d511按DWORD解码产生，不是从.vmp0获取。随后4B写F+0、F+4另写0；两次4B复制供NAND32(v,v)得到f08fc72f，再ADD32加0。至Phase39尚无该值与B相加或S外访问。',
         'code': [block(origin, '完整来源审计JSON，作用域仅截至Phase39，与本批自然步骤分开'),
                  assembly(graph(old_records[0]), '首次DWORD字面量解码、key低32更新与4B写入'),
                  *source_blocks(TOOLS / 'loader_init_origin_audit.py', '本项目纯只读来源审计：四固定validation锚、11直接来源/消费者及独立旧公式')],
         'evidence': [original, evidence(OUT / 'origin-audit.json', '独立来源报告与四阶段冻结闭包，仅截至Phase39'),
                      evidence(OUT / 'validation.json', '本阶段最终验收绑定来源JSON与独立helper'),
                      *[evidence(ROOT / row['case_file'], row['stage'] + ' 完整原记录') for row in old_records]],
         'relations': links(('前一NAND32', 'logic-nand'), ('前一ADD32', 'logic-add'), ('当前实际指针', 'init-pointer')),
         'unknowns': ['key低DWORD XOR是滚动解码key，不是把v加到加载基址。', '仅按RVA映射落入.vmp0不构成该区域真实读取证据。']},
        {**common, 'id': 'init-rsi', 'title': 'RSI实际算术与完整flags合同', 'kind': 'algorithm_reconstruction', 'status': 'inferred',
         'summary': '新42条ADD64将Δ与0x18f6de625组合为B+0x0f6de625，只在S内保存/运输。PUSHFQ早于MOVSX RDX,SP及16位SHLD的masked20超宽未定义scratch。新cursor整图78条、taken39条，写旧S+64地址，saved64→56，JA差184；false修复禁用。',
         'code': [*chunks(rsi, '两条RSI条件路径的完整新效果'),
                  *[assembly(graph(row), '实际RSI原图 ' + name) for name, row in representatives.items() if row['input_mode'] == 'rsi_reverse'],
                  *chunks([{'recipe': name, 'proof': proof} for name, proof in proofs.items() if 'rsi' in name], '新ADD64和cursor完整原位proof/guards/死scratch边界'),
                  *[code for path in new_helpers if 'rsi' in path.name or 'cursor' in path.name for code in source_blocks(path, '本项目RSI固定shape ' + path.name)]],
         'evidence': evidence_rows, 'relations': links(('映像指针来源', 'init-pointer'), ('原flags研究', 'logic-flags')),
         'unknowns': ['算出映像相对指针不代表取得虚拟节无raw内容或已执行对应代码。']},
        {**common, 'id': 'init-read32', 'title': 'R10保存区DWORD读取：8B地址与4B值保持不同宽度',
         'kind': 'algorithm_reconstruction', 'status': 'inferred',
         'summary': '新40条SS DWORD读从8B指针S−1612取4B f08fc72f，saved−1620→−1616，仅写4B，保留旧指针低4字节。新88行NAND32的54条taken把两个f08fc72f变回0f7038d0，flags8B/result4B与JA差172分开；随后仅还原F+0的DWORD和F+4零。',
         'code': [*chunks(r10, 'R10自然完整19步：保存区读取、NAND32、值/flags运输和后续掩码'),
                  *[assembly(graph(row), '新4B实际原图 ' + name) for name, row in representatives.items() if row['value_bytes'] == 4],
                  *chunks([{'recipe': name, 'proof': proof} for name, proof in proofs.items() if 'r10' in name], '新read32/NAND32完整proof及原位flags/key/地址guard'),
                  *[code for path in new_helpers if 'read' in path.name or 'nand' in path.name for code in source_blocks(path, '本项目固定保存区读取/32位NAND ' + path.name)],
                  *chunks(control_excerpts, '三read控制及两geometry控制；1成功事件与4次零提交分列')],
         'evidence': evidence_rows, 'relations': links(('原始值来源', 'init-origin'), ('实际指针', 'init-pointer')),
         'unknowns': ['从已证S指针取到4B值不是访问映像字面RVA。', '不将读取外的邻字节补零。']},
        {**common, 'id': 'init-pointer', 'title': 'B与加载delta：区分地址表达式、S存储和真正映像消费者',
         'kind': 'methodology', 'status': 'inferred',
         'summary': '两RSI新ADD64给出条件下精确加载后地址表达式B+0x0f6de625，随后8B运到F+192；它与R10字面量0x0f7038d0是不同数值/来源。本批没有用这两条数据链提交间接映像读取或写入。原.text/.vmp0无raw内容仍未取得。',
         'code': [*chunks(pointer_rows, '原ADD64操作数→符号地址→S内运输，未提交映像间接访问'),
                  *chunks([record for c in cases for record in event_records(c)], '全部本批有序事件及实际地址/字节效果'),
                  *audit_blocks(validation)],
         'evidence': evidence_rows, 'relations': links(('字面量完整旧链', 'init-origin'), ('RSI运算', 'init-rsi'), ('保存区读取', 'init-read32'), ('主入口身份', 'entry-role-scope')),
         'unknowns': ['S内写入指针或值不代表S外映像写入。', '虚拟节没有raw时，不使用本机虚构内容继续解码。', '初始化地址未被命名为战斗字段或动作窗口。']},
        {**common, 'id': 'init-next', 'title': '最终三终态、拒绝原因与完整证据边界', 'kind': 'research_map', 'status': 'unknown',
         'summary': '本批最终停止位置取自冻结产物，未提交候选与已提交状态分开，七条旧边界没有因继续静态投影而自动恢复。',
         'code': [*chunks([{'id': c['id'], 'condition': c['condition'], 'constraints': c['constraints'], 'frontier': c['frontier']} for c in cases], '全部最终条件与拒绝'),
                  *[assembly(graph(c['frontier']), '最终未提交原图 ' + c['id']) for c in cases],
                  *source_blocks(VALIDATOR, '本项目独立validator完整源码')],
         'evidence': evidence_rows, 'relations': links(('本批范围', 'init-scope'), ('全链缺口', 'chain-coverage'), ('玩法窗口缺口', 'combat-window-evidence-gap')),
         'unknowns': ['完整映像/metadata、准确动作判定与实机FPS/输入延迟验收未完成。', '没有DLL/游戏运行、服务端源码或任意native解释器。']},
    ]
    for entry in entries:
        for code in entry['code']:
            assert len(code['content'].encode('utf-8')) < 200000, (entry['id'], code['label'])
    report = render_report(summary, validation, cases, carried, new_helpers, fixture_paths, args.validation_sha256)
    (DOC / 'reference/entries-core-loader-init.json').write_text(json.dumps(entries, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (DOC / 'core-loader-init.md').write_text(report, encoding='utf-8')
    print(json.dumps({'entries': len(entries), 'ordinary': ordinary, 'handoffs': handoffs, 'events': events,
                      'carried_boundaries': len(carried), 'max_code_block_bytes': max(len(code['content'].encode('utf-8')) for entry in entries for code in entry['code']),
                      'report': 'docs/performance/core-loader-init.md'}, ensure_ascii=False))


def render_report(summary, validation, cases, carried, helpers, fixture_paths, validation_sha):
    table = '\n'.join(f"| [{c['id']}]({url(m['path'], '../../')}) | {len(c['steps'])} | {len(c['source_handoffs'])} | {len(c['events'])} | {c['initial_mode']} → {c['mode']} | {c['frontier']['state']['handler_rva']} | {c['frontier']['state']['source_cursor_rva']} | {c['frontier']['state']['rolling_key_hex']} | {c['frontier']['state']['saved_cursor_offset_from_S']} / {c['frontier']['state']['frame_offset_from_S']} |"
                      for c, m in zip(cases, summary['cases']))
    shape_table = '\n'.join(f"| {item['recipe']} | {item['graph_instructions']} | {item['selected_instructions']} | {item['value_bytes']} | {item['saved_adjust_bytes']} |" for item in validation['new_shape_audits'])
    source_links = '\n'.join(f"- [{path.name}]({url(path.relative_to(ROOT), '../../')})" for path in helpers)
    control_links = '\n'.join(f"- [{path.name}]({url(path, '../../')})" for path in fixture_paths if path.parent.name == 'cases')
    scalar = {key: value for key, value in validation.items() if isinstance(value, (bool, int, float, str))}
    origin = validation['origin_audit']
    return f'''# 初始化地址表达式、保存区DWORD读取与字面量来源审计

第四十阶段，2026-10-24。最终三个活动条件提交{summary['total_conditional_step_instances']}普通具名步骤、{summary['fixed_source_handoff_instances']}次固定源交接，共{summary['ordered_event_instances']}有序事件，没有新的外部读取。原GameAssembly.dll SHA256 `{summary['source']['sha256']}`；原目录只读，没有DLL/游戏/服务端执行或进程内存访问。

## 自然范围与最终终态

三个父域继续保留完整U/V条件、读取前字节别名、memory及symbol definitions，没有新refinement或分区。{len(carried)}个旧callback/native/return边界只沿用已验证文件与哈希，不新增原生尾部审核。历史来源审计、人工控制和自然事件分别记账。

| 完整自然case | 普通步骤 | 固定handoff | 总events | 入口→终态mode | 下一RVA | 源RVA | key | saved / F相对S，byte |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
{table}

四个新原位形状整图共{sum(item['graph_instructions'] for item in validation['new_shape_audits'])}条记录，selected共{sum(item['selected_instructions'] for item in validation['new_shape_audits'])}条；整图包含未启用的false arm，不是方法数量。{validation['distinct_native_addresses']}个原地址是本批所有已达/终态图的并集，口径另列。以下接口和recipe都是本项目命名，不冒充游戏函数名；原汇编保留RVA、file offset和bytes，项目Python源码另列。

| 新recipe | 整图记录 | selected记录 | value字节 | saved变化字节 |
| --- | --- | --- | --- | --- |
{shape_table}

## 原DWORD来源独立审计仅截至Phase39

新增纯只读`audit_origin(raw, pe)`核对Phase36–39四份固定validation/validator指纹与全部相关输出/helper/dependency，独立旧validator数学公式核对原流解码，不调用producer decoder验证自己。[完整origin-audit.json](../../artifacts/game-research/core-loader-init/origin-audit.json)保留{len(origin['direct_origin_and_consumer_records'])}条来源/直接消费者、{origin['source_instruction_records_checked']}条原位指令记录、{origin['file_backed_source_read_records_checked']}个原流读取记录及完整证据文件闭包；这些历史记录不计本批自然步骤或新地址。

0x0f7038d0首次在Phase36 step84由原RVA0x123fcb3e/file0xbf3e的`ec92d511`以DWORD解码产生，4B写S−1612，同时低32位XOR更新滚动key；它并非从.vmp0读取的内容。step85把4B值存F+0，step87另写DWORD0到F+4，后续两次frame-DWORD复制供NAND32和ADD32。到Phase39，NAND32(v,v)得到0xf08fc72f，再ADD32加0，最后把保存区地址S−1612压栈，仍没有v+B或以v访问映像的证据。完整旧链和原始handler见[init-origin](reference/index.html#entry=init-origin)。

origin审计中的“截至Phase39未与B相加”不扩大为所有后续模块的全局结论；本阶段新数据效果单独核验，见后两节。将v仅按RVA映射落在无raw的.vmp0，仍不能证明实际映像访问。

## RSI ADD64证明了加载后地址表达式，随后只S内运输

新0x197e8af8完整42条/142B按实际操作数Δ与QWORD字面0x18f6de625相加，结果可严格改写为`B+0x0f6de625`，其中`B=0x180000000+DIR64_load_delta`。这与R10的0x0f7038d0是不同数值和不同来源。地址表达式在标准加载、正常完成、flat64/不回绕等既有条件下成立，不是取得了实机B数值。

两RSI路径均把结果存S+64、flags存S+56，然后step2将8B地址表达式运输到F+192=S−256；没有将它提交为间接映像读写。原ADD→结果MOV→PUSHFQ之间无flags破坏。后MOVSX RDX,SP没有采集宿主SP；16位SHLD编码0x34的masked count20大于16，未定义目的只属于死scratch，最终MOV EDX完全覆盖，再进入已审原DWORD decoder。key高32位在PUSH/低DWORD XOR/POP中保持。完整原图、guards和数据项见[init-rsi](reference/index.html#entry=init-rsi)与[init-pointer](reference/index.html#entry=init-pointer)。

新0x1983c55c cursor整图78条、taken39条，把旧S+64地址写S+56，saved64→56，JA几何差184B。它取的是游标地址，不是S+64中的值。false arm的39条没有启用或提交修复；保存后的R8 scratch和SP/旋转/BTS不改变栈上key，POP完整恢复。

## R10 SS DWORD读取与NAND32恢复原字面量

新0x198a6116固定40条/133B先从S−1620取完整8B指针S−1612，再以原`36 8b 29`即SS:[RCX]只读4B 0xf08fc72f。saved推进4到S−1616，仅写4B；旧指针低4字节与目的高邻居保持各自真实范围，不能将EBP零扩展误写为8B。RCX的XADD/ADC/SAL都发生在唯一间接读取之后，结果和flags没有新的内存/控制消费者，最终MOV ECX全覆盖后才解码。未知指针或缺失4B源字节必须停止。

新0x1986d61f NAND32原图88条、taken54条，两个输入0xf08fc72f经NOT/OR恢复0x0f7038d0。saved−1616→−1620，8B flags写new、4B结果写new+8=S−1612，JA差172B；本次SF=0，与前阶段0xf08fc72f的SF=1不同。CF/OF=0、ZF=0、PF=0、AF未定义，完整系统flags仍未知。原MOVZX等不破坏OR flags直至PUSHFQ；之后的scratch和key暂存按完整guard单独核对，false arm未启用。

随后自然step3把恢复出的DWORD写回F+0，step5把DWORD0写F+4，仍是S内保存。之后路径运输旧ADD32 flags、执行NAND64/NOR64与0xfffffffffffff7ea掩码，最后经S−1624指针取8B逻辑结果；它消费的是flags表达式，并非把恢复出的DWORD加B或读取.vmp0。全部19步、两种宽度、原位proof与精确后继见[init-read32](reference/index.html#entry=init-read32)。

## 人工控制与自然数学环境分别验收

自然{validation['base_sample_attempts']}个数学环境尝试接受{validation['accepted_mathematical_samples']}、因读前已知字节别名不相容拒绝{validation['alias_incompatible_samples_rejected']}，共{validation['ordered_event_sample_checks']}个数学事件；{validation['formula_boundary_cases']}项decoder公式检查另列。这不是实际U/V取值或其空间穷举。{len(validation['shape_negative_fixtures'])}个shape负例是真实recognizer拒绝，{len(validation['schema_negative_fixtures'])}个schema负例由独立schema检查拒绝，{len(validation['output_oracle_negative_fixtures'])}个损坏输出只由oracle拒绝，不混称producer拒绝。

三read控制包括一个人工单事件成功，以及缺指针、缺源字节两次0事件失败。两geometry控制分别令新RSI cursor和R10 NAND32的new saved恰等于F+320，F保持16字节对齐，JA false、未审修复停止且0提交。五个控制并非全都失败，也不计自然35步；四次失败的state/mode/memory/definitions完全保留。成功样例另以16个数学环境检查1步与完整状态，不加入自然{validation['ordered_event_sample_checks']}数学事件。

完整人工case（summary与原handler链接亦在六条sources中）：

{control_links}

## 开发接口和复现

| 本项目接口 | 作用 | 边界 |
| --- | --- | --- |
| recognize_rsi_add / rsi_add_specs | 新42条RSI ADD64 | 完整profile/原flags区间，SP/超宽SHLD死值不求值 |
| recognize_read / read_specs / read_dispatch | 新40条SS保存区DWORD读取 | 完整8B S指针与全部4B源字节必需 |
| recognize_rsi_cursor / cursor_specs | 新78条图的39条taken路径 | 只压旧游标地址，false修复禁用 |
| recognize_nand32 / nand_specs | 新88条图的54条taken路径 | 4B结果与8B flags分开，真实JA才提交 |
| audit_origin(raw, pe) | 固定Phase36–39来源链审核 | 历史11记录、原流/数学/字节/哈希分开，非新自然执行 |
| validate_loader_init | 自然事件、公式、闭包及独立controls | 来源JSON、synthetic和自然分账 |

新项目源码：

{source_links}

最终validator SHA256 `{validation['validator_sha256']}`，validation SHA256 `{validation_sha}`；{len(validation['outputs_sha256'])}份输出纳入闭包。完整标量如下，结构化audit见[validation](../../artifacts/game-research/core-loader-init/validation.json)：

```json
{json.dumps(scalar, ensure_ascii=False, indent=2)}
```

复现顺序为`loader_init_probe.py`→`validate_loader_init.py`→`build_loader_init_reference.py --validator-sha256 <明确冻结SHA> --validation-sha256 <明确冻结SHA>`。builder只读取既有passed证据，原始汇编、完整proof、项目源码与相关case均可追溯；生成报告不等于页面交互验收。

## 后继与剩余目标

两RSI自然终态停0x19875f3b，R10停0x197f31f3；完整状态/条件/拒绝原因与未提交原图见[init-next](reference/index.html#entry=init-next)。即使两RSI数值state相同，完整U条件、memory和definitions继续分别保存。本批仍属于DLL初始化与通知链，完整映像/metadata、方法注册、出刀/闪避/振刀执行函数、准确窗口及实机FPS/触发速度收益尚未恢复或验证。
'''


if __name__ == '__main__':
    main()
