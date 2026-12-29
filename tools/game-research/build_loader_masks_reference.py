"""Publish exact loader mask consumers, source resets and key-frame repair."""
from pathlib import Path
import json
from build_dword_read_reference import read,sha,block,source,evidence,assembly

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-loader-masks'
FIX=ROOT/'artifacts/game-research/core-loader-masks-fixtures'
DOC=ROOT/'docs/performance'


def chunks(rows,label):
    """Keep complete records in bounded, readable code blocks."""
    result=[];batch=[]
    for row in rows:
        proposed=block(batch+[row],label)
        if batch and len(proposed['content'])>180000:
            result.append(block(batch,f'{label}，第{len(result)+1}组'));batch=[]
        batch.append(row)
        assert len(block(batch,label)['content'])<=200000,'A single record needs an explicit excerpt'
    if batch:result.append(block(batch,f'{label}，第{len(result)+1}组'))
    return result


def main():
    s,v=read(OUT/'summary.json'),read(OUT/'validation.json')
    assert v['passed'] and v['validator_sha256']==sha(TOOLS/'validate_loader_masks.py')
    for item in s['helper_hashes']+s['dependencies']+v['independent_helpers']:
        assert sha(ROOT/item['path'])==item['sha256']
    for path,digest in v['outputs_sha256'].items():assert sha(ROOT/path)==digest
    cases=[read(ROOT/m['path']) for m in s['cases']]
    fixtures=[read(ROOT/m['path']) for m in read(FIX/'summary.json')['cases']]
    returns=read(OUT/'return-boundaries.json')
    assert len(cases)==7 and len(fixtures)==3
    attach,nz,z,z2=[next(c for c in cases if c['id']==tag) for tag in ('dll-1','dll-0-unonzero','dll-0-uzero','dll-2-uzero')]
    count=s['total_conditional_step_instances']
    negative_count=len(v['synthetic_negative_fixtures'])+len(v['return_boundary_audit']['negative_fixtures'])
    graph=lambda row:read(ROOT/row['handler_file'])['graph']
    links=lambda *items:[{'label':a,'target':b} for a,b in items]
    writes=[r for r in attach['steps'] if r['named_operation']=='saved_write64']
    resets=[{'id':c['id'],'row':r} for c in cases for r in c['steps'] if r['recipe']=='rdi_mask_source_reset_v1']
    shifts=[r for r in nz['steps'] if r['recipe']=='reverse_shr64_bytecount_v1']
    assert writes and resets and shifts
    original={**s['source'],'detail':'原游戏DLL只读；标准DLL加载、平坦64位地址及正常完成仍为条件。'}
    common={'module':'加载掩码与实际编码源','sources':[
        {'title':'第三十三阶段报告','url':'../core-loader-masks.md'},
        {'title':'七条自然条件路径','url':'../../../artifacts/game-research/core-loader-masks/summary.json'},
        {'title':'独立核验','url':'../../../artifacts/game-research/core-loader-masks/validation.json'},
        {'title':'人工修复边界样例','url':'../../../artifacts/game-research/core-loader-masks-fixtures/summary.json'}]}
    stripped={k:x for k,x in v.items() if k not in ('outputs_sha256','independent_helpers','synthetic_negative_fixtures','frontiers')}
    refinements=[{'id':c['id'],'audit':c['initial']['refinement_audit']} for c in cases]
    entries=[
      {**common,'id':'loader-masks-scope','title':f'加载掩码与源消费者：7状态、{count}个条件步骤',
       'kind':'research_map','status':'observed','summary':f'attach {len(attach["steps"])}步，非零U各{len(nz["steps"])}步；零U通知0为{len(z["steps"])}步、通知2/3各{len(z2["steps"])}步。另3个人工几何样例只验证单步修复，不计为自然路径或实机执行。',
       'code':[block({k:x for k,x in s.items() if k not in ('cases','helper_hashes','dependencies')},'本批范围'),block(stripped,'集中验证计数与消费者审计'),source('loader_masks_model.py','本项目固定形状聚合'),source('loader_masks_probe.py','父状态准备与单独synthetic fixtures')],
       'evidence':[original,evidence(OUT/'validation.json','原字节、独立公式、混合宽度和保存区数据流')],
       'relations':links(('上一终态','loader-bits-next'),('实际源消费者','loader-masks-source'),('WORD与V状态位','loader-masks-vflag'),('保存区QWORD写入','loader-masks-write'),('key修复','loader-masks-repair'),('条件返回边界','loader-masks-return'),('下一缺口','loader-masks-next')),
       'unknowns':['实例数、地址数和样例数不是恢复的游戏方法数或实机执行次数。','完整映像、metadata、玩法方法和准确窗口仍缺。']},
      {**common,'id':'loader-masks-source','title':'通知值掩码真正送入RDI源重设：原DWORD与DIR64字段可复核',
       'kind':'algorithm_reconstruction','status':'inferred','summary':'零U路径完成(~M&A)+(M&B)，再加DIR64 delta；原0x1986184e读取该指针、推进保存游标、重设RDI及R11，从新指针减4B读取并解码分发。A=0x198e32d54、B=0x198e7c184，通知0选择B，通知2/3选择A。',
       'code':[assembly(graph(resets[0]['row']),'原47条固定源重设profile'),block(resets,'每次实际原DWORD读取、重定位字段与后继'),block(refinements,'只收窄明确反ZF节点的before/after'),source('loader_masks_refinement.py','本项目条件等价收窄'),source('loader_masks_source_model.py','本项目固定profile与解码接口')],
       'evidence':[original,evidence(OUT/'validation.json','初始状态等价、完整定义/别名保留、真实源字节与key高位')],
       'relations':links(('之前尚未合并的片段','loader-bits-word'),('通知与DLL条件','entry-role-arguments'),('完整终态','loader-masks-next')),
       'unknowns':['上述选择只限定于U==0的标准DLL通知条件。','选择编码源不证明恢复了metadata或游戏业务分支。','通知2与3只在此选择结果相同，原通知和其他状态仍保留各自来源。']},
      {**common,'id':'loader-masks-vflag','title':'非零U：新WORD6经CL/SHR消费V−1的反零标志',
       'kind':'algorithm_reconstruction','status':'inferred','summary':'原afa2用DI低16位解出WORD6，仅写2B；后续BYTE计数、SHR64及saved−6B保持不同单位。被提取的ZF来自32位V−1，因此该反ZF等价V!=1；随后完成两个常量的选择并加Δ，下一源重设仍待恢复；V受读前S别名约束，未取得实际值。',
       'code':[assembly(graph(nz['steps'][0]),'原WORD常量、低16位key与新34指令repair'),assembly(graph(shifts[0]),'原RSI/CL右移、精确flags保存与DWORD分发'),*chunks(nz['steps'],'非零U的完整后继与消费者'),source('loader_mask_word_model.py','本项目WORD/SHR形状及独立repair合同')],
       'evidence':[original,evidence(OUT/'validation.json','全部WORD输入、2B邻接字节、CL活跃区和旧flags来源')],
       'relations':links(('V−1来源','add32-width'),('组合flags来源','loader-bits-flags'),('key修复差异','loader-masks-repair')),
       'unknowns':['6是移位位数，saved调整6的单位为字节，不是毫秒或游戏帧。','没有取得U/V，没有从V!=1关系推断玩法状态。','完整RFLAGS与多位移位的未定义AF/OF仍不能填成已知值。']},
      {**common,'id':'loader-masks-write','title':'R10：新NAND掩码、旧状态位合成及SS保存区QWORD写入',
       'kind':'algorithm_reconstruction','status':'inferred','summary':'R10路径合成Phase32 ADD64(~B,0)与NOR64(~B,~B) flags的互补掩码，重新搬运上下文并消费既有R10源重设。新SS写先取8B指针和8B值，再推进saved16B；只有证明为S相对地址才写8B。',
       'code':[assembly(graph(attach['steps'][0]),'原R10 NAND64与ECX分发'),*[assembly(graph(r),'原8B SS间接写入') for r in writes[:2]],block(writes,'实际QWORD值源、S目的地址与精确覆盖'),block([r for r in attach['steps'] if r['named_operation']=='source_reset'],'attach路径的实际源重设'),source('loader_mask_boundary_model.py','本项目NAND/SIB读取/SS写入形状')],
       'evidence':[original,evidence(OUT/'validation.json','数据来源、S字节读写、前缀宽度和scratch kill')],
       'relations':links(('原基址与flags','loader-bits-imagebase'),('原S+88低DWORD','loader-consumers-read'),('下一入口','loader-masks-next')),
       'unknowns':['保存区地址尚不能命名为metadata头、游戏字段或调用参数。','写入仅为符号字节字典效果，未改写游戏或宿主内存。','条件未定义BSF目的值保留未知；其后POP完整覆盖，不为其补零。']},
      {**common,'id':'loader-masks-repair','title':'reverse修复保存key：复制前后的frame−8用途不同',
       'kind':'algorithm_reconstruction','status':'inferred','summary':'固定34指令分支保存RDI滚动key，R11编码源保持；旧frame−8先留key，新frame−8/key与frame−16/SUB flags先写入，复制256B后PUSH RBX/RET再将新frame−8改为目标。三个人工重叠几何已单列。',
       'code':[block(read(ROOT/nz['steps'][0]['handler_file'])['recognition']['repair_profile'],'原位固定repair合同'),*chunks(fixtures,'3个人工单步：原/新frame、稀疏复制和最终RET残留'),source('loader_masks_engine.py','本项目具名效果与精确key修复处理')],
       'evidence':[original,evidence(OUT/'validation.json','逐字节正向复制、未知源清除、SUB flags与复制后target写入')],
       'relations':links(('自然WORD路径','loader-masks-vflag'),('此前源游标repair','mixed-frame-repair'),('本批范围','loader-masks-scope')),
       'unknowns':['人工F=-240/-224/-208不是实际游戏frame，不能并入自然修复次数。','旧frame−8可能落入复制目的范围，复制前key事件不等于最终残留。','仅支持这个固定原位分支，不代表完整原生CPU状态已恢复。']},
      {**common,'id':'loader-masks-return','title':'通知2/3且U=0：15个寄存器、算术flags与调用者返回槽',
       'kind':'algorithm_reconstruction','status':'inferred','summary':'固定38条尾部先令RSP=S+24，弹出15个GPR及flags，RET消费S+152。RAX从保存的U取得，在当前U==0条件下为0；返回地址仍未知。此额外边界审计不增加560个命名效果步骤。',
       'code':[assembly(graph(z2['frontier']),'原MOV RSP/R8、POPs、POPFQ与RET全图'),block(returns,'两条件状态的完整恢复矩阵和证据限制'),source('loader_masks_return_model.py','本项目固定38指令尾部审查')],
       'evidence':[original,evidence(OUT/'validation.json','原位字节、每个POP后的最后写保护、flags来源及未知RET槽')],
       'relations':links(('实际选源分流','loader-masks-source'),('标准入口与S基址','entry-role-scope'),('未完成其他路径','loader-masks-next')),
       'unknowns':['尚未观测实际加载或返回；RET的具体调用者地址不在保存字节中。','POPFQ来源是本批ADD64产生的快照，不能称为原入口完整RFLAGS恢复。','算术位与权限/保留位分别处理；不能把POPFQ理解成无条件完整64位赋值。']},
      {**common,'id':'loader-masks-next','title':'加载链后继：完整条件、精确终态与停止原因',
       'kind':'research_map','status':'unknown','summary':'各case保留源RVA、key、saved/F、原图与停止原因；两条原生返回尾部另有固定边界审计，其余新候选等待下一模块。原图不能替代玩法语义或实际执行证据。',
       'code':[block([{k:c[k] for k in ('id','constraints','frontier')} for c in cases],'七个条件终态'),*[assembly(graph(c['frontier']),'下一候选 '+c['id']) for c in (attach,nz,z,z2)],source('validate_loader_masks.py','独立原字节/公式/影子字节核验工具')],
       'evidence':[original,evidence(OUT/'summary.json','后继状态、候选图与原因')],
       'relations':links(('本批范围','loader-masks-scope'),('玩法窗口缺口','combat-window-evidence-gap')),
       'unknowns':['完整映像/metadata、方法注册、攻击/闪避/振刀执行与准确窗口仍未恢复。','本批没有新增真实游戏性能或输入延迟验证。']}
    ]
    (DOC/'reference/entries-core-loader-masks.json').write_text(json.dumps(entries,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    table='\n'.join(f"| {c['id']} | {len(c['steps'])} | {c['frontier']['reason']} | {c['frontier']['state']['handler_rva']} | {c['frontier']['state']['source_cursor_rva']} | {c['frontier']['state']['rolling_key_hex']} | {c['frontier']['state']['saved_cursor_offset_from_S']} / {c['frontier']['state']['frame_offset_from_S']} |" for c in cases)
    report=f'''# 加载掩码、实际编码源与key修复

第三十三阶段，2026-10-23。七个冻结父状态继续{count}个条件步骤。原GameAssembly.dll SHA256 `{s['source']['sha256']}`。本批使用原静态字节、固定形状的整数公式与S相对字节字典；标准DLL加载、正常完成、flat64及映像/栈分离等约束继续保留。

## 两常量选择已进入实际源消费者

上一阶段零U路径取得P=反ZF、M=P−1，留下`~M&A`和`~(M&B)`两项。新RDI读取副本后NAND还原M&B，再与~M&A相加。通知0的P=0/M=全一，选B=`0x198e7c184`；通知2/3的P=1/M=0，选A=`0x198e32d54`。后续再加DIR64 delta，经F+40传送、帧加载，真正送到0x1986184e的MOV RAX,[R8]。

新47指令固定profile推进saved8B、将指针赋给RDI，把减去DIR64 delta的规范化指针放R11作为key，以RDI−4读取原DWORD。原字段0x198dbbf3为raw-zero DIR64，anchor为0x198dbc10，尾部JMP R9在F−8留下更新后的key。新源字节、文件偏移、解码增量和后继均逐次保存，不再只靠常量形似地址推断用途。

为完成该证明，仅在三个零U父memory中各3处明确反ZF节点收窄；通知与flags定义直接证明该单bit。每处before/after均保存，所有symbol_definitions、完整flags未知位、U/V和读取前别名保持。该选择不证明游戏业务方法或metadata已经恢复。

## 非零U的WORD与右移消费者

原RVA0x18e58d23、文件偏移0x6a68123的WORD `afa2`，按低16位key解码为6；WORD值解码阶段只更新key低16并写2B，随后DWORD分发更新key低32。后继CL从保存区+8只读1B，再按SHR64的6位计数掩码右移。被提取的反ZF来自Phase28的NAND32(V−1) flags，所以对应V!=1；原ADD32 flags的0x815掩码不含bit6。V依然带有读取前S字节别名条件，没有实际值。

后继令m=P−1，形成`~m&0x198e58b18`及`m&0x198e58bfe`，step30相加。因此V!=1选择前者、V==1选择后者。step33加Δ，step35写F+56，step55复制到S−80。下一0x197eab94呈源重设候选，尚未提交该效果，也未读取选中流的第一个DWORD。

WORD6的单位为移位位数，saved变化6的单位为byte，均没有时间单位。未定义scratch结果及移位AF/OF保留各自边界，不能填成常数或解释成战斗窗口。

## R10的间接QWORD写

新NAND64规则以RSI/RBX载入的8B操作数构造掩码，精确保存OR之后的flags，并保留ECX编码流。step13得到`(Phase32 ADD64 flags &0x815) | (Phase32 NOR64 flags &~0x815)`，step15写F+160；这里两份源flags均为64位操作，不能与非零U的ADD32/NAND32混用。路径还在step37/124两次消费既有48指令R10 source reset，原DWORD分别来自RVA0x18e7f089/file0x6a8e489及RVA0x123f16b3/file0xab3。

step83的0x197c45ac先读取8B目的指针S−1488及8B值B（加载基址），再令R9增加16，用原SS前缀`3648892e`向S−1488..−1481写QWORD。引擎只接受已证明的S相对地址，精确记录被覆盖8B；没有宿主或游戏内存写入。实际值和来源见[API条目](reference/index.html#entry=loader-masks-write)。

## 保存key的固定修复分支

新reverse WORD/SHR共用34指令repair，与旧RDI源游标repair有实质区别：RDI是滚动key，R11源游标保持。新F=`align_down(saved_after−128,16)−256`；旧F−8先留key，新F−8保存key、新F−16保存SUB flags，复制旧F开始的256B到新F，最后PUSH RBX/RET把新F−8改成目标。

三个独立synthetic fixture使用F−240/−224/−208，saved80→78，新F皆−320，复制重叠176/160/144B；源22B已知、234B未知。正向复制向低地址，不覆盖尚未读取的源；未知源必须清除旧目的数据。旧F−8在复制目的范围内，因而复制前key事件不能称为最终残留。人工样例只验此分支，不混入七条自然路径的步骤或修复次数。

## 已审查的条件返回边界

通知2/3且U==0的两条路径在0x198be7f7到达固定38指令恢复尾部。MOV RSP,R8把原生栈指向S+24，随后弹出15个GPR和一份flags，恰好消费S+24..151。每个寄存器的最后写均为对应POP；未定义BSWAP BP被紧邻POP RBP完整覆盖。

RAX来自S+32的U，在当前U==0条件下为0；RCX恢复加载基址，RDX低32恢复各自通知值且高32未知，R8恢复未知lpvReserved。POPFQ的S+64来自本批step59的ADD64(S+80,0x40) flags，经step77回填，并非原入口RFLAGS。POPFQ之后没有算术flags写入；权限与保留位不能按不受限制的64位赋值解释。

16次QWORD弹出后RSP=S+152，按冻结入口关系这就是entry_RSP。RET若正常完成会消费S+152并令RSP=S+160。返回槽当前未知，原调用者地址不能虚构；没有观测实机成功返回。本项单独记为两条条件返回边界，不增加560个命名效果步骤。见[恢复矩阵与原字节](reference/index.html#entry=loader-masks-return)。

## 开发接口

| 本项目接口 | 作用 | 关键边界 |
| --- | --- | --- |
| recognize_boundary / boundary_specs | NAND64、SIB QWORD读取与SS QWORD写 | 完整活跃区、前缀、精确分发尾部 |
| recognize_word / word_specs | reverse WORD常量及CL/SHR消费者 | 2B常量、1B count、低16/32位key分别保留 |
| review_reverse_key_repair | 固定34指令修复合同 | 保存key而非源游标，copy后target残留 |
| recognize_source / source_specs | 新47指令RDI源重设 | raw-zero DIR64、倒向−4B、JMP残留key |
| refine_seed | 有证据的反ZF节点收窄 | 每处before/after，完整定义及其他未知位保留 |
| review_return | 38指令原生恢复尾部与保存值来源 | 15GPR/flags分别核验，返回地址仍未知 |
| run_stage / validate_loader_masks | 固定效果投影及独立核验 | 原DLL只读；数学环境不当作实际内存 |

原反汇编入口RVA、文件偏移、字节、研究代码、关联及未知见[开发参考](reference/index.html#entry=loader-masks-scope)。这些函数名属于本项目工具，未当成原游戏函数边界或源码名称。

## 精确终态

| case | 步骤 | 停止原因 | 下一RVA | 源RVA | key | saved / F相对S，byte |
| --- | --- | --- | --- | --- | --- | --- | --- |
{table}

## 集中验收

validator SHA256 `{v['validator_sha256']}`。{v['different_native_instruction_addresses']}个原指令地址包含既有重叠及下一候选，不是游戏方法数；{v['formula_boundary_cases']}个公式检查、{negative_count}个拒绝样例（形状69、返回边界9）及独立字节级环境通过。自然路径与3个人工修复样例分开记账；完整计数见[validation](../../artifacts/game-research/core-loader-masks/validation.json)，页面验收见[实现记录](core-loader-masks-progress.md)。

完整映像/metadata、方法注册、出刀/闪避/振刀执行与准确判定窗口仍缺，本批没有真实游戏性能或端到端延迟证据。
'''
    (DOC/'core-loader-masks.md').write_text(report,encoding='utf-8')
    print(json.dumps({'entries':len(entries),'cases':7,'steps':count,'fixtures':len(fixtures),'report':'docs/performance/core-loader-masks.md'},ensure_ascii=False))


if __name__=='__main__':main()
