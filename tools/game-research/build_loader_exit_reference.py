"""Publish fixed native boundaries, exact notification refinements and RSI effects."""
from collections import Counter
from pathlib import Path
import json

from build_dword_read_reference import read,sha,block,source,evidence,assembly

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-loader-exit'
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
    s,v,p,n=[read(OUT/name) for name in ('summary.json','validation.json','partition.json','native-boundaries.json')]
    assert v['passed'] and v['validator_sha256']==sha(TOOLS/'validate_loader_exit.py')
    for item in s['helper_hashes']+s['dependencies']+v['independent_helpers']:
        assert sha(ROOT/item['path'])==item['sha256'],item['path']
    for path,digest in v['outputs_sha256'].items():assert sha(ROOT/path)==digest,path
    assert sha(OUT/'native-boundaries.json')==p['native_boundary_report_sha256']
    cases=[read(ROOT/m['path']) for m in s['cases']];by_id={c['id']:c for c in cases}
    ne0,rsi,attach,ne2,ne3=[by_id[x] for x in ('dll-0-unonzero-vne1','dll-0-uzero','dll-1','dll-2-unonzero-vne1','dll-3-unonzero-vne1')]
    assert len(cases)==5 and s['total_conditional_step_instances']==268
    assert [len(c['steps']) for c in (ne0,rsi,attach,ne2,ne3)]==[45,25,90,54,54]
    assert p['new_native_handoff_boundaries']==3 and len(n['reports'])==3
    assert len(p['carried_returns'])==2 and p['source_switch_instances']==1
    assert all(not row['frame_repair'] for c in cases for row in c['steps'])
    native=n['reports'][0];proof=native['proof']
    assert all(r['additional_named_steps']==0 and not r['target_execution_observed'] for r in n['reports'])
    graph=lambda row:read(ROOT/row['handler_file'])['graph']
    links=lambda *items:[{'label':a,'target':b} for a,b in items]
    refinement=[{'id':c['id'],'condition':c['condition'],'audit':c['initial']['refinement_audit']} for c in (ne0,ne2,ne3)]
    resets=[{'id':c['id'],'row':c['steps'][0]} for c in (ne0,ne2,ne3)]
    rsi_reps={}
    for row in rsi['steps']:rsi_reps.setdefault(row['recipe'],row)
    assert len(rsi_reps)==4
    bsf=attach['steps'][0];bsf_proof=read(ROOT/bsf['handler_file'])['recognition']
    assert bsf['recipe']=='exit_r10_nand64_sp_v1'
    bsf_records=bsf_proof['conditional_undefined_scratch_results']
    original={**s['source'],'detail':'原DLL只读，条件静态具名效果/固定原生边界审查；未执行DLL、RET、游戏或任意原生解释器。'}
    common={'module':'原生交接与RSI续流','sources':[
        {'title':'第三十六阶段报告','url':'../core-loader-exit.md'},
        {'title':'五条具名效果续流','url':'../../../artifacts/game-research/core-loader-exit/summary.json'},
        {'title':'父域与边界分账','url':'../../../artifacts/game-research/core-loader-exit/partition.json'},
        {'title':'三条原生交接完整审计','url':'../../../artifacts/game-research/core-loader-exit/native-boundaries.json'},
        {'title':'独立验收','url':'../../../artifacts/game-research/core-loader-exit/validation.json'},
        *[{'title':'完整case：'+c['id'],'url':url(m['path'])} for c,m in zip(cases,s['cases'])],
        *[{'title':'完整原生边界：'+r['id'],'url':url(r['handler_file'])} for r in n['reports']]]}
    counts={k:x for k,x in v.items() if isinstance(x,(bool,int,float,str))}
    counts['shape_negative_fixtures']=len(v.get('synthetic_negative_fixtures',[]))
    counts['native_negative_fixtures']=len(v.get('native_negative_fixtures',[]))
    counts['total_negative_fixtures']=counts['shape_negative_fixtures']+counts['native_negative_fixtures']
    entries=[
      {**common,'id':'exit-scope','title':'原生交接与RSI续流：268具名步骤，三类额外边界分别计数',
       'kind':'research_map','status':'observed',
       'summary':'八个活动父状态变为五条续流和三条固定原生交接边界；另两条旧返回沿用。具名步骤268，RSI源前缀1次、原生尾部3例、旧返回2例单列；目标体、metadata及玩法窗口仍未恢复。',
       'code':[block({k:x for k,x in s.items() if k not in ('cases','helper_hashes','dependencies')},'具名步骤范围'),
               block(counts,'集中验收标量；样例数不是执行次数'),block(p,'八父活动状态与旧边界的完整分账'),
               source('loader_exit_model.py','本项目固定具名规则聚合'),source('loader_exit_probe.py','本项目边界审查、逐通知收窄及源准备')],
       'evidence':[original,evidence(OUT/'validation.json','旧哈希闭包、原字节、公式、影子字节及边界独立核验')],
       'relations':links(('上一终态','handoff-next'),('固定原生交接','exit-native'),('逐通知精确收窄','exit-refine'),
                         ('新RSI布局','exit-rsi'),('SP输入BSF','exit-bsf'),('下一缺口','exit-next')),
       'unknowns':['268个具名效果不是游戏方法数；原生40指令尾部和42指令源前缀不混入该计数。','完整映像/metadata、方法注册、攻击/闪避/振刀执行与准确窗口仍缺。']},
      {**common,'id':'exit-native','title':'V==1：15GPR与flags弹出，RET交给B+RVA0x96a854',
       'kind':'algorithm_reconstruction','status':'inferred',
       'summary':'固定40条/101B尾部从S−64弹出15GPR和一份flags，RET消费S+64，条件post-RSP=S+72。该槽已证明为加载基址B+0x96a854，目标在无原文件字节的虚拟.text；它不返回entry_RSP=S+152处的原caller，未取得目标体。',
       'code':[assembly(graph(native),'原40条MOV RSP/R9、完整POPs、POPFQ和RET'),
               *chunks(n['reports'],'三条独立原生边界：完整恢复矩阵、flags来源、目标构造和后续无覆盖审计'),
               source('loader_exit_return_model.py','本项目固定尾部与每case值来源审查')],
       'evidence':[original,evidence(OUT/'native-boundaries.json','逐case 15GPR/flags/RET槽和目标原PE无raw映射')],
       'relations':links(('原V分区','loader-resume-vsplit'),('较早旧返回边界','loader-masks-return'),('整体范围','exit-scope'),('目标体缺口','exit-next')),
       'unknowns':['目标RVA精确不等于已取得目标指令或metadata；没有观测原生尾部执行。','RAX取回U!=0快照，实际值未取得；U64!=0不能推出低32位DLL BOOL一定为TRUE。','POPFQ使用两份旧32位flags的掩码合成，不是原入口完整RFLAGS；权限/保留位仍受执行条件限制。']},
      {**common,'id':'exit-refine','title':'V!=1三条路径：通知0选B，通知2/3选A并实际读源',
       'kind':'algorithm_reconstruction','status':'inferred',
       'summary':'逐case NOR32(~reason,~reason)=reason；只将其反ZF exact节点在5处/3个8B单元收窄。通知0→B198e7c184，通知2/3→A198e32d54，随后首个具名source_reset分别消费原DWORD。V条件、原定义及读取前别名完整保留，没有新增V分区。',
       'code':[*chunks(refinement,'三个通知各自5节点/3单元的before/after、源flags与原条件'),
               *chunks(resets,'三个首步完整源重设：pointer、DIR64、原DWORD、key与后继'),
               *chunks(trace_index(ne0),'通知0全部45步索引，完整effects见case链接'),
               *chunks(trace_index(ne2),'通知2全部54步索引，通知3独立完整case链接'),
               source('loader_exit_refinement.py','本项目逐通知inverse-ZF收窄，不改完整flags或外部值')],
       'evidence':[original,evidence(OUT/'validation.json','每通知NOR32输入/结果/ZF、节点等价、完整定义与原源字节')],
       'relations':links(('之前停止的符号指针','handoff-next'),('此前掩码消费者','loader-masks-source'),('原始V读取别名','dword-read-opaque'),('后继差异','exit-next')),
       'unknowns':['通知2/3选源相同不表示通知/flags/保存值被合并。','B/A是本批编码源的preferred地址，不是玩法对象名或窗口常量。','读取原DLL编码字节并非读取实机U/V或确认游戏动作执行。']},
      {**common,'id':'exit-rsi','title':'新RSI倒读布局：42条源交接后四类效果继续25步',
       'kind':'algorithm_reconstruction','status':'inferred',
       'summary':'R9保存游标交给RDI，RSI倒向源、R8 key、R11目标。原DWORD50c8747c解到197fb2f5/key1671900ba；后续21次上下文搬运、常量1、帧读取2、ADD64 1。常量/帧几何仅提交JA taken，未启用false-arm修复。',
       'code':[assembly(graph(rsi['initial']['source_switch']),'原42条/152B固定源交接'),block(rsi['initial']['source_switch'],'源指针/DIR64/原DWORD及F−8 key残留'),
               *[assembly(graph(row),'原RSI具名效果 '+kind) for kind,row in rsi_reps.items()],
               *chunks(rsi['steps'],'25个完整RSI步骤及效果'),
               source('loader_exit_switch_model.py','本项目固定源profile与纯整数decoder'),
               source('loader_exit_rsi_model.py','本项目显式RSI具名合同与四类纯公式')],
       'evidence':[original,evidence(OUT/'validation.json','布局方向、源字节/key、1B/8B/4B单位、ADD flags活跃区及保存区读写')],
       'relations':links(('之前R10倒读','loader-resume-classic'),('当前范围','exit-scope'),('下一cursor-push','exit-next')),
       'unknowns':['RSI只是明确的寄存器布局名，本项目函数/recipe名不是原游戏源码名称。','BSR R8W,R8W和BSR DX,BP的条件未定义scratch结果不求具体值，各自完整覆盖/flags重写边界单列。','25步后新cursor-push仍未提交，不能由候选JA taken推断修复已执行。']},
      {**common,'id':'exit-bsf','title':'attach新NAND64：BSF R11W,SP在PUSH/POP间保持为死值',
       'kind':'algorithm_reconstruction','status':'inferred',
       'summary':'新53条/158B固定NAND64 profile在保存key后以SP作16位BSF源，POP R11完整覆盖scratch。当前S mod16=0、F−2112，BSF时RSP=F−8，故SP mod16=8而非零；规则仍保留SP==0时目的未定义的边界，不推具体BSF结果。',
       'code':[assembly(graph(bsf),'原53条NAND64/SP BSF与精确key保存恢复'),block(bsf_records,'条件未定义scratch与覆盖/flags边界原文'),
               block(bsf,'首个具名NAND64效果、原编码与key高位'),
               *chunks(trace_index(attach),'attach全部90步索引，完整effects见case链接'),
               source('loader_exit_bitlogic_model.py','本项目完整profile与source_stack_fact，未放宽旧guard')],
       'evidence':[original,evidence(OUT/'validation.json','原BSF16编码、SP模事实、PUSH/POP间数据/flags隔离与独立NAND公式')],
       'relations':links(('旧NAND的另一个BSF','loader-masks-write'),('原符号栈几何','entry-role-scope'),('后继DWORD缺口','exit-next')),
       'unknowns':['SP低4位非零仅是当前条件几何的推论，不是实际栈地址或所有SP的假设。','具名NAND效果不依赖为scratch BSF补值；原生flags的未投影部分继续未知。','90步不构成真实游戏FPS、延迟或触发速度收益。']},
      {**common,'id':'exit-next','title':'五个精确终态与三条无原文件目标字节的原生边界',
       'kind':'research_map','status':'unknown',
       'summary':'通知0/V!=1重遇已审RDI→R10源profile但当前条件不同；RSI停新cursor-push，attach停新DWORD帧push；通知2/3的U!=0分支到旧返回尾候选，旧U==0 guard不适用。三条V==1原生目标RVA96a854已定位但原PE无raw。',
       'code':[*chunks([{'id':c['id'],'condition':c['condition'],'mode':c['mode'],'constraints':c['constraints'],'frontier':c['frontier']} for c in cases],'五个完整条件终态与拒绝原因'),
               *[assembly(graph(c['frontier']),'尚未提交的下一候选 '+c['id']) for c in (ne0,rsi,attach,ne2)],
               block([{'id':r['id'],'target_mapping':r['target_mapping'],'proof_limits':r['proof']['limits']} for r in n['reports']],'三个原生边界目标体缺口'),
               source('loader_exit_engine.py','本项目稀疏字节具名效果引擎，新RSI方向显式限定'),
               source('validate_loader_exit.py','独立原位、公式、flags、别名和固定原生边界验收')],
       'evidence':[original,evidence(OUT/'summary.json','5活动终态'),evidence(OUT/'native-boundaries.json','3个目标精确但缺raw的原生边界')],
       'relations':links(('本批范围','exit-scope'),('原生恢复矩阵','exit-native'),('已有通知0交接','loader-resume-source'),('旧U==0返回审查','loader-masks-return'),('完整链缺口','chain-coverage'),('玩法窗口缺口','combat-window-evidence-gap')),
       'unknowns':['重复RVA不代表相同状态或循环；不同U/V/通知条件必须继续分别审查。','新DWORD写入必须单独保留4B宽度与相邻字节，不能套QWORD帧push。','完整映像、metadata、方法注册、玩法执行/准确判定窗口和服务端实现仍未恢复。']}
    ]
    for entry in entries:
        for code in entry['code']:assert len(code['content'])<=200000,(entry['id'],code['label'])
    (DOC/'reference/entries-core-loader-exit.json').write_text(json.dumps(entries,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    table='\n'.join(f"| [{c['id']}]({url(m['path'],'../../')}) | {len(c['steps'])} | {c['mode']} | {c['frontier']['state']['handler_rva']} | {c['frontier']['state']['source_cursor_rva']} | {c['frontier']['state']['rolling_key_hex']} | {c['frontier']['state']['saved_cursor_offset_from_S']} / {c['frontier']['state']['frame_offset_from_S']} |" for c,m in zip(cases,s['cases']))
    pop_table='\n'.join(f"| {row['register']} | {row['offset_from_S']} | {row['instruction']['rva']} | {row['value']['symbol']} |" for row in proof['pop_reads'])
    source_table='\n'.join(f"| {c['constraints']['reason']} | {c['steps'][0]['source_reset']['preferred_pointer_hex']} | {c['steps'][0]['source_reads'][0]['rva']} / {c['steps'][0]['source_reads'][0]['file_offset']} | {c['steps'][0]['source_reads'][0]['raw_hex']} | {c['steps'][0]['result']['next_target_rva']} |" for c in (ne0,ne2,ne3))
    report=f'''# 原生交接边界、通知掩码消费与RSI续流

第三十六阶段，2026-10-24。五条活动续流共268个具名效果步骤：V!=1通知0为45、通知2/3各54，通知0/U==0的新RSI布局25，attach90。另1次RSI固定源前缀、3条新40指令原生交接边界、2条旧返回分别记账。原GameAssembly.dll SHA256 `{s['source']['sha256']}`；原目录只读，标准DLL加载、x64 ABI、flat64、正常完成及映像/栈分离等条件继续保留。

## V==1已到固定原生恢复尾，目标体仍缺

通知0/2/3的U!=0且V==1三个父状态分别审查同一40指令/101B固定尾部。0x197c679a的MOV RSP,R9从S−64开始读取，随后15个GPR和一份flags恰好消费S−64..63；各家族恢复后的最后写均为对应POP。RET@0x197a174d消费S+64，若正常完成则RSP=S+72。

该槽由父具名步骤索引46的preferred VA常量0x18096a854、47的DIR64 delta与48的ADD64构成，索引49..65没有覆盖S+64..71的写或copy。因此目标是加载基址B+RVA0x96a854。原PE的.text为virtual-only/raw_size0，目标原文件指令未取得；这只是精确条件交接边界，不能当作目标体恢复或实机RET成功。

下表为通知0的完整恢复顺序；通知2/3的各自矩阵及值表达式均保存在独立边界产物中，RDX低32保留各自通知，没有复制case0的值替代另外两条。

| 目的家族 | S相对源槽，byte | 原POP RVA | 保存值来源标签，非实测值 |
| --- | --- | --- | --- |
{pop_table}

RAX取回U!=0快照但没有具体值；U64非零不能推出低32位DLL BOOL一定为TRUE。RCX取回加载基址，R8为未知lpvReserved，RBP为S+112地址而非已证明原入口RBP。entry_RSP仍是S+152，因此本尾部不是返回原caller的证明。

POPFQ来自S−40保存的两份旧32位flags合成：ADD32快照掩码0x815提供CF/PF/AF/OF，NAND32快照提供其余选择位，包括ZF/SF。完整未知位保留，它不是原入口RFLAGS；POPFQ之后无算术flags写，但权限/保留位、IF/IOPL/RF/VM不能等同于无条件完整64位赋值。完整原图、目标构造及后续无覆盖审计见[原生边界参考](reference/index.html#entry=exit-native)。

## V!=1逐通知收窄后，真正消费B/A/A编码源

父步骤索引87分别得到NOR32(~reason,~reason)=reason：通知0结果0/ZF1，通知2结果2/ZF0，通知3结果3/ZF0。本批对每case仅替换该完整反ZF表达式的5个节点，涉及S−448、S−408、S−80三个8B单元；完整flags、U/V定义、原V!=1条件与V读取前字节别名保持，没有新增V分区。

因此通知0选择B=0x198e7c184，通知2/3选择A=0x198e32d54。每条首个具名source_reset重新证明raw-zero DIR64及保存指针，从指针−4读取原DWORD；当前内存变化只发生在符号S字节字典中。

| 通知low32 | preferred源指针 | 原DWORD RVA / file offset | 原字节 | 下一RVA |
| --- | --- | --- | --- | --- |
{source_table}

45/54/54个后继步骤分开保留原通知与保存值，不能因为通知2/3选源相同就合并语义。完整before/after与源消费者见[逐通知参考](reference/index.html#entry=exit-refine)。

## RSI倒读布局只启用实际四类效果

原0x19868617的42条/152B固定profile从R9保存区消费指针0x198e5955f+Δ，推进saved8B；输出RSI倒向编码源、RDI保存游标、R8滚动key、R11目标。DIR64字段RVA0x19831cfc/file0x74410fc，anchor0x19831d10。原DWORD位于RVA0x18e5955b/file0x6a6895b，字节50c8747c，解码delta−223771到0x197fb2f5/key0x1671900ba。JMP R11在F−8留下key，F不变。

后续25步为21次上下文QWORD搬运、常量1次、帧读取2次、ADD64 1次。transport/frame各先读1B偏移再倒向读4B分发；常量读8B再读4B，低8/低32和完整64位key更新分别保持。常量/帧的自然几何仅提交JA taken，false-arm修复禁用。

帧形状的BSR R8W,R8W位于PUSH/POP R8间，saved key只由DWORD栈XOR更新；ADD形状的BSR DX,BP目的由MOVSXD完整覆盖，其flags先被ADD64重写再保存。两种条件未定义scratch均不求具体值。原图、25步完整效果、纯整数decoder与本项目接口见[RSI参考](reference/index.html#entry=exit-rsi)。

## attach：SP输入的BSF与新NAND64

原0x1982294f的53条/158B固定NAND64 profile复用已审decoder，但PUSH R11后出现BSF R11W,SP@0x19846fbd；POP R11@0x19846fcc完整覆盖scratch。中间DWORD[RSP]的XOR只更新保存key的低32位，未以scratch目的替代它。

当前S mod16=0、F=S−2112，BSF时RSP=F−8，因此SP mod16=8，条件下可排除SP==0。`source_stack_fact`只给模事实，不取得实际栈地址或具体BSF结果；规则仍保守记录SP==0时目的未定义的边界，不为所有SP作非零假设。

attach继续90步，期间还消费已有source reset，并精确保持DWORD传送/读取及QWORD间接写入的各自宽度。原位合同与全部90步骤索引见[BSF参考](reference/index.html#entry=exit-bsf)。

## 精确终态与下一研究路径

五条均在无已审具名规则处停止，未提前提交下一候选。saved/F相对S的单位为byte，RVA不是时间或游戏帧。

| 完整case | 步骤 | mode | 下一RVA | 源RVA | key | saved / F，byte |
| --- | --- | --- | --- | --- | --- | --- |
{table}

- 通知0/V!=1重遇0x197f732b的既有38条源prefix，当前U/V条件不同；重复入口不是相同状态或循环，下一模块可按新父证据复用。
- RSI的0x19853328是新cursor-push候选；当前saved64→56应保存S+64地址，候选JA为56>−128，但本轮没有提交它或false-arm repair。
- attach的0x198aec5e是新DWORD帧push候选；4B写不能套8B规则，邻接字节、1B偏移及4B分发需要单独审查。
- 通知2/3且V!=1到0x198be7f7旧38条尾部候选，但U!=0，旧审查只覆盖U==0。当前RAX应保留U，flags来自本批索引30 ADD64及48回填，RET槽S+152仍未知；本批未提前审查这组新条件，不能声称TRUE返回。

三条新V==1原生边界与两条旧返回均不放进268步骤。目标体缺raw、完整映像/metadata、方法注册和玩法消费者仍是后续缺口，详见[停止边界](reference/index.html#entry=exit-next)。

## 开发接口与集中验收

| 本项目接口 | 用途 | 边界 |
| --- | --- | --- |
| review_return(graph,case) | 固定40条恢复矩阵、flags来源和构造RET目标 | 各case独立；不执行目标、不冒充原caller返回 |
| refine_seed(seed,parent) | 逐通知替换NOR32反ZF的5节点/3单元 | 原定义/完整flags/V别名不改，不新增fork |
| recognize_switch / switch_dispatch | 固定42条RSI交接和纯整数源decoder | whole DLL、原位/边、DIR64及指针证明分别核验 |
| recognize_rsi / rsi_specs | 四种实际RSI具名效果 | 显式寄存器合同、位宽、flags活跃区及尾形状 |
| source_stack_fact | SP模16及非零条件事实 | 不读取栈，不给scratch结果补值 |
| recognize_bitlogic / bitlogic_specs | 固定SP/BSF NAND64新形 | 与旧guard分开，原位数据/flags死值边界单列 |
| validate_loader_exit | 原字节、独立公式、影子字节和原生边界验收 | 数学样例非实机值，父哈希闭包必须一致 |

函数/recipe名属于本项目研究工具，未作为原游戏函数名或完整业务源码。复现顺序为`loader_exit_probe.py`、`validate_loader_exit.py`、`build_loader_exit_reference.py`，随后由主线程重建离线页面并做交互验收。

validator SHA256 `{v['validator_sha256']}`。{v['base_sample_attempts']}个基环境尝试中，活动路径接受{v['active_accepted_samples']}、新原生边界接受{v['native_accepted_samples']}，共{v['accepted_mathematical_samples']}；已知别名冲突拒绝{v['alias_incompatible_samples_rejected']}。这些是反例核验样例，不是U/V穷举；本批V读前已知字节数只出现0或4，1..3未在当前基环境出现，原约束仍继承。

{v['conditional_step_checks']}个影子步骤检查、{v['native_pop_value_checks']}个原生弹出值检查、{v['formula_boundary_cases']}个公式检查通过。拒绝样例分为形状{counts['shape_negative_fixtures']}、原生边界{counts['native_negative_fixtures']}，合计{counts['total_negative_fixtures']}，两类分别记账。{v['literal_repair_profiles_reviewed']}个repair profile只作固定字节审查，本批没有提交自然false-arm修复。完整计数及哈希闭包见[validation](../../artifacts/game-research/core-loader-exit/validation.json)。

{v['different_native_instruction_addresses']}个原地址包含既有重叠、固定前缀、尾部及下一候选，不是恢复的方法数。页面验收记录在[实现记录](core-loader-exit-progress.md)。没有执行游戏/DLL、获取实机U/V或验证FPS/输入延迟收益。
'''
    (DOC/'core-loader-exit.md').write_text(report,encoding='utf-8')
    print(json.dumps({'entries':6,'active_cases':5,'named_steps':268,'native_boundaries':3,'carried_returns':2,
        'source_prefix_instances':1,'report':'docs/performance/core-loader-exit.md'},ensure_ascii=False))


if __name__=='__main__':main()
