"""Publish conditional continuations and two distinct register-layout contracts."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
OUT = ROOT / "artifacts/game-research/core-branches"
DOC = ROOT / "docs/performance"


def read(p):
    return json.loads(p.read_text(encoding="utf-8"))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def block(v, label):
    return {"language": "json", "label": label, "sourceKind": "raw_excerpt", "content": json.dumps(v, ensure_ascii=False, indent=2)}


def source(name, label):
    return {"language": "python", "label": label, "sourceKind": "project_source", "content": (TOOLS / name).read_text(encoding="utf-8")}


def evidence(p, detail):
    return {"path": str(p.relative_to(ROOT)), "sha256": sha(p), "detail": detail}


def assembly(rows, label):
    return {"language": "asm", "label": label, "sourceKind": "disassembly", "content": "\n".join(f"RVA {r['rva']} | file {r['file_offset']} | {r['bytes']:<24} {r['mnemonic']} {r['operands']}" for r in rows)}


def relation(label, target):
    return {"label": label, "target": target}


def main():
    s, v = read(OUT / "summary.json"), read(OUT / "validation.json")
    assert v["passed"] and v["validator_sha256"] == sha(TOOLS / "validate_branch_streams.py")
    for item in s["helper_hashes"]+s["dependencies"]+v["independent_helpers"]:
        assert sha(ROOT / item["path"]) == item["sha256"]
    for path, expected in v["outputs_sha256"].items():
        assert sha(ROOT / path) == expected
    cases = [read(ROOT / m["path"]) for m in s["cases"]]
    examples = [next(c for c in cases if c["boolean_value"] == b and c["S_mod16"] == 0) for b in (0, 1)]
    common = {"module": "条件源流与寄存器布局", "sources": [{"title": "32条件后继与新布局报告", "url": "../core-branches.md"},
        {"title": "32情况完整文件与SHA", "url": "../../../artifacts/game-research/core-branches/summary.json"},
        {"title": "原位、条件收窄、独立字节与布局核验", "url": "../../../artifacts/game-research/core-branches/validation.json"}]}
    original = {**s["source"], "detail": "固定GameAssembly.dll只读原字节；未执行/加载/仿真DLL，不访问宿主栈。"}
    counts = {k: val for k, val in s.items() if k not in ("cases", "helper_hashes", "dependencies")}
    validation = {k: val for k, val in v.items() if k not in ("outputs_sha256", "independent_helpers")}
    entries = [{**common, "id": "branches-scope", "title": "两类X×16余数各续44步：形成两套不同源流寄存器布局", "kind": "research_map", "status": "observed",
        "summary": "32种条件情况各44步，共1408个条件步骤实例；每条含21次qword传送、21次frame push、1次常量和1次ADD。28个到达根含两个布局切换根；1646不同指令含下一原位候选及旧重叠，不是1408个函数或帧数。",
        "code": [block(counts, "每条路径的显式上限、实际根/地址范围与下一原图"), block(validation, "独立原位、条件位、字节读写和新布局公式核验")],
        "evidence": [original, evidence(OUT / "summary.json", "所有32路径和逐步原JSON"), evidence(OUT / "validation.json", "所有输出SHA与独立检查")],
        "relations": [relation("只收窄已知位", "branches-bit-constraints"), relation("44步原代码和来源", "branches-context-transport"), relation("新的寄存器布局", "branches-layout-switch"), relation("下一两套契约", "branches-next-layouts"), relation("前一32后继", "geometry-next-cases")],
        "unknowns": ["1408只属条件实例，控制流实际可达与玩法含义未动态证明。", "完整引导、元数据Reader、方法注册及玩法函数/窗口仍缺，目标保持进行中。"]}]
    entries.append({**common, "id": "branches-bit-constraints", "title": "flags只约束CF/OF/ZF：保留其他位；X==1只固定RDX低32位", "kind": "algorithm_reconstruction", "status": "inferred",
        "signature": "constraints / rewrite / narrow_value / narrow_memory / preferred_from_loaded — 项目纯位向量API",
        "summary": "前段NAND32已知CF=0/OF=0，按分支再约束ZF=1-B；用(U&~0x841)|((1-B)<<6)保留其余未知位，没有把整个flags设为0或64。X==1只固定原RDX快照低32位1，高32位仍未知；X!=1保留不等条件而不猜具体值。",
        "code": [source("branch_constraints.py", "完整条件位收窄与preferred+delta识别，仅操作表达式/字典"), block([c["constraints"] for c in examples], "两类约束与未知位来源"), block({"initial_cells": v["initial_narrowed_cell_checks"], "synthetic_refinement_checks": v["refinement_fixture_checks"]}, "逐cell数值等价与独立符号环境核验")],
        "evidence": [evidence(TOOLS / "branch_constraints.py", "局部known bits及其余未知位"), evidence(OUT / "validation.json", "37248初态cell、2048位收窄fixture及未知指针拒绝")],
        "relations": [relation("ZF原来源", "flags-rdx-predicate"), relation("32情况入口", "geometry-source-switch"), relation("本阶段实际读取", "branches-context-transport")],
        "unknowns": ["没有将原RDX直接命名为某个Windows参数或游戏状态。", "只有这一源flags的已证明位被收窄；其他未知flags不批量替换。", "这些是条件模型，保守保留未知信息，不等于恢复所有寄存器/flags关系。"]})
    paths = sorted({r["handler_file"] for c in examples for r in c["steps"]})
    native = []
    for path in paths:
        h = read(ROOT / path)
        native.append(assembly([r for b in h["graph"]["blocks"] for r in b["instructions"]], "原根"+h["root_rva"]+"，完整候选图，不等于所有分支执行"))
    special = [{"boolean_value": c["boolean_value"], "steps": [{k: r[k] for k in ("step", "recipe", "input_state", "source_reads", "result", "value_reads", "effects", "output_state")} for r in c["steps"] if r["recipe"] in ("constant_qword_push_v1", "stack_add64_flags_v1")]} for c in examples]
    entries.append({**common, "id": "branches-context-transport", "title": "每条21次8B传送和21次frame push：新首选指针由常量加delta得到", "kind": "algorithm_reconstruction", "status": "inferred",
        "summary": "沿两类编码流分别追来源；44步仍使用此前固定规则。step19常量分别解出0x198e50f1a和0x198e61591，step21加已有DIR64 delta，最后作为下一布局源指针压到S-80。其他保存值与帧槽逐次保留原位置、宽度和来源，不命名为已恢复方法参数。",
        "code": [source("branch_stream_probe.py", "完整项目受限推导驱动；旧规则遇新布局终止，不解释任意指令"), block(special, "两类实际常量/ADD、原字节和S相对写入")]+native,
        "evidence": [original, evidence(OUT / "cases/b0-residue-00.json", "X==1的完整44步"), evidence(OUT / "cases/b1-residue-00.json", "X!=1的完整44步"), evidence(OUT / "validation.json", "22528步骤、22528值读取和45568存储独立shadow检查")],
        "relations": [relation("原8B传送规范", "core-context-scope"), relation("新指针消费者", "branches-layout-switch"), relation("保存区统一坐标", "geometry-unified-bytes")],
        "unknowns": ["相同规则次数不证明两条编码流语义相同；两个常量、源位置、key及后继不同。", "这些保存值不自动代表调用参数、游戏状态或服务端判定。"]})
    switches = []
    for c in examples:
        f = c["frontier"]
        switches.append({"boolean_value": c["boolean_value"], **{k: f[k] for k in ("state", "source_pointer_value", "profile", "source_read", "dir64_field", "result", "next_contract", "effects")}})
    code = [source("layout_switch_model.py", "49/54原指令全序列固定profile和独立32位公式；非通用寄存器重命名解释器"), block(switches, "两段源读方向、DIR64字段、分发方式及下一寄存器契约")]
    for c in examples:
        h = read(ROOT / c["frontier"]["handler_file"])
        code.append(assembly([r for b in h["graph"]["blocks"] for r in b["instructions"]], "原布局切换"+h["root_rva"]))
    entries.append({**common, "id": "branches-layout-switch", "title": "新布局：R11倒读/R8保存游标/RBX分发；R8正读/R11保存游标/RBP分发", "kind": "algorithm_reconstruction", "status": "inferred",
        "summary": "X==1走49指令固定形状，R11先减4读DWORD，R8保存S-72游标，RBX分发；X!=1走54指令固定形状，R8先读DWORD再加4，R11保存S-72游标，RBP分发。RDI均通过各自DIR64字段消除delta后更新key。必须改寄存器/方向契约，不能把两条都当旧R10倒读。",
        "code": code, "evidence": [original, evidence(TOOLS / "layout_switch_model.py", "103原指令全序列签名，任一byte/文本/额外指令改变即拒绝"), evidence(OUT / "validation.json", "手工PE type10、512条件转换和50独立公式边界核验")],
        "relations": [relation("前段源指针形成", "branches-context-transport"), relation("下一新布局原图", "branches-next-layouts")],
        "unknowns": ["新布局仅是受审查源/游标/key/分发关系，不称完整机器状态或原C#函数。", "原零立即数在标准DIR64重定位后为delta，非运行时固定0；源数据和代码未修改、正常完成仍是前提。", "dead scratch中的carry/bit-scan/临时RDI改写均在明确完整覆盖或pop前失效；全序列签名防止泛化到未审查形状。"]})
    next_code = []
    for path in s["next_layout_handler_files"]:
        h = read(ROOT / path)
        next_code.append(assembly([r for b in h["graph"]["blocks"] for r in b["instructions"]], "新契约下一根"+h["root_rva"]+"；尚未套用旧布局规则"))
    contracts = [{"boolean_value": c["boolean_value"], "S_mod16": c["S_mod16"], **c["frontier"]["next_contract"]} for c in cases]
    entries.append({**common, "id": "branches-next-layouts", "title": "32个新契约：下一0x198006ad倒读与0x197d2c02正读，尚待新规则", "kind": "research_gap", "status": "unknown",
        "summary": "X==1下一RVA0x198006ad，源游标R11=0x18e50f16+ImageBase，key0x198e7a960；X!=1下一0x197d2c02，源游标R8=0x18e61595+ImageBase，key0x167100152。保存游标分别由R8/R11持有，均S-72；32条各自F和后内存保留。",
        "code": [block(contracts, "32个条件新契约，RVA字面量不是实际宿主指针")]+next_code+[
            {"language": "powershell", "label": "完整本模块复现，不启动游戏", "sourceKind": "project_source", "content": "python -X utf8 tools/game-research/branch_stream_probe.py\npython -X utf8 tools/game-research/validate_branch_streams.py\npython -X utf8 tools/game-research/build_branch_reference.py"}],
        "evidence": [original, evidence(OUT / "summary.json", "32个case入口，各frontier含新契约和post_memory")]+[evidence(ROOT / path, "50/62条下一原指令；尚未建模该布局的后续规则") for path in s["next_layout_handler_files"]],
        "relations": [relation("布局切换证明", "branches-layout-switch"), relation("全链路缺口", "chain-coverage"), relation("元数据与方法缺口", "core-method-gap")],
        "unknowns": ["下一需按R8/R11的真实读方向和RBX/RBP分发审查规则，不能只替换显示名沿用旧字节公式。", "frontier.post_memory只是所建模字节，不是完整系统栈、寄存器或flags转储。", "完整引导/虚拟节/Reader/方法注册/玩法函数及精确判定窗口仍缺，真实游戏继续暂缓。"]})
    (DOC / "reference/entries-core-branches.json").write_text(json.dumps(entries, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    table = "\n".join(f"| {c['boolean_value']} | {c['S_mod16']} | {len(c['steps'])} | {c['final_frame_offset_from_S']} | {c['frontier']['next_contract']['target_rva']} |" for c in cases)
    report = f"""# 条件源流与两套新寄存器布局

第二十一阶段，2026-10-23。原GameAssembly.dll SHA256 `{s['source']['sha256']}`。原安装目录只读；不加载/执行/仿真游戏DLL，不访问宿主栈。原反汇编与项目数学API分别标注。

## 实际推进范围

从第二十阶段的32个条件后继出发，保持两类X和全部16种S mod16，各推进44步，共1408个条件步骤实例；并不是1408个不同函数或帧。每条路径21次qword传送、21次frame push、1次常量qword及1次ADD64。28个到达根含两个新布局切换根，下一各有一份原位候选图。

32条情况下，同一X类会到相同控制位置，帧偏移和字节快照继续分别保留，不因控制位置相同而丢弃几何。全部原source byte/DWORD/qword、key、读写和状态在[summary列出的case文件](../../artifacts/game-research/core-branches/summary.json)。[可检索参考](reference/index.html#entry=branches-scope)新增5条。

## 条件位收窄的正确边界

原NAND32 flags已知CF=0/OF=0，分支B=X!=1又约束ZF=1-B。只将源flags写成`(U & ~0x841) | ((1-B)<<6)`，U保持其余未知位；AF等没有猜为0。X==1仅固定原RDX push快照的低32位1，高32位仍未知；X!=1保留不等关系，不填某个样例数字。无关flags保持原符号。

原`runtime_image_base`与`preferred_image_base + DIR64_load_delta`使用同一已证关系，避免把源流指针中的delta与分发指针中的ImageBase误当无关变量。只有明确一个delta贡献的加法表达式才能变为首选VA供读取定位；未知指针或双delta均拒绝。

## 两个新源指针如何形成

step19 qword字面量分别解出0x198e50f1a（X==1）与0x198e61591（X!=1）；step21加已有保存的DIR64 delta，最后压到S-80。它们是下一原布局切换段读取的源指针，不能凭数字叫作游戏函数或参数。

## 新布局原代码与公式

X==1路径到RVA0x198b9184，共49条原指令；X!=1到0x198cfb21，共54条。全部103条原记录用固定全序列SHA审查，任一byte、文本、额外指令或预算截断都拒绝；数据/地址/key与dead scratch完整覆盖的语义仍单独说明，不泛化为任意寄存器解释器。

| 项目 | X==1 | X!=1 |
| --- | --- | --- |
| 输入栈顶首选VA（另加delta） | 0x198e50f1a | 0x198e61591 |
| 标准DIR64 raw0字段RVA | 0x197d6024 | 0x19871722 |
| 源寄存器/第一次读 | R11先减4，倒向DWORD | R8先读DWORD，再加4 |
| 原DWORD RVA / hex | 0x18e50f16 / 5d0350d6 | 0x18e61591 / 88e3d597 |
| 保存游标别名 | R8=S-72 | R11=S-72 |
| 分发锚点RVA | RBX=0x197d6033 | RBP=0x1987173f |
| 实际分发 | PUSH RBX / RET | JMP RBP |

RDI先取源指针再减各自DIR64 delta，得到首选VA作为key；DWORD先XOR低32 key。倒向段随后ROL2、加0x1fed2e37、BSWAP32、XOR0x545d6720；正向段随后减0x0f2f0079、NEG、INC、ROL1。每步按32位截断，结果sign extend加到各锚点，滚动key为首选VA XOR zero_extend(结果)。

dead scratch写R10/R11或RDI的指令不能随意删除：两段均在明确完整赋值/POP后失效，解码算式使用的寄存器不依赖这些旧值或未定义结果。所展示原代码保留全部指令。DIR64字段由手工PE表与原8字节raw0独立核对，仍以标准重定位、正常完成和源字节未变为条件。

## 精确下一契约

| 条件 | 下一handler RVA | 当前源游标RVA | key | 保存游标 |
| --- | --- | --- | --- | --- |
| X==1 | 0x198006ad（RBX分发） | R11:0x18e50f16 | 0x198e7a960 | R8:S-72 |
| X!=1 | 0x197d2c02（RBP分发） | R8:0x18e61595 | 0x167100152 | R11:S-72 |

这些RVA需加实际ImageBase，表中key为整数不是地址。R9仍保留同一S-72值，但后续源/保存游标/分发寄存器契约已经变化。case.frontier含完整所建模post_memory、新角色映射、原DWORD、DIR64字段、更新key和下一有界图；并不是完整机器快照。

下一倒向根50条、正向根62条原指令已取得。根首部分别读取`[r8]`/`[r11]`，并从R11倒取/从R8正取byte，支持分别审查新规则的下一路径；尚未沿新布局提交后续步骤，不套用旧R10/R9/RSI契约。

| B=X!=1 | S mod16 | 已提交步骤 | F相对S（byte） | 布局后目标 |
| --- | --- | --- | --- | --- |
{table}

## 集中核验与复现

1646不同原指令地址（包括旧重叠与下一候选）、238相对边、245活跃范围、15段flags和103固定profile指令检查通过。32情况各16数学环境，37248初态cell收窄等价、22528步骤及值读取、45568存储与完整终态、512新布局后置条件通过；2048位收窄fixture、50独立布局公式边界与16拒绝fixture通过。

全部输出SHA、验证器和独立工具指纹在[validation.json](../../artifacts/game-research/core-branches/validation.json)。纯数学/字节shadow不是原生指令仿真、实机可达或玩法验证。

```powershell
python -X utf8 tools/game-research/branch_stream_probe.py
python -X utf8 tools/game-research/validate_branch_streams.py
python -X utf8 tools/game-research/build_branch_reference.py
```

默认每case128步（允许1..1024），本批在实际寄存器契约变化处停止，未耗预算。下一按两套明确角色分别恢复传送/解码规则，并继续追元数据Reader、原方法注册和玩法消费者。完整引导、虚拟节、输入/出刀/闪避/振刀执行、碰撞有效窗口及网络/服务端确认仍缺；真实游戏仍暂缓，TN4.2软件包保持原交付快照。
"""
    (DOC / "core-branches.md").write_text(report, encoding="utf-8")
    print(json.dumps({"entries": len(entries), "cases": 32, "steps_per_case": 44, "report": str(DOC / "core-branches.md")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
