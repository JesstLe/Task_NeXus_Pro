"""Publish nonzero-U callback boundaries and three remaining named-effect traces."""
from pathlib import Path
import json

from build_dword_read_reference import read,sha,block,source,evidence,assembly

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-loader-callbacks'
FIX=ROOT/'artifacts/game-research/core-loader-callbacks-fixtures'
DOC=ROOT/'docs/performance'


def chunks(rows,label):
    result=[];batch=[]
    for row in rows:
        if batch and len(block(batch+[row],label)['content'])>180000:
            result.append(block(batch,f'{label}，第{len(result)+1}组'));batch=[]
        batch.append(row)
        assert len(block(batch,label)['content'])<=200000,'One record needs a documented excerpt'
    if batch:result.append(block(batch,f'{label}，第{len(result)+1}组'))
    return result


def url(path,base='../../../'):
    return base+str(path).replace('\\','/')


def trace_index(case):
    return [{k:r[k] for k in ('step','recipe','named_operation','operand_bytes','value_bytes',
        'input_state','handler_file','handler_sha256','source_reads','value_reads','result','output_state','branch_condition')}
        for r in case['steps']]


def main():
    s,v,p,n=[read(OUT/name) for name in ('summary.json','validation.json','partition.json','callback-boundaries.json')]
    fixture_summary=read(FIX/'summary.json')
    fixtures=[read(ROOT/m['path']) for m in fixture_summary['cases']]
    fixture_views=[{'id':c['id'],'mode':c['mode'],'condition':c['condition'],
        'initial_state':c['initial']['state'],'steps':c['steps'],'frontier':c['frontier'],
        'final_memory_equals_initial_memory':c['final_memory']==c['initial']['memory'],
        'full_case_file':m['path'],'full_case_sha256':m['sha256'],
        'excerpt_limits':'Full initial/final memory and inherited definitions remain in the linked complete case; this excerpt retains state, all submitted effects, and the full stopped candidate.'}
        for c,m in zip(fixtures,fixture_summary['cases'])]
    assert v['passed'] and v['validator_sha256']==sha(TOOLS/'validate_loader_callbacks.py')
    for item in s['helper_hashes']+s['dependencies']+v['independent_helpers']:
        assert sha(ROOT/item['path'])==item['sha256'],item['path']
    for path,digest in v['outputs_sha256'].items():assert sha(ROOT/path)==digest,path
    assert sha(OUT/'callback-boundaries.json')==p['callback_boundary_report_sha256']
    assert sha(ROOT/p['prior_native_boundary_report_file'])==p['prior_native_boundary_report_sha256']
    cases=[read(ROOT/m['path']) for m in s['cases']];by_id={c['id']:c for c in cases}
    reused,rsi,attach=[by_id[x] for x in ('dll-0-unonzero-vne1','dll-0-uzero','dll-1')]
    assert len(cases)==3 and len(n['reports'])==2
    assert [len(c['steps']) for c in (reused,rsi,attach)]==[63,2,1]
    assert len(fixtures)==2 and sorted(len(c['steps']) for c in fixtures)==[0,1]
    assert (p['new_callback_return_boundaries'],p['carried_native_handoff_boundaries'],p['carried_return_partitions'],p['source_switch_instances'])==(2,3,2,1)
    assert all(r['additional_named_steps']==0 and r['return_target_observed'] is False for r in n['reports'])
    assert all(c['initial']['refinement_audit']['new_predicate_replacements']==0 for c in cases)
    graph=lambda row:read(ROOT/row['handler_file'])['graph']
    links=lambda *items:[{'label':a,'target':b} for a,b in items]
    callback=n['reports'][0];proof=callback['proof'];cursor=rsi['steps'][0];dword=attach['steps'][0]
    assert cursor['recipe']=='rsi_saved_cursor_push_v1' and cursor['named_operation']=='cursor'
    assert dword['named_operation']=='frame' and dword['value_bytes']==4 and dword['operand_bytes']==1
    source_switch=reused['initial']['source_switch'];count=s['total_conditional_step_instances']
    original={**s['source'],'detail':'原DLL只读，固定原生边界与具名效果均为条件静态审查；未执行原生RET、游戏或任意原生解释器。'}
    common={'module':'非零U返回与混合宽度续流','sources':[
        {'title':'第三十七阶段报告','url':'../core-loader-callbacks.md'},
        {'title':'三条具名效果续流','url':'../../../artifacts/game-research/core-loader-callbacks/summary.json'},
        {'title':'完整父域与沿用边界','url':'../../../artifacts/game-research/core-loader-callbacks/partition.json'},
        {'title':'两条新callback边界','url':'../../../artifacts/game-research/core-loader-callbacks/callback-boundaries.json'},
        {'title':'独立验收','url':'../../../artifacts/game-research/core-loader-callbacks/validation.json'},
        {'title':'两个人工DWORD几何边界','url':'../../../artifacts/game-research/core-loader-callbacks-fixtures/summary.json'},
        *[{'title':'完整人工几何：'+m['id'],'url':url(m['path'])} for m in fixture_summary['cases']],
        {'title':'沿用三条原生交接','url':url(p['prior_native_boundary_report_file'])},
        *[{'title':'完整case：'+c['id'],'url':url(m['path'])} for c,m in zip(cases,s['cases'])],
        *[{'title':'完整非零U边界：'+r['id'],'url':url(r['handler_file'])} for r in n['reports']],
        *[{'title':'沿用原返回：'+r['id'],'url':url(r['return_report_file'])} for r in p['carried_returns']]]}
    counts={k:x for k,x in v.items() if isinstance(x,(bool,int,float,str))}
    negative_counts={k:len(x) for k,x in v.items() if k.endswith('negative_fixtures') and isinstance(x,list)}
    counts['negative_fixture_groups']=negative_counts;counts['total_negative_fixtures']=sum(negative_counts.values())
    domain={k:x for k,x in p.items() if k!='carried_native_boundaries'}
    inherited=[{'id':c['id'],'condition':c['condition'],'audit':c['initial']['refinement_audit'],'parent_file':c['initial']['parent_file'],'parent_sha256':c['initial']['parent_sha256']} for c in cases]
    carried_native=[{k:r[k] for k in ('id','parent_file','parent_sha256','handler_file','handler_sha256','target_mapping','additional_named_steps','target_execution_observed')} for r in p['carried_native_boundaries']]
    entries=[
      {**common,'id':'callbacks-scope','title':f'非零U返回与续流：3活动状态、{count}具名步骤',
       'kind':'research_map','status':'observed',
       'summary':f'五个父活动状态分为三条续流和两条新的非零U callback审计；三条旧原生交接与两条旧返回另列。具名效果{count}步，1次复用源前缀及新/旧边界均不并入步数。原V条件、定义和读取前别名保留，没有新收窄。',
       'code':[block({k:x for k,x in s.items() if k not in ('cases','helper_hashes','dependencies')},'本批具名效果与精确计数'),
               block(counts,'集中验收计数及各组拒绝样例'),block(domain,'五父活动状态与旧边界完整分账'),
               block(carried_native,'三条原生交接沿用原文件与哈希'),block(inherited,'三活动条件/定义/读前别名继承且new_predicate_replacements=0'),
               source('loader_callbacks_model.py','本项目固定规则聚合'),source('loader_callbacks_probe.py','新上下文审查与旧源prefix复用')],
       'evidence':[original,evidence(OUT/'validation.json','父闭包、原字节、独立公式、保存区字节、callback矩阵与条件继承')],
       'relations':links(('上一精确终态','exit-next'),('非零U callback','callbacks-return'),('复用源前缀','callbacks-source'),
                         ('新RSI游标push','callbacks-rsi'),('DWORD帧push','callbacks-dword'),('下一边界','callbacks-next')),
       'unknowns':['步骤/原指令地址/数学样例不是恢复的方法数或实机执行次数。','完整映像、metadata、方法注册与攻击/闪避/振刀窗口仍缺。']},
      {**common,'id':'callbacks-return','title':'通知2/3且U!=0：38指令返回尾的新条件审查',
       'kind':'algorithm_reconstruction','status':'inferred',
       'summary':'固定38条尾部从S+24弹出15GPR与flags，RET消费S+152=entry_RSP，条件post-RSP=S+160。RAX恢复U!=0快照但低32位BOOL未知；flags来自本批父ADD64及回填，RET槽内容仍未知。新条件审查不能借旧U==0结论。',
       'code':[assembly(graph(callback),'原38条MOV RSP/R8、POPs、POPFQ与RET'),
               *chunks(n['reports'],'通知2和3各自完整恢复矩阵、flags定义与未知RET槽'),
               source('loader_callbacks_return_model.py','本项目独立非零U上下文审查，不放宽旧U==0 guard')],
       'evidence':[original,evidence(OUT/'callback-boundaries.json','每case各自寄存器/flags来源、最后写保护及原返回槽')],
       'relations':links(('旧U==0审查','loader-masks-return'),('三条另类构造目标交接','exit-native'),('原U读取快照','follow-external-snapshot'),('下一缺口','callbacks-next')),
       'unknowns':['U64!=0不能推出EAX!=0或DLL BOOL为TRUE，未取得具体U。','返回槽S+152未知；没有证明原caller地址得到恢复或实际返回成功。','POPFQ不是原入口完整RFLAGS，权限/保留位与正常完成条件分别保留。']},
      {**common,'id':'callbacks-source','title':'通知0/V!=1复用38条RDI→R10倒读源前缀',
       'kind':'algorithm_reconstruction','status':'inferred',
       'summary':'重遇0x197f732b后以当前父状态证明S−80指针与raw-zero DIR64；从原RVA0x1545c602读取93a4b346，切R10倒向源/R9保存/RDI key/RSI目标。原profile相同，U/V条件和保存值来源继续独立，不把重复RVA称为循环。',
       'code':[assembly(graph(source_switch),'复用原38指令源交接profile'),block(source_switch,'当前父指针、DIR64、源字节与F−8 key前后值'),
               *chunks(trace_index(reused),'当前通知0/V!=1完整具名步骤索引；完整effects见case链接'),
               source('loader_resume_switch_model.py','冻结旧profile与纯整数decoder，原样复用')],
       'evidence':[original,evidence(OUT/'validation.json','旧profile逐字节等同、当前指针证明、key高位与后继布局')],
       'relations':links(('旧U==0源实例','loader-resume-source'),('此前逐通知选源','exit-refine'),('当前范围','callbacks-scope'),('下一终态','callbacks-next')),
       'unknowns':['本批1次固定前缀另计，不能重复加到具名步数。','相同source/root不能替代完整条件与状态等同证明。','该布局还没有映射到玩法业务方法或判定窗口。']},
      {**common,'id':'callbacks-rsi','title':'RSI游标push：保存旧S+64地址与BSF死值边界',
       'kind':'algorithm_reconstruction','status':'inferred',
       'summary':f'首个新cursor-push令saved64→56，写8B旧S+64地址，不解引用该地址内容。原DWORDb769b0d7解到0x19880cef；PUSH/POP R8间的BSF R8W,R11W保持为条件未定义scratch，几何只提交JA taken。RSI本批继续{len(rsi["steps"])}步。',
       'code':[assembly(graph(cursor),'原72行双分支图，具名效果只使用已审taken路径'),block(cursor,'首步旧游标地址、原DWORD、保存写入及JA几何'),
               block(read(ROOT/cursor['handler_file'])['recognition']['conditional_undefined_scratch_results'],'BSF/保存key/POP全覆盖与flags重写边界'),
               *chunks(rsi['steps'],'本批完整RSI具名效果'),
               source('loader_callbacks_rsi_model.py','本项目显式RSI游标push，false-arm修复禁用')],
       'evidence':[original,evidence(OUT/'validation.json','旧游标地址而非内容、具名写入宽度、独立decoder及BSF隔离')],
       'relations':links(('既有RSI四类效果','exit-rsi'),('早期R10倒读游标push','handoff-next'),('当前下一边界','callbacks-next')),
       'unknowns':['BSF源为目标寄存器低16位；没有为它补具体值或假设总非零。','候选图含false-arm copy不代表当前样例提交了修复。','保存地址、offset和步数没有时间/游戏帧单位。']},
      {**common,'id':'callbacks-dword','title':'attach DWORD帧push：4B值、1B偏移与邻接字节分别保留',
       'kind':'algorithm_reconstruction','status':'inferred',
       'summary':f'新帧规则从1B编码偏移定位4B帧值，只令saved−1612→−1616并写4B；4B分发与低8/低32 key更新分别核验。图中未提交的false arm不计为copy。attach本批继续{len(attach["steps"])}步。',
       'code':[assembly(graph(dword),'新DWORD帧push原99行图；具名效果仅取65行taken路径'),block(dword,'首个完整4B效果、被覆盖值、编码流与几何'),
               *chunks(fixture_views,'人工几何核心审计摘录：1步/0步分开；完整memory与definitions见各case链接'),
               *chunks(trace_index(attach),'attach所有具名效果索引；完整字节/definitions见case链接'),
               source('loader_callbacks_dword_model.py','本项目DWORD帧读取/4B保存与decoder合同'),
               source('loader_callbacks_engine.py','本项目新引擎：frame预判几何与实际value_bytes一致')],
       'evidence':[original,evidence(OUT/'validation.json','严格4B取值/覆盖、目的非重叠邻接与源F..F+7保持、key位宽及原SIB/地址编码')],
       'relations':links(('此前DWORD帧缺口','exit-next'),('原DWORD运输宽度','layout-chain-width-anchor'),('当前下一边界','callbacks-next')),
       'unknowns':['不能把DWORD写扩大成QWORD，也不能把相邻未知字节补零。','保存区数值仍是条件符号来源，未解释成玩法开关或窗口。','没有新增实机游戏FPS或端到端输入延迟证据。']},
      {**common,'id':'callbacks-next','title':'三活动状态的精确终态及七条单列新旧边界',
       'kind':'research_map','status':'unknown',
       'summary':'R10倒读停0x19868617的已审RSI源前缀候选，RSI停0x198569b3的新ADD64候选，attach停0x198b9ba6的新DWORD帧push候选。两条新callback、三条原生交接和两条旧返回另列；下一效果未提交。',
       'code':[*chunks([{'id':c['id'],'condition':c['condition'],'mode':c['mode'],'constraints':c['constraints'],'frontier':c['frontier']} for c in cases],'三个完整条件终态'),
               *[assembly(graph(c['frontier']),'下一候选未提交 '+c['id']) for c in cases],
               block([{'id':r['id'],'proof_limits':r['proof']['limits'],'additional_named_steps':r['additional_named_steps']} for r in n['reports']],'两条新callback边界'),
               block(carried_native,'沿用三条已定位但缺raw的目标'),block(p['carried_returns'],'沿用两条旧返回及原哈希'),
               source('validate_loader_callbacks.py','独立原位/公式/混合宽度/别名与新callback核验')],
       'evidence':[original,evidence(OUT/'summary.json','三个终态及原图'),evidence(OUT/'partition.json','父域与所有边界分账')],
       'relations':links(('本批范围','callbacks-scope'),('新callback完整矩阵','callbacks-return'),('已定位但缺raw的原生目标','exit-native'),('完整链缺口','chain-coverage'),('玩法窗口缺口','combat-window-evidence-gap')),
       'unknowns':['原生恢复尾部的数学审查不能证明已获得目标体、metadata或完整源码。','没有执行DLL/游戏、读取实际U/V或服务端代码。','玩法执行函数及攻击/闪避/振刀准确窗口仍未恢复。']}
    ]
    for entry in entries:
        for code in entry['code']:assert len(code['content'])<=200000,(entry['id'],code['label'])
    (DOC/'reference/entries-core-loader-callbacks.json').write_text(json.dumps(entries,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    table='\n'.join(f"| [{c['id']}]({url(m['path'],'../../')}) | {len(c['steps'])} | {c['mode']} | {c['frontier']['reason']} | {c['frontier']['state']['handler_rva']} | {c['frontier']['state']['source_cursor_rva']} | {c['frontier']['state']['rolling_key_hex']} | {c['frontier']['state']['saved_cursor_offset_from_S']} / {c['frontier']['state']['frame_offset_from_S']} |" for c,m in zip(cases,s['cases']))
    pop_table='\n'.join(f"| {row['register']} | {row['offset_from_S']} | {row['instruction']['rva']} | {row['value']['symbol']} |" for row in proof['pop_reads'])
    report=f'''# 非零U callback边界、RSI游标与DWORD帧续流

第三十七阶段，2026-10-24。三条活动状态共{count}个具名步骤：通知0/V!=1的R10倒读{len(reused['steps'])}步、RSI{len(rsi['steps'])}步、attach{len(attach['steps'])}步。另两条新的非零U callback边界、三条旧原生映像交接、两条旧返回与1次复用38指令源前缀分别记账。原GameAssembly.dll SHA256 `{s['source']['sha256']}`，原游戏目录只读。

## 非零U条件下重新审查38指令callback尾

通知2/3且U!=0、V!=1的两条父状态到达0x198be7f7。旧模块只接受U==0，因此本批在新helper中分别审查这两组条件，未放宽旧guard。固定38条尾部MOV RSP,R8令原生栈指向S+24，15个GPR与一份flags消费S+24..151；RET@0x1980622b消费S+152=entry_RSP，正常完成条件下post-RSP=S+160。返回槽内容仍未知。

下表为通知2的完整恢复顺序；通知3使用自己的memory/通知及flags定义单独核验，不能从另一case复制值。

| 目的家族 | S相对源槽，byte | 原POP RVA | 保存值来源标签，非实测值 |
| --- | --- | --- | --- |
{pop_table}

RAX来自原U快照，条件为U64!=0，实际值未取得；这不等于EAX!=0，也不代表DLL BOOL为TRUE。独立数学环境中有{v['nonzero_U_with_zero_low32_examples']}个U64非零但低32位为零的反例，它们不是取得的游戏数值。POPFQ来源为父阶段索引30的ADD64(S+80,0x40) flags，经索引48回填到保存槽；它不是原入口完整RFLAGS。各家族最后写、算术flags与权限/保留位限制分开处理，BSWAP BP的未定义scratch由POP RBP完整覆盖。原图、完整矩阵、flags定义与RET槽见[callback参考](reference/index.html#entry=callbacks-return)。

这两条是新的条件静态边界审查，不增加具名步数；没有观测实际返回，也没有取得原caller具体地址。它们与此前三条目标明确为B+RVA0x96a854但目标无原文件字节的原生交接不同，所有边界继续分别保存。

## 同一源前缀在不同完整状态下复用

通知0/V!=1重遇原0x197f732b的38条RDI→R10倒读前缀。本批按当前S−80值0x19545c606+Δ及raw-zero DIR64字段RVA0x197c5582重新核对，从RVA0x1545c602/file0x306ba02读原DWORD93a4b346，解到0x1988dfcf/key0x195494c38；saved推进8B，JMP RSI在F−8留下key。

输出合同仍为R10倒向编码源、R9保存游标、RDI key、RSI目标。旧profile和纯公式原样复用，但当前U!=0/V!=1条件、原flags、外部读取定义和读前别名全部保留。相同RVA及编码流不是完整状态等同或循环证明。完整当前父证据与后继见[源前缀参考](reference/index.html#entry=callbacks-source)。

## RSI游标push与BSF隔离

新0x19853328规则先复制旧RDI，再令RDI减8并写入旧保存游标地址；当前saved64→56写S+64地址，没有解引用该地址内容。原DWORD位于RVA0x18e594d4/file0x6a688d4，字节b769b0d7，解码delta186823到0x19880cef/key0xe87d0932。随后只提交一个已有RSI常量效果，本批RSI共{len(rsi['steps'])}步。

BSF R8W,R11W@0x198c4eaa发生在PUSH/POP R8之间，保存key的DWORD栈XOR已在BSF之前完成；POP全覆盖scratch。其目的在R11W==0时未定义，本项目不求具体值，也不假设该源总非零。ADD目标及后续CMP重新建立各自flags；几何JA只提交已证明taken路径，false-arm修复继续禁用。原72行候选与所选路径分别保留，见[RSI参考](reference/index.html#entry=callbacks-rsi)。

新的RSI游标push在16个活动数学样例中按cursor通用效果核验；validation中`new_classic_cursor_push_checks=15`指本批复用的旧R10倒读游标，不能当成新的RSI样例数。

## DWORD帧push保留4B边界

attach新0x198aec5e规则先解1B帧偏移，从F+offset只取4B值，再令保存游标减4并写4B。当前saved−1612→−1616，JA比较差为176B；新4B效果不能套用旧QWORD帧push，也不允许把相邻字节补零。编码流正向推进1B偏移及4B分发，key的低8/低32更新与高位保持分别核验。

目的区new−4..−1及new+4..+7的非重叠邻接由完整shadow equality保持，高邻居另有自然16次和人工true16次显式核对。源只明确F..F+7前后保持；F−4..−1与原生F−8残留写重叠，会合法改变，不能泛称源的所有邻居都保持。

原候选图含未选false arm，其copy不计为本次提交效果。attach本批共{len(attach['steps'])}步；精确首步源/目的、被覆盖值、邻接字节及后继见[DWORD参考](reference/index.html#entry=callbacks-dword)。

新增`loader_callbacks_engine.py`保持旧引擎冻结，将frame预判的saved推进与实际`value_bytes`一致。F=S−2112时frame limit为S−1792：人工saved−1786只减4得到−1790，差2，JA taken；若错减8就会误选false。另一个人工saved−1788减4恰好相等，ZF1、JA false；因本模块未审该修复路径，0个效果提交并保留原state，停止为`stage_frame_repair_not_reviewed`。未提交candidate中的新F−2176没有应用；实际F仍−2112，memory保持原样。

这两个人工样例分别提交1步和0步，只验证几何边界，不能并入自然{count}步或游戏执行次数。完整样例和未提交candidate见[人工几何记录](../../artifacts/game-research/core-loader-callbacks-fixtures/summary.json)。

## 完整继承与精确终态

本批没有新V分区或predicate收窄。三个活动状态的condition、已有symbol definitions及V读取前已知字节约束原样继承；两条新callback审查也保持各自原条件。五个父活动状态没有丢失，三条旧原生交接和两条旧返回以原文件/哈希沿用。

| 完整case | 步骤 | mode | 停止原因 | 下一RVA | 源RVA | key | saved / F相对S，byte |
| --- | --- | --- | --- | --- | --- | --- | --- |
{table}

下一候选原图与拒绝原因均保存在[终态参考](reference/index.html#entry=callbacks-next)；未把候选效果或未知目标提前视为已恢复代码。原地址、byte偏移、具名步数均不是时间窗口或游戏帧数。

- 通知0/V!=1停0x19868617，原图为此前42条RSI源交接；本批只到该候选，尚未按当前U/V及保存值重新提交前缀。
- RSI停0x198569b3，出现新的39条ADD64候选。它与原规则要求的scratch/checkpoint不同；没有因算术外形相似就提交flags或后继效果。
- attach停0x198b9ba6，原102行图包含DWORD帧读取及保存：MOV EAX,[RSP+R8]、SUB R9,4、MOV DWORD[R9],EAX。新整图不满足本批固定profile，未提前扩推或执行false-arm copy。

## 开发接口与验收

| 本项目接口 | 作用 | 边界 |
| --- | --- | --- |
| review_return(graph,case) | 通知2/3、U!=0的新上下文恢复矩阵及flags/RET槽审查 | 原U==0 helper冻结；U64/EAX/BOOL分别保留 |
| recognize_rsi_cursor / cursor_specs | RSI保存旧游标地址、倒向4B分发及JA合同 | 没有游标内容读取；BSF死值和false-arm边界明确 |
| recognize_dword_frame / dword_specs | 1B偏移、4B帧读取/保存与独立decoder | 原99行图中65行taken路径，不扩大写宽或清相邻字节 |
| prepare_cases / run_stage | 5父状态→3活动+2callback，旧5边界另列 | 不新增V分区或refinement，不执行原生代码 |
| validate_loader_callbacks | 原字节/整数公式/字节别名与新callback独立核验 | 数学环境不是取得实机U/V，完整哈希闭包必需 |

这些函数和recipe名称属于本项目研究工具，不是原游戏函数名或完整源码。复现顺序为`loader_callbacks_probe.py`、`validate_loader_callbacks.py`、`build_loader_callbacks_reference.py`；之后由主线程重建并验收离线页面。

最终validator SHA256 `{v['validator_sha256']}`。本批{v['base_sample_attempts']}个基环境尝试接受{v['accepted_mathematical_samples']}（活动{v['active_accepted_samples']}、callback{v['native_accepted_samples']}），拒绝{v['alias_incompatible_samples_rejected']}个已知别名冲突样例；它们不是U/V穷举。人工几何{v['synthetic_geometry_samples']}个数学样例另计：16个true各提交1步，16个false各提交0步，不混入自然{count}步或上述基环境。

{v['conditional_step_checks']}个影子步骤、{v['native_pop_value_checks']}个callback弹出值及{v['formula_boundary_cases']}个公式检查通过；{v['callback_metadata_adjustments']}处CQO/CDQ等隐式定义修正单列。各组拒绝样例计数为`{json.dumps(negative_counts,ensure_ascii=False)}`，总计{counts['total_negative_fixtures']}。完整混合宽度/邻接字节、数学接受/拒绝、原生矩阵及哈希闭包见[validation](../../artifacts/game-research/core-loader-callbacks/validation.json)，页面验收见[实现记录](core-loader-callbacks-progress.md)。

完整映像/metadata、方法注册、玩法执行函数及攻击/闪避/振刀准确判定窗口仍缺；没有执行游戏/DLL、取得服务端代码或验证实机性能/输入延迟收益。
'''
    (DOC/'core-loader-callbacks.md').write_text(report,encoding='utf-8')
    print(json.dumps({'entries':6,'active_cases':3,'named_steps':count,'new_callback_boundaries':2,
        'carried_native_boundaries':3,'carried_returns':2,'source_prefix_instances':1,
        'report':'docs/performance/core-loader-callbacks.md'},ensure_ascii=False))


if __name__=='__main__':main()
