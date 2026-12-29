"""Publish the first continuations under the conditional DLL-loader contract."""
from pathlib import Path
import json
from build_dword_read_reference import read,sha,block,source,evidence,assembly

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-loader-follow'
DOC=ROOT/'docs/performance'


def main():
    s,v=read(OUT/'summary.json'),read(OUT/'validation.json')
    assert v['passed'] and v['validator_sha256']==sha(TOOLS/'validate_loader_follow.py')
    for item in s['helper_hashes']+s['dependencies']+v['independent_helpers']:assert sha(ROOT/item['path'])==item['sha256']
    for path,digest in v['outputs_sha256'].items():assert sha(ROOT/path)==digest
    cases=[read(ROOT/m['path']) for m in s['cases']]
    attach,nz,z=[next(c for c in cases if c['id']==tag) for tag in ('dll-1','dll-0-unonzero','dll-0-uzero')]
    reset=next(r for r in attach['steps'] if r['named_operation']=='source_reset')
    graph=lambda row:read(ROOT/row['handler_file'])['graph']
    links=lambda *items:[{'label':a,'target':b} for a,b in items]
    original={**s['source'],'detail':'固定GameAssembly.dll原位只读；条件加载上下文来自Phase29，不是实机采样。'}
    common={'module':'加载条件下的后继值流','sources':[{'title':'第三十阶段报告','url':'../core-loader-follow.md'},
        {'title':'七条条件链和完整步骤','url':'../../../artifacts/game-research/core-loader-follow/summary.json'},
        {'title':'原位/字节字典集中核验','url':'../../../artifacts/game-research/core-loader-follow/validation.json'}]}
    entries=[
      {**common,'id':'loader-follow-scope','title':'加载后继：7状态、100条件步骤，无新增外部读取','kind':'research_map','status':'observed',
       'summary':'process attach路径85步；其他三种通知在U!=0下各3步、U==0下各2步。2442原指令地址含旧重叠和下一候选，不是2442个新函数。所有标准加载/正常完成条件、未知高位和读前S别名保留。',
       'code':[block({k:s[k] for k in ('source','stage','max_steps_per_case','total_conditional_step_instances','different_reached_layout_roots','different_native_instruction_addresses','conditional_external_read_instances','limits')},'范围和限制'),
         block({k:x for k,x in v.items() if k not in ('outputs_sha256','independent_helpers','synthetic_negative_fixtures')},'集中核验'),source('loader_follow_probe.py','本项目7状态准备/续流入口')],
       'evidence':[original,evidence(OUT/'validation.json','2442原指令、1600数学步骤、3312字节字典存储检查')],
       'relations':links(('加载条件来源','entry-role-contexts'),('V−1的4B传送','loader-follow-dword'),('通知值NOR32','loader-follow-notify'),('源重设和上下文','loader-follow-source'),('三个新终态','loader-follow-next')),
       'unknowns':['本批不观测标准加载器、U/V内容或实际正常完成。','加载/保护层的值流仍未连接到Reader、方法注册或玩法执行函数。']},
      {**common,'id':'loader-follow-dword','title':'U!=0：V−1只传送4B至F+0，随后复制ADD状态位','kind':'algorithm_reconstruction','status':'inferred',
       'summary':'原MOV EBP,[R8]读DWORD，R8+=4；byte decoder取得frame offset=0，写DWORD[F+0]。保留上方4字节，不能照搬8B传送。之后两次读取F+176处的旧ADD32 flags，各压8B到S+72和S+64。',
       'code':[assembly(graph(nz['steps'][0]),'原reverse DWORD读取/byte槽解码/4B写入/后继分发'),block(nz['steps'],'三步实际来源、原字节、结果、覆盖和后继'),
         {'language':'text','label':'状态位来源分开，不是新业务字段名','sourceKind':'project_source','content':'V = conditional DWORD at U+0x118, with pre-read S-byte aliases\nvalue = (V-1) mod2^32\nDWORD[F+0] = value; saved +=4\nQWORD[S+72] = QWORD[F+176] = ADD32(~V,1) flags\nQWORD[S+64] = same ADD32 flags\nThese are ADD flags (ZF iff V==0), not the later NAND ZF iff V==1.'}],
       'evidence':[original,evidence(OUT/'validation.json','48个V−1/4B传送环境，所有初末字节与覆盖核对')],
       'relations':links(('V−1与两次不同ZF','add32-field-one'),('V的读取前别名','dword-read-opaque'),('后继新64位逻辑','loader-follow-next')),
       'unknowns':['后两次压入的是较早ADD32的flags，不误标成V==1的NAND flags。','下一NOR64是否形成后续分支仍待独立审查；F+0不是已命名的游戏对象字段。']},
      {**common,'id':'loader-follow-notify','title':'U==0：NOR32(~X,~X)=X，保存ZF等价通知值为0','kind':'algorithm_reconstruction','status':'inferred',
       'summary':'三种非process-attach通知的U==0路，输入两份~X32；原NOT/NOT/AND恢复X。条件通知0得到ZF=1，通知2/3得到ZF=0。另一次qword传送将此flags写F+128；尚未证明哪个控制分支读取它。',
       'code':[assembly(graph(z['steps'][0]),'原RDI NOR32与4B结果/8B flags，PUSHFQ保留AND状态位'),
         block([{k:c[k] for k in ('id','constraints','steps','frontier')} for c in cases if c['condition']['predicate_bit']==1],'三个通知零U条件结果'),source('loader_follow_model.py','项目三个守卫识别器、分发公式、NOR32纯bitvector效应')],
       'evidence':[original,evidence(OUT/'validation.json','48个通知NOR32/SF/CF/OF/ZF环境，flags定义保留32位')],
       'relations':links(('X的条件身份','entry-role-arguments'),('原~X+0','add32-width'),('下一DWORD传送','loader-follow-next')),
       'unknowns':['该ZF与通知0的对应只在标准加载与U==0条件内成立；不能当成振刀判定。','未知RDX高32位与lpvReserved均保留。完整RFLAGS仍未知，AF未定义。']},
      {**common,'id':'loader-follow-source','title':'PROCESS_ATTACH：85步到新读取，源切换到RVA0x12b69484','kind':'algorithm_reconstruction','status':'inferred',
       'summary':'step54在已审查48指令reset中取0x192b69484+delta，原DIR64字段抵消delta，从RVA0x12b69484读取新DWORD。新key/target按原字节计算，随后19次qword传送和加载基址构造均保留来源。',
       'code':[assembly(graph(attach['steps'][0]),'新R10游标压栈及条件帧边界'),assembly(graph(reset),'复用已冻结的48原指令source-reset形状'),block(reset,'这次不同的pointer、原DWORD、DIR64、结果与next contract'),
         block(attach['steps'][55:74],'切换后19次qword传送完整来源'),block(attach['steps'][74:],'后续常量、delta和ImageBase构造')],
       'evidence':[original,evidence(OUT/'validation.json','16源切换环境、48原指令profile、原DIR64字段与新源DWORD独立核验')],
       'relations':links(('原R10源重设模型','add32-source-reset'),('入口参数保存来源','entry-role-arguments'),('下一间接DWORD读取','loader-follow-next')),
       'unknowns':['19次传送含既有快照、S地址、混合flags与保留参数，不统称19个原始未修改寄存器。','当前未证明完整映像解压/metadata解密或原生方法注册；新编码源不是还原出的C#源文件。']},
      {**common,'id':'loader-follow-next','title':'下一缺口：R10间接DWORD读、reverse NOR64、RDI DWORD传送','kind':'research_map','status':'unknown',
       'summary':'七条自然停止于未审查形状，没有触及256步预算。准确source/key/saved/F保存在frontier；新增原图已核字节，但后继效应尚未投影。',
       'code':[block(v['frontiers'],'七个精确终态，地址/游标单位为字节'),
         assembly(graph(attach['frontier']),'下一R10候选原图，未提交数据效应'),assembly(graph(nz['frontier']),'下一reverse候选原图，未提交数据效应'),assembly(graph(z['frontier']),'下一RDI候选原图，未提交数据效应'),
         source('loader_follow_engine.py','本项目固定规则字节字典续流，不是原生解释器'),source('validate_loader_follow.py','独立公式、字节shadow、活跃区间/flags和拒绝检查')],
       'evidence':[original,evidence(OUT/'summary.json','100已提交实例及7条自然停止原因；不把下一原图当已恢复handler效应')],
       'relations':links(('本批范围','loader-follow-scope'),('下一NOR64输入来源','loader-follow-dword'),('下一DWORD输入通知值','loader-follow-notify'),('仍待恢复的战斗窗口','combat-window-evidence-gap')),
       'unknowns':['完整加载还原、虚拟节、metadata Reader/方法注册、玩法执行及准确窗口仍未恢复。','真实游戏验收暂缓；本阶段无性能收益或操作延迟实测。']}
    ]
    (DOC/'reference/entries-core-loader-follow.json').write_text(json.dumps(entries,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    table='\n'.join(f"| {c['id']} | {len(c['steps'])} | {c['frontier']['state']['handler_rva']} | {c['frontier']['state']['source_cursor_rva']} | {c['frontier']['state']['rolling_key_hex']} | {c['frontier']['state']['saved_cursor_offset_from_S']} / {c['frontier']['state']['frame_offset_from_S']} |" for c in cases)
    negatives=len(v['synthetic_negative_fixtures'])
    report=f'''# 条件加载后继、DWORD传送与通知值

第三十阶段，2026-10-23。只读原GameAssembly.dll，SHA256 `{s['source']['sha256']}`。沿Phase29七个准备状态实际提交100个后继条件实例：process attach一条85步，其他三种通知的U!=0各3步、U==0各2步。标准加载/正常完成假设、未知RDX高位、入口lpvReserved与U/V别名全部保留；没有执行DLL或读取宿主/游戏进程内存。

## 已取得的值流

非零U路径将V−1的低32位写入F+0，实际4B读取/4B存储/保存游标+4；随后复制的是较早ADD32(~V,1)的flags。零U路径的NOR32恢复通知值X；通知0时ZF=1，通知2/3时ZF=0，另将flags运输到F+128。进程加载通知路径经历一次新的已知source reset，在新编码源上继续到未审查的间接DWORD读取。

这些是加载条件下的精确数据/状态位连接，尚未取得对应玩法函数或判定窗口。2442个原指令地址包含先前重叠和下一候选，并非新增函数数量；三个新终态原图都与原文件核字节，未提交后继效应。

## 非零U：V−1的4B保存与ADD flags复制

原0x198c39b3使用 `MOV EBP,DWORD PTR[R8]`；`R8+=4`，后经byte decoder将这次槽偏移解为0，写 `DWORD PTR[RSP+R10]`。本路径F=−448，故目的S−448..−445，原上方4字节不因该DWORD写被清零。值源是上一阶段的 `(V−1) mod2^32`，仍受U+0x118读取前S字节约束。

后两步从F+176（S−272）读同一旧ADD32 flags，分别压入S+72/S+64。它的ZF等价V==0；它与之后NAND32保存的ZF等价V==1不是同一个flags快照。下一RVA0x1979f6c2将读取这两份qword作新逻辑，尚待审查。

byte槽数学式为 `slot=((0x11−(operand xor low8(key))) mod256) xor0x30`；只更新key低8位。DWORD变换再与更新key低32位异或，NOT、INC、ROR1、NEG、SUB0x1561602d、BSWAP，更新key低32位而保留高位；原始负向编码游标共退5B。完整原bytes、地址与分发函数见[API](reference/index.html#entry=loader-follow-dword)。

## 零U：原通知值与NOR32

0x198952bf路径读两个DWORD，两者均来自~X32。NOT两输入再AND，得到 `NOR32(~X,~X)=X`。结果4B写S+76；8B flags写S+68，SF取bit31、CF/OF=0，AF未定义，完整系统/控制位保持未知。

在本阶段附加条件下X只取0/2/3，所以保存ZF分别1/0/0，SF都0。下一qword运输将这次flags写F+128（S−320）；尚未找到消费它的控制分支。未把通知值当成攻击、振刀或动作状态。

## 进程加载通知：85步与新源

新游标push先保存S−1600地址，R9减8；随后已有frame/transport/constant/ADD规则继续。step54再次到48原指令reset，顶层pointer为 `0x192b69484+DIR64_load_delta`。字段0x198af591原8B为0，重定位表type10；装载delta在key归一化中抵消。

新原DWORD从RVA0x12b69484读取，得到下一0x197bbef6、key0x16d465dd2、source0x12b69488，保存游标S−1760，F仍S−2112。此后19次qword运输带着原快照、S地址、混合flags及未知入口lpvReserved继续；未误写成19个完整未变的入口寄存器。后续常量0、ImageBase0x180000000与delta参与ADD，全部操作数定义保留。

该85步链停在0x197aee35的新间接DWORD读候选。当前保存游标S−1616；是否以及如何读取保存区/头字段，需要下一模块按实际地址来源验证，不能只凭MOV名称断言已读到metadata或PE头。

## 开发API与实现

所有下列函数为本项目研究工具，并非恢复的游戏源码。完整原汇编、项目实现、关联和源指纹均收入[离线开发参考](reference/index.html#entry=loader-follow-scope)。

| 项目函数 | 输入/返回 | 守卫/效果 |
| --- | --- | --- |
| recognize_r10_cursor | 原图→proof/拒绝 | RDX捕获游标到8B store、R9/R10/key/target活跃区间、CMP→JA；复用同一36指令false profile |
| recognize_reverse_transport32 | 原图→proof/拒绝 | DWORD读写和R8+4，byte/word两段decoder，高32位key保留 |
| recognize_rdi_nor32 | 原图→proof/拒绝 | NOT/NOT/AND32、4B结果/8B flags、PUSHFQ状态位时刻与JA |
| r10_cursor_dispatch / reverse_transport32_dispatch / rdi_nor32_dispatch | key、原operand/word、target → 后继/key/槽 | 逐宽度整数公式，不执行原生指令 |
| nor32_value | 两个符号DWORD,label → result/flags | bitvector NOR32，结果/flags定义位宽32；不填未知RFLAGS |
| run_stage | 七个冻结准备状态→步骤/终态 | 新engine只按明确named effects改S相对字典；source-reset需原位DIR64与新源DWORD可读 |
| prepare_cases | Phase29 summary→7 seeds | 已有bindings、U/V及读前stack snapshot完整继承，无新predicate猜测 |

模型[loader_follow_model.py](../../tools/game-research/loader_follow_model.py)、引擎[loader_follow_engine.py](../../tools/game-research/loader_follow_engine.py)、探针[loader_follow_probe.py](../../tools/game-research/loader_follow_probe.py)、独立核验[validate_loader_follow.py](../../tools/game-research/validate_loader_follow.py)。旧模型/引擎/产物冻结；新helper清单也包含所有继承的Phase28规则，防止只锁定当前小模块而漏掉旧decoder变动。

## 精确终态

| case | 提交步骤 | 下一RVA | 编码源RVA | 整数key | saved / F相对S，B |
| --- | --- | --- | --- | --- | --- |
{table}

均因未审查新形状自然停止，未触及每case256步预算。下一三个方向是R10间接DWORD读取、reverse NOR64、RDI DWORD运输；不能将下一候选的反汇编列表算作已提交投影。

## 集中核验与复现

2442不同原指令、308相对边、356活跃区间、26 flags区间、18既有修复profile实例、48源重设原指令通过。七状态各16数学环境：71680初态字节、1600步骤、1616值读、3312 store、800 JA，48 V−1/DWORD、48通知NOR32和16源重设检查通过；既有V别名读取33次无命中、15次4B命中，未新增读取变量。3132公式边界及{negatives}个拒绝fixture通过，覆盖错误宽度/步进、关键寄存器破坏、flags破坏、额外存储/栈效应及reset原字节/边界变动。当前7条续流没有false修复/复制实例；原profile的读取核验与实际投影明确分开。

```powershell
python -X utf8 tools/game-research/loader_follow_probe.py
python -X utf8 tools/game-research/validate_loader_follow.py
python -X utf8 tools/game-research/build_loader_follow_reference.py
```

没有新的游戏方法体、完整映像还原、metadata解码、Reader/注册函数、精确战斗窗口或实机性能收益。继续从实际新终态追踪；真实游戏验证暂缓，软件ZIP及旧显式bundle解码范围不变，链剑独立线程未触碰。
'''
    (DOC/'core-loader-follow.md').write_text(report,encoding='utf-8')
    print(json.dumps({'entries':len(entries),'cases':7,'conditional_steps':100,'negative_fixtures':negatives},ensure_ascii=False))


if __name__=='__main__':main()
