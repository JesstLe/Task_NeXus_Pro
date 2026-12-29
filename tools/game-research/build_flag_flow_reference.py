"""Publish the audited predicate, partial-register rules and alignment split."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
OUT = ROOT / "artifacts/game-research/core-flags"
DOC = ROOT / "docs/performance"


def read(p):
    return json.loads(p.read_text(encoding="utf-8"))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def block(value, label):
    return {"language": "json", "label": label, "sourceKind": "raw_excerpt", "content": json.dumps(value, ensure_ascii=False, indent=2)}


def source(name, label):
    return {"language": "python", "label": label, "sourceKind": "project_source", "content": (TOOLS / name).read_text(encoding="utf-8")}


def evidence(p, detail):
    return {"path": str(p.relative_to(ROOT)), "sha256": sha(p), "detail": detail}


def assembly(rows, label):
    return {"language": "asm", "label": label, "sourceKind": "disassembly",
            "content": "\n".join(f"RVA {r['rva']} | file {r['file_offset']} | {r['bytes']:<24} {r['mnemonic']} {r['operands']}" for r in rows)}


def relation(label, target):
    return {"label": label, "target": target}


def main():
    s, v, steps, audit, frontier = [read(OUT / n) for n in ("summary.json", "validation.json", "steps.json", "predicate-boundary.json", "frontier.json")]
    assert v["passed"] and v["validator_sha256"] == sha(TOOLS / "validate_flag_flow.py")
    assert s["probe_sha256"] == sha(TOOLS / "flag_flow_probe.py")
    for item in s["helper_hashes"] + s["dependencies"] + v["independent_helpers"] + audit["dependencies"]:
        assert sha(ROOT / item["path"]) == item["sha256"]
    for path, expected in v["outputs_sha256"].items():
        assert sha(ROOT / path) == expected
    boundary, predicate = audit["boundary"], audit["predicate"]
    paths = sorted({r["handler_file"] for r in steps} | {boundary["handler_file"]})
    reports = [read(ROOT / p) for p in paths]
    original = {**s["source"], "detail": "固定GameAssembly.dll只读原字节，未加载/执行/仿真DLL，不访问宿主栈。"}
    common = {"module": "状态位与帧边界", "sources": [
        {"title": "状态位来源、WORD/SHR与条件搬移报告", "url": "../core-flags.md"},
        {"title": "69步完整原数据、读写与后继", "url": "../../../artifacts/game-research/core-flags/steps.json"},
        {"title": "原位/独立数学/字节核验", "url": "../../../artifacts/game-research/core-flags/validation.json"},
        {"title": "三步来源链与16个条件分支", "url": "../../../artifacts/game-research/core-flags/predicate-boundary.json"}]}
    scope = {k: val for k, val in s.items() if k not in ("helper_hashes", "dependencies")}
    validation = {k: val for k, val in v.items() if k != "outputs_sha256"}
    entries = [{**common, "id": "flags-scope", "title": "再推69步：NAND64、WORD、SHR和两类帧边界", "kind": "research_map", "status": "observed",
        "summary": "12类实际规则共69步、84次符号写入（83次8B、1次2B）。2594不同原指令地址含旧地址重叠及未选候选，不是玩法函数数。新增X!=1值来源与一条条件256B搬移的静态证明；下一状态仅条件成立，未恢复完整VM或玩法方法。",
        "code": [block(scope, "版本、实际步骤/根/规则和未提交边界"), block(validation, "407边、462活跃范围、37flags范围与独立整数/字节核验")],
        "evidence": [original, evidence(OUT / "summary.json", "69步的原始范围"), evidence(OUT / "validation.json", "本阶段输出SHA和独立核验")],
        "relations": [relation("完整原指令与项目规则", "flags-native-recipes"), relation("WORD与位提取", "flags-word-memory"), relation("X不等于1的来源", "flags-rdx-predicate"), relation("两条帧边界路径", "flags-frame-boundary"), relation("上一阶段", "logic-value-scope")],
        "unknowns": ["字节可解码、公式正确与实际运行可达分别记录；没有恢复元数据Reader、注册和准确判定窗口。", "输入/攻击/闪避/振刀的核心消费者仍缺，本轮没有游戏动态或性能收益证据。"]}]
    native_code = [source("flag_flow_model.py", "项目完整审查与表达式API；名称不冒充原游戏函数"), source("flag_flow_probe.py", "项目固定字节推导驱动，遇未证明条件停止")]
    for h in reports:
        p = h["recognition"]
        if not p:
            continue
        selected = set(p.get("selected_candidate_block_rvas", [b["rva"] for b in h["graph"]["blocks"]]))
        native_code.append(assembly([r for b in h["graph"]["blocks"] if b["rva"] in selected for r in b["instructions"]], f"原根{h['root_rva']} / {p['recipe']}，保留LAHF/BSWAP原字节"))
    entries.append({**common, "id": "flags-native-recipes", "title": "NAND64及5种新审查形状：原字节、寄存器/内存与flags守卫", "kind": "algorithm_reconstruction", "status": "inferred",
        "signature": "recognize_nand64 / recognize_load_lahf / recognize_push16 / recognize_shr64 / recognize_nor64_dead_bswap; scoped_binary / normalize",
        "summary": "新增5种审查形状，实际复用12类规则。NAND64由两个qword各NOT后OR得到~(a&b)，不能套用NOR。关键部分寄存器、地址、数据、key、内存宽度和保留flags受守卫；完整原指令仍展示，省略只作用于项目匹配视图。",
        "code": native_code, "evidence": [original, evidence(TOOLS / "flag_flow_model.py", "5种固定形状及纯位向量API"), evidence(OUT / "validation.json", "每个原字节/边/活跃范围重新核验")],
        "relations": [relation("部分寄存器省略证明", "flags-dead-register-projections"), relation("WORD/SHR", "flags-word-memory"), relation("源值含义", "flags-rdx-predicate")],
        "unknowns": ["原生图含候选分支；项目匹配器不是任意指令解释器，不会调用游戏字节。", "flags的系统/控制位仍未知，逻辑AF与多位SHR的AF/OF未定义不写成0。"]})
    shifts = [r for r in steps if r["recipe"] in ("constant_word_push_v1", "stack_shr64_flags_v1")]
    entries.append({**common, "id": "flags-word-memory", "title": "2字节常量6→SHR64：保留覆盖片段并精确提取bit6", "kind": "data_structure", "status": "inferred",
        "signature": "WordTraceMemory.get(offset,size=8); store(offset,size,value); push16_dispatch; symbolic_shr64(value,count,step)",
        "summary": "原WORD公式解出6，按2B写入S+78；后续SHR读取其低字节，按count&63右移。项目存储明确支持2/4/8B、读取1..8B并截断为读取宽度，保留未覆盖片段。仅对已知非零有效计数建模，0/64等计数拒绝套用重定flags规则。",
        "code": [source("word_trace_memory.py", "项目字节字典API；精确匹配窄cell也截断，未修改冻结旧工具"), block(shifts, "原WORD/SHR两步，原字节、完整公式和flags前提")],
        "evidence": [original, evidence(TOOLS / "word_trace_memory.py", "窄读取与2B覆盖修复"), evidence(OUT / "steps.json", "step16 WORD6与step21 SHR"), evidence(OUT / "validation.json", "73728部分读取，包含宽源写入窄cell的回归")],
        "relations": [relation("提取出的布尔值", "flags-rdx-predicate"), relation("前阶段字节区间", "logic-byte-range-memory")],
        "unknowns": ["这些内存均为Python符号字典；未知字节缺口返回None，未读写进程。", "不对齐原指令的实际页面、异常和alignment checking未动态验证。", "原计数6只解释此处bit提取，不是6帧或某个玩法时窗。"]})
    entries.append({**common, "id": "flags-rdx-predicate", "title": "低32位快照X→X−1→NOT ZF：值等价于X!=1", "kind": "algorithm_reconstruction", "status": "inferred",
        "signature": "X = low32(snapshot(rdx@RVA0x197c549a)); result = uint64_t(X != 1)",
        "summary": "核对上一阶段step19/21/25真实操作数：NAND32(X,X)=~X；ADD32(~X,1)=-X；NAND32(-X,-X)=X-1，均modulo2^32。本阶段bit6取反再右移6，得到NOT ZF，即X!=1。X未知，当前只有计算值的等价式，没有实际分支消费者或玩法解释。",
        "code": [block(predicate, "原保存位置、三段完整输入/结果/flags与最终bit提取"),
                 {"language": "c", "label": "数学等价伪代码，不是原C++源码、函数名或已确认入口参数", "sourceKind": "reconstructed_pseudocode", "content": "uint32_t X = low32(saved_rdx_snapshot); // original push at RVA 0x197c549a\nuint32_t a = ~(X & X);\nuint32_t b = a + UINT32_C(1);\nuint32_t c = ~(b & b); // c == X - 1 modulo 2^32\n// OR-defined ZF from the last original NAND recipe; AF remains undefined.\nuint64_t output = (c != 0); // equivalent to X != 1; consumer unknown"},
                 block({"flag_mask_cases": v["arbitrary_flags_mask_cases"], "integer_and_predicate_cases": v["algebra_and_predicate_cases"]}, "遍历两flag低7位的16384组合，另1024组任意高位；不固定AF或全flags")],
        "evidence": [original, evidence(OUT / "predicate-boundary.json", "跨阶段实际数据链及bit6来源"), evidence(OUT / "validation.json", "旧steps逐字节回放、宽度代数及任意flags掩码核验")],
        "relations": [relation("原低32位保存来源", "logic-address-provenance"), relation("真实原指令", "flags-native-recipes"), relation("下一消费者仍待追", "flags-next-frontier")],
        "unknowns": ["不能把保存RDX低位直接命名为Windows加载原因、网络标志或游戏动作。", "该0/1值尚未连接出刀、闪避、振刀、碰撞或服务端判定。"]})
    omissions = [{"root_rva": h["root_rva"], "recipe": h["recognition"]["recipe"], "original_instructions": h["recognition"].get("projection_omissions"), "proof": h["recognition"].get("omitted_effect_proof")} for h in reports if h["recognition"] and h["recognition"].get("projection_omissions")]
    entries.append({**common, "id": "flags-dead-register-projections", "title": "LAHF与16位BSWAP：未知结果失效证明，不给寄存器补常量", "kind": "algorithm_reconstruction", "status": "inferred",
        "summary": "3处LAHF和1处BSWAP CX在原记录保留，匹配时只在受审查的投影视图省略。LAHF写AH且不改flags；AH可被死RAX算术读，但数据/地址/key受守卫，之后完整EAX覆盖。BSWAP CX的16位结果未定义，按Intel不改flags；之后完整ECX覆盖，禁止猜CX值。",
        "code": [block(omissions, "4处原始bytes、完整覆盖位置及活跃数据隔离witness")],
        "sources": common["sources"] + [{"title": "Intel SDM2A 082US：BSWAP PDF239，LAHF PDF691", "url": "https://cdrdv2-public.intel.com/812383/253666-sdm-vol-2a.pdf"}],
        "evidence": [original, evidence(TOOLS / "flag_flow_model.py", "窄范围省略规则与保留原字节"), evidence(OUT / "validation.json", "原4指令仍逐字节检查，活跃写入/flags/未知内存拒绝fixture")],
        "relations": [relation("完整匹配器与原代码", "flags-native-recipes"), relation("SHR的非零前提", "flags-word-memory")],
        "unknowns": ["LAHF在64位需要CPUID支持，仍以正常完成为条件，没有实测游戏CPU路径。", "旧阶段通用规则继续拒绝保留flags区域中的16位BSWAP，本阶段仅新增有失效证明的固定特例。", "不把未定义寄存器或未定义flags位设成0，也不由此证明实际可达。"]})
    boundary_excerpt = {k: val for k, val in boundary.items() if k not in ("copied_positive_frame", "saved_stack_after_prefix", "repair_native_instructions")}
    entries.append({**common, "id": "flags-frame-boundary", "title": "R9=S−64的16种余数：1条256B搬移路径、15条直接路径", "kind": "algorithm_reconstruction", "status": "inferred",
        "summary": "下一frame push前缀可解，之后比较R9与F+320。F=S-384-(S mod16)时，差为0..15；余数0令JA不跳并把帧下移64B，再前向复制256B，其他余数直接分发。两条路径分别保留，不能默认ABI对齐或继续沿旧F契约证明后续条件。",
        "code": [block(boundary_excerpt, "未并入69步trace的前缀、16个对齐条件和局部搬移后置条件"), assembly(boundary["repair_native_instructions"], "原搬移路径34条指令：RCX256、CLD、REP MOVSB与平衡保存/恢复"), source("flag_boundary_audit.py", "项目来源链/条件路径和稀疏字节搬移审计")],
        "sources": common["sources"] + [{"title": "Intel SDM2A：CLD PDF269清DF，递增索引", "url": "https://cdrdv2-public.intel.com/812383/253666-sdm-vol-2a.pdf"}, {"title": "Intel SDM：64位string默认地址宽64，REP计数为RCX；7.3.9.4", "url": "https://cdrdv2-public.intel.com/843820/325462-sdm-vol-1-2abcd-3abcd-4-1.pdf"}],
        "evidence": [original, evidence(OUT / "predicate-boundary.json", "原路径、偏移byte单位、16余数和正帧投影"), evidence(OUT / "validation.json", "48组独立逐字节重叠复制，含未知空洞擦除")],
        "relations": [relation("后继与新几何要求", "flags-next-frontier"), relation("先前全余数JA证明", "stack-frame-guard")],
        "unknowns": ["copied_positive_frame只包含非负scratch已知范围及保留尾部；newF-8/-16/-24瞬时push槽、未知周围内存和完整flags不在此投影，不能称完整可恢复原生状态。", "全部复制以正常完成、平坦64位地址、无回绕/并发修改为条件；没有执行REP MOVSB或游戏DLL。", "发生帧搬移不是发现游戏动作状态迁移或战斗判定。"]})
    nxt = read(ROOT / boundary["conditional_next_handler_file"])
    entries.append({**common, "id": "flags-next-frontier", "title": "条件后继RVA0x19880446：必须显式追踪两种F几何", "kind": "research_gap", "status": "unknown",
        "summary": "69步已提交终态仍停在frame push之前RVA0x1984a1cc；独立边界审计给出条件后继0x19880446、源0x1545157e、key0xfffffffe955c77aa、游标-64。已保存下一有界原位图，尚未按搬移/直接两类F几何继续投影；不把条件前缀并入已验证69步。",
        "code": [block(frontier, "已验证trace的真实停止状态"), block(boundary["conditional_next_state"], "另行核验的条件前缀后继，不是动态观测"), assembly([r for b in nxt["graph"]["blocks"] for r in b["instructions"]], "下一条件根有界候选图；未宣称各分支执行"),
                 {"language": "powershell", "label": "完整模块复现，不启动游戏", "sourceKind": "project_source", "content": "python -X utf8 tools/game-research/flag_flow_probe.py\npython -X utf8 tools/game-research/flag_boundary_audit.py\npython -X utf8 tools/game-research/validate_flag_flow.py\npython -X utf8 tools/game-research/build_flag_flow_reference.py"}],
        "evidence": [original, evidence(OUT / "frontier.json", "未合并条件push的状态"), evidence(ROOT / boundary["conditional_next_handler_file"], "下一原位字节和边"), evidence(OUT / "predicate-boundary.json", "下一F需明确余数/搬移关系")],
        "relations": [relation("两条边界路径", "flags-frame-boundary"), relation("全部研究范围", "chain-coverage"), relation("方法映射仍缺", "core-method-gap")],
        "unknowns": ["下一步需显式F/S余数和帧搬移契约，不能直接复用unchanged-frame的frame_guard。", "完整引导、虚拟节、metadata Reader、方法注册及输入/攻击/闪避/振刀消费者与准确窗口仍缺。", "TN4.2软件和原便携ZIP保持交付快照，真实游戏验证继续暂缓。"]})
    entries_path = DOC / "reference/entries-core-flags.json"
    entries_path.write_text(json.dumps(entries, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    table = "\n".join(f"| {r['step']} | {r['recipe']} | {r['input_state']['handler_rva']} | {r['input_state']['saved_stack_offset']} → {r['output_state']['saved_stack_offset']} | {r['output_state']['handler_rva']} |" for r in steps)
    report = f"""# 状态位来源与帧边界

2026-10-23，第十九阶段。原GameAssembly.dll SHA256 `{s['source']['sha256']}`。安装目录只读；未加载、执行或仿真游戏DLL，未访问宿主栈。项目函数名、数学伪代码与原反汇编分别标注。

## 实际范围

从上一阶段RVA0x198dba7c继续69步，50个不同handler根、12类实际规则，84次符号写入：83次8B、1次2B。2594个不同原指令地址包含旧地址重叠与未选候选，不直接累加为恢复函数数。默认最多256步（允许1..2048），在对齐条件不再全成立处主动停止，未耗尽预算。

新增5种形状：NAND64/flags、含死LAHF的间接qword读取、WORD常量、非零SHR64/flags、含失效BSWAP CX的NOR64。原完整代码、各读/写、key和后继见[离线参考](reference/index.html#entry=flags-scope)与[69步记录](../../artifacts/game-research/core-flags/steps.json)。

## 可证明的值，不猜玩法语义

X保留为原RVA0x197c549a的RDX push快照低32位。重新回放上一阶段真实字节区间，step19两输入均X，NAND得到~X；step21加明确常量1得到-X；step25两输入均-X，NAND得到X-1，全部modulo2^32。本阶段用两种flags掩码合并，再隔离bit6、取反并右移6；最终等价于NOT ZF，即X!=1，值域0/1。

`0xfffffffffffff7ea`是0x815的64位反掩码，`0xffffffffffffffbf`是bit6反掩码。证明保持其余flags任意，包括未定义AF，不把完整flags置常数。当前仅恢复计算值，没有确认其实际分支消费者；不能命名为Windows加载原因、出刀、闪避或振刀判断。

完整三步输入/结果/flags和bit来源在[predicate-boundary.json](../../artifacts/game-research/core-flags/predicate-boundary.json)。纯数学核验遍历两flags低7位的16384组合，另1024组任意完整flags；X包含0/1/2、正负边界及随机低32值，结果均与等价式相同。这些fixture不是游戏运行记录。

## WORD、部分覆盖及移位

原WORD公式解出6并按2B写入S+78；SHR读取其低字节，以count&63=6右移。2B覆盖保留两侧旧字节；读宽1..8B并截掉读取范围以外的高位。集中核验发现合成宽源写入窄cell时，旧精确匹配读取会携带源高位，已在本阶段WordTraceMemory.get明确截断；冻结的旧阶段工具未改，实际WORD6值不受影响。

非零SHR会重定相关算术状态位；多位移位AF/OF保持未定义，完整RFLAGS仍未知。有效计数0（包括原字节64/128/192）不适用此规则，明确拒绝。原常量6是此处位提取计数，不是6帧、6毫秒或玩法时窗。

## LAHF与BSWAP的局部失效证明

原字节保留3处LAHF与1处BSWAP CX。LAHF的AH结果可被死RAX算术读取，但全部模型数据、地址、key等输出有活跃守卫，完整EAX读取前覆盖；SHR分支另要求已知非零计数。BSWAP CX的16位结果未定义，按Intel不改flags；不将CX赋具体值，只证明其在完整ECX覆盖前不影响受模型保护的输出。旧通用规则的拒绝策略不变。

指令依据：[Intel SDM2A 253666-082US](https://cdrdv2-public.intel.com/812383/253666-sdm-vol-2a.pdf)，BSWAP PDF第239页、LAHF第691页。LAHF在64位的CPUID能力要求仍是正常完成前提，没有实测CPU/游戏路径。

## 栈边界的两条路径

已提交trace停在RVA0x1984a1cc前，保存游标S-56。另行核验的frame push把游标移到S-64，其他后继数据相同。沿此前F=S-384-(S mod16)，与F+320比较的差恰好为0..15：

| S mod16 | JA | F后置条件 | 行为 |
| --- | --- | --- | --- |
| 0 | 不跳，ZF=1/CF=0 | newF=S-448=oldF-64 | RCX256，CLD，前向复制oldF[0,256)到newF[0,256) |
| 1..15 | 跳，ZF=0/CF=0 | F不变 | 直接push RSI / RET分发 |

原34条搬移/分发指令已逐字节核对。RDI key、RSI target通过平衡push/pop保存，R9/R10不变；RSP结束于newF。CLD后的前向移动在dest=source-64时不会提前覆盖未读源，独立逐字节oracle也覆盖未知空洞：复制未知源会清除目的区旧知识，不补零，物理旧尾部单独保留。[Intel CLD规范](https://cdrdv2-public.intel.com/812383/253666-sdm-vol-2a.pdf)及[64位string/REP计数7.3.9.4](https://cdrdv2-public.intel.com/843820/325462-sdm-vol-1-2abcd-3abcd-4-1.pdf)约束方向与默认RCX计数；不构成代码实际执行证据。

`copied_positive_frame`只投影非负scratch范围，newF-8/key、-16/target、-24/PUSHFQ等瞬时槽和未知周围内存未加入，不是完整原生可恢复状态。POPFQ的完整特权/控制位不建模。没有默认某个ABI余数，也没有把条件push加入已验证69步计数。

## 集中核验

原位检查2594不同指令、407相对边记录（含另存下一条件根）、462活跃写入范围、37段flags和4处省略原指令。32组逐字节shadow检查2688次真实trace符号写入及完整终态；279独立公式、8220代数/谓词、17408任意flags掩码、73728部分读取、48稀疏重叠复制及16对齐情况通过。{len(v['negative_fixtures'])}个拒绝fixture包括额外指针/内存/栈写、flags改写、预算截断、有效零移位与未审查存储宽度。核验输出SHA在[validation.json](../../artifacts/game-research/core-flags/validation.json)。

```powershell
python -X utf8 tools/game-research/flag_flow_probe.py
python -X utf8 tools/game-research/flag_boundary_audit.py
python -X utf8 tools/game-research/validate_flag_flow.py
python -X utf8 tools/game-research/build_flag_flow_reference.py
```

## 逐步索引

| step | 项目规则 | 原handler RVA | 保存游标偏移byte | 下一RVA |
| --- | --- | --- | --- | --- |
{table}

## 下一明确路径与未完成项

条件前缀后继是RVA0x19880446，源0x1545157e，整数key0xfffffffe955c77aa，保存游标-64。[下一原位有界图](../../artifacts/game-research/core-flags/conditional-next-handler.json)已存。需明确区分搬移后F=S-448与直接路径F=S-384-a（a=1..15），更新下一规则的帧几何契约后继续，不能沿用旧unchanged-frame的JA证明。

完整引导、虚拟节、metadata Reader、方法注册、输入及出刀/闪避/振刀消费者、碰撞有效窗口和网络/服务器确认仍未恢复。本轮没有新游戏资源包解码、实机运行或性能收益证据。全链路目标继续；TN4.2便携包保持原交付快照。
"""
    (DOC / "core-flags.md").write_text(report, encoding="utf-8")
    print(json.dumps({"entries": len(entries), "steps": len(steps), "negative_fixtures": len(v["negative_fixtures"]), "report": str(DOC / "core-flags.md")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
