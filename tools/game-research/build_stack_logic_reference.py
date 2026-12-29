"""Publish width-aware logic, byte ranges and the next unproven native rule."""
from pathlib import Path
import hashlib
import inspect
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT, DOC, TOOLS = ROOT / "artifacts/game-research/core-logic", ROOT / "docs/performance", Path(__file__).parent
sys.path.insert(0, str(TOOLS))
import stack_logic_model as logic
from trace_memory import SymbolicMemory


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def block(value, label):
    return {"language": "json", "label": label, "sourceKind": "raw_excerpt", "content": json.dumps(value, ensure_ascii=False, indent=2)}


def evidence(path, detail):
    return {"path": str(path.relative_to(ROOT)), "sha256": sha(path), "detail": detail}


def assembly(rows, label):
    return {"language": "asm", "label": label, "sourceKind": "disassembly", "content": "\n".join(f"RVA {r['rva']} | file {r['file_offset']} | {r['bytes']:<24} {r['mnemonic']} {r['operands']}" for r in rows)}


def main():
    s, v, steps, initial, final, frontier = [read(OUT / n) for n in ("summary.json", "validation.json", "steps.json", "initial-state.json", "final-memory.json", "frontier.json")]
    assert v["passed"] and v["validator_sha256"] == sha(TOOLS / "validate_stack_logic.py")
    assert s["probe_sha256"] == sha(TOOLS / "stack_logic_probe.py")
    for f in s["helper_hashes"] + s["dependencies"] + v["independent_helpers"]:
        assert sha(ROOT / f["path"]) == f["sha256"]
    for name, expected in v["outputs_sha256"].items():
        assert sha(ROOT / name) == expected
    reports = {p: read(ROOT / p) for p in sorted({r["handler_file"] for r in steps} | {frontier["handler_file"]})}
    common = {"module": "位运算与字节区间", "sources": [{"title": "位运算、混合宽度与来源报告", "url": "../core-logic.md"},
              {"title": "30步完整原字节、读写和前后状态", "url": "../../../artifacts/game-research/core-logic/steps.json"},
              {"title": "独立原位/代数/字节模型核验及输出SHA", "url": "../../../artifacts/game-research/core-logic/validation.json"}]}
    original = {**s["source"], "detail": "固定原GameAssembly只读；原指令/数据/偏移，未加载、执行或仿真DLL，未访问宿主栈。"}
    scope = {k: value for k, value in s.items() if k not in ("helper_hashes", "dependencies")}
    checks = {k: value for k, value in v.items() if k != "outputs_sha256"}
    entries = [{**common, "id": "logic-value-scope", "title": "入口再推30步：NOR64、NAND32、混合4/8字节和游标重设", "kind": "research_map", "status": "observed",
                "summary": "从RVA0x198a24f1继续30步、144字节编码流，出现13类已审查规则，其中8类为本阶段新增。36次符号写入含28次8字节和8次4字节；31个不同根中30个通过，1504个不同原指令地址核对。方法、步骤、根和指令数分开计量，玩法方法仍未恢复。",
                "code": [block(scope, "原源、工具范围、当前计数与停止点"), block(checks, "原位、宽度、flags、符号恒等式和逐字节shadow核验")],
                "evidence": [original, evidence(OUT / "summary.json", "阶段13类实际出现规则、30步和4/8字节宽度"), evidence(OUT / "validation.json", "原位与独立纯数学/字节核验，不是游戏执行")],
                "relations": [{"label": "位向量恒等式与flags", "target": "logic-bitvector-identities"}, {"label": "字节区间API", "target": "logic-byte-range-memory"}, {"label": "间接读取和游标来源", "target": "logic-address-provenance"}, {"label": "规则与完整原指令", "target": "logic-native-recipes"}, {"label": "下一未建模规则", "target": "logic-value-frontier"}, {"label": "上一阶段59步", "target": "stack-value-scope"}],
                "unknowns": ["本批1504地址含此前重叠和未选分支候选，不与旧指令总数直接相加。", "这是固定原字节和正常完成等前提下的静态推导，不证明实际运行可达、完整VM或系统栈可写。", "没有元数据Reader、方法注册和出刀/闪避/振刀消费者或有效窗口。"]}]
    identities = [{"step": r["step"], "recipe": r["recipe"], "effects": r["abstract_stores"]} for r in steps if r["recipe"] in ("stack_nor64_flags_v1", "stack_nand32_flags_v1", "stack_add32_flags_v1", "stack_add64_flags_v1")]
    entries.append({**common, "id": "logic-bitvector-identities", "title": "~(~x+64)=x−64：保留未知基址的64位恒等式；NOR与NAND分开", "kind": "algorithm_reconstruction", "status": "inferred",
                    "signature": "constant / term / not64 / or64 / and64 / add64 / symbolic_nor64 / symbolic_nand32 — 项目64位表达式API",
                    "summary": "原NOT/AND组合是NOR64，两个相同S+144输入得到其64位按位取反；加64、再NOR同值后化简成S+80。NAND32来自两个DWORD各NOT后OR，按32位截断，不能冒充NOR64。逻辑运算CF/OF为0、AF未定义，完整flags保持未知；ADD32也不猜符号操作数的carry/overflow。",
                    "code": [{"language": "python", "label": "完整项目规则/整数宽度/表达式与flags模型，非原游戏API或完整VM解释器", "sourceKind": "project_source", "content": (TOOLS / "stack_logic_model.py").read_text(encoding="utf-8")}, block(identities, "实际位运算/加法的输入来源与存储表达式，不给未知快照填常数"), block(v["cursor_identity"], "独立代数核验的关键地址恒等式")],
                    "evidence": [original, evidence(TOOLS / "stack_logic_model.py", "明确宽度、原指令角色、部分寄存器/内存/flags守卫及纯位向量表达式"), evidence(OUT / "validation.json", "6675公式案例、3072代数案例和真实逐步字节影子核验")],
                    "relations": [{"label": "原游标重设指令", "target": "logic-address-provenance"}, {"label": "部分字节覆盖与读取", "target": "logic-byte-range-memory"}, {"label": "所有原handler代码", "target": "logic-native-recipes"}],
                    "sources": common["sources"] + [{"title": "Intel SDM 2A：AND Flags Affected，PDF第179页", "url": s["architecture_references"][0]["url"]}, {"title": "Intel SDM 2B：OR Flags Affected，PDF第172页", "url": s["architecture_references"][1]["url"]}],
                    "unknowns": ["恒等式定义在modulo2^64值域，不表示已读取实际S；后续几何/分支仍需不回绕栈和既有frame契约。", "SF/ZF/PF仅在结果能求值时写具体位，AF未定义不可写成0；系统/控制flags与完整word未知。", "这些名称是项目研究API，不是原C#符号、玩法判断或加速算法。"]})
    entries.append({**common, "id": "logic-byte-range-memory", "title": "SymbolicMemory：4/8字节覆盖保留两侧，跨片段读取保持来源", "kind": "tool", "status": "inferred",
                    "signature": "SymbolicMemory(base,qwords=None); from_dump(base,snapshot); get(offset,size=8); store(offset,size,value); dump()",
                    "summary": "新的快照格式disjoint_byte_spans_v1明确每个区间的bytes和value。DWORD写入只覆盖4字节，未覆盖低/高片段保留extract来源；读取可组合已知片段，遇缺口返回None。支持不对齐但已被静态规则定位的区间，禁止用旧整qword假设伪造高32位。",
                    "code": [{"language": "python", "label": "完整项目字节区间工具；store仅修改Python字典，不读写宿主地址", "sourceKind": "project_source", "content": (TOOLS / "trace_memory.py").read_text(encoding="utf-8")},
                             block({"memory_format": final["memory_format"], "store_width_counts": s["store_width_counts"], "final_ranges": final}, "最终互不重叠区间，value仅符号/表达式/明确字面量；地址offset单位byte"),
                             block({"environments": v["byte_shadow_environments"], "actual_trace_store_checks": v["byte_shadow_store_checks"], "partial_memory_read_checks": v["synthetic_partial_memory_read_checks"]}, "逐字节独立shadow与跨界/覆盖案例，均是数学fixture")],
                    "evidence": [evidence(TOOLS / "trace_memory.py", "分片保留、组合、无源拒绝与快照深拷贝"), evidence(OUT / "initial-state.json", "由前一阶段终态转换的初始区间，不受后续修改污染"), evidence(OUT / "final-memory.json", "最终全部区间及位向量来源"), evidence(OUT / "validation.json", "32组完整逐字节独立重建、5184部分读取与快照恢复核验")],
                    "relations": [{"label": "源地址与范围", "target": "logic-address-provenance"}, {"label": "表达式模型", "target": "logic-bitvector-identities"}],
                    "unknowns": ["这是一份离线符号字典，不是进程内存转储；已有源之外的地址或字节不能返回真实值。", "不对齐访问只表明原指令的静态地址/宽度，不证明实际页面、alignment checking或异常条件允许运行。", "表达式和合成shadow都不执行游戏DLL或原生CPU指令。"]})
    loads = [{"step": r["step"], "recipe": r["recipe"], "input": r["input_state"], "reads": r["abstract_reads"], "effects": r["abstract_stores"], "output": r["output_state"]} for r in steps if r["recipe"] in ("stack_indirect_qword_load_v1", "stack_indirect_dword_load_v1", "saved_cursor_reset_v1", "constant_dword_push_v1", "context_dword_transport_v1")]
    entries.append({**common, "id": "logic-address-provenance", "title": "游标+136→+80；DWORD取值保留RDX保存位置的低32位", "kind": "data_structure", "status": "inferred",
                    "summary": "原mov r9,[r9]读取的符号地址能证明为S+80，游标从+136重设到+80，随后JA的16余量差144..159均正。后续常量DWORD1压入S+76；3次间接DWORD读取分别来自S+168、S+72、S+76，均保留准确片段。S+168连接原RDX push位置快照的低32位，数值未知，不能猜成加载原因或业务标志。",
                    "code": [block(loads, "全部相关间接读取、游标重设、DWORD常量与帧写入，带原byte/DWORD源和key的完整记录见来源JSON"), block(initial["state"], "本阶段起点；两源S+144由上一终态固定")],
                    "evidence": [original, evidence(OUT / "steps.json", "step5间接qword读取、step8游标重设、step11 DWORD1、step16/18/24 DWORD来源及step27帧写入"), evidence(OUT / "validation.json", "每一地址和读取值由独立逐字节shadow重新检查")],
                    "relations": [{"label": "使游标地址可识别的恒等式", "target": "logic-bitvector-identities"}, {"label": "字节片段工具", "target": "logic-byte-range-memory"}, {"label": "初始保存位置", "target": "core-context-frame-map"}],
                    "unknowns": ["快照名称只表示某push位置的寄存器来源，不证明它等于未改变的入口参数或某个已知Windows加载值。", "没有用语义猜测将RDX低32位置1；后续运算始终保留opaque/extract表达式。", "重设的是本引导片段的r9保存区游标，不是游戏动作状态机或真实宿主rsp写入。"]})
    code = [{"language": "python", "label": "完整项目只读推导程序；已审查规则和范围字典之外遇未知停止", "sourceKind": "project_source", "content": (TOOLS / "stack_logic_probe.py").read_text(encoding="utf-8")}]
    for report in reports.values():
        p = report["recognition"]
        if not p:
            continue
        selected = set(p.get("selected_candidate_block_rvas", [b["rva"] for b in report["graph"]["blocks"]]))
        code.append(assembly([r for b in report["graph"]["blocks"] if b["rva"] in selected for r in b["instructions"]], f"原根{report['root_rva']}：{p['recipe']}；选中条件路径仍以具体证明为前提"))
    entries.append({**common, "id": "logic-native-recipes", "title": "8类新增规则的原字节与30步后继：宽度、部分寄存器和多段flags守卫", "kind": "algorithm_reconstruction", "status": "inferred",
                    "signature": "review_plain / recognize_nor / recognize_load / recognize_reset / recognize_push32 / recognize_load32 / recognize_nand32 / recognize_add32 / recognize_context32",
                    "summary": "新增8类规则，沿用5类旧规则，当前实际13类共30步。关键指令、部分寄存器族写入、指定内存宽度、栈作用、保留flags以及CMP到JA分别守卫；NAND32/ADD32同时检查逻辑/算术flags和分支flags。16位BSWAP出现在保留flags区间时明确拒绝，不依赖未定义结果。",
                    "code": code, "evidence": [original, evidence(TOOLS / "stack_logic_model.py", "明确定义的原位角色与活跃范围；项目函数不冒充原符号"), evidence(OUT / "steps.json", "30步全量源字节、公式输入输出、写入覆盖与条件前提"), evidence(OUT / "validation.json", "1504原指令、240边记录、276活跃区间及20flags范围")],
                    "relations": [{"label": "位宽与代数", "target": "logic-bitvector-identities"}, {"label": "字节区间API", "target": "logic-byte-range-memory"}, {"label": "前一批旧规则", "target": "stack-value-recipes"}, {"label": "下一规则未通过", "target": "logic-value-frontier"}],
                    "unknowns": ["原位图仍包括未选分支候选；没有把可解码指令全部当成实际执行顺序。", "默认最多256步、允许1..2048，当前因新规则拒绝而停止，未耗尽预算。", "已审查8类不是全部VM指令，不提供元数据、方法消费者或玩法窗口。"]})
    unresolved = reports[frontier["handler_file"]]
    entries.append({**common, "id": "logic-value-frontier", "title": "下一RVA0x198dba7c：两qword各NOT后OR与新后继变换", "kind": "research_gap", "status": "unknown",
                    "summary": "下一已知源RVA0x154516f2、整数key0xfffffffe6ab7d524、保存游标+64。原49指令包含R11/R8的qword读取、各NOT后OR、8字节结果与flags保存以及另一组DWORD后继变换。现有规则明确不匹配；不能用NOR64或NAND32替代这一64位形状，需继续审查。",
                    "code": [block(frontier, "固定下一状态和全部拒绝原因；key是64位整数hex，不是可读地址"), assembly([r for b in unresolved["graph"]["blocks"] for r in b["instructions"]], "下一根完整原字节，尚未模型化其64位逻辑和后继"),
                             {"language": "powershell", "label": "完整模块复现；不启动游戏、不执行DLL", "sourceKind": "project_source", "content": "python -X utf8 tools/game-research/stack_logic_probe.py\npython -X utf8 tools/game-research/validate_stack_logic.py\npython -X utf8 tools/game-research/build_stack_logic_reference.py"}],
                    "evidence": [original, evidence(ROOT / frontier["handler_file"], "下一49条原指令及未匹配规则；不把形似当正确恢复"), evidence(OUT / "frontier.json", "下轮准确输入状态和拒绝原因")],
                    "relations": [{"label": "当前阶段实际范围", "target": "logic-value-scope"}, {"label": "完整方法仍缺", "target": "core-method-gap"}, {"label": "全链路研究范围", "target": "chain-coverage"}],
                    "unknowns": ["新的64位NOT/OR、flags保存和后继规则待核验；原虚拟节填充、完整引导与metadata Reader尚未恢复。", "没有实际出刀、闪避、振刀、碰撞启用或网络裁决函数，不能从入口逻辑推出战斗窗口。", "真实游戏仍暂缓，当前没有性能收益或输入到屏幕延迟的动态证据。"]})
    (DOC / "reference/entries-core-logic.json").write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    table = "\n".join(f"| {r['step']} | {r['recipe']} | {r['input_state']['handler_rva']} | " + ("; ".join(f"{e['address_domain']}+0x{e['offset_bytes']:x} / {e['bytes']}B" for e in r["abstract_stores"]) or "游标重设，无存储") + f" | {r['output_state']['handler_rva']} |" for r in steps)
    negatives = len(v["synthetic_negative_fixtures"])
    report = f"""# 位运算、混合宽度与符号地址来源

更新于2026-10-23，第十八阶段。GameAssembly.dll SHA256={s['source']['sha256']}。原目录只读；无游戏/DLL加载、执行、仿真、注入或宿主栈读写。所有内存字样都指项目符号区间和纯数学shadow。

## 这轮恢复的具体内容

从RVA0x198a24f1继续30步，源RVA0x15451782到0x154516f2，共144字节编码流。13类规则实际出现，其中8类新增；36次符号写入为28次8B和8次4B。31个不同根中30个通过，1504个不同原指令地址核对，包含旧地址重叠和未选分支，不直接累加以前数量，也不是玩法方法数。

8类新规则为NOR64/flags、间接qword读、保存游标重设、DWORD常量、间接DWORD读、NAND32/flags、ADD32/flags和DWORD帧传送。原反汇编、项目规则代码、全量byte/DWORD/qword输入及下一状态见[可检索参考](reference/index.html#entry=logic-value-scope)与core-logic/steps.json，函数名明确属于项目研究API。

## 有来源的地址恒等式

原两个相同S+144输入分别NOT后AND，即NOR64：~(x|x)=~x。随后加64，再经相同值NOR得到~(~x+64)=x-64（modulo2^64），还原为S+80；没有给S猜测实际数值。原mov r9,[r9]读取这一符号地址，将保存游标从+136重设为+80。该状态对既有F=S-384-(S mod16)的比较差为144..159，全部16余量仍使JA taken；原RSP基准没有因此改变。

NAND32来自两个DWORD各NOT后OR，即~(a&b)的32位结果，与NOR64分开。ADD32也按32位截断，不能保留虚构高32位或沿用64位SF。逻辑运算CF/OF清零、AF未定义；结果可求值时才填SF/ZF/PF，完整flags仍未知。规范依据：[Intel SDM 2A AND Flags Affected，PDF第179页](https://cdrdv2.intel.com/v1/dl/getContent/671199)与[2B OR Flags Affected，PDF第172页](https://cdrdv2.intel.com/v1/dl/getContent/671241)。这些规范约束不是游戏运行证据。

## 字节区间与部分覆盖

旧阶段保存的是完整qword。当前原代码把DWORD常量1压到S+76，随后出现不对齐的8B读写和4B间接读取，必须按真实宽度处理。新disjoint_byte_spans_v1快照每项含bytes/value；store只修改相交区间并保留左右片段，get以extract/concat_le组合已有字节，遇空缺返回None。from_dump深拷贝恢复，避免跨阶段快照被修改。所有64位字面量保留hex字符串。

SymbolicMemory.get(offset,size=8)支持1..8字节数学读取，store(offset,size,value)仅接受本批已审查的4/8B写入；base为S/F域名而非宿主地址。原不对齐访问只证明静态地址/宽度，不证明实际页可写、alignment checking或异常兼容。

3次间接DWORD读来源为S+168、S+72、S+76；其中S+168连接原RDX push位置快照的低32位，继续保留opaque/extract。没有把它猜成某Windows加载原因或设为1。明确的常量1来自编码流的独立DWORD公式，与未知RDX值不是同一证据。

| step | 项目规则 | 原handler RVA | 符号写入宽度/域 | 下一RVA |
| --- | --- | --- | --- | --- |
{table}

## 集中核验结果

1504不同原指令地址、240相对边记录、276活跃寄存器写入范围、20段保留flags通过原位检查。全部30步原数据、位宽公式、key、来源和后继独立核对；32组数学环境按逐字节shadow重放36写入，共1152次存储检查，完整终态字节覆盖/值一致，没有调用游戏代码。

6675公式案例、3072代数案例、5184部分覆盖/跨段读取检查、{negatives}个合成拒绝fixture通过。拒绝覆盖额外活跃写入、未知内存/栈、预算截断、展示文本与原字节不符、保留flags改写和16位BSWAP未定义宽度；区间恢复的深拷贝与原地址切片重组也核验。独立DWORD公式初次常数分解发现一处少1，已按not/dec/neg/not精确修为-x-3；原逐指令投影无需变更。

```powershell
python -X utf8 tools/game-research/stack_logic_probe.py
python -X utf8 tools/game-research/validate_stack_logic.py
python -X utf8 tools/game-research/build_stack_logic_reference.py
```

默认256步、允许1..2048，当前在新规则处停止，未耗预算。summary记录源/工具/前阶段依赖，validation固定全部输出SHA和独立工具。sourceKind区分disassembly、project_source及原JSON证据，数学fixture不充当实际游戏运行证明。

## 下一状态及未恢复内容

```json
{json.dumps(frontier['state'], ensure_ascii=False, indent=2)}
```

原RVA0x198dba7c的49指令已取得：R11/R8两qword读取、各NOT后OR、结果/PUSHFQ及新DWORD变换。尚未审查其64位形状与后继，不能用NOR64/NAND32公式替代。下一步沿此固定输入及区间快照继续；恢复入口逻辑仍不等于取得元数据Reader、原生方法注册或战斗消费者。

完整引导、虚拟节、metadata Reader、出刀/闪避/振刀方法、碰撞有效窗口和服务端裁决仍未知。目标保持全链路；游戏运行仍暂缓，TN4.2便携ZIP保留原快照，没有本阶段性能收益证据。
"""
    (DOC / "core-logic.md").write_text(report, encoding="utf-8")
    print(json.dumps({"entries": len(entries), "steps": len(steps), "stores": s["abstract_stores"], "negative_fixtures": negatives, "report": str(DOC / "core-logic.md")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
