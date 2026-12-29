"""Publish fixed-version context transport evidence and the unproven frontier."""
from pathlib import Path
import hashlib
import inspect
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/game-research/core-context"
DOC = ROOT / "docs/performance"
TOOLS = Path(__file__).parent
sys.path.insert(0, str(TOOLS))
from entry_dispatch_model import first_context_transfer


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def block(value, label):
    return {"language": "json", "label": label, "sourceKind": "raw_excerpt", "content": json.dumps(value, ensure_ascii=False, indent=2)}


def assembly(report, label):
    rows = [r for b in report["graph"]["blocks"] for r in b["instructions"]]
    return {"language": "asm", "label": label, "sourceKind": "disassembly", "content": "\n".join(f"RVA {r['rva']} | file {r['file_offset']} | {r['bytes']:<24} {r['mnemonic']} {r['operands']}" for r in rows)}


def evidence(path, detail):
    return {"path": str(path.relative_to(ROOT)), "sha256": sha(path), "detail": detail}


def main():
    s, v, steps, writes, saved, frontier = [read(OUT / n) for n in ("summary.json", "validation.json", "transport-steps.json", "frame-writes.json", "saved-stack-sources.json", "frontier.json")]
    assert v["passed"] and v["validator_sha256"] == sha(TOOLS / "validate_core_context.py")
    assert v["independent_pe_reader_sha256"] == sha(TOOLS / "validate_core_static.py")
    assert s["probe_sha256"] == sha(TOOLS / "context_transport_probe.py")
    for expected in s["helper_hashes"] + s["dependencies"]:
        assert sha(ROOT / expected["path"]) == expected["sha256"]
    for path, expected in v["outputs_sha256"].items():
        assert sha(ROOT / path) == expected
    handler_paths = sorted({row["handler_file"] for row in steps} | {frontier["handler_file"]})
    handlers = [read(ROOT / p) for p in handler_paths]
    source = {**s["source"], "detail": "固定主GameAssembly只读；原字节、指令、栈源和逐宽代数核验，无加载/执行/仿真。"}
    common = {"module": "核心上下文传送", "sources": [{"title": "入口上下文传送与静态边界报告", "url": "../core-context.md"}]}
    overview = {k: val for k, val in s.items() if k not in ("helper_hashes", "dependencies")}
    checks = {k: val for k, val in v.items() if k != "outputs_sha256"}
    entries = [{**common, "id": "core-context-scope", "title": "主入口新增18次传送：19个8字节栈源已定位，核心玩法仍未恢复", "kind": "research_map", "status": "observed",
                "summary": "从上一阶段RVA0x1988dfcf继续，新增18次文件字节传送投影，连同原先一次共19次；17项callee保存值和入口call返回地址/种子均有来源。12个不同handler根包含11个符合已审查规则的根和1个条件分支边界，本批核对675个不同原指令地址。这里的handler是研究定位名，不是原游戏函数符号。",
                "code": [block(overview, "本阶段实际指纹、已建模范围、19个目标槽和停止状态"), block(checks, "675原指令、42相对边、108活跃写入范围、6400宽度案例与15拒绝fixture")],
                "evidence": [source, evidence(OUT / "summary.json", "全部输入、方法、字节范围、计数与限制"), evidence(OUT / "validation.json", "独立原PE/原字节/分支及公式检查；合成fixture独立标记")],
                "relations": [{"label": "规则与完整原指令", "target": "core-context-recipe"}, {"label": "19个源到帧槽", "target": "core-context-frame-map"}, {"label": "下一条件分支边界", "target": "core-context-frontier"}, {"label": "上一阶段入口推导", "target": "core-entry-dispatch"}],
                "unknowns": ["675是本批不同原指令地址，包含上一阶段地址重叠，不能直接加到1130得到累积覆盖数。", "传送是在文件字节不变、标准重定位及指令正常完成前提下的静态推导，没有运行时到达/平台防护兼容证据。", "未恢复元数据Reader、原方法注册、出刀/闪避/振刀方法或有效窗口。"]}]
    recipe_blocks = [{"language": "python", "label": "实际项目规则识别器；匹配关键指令、部分寄存器写入和显式内存，遇未知拒绝", "sourceKind": "project_source", "content": (TOOLS / "context_transport_model.py").read_text(encoding="utf-8")},
                     {"language": "python", "label": "复用上一阶段公式；stored_symbol的旧专用标签在本批probe中按真实源覆盖", "sourceKind": "project_source", "content": inspect.getsource(first_context_transfer)},
                     {"language": "python", "label": "完整项目离线推导程序；只读文件，不执行游戏指令", "sourceKind": "project_source", "content": (TOOLS / "context_transport_probe.py").read_text(encoding="utf-8")},
                     block(steps, "18步全部输入byte/DWORD原位、rolling key、偏移、写入和后继状态")]
    recipe_blocks.extend(assembly(h, "完整原指令：handler根" + h["root_rva"] + "；" + h["recognition"]["dispatch_form"]) for h in handlers if h["recognition"]["supported"])
    entries.append({**common, "id": "core-context-recipe", "title": "context_qword_transport_v1：byte解槽、DWORD解后继与两种分发形式", "kind": "algorithm_reconstruction", "status": "inferred",
                    "signature": "context_transport_model.recognize_transport(graph) — 项目静态规则识别器，非原游戏API/通用VM解释器",
                    "summary": "仅当单条直接跳转链、全部关键指令、9段活跃寄存器写入和5处显式内存操作一致时套用规则。byte经8位xor/ror/xor/rol/add解出字节偏移；DWORD经32位xor/not/add/bswap/not解出有符号后继，push/xor/pop更新整数key。终点支持jmp rsi及push rsi;ret的栈值代数形式；未知内存、额外栈动作和条件边均拒绝。",
                    "code": recipe_blocks, "evidence": [source, evidence(TOOLS / "context_transport_model.py", "固定规则与显式内存/寄存器/栈约束，不解释死值指令"), evidence(OUT / "transport-steps.json", "全部18步原位与结果"), evidence(OUT / "validation.json", "6400个8/32位和有符号边界案例；15个拒绝fixture")],
                    "relations": [{"label": "源值与槽位", "target": "core-context-frame-map"}, {"label": "原入口规则前提", "target": "core-entry-dispatch"}, {"label": "拒绝扩推的下一段", "target": "core-context-frontier"}],
                    "unknowns": ["没有执行或仿真x64/DLL；死寄存器值、未保留flags和其他寄存器状态不补造。", "push/ret只确认普通栈代数的目标与净栈变化0，没有证明运行时shadow stack/CET或实际变体选择兼容。", "除法等可能异常的未建模运算拒绝；允许的死值计算仍以前后指令正常完成为前提，不能宣称运行可达。"]})
    entries.append({**common, "id": "core-context-frame-map", "title": "19个源→scratch字节槽：17次保存、返回地址和入口种子", "kind": "data_structure", "status": "inferred",
                    "signature": "saved_stack_offset / frame_write.offset: byte；单次mov qword写入8 bytes；snapshot仅表示该push位置的值",
                    "summary": "17项callee保存按后进先出进入0x40等19个互不重叠8字节槽；源偏移+136为入口call的返回地址，preferred VA0x192409e6b加加载delta，写到0x98；+144为sign-extended imm32种子0x55492443，写到0xb8。没有把16个寄存器/flags快照当作未修改的初始寄存器，也没有把scratch槽编号命名为玩法变量。",
                    "code": [block(saved, "全部19个源：原push/call指令，符号快照与已支持的两个入口值"), block(writes, "全部19个写入：byte偏移、8B宽度、来源与先前重叠检查")],
                    "evidence": [source, evidence(OUT / "saved-stack-sources.json", "17次callee push与entry call/push的独立栈推导"), evidence(OUT / "frame-writes.json", "全部槽位、单位与重叠检查")],
                    "relations": [{"label": "逐步解码和原位", "target": "core-context-recipe"}, {"label": "剩余条件分支", "target": "core-context-frontier"}],
                    "unknowns": ["除了relocated zero、返回地址表达式和入口种子，其余源是各push时刻的符号快照，数值未知。", "保存区r9和scratch帧rsp是不同地址基准；没有host内存读取、真实栈写入或运行时对象类型恢复。", "19个槽仅是本固定引导路径的数据布局，不是原VM全量寄存器布局、业务字段或游戏窗口。"]})
    unresolved = read(ROOT / frontier["handler_file"])
    entries.append({**common, "id": "core-context-frontier", "title": "下一边界RVA0x19849521：64位字读取、保存区写回与条件搬移路径", "kind": "research_gap", "status": "unknown",
                    "summary": "新地址原字节包含r10减8/读qword、64位变换、r9减8/写qword、另一组32位后继变换；随后比较r9与rsp+0x140并有ja，两侧含push/ret或rep movsb搬移路径。规则识别器因条件边拒绝本段，未沿两侧假定执行，也未将后续qword解释成密钥、函数地址或玩法数据。",
                    "code": [block(frontier, "已固定的输入状态和明确拒绝原因"), assembly(unresolved, "完整未建模静态候选图；分支两侧按块收集，不是实际执行顺序"),
                             block({"blocks": [{"rva": b["rva"], "stop": b["stop"]} for b in unresolved["graph"]["blocks"]], "edges": unresolved["graph"]["edges"], "truncated": unresolved["graph"]["truncated"]}, "分支地址候选与原位停止原因；没有执行rep movsb"),
                             {"language": "powershell", "label": "完整模块复现；默认最多64次传送，遇未知立即停止", "sourceKind": "project_source", "content": "python -X utf8 tools/game-research/context_transport_probe.py\npython -X utf8 tools/game-research/validate_core_context.py\npython -X utf8 tools/game-research/build_core_context_reference.py"}],
                    "evidence": [source, evidence(ROOT / frontier["handler_file"], "条件分支两侧的实际原字节与边，不代替执行/分支证明"), evidence(OUT / "frontier.json", "后续模型的固定入口状态")],
                    "relations": [{"label": "已支持的上一类规则", "target": "core-context-recipe"}, {"label": "核心方法缺口", "target": "core-method-gap"}, {"label": "全链路范围", "target": "chain-coverage"}],
                    "unknowns": ["新64位/32位规则、r9与scratch相对范围/对齐、比较的flags及分支是否可排除，尚需单独的数据流审查。", "分支内rep movsb需要按源/目标/计数和保存恢复验证，不从可解码字节推为实际搬移。", "完整保护引导、虚拟节填充、元数据Reader与玩法消费者仍未知；本轮不提供任何振刀/无敌窗口或性能增益。"]})
    (DOC / "reference/entries-core-context.json").write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    rows = "\n".join(f"| +0x{r['saved_stack_offset']:02x} | {r['value_symbol']} | +0x{r['offset']:02x} | 8 |" for r in writes)
    report = f"""# 入口上下文传送与静态边界

更新于2026-10-23，第十六阶段。原GameAssembly.dll SHA256={s['source']['sha256']}。本批只读原始文件，以明确指令与数据流进行常量投影；没有加载、执行、仿真DLL，没有游戏运行或注入。

## 实际推进

从上一阶段的RVA0x1988dfcf、r10源位置0x1545193b、整数key0x195499c38、保存栈游标+8继续，新增18次传送。连同原先一次，共19个8字节源进入scratch槽。12个不同handler根中11个符合已审查规则，1个有条件分支而停止。本批675个不同原指令地址包含旧地址重叠，不能直接与上一阶段1130相加，也不能当作675个函数或恢复玩法方法。

“handler”“context_qword_transport_v1”和项目Python函数名均为研究命名；原游戏符号和VM类型尚未恢复。原反汇编、项目代码与JSON证据在[离线开发参考](reference/index.html#entry=core-context-scope)分别标注。

## 精确规则与约束

每步从r9指向位置取8字节，游标增加8；r10先减1取byte，经DL/DIL的8位xor、ror1、xor0xe、rol1、add0xef得目标帧字节偏移，DIL再xor该偏移。随后r10减4取DWORD，经xor EDI、not、add0x0bcb4cf8、bswap、not，按有符号32位扩展后加到RSI；push RDI/xor DWORD[rsp]/pop RDI更新rolling key。

只有全部关键指令、单条直接跳转链、9段活跃寄存器写入范围、5处显式内存与成对栈操作匹配时才套用公式。部分寄存器写入按整个寄存器族守卫，未建模内存、额外栈动作、条件边、潜在除法异常等会拒绝。死值计算不求值，未知寄存器/flags不伪造。

原字节有jmp rsi及push rsi;ret两种终点；后者只证明普通栈值代数中的目标和净SP变化0，不证明实际平台shadow stack/CET或变体选择兼容。所有投影以指令正常完成、原代码/数据未被其他运行路径改写为前提，不构成实际可达证明。

## 全部源与槽位

保存栈基准r9与scratch帧基准rsp分开。偏移单位均为byte，写入宽度均为8 bytes；19槽全在分配的0x180范围内，互不重叠。snapshot标识该push位置的值，不表示它等于入口初始寄存器。

| 保存栈源偏移 | 来源符号 | scratch偏移 | 字节数 |
| --- | --- | --- | --- |
{rows}

前17项是callee实际push，保存栈+136恰好回到callee入口SP处，是entry call返回地址：RVA0x12409e6b，preferred VA0x192409e6b加加载delta，进入scratch+0x98。+144对应entry push imm32，经有符号扩展的种子0x55492443，进入scratch+0xb8。没有读取宿主内存或执行真实栈写入。

## 集中核验

从原DOS/PE/节字段独立读取布局，核对675个不同指令地址的RVA/file/VA/原字节与重新解码，42条相对转移边和108段活跃写入范围通过。18步byte/DWORD位置、原值、宽度溢出、key、后继与源值/槽位全部独立公式核对；6400个合成宽度案例覆盖byte、32位有符号边界和高位key。15个合成拒绝fixture覆盖8个活跃寄存器族的额外写入、未知内存、额外push、除法、预算截断、条件边、原字节与展示文本不符及缺少变换。

合成fixture不是游戏样本；原位核验也不是游戏运行验收。实际产物在artifacts/game-research/core-context，validation.json保存工具和所有输出SHA，summary.json保存原文件与前一阶段依赖SHA。

```powershell
python -X utf8 tools/game-research/context_transport_probe.py
python -X utf8 tools/game-research/validate_core_context.py
python -X utf8 tools/game-research/build_core_context_reference.py
```

## 停止点与下一步

```json
{json.dumps(frontier, ensure_ascii=False, indent=2)}
```

RVA0x19849521原字节已取得：下一段有64位源读取/变换、保存区写回和不同的32位后继变换，之后比较r9与rsp+0x140并出现ja；两侧包含push/ret或rep movsb及保存/恢复路径。静态候选图保存两侧原字节，排列不是执行顺序。识别器因条件边拒绝，不猜分支成立，也不将读出的qword命名为方法地址/密钥。

下一模块应先证明64位变换及保存区/帧地址范围、比较flags和路径选择，再考虑后继。完整加载/虚拟节填充、元数据Reader、方法注册与出刀/闪避/振刀消费者仍未恢复；没有服务端源码、判定窗口或性能收益证据。全链路目标继续，游戏运行仍暂缓，TN4.2便携ZIP保留原交付快照。
"""
    (DOC / "core-context.md").write_text(report, encoding="utf-8")
    print(json.dumps({"entries": len(entries), "source": s["source"], "frame_writes": len(writes), "validator_passed": True}, ensure_ascii=False))


if __name__ == "__main__":
    main()
