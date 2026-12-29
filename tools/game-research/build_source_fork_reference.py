"""Publish48 conditional source forks and the new R10 role contract."""
from pathlib import Path
import hashlib
import json

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-source-forks'
DOC=ROOT/'docs/performance'


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def block(v,label):return {'language':'json','label':label,'sourceKind':'raw_excerpt','content':json.dumps(v,ensure_ascii=False,indent=2)}
def source(n,label):return {'language':'python','label':label,'sourceKind':'project_source','content':(TOOLS/n).read_text(encoding='utf-8')}
def evidence(p,detail):return {'path':str(p.relative_to(ROOT)).replace('\\','/'),'sha256':sha(p),'detail':detail}
def assembly(g,label):return {'language':'asm','label':label,'sourceKind':'disassembly','content':'\n'.join(f"RVA {r['rva']} | file {r['file_offset']} | {r['bytes']:<24} {r['mnemonic']} {r['operands']}" for b in g['blocks'] for r in b['instructions'])}


def main():
    s,v=read(OUT/'summary.json'),read(OUT/'validation.json')
    assert v['passed'] and v['validator_sha256']==sha(TOOLS/'validate_source_forks.py')
    for item in s['helper_hashes']+s['dependencies']+v['independent_helpers']:assert sha(ROOT/item['path'])==item['sha256']
    for path,expected in v['outputs_sha256'].items():assert sha(ROOT/path)==expected
    cases=[read(ROOT/m['path']) for m in s['cases']]
    r10,nonzero,zero=[next(c for c in cases if c['id']==name) for name in ('b0-a00','b1-a00-uz0','b1-a00-uz1')]
    original={**s['source'],'detail':'原GameAssembly.dll原位字节只读；不是游戏源码或运行数据。'}
    common={'module':'条件源分叉与R10布局','sources':[{'title':'第二十五阶段技术报告','url':'../core-source-forks.md'},
        {'title':'全部48情况与步骤','url':'../../../artifacts/game-research/core-source-forks/summary.json'},
        {'title':'集中独立核验','url':'../../../artifacts/game-research/core-source-forks/validation.json'}]}
    links=lambda *items:[{'label':a,'target':b} for a,b in items]
    graph=lambda row:read(ROOT/row['handler_file'])['graph']
    entries=[{**common,'id':'forks-scope','title':'条件源分叉：48情况，R10各20步、正向各44步','kind':'research_map','status':'observed',
      'summary':'沿冻结Phase24继续：B=0的16对齐保留一源，B=1每对齐保留U==0/U!=0两源，共48情况；48次源切换后继续1728条件步骤，无新外部读取。2464不同原指令地址含旧重叠/下一候选，不是恢复函数数量。',
      'code':[block({k:val for k,val in s.items() if k not in ('cases','helper_hashes','dependencies')},'范围与具名数据效应限制'),
              block({k:val for k,val in v.items() if k not in ('outputs_sha256','independent_helpers','next_contracts')},'原位/数学/字节影子集中核验')],
      'evidence':[original,evidence(OUT/'summary.json','48情况、1728后继步骤、48切换及停止状态'),evidence(OUT/'validation.json','768切换契约、512收窄等价、27648后继步骤与29拒绝样例')],
      'relations':links(('上阶段源选择','mixed-source-select'),('源切换API','forks-switch-api'),('谓词收窄','forks-predicate-refinement'),('新R10布局','forks-r10-rules'),('下一形状','forks-next-shapes')),
      'unknowns':['条件拆分没有采集U，正常完成、无异步改写等条件仍适用。','没有新增玩法方法、判定窗口或游戏性能验收结果。','全链路Reader/方法注册与服务器实现仍缺。']},
      {**common,'id':'forks-switch-api','title':'两套原源切换：46/52指令、DIR64抵消、三个真实编码DWORD','kind':'algorithm_reconstruction','status':'inferred',
      'summary':'原movabs零字段分别位于RVA0x198af591/0x19871722，均有DIR64类型10。装载后成为delta，从加载源指针减去后得到首选VA用于key；DWORD仍从原加载源地址读。三个源都在磁盘有raw字节。',
      'code':[assembly(graph(r10['initial']['source_switch']),'RDI→R10源/R9保存/R11 key/RDI目标的46指令原图'),
              assembly(graph(zero['initial']['source_switch']),'R8源重设/R11保存/RDI key/RBP目标的52指令原图'),
              block([c['initial']['source_switch'] for c in (r10,nonzero,zero)],'三个实际原编码、delta字段、后继、key和栈槽残留'),
              source('source_fork_model.py','本项目固定profile/公式/新R10规则，名字不属于游戏原方法')],
      'evidence':[original,evidence(OUT/'validation.json','手工PE节表/重定位目录、98原指令全签名、原DWORD与独立公式')],
      'relations':links(('源指针条件来源','mixed-source-select'),('当前范围','forks-scope'),('后继R10传送','forks-r10-rules')),
      'unknowns':['raw零不等于装载后零；未把虚拟区缺失数据补零。','只审查完整固定profile，不提供通用寄存器重命名或原生仿真。','三个原DWORD是编码数据，不能解释为动作ID、判定时长或游戏函数签名。']},
      {**common,'id':'forks-predicate-refinement','title':'只收窄P这一位：U==0/U!=0分别续流，U和完整flags仍保留','kind':'methodology','status':'inferred',
      'summary':'refine_term仅把已证的extract(flags,6,1)=P改为该分支的0或1，化简其mask表达式；U的opaque符号和flags整字不替换。每个正向case仅3个cell表达式变化；字节内容在对应U条件下与父快照等价。',
      'code':[block([{'id':c['id'],'condition':c['condition'],'audit':c['initial']['refinement_audit'],'switch':c['initial']['source_switch']} for c in (nonzero,zero)],'同一父case保留两条件；并未填充U真实值'),
              source('source_fork_probe.py','源选择、原位读取、48个唯一分支身份与完整后继保存'),
              block({'refinement_fixtures':v['predicate_refinement_fixtures'],'equivalence_checks':v['predicate_memory_equivalence_checks'],'byte_checks':v['initial_shadow_byte_checks']},'原快照/收窄快照在条件下的数学核验')],
      'evidence':[original,evidence(TOOLS/'source_fork_model.py','exact单bit extraction替换；U/完整flags/其它位不替换'),evidence(OUT/'validation.json','512快照等价、585088初始字节检查与10个精确收窄fixture')],
      'relations':links(('P来源','mixed-word-shift'),('mask选择式','mixed-source-select'),('具体分发API','forks-switch-api')),
      'unknowns':['U==0是分支条件，不是已观察到真实U等于0。','U!=0保留所有非零64位可能，未指定某一个代表值为实际数据。','分支身份写入新flags/snapshot标识，避免不同分支被同名状态合并。']},
      {**common,'id':'forks-r10-rules','title':'新R10数据链：19次qword传送、一个常量；JMP/RET残留区分','kind':'algorithm_reconstruction','status':'inferred',
      'summary':'新角色为R10正向编码源、R9保存游标、R11 key、RDI目标。byte选择frame槽，后续19次传送和一个qword常量都逐原角色审查；常量NOT/NEG/INC/NOT/NEG等价于x+3 mod2^64。',
      'code':[assembly(graph(r10['steps'][0]),'第一条新R10传送原图：PUSH RDI/RET'),
              assembly(graph(r10['steps'][1]),'第二条新R10传送原图：JMP RDI'),
              assembly(graph(r10['steps'][19]),'新R10常量与JA两分支原图；此case仅投影已证JA=true'),
              block([r10['steps'][j] for j in (0,1,18,19)],'byte槽、低8/低32 key、qword值与原F-8残留'),
              source('fork_recipe_engine.py','在冻结Phase24引擎副本上仅扩展准备case/身份/R10模式')],
      'evidence':[original,evidence(OUT/'validation.json','353活跃区间、16 flags、低位key破坏/额外内存或push均拒绝，7920公式边界')],
      'relations':links(('布局入口','forks-switch-api'),('下一frame规则缺口','forks-next-shapes')),
      'unknowns':['scratch LAHF仅在正常完成/支持64位LAHF条件下保留，不据此生成flags值。','新R10 false搬移分支未投影；所有已提交JA都经各自S/F证明为true。','20步属于数据效应投影，不能称为20个恢复出的游戏动作函数。']},
      {**common,'id':'forks-next-shapes','title':'下一原形状：R10帧读取，以及U两路再次切换不同编码源','kind':'research_gap','status':'unknown',
      'summary':'R10停于RVA0x19835c6f/源0x12b75345；U!=0路停0x197dd002，保存顶是0x198e58e5e+delta；U==0路停0x1988e09b，保存顶是0x198e7c4de+delta。保留48终态，下一契约尚未验收。',
      'code':[block(v['next_contracts'],'48种真实保留的条件终态；mode描述当前契约'),
              assembly(graph(r10['frontier']),'下一R10 byte/frame压栈形状，未投影'),
              assembly(graph(nonzero['frontier']),'U!=0路下一切换形状，未验收'),
              assembly(graph(zero['frontier']),'U==0路下一切换形状，未验收'),
              source('validate_source_forks.py','独立PE/重定位、整数公式、收窄与字节影子完整实现')],
      'evidence':[original,evidence(ROOT/r10['frontier']['handler_file'],'新frame与false分支未套用旧规则'),evidence(ROOT/nonzero['frontier']['handler_file'],'非零路保留原图和拒绝原因'),evidence(ROOT/zero['frontier']['handler_file'],'零路保留原图和拒绝原因')],
      'relations':links(('本模块范围','forks-scope'),('新R10已审查规则','forks-r10-rules'),('总体缺口','chain-coverage')),
      'unknowns':['下一三形状尚未投影；没有因旧后半段相似就接受新前缀/寄存器契约。','完整VM、Reader、方法注册及玩法执行/准确窗口仍缺。','真实游戏运行和软件性能收益验收仍按用户要求暂缓。']}]
    (DOC/'reference/entries-core-source-forks.json').write_text(json.dumps(entries,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    source_rows='\n'.join(f"| {c['condition']['U_condition'] or 'B=0'} | {c['initial']['source_switch']['result']['normalized_key_hex']} | {c['initial']['source_switch']['source_read']['raw_hex']} | {c['initial']['source_switch']['result']['next_target_rva']} | {c['initial']['source_switch']['result']['rolling_key_hex']} |" for c in (r10,nonzero,zero))
    state_rows='\n'.join(f"| {c['id']} | {len(c['steps'])} | {c['frontier']['state']['handler_rva']} | {c['frontier']['state']['source_cursor_rva']} | {c['frontier']['state']['saved_cursor_offset_from_S']} | {c['frontier']['state']['frame_offset_from_S']} |" for c in cases)
    report=f'''# 条件源分叉、重定位抵消与R10布局

第二十五阶段，2026-10-23。原GameAssembly.dll SHA256 `{s['source']['sha256']}`；游戏目录只读，无DLL加载、游戏运行或进程内存采样。继承Phase24冻结证据，不能把以下工具函数名当作恢复出的游戏C#方法。

## 已完成范围

保留48情况：B=X!=1的B=0类16种S mod16各一源；B=1类每对齐保留U==0/U!=0两源。48次源切换后，新R10正向布局各20步，原正向两路各44步，共1728后继条件步骤（若含切换为1776实例）。两个切换profile共98原指令，连同后继和下一候选共2464不同原指令地址，有旧重叠，不能当作新增2464个函数。

本阶段没有新外部读取。U沿原单次快照保留，原X与U没有被认定相同。真实游戏/输入延迟/帧数提升验收仍暂缓，软件ZIP保持原快照。完整Reader/方法注册、玩法函数/准确窗口和服务器实现仍未恢复。

## 可复用开发API

| 项目函数 | 参数 / 返回 | 责任与限制 |
| --- | --- | --- |
| recognize_switch(graph) | 原候选图 → profile或拒绝 | 46/52条完整byte/文本/RVA签名；原相对边及终态单独核对 |
| switch_dispatch(recipe, preferred, word) | recipe、首选VA64、原DWORD32 → normalized key64、offset/sign32、后继RVA/key64 | 两个固定整数公式；不是任意原生代码执行器 |
| refine_term(t, predicate, bit) | 已证1位extract、bit0/1 → 新term | 仅替换完全相同的P表达式，保留U、flags整字及其它位 |
| refine_memory(memory, predicate, bit) | 单一S字节字典 → 收窄副本 | 不改变cell范围，不覆盖原快照；保存条件与来源 |
| prepare_cases(prior, raw, pe, out) | 冻结32父状态与原文件 → 48唯一seed | 验raw-zero DIR64、读三个原编码源、保存残留/新契约 |
| recognize_r10_context(graph) | 原图 → transport proof | R10源/R9保存/R11 key/RDI目标，JMP或PUSH/RET各自审查 |
| r10_dispatch(key, operand8, word32, targetRVA) | → frame byte槽、key、offset、后继 | byte链选择qword帧槽；key先改低8位再改低32位 |
| recognize_r10_constant / r10_constant_dispatch | 原图或key64/operand64/word32/targetRVA → proof或value/key/后继 | 原NOT/NEG/INC/NOT/NEG等价x+3 mod2^64；JA条件逐case验证 |
| fork_recipe_engine.run_stage(...) | 已审查seed及具名固定规则 → steps/final_memory/frontier | 从Phase24引擎副本扩展case输入、分支ID和R10模式；旧helper不改 |

完整实现及原汇编在[离线API参考](reference/index.html#entry=forks-scope)，源码：[source_fork_model.py](../../tools/game-research/source_fork_model.py)、[source_fork_probe.py](../../tools/game-research/source_fork_probe.py)、[fork_recipe_engine.py](../../tools/game-research/fork_recipe_engine.py)。

## DIR64与三源的可复核结论

RVA0x198af591和0x19871722原始8字节都是零，手工PE目录检查均为DIR64类型10。按[Microsoft PE规范](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#base-relocation-types)，加载时字段加装载差值delta。因此原代码从加载指针preferred+delta减去该字段，得到preferred作为key；真实DWORD读取仍位于加载地址，没有把零字段或无raw区当作游戏数据。

| 条件 | 源首选VA / normalized key | 原DWORD字节序列（LE） | 分发后继RVA | 新rolling key |
| --- | --- | --- | --- | --- |
{source_rows}

三源RVA分别0x12b752d6、0x18e61794、0x18e6187a，都属于.vmp1原始文件范围；读取4B后新源游标加4，保存游标加8。B=0源切换为R10源/R9保存/R11 key/RDI目标；B=1维持R8源/R11保存/RDI key/RBP目标但重设源与key。F不变，各case原几何保留。

46指令签名：`199d9391295934162ad0b341eee25d1ad861c3e27bf5032af8b83d7464bb27dc`；52指令签名：`a39918f1179328f288099cd4e45c960294a06194b54b74336aaca9a421aa2fb5`。相似旧后半段不替代新前缀验证。

## 分叉只收窄一位

父阶段已证P=extract(flags_after_second_NOR,6,1)=uint64(U==0)。当前对B=1的每个父case建立P=0和P=1两种条件，只替换term里精确的P节点并做既有64位表达式化简。每个正向case仅3个cell表达式变化；U的opaque符号、flags整字以及其它位仍保留原定义，不填入某个假定U值。

独立验证使用符合条件的数学环境：U==0路取0是该条件的必然值；U!=0路覆盖1/2/全1/高位及其它非零样例。它们不是进程采样。512次收窄前后字节等价与585088次初态影子字节检查通过，10个fixture核对其它位/U/完整flags不被替换及非法bit拒绝。

## 新R10数据链和原栈残留

19次qword传送把[R9]复制到byte解码出的[RSP+slot]并R9+=8。源R10前进1+4B；slot来自operand XOR key_low8，经DEC/ROR1/INC/NOT；先XOR R11B更新低8位，再按原DWORD变换更新key低32位。live guard保留真实部分寄存器写入，未把scratch的CDQE/LAHF误算为活跃值变换；scratch LAHF仍要求支持64位LAHF且正常完成。

一个qword常量入口将x=operand XOR key依次NOT、NEG、INC、NOT、NEG，结果x+3 mod2^64；R9-=8后存8B。原JA基于R9与F+320，16几何均证明为true，false帧修复仍未投影。

JMP RDI尾部保留F−8更新key；PUSH RDI/RET会用加载后分发目标覆盖该槽。所有步骤在同一S相对字节字典保存覆盖前值与残留，不能把一次pop视为擦除该物理字节。

## 下一形状

R10当前停RVA0x19835c6f、源0x12b75345，出现新byte选择/frame压栈。U!=0当前停0x197dd002，保存顶为0x198e58e5e+delta；U==0停0x1988e09b，保存顶为0x198e7c4de+delta，均再次变更布局。三个新形状保留原图和拒绝原因，没有假定新前缀/契约已通过审查。全部case自然到达边界，未耗256步预算。

| case | 后继步骤 | 下一RVA | 下一源RVA | 保存游标相对S / B | F相对S / B |
| --- | --- | --- | --- | --- | --- |
{state_rows}

## 集中核验与复现

2464原指令地址、270相对边、353活跃区间、16段flags和2处既定sign-extension元数据修正通过。48×16数学环境检查768源切换契约、512收窄等价、27648后继步骤、27392值读、55808字节影子存储、11520 JA；7920公式边界（包含全部byte操作数）及29个拒绝fixture通过。

```powershell
python -X utf8 tools/game-research/source_fork_probe.py
python -X utf8 tools/game-research/validate_source_forks.py
python -X utf8 tools/game-research/build_source_fork_reference.py
```

默认每case256步，允许1..2048。全部case路径/哈希在[summary](../../artifacts/game-research/core-source-forks/summary.json)，原位/公式/条件/输出哈希在[validation](../../artifacts/game-research/core-source-forks/validation.json)。这些是固定静态条件投影，以flat64、正常完成、原字节不变、无异步改写/地址回绕、映像与栈域分开为条件；没有执行任意原生指令、获取完整虚拟机/游戏源码或证明玩法时间窗口。
'''
    (DOC/'core-source-forks.md').write_text(report,encoding='utf-8')
    print(json.dumps({'entries':len(entries),'cases':48,'switches':48,'following_steps':s['total_conditional_step_instances'],'report':str(DOC/'core-source-forks.md')},ensure_ascii=False))


if __name__=='__main__':main()
