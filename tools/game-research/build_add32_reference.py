"""Publish ADD32 flags and the saved equality-to-one information."""
from pathlib import Path
import json
from build_dword_read_reference import read,sha,block,source,evidence,assembly

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-add32'
DOC=ROOT/'docs/performance'


def main():
    s,v=read(OUT/'summary.json'),read(OUT/'validation.json')
    assert v['passed'] and v['validator_sha256']==sha(TOOLS/'validate_add32.py')
    for item in s['helper_hashes']+s['dependencies']+v['independent_helpers']:assert sha(ROOT/item['path'])==item['sha256']
    for path,expected in v['outputs_sha256'].items():assert sha(ROOT/path)==expected
    cases=[read(ROOT/m['path']) for m in s['cases']]
    r10,nz,z=[next(c for c in cases if c['id']==tag) for tag in ('b0-a00','b1-a00-uz0','b1-a00-uz1')]
    graph=lambda row:read(ROOT/row['handler_file'])['graph']
    common={'module':'ADD32与等值状态位','sources':[{'title':'第二十八阶段报告','url':'../core-add32.md'},
        {'title':'48条件与完整步骤','url':'../../../artifacts/game-research/core-add32/summary.json'},
        {'title':'原位/位宽/别名/结构独立核验','url':'../../../artifacts/game-research/core-add32/validation.json'}]}
    original={**s['source'],'detail':'原GameAssembly.dll只读原位字节；U/V及完整flags没有实际采集。'}
    links=lambda *items:[{'label':a,'target':b} for a,b in items]
    entries=[{**common,'id':'add32-scope','title':'ADD32续流：48条件、544步骤；没有新增未知读取','kind':'research_map','status':'observed',
      'summary':'R10各24步、reverse非零各6步、RDI零各4步，共544后继实例，另16次源重设。继承V读取前S字节约束；1521原指令地址含旧重叠/下一候选，不是新增函数数量。',
      'code':[block({k:val for k,val in s.items() if k not in ('cases','helper_hashes','dependencies')},'阶段范围与条件'),
              block({k:val for k,val in v.items() if k not in ('outputs_sha256','independent_helpers')},'集中核验及结构证明')],
      'evidence':[original,evidence(OUT/'summary.json','48条件、544步骤、16源重设'),evidence(OUT/'validation.json','8704步骤、32 ADD输入结构/16 V比较结构及51拒绝fixture')],
      'relations':links(('上一DWORD/NAND','dword-read-next'),('V等于1的状态位','add32-field-one'),('32位flags与原X','add32-width'),('R10源重设','add32-source-reset'),('下一缺口','add32-next')),
      'unknowns':['正常完成/未知U/V约束仍在，未实际读取游戏内存。','本阶段只是保存ZF信息的关系，没有证明之后哪个分支/玩法会消费它。','完整Reader/方法注册、玩法执行和准确窗口仍缺。']},
      {**common,'id':'add32-field-one','title':'U+0x118读出的V：~V+1→−V，NAND后V−1，ZF等价V==1','kind':'algorithm_reconstruction','status':'inferred',
      'summary':'原32位输入来自父阶段~V和常量1。ADD32结果−V，复制到两个DWORD后NAND32得到V−1；这次OR保存的ZF恰为V==1。它与先前~V的ZF等价V==UINT32_MAX是两次不同状态位。',
      'code':[assembly(graph(nz['steps'][0]),'原reverse ADD32、4B结果、8B flags与PUSHFQ时刻'),assembly(graph(nz['steps'][4]),'原两份−V32的NAND32及保存flags'),
              {'language':'text','label':'已证uint32代数，U/V没有数值结论','sourceKind':'project_source','content':'A = (~V + 1) mod 2^32 = -V mod 2^32\nB = NAND32(A,A) = ~A mod 2^32 = V - 1 mod 2^32\nZF_ADD = 1 iff V == 0\nZF_NAND = 1 iff V == 1\nCF_ADD = 1 iff V == 0\nOF_ADD = 1 iff V == 0x80000000'},
              block(nz['steps'],'6步完整复制/保存区覆盖与不同flags来源')],
      'evidence':[original,evidence(OUT/'validation.json','父~V/1实际输入结构、两份ADD结果结构、256 V==1/ZF及256 CF/ZF/OF检查')],
      'relations':links(('V原读取与别名约束','dword-read-opaque'),('前一次NAND的不同ZF','dword-read-consumer'),('32位flags细节','add32-width'),('后续DWORD运输未审查','add32-next')),
      'unknowns':['未把ZF快照等价关系包装成已恢复的if(V==1)高层控制流。','V地址类型、读取成功与真实值未知，没有证据命名为攻击/振刀开关。','V别名约束完整继承；不能把它改成无条件独立随机数。']},
      {**common,'id':'add32-width','title':'32位CF/OF/SF与原X：另一条ADD32是~X+0','kind':'algorithm_reconstruction','status':'inferred',
      'summary':'ADD32读两个DWORD，保存游标减4，结果写新游标+8的4B、flags写新游标8B。SF取bit31。RDI路输入~X和0，结果~X，CF/OF/AF均0；没有把原X误认成V。',
      'code':[assembly(graph(z['steps'][0]),'原RDI ADD32，PUSHFQ后ADC不会改已压入的flags'),block(z['steps'],'原X的4步来源、结果与覆盖'),
              source('add32_model.py','本项目两个ADD32识别器/分发公式与新48指令源重设profile'),source('add32_engine.py','32位ADD结果/操作数定义、32/64位ZF元数据与原字节效应')],
      'evidence':[original,evidence(OUT/'validation.json','256原X+零检查、256 V进位/溢出、32结构输入及9算术边界')],
      'relations':links(('V路径的不同输入','add32-field-one'),('原X与U/V分开','dword-read-consumer')),
      'unknowns':['ADD32的结果/flags关系明确，完整RFLAGS系统/控制位仍未赋值。','CWDE写RAX是scratch，未套用只适用于CWD/CDQ/CQO的元数据修正。','64位加法规则不能替代此处32位的进位、溢出和覆盖。']},
      {**common,'id':'add32-source-reset','title':'新R10源重设：48指令、kill低字节scratch、DIR64抵消','kind':'algorithm_reconstruction','status':'inferred',
      'summary':'原新前缀先对R10B做scratch运算，随后MOV R10,R8完整覆盖，再从新源读DWORD。来源首选VA0x198e7112e+delta，DIR640x198af591抵消delta，后继0x19891874；saved R9加8，F保持。',
      'code':[assembly(graph(r10['initial']['source_switch']),'新48原指令完整profile'),block(r10['initial']['source_switch'],'原指针/重定位/编码DWORD/新key/后继与栈槽'),source('add32_probe.py','16源重设+32原条件carry，保留所有旧alias/width定义')],
      'evidence':[original,evidence(OUT/'validation.json','48原指令全签名、手工PE重定位和256源契约检查')],
      'relations':links(('旧R10源切换API','forks-switch-api'),('本阶段范围','add32-scope'),('下一R10游标操作','add32-next')),
      'unknowns':['低字节scratch的结果未计算；只因原完整覆盖/后继profile证明不影响实际源。','仍需正常完成和原代码/编码字节不变，不代表真实游戏可达。','原指令profile不是原游戏C#函数边界。']},
      {**common,'id':'add32-next','title':'下一三形状：R10游标压栈、reverse DWORD运输、RDI NOR32','kind':'research_gap','status':'unknown',
      'summary':'R10停0x19871923/源0x18e711b0；非零reverse停0x198c39b3/源0x18e58d8b；零RDI停0x198952bf/源0x18e7c31a。新游标/4B运输/NOR32需单独审查，下一flags或数据消费尚未确认。',
      'code':[block([{'id':c['id'],'condition':c['condition']['U_condition'],'mode':c['mode'],'state':c['frontier']['state']} for c in cases],'48精确终态和几何'),
              assembly(graph(r10['frontier']),'下一R10游标压栈候选'),assembly(graph(nz['frontier']),'下一reverse DWORD运输候选'),assembly(graph(z['frontier']),'下一RDI NOT/AND NOR32候选'),source('validate_add32.py','独立原位、整数、继承别名与结构证明实现')],
      'evidence':[original,evidence(ROOT/r10['frontier']['handler_file'],'新游标/分发规则拒绝原因'),evidence(ROOT/nz['frontier']['handler_file'],'4B运输与byte槽尚未投影'),evidence(ROOT/z['frontier']['handler_file'],'新NOR32及decoder原图')],
      'relations':links(('已知V==1状态位','add32-field-one'),('全链路缺口','chain-coverage')),
      'unknowns':['下一三形状未投影，V==1状态位的实际后续消费者仍待定位。','完整Reader/方法注册、玩法函数、准确窗口和服务器实现仍缺。','真实游戏和性能收益验收继续暂缓。']}]
    (DOC/'reference/entries-core-add32.json').write_text(json.dumps(entries,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    table='\n'.join(f"| {c['id']} | {len(c['steps'])} | {c['frontier']['state']['handler_rva']} | {c['frontier']['state']['saved_cursor_offset_from_S']} | {c['frontier']['state']['frame_offset_from_S']} |" for c in cases)
    report=f'''# ADD32、条件读取值与等于1的状态位

第二十八阶段，2026-10-23。原GameAssembly.dll SHA256 `{s['source']['sha256']}`；安装目录只读。沿Phase27冻结48状态继续，完整保留U/V、读取前S字节别名、logical_flags32及旧ADD定义。没有实际采集U/V、加载DLL或运行游戏。

## 本阶段结果

R10各24步、U!=0 reverse各6步、U==0 RDI各4步，共544后继条件实例，另16次源重设。27个后继layout/root组合；1521不同原指令地址包括旧重叠和下一候选，不能称为1521个新增游戏函数。没有新增外部读取。

最具体的新关系是：U+0x118处条件读取的V，经~V+1和下一NAND32得到V−1，该OR保存的ZF等价V==1。这里只确认数据/状态位关系；尚未证明之后哪个高层分支消费它，更未确认业务字段名、读取成功或任何攻击/振刀窗口。

## 开发API与原汇编

所有以下名字属于本项目研究工具，不是恢复的原C#方法。完整原bytes/RVA/file offset、关联在[离线API](reference/index.html#entry=add32-scope)。实现：[add32_model.py](../../tools/game-research/add32_model.py)、[add32_engine.py](../../tools/game-research/add32_engine.py)、[add32_probe.py](../../tools/game-research/add32_probe.py)。

| 项目函数 | 输入 / 返回 | 行为与边界 |
| --- | --- | --- |
| recognize_switch(graph) | 原图→48指令profile或拒绝 | 新R10前缀，包含低8位scratch被MOV R10,R8完整覆盖的事实 |
| switch_dispatch(preferred64,word32) | → normalized key、offset/sign32、后继/key | 复用既定R10源切换公式，新前缀/原DWORD/DIR64字段独立核验 |
| recognize_add32(graph,mode) | reverse/rdi_reverse原图→proof或拒绝 | 真实DWORD输入、ADD/4B结果/8B flags、PUSHFQ时刻、JA与寄存器区间 |
| reverse_add32_dispatch / rdi_add32_dispatch | key64,word32,targetRVA→key64、offset、后继 | 两套原DWORD变换分别实现，低32位key更新/高32位保持 |
| ADD32具名效应 | saved字节字典/操作数→新字典/定义 | saved−4，结果DWORD写saved+8，flags qword写saved；addition_flags32携带operand/result term与bits=32 |
| zero_flag_predicate | flags定义/提取term→关联或None | 支持已证32/64位加法/逻辑结果的ZF；不把完整flags改成0/1 |

## V路径的等值信息

令V为Phase27那次DWORD读取在正常完成时的32位值，仍受读取前已知S字节别名约束：

```text
A = (~V + 1) mod 2^32 = (-V) mod 2^32
B = NAND32(A,A) = ~A mod 2^32 = (V - 1) mod 2^32
ZF_ADD = 1 iff V == 0
CF_ADD = 1 iff V == 0
OF_ADD = 1 iff V == 0x80000000
ZF_NAND = 1 iff V == 1
```

reverse step0原输入为父NAND结果~V32和原DWORD常量1；结果−V32写S+76..79，ADD flags写S+68..75。step1搬走flags；step2压S+76指针；step3从该S地址读4B−V，再写第二份；step4原NAND32两输入都为−V，结果V−1写S+76，另一次OR flags写S+68；step5搬走这次flags。

32份ADD实际输入结构与16份后继双输入结构逐一核对。不是仅因为几个数值样例相同就认定同源。两次flags不同；Phase27第一次~V的ZF等价V==UINT32_MAX，当前ADD的ZF等价V==0，当前后继NAND的ZF等价V==1，不能混为一谈。

## 32位flags和原X路径

ADD32的CF按a+b是否超过2^32−1，OF按有符号同号相加变号，SF取结果bit31，ZF按32位结果为0，PF按低8位偶校验，AF按低4位进位。完整flags系统/控制位仍未赋实机值。

U==0的RDI路径输入为原RDX低32位X的~X32和常量0，结果~X不变，CF/OF/AF=0，ZF等价X==UINT32_MAX。这里仍在父B=X!=1条件内，X和U/V来源没有被替换。原CWDE写RAX属于scratch并被word load覆盖，没有错误套用只修正CWD/CDQ/CQO的元数据规则。原ADC等flags破坏发生于PUSHFQ之后，不改变已保存到栈内的flags。

## R10新源重设

新入口RVA0x1979fea6共48指令，签名`461c9ad86b00f1e847ab7fcc6d174feb931f4e04f4ada780a7aa5d6f95850694`。从保存区读首选VA0x198e7112e+delta，先有R10B scratch，后MOV R10,R8全覆盖；原零DIR64字段0x198af591装载后为delta并抵消，原DWORD来自RVA0x18e7112e。分发到0x19891874/key0x1671933fa，R10源变为0x18e71132，R9保存游标加8，F保留各自几何。

## 精确终态与下一环节

R10下一0x19871923/源0x18e711b0为新游标压栈；reverse下一0x198c39b3/源0x18e58d8b为DWORD运输；RDI下一0x198952bf/源0x18e7c31a为新NOR32。三者未投影，不能套用qword运输或其它decoder。V==1信息如何被后续消费仍待定位。

| case | 已提交步数 | 下一RVA | 保存游标相对S / B | F相对S / B |
| --- | --- | --- | --- | --- |
{table}

## 集中核验与复现

1521原指令、169相对边、220活跃区间、11段flags、1处既定sign-extension元数据修正、4个旧修复profile实例及1份SIB检查通过。48×16数学环境：8704步骤、585088初态字节、9472值读、18432存储、1792 JA；256源重设、256继承别名、256 V的CF/ZF/OF、256 V==1/ZF、256原X+0、512 S内DWORD读取。32输入结构/16双输入结构、9算术边界、85新分发公式边界及51拒绝fixture通过。

```powershell
python -X utf8 tools/game-research/add32_probe.py
python -X utf8 tools/game-research/validate_add32.py
python -X utf8 tools/game-research/build_add32_reference.py
```

每case默认256步、允许1..2048，实际自然停于新形状而非耗预算。输出/工具SHA在[validation](../../artifacts/game-research/core-add32/validation.json)，case列表在[summary](../../artifacts/game-research/core-add32/summary.json)。模型继承正常完成/原编码字节不变/flat64等条件，V仍保持原字节别名约束；数学样例不是游戏数据。完整Reader/方法注册、玩法函数/准确窗口和服务器实现仍缺，真实游戏和性能收益验收继续暂缓，软件ZIP未覆盖。
'''
    (DOC/'core-add32.md').write_text(report,encoding='utf-8')
    print(json.dumps({'entries':len(entries),'cases':48,'conditional_steps':s['total_conditional_step_instances'],'switches':16,'report':str(DOC/'core-add32.md')},ensure_ascii=False))


if __name__=='__main__':main()
