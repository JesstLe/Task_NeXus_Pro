"""Publish reverse layout continuation and separately labelled repair QA."""
from pathlib import Path
import hashlib
import json

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-layout-chain'
FIX=ROOT/'artifacts/game-research/core-layout-chain-fixtures'
DOC=ROOT/'docs/performance'


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def block(v,label):return {'language':'json','label':label,'sourceKind':'raw_excerpt','content':json.dumps(v,ensure_ascii=False,indent=2)}
def source(n,label):return {'language':'python','label':label,'sourceKind':'project_source','content':(TOOLS/n).read_text(encoding='utf-8')}
def evidence(p,detail):return {'path':str(p.relative_to(ROOT)).replace('\\','/'),'sha256':sha(p),'detail':detail}
def assembly(g,label):return {'language':'asm','label':label,'sourceKind':'disassembly','content':'\n'.join(f"RVA {r['rva']} | file {r['file_offset']} | {r['bytes']:<24} {r['mnemonic']} {r['operands']}" for b in g['blocks'] for r in b['instructions'])}


def main():
    s,f,v=read(OUT/'summary.json'),read(FIX/'summary.json'),read(OUT/'validation.json')
    assert v['passed'] and v['validator_sha256']==sha(TOOLS/'validate_layout_chain.py')
    for summary in (s,f):
        for item in summary['helper_hashes']+summary['dependencies']:assert sha(ROOT/item['path'])==item['sha256']
    for item in v['independent_helpers']:assert sha(ROOT/item['path'])==item['sha256']
    for path,expected in v['outputs_sha256'].items():assert sha(ROOT/path)==expected
    cases=[read(ROOT/m['path']) for m in s['cases']]
    r10,nonzero,zero=[next(c for c in cases if c['id']==tag) for tag in ('b0-a00','b1-a00-uz0','b1-a00-uz1')]
    fixture=read(ROOT/f['cases'][0]['path']);dword=nonzero['steps'][24];decoder=zero['steps'][38]
    original={**s['source'],'detail':'固定原GameAssembly.dll只读原位字节，条件续流及合成用例不是游戏运行证据。'}
    common={'module':'倒向布局链与R10帧操作','sources':[{'title':'第二十六阶段技术报告','url':'../core-layout-chain.md'},
        {'title':'48条件完整步骤与指纹','url':'../../../artifacts/game-research/core-layout-chain/summary.json'},
        {'title':'独立集中核验','url':'../../../artifacts/game-research/core-layout-chain/validation.json'}]}
    links=lambda *items:[{'label':a,'target':b} for a,b in items]
    graph=lambda row:read(ROOT/row['handler_file'])['graph']
    entries=[{**common,'id':'layout-chain-scope','title':'倒向布局链：48条件，R10 6步 / 非零29步 / 零73步','kind':'research_map','status':'observed',
      'summary':'保留全部父条件和几何：B0的R10各6步，B1/U!=0的R11倒源各29步，B1/U==0的RDI倒源各73步，共1728后继实例，另32切换。3255原指令地址含旧重叠/下一候选；16合成修复用例单独记账。',
      'code':[block({k:val for k,val in s.items() if k not in ('cases','helper_hashes','dependencies')},'条件续流范围'),
              block({k:val for k,val in v.items() if k not in ('outputs_sha256','independent_helpers','synthetic_repair_geometry')},'集中核验与合成范围分开')],
      'evidence':[original,evidence(OUT/'summary.json','48条件、32切换和1728后继实例'),evidence(OUT/'validation.json','27648条件步骤、256合成步骤与60拒绝fixture')],
      'relations':links(('上阶段边界','forks-next-shapes'),('两套新切换','layout-chain-switches'),('R10帧和ADD','layout-chain-r10'),('DWORD与锚点','layout-chain-width-anchor'),('修复用例','layout-chain-repair'),('下一缺口','layout-chain-next')),
      'unknowns':['没有采集U或新增外部读取，正常完成条件仍在。','3255地址不能算作3255个新增游戏方法。','完整Reader/方法注册、玩法执行和准确窗口仍缺。']},
      {**common,'id':'layout-chain-switches','title':'U两路再次切换：49/48原指令与倒向源−4B读取','kind':'algorithm_reconstruction','status':'inferred',
      'summary':'U!=0路由0x197dd002切至R11倒源/R8保存/RDI key/RBX目标；U==0路由0x1988e09b切至RDI倒源/R8保存/R11 key/R9目标。两个新前缀完整核对，读取偏移都是preferred−ImageBase−4，不能套用上一正向+4规则。',
      'code':[assembly(graph(nonzero['initial']['source_switch']),'49指令原图，含XCHG保存/源角色交换'),
              assembly(graph(zero['initial']['source_switch']),'48指令原图，含新前缀与CWD scratch'),
              block([c['initial']['source_switch'] for c in (nonzero,zero)],'原DIR64字段、编码DWORD、normalized key、后继和残留'),
              source('layout_chain_model.py','本项目新profile、固定角色和具名公式；不是恢复的游戏方法名')],
      'evidence':[original,evidence(OUT/'validation.json','97切换原指令、512数学契约与手工重定位目录检查')],
      'relations':links(('先前条件选择','mixed-source-select'),('新宽度/锚点消费者','layout-chain-width-anchor'),('当前范围','layout-chain-scope')),
      'unknowns':['完整切换不自动得到方法边界、C#签名或业务用途。','DIR64字段原raw零、装载后delta，与虚拟区未知数据分开。','32条件切换为静态投影，未运行游戏确认可达性。']},
      {**common,'id':'layout-chain-r10','title':'R10帧压栈与ADD64：保存flags以PUSHFQ时刻为准','kind':'algorithm_reconstruction','status':'inferred',
      'summary':'新frame规则从byte解码槽读qword，保存游标减8；新ADD把两qword相加，结果和flags分别存回。原CLC出现在PUSHFQ之后，所以不会改变已经压入内存的ADD flags。DWORD frame分发尾部NOT/ROL/NOT/ROR经独立代数核验。',
      'code':[assembly(graph(r10['steps'][0]),'新R10 byte/frame压栈原图与JA两路'),
              assembly(graph(r10['steps'][1]),'原ADD、PUSHFQ、后续CLC与POP保存'),
              block(r10['steps'][:2],'实际数据读取、frame槽、ADD操作数、flags来源和后继'),
              source('layout_chain_engine.py','新引擎副本：双向源、DWORD、ADD定义及分阶段帧修复')],
      'evidence':[original,evidence(OUT/'validation.json','483活跃区间、26 flags、1024 ADD定义核验；PUSHFQ前flags破坏拒绝')],
      'relations':links(('此前R10契约','forks-r10-rules'),('新修复分支','layout-chain-repair'),('下一形状','layout-chain-next')),
      'unknowns':['完整flags未赋实机值；新增addition_flags保存两个operand term和位宽，供后续消费关系研究。','R10 false分支没有在这48条件续流中触发，只在单独合成用例验证。','byte槽或ADD常量不能解释为攻击/无敌/振刀窗口。']},
      {**common,'id':'layout-chain-width-anchor','title':'DWORD常量=1与无数据锚点解码：4B和8B角色分别保留','kind':'algorithm_reconstruction','status':'inferred',
      'summary':'U!=0路新增DWORD字面量，实际解码1并以4B压栈，两次key XOR只改低32位。U==0路重新进入固定anchor RVA0x198dbc10，仅消耗一个DWORD、更新key/目标，不读写保存区数据，也不移动保存游标。',
      'code':[assembly(graph(dword),'DWORD字面量、两次低32位key更新、4B写入与原JA'),
              block(dword,'原DWORD值1及覆盖前值/实际宽度'),
              assembly(graph(decoder),'原固定LEA anchor、DWORD解码与JMP R9'),
              block(decoder,'零数据效应、保存游标不变、F−8 key残留')],
      'evidence':[original,evidence(OUT/'validation.json','256 DWORD压栈及高32位保持，256锚点解码检查和7950公式边界')],
      'relations':links(('进入倒向布局','layout-chain-switches'),('此前WORD宽度','mixed-word-shift'),('后续DWORD/加载缺口','layout-chain-next')),
      'unknowns':['DWORD值1没有已证业务名，不是确认的动作ID或时间单位。','固定anchor解码是数据流中的再分发，不能称为恢复了原游戏函数。','未知U和完整旧flags继续保留，未被常量1替换。']},
      {**common,'id':'layout-chain-repair','title':'36指令R10修复：保存目标RDI；16合成几何单独验证','kind':'methodology','status':'inferred',
      'summary':'R10原false分支先保存分发目标RDI和SUB flags，再CLD/REP MOVSB复制256B，恢复目标后PUSH RDI/RET。16个人造F/字节字典只用于覆盖此分支：各8种下移96或80B，没有混入48条件续流或视为游戏实际搬移。',
      'code':[assembly(graph(r10['steps'][0]),'原false36指令在完整frame图中；末尾含PUSH RDI/RET'),
              block(fixture,'明确标记synthetic_only的一步修复用例'),
              block(v['synthetic_repair_geometry'],'16合成几何，非自然续流/实机行为'),
              source('layout_chain_probe.py','48条件与另16合成修复case的生成路径分开')],
      'evidence':[original,evidence(FIX/'summary.json','合成1步边界，与主48case分开'),evidence(OUT/'validation.json','256字节影子复制/新F−8 RET检查；错误REP宽度/DF/POPFQ拒绝')],
      'relations':links(('旧RDI修复的差别','mixed-frame-repair'),('新R10原frame','layout-chain-r10')),
      'unknowns':['合成F和字节值是测试输入，不是发现或读取的游戏内存。','真实续流未触发此false分支，不声称80/96B就是实际路径的搬移幅度。','只投影字节/目标/key/flags关系，不解释任意原生指令或恢复完整CPU快照。']},
      {**common,'id':'layout-chain-next','title':'下一三形状：R10/RDI的DWORD压栈，R11倒源的DWORD间接加载','kind':'research_gap','status':'unknown',
      'summary':'R10停0x198c1eb1/源0x12b75362；U!=0的reverse停0x198b49c0/源0x18e58dba；U==0的RDI停0x1988b768/源0x18e7c362。原图分别出现新DWORD常量或间接DWORD加载，还未套用本阶段规则。',
      'code':[block([{'id':c['id'],'condition':c['condition']['U_condition'],'mode':c['mode'],'state':c['frontier']['state']} for c in cases],'全部48精确停止状态'),
              assembly(graph(r10['frontier']),'下一R10 DWORD形状，未投影'),assembly(graph(nonzero['frontier']),'下一reverse间接DWORD形状，未证明地址/值'),assembly(graph(zero['frontier']),'下一RDI DWORD形状，未投影'),
              source('validate_layout_chain.py','原位、重定位、整数、双向字节与合成修复独立核验实现')],
      'evidence':[original,evidence(ROOT/r10['frontier']['handler_file'],'新宽度与decoder拒绝原因'),evidence(ROOT/nonzero['frontier']['handler_file'],'需要证明的DWORD间接地址'),evidence(ROOT/zero['frontier']['handler_file'],'新RDI decoder及4B存储')],
      'relations':links(('本模块范围','layout-chain-scope'),('已验收DWORD规则','layout-chain-width-anchor'),('全链路缺口','chain-coverage')),
      'unknowns':['三条新原形状尚未投影，不能仅因4B存储相似套用旧key/decoder。','完整VM/Reader/方法注册、出刀/闪避/振刀函数与准确窗口仍缺。','真实游戏和性能收益验收按用户要求暂缓。']}]
    (DOC/'reference/entries-core-layout-chain.json').write_text(json.dumps(entries,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    rows='\n'.join(f"| {c['id']} | {c['mode']} | {len(c['steps'])} | {c['frontier']['state']['handler_rva']} | {c['frontier']['state']['saved_cursor_offset_from_S']} | {c['frontier']['state']['frame_offset_from_S']} |" for c in cases)
    report=f'''# 倒向布局链、DWORD压栈与R10帧修复

第二十六阶段，2026-10-23。原GameAssembly.dll SHA256 `{s['source']['sha256']}`。Phase25冻结输出/工具逐哈希核对；游戏安装目录只读，没有加载DLL、执行游戏或读取进程内存。

## 实际成果与证据范围

48种原条件完整保留：B0的R10正向源各6步；B1/U!=0的R11倒源各29步；B1/U==0的RDI倒源各73步，共1728后继条件实例，另有32次布局切换。两个新切换共97原指令；3255个不同原指令地址包括旧重叠和下一候选，不能当作3255个恢复函数。

另外16个合成修复case只测一条原false profile，与48种条件续流完全分开。没有新增外部读取，U仍保留原条件和来源。完整Reader/方法注册、玩法执行函数、准确振刀/闪避窗口和服务器实现仍缺；真实游戏继续暂缓，TN4.2软件ZIP未覆盖。

## API与关联代码

下列函数名均为本项目命名，不属于恢复的游戏C#方法。原汇编、RVA、file offset、原bytes及关联在[离线API参考](reference/index.html#entry=layout-chain-scope)。实现：[layout_chain_model.py](../../tools/game-research/layout_chain_model.py)、[layout_chain_engine.py](../../tools/game-research/layout_chain_engine.py)、[layout_chain_probe.py](../../tools/game-research/layout_chain_probe.py)。

| 项目函数 / recipe | 参数与返回 | 具体责任 |
| --- | --- | --- |
| recognize_switch(graph) | 原图 → 49/48指令profile或拒绝 | 完整新前缀/后半段byte签名、直接边和末端，不因旧后半段相同就接受 |
| switch_dispatch(recipe, preferred64, word32) | → normalized key、offset/sign32、后继RVA/key64 | 分别复用已验收的reverse/terminal公式；新source bias单独核对 |
| recognize_r10_frame / r10_frame_dispatch | 原图或key64/byte/word32/targetRVA → proof或槽/key/后继 | byte选择frame槽、保存游标−8；NOT/ROL/NOT/ROR尾部等式独立验证 |
| recognize_r10_add / r10_add_dispatch | 原图或key64/word32/targetRVA → proof或key/后继 | 两qword ADD与PUSHFQ时刻；DWORD链等价(word XOR key_low32)+0x16766951 |
| recognize_reverse_dword / reverse_dword_dispatch | 原图或key64/operand32/word32/targetRVA → value_u32、中间key、后继 | 两次原PUSH/XOR DWORD/POP，保存游标−4、写4B，上32位key保持 |
| recognize_rdi_decoder / rdi_decoder_dispatch | 原图或key64/word32/targetRVA → key/后继 | 固定anchor0x198dbc10；无保存区数据效应，保存游标不变 |
| review_r10_repair(graph, selected) | JA false候选 → 36原指令profile或拒绝 | 保存分发目标RDI；key暂存、SUB flags、copy和新帧RET分别记录 |
| parent_definitions(parent) | 父case → 符号定义 | 新保留父ADD的两个operand term和位宽，原完整flags不被补齐 |
| prepare_repair_fixtures(...) | → 16 synthetic_only case | 人造F/字节覆盖未被当前条件续流访问的修复边界，不合并研究结果 |

## 两条倒向源的真实入口

U!=0原入口0x197dd002共49条指令，签名`8b532a4c26905cfc1fcc236d36ff243f2953c0683ec96ca91451de25061d1d20`。从保存区读首选VA0x198e58e5e+delta，交换源/保存角色，DIR64字段0x197d6024抵消delta；DWORD读RVA0x18e58e5a，解码后继0x198a62be/key0x198e88cd5。新布局R11倒源/R8保存/RDI key/RBX分发。

U==0原入口0x1988e09b共48条指令，签名`45d4e919132427da7a5082b7c8682d40793a5aac710d95001176434cfe87015c`。读首选VA0x198e7c4de+delta，DIR64字段0x198dbbf3抵消delta；DWORD读RVA0x18e7c4da，解码后继0x198603f0/key0x1671f833e。新布局RDI倒源/R8保存/R11 key/R9分发。

两条源先减4再读DWORD，当前源游标留在该读取RVA；保存游标均加8，F保留各自父几何。与上一阶段正向源先读再加4不同。原raw零字段只表示装载前零，不能把delta或未知虚拟区内容置零。

## DWORD、key和固定锚点

U!=0路step24原DWORD字面量解码为1：R11连续两次减4，R8减4后存DWORD；第一次key更新处理常量，第二次处理后继偏移，两次仅XOR低32位，保留key高32位。所有字节同处S相对字典，4B写入保留未覆盖字节，不能沿用8B常量压栈。

U==0路step38重新进入RVA0x198dbc10。原LEA R9,[RIP−7]明确将分发锚点设为该RVA，随后只读一个倒向DWORD、更新key/目标和F−8暂存；R8保存游标保持，无额外qword数据传送。项目recipe为rdi_anchor_decoder_v1，不是恢复的业务函数签名。

## R10 ADD的flags与36指令修复

新R10 frame byte槽链为XOR low8→NEG→SUB0x3f→ROR1→XOR0x4c→DEC；qword从F+slot复制到保存区，游标减8。分发DWORD尾部NOT/ROL1/NOT/ROR1可消去为恒等组合，但原字节和独立等式都保留。

原R10 ADD在RVA0x197f1506相加后，先将结果写[R9+8]、PUSHFQ，再CLC、POP [R9]。因此保存值是PUSHFQ时刻的ADD flags；CLC不改变已经压入内存的qword。新addition_flags定义保留两个实际operand term和bits=64，未指定完整系统/控制位。1024次ADD定义交叉检查通过。

36指令false修复签名`39538feca651dd2582ac51faa39ed5b86f479933239c2874b582e0c4d55a9234`，原SUB在RVA0x198c344d，newF=align_down(saved−128,16)−256。原PUSH保存的是RDI分发目标，R10编码源保持；CLD/REP MOVSB向低地址复制256B，恢复flags/目标后在新F执行PUSH RDI/RET。

记录顺序为：旧F−8保存更新key；新F−8保存目标、新F−16保存SUB flags；复制256B并清除目的区对应的未知字节；最后新F−8留下RET分发目标。复制可能覆盖旧key槽，因此不能简单把RET目标记在旧F−8。

这48种条件续流里所有提交JA均true，**没有触发原false修复**。另16个人造F/字节字典用例各执行一个具名规则：8种下移96B、8种下移80B；256次数学字节复制和256次post-copy RET残留检查通过。这些幅度和字节不是读取或发现的游戏实际状态，见[单独fixture目录](../../artifacts/game-research/core-layout-chain-fixtures/summary.json)。

## 下一形状与精确状态

三条下一原形状分别是R10/RDI的另一DWORD常量解码和reverse的DWORD间接读取。当前不把相似宽度当作相同decoder，不猜间接地址或未取得的值。

| case | 当前布局 | 已提交步数 | 下一RVA | 保存游标相对S / B | F相对S / B |
| --- | --- | --- | --- | --- | --- |
{rows}

## 集中核验与复现

3255原指令地址、397相对边、483活跃区间、26段flags、23处既定sign-extension元数据修正及3个36指令profile实例通过。48×16数学环境检查27648后继步骤、512切换、256 DWORD/锚点、1024 ADD定义；连同合成用例共595328初态字节、27136值读、57088存储、8704 JA。另256合成步骤/复制/RET检查、7950公式边界（含全部byte操作数）及60拒绝fixture通过。

```powershell
python -X utf8 tools/game-research/layout_chain_probe.py
python -X utf8 tools/game-research/validate_layout_chain.py
python -X utf8 tools/game-research/build_layout_chain_reference.py
```

主续流每case默认256步，允许1..2048；全部自然停止于新形状而非耗预算。合成fixture刻意单步，输出与主续流分开。[summary](../../artifacts/game-research/core-layout-chain/summary.json)列全部case；[validation](../../artifacts/game-research/core-layout-chain/validation.json)列工具/输出SHA。以正常完成、flat64无回绕、无异步改写、原字节不变、映像/栈域分开为条件；不提供任意原生仿真、完整游戏源码或实际战斗窗口结论。
'''
    (DOC/'core-layout-chain.md').write_text(report,encoding='utf-8')
    print(json.dumps({'entries':len(entries),'cases':48,'switches':32,'following_steps':s['total_conditional_step_instances'],'synthetic_repair_cases':16,'report':str(DOC/'core-layout-chain.md')},ensure_ascii=False))


if __name__=='__main__':main()
