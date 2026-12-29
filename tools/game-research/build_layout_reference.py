"""Publish Phase22's explicit layouts, data provenance and two distinct ends."""
from pathlib import Path
import hashlib
import json

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-layouts'
DOC=ROOT/'docs/performance'


def read(p):
    return json.loads(p.read_text(encoding='utf-8'))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def block(value,label):
    return {'language':'json','label':label,'sourceKind':'raw_excerpt','content':json.dumps(value,ensure_ascii=False,indent=2)}


def source(name,label):
    return {'language':'python','label':label,'sourceKind':'project_source','content':(TOOLS/name).read_text(encoding='utf-8')}


def assembly(graph,label):
    return {'language':'asm','label':label,'sourceKind':'disassembly','content':'\n'.join(f"RVA {r['rva']} | file {r['file_offset']} | {r['bytes']:<24} {r['mnemonic']} {r['operands']}" for b in graph['blocks'] for r in b['instructions'])}


def evidence(path,detail):
    return {'path':str(path.relative_to(ROOT)).replace('\\','/'),'sha256':sha(path),'detail':detail}


def main():
    s,v=read(OUT/'summary.json'),read(OUT/'validation.json')
    assert v['passed'] and v['validator_sha256']==sha(TOOLS/'validate_layout_transports.py')
    for item in s['helper_hashes']+s['dependencies']+v['independent_helpers']:
        assert sha(ROOT/item['path'])==item['sha256']
    for path,expected in v['outputs_sha256'].items():
        assert sha(ROOT/path)==expected
    cases=[read(ROOT/c['path']) for c in s['cases']]
    examples=[next(c for c in cases if c['boolean_value']==b and c['S_mod16']==0) for b in (0,1)]
    endings=[c['frontier'] for c in examples]
    checks={k:val for k,val in v.items() if k not in ('outputs_sha256','independent_helpers')}
    original={**s['source'],'detail':'固定原GameAssembly.dll只读；不加载/执行/仿真，不读取进程或宿主栈。'}
    common={'module':'新布局续流与间接读取','sources':[
        {'title':'第二十二阶段完整报告','url':'../core-layouts.md'},
        {'title':'32情况入口与指纹','url':'../../../artifacts/game-research/core-layouts/summary.json'},
        {'title':'独立原位/数学/字节核验','url':'../../../artifacts/game-research/core-layouts/validation.json'}]}
    links=lambda *items:[{'label':label,'target':target} for label,target in items]
    main_counts={k:val for k,val in s.items() if k not in ('cases','helper_hashes','dependencies')}
    entries=[{**common,'id':'layouts-scope','title':'32情况新布局续流：倒向63步、正向28步，后继分开保留','kind':'research_map','status':'observed',
        'summary':'保留X两类与全部16种帧余数，9类实际规则共1456个条件步骤实例；另核验一次47原指令的新布局切换。2628个主图原指令地址、含下一候选2692个地址；不是1456个函数。正向止于没有原文件字节的虚拟区读取。',
        'code':[block(main_counts,'实际原图、条件实例与限制'),block(checks,'集中核验结果；不等于游戏运行或玩法验收')],
        'evidence':[original,evidence(OUT/'summary.json','全部32情况完整原读写和内存'),evidence(OUT/'validation.json','2692原指令、公式、字节shadow、条件与拒绝fixtures')],
        'relations':links(('上一两套布局契约','branches-next-layouts'),('规则与保存值来源','layouts-recipes'),('写集合修正','layouts-sign-extensions'),('倒向新布局','layouts-next-registers'),('正向间接读取缺口','layouts-virtual-read')),
        'unknowns':['原位handler/数据关系不命名为游戏C#方法、ABI参数或战斗逻辑。','1456是32条件情况的步骤实例；没有新解包bundle或完整VM/metadata Reader。','输入/出刀/闪避/振刀的执行消费者与准确有效窗口仍缺。']},
        {**common,'id':'layouts-recipes','title':'项目数学API：两套传送、常量、帧压栈、ADD64及倒向游标压栈','kind':'algorithm_reconstruction','status':'inferred',
        'summary':'R11倒源/R8保存/RBX分发与R8正源/R11保存/RBP分发分别使用原byte/DWORD变换。delta+0仍为未知delta；ADD的完整PUSHFQ不置零。所有已提交JA差为正，最小40 byte，未执行帧搬移。',
        'code':[source('layout_transport_model.py','本项目固定规则审查与整数API；函数名不是游戏原方法'),source('layout_transport_probe.py','本项目32条件投影和明确停止条件'),
                block([{ 'boolean_value':c['boolean_value'],'first19':[{'step':r['step'],'saved_source':r['value_reads'],'frame_store':r['effects'][0]} for r in c['steps'][:19]],
                         'later_source_pointers':[r for r in c['steps'][19:32] if r['recipe'].startswith(('layout_constant_','layout_add64_'))]} for c in examples],
                      '19项实际来源到新帧槽，以及后续常量/delta来源')],
        'evidence':[original,evidence(TOOLS/'layout_transport_model.py','命名关键效应、部分寄存器族写入、内存宽度、保存flags和边守卫'),evidence(OUT/'validation.json','31050边界公式、23296步骤、47872存储与8960 JA数学样例')],
        'relations':links(('范围与数量','layouts-scope'),('倒向新的实际消费者','layouts-next-registers'),('正向新的实际消费者','layouts-virtual-read')),
        'unknowns':['只覆盖正常完成、原字节不变和普通无地址回绕模型；LAHF还要求当前模式支持该指令。','本批不需搬移，因此新布局的false/REP MOVSB原路径虽保留，尚未投影。','未将delta、完整flags或寄存器快照猜为常数。']},
        {**common,'id':'layouts-sign-extensions','title':'CWD/CDQ/CQO：修正Capstone的保守累加器写集合，原字节不变','kind':'methodology','status':'observed',
        'summary':'本机Capstone5.0.7把AX/EAX/RAX列在CWD/CDQ/CQO的implicit defs中。对6699/99/4899三个明确编码，审查使用RDX族写、RAX族不变，并保留原始输出。9处原位调整和6个字面编码检查通过；不修改Capstone或冻结旧模块。',
        'code':[block([change for name in sorted({r['handler_file'] for c in cases for r in c['steps']}) for change in read(ROOT/name)['recognition'].get('register_effect_adjustments',[])],
                      '原位调整：原始Capstone输出与采用的写集合分开'),block(v['literal_sign_extension_checks'],'纯字面编码检查：98/4898/6698实际会写累加器，不能同样抑制')],
        'evidence':[evidence(TOOLS/'layout_transport_model.py','仅三个精确编码的静态写集合修正；结果寄存器数值仍不求值'),evidence(OUT/'validation.json','原位live spans复核，AL/CDQE活跃写入拒绝fixture')],
        'relations':links(('原规则与活跃区间','layouts-recipes'),('集中核验','layouts-scope')),
        'sources':common['sources']+[{'title':'Intel SDM 253666-082US，CWD/CDQ/CQO，PDF p425','url':'https://cdrdv2-public.intel.com/812383/253666-sdm-vol-2a.pdf#page=426'}],
        'unknowns':['此修正针对静态liveness过度近似，不声称实机执行过这些指令。','新增98/4898/6698/9f只按明确编码允许；其真实累加器写入仍受区间守卫，完整flags保持未知。']},
        {**common,'id':'layouts-next-registers','title':'倒向后继：RDI倒读、R11滚动key、R8保存游标、R9分发','kind':'algorithm_reconstruction','status':'inferred',
        'summary':'63步后栈顶0x198e7fa76+delta由原47指令消费，DIR64字段0x198dbbf3消去delta；从RVA0x18e7fa72读DWORD，下一RVA0x197b9389、key0x1670a2d0f，保存游标S-80，16种F分别保留。后内存与下一原图单独保存。',
        'code':[assembly(read(ROOT/endings[0]['handler_file'])['graph'],'完整47原指令布局切换'),source('layout_terminal_model.py','本项目版本固定原序列签名与DWORD投影'),
                block(endings[0],'S mod16=0条件例子，包含读取、角色和post_memory；其余15情况各自保存'),
                assembly(read(ROOT/endings[0]['next_handler_file'])['graph'],'下一RDI/R11/R9契约原图；尚未按此布局继续')],
        'evidence':[original,evidence(OUT/'validation.json','手工PE type10/raw0、固定47指令与256条件后置检查'),evidence(ROOT/endings[0]['next_handler_file'],'下一原位候选，尚未投影其后续规则')],
        'relations':links(('来源形成','layouts-recipes'),('上一布局边界','branches-layout-switch'),('全链路缺口','chain-coverage')),
        'unknowns':['新契约不能沿用R11源/RDI key/RBX目标；这次RDI变为源，R11变为key。','47原指令profile限定当前版本，正常完成及标准DIR64重定位是条件；没有通用解释任意原生指令。','下一原图不等于已恢复执行方法，所有RVA必须与ImageBase区别。']},
        {**common,'id':'layouts-virtual-read','title':'正向后继的实际数据读取：0x18f7038d0+delta指向无raw的.vmp0','kind':'research_gap','status':'unknown',
        'summary':'step24字面量0x18f7038d0经step26加delta，step27只搬走flags后留在S+72。原RVA0x19892fab的MOV RBX,[R9]实际消费该指针；对应RVA0xf7038d0属于.vmp0虚拟区，raw size=0。未读到qword，不补0、不提交此load。',
        'code':[assembly(read(ROOT/endings[1]['handler_file'])['graph'],'完整正向间接读取与后续分发原指令'),block(endings[1],'读取地址的精确来源、原MOV字节、PE mapping及停止状态')],
        'evidence':[original,evidence(OUT/'validation.json','原MOV/源表达式/独立PE节范围重核；16情况均同一虚拟源'),evidence(ROOT/'artifacts/game-research/core-static/GameAssembly.dll.json','原PE .vmp0 VirtualSize与零raw事实')],
        'relations':links(('指针常量与ADD来源','layouts-recipes'),('方法与虚拟区缺口','core-method-gap'),('REA标准解析器边界','rea-tool-scope')),
        'unknowns':['该读取并未执行；磁盘缺少原值不说明运行时为零、永远不存在或位于服务端。','保护层初始化/解码后的内容与此指针的最终职责仍未知。','后续可在明确条件下保留未知读取结果继续静态追踪；需与真实读值及实机证据区别。']}]
    (DOC/'reference/entries-core-layouts.json').write_text(json.dumps(entries,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    rows='\n'.join(f"| {c['boolean_value']} | {c['S_mod16']} | {len(c['steps'])} | {c['frontier']['state']['frame_offset_from_S']} | {c['frontier']['reason']} |" for c in cases)
    negatives=len(v['synthetic_negative_fixtures'])
    report=f'''# 新布局续流、寄存器写集合与虚拟区读取

第二十二阶段，2026-10-23。固定原GameAssembly.dll SHA256 `{s['source']['sha256']}`。只读安装文件，不加载/执行/仿真DLL，不读取进程或宿主栈。原代码、项目数学API及正常完成条件分开。

## 实际范围

继续上一阶段全部32条件（X两类×S mod16的16种余量）。X==1各63步，X!=1各28步，共1456个条件步骤实例，9类实际规则。不是1456个函数或帧。到达47个不同layout/root组合；主图2628个不同原指令地址，含下一新布局候选共2692个，重叠按地址去重。

已提交步骤包含两套qword传送、常量qword压栈、frame qword压栈、ADD64，以及倒向游标压栈。每个case保存原encoded byte/DWORD/qword、key、显式读取/存储、覆盖前值、F/S坐标、条件和完整所建模终态。

终点分开：X==1又进入一次47原指令的布局切换，单独保存16份条件后内存/下一契约，不混入上述63步；X!=1定位到需要未知虚拟区值的原MOV，停在读取前。没有新增bundle解码、玩法方法名或有效判定窗口。

## 项目API与原效应

| 项目函数 | 明确输入/作用 | 单位/边界 |
| --- | --- | --- |
| recognize_layout / review_layout | 原有界图、两种明确角色；关键指令、活跃部分寄存器族、内存宽度、栈和边审查 | 项目规则名，不是原游戏方法 |
| decode_transport | layout、64位key、8位operand、32位word、当前RVA | 输出帧偏移为byte，源移动倒向-5/正向+5 |
| decode_constant | 各布局独立64位字面量与32位分发变换 | 源移动-12/+12，保存游标-8 byte |
| decode_frame | 各布局独立byte偏移、qword frame读和32位分发 | 源移动-5/+5，保存游标-8 byte |
| decode_add | 各布局独立DWORD分发；两qword相加/保存flags在数据层单独记录 | 源移动-4/+4，保存游标不变 |
| decode_cursor | 明确倒向角色的保存游标地址压栈与DWORD分发 | 压入S+offset，源-4、保存游标-8 byte |
| reviewed_write_families | 三个明确sign-extension编码的保守defs修正 | 不求值原生寄存器 |
| recognize_terminal / terminal_dispatch | 固定47原指令序列及下一源指针/key/分发 | 版本固定，RVA与首选VA分开 |

完整源码及相关原反汇编在[离线API条目](reference/index.html#entry=layouts-recipes)，[summary](../../artifacts/game-research/core-layouts/summary.json)列出全部32份case与指纹。字典只是所建模字节，不是完整原生栈或机器状态。

两套布局的byte/DWORD解码器分别审查，没有只换显示寄存器名。byte操作模2^8、word分发模2^32、常量模2^64；DWORD符号扩展后加当前handler RVA。DIL只改变key低8位，栈上DWORD XOR只改变key低32位，均保留其余位。

## 保存值与delta的真实来源

前19次传送从S-72到S+72依次读取qword，把源区值放到两套不同帧槽；源包括原保存快照、S相对地址和已保存DIR64 delta。step19两分支均解得常量0，step20从各自帧slot72/80取delta，step21执行ADD64。结果为未知delta，不能把delta+0写成0；CF/OF/AF可约束为0，其余完整PUSHFQ仍未知。step22/23分别保存flags与结果。

倒向step24的0x19545d971和step28的0x198e7fa76分别加同一delta。后者经后续原传送/压栈成为S-88栈顶，实际被新的源切换段消费。正向step24为0x18f7038d0，加delta后成为下一间接读取的地址；这些数字是首选VA常量，不凭数值命名玩法函数或参数。

本批全部原JA的比较是保存游标与F+320；560个实际条件实例在16个数学环境检查8960次，差均正，最小40 byte。全部16种F几何独立保留，本批没有新帧搬移；false分支原rep movsb指令仍保存，未执行，也未把旧布局修复公式直接复用。不能将这类栈边界条件解释为战斗窗口。

## Capstone保守写集合的明确修正

本机Capstone5.0.7对6699、99、4899分别报告累加器和数据寄存器为implicit defs。Intel的定义保持累加器不变，仅将其符号扩展到数据寄存器，flags不变。[Intel SDM 253666-082US，CWD/CDQ/CQO，PDF p425](https://cdrdv2-public.intel.com/812383/253666-sdm-vol-2a.pdf#page=426)

新模块只对三个字面编码修正写集合，保留原始Capstone输出、原字节和审查采用的族；结果数值仍未知。9处原位调整、全部live spans和6个字面编码检查通过。98/4898/6698实际写累加器，AL/CDQE插入活跃qword范围会被拒绝；没有修改Capstone或冻结旧工具。

98/4898/6698/9f仅按明确编码允许，真实写入仍进入区间审查。本批遇到的LAHF在后续明确全RAX写入前失效，算式不依赖该临时值；正常完成及64位模式支持该指令为条件，未做CPUID或实机执行验证。

## 倒向终点：47指令切换到RDI/R11/R9

RVA0x1989245f先取S-88的0x198e7fa76+delta到RDI，R8前进8至S-80。标准DIR64字段RVA0x198dbbf3在文件为8字节0；加载差值消去后R11得到首选VA作为key。RDI减4，从原RVA0x18e7fa72读取DWORD。

该DWORD先XOR低32 key，再BSWAP、减0x64d001b3、ROR1、NOT、DEC；结果符号扩展加原LEA锚点0x198dbc10。新key为首选VA XOR zero_extend(结果)。字段的type10/raw0由独立PE表重核；全部47条采用固定原序列签名`c38b6a629d662b1825676a09e24e8d2410095fa913d6ee5baf4cb362381660ce`，不泛化任意指令解释。

| 新角色 | 条件后值 |
| --- | --- |
| 源寄存器 | RDI，倒向，RVA0x18e7fa72+实际ImageBase |
| 滚动key | R11=0x1670a2d0f（64位整数） |
| 保存游标 | R8=S-80 |
| 分发目标 | R9，下一RVA0x197b9389 |
| 帧 | RSP，保持各case原F几何 |

case.frontier的post_memory保留一次F-8 key残留覆盖，next_contract和下一原图分别保存。这不是完整CPU快照；不能继续把R11视为源、RDI视为key或RBX视为分发目标。256个数学环境核验该切换的读取、公式、角色和后内存。

## 正向终点：实际消费无raw虚拟区的地址

正向step24、26形成0x18f7038d0+delta，step27仅把flags搬走，使S+72留有该指针。原RVA0x19892f9f将指针读到R9，原RVA0x19892fab执行`49 8b 19 / mov rbx, qword ptr [r9]`，随后准备写回保存槽。

对应首选VA0x18f7038d0、RVA0xf7038d0位于.vmp0虚拟区，节raw size=0。这个8字节源没有磁盘原值；没有补零、读取进程或执行DLL。case.frontier.uncommitted_indirect_read保存完整地址表达式、原MOV、PE范围与停止点，此load未计入28个已提交步骤。

虚拟区初始化/还原后的内容及该数据的职责仍未知，不能由本地原文件推断具体值、服务端归属或玩法判定。后续若保留未知load结果做条件静态追踪，应继续标明正常完成前提，不能冒充实读值。

## 32情况保留表

| B=X!=1 | S mod16 | 已提交步数 | F相对S，byte | 停止原因 |
| --- | --- | --- | --- | --- |
{rows}

## 集中核验与复现

2692个不同原指令地址（含重叠和下一候选）、351条相对边、427个活跃区间、23段flags和9处sign-extension写集合调整复核通过。32情况×16环境，23296步骤公式、23040值读取、47872字节shadow存储、8960 JA和256新布局后置条件通过；31050公式边界、{negatives}个合成拒绝fixture和6字面编码检查通过。合成fixture不属于原游戏证据，整数/字节计算不是原生指令仿真或实机运行。

```powershell
python -X utf8 tools/game-research/layout_transport_probe.py
python -X utf8 tools/game-research/validate_layout_transports.py
python -X utf8 tools/game-research/build_layout_reference.py
```

每case默认最多128步，允许1..1024。本批分别因角色变更/缺少虚拟源原值结束，未耗预算。全部输出、验证器和独立工具SHA在[validation](../../artifacts/game-research/core-layouts/validation.json)。完整引导、metadata Reader、原方法注册及输入/攻击/闪避/振刀的实际执行与准确窗口仍未恢复，全链路目标继续；真实游戏验收暂缓，TN4.2软件包保持原快照。
'''
    (DOC/'core-layouts.md').write_text(report,encoding='utf-8')
    print(json.dumps({'entries':len(entries),'cases':32,'steps_by_boolean':v['steps_by_boolean'],'native_addresses':v['different_native_instruction_addresses'],
                      'negative_fixtures':negatives,'report':str(DOC/'core-layouts.md')},ensure_ascii=False))


if __name__=='__main__':
    main()
