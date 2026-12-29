"""Publish the reviewed mixed-width and frame-repair module."""
from pathlib import Path
import hashlib
import json

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-mixed'
DOC=ROOT/'docs/performance'


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def block(v,label):return {'language':'json','label':label,'sourceKind':'raw_excerpt','content':json.dumps(v,ensure_ascii=False,indent=2)}
def source(n,label):return {'language':'python','label':label,'sourceKind':'project_source','content':(TOOLS/n).read_text(encoding='utf-8')}
def evidence(p,detail):return {'path':str(p.relative_to(ROOT)).replace('\\','/'),'sha256':sha(p),'detail':detail}
def assembly(g,label):return {'language':'asm','label':label,'sourceKind':'disassembly','content':'\n'.join(f"RVA {r['rva']} | file {r['file_offset']} | {r['bytes']:<24} {r['mnemonic']} {r['operands']}" for b in g['blocks'] for r in b['instructions'])}


def main():
    s,v=read(OUT/'summary.json'),read(OUT/'validation.json')
    assert v['passed'] and v['validator_sha256']==sha(TOOLS/'validate_mixed_width.py')
    for item in s['helper_hashes']+s['dependencies']+v['independent_helpers']:assert sha(ROOT/item['path'])==item['sha256']
    for path,expected in v['outputs_sha256'].items():assert sha(ROOT/path)==expected
    cases=[read(ROOT/m['path']) for m in s['cases']]
    reverse,forward=[next(c for c in cases if c['boolean_value']==b and c['S_mod16']==0) for b in (0,1)]
    common={'module':'混合宽度与源选择','sources':[{'title':'第二十四阶段技术报告','url':'../core-mixed.md'},
        {'title':'32情况完整投影与指纹','url':'../../../artifacts/game-research/core-mixed/summary.json'},
        {'title':'独立核验与拒绝样例','url':'../../../artifacts/game-research/core-mixed/validation.json'}]}
    original={**s['source'],'detail':'原DLL原位字节只读；不代表完整玩法方法或运行数据。'}
    links=lambda *items:[{'label':a,'target':b} for a,b in items]
    graph=lambda row:read(ROOT/row['handler_file'])['graph']
    entries=[{**common,'id':'mixed-scope','title':'混合宽度续流：RDI 91步、正向59步；32种条件','kind':'research_map','status':'observed',
        'summary':'保留两类X和16种对齐，共2400条件步骤。核对5175个不同原指令地址（含旧重叠和下一候选）、38400步数学检查与84480存储检查。没有新读取U，没有恢复玩法方法或准确窗口。',
        'code':[block({k:val for k,val in s.items() if k not in ('cases','helper_hashes','dependencies')},'范围与条件'),
                block({k:val for k,val in v.items() if k not in ('outputs_sha256','independent_helpers','frame_geometry_instances','conditional_boundary_sources')},'集中独立核验'),
                source('mixed_width_model.py','本项目具名识别规则与整数公式；命名不属于游戏原源码')],
        'evidence':[original,evidence(OUT/'summary.json','32情况2400步骤及精确停止状态'),evidence(OUT/'validation.json','原位字节、边、寄存器、flags、字节影子和74个拒绝样例')],
        'relations':links(('上一阶段下一形状','follow-next-shapes'),('WORD与位移','mixed-word-shift'),('未知条件选择','mixed-source-select'),('帧修复','mixed-frame-repair'),('后继与缺口','mixed-next-contract')),
        'unknowns':['条件投影不证明真实路径可达或外部读取成功，U真实值仍未知。','5175地址不是5175个恢复函数，也不能与既有阶段地址数量直接累加。','完整Reader/方法注册、出刀/闪避/振刀执行函数和准确窗口仍缺。']},
        {**common,'id':'mixed-word-shift','title':'WORD=6 → byte count=6 → 提取ZF：2/8字节覆盖必须保留','kind':'algorithm_reconstruction','status':'inferred',
        'summary':'原WORD读写均为2B，XOR DI,CX只改key低16位。S+78写入6，保留S+72..77；随后只读count低1B，保存游标减6，8B结果覆盖S+72..79。这里的6是移位数量，不是6帧。',
        'code':[assembly(graph(forward['steps'][0]),'原WORD读取、低16位key更新和WORD存储'),
                assembly(graph(forward['steps'][8]),'原CL字节加载、SUB游标6与SHR64'),
                block([forward['steps'][j] for j in (0,3,5,6,8)],'实际值、部分覆盖前值、读写宽度与ZF来源')],
        'evidence':[original,evidence(ROOT/forward['steps'][0]['handler_file'],'MOVZX/WORD/XOR DI宽度'),evidence(ROOT/forward['steps'][8]['handler_file'],'CL一字节与保存区6B调整'),evidence(OUT/'validation.json','全部65536 WORD输入、256次部分覆盖与256次U==0提取核验')],
        'relations':links(('原U及两次NOR','follow-opaque-roundtrip'),('后续源选择','mixed-source-select'),('完整规则','mixed-scope')),
        'unknowns':['U保留未知变量，不把U、完整RFLAGS或未定义AF/OF补零。','SHR count=6，AF/OF未定义；实际SF/CF等按可证明位约束单独记录。','这些是底层数据效应，未证明对应游戏判定或帧时间。']},
        {**common,'id':'mixed-source-select','title':'未知值决定两个编码源：P=(U==0)，M=P−1','kind':'algorithm_reconstruction','status':'inferred',
        'summary':'从原逻辑flags提取P，构造M=P−1，以(~M&A)+(M&B)+delta形成源指针。U==0时A=0x198e6187a，否则B=0x198e61794；U仍未读取，两个后继都应保留。',
        'code':[{'language':'text','label':'已证代数；所有减法/NOT/mask均为64位','sourceKind':'project_source','content':'P = uint64(U == 0)\nM = (P - 1) mod 2^64\nsource_va = ((~M & 0x198e6187a) + (M & 0x198e61794) + DIR64_load_delta) mod 2^64\nU == 0  => source RVA 0x18e6187a\nU != 0  => source RVA 0x18e61794'},
                block([forward['steps'][j] for j in (8,10,11,14,17,19,36,58)],'谓词、mask、常量、相加与最终源指针保存'),
                block(v['conditional_boundary_sources'],'合成条件交叉检查；不表示取得真实U')],
        'evidence':[original,evidence(OUT/'validation.json','32终态结构等式、两值mask代数和512次数学源选择检查'),evidence(ROOT/s['cases'][16]['path'],'a0正向完整U/flags符号来源及终态')],
        'relations':links(('未知变量来源','follow-external-snapshot'),('ZF真实提取','mixed-word-shift'),('切换边界','mixed-next-contract')),
        'unknowns':['这里证明条件依赖，没有选择U真实值或把两条源视为同一条。','两个源的后续解码/新寄存器契约尚未投影。','与最初X的关系仍未知；U不能替换成X。']},
        {**common,'id':'mixed-frame-repair','title':'RDI游标S−0x640与29指令帧修复：复制256B','kind':'algorithm_reconstruction','status':'inferred',
        'summary':'NAND/ADD/NOR把S+8变为S−0x640，复位R8后JA不成立。原false分支把F移低1520或1536B并复制256B；后面两次帧压栈另下移64/80B。保留全部16对齐及旧物理字节。',
        'code':[assembly(graph(reverse['steps'][8]),'原复位与完整false/true分支；固定29指令false profile'),
                block([reverse['steps'][j] for j in (0,2,5,6,8,77,85)],'a0复位、算术flags保存、源指针暂存及三次复制'),
                block(v['frame_geometry_instances'],'48次条件帧搬移；不选择某一S mod16'),
                source('named_recipe_engine.py','项目固定数据效应投影；不解释任意原生指令')],
        'evidence':[original,evidence(OUT/'validation.json','768次复制检查；未知源字节清除目的区，保留残留及重叠'),evidence(TOOLS/'mixed_width_model.py','literal29 SHA及完整恢复角色审查')],
        'relations':links(('进入本模块','follow-rdi-rules'),('核验与范围','mixed-scope'),('下一源切换','mixed-next-contract')),
        'unknowns':['只在普通flat64、无地址回绕、原字节不变、正常完成条件下成立。','PUSHFQ的算术位来自原SUB，不把完整flags当常数。','256是复制字节数，不是战斗判定窗口或输入缓存帧数。']},
        {**common,'id':'mixed-next-contract','title':'下一边界：RDI→新源布局；正向按U分成两源','kind':'research_gap','status':'unknown',
        'summary':'RDI停在RVA0x198a493b，保存区顶指针首选VA0x192b752d6+delta；正向停在RVA0x198bcde3，顶指针由U==0选择两个源。只保留原图与精确状态，下一契约尚未通过投影核验。',
        'code':[block([{'boolean_value':c['boolean_value'],'S_mod16':c['S_mod16'],'state':c['frontier']['state']} for c in cases],'32精确停止状态及各自F/S'),
                assembly(graph(reverse['frontier']),'下一RDI候选：source R10 / saved R9 / key R11 / target RDI，未验收新契约'),
                assembly(graph(forward['frontier']),'下一正向候选：重设R8源、RDI key和RBP分发，未验收新契约'),
                source('validate_mixed_width.py','独立公式、字节与结构检查完整实现')],
        'evidence':[original,evidence(ROOT/reverse['frontier']['handler_file'],'下一原图和审查失败原因'),evidence(ROOT/forward['frontier']['handler_file'],'选择后的源切换原图，尚未继续读编码源')],
        'relations':links(('条件源选择','mixed-source-select'),('当前完整范围','mixed-scope'),('总体全链路缺口','chain-coverage')),
        'unknowns':['原图中的寄存器候选不能视为已验收的新布局或原游戏函数签名。','后续需单独审查地址/重定位/活跃位，再同时保留U两种条件。','完整VM、Reader、方法注册、服务器实现和玩法准确窗口没有恢复。']}]
    (DOC/'reference/entries-core-mixed.json').write_text(json.dumps(entries,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    rows='\n'.join(f"| {c['boolean_value']} | {c['S_mod16']} | {len(c['steps'])} | {c['frontier']['state']['saved_cursor_offset_from_S']} | {c['frontier']['state']['frame_offset_from_S']} |" for c in cases)
    report=f'''# 混合宽度、条件源选择与RDI帧修复

第二十四阶段，2026-10-23。继承上一阶段已冻结证据；原GameAssembly.dll SHA256 `{s['source']['sha256']}`。安装目录只读，没有加载DLL、启动游戏或取得进程内存。

## 结果与边界

两类X×16种S mod16全部保留：RDI倒向源各91步，正向源各59步，共2400条件步骤实例。97个到达的布局/入口组合，5175个不同原指令地址（含旧重叠与下一候选），不能当作5175个恢复的游戏函数。

本阶段没有新增外部读取。上一阶段单次条件快照U仍未知，但其NOR结果flags的ZF被后继实际提取，最终参与两个编码源的选择。完整Reader/方法注册、出刀/闪避/振刀执行函数和准确判定窗口仍缺。真实游戏继续暂缓；TN4.2软件ZIP保持原快照。

## 开发API与原始代码

以下函数名为本项目研究工具命名，不是游戏恢复出的C#方法。真实原始代码以各case的handler_file指向反汇编，保留RVA、file offset、bytes、相对边、活跃寄存器区间和flags约束。[离线参考](reference/index.html#entry=mixed-scope)提供完整实现、反汇编与关联。

| 项目函数 / recipe | 参数与结果 | 原位行为与限制 |
| --- | --- | --- |
| recognize_mixed(graph, mode) | 原图、rdi_reverse/forward → supported proof或拒绝 | 新规则加冻结旧规则，歧义拒绝；不解释任意原生指令 |
| nand_dispatch / rdi_nand64_flags_v1 | key64, word32, targetRVA → offset32/sign32、key64、后继RVA | 两NOT/OR，结果NAND64；RDI倒源/R11 key/R8保存/R9分发 |
| word_dispatch / forward_constant_word_v1 | key64, operand16, word32, targetRVA → value16、key、后继 | XOR DI,CX只改低16位；保存游标减2，写WORD |
| saved_dispatch / rdi_saved_qword_load_v1 | key64, word32, targetRVA → key、后继 | RBP保存地址的qword加载；原488b5c2500的SIB index=4且REX.X=0，RBP+0，无实际index |
| shift_dispatch / forward_shr64_bytecount_v1 | key64, word32, targetRVA → key、后继 | 值读8B，CL只读1B；保存游标减6；SHR count&63，原count=6 |
| rdi_nor_dispatch / rdi_nor64_flags_v1 | key64, word32, targetRVA → key、后继 | 两NOT/AND，NOR64；不能误套NAND |
| forward_nand_dispatch / forward_nand64_flags_v1 | key64, word32, targetRVA → key、后继 | 正向两NOT/OR；分别保留JMP与PUSH/RET残留 |
| reset_dispatch / rdi_saved_cursor_reset_v1 | key64, word32, targetRVA → key、后继 | R8=[R8]，需证明S相对地址；JA false才允许固定29指令修复 |
| recognize_forward_saved_ret / forward_saved_qword_ret_v1 | 原图 → 证明或拒绝 | 显式S相对qword加载；复用先前DWORD公式，另核对PUSH RBP/RET |
| review_reset_repair(graph, selected) | 选定JA的false后继 → literal29 profile | SHA `{v['frame_geometry_instances'] and '1907b29a27f7bfb9ed908efd0c5bd8a7c395f557a2fbaac7c699e0a599dc6937'}`；异形分支拒绝 |
| run_stage(...) | 先前已验收case、具名规则 → 新case/steps/frontier | 单一S相对稀疏字节字典；同址重叠保留；无host内存访问 |
| zero_flag_predicate(value, definitions) | ZF提取及原flags定义 → 关联注记或None | 保留原term；只在logical result的ZF明确时关联零测试 |

实现：[mixed_width_model.py](../../tools/game-research/mixed_width_model.py)、[named_recipe_engine.py](../../tools/game-research/named_recipe_engine.py)、[独立核验](../../tools/game-research/validate_mixed_width.py)。RIZ是反汇编显示名，no-index解释依据[Intel SDM Vol2A的SIB表](https://cdrdv2-public.intel.com/812383/253666-sdm-vol-2a.pdf#page=49)，并由原编码字段单独验证。

## WORD、字节计数和ZF的实际消费者

正向step0写WORD值6到S+78..79，旧S+72..77保留。key低16位先XOR，再按原DWORD规则更新低32位；更高位保持。

原NOR flags来自上一阶段U→~U→U的第二次NOR，其ZF恰为U==0。当前复制、NOR与mask链得到flags & 0x40。step8从S+78只读一字节count=6，SHR得到P=uint64(U==0)，保存游标S+70减6变为S+64，结果8B写S+72..79，覆盖前面的WORD；flags写S+64..71。这里的6不是帧数。

SHR count>1时OF未定义，AF未定义；逻辑操作AF未定义，CF/OF=0。完整RFLAGS保留未知位，不能与已知ZF或P直接等同。

## 条件源选择的结构等式

所有操作为64位；delta为DIR64装载差值，未赋真实数值：

```text
P = uint64(U == 0)
M = (P - 1) mod 2^64
source_va = ((~M & 0x198e6187a) + (M & 0x198e61794) + delta) mod 2^64
```

P=1时M=0，选择首选VA0x198e6187a（RVA0x18e6187a）；P=0时M=UINT64_MAX，选择首选VA0x198e61794（RVA0x18e61794）。32份终态结构逐一核对，正向的两种mask值均独立验证，另512次数学源选择交叉检查通过。样例不是实际读取U；不能选定其中一个作为真实路径。

## 29条指令的帧修复

RDI链最初两值均S+8，NAND得~(S+8)，再加0x648，NOR同值后得到(S+8)−0x648 = S−0x640。原R8=[R8]把保存游标复位为S−1600；JA false进入固定29条原指令。

```text
old_F = RSP
new_F = align_down(saved_cursor - 128, 16) - 256
RSP = new_F
push current_encoded_source_pointer
pushfq  # 算术flags来自原SUB aligned_destination, 256，RVA0x197aa45e
CLD
copy 256 bytes forward from old_F to new_F
popfq
pop encoded_source_pointer
jmp R9
```

上面为数据效应摘要，全部原29指令在case.steps[8].handler_file原图。第一搬移16情况中2种下移1536B、14种下移1520B；之后两次帧push又分别下移64/80B。48次条件搬移保留原始几何、临时source/flags保存、旧F−8 key残留以及未知源孔洞。复制必须把目的区未知对应字节清除，且旧物理帧仍在同一S字节字典；768次独立影子复制通过。256为复制字节数。

## 精确后继与尚未完成部分

RDI停在RVA0x198a493b，保存区顶指针等价首选VA0x192b752d6+delta；原图候选将切换到R10源、R9保存、R11 key、RDI分发。正向停在RVA0x198bcde3，R8新源来自上面的U条件。两个新契约尚未验收，不继续假定旧寄存器角色；这是自然新形状边界，非256步预算耗尽。

| B=X!=1 | S mod16 | 已提交步数 | 保存游标相对S / B | F相对S / B |
| --- | --- | --- | --- | --- |
{rows}

## 集中核验与复现

原字节/Capstone文本、666相对边、877活跃区间、69段flags、34处既定sign-extension元数据修正、26个literal29 profile和3个no-index SIB检查通过。32×16数学环境检查38400步骤、40704值读、84480存储、20736 JA、768次复制、256次WORD部分覆盖/零谓词/游标复位；97036公式边界（含全部65536 WORD输入）与74个拒绝fixture通过。

```powershell
python -X utf8 tools/game-research/mixed_width_probe.py
python -X utf8 tools/game-research/validate_mixed_width.py
python -X utf8 tools/game-research/build_mixed_reference.py
```

默认每case256步，允许1..2048。[summary](../../artifacts/game-research/core-mixed/summary.json)列全部case；[validation](../../artifacts/game-research/core-mixed/validation.json)保存工具/输出SHA。依赖前阶段冻结证据和本地Python/Capstone。结论以正常完成、flat64无回绕、无异步改写、映像/栈域分开为条件；没有通用指令仿真、实机游戏验收或输入延迟/帧数提升测量。
'''
    (DOC/'core-mixed.md').write_text(report,encoding='utf-8')
    print(json.dumps({'entries':len(entries),'cases':32,'conditional_steps':s['total_conditional_step_instances'],'report':str(DOC/'core-mixed.md')},ensure_ascii=False))


if __name__=='__main__':main()
