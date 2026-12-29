"""Publish conditional opaque reads and continued RDI-source evidence."""
from pathlib import Path
import hashlib
import json

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-follow'
DOC=ROOT/'docs/performance'


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def block(v,label):return {'language':'json','label':label,'sourceKind':'raw_excerpt','content':json.dumps(v,ensure_ascii=False,indent=2)}
def source(name,label):return {'language':'python','label':label,'sourceKind':'project_source','content':(TOOLS/name).read_text(encoding='utf-8')}
def evidence(p,detail):return {'path':str(p.relative_to(ROOT)).replace('\\','/'),'sha256':sha(p),'detail':detail}
def assembly(g,label):return {'language':'asm','label':label,'sourceKind':'disassembly','content':'\n'.join(f"RVA {r['rva']} | file {r['file_offset']} | {r['bytes']:<24} {r['mnemonic']} {r['operands']}" for b in g['blocks'] for r in b['instructions'])}


def main():
    s,v=read(OUT/'summary.json'),read(OUT/'validation.json')
    assert v['passed'] and v['validator_sha256']==sha(TOOLS/'validate_conditional_follow.py')
    for item in s['helper_hashes']+s['dependencies']+v['independent_helpers']:
        assert sha(ROOT/item['path'])==item['sha256']
    for path,expected in v['outputs_sha256'].items():assert sha(ROOT/path)==expected
    cases=[read(ROOT/m['path']) for m in s['cases']]
    examples=[next(c for c in cases if c['boolean_value']==b and c['S_mod16']==0) for b in (0,1)]
    reverse,forward=examples
    summary={k:val for k,val in s.items() if k not in ('cases','helper_hashes','dependencies')}
    checks={k:val for k,val in v.items() if k not in ('outputs_sha256','independent_helpers')}
    original={**s['source'],'detail':'固定原DLL只读原位字节；条件投影不代表游戏执行。'}
    common={'module':'条件未知读取与RDI续流','sources':[
        {'title':'第二十三阶段完整报告','url':'../core-follow.md'},
        {'title':'全部32条件、步骤与指纹','url':'../../../artifacts/game-research/core-follow/summary.json'},
        {'title':'独立原字节/未知值/整数核验','url':'../../../artifacts/game-research/core-follow/validation.json'}]}
    links=lambda *items:[{'label':label,'target':target} for label,target in items]
    entries=[{**common,'id':'follow-scope','title':'条件续流：新RDI布局97步，正向未知值路径11步','kind':'research_map','status':'observed',
        'summary':'两类X各16种帧几何继续，共1728个条件步骤实例；67个到达layout/root、3630个不同原指令地址（含旧重叠/下一候选）。正向每case仅引入一次未知qword变量，没有取得虚拟区真实值或恢复玩法函数。',
        'code':[block(summary,'原位范围与条件模型边界'),block(checks,'集中核验结果；任意值样例不属于游戏实测数据')],
        'evidence':[original,evidence(OUT/'summary.json','32情况原始编码读取、显式值读写、条件和终态'),evidence(OUT/'validation.json','27648步骤、58624字节存储、256未知快照与256符号关系核验')],
        'relations':links(('上一布局与读取前状态','layouts-scope'),('RDI新规则','follow-rdi-rules'),('未知值的严格定义','follow-external-snapshot'),('NOR实际消费者','follow-opaque-roundtrip'),('两个下一形状','follow-next-shapes')),
        'unknowns':['条件续流不证明路径实机可达、外部读取成功或任意样例等于真实内存。','完整VM/Reader/方法注册、游戏输入/出刀/闪避/振刀执行和准确窗口仍缺。','不增加bundle解包或恢复出的玩法方法数量。']},
        {**common,'id':'follow-rdi-rules','title':'项目RDI规则：R11 key、R8保存、R9分发下的97步数据链','kind':'algorithm_reconstruction','status':'inferred',
        'summary':'按真实RDI倒向源与R11 key分别审查传送、常量、帧压栈、ADD64和游标压栈。传送byte链等价于1-(operand XOR key_low8)，帧byte链等价于operand XOR key_low8；DWORD分发仍保留各自变换。',
        'code':[assembly(read(ROOT/reverse['steps'][0]['handler_file'])['graph'],'RDI布局第一条原始传送段'),
                source('conditional_follow_model.py','本项目具名规则、整数公式与未知快照API；不是游戏原方法名'),
                block([{'step':r['step'],'recipe':r['recipe'],'result':r['result'],'value_reads':r['value_reads']} for r in reverse['steps'][19:32]],'常量/delta/保存地址的实际来源片段')],
        'evidence':[original,evidence(TOOLS/'conditional_follow_model.py','具名关键效应/活跃写集合/内存宽度/flags/边审查'),evidence(OUT/'validation.json','15660独立边界公式，包含全部byte操作数')],
        'relations':links(('进入此布局的原切换','layouts-next-registers'),('全模块范围','follow-scope'),('下一逻辑形状','follow-next-shapes')),
        'unknowns':['函数名rdi_dispatch等由本项目命名，不是恢复出的原游戏C#导出。','逐case保留S/F几何；所有已提交JA差正，最小104 byte，未投影新布局false搬移路径。','RDI末端新64位逻辑尚未审查，不套用旧布局角色。']},
        {**common,'id':'follow-external-snapshot','title':'未知读取变量U：单次快照、正常完成条件与实际内存分开','kind':'methodology','status':'inferred',
        'summary':'原MOV从0x18f7038d0+delta读取8字节。磁盘无raw，项目只用U表示该次读取正常完成时的任意64位结果。保留原地址表达式与MOV RVA0x19892fab，不补零、不做进程读取；同址未来读取不默认等于U。',
        'code':[assembly(read(ROOT/forward['steps'][0]['handler_file'])['graph'],'原外部读取及分发，全部字节保留'),
                block(forward['steps'][0],'条件读取的定义、原地址、source word、后继和符号存储'),
                source('conditional_follow_probe.py','本项目条件续流：未知变量及明确停止条件')],
        'evidence':[original,evidence(ROOT/forward['steps'][0]['handler_file'],'原MOV及地址/key守卫；读取值未进入本段DWORD分发算式'),evidence(OUT/'validation.json','256条件未知值环境、3个新鲜性/隔离检查；不是内存采样')],
        'relations':links(('上一明确无raw边界','layouts-virtual-read'),('未知值实际消费者','follow-opaque-roundtrip'),('全模块范围','follow-scope')),
        'unknowns':['U没有数值结论；合成检查中的0/1/全1/高位等仅是数学样例。','U为本次64位虚拟区读取，X为最初RDX保存快照的低32位，二者没有已证等同关系。','以普通平坦64位、正常完成及映像/栈存储域分开为条件，不证明该读取在真实游戏成功或内容稳定。']},
        {**common,'id':'follow-opaque-roundtrip','title':'未知qword消费者：U → NOR(U,U)=~U → NOR(~U,~U)=U','kind':'algorithm_reconstruction','status':'inferred',
        'summary':'原帧槽112复制U两次。step4的两NOT/AND等价于NOR，结果~U；通过S+72指针的显式SS读取再次得到~U，step8的另一段NOR还原U。首段ZF等价U==UINT64_MAX，次段ZF等价U==0，两个完整flags不能混同。',
        'code':[assembly(read(ROOT/forward['steps'][4]['handler_file'])['graph'],'第一次原NOR：两次NOT、AND和PUSHFQ'),
                assembly(read(ROOT/forward['steps'][7]['handler_file'])['graph'],'原SS前缀/S相对qword读取'),
                assembly(read(ROOT/forward['steps'][8]['handler_file'])['graph'],'第二次原NOR与分发'),
                block([forward['steps'][j] for j in (1,2,3,4,6,7,8,9,10)],'实际值传送、地址与符号结果；没有填写U')],
        'evidence':[original,evidence(OUT/'validation.json','256次符号原形/两ZF关系、256次S相对地址与完整字节shadow检查')],
        'relations':links(('U来源','follow-external-snapshot'),('后续混合宽度缺口','follow-next-shapes')),
        'unknowns':['这些是底层位运算与数据消费者，没有证据把它们命名为攻击/振刀/碰撞判定。','AF仍未定义，系统/控制位及其余未知flags保留，未把完整RFLAGS置成常数。','SS仅用普通平坦64位假设，未检查游戏实际段环境或执行指令。']},
        {**common,'id':'follow-next-shapes','title':'下一形状：RDI布局新64位逻辑；正向WORD输入与低16位key更新','kind':'research_gap','status':'unknown',
        'summary':'RDI下一RVA0x19890990、源0x18e7f84e、key0x178f41d0、保存游标S-16；正向下一0x197f4c8c、源0x18e6165f、key0xe8627d44、游标S+80。各16种F/完整所建模终态分别保存，尚未投影这两种后续形状。',
        'code':[block([{'boolean_value':c['boolean_value'],'S_mod16':c['S_mod16'],'state':c['frontier']['state']} for c in cases],'32个精确停止状态'),
                assembly(read(ROOT/reverse['frontier']['handler_file'])['graph'],'下一RDI64位逻辑候选原图；尚未投影'),
                assembly(read(ROOT/forward['frontier']['handler_file'])['graph'],'下一WORD、低16位key与JA候选原图；尚未投影')],
        'evidence':[original,evidence(ROOT/reverse['frontier']['handler_file'],'下一原图与拒绝原因'),evidence(ROOT/forward['frontier']['handler_file'],'真实WORD读写宽度和原字段保留')],
        'relations':links(('当前规则','follow-rdi-rules'),('当前条件范围','follow-scope'),('整体缺口','chain-coverage')),
        'unknowns':['下一WORD不能沿用qword的8B保存游标变化或整64位key XOR，需保留低16位及混合字节覆盖。','RDI下一64位逻辑需按实际寄存器/flags审查；不能根据外形直接沿用先前NOR。','真实读取值、完整初始化/Reader与玩法方法、准确有效窗口仍缺，真实游戏继续暂缓。']}]
    (DOC/'reference/entries-core-follow.json').write_text(json.dumps(entries,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    table='\n'.join(f"| {c['boolean_value']} | {c['S_mod16']} | {len(c['steps'])} | {c['frontier']['state']['frame_offset_from_S']} | {len(c['conditional_external_reads'])} |" for c in cases)
    negatives=len(v['synthetic_negative_fixtures'])
    report=f'''# 条件未知读取与RDI源布局续流

第二十三阶段，2026-10-23。原GameAssembly.dll SHA256 `{s['source']['sha256']}`，安装目录只读。上阶段实际缺失的虚拟源值仍未取得；本阶段以变量表示条件结果，推导原代码的后续数据关系。

## 实际范围

保留32情况（两类X×16种S mod16）。新RDI布局各97步，原正向布局各11步，共1728个条件步骤实例；67个到达layout/root组合，3630个不同原指令地址，含旧重叠与两个下一候选，不能累加为全新的3630个函数。

正向每case只引入一次未知外部qword变量，16个case共16个条件读取实例。这里没有获取新的真实内存值、游戏方法或战斗窗口。全部原编码读取、显式值读取、覆盖前值、状态、F/S几何与终态保存在[summary列出的32个case](../../artifacts/game-research/core-follow/summary.json)。

## 缺失数据的条件语义

原RVA0x19892fab的MOV读取地址0x18f7038d0+delta，对应.vmp0虚拟区没有raw文件字节。这一事实不变。项目用`external_qword_snapshot(phase23_b1_a0_step0)`表示这一次读取正常完成时的任意64位结果，以下记U。U不是采集数据，也没有赋实际值。

每个读取实例有自己的变量、原地址表达式、原MOV位置和宽度。未来同址读取默认是另一个新变量，不能擅自认为内容不变。任意值数学样例与原游戏数据分开；对U取0、1、全1或高位值只检查模型关系，不推定游戏真的出现过这些值。正常完成、普通平坦64位与映像/栈存储域分开是明确条件，未做进程读取、DLL执行或游戏运行。

X仍是最初原RDX push快照的低32位，B=X!=1是旧路径条件；U来自本次64位虚拟区读取。没有证据把X与U等同，也不将U命名为某个玩法状态或配置字段。

## U的原代码消费者

| 正向step | 原关系 | 数据证据 |
| --- | --- | --- |
| 0 | 外部qword正常完成时的结果记U，写入S+72 | 原MOV、地址来源、未采集标记保留 |
| 1 | S+72的U传入F+112 | 固定frame字节偏移，不是时间 |
| 2/3 | 从F+112分别压入S+72/S+64 | 同一已保存值的两次复制，不是两次外部读取 |
| 4 | NOT U、NOT U、AND，得~U；保存flags | 原64位逻辑及保存位置分别核验 |
| 5 | 移走该次flags，留下~U | 不把完整flags设常数 |
| 6 | 压入原保存游标地址S+72 | 明确S相对地址来源 |
| 7 | SS:[S+72]读取~U，写至S+64 | 普通平坦SS条件；统一字节字典保持别名 |
| 8 | NOT ~U、NOT ~U、AND，结果还原U | AST确认为原opaque节点，并非猜测U |
| 9/10 | 分别传送第二次flags和U | 各自保留原来源 |

两次NOR的值构成`NOR(U,U)=~U`与`NOR(~U,~U)=U`的64位恒等式，所有U都成立。首段ZF条件是U==UINT64_MAX，次段ZF条件是U==0；CF/OF均为0、AF未定义，完整RFLAGS仍未知，不能把两个保存word混同。这一层只证明底层数据关系，没有证明玩法意义或实机可达。

## RDI/R11/R8/R9布局的97步

源RDI倒向，key为R11，保存游标R8，目标R9，帧RSP。五种明确原形状分别审查：qword传送、常量qword压栈、frame qword压栈、ADD64保存flags、保存游标地址压栈。没有只替换旧寄存器显示名。

传送的8位NEG/DEC/NOT链化简为`1-(operand XOR key_low8)`；frame压栈另一条NEG/DEC/NOT链化简为`operand XOR key_low8`。两者均模2^8，不能互用。原DWORD解码公式各自保留；更新低8/低32 key时保留其余位，32位结果符号扩展加当前handler RVA。

常量0x18f6de770及后续0x18f6de772等仍沿实际保存的DIR64 delta形成加载后地址，不能只由地址数字猜功能。所有保存值、原来源和帧覆盖在case中保留。凡已提交JA，都另按实际F/S比较证明为true；10752个数学环境比较中最小正差104 byte，本阶段没有新帧搬移。false原搬移图保留但未投影。

## 项目API

| 函数/规则 | 实际作用 | 边界 |
| --- | --- | --- |
| recognize_follow / review_layout | 固定具名指令、活跃写入、宽度、flags及边审查 | 原图/候选路径，不是通用解释器 |
| rdi_dispatch | RDI qword传送的byte/DWORD公式 | 源-5、保存游标+8 byte |
| rdi_constant_dispatch | RDI常量qword与新DWORD公式 | 源-12、保存游标-8 byte |
| rdi_frame_dispatch | RDI frame偏移与DWORD公式 | 源-5、保存游标-8 byte |
| rdi_add_dispatch | RDI ADD64后的DWORD分发 | 值/flags单独记录，保存游标不变 |
| rdi_cursor_dispatch | 压栈S相对地址后的DWORD分发 | 源-4、保存游标-8 byte |
| external_snapshot | 为单次读取构造未知结果节点 | 不做读取，不生成实际数据 |
| indirect_forward_dispatch | 原外部读取后的独立DWORD分发 | 不依赖U的数值 |
| forward_nor_dispatch | 正向NOR后的独立DWORD分发 | 值/flags按64位逻辑分别保留 |
| forward_cursor_dispatch / forward_stack_read_dispatch | 保存地址压栈、显式S相对读取后的分发 | SS条件和统一字节别名保留 |

这些函数名均由项目命名，不是恢复出的游戏C#函数名。完整项目代码、相关原反汇编与关联在[离线API条目](reference/index.html#entry=follow-rdi-rules)。

## 精确下一状态

| 条件 | 下一handler RVA | 源RVA | key | 保存游标 |
| --- | --- | --- | --- | --- |
| X==1 | 0x19890990 | RDI:0x18e7f84e | R11:0x178f41d0 | R8:S-16 |
| X!=1 | 0x197f4c8c | R8:0x18e6165f | RDI:0xe8627d44 | R11:S+80 |

前者出现新的64位逻辑原形状，后者出现WORD输入、低16位key更新及2B保存写入。当前未套用旧规则；全部原字节和停止状态已保存，下一需按真实宽度与角色继续，不能把WORD当8B或整64位key更新。

| B=X!=1 | S mod16 | 本阶段已提交步数 | F相对S（byte） | 条件外部读取实例 |
| --- | --- | --- | --- | --- |
{table}

## 集中核验与复现

3630原指令地址、523相对边、598活跃区间、48段flags和23处既定sign-extension元数据调整核对通过。32情况×16个数学环境，27648步骤公式、25344值读、58624字节shadow存储、10752 JA、256条件快照、256符号NOR/两ZF关系和256 S相对读取通过；15660新公式边界、{negatives}个拒绝fixture与3项快照隔离检查通过。初始快照分别接入上一阶段post_memory或读取前final_memory，旧证据和工具指纹保持一致。

```powershell
python -X utf8 tools/game-research/conditional_follow_probe.py
python -X utf8 tools/game-research/validate_conditional_follow.py
python -X utf8 tools/game-research/build_follow_reference.py
```

每case默认128步，允许1..1024；实际因后续新形状停止，未耗预算。完整输出/工具SHA见[validation](../../artifacts/game-research/core-follow/validation.json)。结果是在明确条件下的静态投影，没有采集U、执行游戏、模拟任意原生指令或取得玩法窗口。全链路目标继续，真实游戏仍暂缓，TN4.2软件ZIP保持原快照。
'''
    (DOC/'core-follow.md').write_text(report,encoding='utf-8')
    print(json.dumps({'entries':len(entries),'cases':32,'steps_by_boolean':v['steps_by_boolean'],'negative_fixtures':negatives,'report':str(DOC/'core-follow.md')},ensure_ascii=False))


if __name__=='__main__':main()
