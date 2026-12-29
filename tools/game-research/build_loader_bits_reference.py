"""Publish reviewed loader bit consumers, exact WORD width and saved reads."""
from pathlib import Path
import json
from build_dword_read_reference import read,sha,block,source,evidence,assembly

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-loader-bits'
DOC=ROOT/'docs/performance'


def main():
    s,v=read(OUT/'summary.json'),read(OUT/'validation.json')
    assert v['passed'] and v['validator_sha256']==sha(TOOLS/'validate_loader_bits.py')
    for item in s['helper_hashes']+s['dependencies']+v['independent_helpers']:
        assert sha(ROOT/item['path'])==item['sha256']
    for path,digest in v['outputs_sha256'].items():assert sha(ROOT/path)==digest
    cases=[read(ROOT/m['path']) for m in s['cases']]
    attach,nz,z=[next(c for c in cases if c['id']==tag) for tag in ('dll-1','dll-0-unonzero','dll-0-uzero')]
    assert [len(c['steps']) for c in (attach,nz,z)]==[11,9,27]
    count=s['total_conditional_step_instances']
    assert count==119
    graph=lambda row:read(ROOT/row['handler_file'])['graph']
    links=lambda *items:[{'label':a,'target':b} for a,b in items]
    original={**s['source'],'detail':'原GameAssembly.dll只读；以下为标准加载、flat64及正常完成条件下的静态投影。'}
    common={'module':'加载状态位与WORD消费者','sources':[
        {'title':'第三十二阶段报告','url':'../core-loader-bits.md'},
        {'title':'七条条件路径','url':'../../../artifacts/game-research/core-loader-bits/summary.json'},
        {'title':'独立字节、数学与来源核验','url':'../../../artifacts/game-research/core-loader-bits/validation.json'}]}
    stripped={k:x for k,x in v.items() if k not in ('outputs_sha256','independent_helpers','synthetic_negative_fixtures','frontiers')}
    entries=[
      {**common,'id':'loader-bits-scope','title':f'加载状态位消费者：7状态、{count}个条件步骤',
       'kind':'research_map','status':'observed','summary':'process attach 11步，其他三种通知U!=0各9步、U==0各27步。六种新固定形状保留WORD/byte/QWORD宽度、SS前缀和所有父状态约束；没有新增外部读取值。',
       'code':[block({k:x for k,x in s.items() if k not in ('cases','helper_hashes','dependencies')},'本批范围'),block(stripped,'集中验收与消费者来源'),source('loader_bits_model.py','项目聚合识别与全局块内跳转拒绝'),source('loader_bits_probe.py','项目阶段入口')],
       'evidence':[original,evidence(OUT/'validation.json','原位、活跃区、整数公式与逐字节影子核验')],
       'relations':links(('上一阶段终态','loader-consumers-next'),('基址往返','loader-bits-imagebase'),('旧状态位合成','loader-bits-flags'),('WORD及移位消费者','loader-bits-word'),('下一边界','loader-bits-next')),
       'unknowns':['条件步骤数不是游戏执行次数、游戏方法数或已恢复源码比例。','没有恢复完整映像、metadata、玩法方法或准确窗口。']},
      {**common,'id':'loader-bits-imagebase','title':'加载基址往返：NOR、加零、SS保存区读取，再写F+80',
       'kind':'algorithm_reconstruction','status':'inferred','summary':'两份runtimeImageBase经NOR得到按位取反值，加零后保留；由S−1624中的指针读取S−1616的8B副本，再NOR还原基址并传送至F+80。SS前缀及未定义BSWAP DX/BP的完整覆盖均保留原字节证明。',
       'code':[assembly(graph(attach['steps'][0]),'原R10 NOR64，含未定义BSWAP BP及其覆盖'),assembly(graph(attach['steps'][5]),'原SS前缀QWORD读取与BSWAP DX覆盖'),block(attach['steps'],'全部11步及每次读取/覆盖'),source('loader_bitlogic_model.py','项目NOR/NAND识别与整数解码'),source('loader_bits_access_model.py','项目两种SS读取合同及解码')],
       'evidence':[original,evidence(OUT/'validation.json','基址保留、已建模S地址、8B读取与无效scratch覆盖')],
       'relations':links(('前阶段基址来源','loader-follow-source'),('本批范围','loader-bits-scope'),('精确终态','loader-bits-next')),
       'unknowns':['runtimeImageBase=0x180000000+DIR64_load_delta，仍未取得真实运行基址。','SS语义依赖64位平坦地址和正常完成条件；不访问宿主或游戏进程内存。','F+80只是当前保存帧槽，不能命名为游戏对象字段。']},
      {**common,'id':'loader-bits-flags','title':'非零U路径：ADD32与NAND32的旧状态位按0x815合成',
       'kind':'algorithm_reconstruction','status':'inferred','summary':'NAND与保存区副本读取取得NAND32(V−1) flags的补掩码部分，再加旧ADD32(~V,1) flags的0x815部分。两项无共同置位，加法等价OR，结果写F+184；ZF来自V−1的32位结果。',
       'code':[assembly(graph(nz['steps'][0]),'原reverse NAND64'),assembly(graph(nz['steps'][3]),'原reverse SS前缀QWORD读取'),block(nz['steps'],'非零U完整9步及两个旧flags定义来源'),block(v.get('bit_consumer_audit',{}),'独立来源与状态位消费者检查')],
       'evidence':[original,evidence(OUT/'validation.json','旧flags来源、互补掩码、ADD结果与帧传送核验')],
       'relations':links(('旧ADD/NAND32来源','add32-width'),('上一阶段0x815部分','loader-consumers-flags'),('下一边界','loader-bits-next')),
       'unknowns':['U和V仍是带读前字节别名约束的条件值，不是实测内存。','仅恢复作为数据保存的状态位合成，没有证明将该QWORD装回CPU RFLAGS。','不能由V==1的状态位关系推断游戏玩法条件。']},
      {**common,'id':'loader-bits-word','title':'WORD常量6 → BYTE移位数 → 通知值零标志的选择掩码',
       'kind':'algorithm_reconstruction','status':'inferred','summary':'原418c按低16位key解码为6，只写2B。后续CL仅读其低1B，将(~合成flags &0x40)右移6位，得到反ZF；再减1形成全零或全一掩码。当前步骤仅形成两个字面量的选择片段，尚未完成源流切换。',
       'code':[assembly(graph(z['steps'][0]),'原WORD载入、低16位key、2B写入和DWORD分发'),assembly(graph(z['steps'][5]),'原BYTE计数、SHR64、6B游标调整和flags保存'),block(z['steps'],'零U完整27步：移位、掩码和后继字面量'),source('loader_word_model.py','项目WORD/SHR固定公式和存活区间审查')],
       'evidence':[original,evidence(OUT/'validation.json','全部WORD输入、key高位保持、2B邻字节与1B计数来源核验')],
       'relations':links(('被消费的合成flags','loader-consumers-flags'),('通知X条件来源','entry-role-arguments'),('后续边界','loader-bits-next')),
       'unknowns':['6是移位位数；保存区调整6的单位是字节；两者都不是毫秒或帧数。','通知0得到反ZF=0、mask=UINT64_MAX；通知2/3得到反ZF=1、mask=0，均限定于U==0路径与标准DLL加载条件。','0x198e32d54/0x198e7c184先记为原解码整数；未证明本批后继实际采用它们作新源地址。']},
      {**common,'id':'loader-bits-next','title':'三种后继边界：新NAND、WORD与SIB间接读取',
       'kind':'research_map','status':'unknown','summary':'三个模式保留准确source/key/saved/F。未通过现有固定形状审查的候选只展示原图；不能把图已反汇编计作效果已恢复或原生代码已运行。',
       'code':[block([{k:c[k] for k in ('id','constraints','frontier')} for c in cases],'七个条件终态'),*[assembly(graph(c['frontier']),'下一原图 '+c['id']) for c in (attach,nz,z)],source('validate_loader_bits.py','独立验收工具源码')],
       'evidence':[original,evidence(OUT/'summary.json','终态及实际停止原因')],
       'relations':links(('本批范围','loader-bits-scope'),('玩法窗口证据缺口','combat-window-evidence-gap')),
       'unknowns':['attach的新NAND、reverse的WORD及RDI的SIB形式读取/PUSH-RET尾部尚未提交命名效果。','完整映像/metadata、方法注册、攻击/闪避/振刀执行、精确窗口及服务器链仍缺。','没有新增真实游戏性能或输入延迟验收结果。']}
    ]
    (DOC/'reference/entries-core-loader-bits.json').write_text(json.dumps(entries,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    table='\n'.join(f"| {c['id']} | {len(c['steps'])} | {c['frontier']['state']['handler_rva']} | {c['frontier']['state']['source_cursor_rva']} | {c['frontier']['state']['rolling_key_hex']} | {c['frontier']['state']['saved_cursor_offset_from_S']} / {c['frontier']['state']['frame_offset_from_S']} |" for c in cases)
    report=f'''# 加载状态位、WORD移位数与保存区读取

第三十二阶段，2026-10-23。沿上一阶段七个冻结终态推进{count}个条件步骤：attach 11步、非零U各9步、零U各27步。原文件SHA256 `{s['source']['sha256']}`。使用原文件静态字节、审查过的固定整数公式和保存区字节字典；这些是有明确加载条件的静态投影，不是实际游戏执行记录。

## 已恢复的数据关系

进程加载路径先把两份运行基址B取NOR得到~B，再与零相加。原0x198a083d以SS前缀QWORD指令，经S−1624保存的S−1616指针复制~B；下一NOR恢复B，step8写F+80。`B=0x180000000+DIR64_load_delta`，delta仍未知。ADD的新flags与后继NOR的flags保存在不同位置。step10压入0x815，下一操作尚未投影。

原NOR图包含16位BSWAP BP，SS读取图包含BSWAP DX：其目的值未定义，均保留原字节，不填任意值。前者紧邻MOVSXD RBP,EBX完整覆盖，后者在读取值已写出后被MOV EDX,[R10]完整覆盖；活跃值不依赖这些未定义结果。

非零U路径用NAND、SS读取副本与NOR取得`NAND32(V−1) flags & ~0x815`。step6将它与上一阶段的`ADD32(~V,1) flags & 0x815`相加；掩码互补，结果等价OR。step8写F+184（S−264）。组合中的CF/PF/AF/OF来自旧ADD，ZF/SF来自V−1的32位NAND结果；它们与本批64位逻辑运算新产生的flags不可混用。尚未证明POPFQ或玩法消费者。

## 6的单位、WORD写入与实际消费者

零U路径root0x198d2be1从RVA0x18e7c2a9读取原WORD `418c`，以原key低16位解码为6；更新key低16位并仅写S+78..79。独立简式为`ROR16(operand XOR low16(key) XOR 0x7122,1)+0x3e19`，按16位截断。接下来的DWORD分发另更新key低32位；两种宽度不能合并。

step1载入上一阶段写F+88的合成flags，step2常量为64位~0x40，step3 NOR得到`~flags &0x40`。原0x1979be9a的CL仅从S+78读取1B，SHR64有效计数为`6&63`，saved从S+70减6B到S+64，结果写S+72..79、flags写S+64..71。AF及多位移位的OF保留未定义。

该结果P等价反ZF，ZF来自Phase30的NOR32通知值X。因此在当前标准DLL通知和U==0条件下：通知0的P=0，通知2/3的P=1。常量6是位数，saved变化6是字节数，没有时间单位。

step8计算64位M=P−1，step10写F+0，覆盖前一步临时保存的ADD flags。M在通知0为全一、通知2/3为全零。后继step20得到`~M & 0x198e32d54`，step24得到`~(M & 0x198e7c184)`。这是两个选择片段，当前链尚未完成组合、源流重设或对选中地址的读取，因此两整数仍按解码字面量记录，不提前称为已采用的新源。本段12个JA均判断保存区与frame的几何边界，在三个通知case中皆为true；未发现消费P的原生条件跳转。通知2与3只是在这条bit数据通路中结果相同，不能据此合并整个状态。

## 开发接口与原代码

| 本项目接口 | 作用 | 关键约束 |
| --- | --- | --- |
| recognize_bitlogic / bitlogic_specs | 新R10 NOR64、reverse NAND64形状与解码 | 值与flags活跃区、精确分发尾部 |
| recognize_access / access_specs | 两种带SS前缀的QWORD间接读取 | 只允许已建模S地址及完整8B，未知则停止 |
| rdi_word_dispatch / recognize_word_boundary | WORD常量与SHR消费者 | 2B写、1B count、低16/32位key分别保留 |
| recognize_following / recipe_specs | 新旧固定形状聚合 | 块内J/loop/return全局拒绝，不能被新规则绕过 |
| loader_bits_probe / validate_loader_bits | 继承七状态并集中核验 | 父输入、依赖、原图和输出指纹闭合 |

原反汇编入口RVA、文件偏移、原字节、完整反汇编、研究工具源码及关联见[API参考](reference/index.html#entry=loader-bits-scope)。上述工具函数是本项目研究接口，未冒充游戏源码函数名。父引擎和之前证据不改写。

## 冻结终态

所有case停止原因均为`no_reviewed_stage_recipe`。

| case | 步骤 | 下一RVA | 源RVA | key | saved / F相对S，字节 |
| --- | --- | --- | --- | --- | --- |
{table}

下一attach为RSI/RBX新NAND候选，reverse为SI/DI低16位key的WORD常量候选，RDI为带SIB无索引编码的QWORD读取候选。最后一图采用PUSH R9/RET，而旧读取识别只支持JMP R9，差异必须明确审查。原图已保存，尚不算效果恢复；下一阶段需分别核对值活跃区、精确宽度、分发和地址编码。

## 集中验证

独立验证通过，validator SHA256 `{v['validator_sha256']}`。共{v['different_native_instruction_addresses']}个原指令地址（包含既有重叠及下一候选），{v['formula_boundary_cases']}个公式检查，{len(v['synthetic_negative_fixtures'])}个拒绝样例；WORD输入覆盖全部65536值。原字节与PE位置、寄存器活跃区、独立整数公式、逐字节读写和消费者来源分别核验。完整计数见[validation.json](../../artifacts/game-research/core-loader-bits/validation.json)，页面验收与实现记录见[进度](core-loader-bits-progress.md)。数学样例不代表实机取样。

完整加载/映像和metadata还原、方法注册、攻击/闪避/振刀执行及准确窗口仍未恢复；本批没有新外部读取值或游戏性能收益证明。
'''
    (DOC/'core-loader-bits.md').write_text(report,encoding='utf-8')
    print(json.dumps({'entries':len(entries),'cases':len(cases),'steps':count,'report':'docs/performance/core-loader-bits.md'},ensure_ascii=False))


if __name__=='__main__':main()
