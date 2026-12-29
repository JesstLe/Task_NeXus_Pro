"""Publish loader-contract evidence separately from gameplay-method recovery."""
from pathlib import Path
import json
from build_dword_read_reference import read, sha, block, source, evidence

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
OUT = ROOT / 'artifacts/game-research/core-entry-role'
DOC = ROOT / 'docs/performance'
DLLMAIN = 'https://learn.microsoft.com/en-us/windows/win32/dlls/dllmain'
ABI = 'https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention?view=msvc-170'
PE = 'https://learn.microsoft.com/en-us/windows/win32/debug/pe-format'


def assembly(group, label):
    return {'language': 'asm', 'label': label, 'sourceKind': 'disassembly',
            'content': '\n'.join(f"RVA {r['rva']} | file {r['file_offset']} | {r['bytes']:<24} {r['mnemonic']} {r['operands']}" for r in group['instructions'])}


def main():
    s, v = read(OUT/'summary.json'), read(OUT/'validation.json')
    assert v['passed'] and v['validator_sha256'] == sha(TOOLS/'validate_entry_role.py')
    for item in s['helper_hashes']+s['dependencies']+v['independent_helpers']:
        assert sha(ROOT/item['path']) == item['sha256']
    for path, digest in v['outputs_sha256'].items(): assert sha(ROOT/path) == digest
    p, inv = read(OUT/'entry-prefix.json'), read(OUT/'exports-tls.json')
    contexts = [read(ROOT/x['path']) for x in s['contexts']]
    context_rows = [{k:c[k] for k in ('id','reason','reason_name','parent_id','condition','state','bindings','continuation_projected')} for c in contexts]
    selected = [x for x in inv['exports'] if x['name'] in ('il2cpp_init','il2cpp_thread_attach','il2cpp_thread_detach')]
    links = lambda *pairs: [{'label':a,'target':b} for a,b in pairs]
    common = {'module':'DLL入口身份与加载上下文','sources':[
        {'title':'第二十九阶段技术报告','url':'../core-entry-role.md'},
        {'title':'原位与条件等价核验','url':'../../../artifacts/game-research/core-entry-role/validation.json'},
        {'title':'Microsoft DLL入口契约','url':DLLMAIN},{'title':'Microsoft x64调用约定','url':ABI},{'title':'Microsoft PE格式','url':PE}]}
    original = {**s['source'],'detail':'固定原DLL只读字节。标准加载调用条件另列，未观测实际加载器或游戏进程。'}
    entries = [
        {**common,'id':'entry-role-scope','title':'入口身份审计：DLL加载上下文，尚非玩法函数','kind':'research_map','status':'observed',
         'summary':'原PE为AMD64 DLL，AddressOfEntryPoint=0x12409e61。新审计区分原位事实与标准加载条件；新增7个准备状态，0步后继投影。旧48条通用状态冻结保留。',
         'code':[block({k:s[k] for k in ('source','prepared_contexts','new_trace_steps','tools','scope')},'本批范围'),block({k:x for k,x in v.items() if k not in ('outputs_sha256','independent_helpers')},'集中核验口径')],
         'evidence':[original,evidence(OUT/'entry-prefix.json','61原指令与三个参数保存区间'),evidence(OUT/'validation.json','112环境、71680字节、1808定义及8128表达式等价')],
         'relations':links(('原X的条件身份','entry-role-arguments'),('S对齐证明','entry-role-stack'),('导出/TLS入口','entry-role-entrypoints'),('七个准备状态','entry-role-contexts'),('旧通用终态','add32-next'),('REA实际能力','rea-tool-scope')),
         'unknowns':['没有实际启动器/手工映射器调用路径证据，不能无条件固定所有调用的参数或对齐。','此加载链仍可能通向映像/metadata还原，但不是已恢复的攻击、闪避或振刀函数。']},
        {**common,'id':'entry-role-arguments','title':'条件绑定：X=fdwReason，RCX=模块基址，R8=lpvReserved','kind':'algorithm_reconstruction','status':'inferred',
         'summary':'标准Windows DLL加载与x64 ABI下，前三参数由RCX/RDX/R8传递。原保存前分别无覆盖；只绑定RDX低32位，保留高32位未知。X==1对应PROCESS_ATTACH，其他三个通知对应X!=1。',
         'signature':'conditional loader contract: BOOL entry(HINSTANCE hinstDLL, DWORD fdwReason, LPVOID lpvReserved)',
         'code':[assembly(p['prefixes'][0],'原PE入口：push seed和call，未覆盖三个参数'),assembly(p['prefixes'][1],'原被调前缀完整61项中的59项，含参数保存'),block(p['argument_preservation'],'参数保存之前的无覆盖证据'),source('entry_role_model.py','项目条件绑定/递归细化/准备上下文，非游戏源码')],
         'evidence':[original,evidence(OUT/'entry-prefix.json','RDX/RCX/R8三个保存点；35条保存前指令检查')],
         'relations':links(('S的坐标与对齐','entry-role-stack'),('附加假设/读取别名','entry-role-contexts'),('原X到源流的消费者','geometry-scope')),
         'unknowns':['实际原入口符号名未知，不擅自命名DllMain或_DllMainCRTStartup。','R8值未观测；既不强制NULL，也不解释为动作对象。','完整RDX并非DWORD通知数值；未规定的高32位保持未知。']},
        {**common,'id':'entry-role-stack','title':'17次保存：S=入口RSP−152；标准调用下S mod16=0','kind':'algorithm_reconstruction','status':'inferred',
         'summary':'入口push与call各8B；callee在MOV R9,RSP前17次8B push，共136B，没有其他RSP写。故S=入口RSP−0x98；标准调用入口RSP mod16=8时，S余数为0。',
         'code':[block(p['pushes'],'全部17个原push及S相对槽位'),{'language':'text','label':'字节坐标与条件推导，非帧数/窗口','sourceKind':'project_source','content':'S = entry_RSP - 8(seed push) - 8(call return) - 17*8\n  = entry_RSP - 152\nstandard x64 entry_RSP mod16 = 8\nS mod16 = (8 - 152) mod16 = 0\nS+40: saved entry R8; S+64: saved entry RCX; S+104: saved entry RDX\nS+136: inner CALL return; S+144: entry seed; S+152: caller return'}],
         'evidence':[original,evidence(OUT/'entry-prefix.json','完整push列表、无其他RSP写和MOV R9,RSP原字节')],
         'relations':links(('调用假设','entry-role-arguments'),('旧16余数的通用研究','geometry-scope'),('仅选a00作为条件父状态','entry-role-contexts')),
         'unknowns':['旧16余数是通用数学上界，仍保留；不能称标准加载器实际执行了全部16种。','不观测实际栈地址，也不从152字节推出任何游戏时间。']},
        {**common,'id':'entry-role-entrypoints','title':'主DLL导出：503槽、502非零目标；原TLS回调指针为0','kind':'research_map','status':'observed',
         'summary':'本批只复读主GameAssembly：502非零导出均无raw方法体；1个零EAT槽不当函数。六份核心PE的1777条是此前合计。原TLS目录可读而AddressOfCallbacks为0，不代表运行中一定无回调。',
         'code':[block(selected,'本文件实际存在的三个具名IL2CPP入口及无raw映射'),block({k:inv[k] for k in ('directory_slots','directory_names','nonzero_exports','file_backed_targets','forwarded_exports','target_sections','zero_eat_slots','tls')},'独立原位表与零槽的原名称字节指纹')],
         'evidence':[original,evidence(OUT/'exports-tls.json','502实际非零目标完整表、1零槽和原TLS头')],
         'relations':links(('此前六PE整体范围','core-static-scope'),('REA解析限制','rea-metadata-api'),('方法恢复后续方向','entry-role-contexts')),
         'unknowns':['零槽名称字段为3100字节非ASCII原文，只存长度/指纹，不将其当可调用方法名。','部分常见IL2CPP API名没有出现在当前文件具名导出中，不据此断言对应功能不存在。','虚拟节缺raw字节与非标准metadata仍需恢复路径，不能靠导出标签生成游戏方法体。']},
        {**common,'id':'entry-role-contexts','title':'7个标准加载条件状态：准备完成，后继尚未投影','kind':'tool','status':'inferred',
         'summary':'reason=1使用b0-a00；reason=0/2/3分别使用b1-a00-uz0和uz1。递归细化所有memory/definition term，包括V读取前的known_stack_before_read；U/V、flags和父终态位置保留。',
         'signature':'prepare_context(parent, reason, parent_file, parent_sha) -> conditional prepared state',
         'code':[block(context_rows,'7个父状态、绑定与准确后继'),source('entry_role_probe.py','只读原位探针与状态准备，非原生执行器'),source('validate_entry_role.py','独立PE/保存区间/条件等价检查')],
         'evidence':[original,evidence(OUT/'summary.json','7状态和全部工具/输出指纹'),evidence(OUT/'validation.json','61原指令、112环境、8拒绝fixture；新增后继步数0')],
         'relations':links(('原位身份与假设','entry-role-scope'),('父ADD32终态','add32-next'),('条件V读取与别名','dword-read-opaque'),('仍待恢复的战斗窗口','combat-window-evidence-gap')),
         'unknowns':['每个context明确continuation_projected=false。三个下一handler仍未按本批条件继续。','先沿加载/映像或metadata还原找方法注册/Reader，再连接已定位配置消费者；没有定位前不命名出刀/闪避/振刀函数。','Ghidra导入和REA原生反编译尚未运行。']}
    ]
    ids = {x['id'] for path in (DOC/'reference').glob('entries-*.json') for x in read(path)} | {x['id'] for x in entries}
    for entry in entries:
        for relation in entry.get('relations',[]): assert relation['target'] in ids,relation['target']
    (DOC/'reference/entries-core-entry-role.json').write_text(json.dumps(entries,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    table = '\n'.join(f"| {c['id']} | {c['reason_name']} | {c['parent_id']} | {c['condition']['U_condition'] or '不适用'} | {c['state']['handler_rva']} |" for c in contexts)
    report = f'''# DLL入口身份与七个条件加载上下文

第二十九阶段，2026-10-23。原文件 `GameAssembly.dll` SHA256 `{s['source']['sha256']}`，安装目录只读。本批新增 **7 个准备状态、0 步后继投影**；原 48 条通用状态与其证据冻结保留。

## 结论与研究方向

当前这条原生链起于 AMD64 DLL 的 PE 入口。标准 Windows 加载与 x64 ABI 条件成立时，之前称为 X 的 RDX 低 32 位是 DLL 通知原因；`X==1` 对应进程加载通知，其他三种通知对应 `X!=1`。这给出了明确的加载上下文，**没有把入口变成已恢复的出刀、闪避或振刀函数**。

这是原位事实加官方契约所得的条件推导。未运行游戏、加载 DLL 或观察实际启动器；手工映射、自定义调用与异步修改不在该条件模型内。不能据此对所有调用强行设参或删除旧通用证据。

## 原位与调用契约

原 COFF machine=0x8664，Characteristics=0x2022，包含 DLL 标志；ImageBase=0x180000000，入口 RVA=0x12409e61。[PE 格式](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format)定义这些头字段。原入口只有 push 立即种子和 call 0x197c5493；参数保存前没有写 RCX/RDX/R8。

[DLL 入口契约](https://learn.microsoft.com/en-us/windows/win32/dlls/dllmain)使用 HINSTANCE、DWORD 原因、LPVOID 保留参数；[x64 调用约定](https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention?view=msvc-170)将前三整数/指针参数放 RCX/RDX/R8，较窄整数右对齐。因此得到：

| 原保存点 RVA | 条件含义 | 保留限制 |
| --- | --- | --- |
| 0x197c549a / push rdx | X=fdwReason，低32位 | 高32位仍未知，不把整个RDX设成0/1/2/3 |
| 0x197c54aa / push rcx | 模块实际加载基址 | 以首选ImageBase+DIR64 delta表达，非观测实机地址 |
| 0x197c54b8 / push r8 | 入口lpvReserved | 新opaque entry_lpvReserved，不强制NULL，不猜业务对象 |

通知值为0=PROCESS_DETACH、1=PROCESS_ATTACH、2=THREAD_ATTACH、3=THREAD_DETACH。实际原入口符号名仍未知，未命名为 DllMain 或 CRT 启动函数。

## S坐标与对齐

到 `MOV R9,RSP` 为止，入口 push 与 call 各压8B，callee 17次 push 共136B；无分支、额外call/pop或其他RSP写。故 `S=entry_RSP−152`。标准x64调用入口RSP余数为8时，`S mod16=(8−152) mod16=0`。原17个push与每槽坐标完整保存在 [entry-prefix.json](../../artifacts/game-research/core-entry-role/entry-prefix.json)。

S+40/S+64/S+104分别是R8/RCX/RDX原快照，S+136是内层CALL返回，S+144是入口种子，S+152是调用者返回。所有坐标单位为字节，不是帧或判定时间。旧16余数仍是更广数学条件，不能将它们全部称为标准加载的实际路径。

## 导出与TLS复读

主DLL原导出目录503槽、503名称表项，其中一个EAT目标为0；其名称原字节长3100且非ASCII，仅保存原位长度与SHA，不当可调用函数。其余 **502非零导出目标全部在无raw方法体的虚拟节**，独立读取原EAT、名称表和ordinal核对。此前1777条是六份核心PE合计：502+636+636+1+1+1，不能当作主文件数量。

当前具名表实际存在 `il2cpp_init`、`il2cpp_thread_attach`、`il2cpp_thread_detach`，但这些目标没有磁盘原位指令。某些常见API名称未出现，不能推成其功能不存在。TLS目录 RVA=0x18e83430 可读，AddressOfCallbacks原值0；只代表文件表状态，不证明运行时没有新回调。完整记录见 [exports-tls.json](../../artifacts/game-research/core-entry-role/exports-tls.json)。

## 七个准备状态与开发API

每个状态使用Phase28的S余数0父状态，只替换已证条件绑定；RDX高位、其他快照、U/V及flags仍按原定义保留。尤其对 conditional_dword_read 的 known_stack_before_read 也递归细化，避免只改当前memory而丢失读取时刻的别名一致性。

| context | 通知 | 冻结父case | U条件 | 尚未继续的RVA |
| --- | --- | --- | --- | --- |
{table}

| 本项目函数 | 输入/返回 | 作用 |
| --- | --- | --- |
| bindings | reason → 3项bitvector绑定 | 仅接受整型0..3，不接收bool/字符串/越界；DWORD高位未知 |
| refine_term | expression,reason → expression | 替换opaque叶，不凭样例猜新flags或新值 |
| refine_tree | tree,reason → deep copy | 处理显式term与隐式符号值，覆盖读前栈快照 |
| prepare_context | parent,reason,父路径/指纹 → context | 要求B与reason一致、S余数0；标记continuation_projected=false |
| entry_role_probe.main | 原DLL、冻结父文件 → 原位审计/7状态 | 只读提取、全输出与依赖指纹，不执行原生指令 |
| validate_entry_role.main | 审计/原文件 → validation | 独立PE字段、原字节、保存区间、导出/TLS和数学等价 |

以上名字属于研究工具，非原游戏函数。完整代码与原汇编在[离线API](reference/index.html#entry=entry-role-scope)；原工具代码为[模型](../../tools/game-research/entry_role_model.py)、[探针](../../tools/game-research/entry_role_probe.py)、[核验器](../../tools/game-research/validate_entry_role.py)。

## 集中核验与复现

61条原指令、35次保存前活跃检查、17原push与152字节关系、503槽/502目标/1零槽、原TLS头通过。7×16数学环境中71680字节、1808定义值、8128嵌套表达式等价通过；V别名在两模型共96次读取检查中66次无已知栈字节、30次四字节命中。8拒绝fixture通过。这是条件模型核验，不是实际DLL加载或新后继投影。

```powershell
python -X utf8 tools/game-research/entry_role_probe.py
python -X utf8 tools/game-research/validate_entry_role.py
python -X utf8 tools/game-research/build_entry_role_reference.py
```

## 后续路径与仍未完成

优先沿已明确的加载上下文查映像/metadata还原及Reader、方法注册，再连接现有输入、动画、碰撞与状态数据的真实消费者。R10游标压栈、reverse DWORD传送、RDI NOR32三个后继仍是已存的下一入口；本批没有继续解释它们。

用户提供的 [REA](https://github.com/morluto/rea)已按固定提交/组件做交叉检查，详见[REA实测](rea-assessment.md)：发布包命令缺失、源码解析组件控制样本通过、两份游戏metadata均拒绝；Ghidra尚未配置或导入。工具有助于组织证据，不能替代缺失的raw方法体和受保护metadata恢复。

没有新增玩法函数、精确判定窗口、服务端源码、性能收益或真实游戏验收。402显式容器/6164块与另142个metadata-only目录的旧范围不增加；软件ZIP不改，链剑素材独立线程未触碰。
'''
    (DOC/'core-entry-role.md').write_text(report,encoding='utf-8')
    print(json.dumps({'entries':len(entries),'prepared_contexts':len(contexts),'new_trace_steps':0},ensure_ascii=False))


if __name__ == '__main__': main()
