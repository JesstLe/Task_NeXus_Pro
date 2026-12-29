"""Publish conditional V partitions, source handoffs and classic-layout continuation."""
from collections import Counter
from pathlib import Path
import json

from build_dword_read_reference import read,sha,block,source,evidence,assembly

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-loader-resume'
DOC=ROOT/'docs/performance'


def chunks(rows,label):
    """Preserve whole records while respecting the reference code-block limit."""
    result=[];batch=[]
    for row in rows:
        proposed=block(batch+[row],label)
        if batch and len(proposed['content'])>180000:
            result.append(block(batch,f'{label}，第{len(result)+1}组'));batch=[]
        batch.append(row)
        assert len(block(batch,label)['content'])<=200000,'One record needs a documented excerpt'
    if batch:result.append(block(batch,f'{label}，第{len(result)+1}组'))
    return result


def file_url(path):
    return '../../../'+str(path).replace('\\','/')


def trace_index(case):
    """Index every submitted step; full effects remain in the linked case file."""
    return [{k:r[k] for k in ('step','recipe','named_operation','operand_bytes','value_bytes',
            'input_state','handler_file','handler_sha256','source_reads','value_reads',
            'result','output_state','branch_condition')} for r in case['steps']]


def main():
    s,v,p=read(OUT/'summary.json'),read(OUT/'validation.json'),read(OUT/'partition.json')
    assert v['passed'] and v['validator_sha256']==sha(TOOLS/'validate_loader_resume.py')
    for item in s['helper_hashes']+s['dependencies']+v['independent_helpers']:
        assert sha(ROOT/item['path'])==item['sha256'],item['path']
    for path,digest in v['outputs_sha256'].items():assert sha(ROOT/path)==digest,path
    cases=[read(ROOT/m['path']) for m in s['cases']]
    by_id={c['id']:c for c in cases}
    eq,ne,classic,attach=[by_id[x] for x in ('dll-0-unonzero-veq1','dll-0-unonzero-vne1','dll-0-uzero','dll-1')]
    assert len(cases)==8 and s['total_conditional_step_instances']==405
    assert p['source_switch_instances']==7 and len(p['carried_returns'])==2
    assert [len(c['steps']) for c in (eq,ne,classic,attach)]==[44,44,32,109]
    assert all(not r['frame_repair'] for c in cases for r in c['steps'])
    graph=lambda row:read(ROOT/row['handler_file'])['graph']
    links=lambda *items:[{'label':a,'target':b} for a,b in items]
    switches=[{'id':c['id'],**c['initial']['source_switch']} for c in cases if c['initial']['source_switch']]
    refinements=[{'id':c['id'],'condition':c['condition'],'audit':c['initial']['refinement_audit']} for c in cases]
    new_read=attach['steps'][0]
    reset=[r for r in attach['steps'] if r['named_operation']=='source_reset']
    assert len(reset)==1
    reps={}
    for row in classic['steps']:reps.setdefault(row['recipe'],row)
    assert len(reps)==4
    original={**s['source'],'detail':'原DLL只读。标准DLL加载、x64 ABI、正常完成及flat64仍是条件；未运行原生游戏代码。'}
    common={'module':'条件分区与加载续流','sources':[
        {'title':'第三十四阶段报告','url':'../core-loader-resume.md'},
        {'title':'八条活动条件路径','url':'../../../artifacts/game-research/core-loader-resume/summary.json'},
        {'title':'父域分区与沿用返回','url':'../../../artifacts/game-research/core-loader-resume/partition.json'},
        {'title':'独立核验','url':'../../../artifacts/game-research/core-loader-resume/validation.json'},
        *[{'title':'完整状态/效果/定义：'+c['id'],'url':file_url(m['path'])} for c,m in zip(cases,s['cases'])]]}
    large_validation={'outputs_sha256','independent_helpers','synthetic_negative_fixtures','frontiers',
        'domain_partition_audit','alias_environment_audit','predicate_refinement_audit','source_switch_audit','jmp_read32_audit'}
    counts={k:x for k,x in v.items() if k not in large_validation}
    counts['negative_fixture_count']=len(v['synthetic_negative_fixtures'])
    entries=[
      {**common,'id':'loader-resume-scope','title':'条件分区与续流：8活动状态、405个具名步骤',
       'kind':'research_map','status':'observed',
       'summary':'七个父条件完整保留：三个非零U状态各拆成V==1/V!=1，连同attach和通知0共八活动分区；另两条已审返回沿用。405个具名效果、7次固定源前缀和2个沿用返回分别记账。',
       'code':[block({k:x for k,x in s.items() if k not in ('cases','helper_hashes','dependencies')},'本批计数与条件'),
               block(counts,'集中验收计数，数学环境不是实机样本'),block(p,'父域覆盖与沿用返回'),
               source('loader_resume_model.py','本项目固定规则聚合'),source('loader_resume_probe.py','本项目分区、前缀与具名效果准备')],
       'evidence':[original,evidence(OUT/'validation.json','父哈希闭包、原字节、独立公式、环境接受/拒绝和字节读写')],
       'relations':links(('上一终态','loader-masks-next'),('V分区','loader-resume-vsplit'),('源交接','loader-resume-source'),
                         ('经典倒读布局','loader-resume-classic'),('DWORD读取','loader-resume-read'),('精确停止边界','loader-resume-next')),
       'unknowns':['步骤/地址/数学环境计数不是恢复的游戏方法数，也不是原生代码执行次数。','完整映像、metadata、方法注册和玩法窗口尚未恢复。']},
      {**common,'id':'loader-resume-vsplit','title':'V==1与V!=1：只收窄反ZF，保留读取前字节别名',
       'kind':'algorithm_reconstruction','status':'inferred',
       'summary':'V−1的32位逻辑flags给出P=反ZF=(V!=1)。每个分区只替换5个精确节点、涉及S−392/−368/−80三个8B单元；V、完整flags、读取前S字节快照和原U条件不改。与分区矛盾的已知别名样例被拒绝。',
       'code':[*chunks(refinements,'八分区的原条件与精确before/after审计'),
               *chunks(v['predicate_refinement_audit'],'独立反ZF代数与逐环境等价核验'),
               *chunks(v['alias_environment_audit'],'每case的16基环境接受/拒绝及已知字节mask'),
               source('loader_resume_refinement.py','本项目fork_v：没有给V指定代表值')],
       'evidence':[original,evidence(OUT/'partition.json','三个非零U父条件分别二分，另外四父状态不丢失'),
                   evidence(OUT/'validation.json','已知保存字节优先，完整定义和读前别名保留')],
       'relations':links(('V条件读取定义','dword-read-opaque'),('V−1的32位来源','add32-width'),('此前反ZF消费者','loader-masks-vflag'),('实际源消费者','loader-resume-source')),
       'unknowns':['V没有实机值，V==1/V!=1是条件分区。','113个接受的数学样例不是U/V穷举；本批基环境仅出现0或4个已知别名字节，1..3未出现，原定义仍完整继承。','不能把V或反ZF命名为攻击/闪避/振刀状态。']},
      {**common,'id':'loader-resume-source','title':'两种固定源交接：R11倒读与R10倒读的寄存器合同',
       'kind':'algorithm_reconstruction','status':'inferred',
       'summary':'0x197eab94以R11倒读/R8保存/RDI key/RBX目标并PUSH RBX/RET；0x197f732b把RDI源布局切为R10倒读/R9保存/RDI key/RSI目标并JMP RSI。均消费8B保存指针，读取指针−4的原DWORD，F不变；后者绝不是R10正读布局。',
       'code':[assembly(graph(eq['initial']['source_switch']),'原42指令reverse源重设'),
               assembly(graph(classic['initial']['source_switch']),'原38指令RDI→R10倒读交接'),
               *chunks(switches,'全部7次交接：原DWORD/file offset、DIR64、key高位与F−8残留'),
               *chunks(v['source_switch_audit'],'独立源读取与布局合同核验'),
               source('loader_resume_switch_model.py','本项目完整profile与纯整数source decoder')],
       'evidence':[original,evidence(OUT/'validation.json','原profile位置/字节/边、raw-zero DIR64及独立source公式')],
       'relations':links(('分区前提','loader-resume-vsplit'),('旧通知RDI源','loader-masks-source'),('R10倒读后继','loader-resume-classic'),('下一边界','loader-resume-next')),
       'unknowns':['7次前缀不并入405个具名效果。','源指针及解码目标有静态证据，业务方法名称和metadata用途仍未知。','RET留下target、JMP留下key的F−8残留不同；未取得完整原生状态。']},
      {**common,'id':'loader-resume-classic','title':'R10倒读续流32步：四种旧效果经过显式schema适配',
       'kind':'algorithm_reconstruction','status':'inferred',
       'summary':'通知0且U=0切换后提交23次QWORD上下文搬运、常量/帧读取/ADD64各3次。适配器保留legacy_proof，仅规范字段与寄存器合同；移除只适用于最初搬运的stored_symbol标签，未启用旧false-arm修复。',
       'code':[*[assembly(graph(row),'原位 '+kind) for kind,row in reps.items()],
               *chunks(classic['steps'],'32个完整具名步骤、效果和被覆盖值'),
               source('loader_resume_classic_model.py','本项目四类显式适配器，legacy_proof保留')],
       'evidence':[original,evidence(OUT/'validation.json','旧decoder独立公式、checkpoint索引/路径/活跃区与保存区字节')],
       'relations':links(('布局来源','loader-resume-source'),('早期上下文搬运','core-context-scope'),('早期具名栈效果','stack-value-scope'),('未启用游标push','loader-resume-next')),
       'unknowns':['本项目recipe名不是原游戏函数名或源码恢复结果。','四类效果以外的cursor-push及false-arm搬移未在本批提交。','首搬运恰好仍是DIR64 delta；不能据此把所有后续搬运都标成同一来源。']},
      {**common,'id':'loader-resume-read','title':'attach：DWORD读零与JMP尾，邻接高32位保持',
       'kind':'algorithm_reconstruction','status':'inferred',
       'summary':'原0x197f7647从保存的S+88指针只读4B零，saved−1616→−1612，写4B并JMP RDI；S+92..95原flags高32位保持。原DWORD f437e43d解出704231，下一0x198a352e/key0xedda44a9，随后attach共继续109步。',
       'code':[assembly(graph(new_read),'原33条DWORD默认段读取与JMP尾，无SS前缀'),block(new_read,'完整新读取：原源字节、8B地址/4B值、写入前后和JMP key残留'),
               block(v['jmp_read32_audit'],'独立S+88低DWORD与高32邻接审计'),
               block(reset,'第56个具名步骤复用既有R10正向source reset'),
               *chunks(trace_index(attach),'attach全部109步骤索引；完整effects/definitions见case链接'),
               source('loader_resume_read_model.py','本项目仅JMP新形状，旧PUSH/RET由原规则保留')],
       'evidence':[original,evidence(OUT/'validation.json','原8b1a默认段编码、精确位宽、游标+4、原有高位和两种尾形状互斥')],
       'relations':links(('零DWORD最初写入','dword-read-literals'),('上一DWORD消费者','loader-consumers-read'),('R10正向原合同','layout-chain-width-anchor'),('下一SS QWORD缺口','loader-resume-next')),
       'unknowns':['保存区DWORD零不是某个玩法开关或性能优化证据。','DWORD写不允许把相邻高32位也补零。','新DWORD读无SS前缀；本批3次SS编码检查属于后续旧QWORD读取，不能混称。']},
      {**common,'id':'loader-resume-next','title':'四类下一边界：布局切换、游标push及未定义scratch传递',
       'kind':'research_map','status':'unknown',
       'summary':'V==1停0x1979a9f8、V!=1停0x1989245f、通知0停0x1979c4d7、attach停0x19821a82。候选图已保存，未把下一source、游标写入、false-arm copy或SS QWORD读提前提交；两条原返回保留原证据。',
       'code':[*chunks([{'id':c['id'],'condition':c['condition'],'mode':c['mode'],'constraints':c['constraints'],'frontier':c['frontier']} for c in cases],'八个完整停止状态与拒绝原因'),
               *[assembly(graph(c['frontier']),'尚未提交的下一候选 '+c['id']) for c in (eq,ne,classic,attach)],
               block(p['carried_returns'],'两条沿用返回，additional_named_steps=0且target未观测'),
               source('loader_resume_engine.py','本项目具名效果与稀疏S字节字典'),
               source('validate_loader_resume.py','独立原位/公式/别名/影子字节核验')],
       'evidence':[original,evidence(OUT/'summary.json','8条后继及原图未混入已提交效果'),evidence(OUT/'partition.json','原7父域完整覆盖与2条返回证据哈希')],
       'relations':links(('本批范围','loader-resume-scope'),('已审返回矩阵','loader-masks-return'),('全链路缺口','chain-coverage'),('玩法窗口证据缺口','combat-window-evidence-gap')),
       'unknowns':['下一候选需要单独审核布局/具名效果，不能跨mode直接沿用当前合同。','BSWAP DX后的XADD DH,DL与MOV EDX完整覆盖需审查死值传递；当前拒绝未绕开。','完整映像/metadata、方法注册、攻击/闪避/振刀实际执行及准确窗口仍缺；没有新增实机性能证据。']}
    ]
    for entry in entries:
        for code in entry['code']:assert len(code['content'])<=200000,(entry['id'],code['label'])
    (DOC/'reference/entries-core-loader-resume.json').write_text(json.dumps(entries,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    table='\n'.join(f"| [{c['id']}]({file_url(m['path'])[3:]}) | {len(c['steps'])} | {c['mode']} | {c['frontier']['state']['handler_rva']} | {c['frontier']['state']['source_cursor_rva']} | {c['frontier']['state']['rolling_key_hex']} | {c['frontier']['state']['saved_cursor_offset_from_S']} / {c['frontier']['state']['frame_offset_from_S']} |" for c,m in zip(cases,s['cases']))
    source_table='\n'.join(f"| {name} | {c['initial']['source_switch']['preferred_pointer_hex']} | {c['initial']['source_switch']['source_read']['rva']} / {c['initial']['source_switch']['source_read']['file_offset']} | {c['initial']['source_switch']['source_read']['raw_hex']} | {c['initial']['source_switch']['result']['next_target_rva']} | {c['initial']['source_switch']['result']['rolling_key_hex']} |" for name,c in (('U!=0, V==1',eq),('U!=0, V!=1',ne),('通知0, U==0',classic)))
    report=f'''# V条件分区、源交接与加载续流

第三十四阶段，2026-10-23至24。七个冻结父条件分为八个活动状态与两条沿用返回；本批提交405个具名效果步骤，另列7次固定源前缀。原GameAssembly.dll SHA256 `{s['source']['sha256']}`。原游戏目录只读；标准DLL加载、x64 ABI、正常完成、flat64/不回绕及映像与栈分离等条件继续保留。

## 父域分区与V读取约束

三个U!=0父状态各拆为V==1/V!=1，六条活动路径各44步；通知0且U==0切换后32步，attach继续109步。通知2/3且U==0的两条已审返回沿用第三十三阶段原报告及哈希，新增具名步骤为0。7次固定前缀、405个具名步骤和两条沿用返回分别计数，不把条件分区当成实机分支。

V是原`U+0x118`条件DWORD快照，并非实测值。先前32位NAND结果满足 `~((~V32+1) mod 2^32) mod 2^32 = V32−1`，所以从其逻辑flags提取的反ZF恰好为`V32!=1`。每个V分区只替换该完整表达式的5个精确节点，涉及S−392、S−368、S−80三个8B单元；原U条件、V定义、完整flags定义及读取前保存区字节别名均不改。

独立核验从每case原有16个基环境开始，仅为目标V的未知字节选择满足分区的数学值。已知保存字节始终优先；若别名已经迫使V落入相反分区，就拒绝该样例并记录已知字节mask，不改U、已有字节或原定义。128次尝试接受113、拒绝15；113个样例不是U/V穷举。本批只出现0或4个已知别名字节，1..3未在当前基环境出现，原定义仍完整继承。这些样例用于核验等价性，不是游戏取值分布。完整before/after、接受/拒绝及mask见[API条目](reference/index.html#entry=loader-resume-vsplit)。

## 两个真实源消费者与寄存器交接

0x197eab94的42条固定profile消费S−80的8B指针、推进saved8B，将其放入R11；RDI以扣除DIR64 delta后的preferred VA作为key，R11减4读取原DWORD，分发使用RBX和PUSH/RET。0x197f732b的38条profile把原RDI源布局交给R10倒向读取、R9保存游标、RDI key、RSI目标并JMP RSI。它与R10正向布局的R11 key/RDI目标不同，不能按源寄存器名字近似处理。

两者原DIR64字段分别为RVA0x197d6024与0x197c5582，均在PE重定位表中为type10且原8B全零。规范化key保持高32位，F不变，原生栈净变化为0。PUSH/RET在F−8留下目标指针；JMP在F−8留下更新后的key。

| 条件 | 保存指针的preferred VA，未加Δ | 原DWORD RVA / file offset | 原字节 | 下一RVA | 新key |
| --- | --- | --- | --- | --- | --- |
{source_table}

六个V分区实例与通知0的一次交接均保留原位图、文件偏移、指针来源、DIR64、解码增量与F−8前后值，见[源交接参考](reference/index.html#entry=loader-resume-source)。源消费者成立并不证明已恢复metadata或玩法方法。

## R10倒向布局的四种旧效果

通知0且U==0进入0x1988dfcf后，23次QWORD上下文搬运、常量/帧读取/ADD64各3次，共32步。首步读取RVA0x1545c601的operand8d及0x1545c5fd的DWORD57043137，解出frame offset152、key_after_operand0x195494ca0、delta−283498、下一0x19848c65/key0x16ab2e036；saved−72→−64。

`classic_dispatch`复用冻结纯整数decoder，`recognize_classic`保留完整`legacy_proof`，显式规范selected blocks、conditional candidates、flags spans及字段名。旧`first_context_transfer`的`stored_symbol=saved_DIR64_relocation_delta`只描述最初搬运，适配器去掉该泛化错误标签，实际值始终来自当前保存区。首步仍搬运delta是当前数据来源的结果，不是给所有搬运指定同一内容。

本批只启用实际出现的四类，未启用cursor-push，也未套用旧false-arm repair。所有已提交自然JA均为taken，没有新增false-arm修复；validator的21个repair profile只表示固定字节审查，不是新增修复执行。精确32步、四种原图及本项目代码见[经典布局参考](reference/index.html#entry=loader-resume-classic)。

## attach的DWORD读取与JMP尾

0x197f7647先取8B指针S+88，再由`MOV EBX,[RDX]`默认段编码8b1a只读4B零，无SS前缀；saved−1616→−1612，结果仅覆盖4B，原S+92..95的flags高32位保持。原编码DWORD位于RVA0x123f174b/file0xb4b，字节f437e43d，独立公式解出704231，下一0x198a352e/key0xedda44a9。JMP RDI在F−8留下key，与旧PUSH/RET形状互斥。本批3次SS前缀编码检查属于后续旧QWORD读取，不能混称。

attach共继续109步，第56个具名步骤复用已有R10正向source reset，从RVA0x18e7c5f1/file0x6a8b9f1读daddc31a，解出75027，下一0x198c1ab3/key0x198e6e0e2。全部109步骤索引与完整case链接见[DWORD参考](reference/index.html#entry=loader-resume-read)。保存区零值不能命名成玩法开关或性能优化结果。

## 精确终态与下一缺口

下表所有路径均停在`no_reviewed_stage_recipe`；下一候选图已保存，候选效果尚未提交。RVA与file offset分开记录，saved/F的单位为byte，均非游戏帧或时间。

| case完整产物 | 步骤 | mode | 下一RVA | 源RVA | key | saved / F相对S，byte |
| --- | --- | --- | --- | --- | --- | --- |
{table}

- V==1的0x1979a9f8出现新prefix，静态候选为转R10正向布局；需按新整段profile审查，当前reverse合同不能直接继续。
- V!=1的0x1989245f与既有terminal source-switch原形相同，候选转RDI倒向布局。本模块引擎未接后续mode切换，不能把重遇入口当相同状态或循环。
- 通知0的0x1979c4d7为cursor-push候选，先保存旧游标地址而非该地址内容；现adapter只启四种旧效果。原图存在256B复制的false arm，但本case没有提交栈修复。
- attach的0x19821a82为SS QWORD读取候选。拒绝原因是`unreviewed_undefined_bswap_destination`：BSWAP DX后多了XADD DH,DL，再由MOV EDX完整覆盖。未定义值/flags向外部sink的传递需要单独审查，不能绕过guard。

两条沿用返回本批只核对旧report、parent与哈希，没有新的返回投影：原报告证明固定POP/POPFQ/RET尾部，返回槽S+152内容未知，未观测成功返回；POPFQ不是原入口完整RFLAGS。完整候选与拒绝原因见[停止边界](reference/index.html#entry=loader-resume-next)。

## 开发接口与复现

| 本项目接口 | 输入/输出及作用 | 关键边界 |
| --- | --- | --- |
| fork_v(parent) | 两个带v_split条件的memory/audit | 仅完整反ZF节点替换，V/完整flags/读前别名保留 |
| recognize_switch / switch_dispatch | 原候选图→固定profile；preferred key+DWORD→解码与下一合同 | 两profile、原位/字节/DIR64核验，调用方证明保存指针 |
| recognize_classic / classic_specs | R10倒读原图→四类规范化proof/具名效果 | legacy_proof保留，false-arm repair禁用 |
| recognize_read / read_specs | R10正向DWORD默认段读取/JMP新形 | 8B地址、4B值/写入、JMP尾互斥 |
| prepare_cases / run_stage | 七父域→8活动+2沿用→具名效果 | 原DLL只读，后续mode切换未自动提交 |
| validate_loader_resume | 原字节+独立整数公式+影子字节字典核验 | 数学环境拒绝冲突别名，不冒充取得实际U/V |

这些函数名及recipe名属于本项目研究工具，未作为原游戏函数名或恢复出的业务源码。原反汇编、工具代码及关联入口见[开发参考](reference/index.html#entry=loader-resume-scope)。复现按顺序运行`loader_resume_probe.py`、`validate_loader_resume.py`、`build_loader_resume_reference.py`；最后两个步骤要求父指纹与完整闭包一致。旧模块冻结，新模型不执行DLL、通用指令模拟或进程内存操作。

## 集中验收与剩余目标

validator SHA256 `{v['validator_sha256']}`。{v['different_native_instruction_addresses']}个原指令地址包含已有重叠、固定前缀和下一候选，不是游戏方法数；{v['formula_boundary_cases']}个公式检查、{len(v['synthetic_negative_fixtures'])}个拒绝样例通过。完整数学环境接受/拒绝、源交接、精确读写及计数见[validation](../../artifacts/game-research/core-loader-resume/validation.json)。页面验收由主线程记录在[实现记录](core-loader-resume-progress.md)。

完整映像/metadata、方法注册、攻击/闪避/振刀执行与准确有效窗口仍未恢复。本批没有真实游戏性能、端到端输入延迟或服务端实现证据；目标继续保持。
'''
    (DOC/'core-loader-resume.md').write_text(report,encoding='utf-8')
    print(json.dumps({'entries':len(entries),'active_cases':len(cases),'named_steps':405,'source_prefix_instances':7,
        'carried_returns':2,'report':'docs/performance/core-loader-resume.md'},ensure_ascii=False))


if __name__=='__main__':main()
