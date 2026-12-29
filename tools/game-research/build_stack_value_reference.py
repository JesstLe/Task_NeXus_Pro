"""Publish guarded stack-value rules, original bytes, state and open frontier."""
from pathlib import Path
import hashlib
import inspect
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/game-research"
OUT, DOC, TOOLS = ART / "core-stack", ROOT / "docs/performance", Path(__file__).parent
sys.path.insert(0, str(TOOLS))
from stack_value_model import frame_guard, symbolic_add64


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def block(value, label):
    return {"language": "json", "label": label, "sourceKind": "raw_excerpt", "content": json.dumps(value, ensure_ascii=False, indent=2)}


def evidence(path, detail):
    return {"path": str(path.relative_to(ROOT)), "sha256": sha(path), "detail": detail}


def assembly(rows, label):
    return {"language": "asm", "label": label, "sourceKind": "disassembly", "content": "\n".join(f"RVA {r['rva']} | file {r['file_offset']} | {r['bytes']:<24} {r['mnemonic']} {r['operands']}" for r in rows)}


def main():
    s, v, steps, initial, memory, frontier = [read(OUT / n) for n in ("summary.json", "validation.json", "steps.json", "initial-state.json", "final-memory.json", "frontier.json")]
    assert v["passed"] and v["validator_sha256"] == sha(TOOLS / "validate_stack_values.py")
    assert s["probe_sha256"] == sha(TOOLS / "stack_value_probe.py")
    for f in s["helper_hashes"] + s["dependencies"] + v["independent_helpers"]:
        assert sha(ROOT / f["path"]) == f["sha256"]
    for name, expected in v["outputs_sha256"].items():
        assert sha(ROOT / name) == expected
    reports = {p: read(ROOT / p) for p in sorted({r["handler_file"] for r in steps} | {frontier["handler_file"]})}
    source = {**s["source"], "detail": "固定原GameAssembly只读；指令/数据/地址域核验，无加载、执行、仿真或宿主栈访问。"}
    common = {"module": "栈值规则与分支证明", "sources": [{"title": "栈值、地址来源与条件分支报告", "url": "../core-stack.md"},
              {"title": "59步完整源字节、地址、key、覆盖和前后状态JSON", "url": "../../../artifacts/game-research/core-stack/steps.json"},
              {"title": "集中核验、工具和全部输出SHA", "url": "../../../artifacts/game-research/core-stack/validation.json"}]}
    timeline = [{"step": r["step"], "recipe": r["recipe"], "handler_rva": r["input_state"]["handler_rva"],
                 "stores": [{"base": e["address_domain"], "offset_bytes": e["offset_bytes"], "bytes": e["bytes"], "symbol": e["value"]["symbol"]} for e in r["abstract_stores"]],
                 "next_target_rva": r["output_state"]["handler_rva"]} for r in steps]
    counts = {k: val for k, val in s.items() if k not in ("helper_hashes", "dependencies")}
    checks = {k: val for k, val in v.items() if k != "outputs_sha256"}
    entries = [{**common, "id": "stack-value-scope", "title": "主入口继续59步：6类规则、69次符号写入及28次条件证明", "kind": "research_map", "status": "observed",
                "summary": "从上一阶段0x19849521推进351字节编码流，59步由11次常量、9次帧取值、10次加法/flags、18次原上下文传送、8次游标传送与3次间接写入组成。53个不同根中52个得到规则，下一根仍未解释；本批2748个不同原指令地址核对。步骤/根/指令均不等于玩法函数恢复数。",
                "code": [block(counts, "本阶段实际源、范围、规则计数和停止点"), block(timeline, "全部59步地址、符号写入与后继；未将handler命名为原函数"), block(checks, "原字节/相对边/活跃写入/flags、分支、公式和拒绝案例")],
                "evidence": [source, evidence(OUT / "summary.json", "工具、依赖、原始源和真实推进范围"), evidence(OUT / "validation.json", "集中独立原位与公式/地址核验")],
                "relations": [{"label": "分支证明的前提", "target": "stack-frame-guard"}, {"label": "完整项目规则与原指令", "target": "stack-value-recipes"}, {"label": "符号值和间接写入", "target": "stack-memory-provenance"}, {"label": "新的原位边界", "target": "stack-value-frontier"}, {"label": "上一阶段19项传送", "target": "core-context-scope"}],
                "unknowns": ["2748是本批不同指令地址，包含旧地址与未选分支候选，不能与此前数量直接累加。", "所有规则均为固定文件版本的静态投影，依赖正常完成、未改写字节和有效不回绕栈；没有实际运行可达证明。", "仍无完整保护引导、元数据Reader、原生方法注册、玩法方法或有效战斗窗口。"]}]
    first = reports[steps[0]["handler_file"]]
    proof = first["recognition"]
    graph = first["graph"]
    common_branch = [r for b in graph["blocks"] if b["rva"] in ("0x198a05ba", "0x198a0f92", "0x198c3d67") for r in b["instructions"]]
    unselected = [r for b in graph["blocks"] if int(b["rva"], 16) in {0x198a0f98, 0x1982a0e1, 0x1984e4d7, 0x19891171, 0x1988a7fd, 0x1988e9dd, 0x197d2346} for r in b["instructions"]]
    conditions = [{"step": r["step"], "handler_rva": r["input_state"]["handler_rva"], "proof": r["conditional_proof"]} for r in steps if r["conditional_proof"]]
    entries.append({**common, "id": "stack-frame-guard", "title": "r9 > rsp+0x140：不假定ABI对齐，逐16余量证明28次JA", "kind": "algorithm_reconstruction", "status": "inferred",
                    "signature": "S=保存栈起点；F=align_down(S-384,16)；r9=S+offset；比较差=offset+64+(S mod16)",
                    "summary": "原入口mov r9,rsp、sub rsp,0x180、and rsp,-16以及后续受守卫的平衡栈操作确定地址关系。28次分支的16种余量差均大于0，CMP到JA之间无flags写入，故在有效不回绕栈模型中CF=ZF=0、走taken候选。搬移路径仍保留原指令，但未被执行或套用。",
                    "code": [{"language": "python", "label": "项目地址差模型；不读取真实栈地址，不假定S mod16固定", "sourceKind": "project_source", "content": inspect.getsource(frame_guard)},
                             assembly(common_branch, "原共同比较、条件跳转与push/ret尾部"), block(v["bootstrap_frame_contract_writes"], "入口保存基准至第一跳的所有r9/rsp写入，包含key临时push/pop"),
                             block(conditions, "全部28次分支，448个余量差及前提"), block(v["guard_boundary_cases"], "临界-64不能全余量证明、-63可以；不同分配契约拒绝"),
                             assembly(unselected, "原未选择搬移分支：候选地址顺序，不是实际执行轨迹；rep movsb未执行")],
                    "evidence": [source, evidence(OUT / "steps.json", "逐次条件前提与16余量差"), evidence(OUT / "validation.json", "入口frame契约、flags保持与1344个独立地址/CF/ZF样例")],
                    "relations": [{"label": "依赖此证明的规则", "target": "stack-value-recipes"}, {"label": "地址与符号来源", "target": "stack-memory-provenance"}, {"label": "未通过的下一规则", "target": "stack-value-frontier"}],
                    "unknowns": ["结论限定当前28处状态；offset=-64含相等余量，不可推广为所有未来JA都taken。", "没有证明非标准/回绕地址、其他scratch分配、实际内存可写性或push/ret平台防护兼容。", "未选rep movsb图是原位内容，不能称作实际搬移、虚拟节恢复或元数据Reader。"]})
    code = [{"language": "python", "label": "完整项目固定规则/位宽公式/符号加法；不是原游戏源码或通用指令解释器", "sourceKind": "project_source", "content": (TOOLS / "stack_value_model.py").read_text(encoding="utf-8")},
            {"language": "python", "label": "完整项目只读推导程序；间接写入只修改字典，不访问宿主内存", "sourceKind": "project_source", "content": (TOOLS / "stack_value_probe.py").read_text(encoding="utf-8")}]
    for report in reports.values():
        p = report["recognition"]
        if not p:
            continue
        selected = set(p.get("selected_candidate_block_rvas", [b["rva"] for b in report["graph"]["blocks"]]))
        rows = [r for b in report["graph"]["blocks"] if b["rva"] in selected for r in b["instructions"]]
        code.append(assembly(rows, f"原handler根{report['root_rva']}，{p['recipe']}；只有已证明taken时才选择该分支"))
    entries.append({**common, "id": "stack-value-recipes", "title": "6类已审查规则：常量、帧、加法/flags、游标、间接写入与原上下文传送", "kind": "algorithm_reconstruction", "status": "inferred",
                    "signature": "stack_value_model.recognize_value / fold_value；context_transport_model.recognize_transport — 全为项目研究命名",
                    "summary": "新增5类规则并复用原上下文传送，共59步。只在关键指令、单路径、部分寄存器写入、指定内存与栈作用完全匹配时折叠byte/DWORD/qword，原flags快照需证明ADD到PUSHFQ之间无flag改写。未知寄存器保持符号；额外写入、内存、push、改flag或文本/字节不符均拒绝。",
                    "code": code, "evidence": [source, evidence(TOOLS / "stack_value_model.py", "明确规则、位宽、候选路径和符号值，非VM全语义"), evidence(OUT / "steps.json", "全部byte/DWORD/qword原位和前后状态"), evidence(OUT / "validation.json", "9504独立公式案例与29个合成拒绝fixture；实际59步单独核验")],
                    "relations": [{"label": "条件分支证明", "target": "stack-frame-guard"}, {"label": "3次实际间接目标的符号证明", "target": "stack-memory-provenance"}, {"label": "原传送完整规则", "target": "core-context-recipe"}, {"label": "未建模的新运算", "target": "stack-value-frontier"}],
                    "unknowns": ["规则只覆盖本批出现且审查通过的字节形状，不是任意VM字节码或完整初始化逻辑。", "所谓运行状态是项目符号映射；没有游戏进程、宿主内存、实际ASLR加载或原指令执行/仿真。", "源字节和正常完成仍是前提；没有因噪声可省略就断言实际路径可达。"]})
    stores = [{"step": r["step"], "stores": r["abstract_stores"]} for r in steps]
    entries.append({**common, "id": "stack-memory-provenance", "title": "69次符号写入与3个间接目标：S+0xa0/0xa8/0xb0", "kind": "data_structure", "status": "inferred",
                    "signature": "scratch_base=F；saved_stack_base=S；offset_bytes单位byte，单次qword宽度8；rolling_key_hex为整数",
                    "summary": "11个常量包括0、8、16、24、-32与64。加零保留未知加载delta；S+offset加固定有符号64位常量保留地址来源。3处ss:[rcx]目标可追到S+160/168/176，分别写入已保存的RCX/RDX/R8位置快照；完整flags、实际宿主地址和ABI用途仍未知。原位前缀36保留，采用普通64位平坦SS前提。",
                    "code": [{"language": "python", "label": "项目符号加法：只求值明确字面量或地址/常量，不猜快照数值", "sourceKind": "project_source", "content": inspect.getsource(symbolic_add64)},
                             block(v["indirect_stack_destinations"], "3个由地址来源证实的相对目标与值快照"), block(stores, "全部69次写入、覆盖前值和地址证明；仅字典状态"), block(memory, "最终两地址域的符号映射；初始快照另存initial-state.json"), block(s["architecture_reference"], "固定Intel手册版本/章节与普通64位地址前提；不是游戏动态证明")],
                    "evidence": [source, evidence(OUT / "initial-state.json", "深拷贝的初始状态，不与后续字典修改混淆"), evidence(OUT / "final-memory.json", "最终符号值和地址来源"), evidence(OUT / "steps.json", "每次覆盖、flags保留和间接目标证明")],
                    "relations": [{"label": "地址分离前提", "target": "stack-frame-guard"}, {"label": "原规则及反汇编", "target": "stack-value-recipes"}, {"label": "初始19源", "target": "core-context-frame-map"}],
                    "sources": common["sources"] + [{"title": "Intel SDM Volume1，3.4.2.1与64位SS规则（固定2022版）", "url": s["architecture_reference"]["url"]}],
                    "unknowns": ["保存快照名称是push位置的来源，不证明该值是未改写的入口参数；3目标不命名为具体ABI/方法参数。", "PUSHFQ保存的完整word未知，仅在加零时记录CF/OF/AF为0；其他位和不确定算术结果保持符号。", "SS地址模型仅普通64位平坦模式，未观察本机游戏实际模式、栈值或其他地址mask机制。"]})
    unresolved = reports[frontier["handler_file"]]
    entries.append({**common, "id": "stack-value-frontier", "title": "下一原位0x198a24f1：两个NOT后AND及新的flags/后继规则", "kind": "research_gap", "status": "unknown",
                    "summary": "59步后已知源RVA0x15451782、整数key0xfffffffe954028ee、保存栈游标+120，目标RVA0x198a24f1。原代码读两项qword，分别NOT后AND，保存结果与PUSHFQ，随后采用另一组DWORD变换。现有6规则均不匹配；下一模块需审查新位运算、flags与后继，不能按相似ADD规则套算。",
                    "code": [block(frontier, "固定下一输入状态和逐规则拒绝原因；64位key仅hex字符串，不是可读地址"),
                             assembly([i for b in unresolved["graph"]["blocks"] for i in b["instructions"]], "下一根完整原字节；保留NOT/AND、flags存储和新DWORD变换"),
                             {"language": "powershell", "label": "模块复现；最多128步，遇未知立即停止", "sourceKind": "project_source", "content": "python -X utf8 tools/game-research/stack_value_probe.py\npython -X utf8 tools/game-research/validate_stack_values.py\npython -X utf8 tools/game-research/build_stack_value_reference.py"}],
                    "evidence": [source, evidence(ROOT / frontier["handler_file"], "未建模新根的完整原图与拒绝记录"), evidence(OUT / "frontier.json", "后续分析的准确输入状态")],
                    "relations": [{"label": "已审查59步", "target": "stack-value-scope"}, {"label": "核心方法仍缺", "target": "core-method-gap"}, {"label": "全链路真实范围", "target": "chain-coverage"}],
                    "unknowns": ["新位运算对应原VM操作/名称、flags细节与新DWORD后继规则尚未模型化。", "未找到原虚拟节填充、完整引导、metadata Reader、注册表或玩法消费者；59步不等于恢复攻击/闪避/振刀。", "游戏运行和性能收益仍暂缓，没有命中/振刀/无敌有效窗口或服务端裁决实现。"]})
    (DOC / "reference/entries-core-stack.json").write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    negatives = len(v["synthetic_negative_recognition_fixtures"])
    table = "\n".join(f"| {r['step']} | {r['recipe']} | {r['input_state']['handler_rva']} | " + "; ".join(f"{e['address_domain']}+0x{e['offset_bytes']:x}={e['value']['symbol']}" for e in r['abstract_stores']) + f" | {r['output_state']['handler_rva']} |" for r in steps)
    report = f"""# 栈值规则、地址来源与条件分支

更新于2026-10-23，第十七阶段。原GameAssembly.dll SHA256={s['source']['sha256']}。原文件只读；没有游戏/DLL加载、执行、仿真、注入或宿主栈读取/写入。

## 实际推进范围

从RVA0x19849521的既有状态继续59步，编码源从RVA0x154518e1推进到0x15451782，共351字节。11次常量、9次scratch取值、10次64位加法/flags、18次原上下文传送、8次保存游标传送、3次间接写入，共69次项目符号状态写入。53个不同handler根中52个规则通过，下一根拒绝；本批2748个不同原指令地址包含旧地址与未选择分支，不直接累加此前数字。

handler与各规则名都是研究命名，不是原游戏函数符号。步骤、地址与指令数不等于业务方法恢复数。完整原字节、项目代码、source/file/RVA和逐步输入保存在artifacts/game-research/core-stack及[可检索参考](reference/index.html#entry=stack-value-scope)。

## 条件分支的地址证明

令S为mov r9,rsp时保存栈基准；原入口sub rsp,0x180和and rsp,-16确定F=S-384-(S mod16)。独立检查从基准捕获到第一分发的所有r9/rsp写入，除了分配/对齐及成对key push/pop没有其他写入；前一阶段19次传送也保持平衡。

后续push令r9=S+offset，比较r9与F+320。相减为offset+64+(S mod16)，不需要假定ABI或S的固定对齐。在当前28次状态，全部16余量差都严格正，原CMP到JA无flags写入，因此在正常、不回绕栈地址前提下CF=ZF=0，走taken候选。独立取3组高位地址×16余量×28次，共1344样例复核差值和CF/ZF。边界offset=-64不能在全部余量证明，-63可以；不把当前结论推广到任意后续状态。

原rep movsb备用路径完整保留，但没有执行或假定发生搬移。实际内存可写性、正常指令完成、平台push/ret防护兼容及游戏真实到达仍没有动态证据。

## 六类明确规则

1. constant_qword_push_v1：编码流减8读qword，经64位xor/rol/neg/dec/neg/bswap/ror得到常量并更新整数key；保存栈减8写值，再用原DWORD变换解后继。11次常量为0、8、8、8、16、8、24、0xffffffffffffffe0（有符号-32）、64、8、16。
2. frame_qword_push_v1：byte经CL/DIL和8位变换解帧偏移，从F+offset取完整已知符号qword并压入保存区；未知或部分覆盖的帧源不会伪造值。
3. stack_add64_flags_v1：读取r9和r9+8的两个qword，64位相加，结果写回+8；ADD到PUSHFQ无flags覆写，flags word写回r9。完整flags未知，加零时只记录CF/OF/AF为0。
4. saved_cursor_push_v1：复制旧r9，r9减8后压入带来源的S+offset表达式，再解DWORD后继。
5. stack_indirect_qword_store_v1：读r9的地址和r9+8的值，r9增加16，写ss:[rcx]。只有地址能追到S+对齐offset且与scratch区分离时才建立项目字典写入；不访问宿主内存。
6. context_qword_transport_v1：复用上一阶段审查的byte解槽/DWORD解后继，保存区游标增加8，写scratch；区间覆盖会使旧完整源失效。

每类关键指令、部分寄存器写入、指定内存及栈作用均守卫，不执行死值运算。额外memory/stack、活跃写入、flag改写和字节/文本不符拒绝。原反汇编与项目Python分别标记disassembly/project_source，不冒充原C#源码或任意VM解释器。

## 地址与值的来源

S和F两个地址域独立；帧offset单位byte，写入qword为8 bytes。x+0保留未知快照/加载delta，只有两项字面量或已知S+offset加固定64位常量才求值；其他加法保留表达式，RFLAGS不补成常数。初始状态深拷贝保存，避免被后续符号字典修改污染。

3次间接目标分别是S+160/168/176，写入来自原push位置的RCX/RDX/R8快照。没有将它们命名为原ABI参数或业务变量。原ss:前缀36保留；普通64位平坦SS地址前提参照固定[Intel SDM Volume1 253665-078US，3.4.2.1](https://cdrdv2-public.intel.com/671436/253665-sdm-vol-1.pdf)，不宣称此2022版是最新手册，也不据此断言游戏实际CPU/特殊地址mask模式。

| step | 项目规则 | 原handler RVA | 符号写入（byte偏移） | 下一RVA |
| --- | --- | --- | --- | --- |
{table}

## 集中核验

2748个不同原指令地址的VA/RVA/file/原字节及重新解码、467条相对边记录（含未选分支候选）、477段活跃寄存器写入、38段保留flags范围通过。59步全部源byte/DWORD/qword原位、公式、key、地址、覆盖及最终状态独立重建，69次符号写入闭合。

9504项独立公式案例以不同分解核对位宽、符号扩展、最高位key和字节顺序；{negatives}个合成拒绝fixture覆盖额外活跃写入、未知内存/栈、截断、原字节与文本不符及保留flags被改。7项临界offset、不同frame契约、符号加零、地址加正/负常量、字面量回绕和未知表达式另核验。合成fixture与地址样例不是游戏运行证据。

```powershell
python -X utf8 tools/game-research/stack_value_probe.py
python -X utf8 tools/game-research/validate_stack_values.py
python -X utf8 tools/game-research/build_stack_value_reference.py
```

默认最多128步、允许1..1024，当前因新规则拒绝停止而非预算。validation.json固定所有输出SHA和独立工具版本，summary.json固定原源、前一阶段依赖与规则工具版本。

## 下一边界与未完成内容

```json
{json.dumps(frontier['state'], ensure_ascii=False, indent=2)}
```

下一RVA0x198a24f1的46条原指令已取得，包含两项qword各NOT后AND、结果/PUSHFQ保存和新的DWORD后继变换。现有规则拒绝，不能按ADD形似套算；下一模块应逐宽度、flags和活跃写入审查新运算及后继。

完整引导、原虚拟节内容、元数据Reader、方法注册、玩法消费者、实际出刀/闪避/振刀窗口和联网裁决仍未恢复，没有性能收益证据。全链路目标继续；真实游戏仍暂缓，TN4.2便携ZIP维持既有交付快照。
"""
    (DOC / "core-stack.md").write_text(report, encoding="utf-8")
    print(json.dumps({"entries": len(entries), "steps": len(steps), "stores": v["abstract_qword_stores"], "negative_fixtures": negatives, "report": str(DOC / "core-stack.md")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
