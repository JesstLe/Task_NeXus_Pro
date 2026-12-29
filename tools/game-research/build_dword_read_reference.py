"""Publish DWORD effects, unknown-address reads and known-byte alias limits."""
from pathlib import Path
import hashlib
import json

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-dword-read'
DOC=ROOT/'docs/performance'


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def block(v,label):return {'language':'json','label':label,'sourceKind':'raw_excerpt','content':json.dumps(v,ensure_ascii=False,indent=2)}
def source(n,label):return {'language':'python','label':label,'sourceKind':'project_source','content':(TOOLS/n).read_text(encoding='utf-8')}
def evidence(p,detail):return {'path':str(p.relative_to(ROOT)).replace('\\','/'),'sha256':sha(p),'detail':detail}
def assembly(g,label):return {'language':'asm','label':label,'sourceKind':'disassembly','content':'\n'.join(f"RVA {r['rva']} | file {r['file_offset']} | {r['bytes']:<24} {r['mnemonic']} {r['operands']}" for b in g['blocks'] for r in b['instructions'])}


def main():
    s,v=read(OUT/'summary.json'),read(OUT/'validation.json')
    assert v['passed'] and v['validator_sha256']==sha(TOOLS/'validate_dword_read.py')
    for item in s['helper_hashes']+s['dependencies']+v['independent_helpers']:assert sha(ROOT/item['path'])==item['sha256']
    for path,expected in v['outputs_sha256'].items():assert sha(ROOT/path)==expected
    cases=[read(ROOT/m['path']) for m in s['cases']]
    r10,nonzero,zero=[next(c for c in cases if c['id']==tag) for tag in ('b0-a00','b1-a00-uz0','b1-a00-uz1')]
    record=nonzero['symbol_definitions'][nonzero['steps'][0]['effects'][0]['value']['symbol']]['record']
    alias_summary={k:val for k,val in record.items() if k not in ('known_stack_before_read','value')}
    alias_summary.update(known_stack_cells=len(record['known_stack_before_read']),known_stack_bytes=sum(c['bytes'] for c in record['known_stack_before_read'].values()))
    original={**s['source'],'detail':'原DLL原位字节只读；U/V均非实际读取的游戏内存值。'}
    common={'module':'DWORD读取与字节别名','sources':[{'title':'第二十七阶段技术报告','url':'../core-dword-read.md'},
        {'title':'48条件完整步骤','url':'../../../artifacts/game-research/core-dword-read/summary.json'},
        {'title':'原位/数学/别名独立核验','url':'../../../artifacts/game-research/core-dword-read/validation.json'}]}
    links=lambda *items:[{'label':a,'target':b} for a,b in items]
    graph=lambda row:read(ROOT/row['handler_file'])['graph']
    entries=[{**common,'id':'dword-read-scope','title':'DWORD链：48条件、624步骤，16个条件读取变量非实测','kind':'research_map','status':'observed',
      'summary':'R10各24步、reverse非零各5步、RDI零各10步，共624条件实例。原U仍未知，非零路每case定义一个32位V并保留已知S字节别名约束；没有取得U/V或确认读取成功。1894原指令含旧重叠/下一候选。',
      'code':[block({k:val for k,val in s.items() if k not in ('cases','helper_hashes','dependencies')},'48条件及受限模型范围'),
              block({k:val for k,val in v.items() if k not in ('outputs_sha256','independent_helpers','synthetic_alias_examples')},'集中核验，合成别名/数学样例非游戏数据')],
      'evidence':[original,evidence(OUT/'summary.json','48完整父状态、624步骤、16条件读取变量'),evidence(OUT/'validation.json','9984步骤、256 V定义、512 NAND/ZF、64拒绝fixture')],
      'relations':links(('上一三入口','layout-chain-next'),('DWORD常量/写入','dword-read-literals'),('U+0x118条件读取','dword-read-opaque'),('NAND32消费者','dword-read-consumer'),('严格S相对读取','dword-read-saved'),('下一缺口','dword-read-next')),
      'unknowns':['条件读取正常完成未在实机验证，U/V没有实际数值。','1894地址不是1894个游戏方法，也不代表完整源码恢复。','完整Reader/方法注册、玩法执行/准确窗口及性能收益仍未验证。']},
      {**common,'id':'dword-read-literals','title':'两种DWORD常量解码为0；R10证明向S+88写4B零','kind':'algorithm_reconstruction','status':'inferred',
      'summary':'新R10/RDI DWORD字面量各解码0，两次key XOR仅改低32位。R10从帧槽读S+88指针，再从保存区读DWORD0，保存游标加12后向该S相对地址写4B；未向未知外部地址投影写入。',
      'code':[assembly(graph(r10['steps'][0]),'新R10 DWORD常量与两个低32位key更新'),assembly(graph(zero['steps'][0]),'新RDI DWORD常量与JMP R9'),
              assembly(graph(r10['steps'][2]),'原8B指针、4B值、ADD游标12与间接DWORD写入'),block(r10['steps'][:3],'0→保存区，帧槽8→S+88，严格S写入的完整来源'),
              source('dword_read_model.py','项目8种具名新规则/公式与别名定义；不是恢复出的游戏方法名')],
      'evidence':[original,evidence(OUT/'validation.json','512 DWORD常量/高32位保持，256 S+88/值0/4B写入检查')],
      'relations':links(('此前4B基线','layout-chain-width-anchor'),('本模块范围','dword-read-scope'),('后续源重设','dword-read-next')),
      'unknowns':['S是最初保存栈符号基址，S+88不是确认的游戏字段名或对象偏移。','零写入不证明禁用某项玩法；其业务用途未恢复。','严格地址证明失败时模型应停止，未支持任意外部写入或改游戏内存。']},
      {**common,'id':'dword-read-opaque','title':'原DWORD读取地址U+0x118：V受读取前已知S字节约束','kind':'methodology','status':'inferred',
      'summary':'原MOV RVA0x198b49c5读取4B，地址等价U+0x118，类型/可访问性未知。V仅在正常完成条件下定义为32位值；若某个读取字节命中已建模S字节，该结果字节必须一致，其它字节保守未知。',
      'code':[assembly(graph(nonzero['steps'][0]),'原qword地址加载、DWORD读取和4B目的写入'),block(nonzero['steps'][0],'条件V的原地址/位宽/后继；actual_data_read=false'),
              block(alias_summary,'定义保留读取前完整S字典；此处只展示摘要，完整内容在case.symbol_definitions'),block(v['synthetic_alias_examples'][:24],'合成别名环境示例，不能作为实际U/V'),
              source('dword_read_engine.py','读取前快照、严格S读写、DWORD/flags32数据效应投影')],
      'evidence':[original,evidence(ROOT/nonzero['steps'][0]['handler_file'],'原间接地址/值活跃区间和4B编码'),evidence(OUT/'validation.json','256正常完成数学快照，0..4个已知别名字节、51独立别名fixture和3隔离检查')],
      'relations':links(('U原单次快照来源','follow-external-snapshot'),('V后继消费者','dword-read-consumer'),('S内复制','dword-read-saved')),
      'unknowns':['0x118单位为byte，没有证据将其命名为某个对象字段或判定窗口。','没有声称原地址可读；读取可能失败，正常完成仍是条件。','其它域仍保守未知；不同读取符号不代表同址数值必不同或完全独立。']},
      {**common,'id':'dword-read-consumer','title':'V复制后NAND32(V,V)=~V；ZF等价V==0xFFFFFFFF','kind':'algorithm_reconstruction','status':'inferred',
      'summary':'V先写S+72..75，借S+72指针再读4B写S+68..71。两次DWORD输入相同，NOT/OR得到32位~V，结果写S+72、flags写S+64。SF取bit31，CF/OF=0，AF未定义；完整flags仍保留未知位。',
      'code':[assembly(graph(nonzero['steps'][3]),'reverse原NAND32与PUSHFQ，OR到保存间无flags破坏'),block(nonzero['steps'][:5],'读取、游标指针、4B复制、~V32结果与flags运输'),
              assembly(graph(zero['steps'][8]),'另一RDI NAND32：消费者为原RDX低32位，不是V'),block(zero['steps'][8],'RDI数据来源仍为原X；U/V/X不能混同')],
      'evidence':[original,evidence(OUT/'validation.json','512同操作数NAND/ZF，256 V消费者及精确符号形状检查')],
      'relations':links(('V定义及别名约束','dword-read-opaque'),('原X条件来源','forks-scope'),('后续ADD32缺口','dword-read-next')),
      'unknowns':['此处ZF测试的是V==UINT32_MAX，不能替换成U==0或X==1。','32位逻辑flags不能按64位SF解释，也不把完整RFLAGS补零。','位运算/flags关系仍未关联到攻击、闪避或振刀玩法函数。']},
      {**common,'id':'dword-read-saved','title':'严格S相对DWORD读：SS前缀及RBP+RIZ字节分别核对','kind':'algorithm_reconstruction','status':'inferred',
      'summary':'reverse以SS:[R10]从S+72复制V32；RDI两次以[RBP+RIZ]从已证S地址读4B。8b442500没有REX.X，SIB index=4表示无索引，EA为RBP+0；保存游标都加4，值写DWORD。',
      'code':[assembly(graph(nonzero['steps'][2]),'原SS前缀及4B加载/存储/PUSH RET'),assembly(graph(zero['steps'][5]),'原8b442500：64位默认地址、32位值'),
              block([nonzero['steps'][2],zero['steps'][5],zero['steps'][7]],'地址证明、4B值、覆盖前值和保存游标+4')],
      'evidence':[original,evidence(OUT/'validation.json','768严格S DWORD读取；2份原SIB编码字段核验')],
      'relations':links(('未知来源与已知目的区','dword-read-opaque'),('32位消费者','dword-read-consumer')),
      'unknowns':['SS仅在当前flat64正常完成条件下解释，未读取实机段配置。','S内取到V仍不等于取得真实外部值，只是复制其条件变量。','无法证明S相对地址或缺少源字节时停止，不补零。']},
      {**common,'id':'dword-read-next','title':'下一边界：R10源重设，reverse/RDI的ADD32与flags','kind':'research_gap','status':'unknown',
      'summary':'R10停0x1979fea6/源0x12b753dc，出现新源重设前缀；reverse停0x198350c8/源0x18e58da5；RDI停0x19845e36/源0x18e7c32b，两者为新ADD32候选。未套用ADD64或旧前缀契约。',
      'code':[block([{'id':c['id'],'condition':c['condition']['U_condition'],'mode':c['mode'],'state':c['frontier']['state']} for c in cases],'全部48精确停止状态，F保持原几何'),
              assembly(graph(r10['frontier']),'新R10源切换候选，未验收'),assembly(graph(nonzero['frontier']),'reverse下一ADD32候选，未投影'),assembly(graph(zero['frontier']),'RDI下一ADD32候选，未投影'),
              source('validate_dword_read.py','原位/整数/字节别名/位宽/flags独立核验完整实现')],
      'evidence':[original,evidence(ROOT/r10['frontier']['handler_file'],'新前缀和拒绝原因'),evidence(ROOT/nonzero['frontier']['handler_file'],'新ADD32及decoder'),evidence(ROOT/zero['frontier']['handler_file'],'另一ADD32与PUSHFQ时刻')],
      'relations':links(('本模块范围','dword-read-scope'),('已证NAND32输入来源','dword-read-consumer'),('全链路缺口','chain-coverage')),
      'unknowns':['下一ADD32的进位/溢出/SF与32位保存覆盖需单独审查。','完整Reader/方法注册、玩法执行/准确窗口与服务器实现仍缺。','真实游戏运行与帧数/触发速度收益验收继续暂缓。']}]
    (DOC/'reference/entries-core-dword-read.json').write_text(json.dumps(entries,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    rows='\n'.join(f"| {c['id']} | {len(c['steps'])} | {len(c['conditional_external_reads'])} | {c['frontier']['state']['handler_rva']} | {c['frontier']['state']['saved_cursor_offset_from_S']} | {c['frontier']['state']['frame_offset_from_S']} |" for c in cases)
    report=f'''# DWORD读写、条件地址与32位NAND消费者

第二十七阶段，2026-10-23。原GameAssembly.dll SHA256 `{s['source']['sha256']}`；安装目录只读，Phase26证据逐哈希核对。没有加载DLL、启动游戏或采集U/V。

## 结果和明确范围

48父条件及几何全保留：R10各24步、U!=0的reverse各5步、U==0的RDI各10步，共624条件步骤实例。32个到达layout/root组合，1894个不同原指令地址含旧重叠与下一候选，不能作为新增函数数量。

非零路径各定义一个32位条件读取变量V，合计16个条件实例，均actual_data_read=false。V只在原读取正常完成时定义，未验证正常完成或真实地址/内容。U仍为原未知qword，X仍为最初RDX快照低32位，三者来源分开。完整Reader/方法注册、玩法执行函数、准确窗口和服务器实现仍缺；真实游戏暂缓，软件ZIP未覆盖。

## 开发API和原代码

以下为本项目函数/recipe名，不是恢复的游戏C#方法。原汇编保留RVA、file offset、bytes、活跃区间/flags和边；完整关联在[离线API参考](reference/index.html#entry=dword-read-scope)。实现：[dword_read_model.py](../../tools/game-research/dword_read_model.py)、[dword_read_engine.py](../../tools/game-research/dword_read_engine.py)、[dword_read_probe.py](../../tools/game-research/dword_read_probe.py)。

| 项目函数 / recipe | 参数与返回 | 行为与限制 |
| --- | --- | --- |
| recognize_r10_dword / r10_dword_dispatch | 原图或key64/operand32/word32/targetRVA → proof或value32/key/后继 | 新R10常量解码0；两个低32位key XOR，保存游标−4 |
| recognize_rdi_dword / rdi_dword_dispatch | 同上 | 新RDI常量解码0；偏移链NEG/DEC/NEG/DEC保留并独立化简 |
| recognize_r10_write32 / write32_dispatch | 原图或key64/word32/targetRVA → proof或key/后继 | 从保存区读8B指针+4B值，游标+12，向已证S地址写4B；未知外部写入不投影 |
| recognize_reverse_read32 / read32_dispatch | 原图或key64/word32/targetRVA → proof或key/后继 | 任意地址条件读4B，保存游标+4并写DWORD；地址/成功未证 |
| conditional_dword_snapshot(label,pointer,site,memory) | → 32位value及conditional_dword_read定义 | 保存读取前S字典；已知别名字节固定对应结果字节，其它字节保守未知 |
| recognize_reverse_saved32 / reverse_saved32_dispatch | 原图或key/word/target → proof或后继 | SS:[R10]读4B，严格S地址与现有字节，保存游标+4 |
| recognize_rdi_saved32 / rdi_saved32_dispatch | 同上 | 8b442500按原SIB解释为RBP+0，无index；读写值4B |
| recognize_nand32(graph,mode) / reverse_nand32_dispatch / rdi_nand32_dispatch | 原图或key/word/target → proof或后继 | DWORD/DWORD NOT/OR；游标−4、结果4B/flags8B，保留32位SF/ZF |

## R10把DWORD零写向S+88

R10 step0解码DWORD0，保存游标由S−1608减4到S−1612。step1原frame槽8取到S+88指针，压8B至S−1620。step2读8B该指针和其后4B零值，保存游标加12回S−1608，然后向[S+88]写4B零。对16种几何均核对，256次数学写入检查通过。未覆盖的相邻字节保留，不能把这次写入放大为8B或把S+88命名为游戏字段。

## U+0x118条件读取与别名约束

reverse原MOV RVA0x198b49c5从[RSi]读DWORD。此前完整数据链给出的地址term是U+0x118（byte偏移），U!=0；类型、地址域和可读性未知。不能据此命名对象字段或假装取得值。

V为正常完成条件下的uint32抽象结果，term保留低32位mask。定义携带**目的写入前**完整S字节字典：对于每个地址U+0x118+j，若它与已有S字节相同，该V字节必须等于读取前字节；未建模字节保守未知。这里没有假定U指向映像、栈之外或与已知字节独立。其它内存域仍无数值结论，读取失败路径未验收。

独立合成环境覆盖0/1/2/3/4个已知别名字节：本批256条件读取数学检查中，169无已知S别名、84全4B已知、1/2/3B各1个；另51个稀疏字节fixture覆盖所有数量，3个深复制/标识隔离检查通过。样例U/V和别名地址不是游戏内存采样，也不证明地址正常可读。

## V的真实后继消费者

非零case的步骤为：

1. 条件DWORD V写S+72..75，保存游标S+68→S+72。
2. 压入S+72地址到S+64。
3. 从SS:[S+72]读4B V，保存游标+4为S+68，写S+68..71。
4. 从S+68和S+72分别读DWORD，两输入相同；NOT/OR得到NAND32(V,V)=~V mod2^32。新保存游标S+64；结果4B写S+72..75，flags8B写S+64..71。
5. 把flags搬到原frame槽，保存游标回S+72。

OR的CF/OF=0、AF未定义，SF来自结果bit31，ZF=1等价V==0xFFFFFFFF。256次V消费者及其精确符号形状、两路合计512次同输入NAND/ZF检查通过。另一RDI路径的NAND输入来自原RDX低32位X，结果~X32；它不是V或U。完整flags未补零，新的logical_flags32定义保留bits=32和result term。

## 已证S读取与下一边界

RDI两次DWORD读取只在S相对地址/4B已存在时投影；原8b442500的SIB index4且无REX.X，解释为RBP+0，32位值/默认64位地址。reverse显式SS前缀单独保留，以flat64正常完成为条件，没有读取实机段配置。768次严格S读取通过。

下一R10入口0x1979fea6（源0x12b753dc）出现新源重设前缀；reverse的0x198350c8（源0x18e58da5）、RDI的0x19845e36（源0x18e7c32b）是不同ADD32候选。尚未投影，不套用ADD64或旧切换前缀。全部条件自然停于这些新形状，未耗256步预算。

| case | 已提交步数 | 条件读取变量数（非实际读取） | 下一RVA | 保存游标相对S / B | F相对S / B |
| --- | --- | --- | --- | --- | --- |
{rows}

## 集中核验与复现

1894原指令、293相对边、277活跃区间、22 flags、7处既定sign-extension元数据修正、17个旧literal修复profile实例及2份原SIB检查通过。48×16数学环境检查9984步骤、585088初态字节、10496值读、20736存储、7424 JA；512 DWORD常量、256 S+88写入、256 V定义、768 S读取、512 NAND/ZF、256 V消费者，480新公式边界及64拒绝fixture通过。

```powershell
python -X utf8 tools/game-research/dword_read_probe.py
python -X utf8 tools/game-research/validate_dword_read.py
python -X utf8 tools/game-research/build_dword_read_reference.py
```

每case默认256步、允许1..2048。[summary](../../artifacts/game-research/core-dword-read/summary.json)列全部case；[validation](../../artifacts/game-research/core-dword-read/validation.json)列原位/整数/别名核验和工具/输出SHA。模型以正常完成、原字节不变、flat64、无异步改写等既有条件继续；本阶段不确认未知地址域，也未运行任意原生指令、读取host内存、取得游戏动作函数或测量性能收益。
'''
    (DOC/'core-dword-read.md').write_text(report,encoding='utf-8')
    print(json.dumps({'entries':len(entries),'cases':48,'conditional_steps':s['total_conditional_step_instances'],'conditional_reads_not_acquired':16,'report':str(DOC/'core-dword-read.md')},ensure_ascii=False))


if __name__=='__main__':main()
