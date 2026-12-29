"""Publish byte-proven saved-DWORD consumers and loader flag-value paths."""
from pathlib import Path
import json
from build_dword_read_reference import read,sha,block,source,evidence,assembly

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-loader-consumers'
DOC=ROOT/'docs/performance'


def main():
    s,v=read(OUT/'summary.json'),read(OUT/'validation.json')
    assert v['passed'] and v['validator_sha256']==sha(TOOLS/'validate_loader_consumers.py')
    for item in s['helper_hashes']+s['dependencies']+v['independent_helpers']:assert sha(ROOT/item['path'])==item['sha256']
    for path,digest in v['outputs_sha256'].items():assert sha(ROOT/path)==digest
    cases=[read(ROOT/m['path']) for m in s['cases']]
    attach,nz,z=[next(c for c in cases if c['id']==tag) for tag in ('dll-1','dll-0-unonzero','dll-0-uzero')]
    count=s['total_conditional_step_instances']
    graph=lambda row:read(ROOT/row['handler_file'])['graph']
    links=lambda *items:[{'label':a,'target':b} for a,b in items]
    original={**s['source'],'detail':'原GameAssembly.dll只读；实际执行与加载条件尚未实机观测。'}
    common={'module':'加载值消费者与字节来源','sources':[{'title':'第三十一阶段报告','url':'../core-loader-consumers.md'},
        {'title':'七条条件路径','url':'../../../artifacts/game-research/core-loader-consumers/summary.json'},
        {'title':'独立原字节与来源审计','url':'../../../artifacts/game-research/core-loader-consumers/validation.json'}]}
    stripped={k:x for k,x in v.items() if k not in ('outputs_sha256','independent_helpers','synthetic_negative_fixtures')}
    transport_rows=[r for c in (attach,z) for r in c['steps'] if r['named_operation']=='transport' and r['value_bytes']==4]
    flags_rows=[{'id':c['id'],'steps':c['steps']} for c in (nz,z)]
    entries=[
      {**common,'id':'loader-consumers-scope','title':f'加载值消费者：7状态、{count}步骤，保留原始字节与条件',
       'kind':'research_map','status':'observed','summary':f'进程加载路径{len(attach["steps"])}步，其他通知U!=0各{len(nz["steps"])}步、U==0各{len(z["steps"])}步。读取前的S字节、旧flags定义及加载约束完整继承；没有新增外部内存值。',
       'code':[block({k:x for k,x in s.items() if k not in ('cases','helper_hashes','dependencies')},'本批范围'),block(stripped,'集中核验及可复现来源'),source('loader_consumers_probe.py','本项目阶段入口与父状态准备')],
       'evidence':[original,evidence(OUT/'validation.json','原字节、活跃区间、独立公式和数学字节字典核验')],
       'relations':links(('前一阶段终态','loader-follow-next'),('S+88读取来源','loader-consumers-read'),('DWORD传送','loader-consumers-transport'),('旧flags消费者','loader-consumers-flags'),('下一边界','loader-consumers-next')),
       'unknowns':['本批步骤不是游戏执行次数或恢复的方法数量。','完整映像/metadata、方法注册和玩法判定窗口仍未恢复。']},
      {**common,'id':'loader-consumers-read','title':'R10间接读取：S+88的低4字节为0，高4字节保持原来源',
       'kind':'algorithm_reconstruction','status':'inferred','summary':'0x197aee35从保存区取S+88指针，仅读DWORD。零来自Phase27的明确4B写入，随后没有覆盖。S+92..95仍来自旧PUSHFQ；不能将整个QWORD清零，也不能把地址命名为metadata头。',
       'code':[assembly(graph(attach['steps'][0]),'原R10地址装载/4B读取/4B写入与分发'),block(attach['steps'][0],'本次读取和精确覆盖'),block(v['read_origin_audit'],'跨阶段指针和零值来源'),source('loader_consumers_model.py','项目守卫与纯整数解码')],
       'evidence':[original,evidence(OUT/'validation.json','读取来源链、历史写入及之后无覆盖检查')],
       'relations':links(('先前S相对DWORD写入','dword-read-saved'),('指针形成和搬移','loader-follow-source'),('后续4B传送','loader-consumers-transport')),
       'unknowns':['只在冻结的条件路径与正常完成假设下成立；不是实机读取。','没有证据将S+88命名为游戏业务字段。']},
      {**common,'id':'loader-consumers-transport','title':'DWORD帧传送：通知值与读取到的零分别保留4B宽度',
       'kind':'algorithm_reconstruction','status':'inferred','summary':'RDI路径先把原通知值X低32位写入F+40，该槽随后被8B flags覆盖；R10分别将读取到的零和新常量零写F+48/F+52。每次仅4B读写，不能在第一写时额外清零邻接4B。',
       'code':[assembly(graph(r),'原'+r['recipe']) for r in transport_rows]+[block(transport_rows,'各次4B值源、偏移、旧值与后继'),source('loader_boundary_model.py','本项目NOR64及4B传送识别/整数公式')],
       'evidence':[original,evidence(OUT/'validation.json','4B读取/写入、槽偏移和相邻字节保留')],
       'relations':links(('通知X来源','loader-follow-notify'),('读取零的来源','loader-consumers-read'),('下一候选','loader-consumers-next')),
       'unknowns':['帧槽偏移不能直接解释为游戏对象字段。','滚动key只是该编码流的状态，不证明已解出完整映像或metadata。']},
      {**common,'id':'loader-consumers-flags','title':'状态位合成：ADD flags的0x815位与NOR32 flags其余位合并',
       'kind':'algorithm_reconstruction','status':'inferred','summary':'两路先得到旧ADD32 flags &0x815。零U路径再形成NOR32 flags &~0x815，两部分没有共同置位，因此ADD等价OR，组合值写F+88。作为数据的旧flags、运算新产生的flags及其保存位置分别记录。',
       'code':[block(flags_rows,'两条模式的常量/NOR步骤，完整值源及flags'),block(v.get('flags_mask_audit',{}),'独立掩码来源与数学检查')],
       'evidence':[original,evidence(OUT/'validation.json','原AND64到PUSHFQ时刻及独立旧flags值流检查')],
       'relations':links(('非零U的旧ADD flags','loader-follow-dword'),('零U的原ADD32','add32-width'),('条件通知来源','entry-role-arguments')),
       'unknowns':['完整RFLAGS并非已知；不同保存时刻、32位ADD与64位NOR的状态位不能混用。','尚未由此证明玩法判定、服务器裁决或时间窗口。']},
      {**common,'id':'loader-consumers-next','title':'加载链新边界与可复现工具接口',
       'kind':'research_map','status':'unknown','summary':'每条路径保留准确source/key/saved/F和停止原因。只提交已审查固定效果，新候选原图即使字节已核对也不计作已完成效果恢复。',
       'code':[block([{k:c[k] for k in ('id','constraints','frontier')} for c in cases],'完整条件与精确终态'),
         *[assembly(graph(c['frontier']),'下一候选 '+c['id']) for c in (attach,nz,z)],source('loader_consumers_engine.py','项目命名效果与S字节字典'),source('validate_loader_consumers.py','独立核验工具')],
       'evidence':[original,evidence(OUT/'summary.json','终态及实际停止原因')],
       'relations':links(('本批范围','loader-consumers-scope'),('玩法窗口仍缺','combat-window-evidence-gap')),
       'unknowns':['完整加载/映像与metadata还原、方法注册、玩法执行和准确窗口仍缺。','无新增实机性能收益或端到端输入延迟证据。']}
    ]
    (DOC/'reference/entries-core-loader-consumers.json').write_text(json.dumps(entries,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    table='\n'.join(f"| {c['id']} | {len(c['steps'])} | {c['frontier']['reason']} | {c['frontier']['state']['handler_rva']} | {c['frontier']['state']['source_cursor_rva']} | {c['frontier']['state']['rolling_key_hex']} | {c['frontier']['state']['saved_cursor_offset_from_S']} / {c['frontier']['state']['frame_offset_from_S']} |" for c in cases)
    report=f'''# 加载值消费者、DWORD来源与旧状态位

第三十一阶段，2026-10-23。原GameAssembly.dll SHA256 `{s['source']['sha256']}`。沿第三十阶段冻结的七个条件终态继续，共{count}个命名效果实例：process attach {len(attach['steps'])}步，其他三种通知U!=0各{len(nz['steps'])}步、U==0各{len(z['steps'])}步。这里只使用原文件静态字节、纯整数公式和保存区字节字典，不执行DLL，不读取游戏进程内存。

## S+88为何可以确定读到DWORD零

Phase30 step10取S−1520，step11推入常量0x648，step12相加形成S+88。指针通过step14、49、58、79依次搬运，最终在S−1616；后五步不覆盖这个指针。它指向的低4B早在Phase27 step2由原`MOV DWORD PTR[RDX],EBX`写为0，此后各阶段均未覆盖。

S+88起初属于入口PUSHFQ快照，并不是初始零。该旧写入只改S+88..91；S+92..95仍保留旧来源。新root0x197aee35的`MOV EBX,DWORD PTR[RDX]`因此读取0，保存游标仅前进4B，写S−1612..−1609。此链不能解释成读取PE或metadata头。原图44条指令、历史指针/写入链和无覆盖审计见[开发条目](reference/index.html#entry=loader-consumers-read)。

新编码源RVA0x12b6952a、文件偏移0x77892a，原字节a4ce963c；按32位XOR/NOT/BSWAP/ROR/ADD/BSWAP得到有符号增量+340062。后继0x19801e93，key0xed5d1755，source0x12b6952e，saved S−1612，F S−2112。滚动key高32位保持；尾部PUSH RDI/RET在F−8留下后继VA。

## 4字节传送与旧状态位的数据链

零U路径从S+76读取通知X的低32位，按byte selector写F+40，游标前进4B；该槽在step4又被8B flags覆盖，因此它不是永久保存的通知字段。进程加载路径使用新的R10 DWORD transport将读到的零写F+48，另一新解出的DWORD零写F+52；第一写完成时相邻4B仍需保留，不能提前合并成8B清零。

非零U路径读取两份旧ADD32(~V,1) flags，零U路径读取旧ADD32(~X,0) flags；NOR64得到它们的取反值。后续常量0xfffffffffffff7ea等于64位~0x815，再经NOR得到旧ADD flags &0x815。

零U路径继续通过两次NAND形成Phase30 NOR32 flags &~0x815。step16把两项相加；因置位区间不相交，ADD结果等价OR，即 `(旧ADD32 flags &0x815) | (NOR32 flags &~0x815)`。step18将组合值写F+88（S−360）。掩码涉及bit0/2/4/11，即CF/PF/AF/OF；其余位来自另一份保存值。完整未知位和各次运算新产生的flags均保留，尚未证明后继POPFQ或玩法使用。

## 开发接口

| 本项目函数 | 作用 | 证据边界 |
| --- | --- | --- |
| recognize_r10_read32 | 按原图审查指针/值存活区、4B宽度和分发 | 指针必须在保存区字典中可证明，未知地址停止 |
| r10_read32_dispatch | 固定DWORD编码的纯整数变换 | 不执行原生代码；高32位key保留 |
| recognize_boundary / boundary_specs | NOR64和4B传送的独立形状/效果合同 | 严格区分JMP和PUSH/RET残留 |
| prepare_cases / run_stage | 继承七个终态、完整符号定义和加载条件 | 未知U/V的读前别名与flags定义不得丢失 |
| validate_loader_consumers | 原字节、来源、独立数学和字节覆盖核验 | 数学环境不是实际游戏内存取样 |

原函数地址、反汇编、研究工具代码、关联条目与文件SHA见[离线API文档](reference/index.html#entry=loader-consumers-scope)。这些工具函数不属于恢复出的游戏源码；未有符号的原入口只用地址/形状标识。

## 终态

| case | 步骤 | 停止原因 | 下一RVA | 源RVA | key | saved / F相对S，字节 |
| --- | --- | --- | --- | --- | --- | --- |
{table}

## 验证与复现

原位核对{s['different_native_instruction_addresses']}个不同指令地址（含旧重叠及下一候选，不是函数数）。独立集中验证通过；完整计数、来源审计、拒绝样例与hash见[validation.json](../../artifacts/game-research/core-loader-consumers/validation.json)。

```powershell
python -X utf8 tools/game-research/loader_consumers_probe.py
python -X utf8 tools/game-research/validate_loader_consumers.py
python -X utf8 tools/game-research/build_loader_consumers_reference.py
```

完整映像/metadata还原、方法注册、攻击/闪避/振刀执行及准确窗口尚未取得。真实游戏验收继续暂缓；本阶段没有新增性能收益或输入到画面延迟实测。软件包及此前源包解码范围不变。
'''
    (DOC/'core-loader-consumers.md').write_text(report,encoding='utf-8')
    print(json.dumps({'entries':len(entries),'cases':len(cases),'conditional_steps':count},ensure_ascii=False))


if __name__=='__main__':main()
