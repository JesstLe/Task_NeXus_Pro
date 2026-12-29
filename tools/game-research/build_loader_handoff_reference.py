"""Publish fixed layout handoffs, dead scratch proof and cursor continuation."""
from collections import Counter
from pathlib import Path
import json

from build_dword_read_reference import read,sha,block,source,evidence,assembly
from build_loader_resume_reference import chunks,file_url,trace_index

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-loader-handoff'
DOC=ROOT/'docs/performance'


def main():
    s,v,p=read(OUT/'summary.json'),read(OUT/'validation.json'),read(OUT/'partition.json')
    assert v['passed'] and v['validator_sha256']==sha(TOOLS/'validate_loader_handoff.py')
    for item in s['helper_hashes']+s['dependencies']+v['independent_helpers']:
        assert sha(ROOT/item['path'])==item['sha256'],item['path']
    for path,digest in v['outputs_sha256'].items():assert sha(ROOT/path)==digest,path
    cases=[read(ROOT/m['path']) for m in s['cases']]
    by_id={c['id']:c for c in cases}
    eq,ne,classic,attach=[by_id[name] for name in ('dll-0-unonzero-veq1','dll-0-unonzero-vne1','dll-0-uzero','dll-1')]
    assert len(cases)==8 and s['total_conditional_step_instances']==726
    assert [len(c['steps']) for c in (eq,ne,classic,attach)]==[66,164,31,5]
    assert p['source_switch_instances']==6 and p['source_switch_profiles']==2 and len(p['carried_returns'])==2
    assert Counter(c['frontier']['reason'] for c in cases)=={'no_reviewed_stage_recipe':5,'reset_source_pointer_not_proved':3}
    assert all(not row['frame_repair'] for c in cases for row in c['steps'])
    assert all(c['initial']['refinement_audit']['new_predicate_replacements']==0 for c in cases)
    graph=lambda row:read(ROOT/row['handler_file'])['graph']
    links=lambda *items:[{'label':a,'target':b} for a,b in items]
    switches=[{'id':c['id'],**c['initial']['source_switch']} for c in cases if c['initial']['source_switch']]
    dead_instances=[{'id':c['id'],'row':row} for c in cases for row in c['steps'] if row['recipe']=='handoff_r10_saved_qword_ss_v1']
    assert len(dead_instances)==4
    dead_handler=read(ROOT/attach['steps'][0]['handler_file'])
    cursor=classic['steps'][0]
    assert cursor['recipe']=='r10_reverse_saved_cursor_push_v1' and cursor['input_state']['saved_cursor_offset_from_S']==64
    assert cursor['effects'][0]['offset_from_S']==56 and cursor['effects'][0]['value']['offset_bytes']==64
    assert cursor['branch_condition']['JA_taken'] and cursor['branch_condition']['difference_bytes']==184
    next_algebra=[]
    for c in cases:
        if not c['id'].endswith('-vne1'):continue
        reason=c['constraints']['reason'];nor=c['steps'][87];flag=nor['effects'][1]['value']
        assert reason in (0,2,3) and nor['named_operation']=='nor32'
        assert all(x['value']['term']=={'op':'const','hex':hex((~reason)&0xffffffff)} for x in nor['value_reads'])
        assert flag['known_arithmetic_bits']['ZF']==int(reason==0) and flag['result_term']=={'op':'const','hex':hex(reason)}
        next_algebra.append({'case':c['id'],'notification_reason':reason,'submitted_step':87,'original_NOR32_row':nor,
            'stopped_pointer':c['frontier']['pointer_value'],'candidate_inverse_ZF_bit':int(reason!=0),
            'candidate_next_refinement':'Only the exact inverse-ZF bit of this case-specific NOR32 flags can be narrowed; retain its full flags and definitions.',
            'candidate_selected_preferred_pointer':'0x198e7c184' if reason==0 else '0x198e32d54',
            'source_reset_committed_in_this_batch':False})
    assert len(next_algebra)==3
    eq_graph=graph(eq['frontier']);eq_rows=[r for b in eq_graph['blocks'] for r in b['instructions']]
    assert (eq_rows[0]['mnemonic'],eq_rows[0]['operands'])==('mov','rsp, r9')
    assert sum(r['mnemonic'] in ('pop','popfq') for r in eq_rows)==16
    eq_return_candidate={'case':eq['id'],'frontier':eq['frontier']['state'],
        'candidate_stack_start_offset_from_S':-64,'candidate_qword_pops':16,
        'candidate_RET_slot_offset_from_S':64,'candidate_post_RET_RSP_offset_from_S':72,
        'original_entry_RSP_offset_from_S':152,'saved_slot_value':eq['final_memory']['64'],
        'submitted_slot_writer':eq['steps'][48],
        'candidate_target_if_tail_contract_is_later_proved':'runtime_image_base + 0x96a854',
        'native_tail_submitted':False,'native_target_execution_observed':False,
        'limits':'The saved slot and its writer are submitted data effects; whole-tail restoration/POPFQ/RET semantics remain a separate review.'}
    original={**s['source'],'detail':'原GameAssembly.dll只读；标准DLL加载、x64 ABI、flat64/不回绕、映像栈分离及正常完成仍为条件。'}
    common={'module':'布局交接与死值审查','sources':[
        {'title':'第三十五阶段报告','url':'../core-loader-handoff.md'},
        {'title':'八条活动路径','url':'../../../artifacts/game-research/core-loader-handoff/summary.json'},
        {'title':'六次交接与沿用返回','url':'../../../artifacts/game-research/core-loader-handoff/partition.json'},
        {'title':'独立核验','url':'../../../artifacts/game-research/core-loader-handoff/validation.json'},
        *[{'title':'完整状态/效果/定义：'+c['id'],'url':file_url(m['path'])} for c,m in zip(cases,s['cases'])]]}
    counts={k:x for k,x in v.items() if type(x) in (int,float,str,bool)}
    counts['negative_fixture_count']=len(v['synthetic_negative_fixtures'])
    counts['formula_case_counts']=v.get('formula_case_counts',{})
    audit=lambda key,label:chunks(v.get(key,[]),label)
    entries=[
      {**common,'id':'handoff-scope','title':'布局交接续流：8活动状态、726个具名步骤',
       'kind':'research_map','status':'observed',
       'summary':'原八状态与V分区完整继承；V==1各66步、V!=1各164步、通知0倒读31步、attach5步。另列六次固定源交接、两条沿用返回，没有新predicate收窄、外部读取或自然frame修复。',
       'code':[block({k:x for k,x in s.items() if k not in ('cases','helper_hashes','dependencies')},'本批条件范围与计数'),
               block(counts,'集中核验：数学样例不代表实际运行'),block(p,'八父状态及两条旧返回的完整覆盖'),
               *audit('inherited_condition_audit','继承条件、完整定义与读前别名核对'),
               source('loader_handoff_model.py','本项目固定形状聚合'),source('loader_handoff_probe.py','本项目交接前缀与后继准备')],
       'evidence':[original,evidence(OUT/'validation.json','原位字节、父域/hash闭包、独立公式与字节效果')],
       'relations':links(('上一终态','loader-resume-next'),('两个源合同','handoff-source'),('BSWAP/XADD死值','handoff-dead'),('旧游标地址push','handoff-classic'),('下一缺口','handoff-next')),
       'unknowns':['726是条件具名步骤数，不是游戏方法数或原生执行次数。','完整映像、metadata、方法注册、攻击/闪避/振刀执行与准确窗口继续缺失。']},
      {**common,'id':'handoff-source','title':'V分区后实际交接：R10正读与RDI倒读分开',
       'kind':'algorithm_reconstruction','status':'inferred',
       'summary':'V==1的0x1979a9f8把R11源布局交给R10正读/R9保存/R11 key/RDI目标；V!=1的0x1989245f转RDI倒读/R8保存/R11 key/R9目标。规范化指针分别198e7df26及198e7c4de，读取方向、游标推进和F−8残留分别核对。',
       'code':[assembly(graph(eq['initial']['source_switch']),'原48条转R10正读profile'),
               assembly(graph(ne['initial']['source_switch']),'原47条转RDI倒读profile'),
               *chunks(switches,'全部六次交接：原DWORD、DIR64、saved和F−8前后值'),
               *audit('source_switch_audit','独立交接公式与原位读取'),
               *chunks(trace_index(eq),'代表V==1路径66步完整索引；effects/definitions见case'),
               *chunks(trace_index(ne),'代表V!=1路径164步完整索引；三个通知case分别链接'),
               source('loader_handoff_switch_model.py','本项目完整profile与旧纯decoder的限定复用')],
       'evidence':[original,evidence(OUT/'validation.json','原位/位置/边、raw-zero type10 DIR64、key高位和不同布局')],
       'relations':links(('原V条件分区','loader-resume-vsplit'),('此前两种倒读布局','loader-resume-source'),('再次遇到源重设','handoff-next')),
       'unknowns':['六次前缀不并入726具名步骤。','相同RVA或旧decoder重用不代表原生状态相同、存在循环或已恢复业务函数。','U/V与reserved保持条件未知，不据源选择推断玩法。']},
      {**common,'id':'handoff-dead','title':'SS QWORD读取：BSWAP DX→XADD DH,DL→MOV EDX的死值边界',
       'kind':'algorithm_reconstruction','status':'inferred',
       'summary':'固定39条/126B原profile先保存间接QWORD，再出现未定义DX及仅RDX内XADD；MOV EDX完整覆盖数据，ADD R10,4在读取flags前改写六算术位，之后decoder XOR另写flags。没有给未知DX或flags赋值。attach与三个V==1路径共四次消费该规则。',
       'code':[assembly(dead_handler['graph'],'原39条SS读取、死值区间和PUSH RDI/RET'),
               block(dead_handler['recognition'],'完整原位合同、live guards、死值/flags覆盖和Capstone边界'),
               *chunks(dead_instances,'四个实际具名实例：8B指针、8B值、覆盖与目标残留'),
               *audit('dead_scratch_audit','独立死值/flags/原位审核'),
               source('loader_handoff_access_model.py','本项目仅接受完整profile的新规则；旧立即覆盖guard保持'),
               source('loader_bits_access_model.py','复用的冻结QWORD decoder与原立即覆盖guard')],
       'evidence':[original,evidence(ROOT/attach['steps'][0]['handler_file'],'原660fca、0fc0d6、418b12及SS36498b10字节/文件位置'),
                   evidence(OUT/'validation.json','固定profile/负例、无外部sink、严格S相对读取与目标残留')],
       'relations':links(('此前保守拒绝','loader-resume-next'),('此前DWORD默认段读取','loader-resume-read'),('下一NAND缺口','handoff-next')),
       'unknowns':['BSWAP16的结果未定义；这次证明只覆盖精确的死值区间，不扩大到任意未定义指令。','Capstone5.0.7对BSWAP DX的regs_access为空；XADD的flags写在eflags=0x3f，不能只读regs_access。','被保存的flags表达式仍是QWORD数据，并未因此执行POPFQ或恢复实时RFLAGS。']},
      {**common,'id':'handoff-classic','title':'R10倒读31步：首cursor-push保存S+64地址',
       'kind':'algorithm_reconstruction','status':'inferred',
       'summary':'通知0且U=0的首步先复制旧R9，再将R9从S+64减为S+56，并写入地址S+64；没有读取S+64内容。JA的差值184>0，taken，F仍S−448。随后6次上下文搬运、24次帧值push，共31步，未启用false-arm搬移。',
       'code':[assembly(graph(cursor),'原cursor-push完整图，含尚未采用的false arm'),
               block(read(ROOT/cursor['handler_file'])['recognition'],'选中taken路径及legacy proof'),block(cursor,'首步完整：写地址、原DWORD、JA与后继'),
               *chunks(classic['steps'],'31个完整具名步骤和覆盖前后值'),
               *audit('cursor_push_audit','独立地址/内容区分、几何及后继核验'),
               source('loader_handoff_classic_model.py','本项目显式启用旧cursor-push，false repair禁用')],
       'evidence':[original,evidence(OUT/'validation.json','严格游标地址、8B写入、倒向DWORD、JA与无修复')],
       'relations':links(('上一四类适配器','loader-resume-classic'),('最初栈具名效果','stack-value-scope'),('下一源布局候选','handoff-next')),
       'unknowns':['原图存在false-arm复制，不表示本case走过该分支；本批无自然frame修复。','S+64是保存区地址，单位byte，不能命名为游戏时间或字段。','下一个新的寄存器布局切换尚未提交。']},
      {**common,'id':'handoff-next','title':'下一边界：新恢复尾部、确切ZF入口与新布局/位扫描',
       'kind':'research_map','status':'unknown',
       'summary':'五状态停在无已审形状，三个V!=1状态停在已识别source-reset的指针证明。新eq返回候选槽S+64已有B+0x96a854，完整tail未提交；ne三路NOR32结果分别0/2/3，下一模块按各自ZF只收窄精确bit。两旧返回沿用，目标仍未知。',
       'code':[*chunks([{'id':c['id'],'condition':c['condition'],'mode':c['mode'],'constraints':c['constraints'],'frontier':c['frontier']} for c in cases],'全部八个精确停止状态及原因'),
               *[assembly(graph(c['frontier']),'尚未提交的下一候选 '+c['id']) for c in (eq,ne,classic,attach)],
               block(next_algebra,'已提交NOR32来源与下一exact-bit收窄入口，未消费源DWORD'),
               block(eq_return_candidate,'新恢复候选的已知保存槽，整体tail未提交'),
               *audit('stopped_source_pointer_audit','停止在未证明源指针，未推进source/reset'),
               block(p['carried_returns'],'两条旧返回原证据：新增步骤0、目标未观测'),
               source('validate_loader_handoff.py','独立原位/数学/影子字节集中核验')],
       'evidence':[original,evidence(OUT/'summary.json','原图和停止状态分开，未提交候选效果'),evidence(OUT/'validation.json','源指针停止边界、父域及完整输出哈希')],
       'relations':links(('本批范围','handoff-scope'),('旧条件返回矩阵','loader-masks-return'),('原V别名条件','loader-resume-vsplit'),('完整玩法链缺口','chain-coverage'),('准确窗口缺口','combat-window-evidence-gap')),
       'unknowns':['eq新40指令恢复尾部尚未审完，已知保存槽不等于已执行RET或确认目标函数。','ne当前没有新收窄，虽已定位ZF恒等式，仍未提交该source reset或读取其第一个DWORD。','classic新source/layout切换、attach新NAND64位扫描scratch仍待下一模块；完整映像/metadata及玩法窗口未恢复。']}
    ]
    for entry in entries:
        for code in entry['code']:assert len(code['content'])<=200000,(entry['id'],code['label'])
    # No document is emitted until all evidence gates and code limits pass.
    entry_path=DOC/'reference/entries-core-loader-handoff.json'
    entry_path.write_text(json.dumps(entries,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    table='\n'.join(f"| [{c['id']}]({file_url(m['path'])[3:]}) | {len(c['steps'])} | {c['mode']} | {c['frontier']['reason']} | {c['frontier']['state']['handler_rva']} | {c['frontier']['state']['source_cursor_rva']} | {c['frontier']['state']['rolling_key_hex']} | {c['frontier']['state']['saved_cursor_offset_from_S']} / {c['frontier']['state']['frame_offset_from_S']} |" for c,m in zip(cases,s['cases']))
    source_table='\n'.join(f"| {label} | {c['initial']['source_switch']['preferred_pointer_hex']} | {c['initial']['source_switch']['source_read']['rva']} / {c['initial']['source_switch']['source_read']['file_offset']} | {c['initial']['source_switch']['source_read']['raw_hex']} | {c['initial']['source_switch']['result']['next_target_rva']} | {c['initial']['source_switch']['result']['rolling_key_hex']} |" for label,c in (('V==1',eq),('V!=1',ne)))
    report=f'''# 固定布局交接、死值边界与保存游标续流

第三十五阶段，2026-10-24。八个冻结活动状态继续726个具名效果步骤，另列六次固定源前缀和两条沿用返回。原GameAssembly.dll SHA256 `{s['source']['sha256']}`。原游戏目录只读；没有加载DLL、原生指令执行、任意内存读写或真实游戏性能采集。

## 结果与条件覆盖

三个V==1状态各66步、三个V!=1状态各164步，通知0且U==0继续31步、attach继续5步。原V==1/V!=1分区、U条件、完整symbol_definitions和读取前字节别名继承；本批new_predicate_replacements全部为0。八父状态与两条原返回完整保留。六次源交接前缀、726具名效果和两条旧返回分别记账，未增加外部读取或自然frame修复。

标准DLL加载、x64 ABI、flat64/不回绕、映像与保存区分离、正常完成等条件继续保留。数学环境只是对这些条件下公式和字节效果的核验，不是从实机取得U/V。每case原字节、完整状态/效果/定义及关联见[开发参考](reference/index.html#entry=handoff-scope)。

## 两个实际源交接

V==1的0x1979a9f8由48条固定profile把R11倒读源布局切为R10正读/R9保存/R11 key/RDI目标。先取保存指针、推进saved8B，再由该指针读取DWORD，R10继续加4；PUSH RDI/RET在F−8留下目标。V!=1的0x1989245f是47条固定原profile，转为RDI倒读/R8保存/R11 key/R9目标，从指针减4读取DWORD，JMP R9在F−8留下更新后的key。

两原DIR64字段分别为0x198af591/file0x74be991与0x198dbbf3/file0x74eaff3，原8B全零且重定位type10。saved均S−80→S−72，F仍S−448。key规范化减去delta，后继DWORD只异或key低32位，高32保留。两个旧纯decoder分别限定复用，但新prefix/位置/边与完整profile单独校验，不能跨mode猜寄存器含义。

| 原V条件 | preferred保存指针，未加Δ | 原DWORD RVA / file offset | 原字节 | 下一RVA | 新key |
| --- | --- | --- | --- | --- | --- |
{source_table}

三种DLL通知分别保留各自case。重遇相同RVA不证明原生状态相同或存在循环；源选择也不证明恢复了metadata或玩法方法。完整六次前缀和66/164步代表路径索引见[源交接条目](reference/index.html#entry=handoff-source)。

## BSWAP/XADD的精确死值边界

旧规则只接受BSWAP DX后立即完整覆盖的形状。本批新0x19821a82有39条/126B，先由`SS:[R8]`读取8B，再向原保存槽写8B，之后依次为：

| RVA | file offset | 原字节 | 指令 | 作用边界 |
| --- | --- | --- | --- | --- |
| 0x197a9888 | 0x73b8c88 | 498911 | MOV [R9],RDX | 原QWORD已写入，发生在未知scratch之前 |
| 0x197a988b | 0x73b8c8b | 660fca | BSWAP DX | 16位结果未定义；不赋具体值 |
| 0x197a988e | 0x73b8c8e | 0fc0d6 | XADD DH,DL | 只在RDX字节内交换/相加，写算术flags，无内存/控制sink |
| 0x197a9891 | 0x73b8c91 | 418b12 | MOV EDX,[R10] | 从编码DWORD完整定义RDX，32位写零扩展高32 |
| 0x197a9894 | 0x73b8c94 | 4981c204000000 | ADD R10,4 | 在任何flags读取之前改写六个算术位 |
| 0x197a98a0 | 0x73b8ca0 | 4133d3 | XOR EDX,R11D | decoder再定义独立flags，不依赖XADD值 |

Capstone5.0.7的BSWAP DX `regs_access`为空；XADD DH,DL也不在`regs_access`列RFLAGS，但其`eflags=0x3f`明确记录CF/PF/AF/ZF/SF/OF修改。因此新规则用固定字节和显式死值区间审查，未修改冻结family-write工具，也没有把不完整metadata当作无副作用。XADD至MOV EDX之间无存储或控制传递；MOV EDX和ADD R10只读取R10，不读旧RDX或flags。

新规则完整限定39条原指令、126B、原位文本/原字节/位置三重hash、3个block和2条direct edge，不泛化到任意未知scratch。原指针必须已证明是S相对地址并且8B已表示，否则停止；saved不变，source推进4B，PUSH/RET使F−8最终为目标指针。

attach首步保存的指针为S−1608，取到Phase34 step106 NAND64结果，覆盖S−1616的原指针；原DWORD RVA0x18e7c703/file0x6a8bb03字节c0becf8c解出718167，下一0x198d0fd9/key0x1781298c。另三个V==1 case在step40也消费同一固定shape，读取S+176中保留的entry_lpvReserved条件值。四实例的值源不同，均保留完整来源，没有变成一次实际游戏内存读取。见[死值条目](reference/index.html#entry=handoff-dead)。

## cursor-push写地址而非内容

通知0且U==0在0x1979c4d7先`MOV R11,R9`，再将R9从S+64减到S+56，并把旧游标地址S+64写入8B槽S+56；没有读取S+64中的值。原DWORD在RVA0x1545c54c/file0x306b94c，280dc65e解出706446，下一0x19848c65/key0x1607839cb。

该步几何比较为`56−(−448+320)=184>0`，JA taken，F不变。随后6次上下文搬运、24次帧值push，合计31步。旧adapter保留legacy_proof与寄存器合同，仅额外启用cursor-push；false-arm frame repair仍禁用。完整图中出现256B复制分支不代表当前case进入过它，本批没有自然frame修复。见[游标条目](reference/index.html#entry=handoff-classic)。

## 精确终态与下一模块入口

| case完整产物 | 步骤 | mode | 停止原因 | 下一RVA | 源RVA | key | saved / F相对S，byte |
| --- | --- | --- | --- | --- | --- | --- | --- |
{table}

三个V==1路径的0x197c679a是新40指令恢复尾部候选。原图先令RSP=R9=S−64，候选含16次QWORD POP/POPFQ，因而RET槽位于S+64；该保存槽由本批step48写为0x18096a854+Δ，即B+RVA0x96a854。候选RET正常完成后RSP会到S+72，原entry_RSP是S+152，不能称为返回原caller。**保存值已知，完整tail尚未提交**；不能把它称为已成功返回或已确认目标游戏函数。只读映射指出RVA0x96a854位于无原文件字节的虚拟.text范围，目标指令还需映像恢复。S−40的候选POPFQ来源是既有ADD32/NAND32 flags掩码组合，并非原入口完整RFLAGS。两个沿用旧返回的S+152槽仍未知，不能把新旧尾部混同。

三个V!=1路径停在已识别的0x1986184e source-reset，原因是当前pointer term仍含完整flags的不透明符号，未证明单一preferred指针。逐路检查已提交step87：通知0的两个DWORD输入均ffffffff，NOR32结果0/ZF1，反ZF0选择B=0x198e7c184；通知2的输入均fffffffd，结果2/ZF0；通知3输入均fffffffc，结果3/ZF0，后二者反ZF1选择A=0x198e32d54。三路无需新增fork，但只能各自收窄那个精确bit，不能由通知0泛化其余路。本批没有进行该收窄、没有提交reset，也没有读取其第一个源DWORD；完整flags、AF未知和原V别名条件均保留。

通知0的新0x19868617为42条/152B的source/layout切换候选，原图呈RSI倒向源/RDI保存/R8 key/R11目标，与现有mode不同；指针198e5955f+Δ对应候选读取RVA0x18e5955b/file0x6a6895b。attach的0x1982294f为53条/158B的NAND64及新位扫描scratch形状，原BSF R11W,SP字节66440fbcdc位于PUSH/POP R11之间；旧规则只审核另一精确BSF形状，不能直接套用。二者需要新的精确合同，当前没有提交。全部原图、保存槽与来源、拒绝原因见[下一边界条目](reference/index.html#entry=handoff-next)。

## 开发接口与复现

| 本项目接口 | 作用 | 限制 |
| --- | --- | --- |
| recognize_switch / switch_dispatch | 两完整profile，preferred指针和DWORD到下一布局/目标/key | 原DLL版本、raw-zero DIR64和保存指针由调用方另证 |
| recognize_access / access_specs | 固定SS QWORD读取及死BSWAP/XADD区间 | 不计算未知值；严格S相对8B读取，saved不动 |
| recognize_cursor / cursor_specs | R10倒读cursor-push的旧decoder/合同适配 | 写旧游标地址，false-arm repair未启用 |
| prepare_cases / run_stage | 八冻结父状态及六次前缀，继续具名效果 | 无新predicate收窄；mode切换只在准备前缀进行 |
| validate_loader_handoff | 原位字节、独立公式、继承条件和影子字节核验 | 数学环境非实机；未提交下一候选或RET尾部 |

这些函数名和recipe名属于本项目研究工具，不是恢复出的原游戏函数名。按顺序运行`loader_handoff_probe.py`、`validate_loader_handoff.py`、`build_loader_handoff_reference.py`；文档生成要求validator通过、源/helper与全部输出hash闭包一致，再检查每个code block不超过200000字符。旧模块和原游戏文件不改。

## 集中验收与剩余目标

validator SHA256 `{v['validator_sha256']}`。{v['different_native_instruction_addresses']}个原指令地址含既有重叠、固定前缀和下一候选，不是已恢复游戏方法数；{v['formula_boundary_cases']}个公式检查、{len(v['synthetic_negative_fixtures'])}个拒绝样例通过。完整环境接受/拒绝、死值、游标、源交接、停止边界与哈希见[validation](../../artifacts/game-research/core-loader-handoff/validation.json)。页面验收由主线程写入[实现记录](core-loader-handoff-progress.md)。

完整映像/metadata、方法注册、攻击/闪避/振刀执行和准确判定窗口仍未恢复。本批没有新的真实游戏帧数、触发速度、端到端输入延迟或服务端实现证据，原目标继续保持。
'''
    (DOC/'core-loader-handoff.md').write_text(report,encoding='utf-8')
    print(json.dumps({'entries':len(entries),'active_cases':len(cases),'named_steps':726,
        'source_prefix_instances':6,'carried_returns':2,'report':'docs/performance/core-loader-handoff.md'},ensure_ascii=False))


if __name__=='__main__':main()
