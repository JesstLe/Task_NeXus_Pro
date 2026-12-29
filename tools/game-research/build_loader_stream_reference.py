"""Publish finite ordered loader events without mixing ancestor replay into progress."""
from pathlib import Path
import json

from build_dword_read_reference import read,sha,block,source,evidence,assembly
from loader_stream_switch_model import switch_specs

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-loader-streams'
REPLAY=ROOT/'artifacts/game-research/core-loader-streams-replay'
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


def ordered_index(case):
    """The event references define order; steps alone do not contain handoffs."""
    records=[]
    for index,event in enumerate(case['events']):
        assert event['event_index']==index
        assert event['kind'] in ('named_effect','source_handoff')
        row=case['steps' if event['kind']=='named_effect' else 'source_handoffs'][event['index']]
        records.append({'event':event,**{k:row[k] for k in ('recipe','input_state','output_state','handler_file','handler_sha256')},
            'source_reads':row.get('source_reads',[row['source_read']] if 'source_read' in row else []),
            'result':row['result']})
    return records


def main():
    s,v,p=read(OUT/'summary.json'),read(OUT/'validation.json'),read(OUT/'partition.json')
    rs=read(REPLAY/'summary.json')
    assert v['passed'] and v['validator_sha256']==sha(TOOLS/'validate_loader_stream.py')
    for summary in (s,rs):
        for item in summary['helper_hashes']+summary['dependencies']+v['independent_helpers']:
            assert sha(ROOT/item['path'])==item['sha256'],item['path']
    for path,digest in v['outputs_sha256'].items():assert sha(ROOT/path)==digest,path
    cases=[read(ROOT/m['path']) for m in s['cases']]
    replay=read(ROOT/rs['cases'][0]['path'])
    by_id={c['id']:c for c in cases};changed,rsi,attach=[by_id[x] for x in ('dll-0-unonzero-vne1','dll-0-uzero','dll-1')]
    assert s['schema']==rs['schema']==2 and len(cases)==3 and len(rs['cases'])==1
    assert (s['total_conditional_step_instances'],s['fixed_source_handoff_instances'],s['ordered_event_instances'])==(34,1,35)
    assert (len(replay['steps']),len(replay['source_handoffs']),len(replay['events']))==(93,2,95)
    assert [len(c['events']) for c in cases]==[31,3,1]
    assert replay['initial']['refinement_audit']['verified_ancestor_replay_only'] is True
    registry={name:{k:x for k,x in spec.items() if k!='decode'} for name,spec in switch_specs().items()}
    assert len(registry)==5
    graph=lambda row:read(ROOT/row['handler_file'])['graph']
    links=lambda *items:[{'label':a,'target':b} for a,b in items]
    add=next(row for row in rsi['steps'] if row['recipe']=='stream_rsi_add64_v1')
    dword=attach['steps'][0];assert dword['recipe']=='stream_r10_frame_dword_v1'
    handoff=changed['source_handoffs'][0]
    original={**s['source'],'detail':'原DLL只读；schema2只串联固定profile与具名效果，不执行原生指令、DLL、游戏或进程访问。'}
    carried=[]
    for category,key in (('callback','carried_callback_boundaries'),('native','carried_native_boundaries'),('old_return','carried_returns')):
        for row in p[key]:
            file_key,hash_key=('return_report_file','return_report_sha256') if category=='old_return' else ('handler_file','handler_sha256')
            carried.append({'category':category,'id':row['id'],'path':row[file_key],'sha256':row[hash_key],
                'additional_named_steps':row['additional_named_steps']})
    assert len(carried)==7
    common={'module':'有限换流与有序事件','sources':[
        {'title':'第三十八阶段报告','url':'../core-loader-streams.md'},
        {'title':'自然35事件','url':'../../../artifacts/game-research/core-loader-streams/summary.json'},
        {'title':'独立验收','url':'../../../artifacts/game-research/core-loader-streams/validation.json'},
        {'title':'原7边界分账','url':'../../../artifacts/game-research/core-loader-streams/partition.json'},
        {'title':'历史祖先重投影，单独95事件','url':'../../../artifacts/game-research/core-loader-streams-replay/summary.json'},
        *[{'title':'完整自然case：'+c['id'],'url':url(m['path'])} for c,m in zip(cases,s['cases'])],
        {'title':'完整祖先重投影case','url':url(rs['cases'][0]['path'])},
        *[{'title':'沿用边界：'+row['category']+'/'+row['id'],'url':url(row['path'])} for row in carried]]}
    counts={k:x for k,x in v.items() if isinstance(x,(bool,int,float,str))}
    negatives={k:len(x) for k,x in v.items() if k.endswith('negative_fixtures') and isinstance(x,list)}
    controls=v['registry_controls']
    counts['top_level_schema_shape_negative_groups']=negatives
    counts['registry_real_rejection_fixtures']=len(controls['negative_fixtures'])
    counts['registry_oracle_only_corruption_fixtures']=len(controls['oracle_negative_fixtures'])
    controls_summary={k:x for k,x in controls.items() if k not in ('formula_controls','negative_fixtures','oracle_negative_fixtures','evidence_files','independent_helpers')}
    partition={k:x for k,x in p.items() if k not in ('carried_callback_boundaries','carried_native_boundaries','carried_returns')}
    entries=[
      {**common,'id':'stream-scope','title':'有序有限换流：自然35事件，祖先重投影95事件另列',
       'kind':'research_map','status':'observed',
       'summary':'三自然路径为34个普通具名步骤加1次固定源交接，35个有序事件；7条原边界只沿用哈希。已验证祖先另作93普通步骤加2交接的95事件重投影，不增加自然进展或实机执行次数。',
       'code':[block({k:x for k,x in s.items() if k not in ('cases','helper_hashes','dependencies')},'自然进展计数'),
               block({k:x for k,x in rs.items() if k not in ('cases','helper_hashes','dependencies')},'历史祖先重投影单列'),
               block(counts,'集中验收标量及各组拒绝样例'),block(partition,'三个活动父域不新增refinement'),block(carried,'七条旧边界只沿用文件/哈希'),
               source('loader_stream_model.py','本项目新两形状聚合'),source('loader_stream_probe.py','自然与已验证祖先重投影的分开准备')],
       'evidence':[original,evidence(OUT/'validation.json','事件顺序/路由/数学/原字节/失败原子性及全闭包')],
       'relations':links(('上一终态','callbacks-next'),('事件顺序','stream-events'),('有限路由注册','stream-registry'),('RSI ADD64','stream-rsi'),('DWORD变体','stream-dword'),('下一边界','stream-next')),
       'unknowns':['普通step、handoff和event是不同计数；95事件是祖先重投影而非新增自然恢复。','原地址和事件数不是游戏方法数；完整映像/metadata及玩法窗口仍缺。']},
      {**common,'id':'stream-events','title':'schema2：events定义顺序，源事件携带输入/输出mode',
       'kind':'methodology','status':'inferred',
       'summary':'events按event_index引用steps或source_handoffs；initial.mode是入口布局，case.mode和frontier.mode是终态布局。自然通知0路径先完成1次R10倒读→RSI倒读，再30普通步；祖先重投影两次交接之间有63普通步。',
       'code':[*chunks([{'id':c['id'],'initial_mode':c['initial_mode'],'final_mode':c['mode'],'events':c['events']} for c in cases],'三自然路径完整事件索引'),
               *chunks(ordered_index(changed),'自然换流路径：event引用及对应输入/输出状态'),
               *chunks(ordered_index(replay),'祖先重投影95事件索引及逐事件状态，单独记账'),
               source('loader_stream_engine.py','本项目总事件上限、模式变化和完整状态指纹')],
       'evidence':[original,evidence(OUT/'validation.json','逐事件模式/状态衔接、总事件bound与replay隔离')],
       'relations':links(('有限原子源交接','stream-registry'),('旧固定布局续流','callbacks-source'),('本批范围','stream-scope')),
       'unknowns':['事件链是条件静态投影，不是CPU原生执行记录。','相同RVA、同一算术终态或重复source不证明整个memory/definitions/条件相同。','历史重投影不增加恢复的原生profile数量。']},
      {**common,'id':'stream-registry','title':'五个固定源profile：精确(input mode,root)路由与失败不提交',
       'kind':'algorithm_reconstruction','status':'inferred',
       'summary':'注册表只有5个已审(input mode,原RVA)对，转交原helper并保持proof/hash/guards不变。指针、源DWORD、raw-zero DIR64、版本及下一合同全通过后才提交effects/state/mode/event；失败不推进，不推断任意寄存器重命名。',
       'code':[block(registry,'完整五路及冻结helper/hash/合同，decode仅为已审纯整数函数'),
               block(controls_summary,'注册表人工纯准备计数；不计自然事件或原生执行'),
               *chunks(controls['formula_controls'],'五个minimal synthetic纯准备，原source字节与人工S字典分开'),
               *chunks(controls['negative_fixtures'],'121项组件真实拒绝：95prepare、25registry、1dispatcher'),
               *chunks(controls['oracle_negative_fixtures'],'30项输出损坏仅由独立oracle拒绝，不称producer拒绝'),
               block(v['event_bound_controls'],'总event bound与失败0提交的两个独立integration控制'),
               assembly(graph(handoff),'本批自然R10倒读→RSI固定42指令'),block(handoff,'自然源事件的原指针/DIR64/DWORD/效果和模式前后'),
               *chunks(replay['source_handoffs'],'祖先重投影的两次源交接记录，非自然新增'),
               source('loader_stream_switch_model.py','本项目五项有限注册表，不新增native shape或解释器'),
               source('loader_stream_control_audit.py','本项目独立纯准备、原字段/公式、真实拒绝与oracle损坏控制')],
       'evidence':[original,evidence(OUT/'validation.json','五路逐字节同旧proof、错mode/字段/源映射与atomic失败核验')],
       'relations':links(('旧RDI→R10 profile','loader-resume-source'),('旧reverse两个profile','handoff-source'),('旧RSI源profile','exit-rsi'),('事件表示','stream-events')),
       'unknowns':['普通builtin source_reset仍在steps内，不因名称含source就另计source_handoff。','本批注册5路但自然只消费1次；注册数量不等于实际达到数量。','失败验证不允许把候选新memory/mode当作已提交状态。']},
      {**common,'id':'stream-rsi','title':'39条RSI ADD64变体：8+(S+64)=S+72，保存ADD flags',
       'kind':'algorithm_reconstruction','status':'inferred',
       'summary':'新0x198569b3固定39条/122B变体没有旧BSR，MOVSX RDX,CX scratch独立审查。当前代表实例从S+48读8、S+56读S+64地址，结果S+72写S+56，ADD flags写S+48；原DWORDb775bb39解到1985c008。',
       'code':[assembly(graph(add),'新39条原图与MOVSX scratch'),block(add,'代表自然U==0实例的完整ADD64值/flags/残留效果'),
               *chunks(rsi['steps'],'U==0自然三步完整效果'),
               source('loader_stream_rsi_model.py','本项目独立完整profile，核对纯decoder同链后复用')],
       'evidence':[original,evidence(OUT/'validation.json','ADD→PUSHFQ flags活跃区、源地址和值、精确写入及纯decoder')],
       'relations':links(('先前RSI ADD64缺口','callbacks-next'),('旧带BSR形状','exit-rsi'),('后继未知形状','stream-next')),
       'unknowns':['MOVSX不改flags，后来OR/ADC scratch在flags保存后；不把后续scratch flags替代已保存ADD64。','本项目stream_rsi_add64_v1不是原游戏函数名。','S+72是符号保存区地址，尚未解释为metadata字段或玩法参数。']},
      {**common,'id':'stream-dword','title':'新102行DWORD帧变体：68行taken路径，4B推进差172',
       'kind':'algorithm_reconstruction','status':'inferred',
       'summary':'新0x198b9ba6整图102行、taken68行；核对同decoder后复用，旧固定profile不放宽。代表值0x0f7038d0从F+0读4B，saved−1616→−1620，只覆盖4B；几何差172，1B偏移/4B分发/key位宽分别保留。',
       'code':[assembly(graph(dword),'原102行图，34行未选false arm单列'),block(dword,'自然DWORD一完整事件：源/目的/原字节与邻接字节边界'),
               source('loader_stream_dword_model.py','本项目新整图/所选路径固定profile与decoder编码同链核对')],
       'evidence':[original,evidence(OUT/'validation.json','4B源/覆盖、非重叠邻接、low8/low32 key及JA几何')],
       'relations':links(('先前65行DWORD变体','callbacks-dword'),('总事件语义','stream-events'),('下一常量候选','stream-next')),
       'unknowns':['原false arm没有因出现在候选图中而执行或提交copy。','源F−4..−1可能与native F−8残留写重叠，不泛称源所有邻接都保持。','DWORD值和byte偏移不是游戏时间或判定窗口。']},
      {**common,'id':'stream-next','title':'三自然终态与七条沿用边界：相同数值状态保留不同条件',
       'kind':'research_map','status':'unknown',
       'summary':'两RSI路径停0x1987678a的新45条ADD64候选，数字state相同但完整memory/定义/条件仍不同。attach停0x19896371的新NAND32候选；97行原图不能套64位NAND。7个旧边界仅沿用哈希，没有新原生返回审计。',
       'code':[*chunks([{'id':c['id'],'initial_mode':c['initial_mode'],'final_mode':c['mode'],'condition':c['condition'],'constraints':c['constraints'],'frontier':c['frontier']} for c in cases],'三自然完整终态与拒绝原因'),
               *[assembly(graph(c['frontier']),'下一候选未提交 '+c['id']) for c in (changed,attach)],
               block(carried,'7条原生边界沿用引用，新增具名步骤均0'),
               block({'id':replay['id'],'initial_mode':replay['initial_mode'],'final_mode':replay['mode'],'events':len(replay['events']),'ordinary':len(replay['steps']),'handoffs':len(replay['source_handoffs']),'frontier':replay['frontier']},'历史重投影终态单列'),
               source('validate_loader_stream.py','独立有序事件/有限路由/原字节/公式/失败提交边界验收')],
       'evidence':[original,evidence(OUT/'summary.json','自然终态'),evidence(REPLAY/'summary.json','历史重投影隔离'),evidence(OUT/'partition.json','原七边界哈希引用')],
       'relations':links(('本批范围','stream-scope'),('已有非零U callback矩阵','callbacks-return'),('已有无raw原生目标','exit-native'),('全链缺口','chain-coverage'),('玩法窗口缺口','combat-window-evidence-gap')),
       'unknowns':['只有数值state相同不能丢弃U/V条件、symbol definitions、原memory或历史来源。','完整映像/metadata、方法注册、玩法执行与准确窗口仍未恢复。','没有DLL/游戏/服务端执行或实机FPS/输入延迟收益证据。']}
    ]
    for entry in entries:
        for code in entry['code']:assert len(code['content'])<=200000,(entry['id'],code['label'])
    (DOC/'reference/entries-core-loader-streams.json').write_text(json.dumps(entries,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    table='\n'.join(f"| [{c['id']}]({url(m['path'],'../../')}) | {len(c['steps'])} | {len(c['source_handoffs'])} | {len(c['events'])} | {c['initial_mode']} → {c['mode']} | {c['frontier']['state']['handler_rva']} | {c['frontier']['state']['source_cursor_rva']} | {c['frontier']['state']['rolling_key_hex']} | {c['frontier']['state']['saved_cursor_offset_from_S']} / {c['frontier']['state']['frame_offset_from_S']} |" for c,m in zip(cases,s['cases']))
    routes='\n'.join(f"| {spec['input_mode']} | {spec['root_rva']} | {spec['mode']} | {name} |" for name,spec in registry.items())
    report=f'''# 有序有限源交接与两个实际指令变体

第三十八阶段，2026-10-24。三自然状态提交34个普通具名步骤、1次固定源交接，共35个有序事件。历史已验证祖先另作93普通步骤+2次源交接=95事件的重投影，不计为自然新增。原GameAssembly.dll SHA256 `{s['source']['sha256']}`，目录只读，标准加载、正常完成、flat64/不回绕及映像/栈分离等条件继续保留。

## schema2使布局切换进入同一有序链

`events`按`event_index`引用`steps[index]`或`source_handoffs[index]`，是顺序的权威来源；不能只读普通steps而漏掉换流。`initial.mode`/`initial_mode`是入口布局，`case.mode`与`frontier.mode`是终态布局，普通记录和源记录均带输入/输出mode。总事件上限同时限制两类事件；`--max-events`是主参数，`--max-steps`保留为同一上限的别名。

| 完整自然case | 普通步骤 | 固定handoff | 总events | 入口→终态mode | 下一RVA | 源RVA | key | saved / F相对S，byte |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
{table}

自然通知0/U!=0/V!=1路径先完成R10倒读→RSI倒读的1次源事件，再执行30普通步，因此共31事件；另两条分别3和1事件。普通builtin `source_reset`若出现，仍作为一个named_effect留在steps内，不因名称含source就再计handoff。

历史重投影从冻结第三十六阶段祖先开始，event0为RDI倒读→R10倒读，夹63普通步后event64为R10倒读→RSI倒读，再30普通步，共95事件。它使用已有祖先原state/memory/definitions与原哈希，不是人工几何，也不是新的自然95步或实际原生执行。完整自然与replay顺序见[事件参考](reference/index.html#entry=stream-events)。

## 只有五路固定源profile

注册表按精确的(input mode,原root RVA)查找旧helper，保持其recipe、完整proof、原指令/位置摘要、guards及scratch边界。没有从寄存器名字推断通用重命名，也没有任意原生指令解释器。

| input mode | 原root RVA | output mode | 原冻结recipe |
| --- | --- | --- | --- |
{routes}

源事件必须先证明保存QWORD是preferred pointer+DIR64 delta，核对原完整DLL/helper指纹、raw-zero type10字段、file-backed原DWORD及输出合同；全部通过后才提交内存效果、saved/key/source、mode和event。失败保留原state/memory/mode且不提交事件。注册了5路不代表本批自然达到5路：自然只消费RSI前缀1次，祖先重投影只消费2次。

重复入口不直接当成循环；新引擎使用mode、完整state、稀疏memory和definitions的指纹区分状态。完整五路及失败边界见[注册表参考](reference/index.html#entry=stream-registry)。

## 新39条RSI ADD64变体

0x198569b3整段39条/122B原位profile没有旧BSR DX,BP，独立审查MOVSX RDX,CX scratch，没有放宽旧识别器。代表U==0自然实例从S+48取整数8、S+56取S+64地址，ADD64结果S+72写S+56，flags写S+48，saved不变。MOVSX与结果MOV不改flags，故PUSHFQ保存的仍是ADD64；之后OR/ADC scratch位于保存之后，并由MOV EDX完整覆盖。

原DWORDRVA0x18e594c4/file0x6a688c4的b775bb39解出22101，下一0x1985c008/key0x178003ab。只有核对XOR/BSWAP/INC/ROR3/ADD0x16dd51ef/ROR2链及low-DWORD key更新与旧版相同后，才复用旧纯decoder。原图、完整数值/flags来源及项目代码见[RSI参考](reference/index.html#entry=stream-rsi)。

## 新102行DWORD帧变体

0x198b9ba6整图102行/362B，taken路径68行/245B，剩34行false arm未启用。新整图和selected原位profile分别核对，旧65行taken规则保持冻结；编码链相同后才复用纯decoder。

本次从RVA0x123fcb66/file0xbf66读1B69，再从0x123fcb67/file0xbf67读DWORD5a707f74；偏移解为0，代表4B值0x0f7038d0从F+0读出并仅写saved−1620..−1617。保存游标−1616→−1620，几何比较差172B，JA taken；4B宽度与前阶段新引擎一致。源F..F+7和目的非重叠邻接按各自范围核验，不泛称与nativeF−8残留重叠的所有源下邻都不变。

原DWORD分发解出−145461，下一0x19896371/key0x162b64a1f。完整效果与原位规则见[DWORD参考](reference/index.html#entry=stream-dword)。

## 原七边界保留及下一缺口

两条非零U callback、三条目标精确但.text无raw的原生交接、两条旧U==0返回全部以原文件和指纹沿用，本批没有新的原生尾部投影或目标取得。自然三条的U/V条件、flags定义及读前字节别名保留，没有新分区或refinement。

两条通知0自然路径在RSI0x1987678a拥有相同source/key/saved/F数值，但U==0和U!=0/V!=1条件继续分别保存；不能只因数字state一致就合并完整memory、definitions或来源。attach停0x19896371，下一候选没有提交。完整原图及精确终态见[后继参考](reference/index.html#entry=stream-next)。

- RSI下一45条ADD64候选从S+48的0x10与S+56的S+72地址组合，候选结果S+88；它包含MOVSX RDX,R8W、NOT DL和PUSHFQ后CWD等不同scratch，当前固定profile不适用。NOT不改flags、CWD只写RDX仍需新形状完整审查，候选效果未提交。
- attach下一97条NAND32候选有两个DWORD输入0x0f7038d0，候选32位结果0xf08fc72f；保存游标候选−1620→−1624，8B flags与4B结果应分别保存，候选JA差168。BSWAP R8W位于结果写入后、PUSHFQ前而不改flags，后续scratch和MOV R8D完整覆盖边界需要单独核对，不能套用NAND64或提前执行false arm。

## 开发接口与验收

| 本项目接口 | 用途 | 边界 |
| --- | --- | --- |
| recognize_switch / switch_specs | 五个固定(input mode,RVA)路由 | 旧proof原样保留，普通source_reset不重复计数 |
| project_source_handoff | 先验证并准备一个源事件 | 成功才提交，失败保持所有旧状态 |
| run_stage | schema2有序事件、总上限及完整状态指纹 | steps不单独表示换流顺序 |
| recognize_rsi_add / rsi_add_specs | 新39条ADD64精确变体 | ADD flags与MOVSX scratch分开，旧BSR规则不改 |
| recognize_dword_frame / dword_specs | 新102行DWORD帧变体 | 只启68行taken，4B源/保存，false修复不启用 |
| prepare_replay | 已验证祖先双handoff重投影 | 自然进展及重投影分别计数 |
| validate_loader_stream | 原字节/独立公式/事件状态/模式及失败原子性 | 数学环境非实机U/V，父哈希闭包必需 |

这些函数与recipe名属于本项目研究工具，不作为原游戏函数名或完整源码。复现顺序为`loader_stream_probe.py`、`validate_loader_stream.py`、`build_loader_stream_reference.py`；验收自然和replay分别计数并保留所有未知。

最终validator SHA256 `{v['validator_sha256']}`。自然{v['natural_base_sample_attempts']}个数学环境尝试接受{v['natural_accepted_mathematical_samples']}、拒绝{v['natural_alias_incompatible_samples_rejected']}，核验{v['natural_ordered_event_sample_checks']}个事件；祖先重投影{v['verified_replay_base_sample_attempts']}个尝试接受{v['verified_replay_accepted_mathematical_samples']}、拒绝{v['verified_replay_alias_incompatible_samples_rejected']}，核验{v['verified_replay_ordered_event_sample_checks']}个事件。二者分别统计，不是U/V穷举或游戏取值分布。

{v['formula_boundary_cases']}个独立公式检查通过。顶层schema负例{negatives['schema_negative_fixtures']}与shape负例{negatives['shape_negative_fixtures']}分列；注册表另有5个人工pure prepare正例、121项组件真实拒绝（95prepare+25registry+1dispatcher），以及30项仅独立oracle拒绝的损坏输出，后者不算producer拒绝。原输入state/proof/memory的300项不变性检查与max1事件的成功/失败两个integration控制另列，bounds0/2049被拒绝，均不增加自然或replay事件数。

自然1256个原地址与natural/replay并集2809个原地址分开；控制helper所核对217条原指令记录也不并入自然地址或方法数。完整原位/数学/注册表/事件上限/失败0提交及{len(v['outputs_sha256'])}个输出哈希闭包见[validation](../../artifacts/game-research/core-loader-streams/validation.json)，页面验收见[实现记录](core-loader-streams-progress.md)。完整映像/metadata、方法注册、玩法执行函数和准确窗口仍未恢复；没有游戏/DLL运行、服务端代码或实机性能/延迟收益证据。
'''
    (DOC/'core-loader-streams.md').write_text(report,encoding='utf-8')
    print(json.dumps({'entries':6,'natural_ordinary':34,'natural_handoffs':1,'natural_events':35,
        'replay_ordinary':93,'replay_handoffs':2,'replay_events':95,'carried_boundaries':7,
        'report':'docs/performance/core-loader-streams.md'},ensure_ascii=False))


if __name__=='__main__':main()
