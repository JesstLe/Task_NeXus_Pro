"""Publish all alignment cases and the first proved Boolean source consumer."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
OUT = ROOT / "artifacts/game-research/core-geometry"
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


def without_memory(v):
    return {k: val for k, val in v.items() if k != "memory"}


def main():
    s, v = read(OUT / "summary.json"), read(OUT / "validation.json")
    assert v["passed"] and v["validator_sha256"] == sha(TOOLS / "validate_geometry.py")
    for item in s["helper_hashes"]+s["dependencies"]+v["independent_helpers"]:
        assert sha(ROOT / item["path"]) == item["sha256"]
    for path, expected in v["outputs_sha256"].items():
        assert sha(ROOT / path) == expected
    cases = [read(ROOT / c["path"]) for c in s["cases"]]
    compact = [{"S_mod16": c["S_mod16"], "steps": len(c["steps"]), "repair_steps": [r["step"] for r in c["steps"] if r["repair_instruction_rvas"]],
                "repair_displacements_bytes": [r["input_frame_offset_from_S"]-r["output_frame_offset_from_S"] for r in c["steps"] if r["repair_instruction_rvas"]],
                "final_frame_offset_from_S": c["final_frame_offset_from_S"], "frontier_state": c["frontier"]["state"],
                "alternatives": [without_memory(a) for a in c["frontier"]["alternatives"]]} for c in cases]
    paths = sorted({r["handler_file"] for c in cases for r in c["steps"]} | {c["frontier"]["handler_file"] for c in cases})
    native = [assembly([r for b in read(ROOT / p)["graph"]["blocks"] for r in b["instructions"]], "原根"+read(ROOT / p)["root_rva"]+"，包含未选搬移候选") for p in paths]
    common = {"module": "帧几何与源流分支", "sources": [{"title": "16对齐情况与编码流切换报告", "url": "../core-geometry.md"},
        {"title": "16情况清单及全部SHA", "url": "../../../artifacts/game-research/core-geometry/summary.json"},
        {"title": "原字节、逐字节及两个条件源验证", "url": "../../../artifacts/game-research/core-geometry/validation.json"}]}
    original = {**s["source"], "detail": "固定原GameAssembly.dll只读原字节；没有执行、加载或仿真DLL。"}
    entries = [{**common, "id": "geometry-scope", "title": "16种对齐各推3步：同一源流切换点和32个条件后继", "kind": "research_map", "status": "observed",
        "summary": "保持全部16种S mod16，每种各3步frame push，共48个带条件步骤实例，不能说成48个不同handler。各路径恰一次帧搬移后到达RVA0x198850b2；新的固定source switch得到X==1/X!=1两类，共32个条件后继，未选择某个实际值。",
        "code": [block({k: val for k, val in s.items() if k not in ("cases", "helper_hashes", "dependencies")}, "实际范围：4个已到达根、另存2个条件下一根"), block({k: val for k, val in v.items() if k not in ("outputs_sha256", "independent_helpers")}, "342原指令含下一候选；2560符号字节存储与256复制核验")],
        "evidence": [original, evidence(OUT / "summary.json", "16情况及完整原JSON"), evidence(OUT / "validation.json", "所有输出SHA与独立检查")],
        "relations": [relation("统一物理字节模型", "geometry-unified-bytes"), relation("16条帧几何", "geometry-alignment-cases"), relation("真实源流消费者", "geometry-source-switch"), relation("32个下一状态", "geometry-next-cases"), relation("上阶段", "flags-scope")],
        "unknowns": ["原生方法映射、metadata Reader、玩法动作消费者及准确窗口仍缺；这些条件路径不是实机观测。", "342地址包括旧重叠/未选候选，不能直接加到恢复函数数。"]}]
    entries.append({**common, "id": "geometry-unified-bytes", "title": "统一S相对字节字典：帧搬移、保存区和瞬时槽保留物理重叠", "kind": "data_structure", "status": "inferred",
        "signature": "initial_memory(snapshot,frame_offset); copy_forward_256(memory,source,destination); frame_condition(saved_offset,frame_offset,residue)",
        "summary": "将原F域和S域放到同一S相对坐标，复制不重新解释旧物理地址；未知源会清除目的旧知识。补入建模过的key、target、PUSHFQ和分发残留槽，避免正帧快照被误用成完整状态。偏移均byte，运行时ImageBase和flags仍符号。",
        "code": [source("geometry_memory.py", "完整项目稀疏区间与16余数几何API，只变更字典"), source("geometry_probe.py", "项目逐情况驱动及显式原生保存槽投影，不是任意指令解释器")],
        "evidence": [evidence(TOOLS / "geometry_memory.py", "统一坐标及稀疏复制"), evidence(OUT / "cases/residue-00.json", "初态、读写、搬移、瞬时槽和终态完整样本"), evidence(OUT / "validation.json", "16×16数学环境，2560store与256真实路径复制；另96稀疏fixture")],
        "relations": [relation("边界具体情况", "geometry-alignment-cases"), relation("旧正帧投影边界", "flags-frame-boundary")],
        "unknowns": ["只投影受审查规则涉及的已知内存，不是完整机器快照；不补未知控制flags、寄存器或周围页。", "普通push/pop虽平衡仍留下字节；投影终态按实际最后写入区分ret目标残留和jmp key残留。", "没有宿主栈访问、DLL执行、实际REP MOVSB或动态可达证明。"]})
    entries.append({**common, "id": "geometry-alignment-cases", "title": "搬移分别发生于step0/1/2：2条下移64B，14条下移80B", "kind": "algorithm_reconstruction", "status": "inferred",
        "summary": "保存游标依次为S-64/-72/-80。余数0在step0搬移；余数1..8在step1；余数9..15在step2。余数0/8因比较相等下移64B，其他14种因R9更低而CF=1、下移80B；全部16情况均在三步后到同一source switch，F偏移仍分别保存。",
        "code": [block([{k: val for k, val in c.items() if k != "alternatives"} for c in compact], "16种原条件、帧偏移和三步终态，不把余数默认成0")]+native[:3],
        "evidence": [original, evidence(OUT / "summary.json", "16情况完整原步骤各自独立保存"), evidence(OUT / "validation.json", "768条件检查及独立绝对S比较，搬移步分布1/8/7")],
        "relations": [relation("单一边界原证据", "flags-frame-boundary"), relation("统一内存", "geometry-unified-bytes"), relation("接下来原始消费者", "geometry-source-switch")],
        "unknowns": ["条件基于正常平坦64位地址和不回绕；没有用某ABI对齐习惯删掉15条路径。", "同一handler根和编码流不代表内存几何可合并，后续必须保留各F偏移。"]})
    switch_path = ROOT / cases[0]["frontier"]["handler_file"]
    switch = read(switch_path)
    entries.append({**common, "id": "geometry-source-switch", "title": "X!=1的实际消费者：选择两个编码流，RDI消除delta后重新分发", "kind": "algorithm_reconstruction", "status": "inferred",
        "signature": "source_cursor_switch_v1 / recognize_switch / pointer_cases / switch_dispatch — 项目研究API",
        "summary": "原RVA0x198850b2取栈顶到R8，R9+8，重设R10；随后在共享引导尾部RDI=R10-DIR64_delta，以选中首选VA为key，从新R10-4读取DWORD并分发。X==1选0x195451574，X!=1选0x19545148e。它是底层编码流选择，仍非已确认的Windows参数或玩法分支。",
        "code": [block({"source_pointer": cases[0]["frontier"]["source_pointer_value"], "boolean_term": cases[0]["frontier"]["boolean_term"], "dir64_field": cases[0]["frontier"]["dir64_field"], "alternatives": [without_memory(a) for a in cases[0]["frontier"]["alternatives"]]}, "布尔掩码、已知delta来源、两个原DWORD与精确目标"),
            assembly([r for b in switch["graph"]["blocks"] for r in b["instructions"]], "原source switch完整34指令，与初始分发共用RVA0x197c557d之后的尾部"),
            source("source_switch_model.py", "固定形状、严格两候选来源与32位公式；不含运行时注入或原生解释器")],
        "sources": common["sources"] + [{"title": "Microsoft PE Format：DIR64 type10对64位字段加基址差", "url": "https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#base-relocation-types"}],
        "evidence": [original, evidence(switch_path, "34原指令和新的局部失效/活跃守卫"), evidence(OUT / "validation.json", "手工PE relocation type10及raw0核对、2560 delta/Boolean整数检查"), evidence(ROOT / "artifacts/game-research/core-flags/predicate-boundary.json", "前阶段X!=1的真实位来源")],
        "relations": [relation("X!=1推导", "flags-rdx-predicate"), relation("入口原delta代数", "core-entry-dispatch"), relation("两个条件下一根", "geometry-next-cases")],
        "unknowns": ["原文件movabs R11,0的立即数字段RVA0x197c5582有DIR64；实际加载后不是固定0。此处只做标准重定位与正常完成前提下的代数。", "X保持原RDX push快照的低32位；不能直接命名为fdwReason或动作状态。", "选中地址是编码流读取指针，不是恢复了某个玩法函数或服务端源码。"]})
    target_code = []
    for path in s["conditional_target_graphs"]:
        h = read(ROOT / path)
        target_code.append(assembly([r for b in h["graph"]["blocks"] for r in b["instructions"]], "条件下一根"+h["root_rva"]+"；仅原位图与规则形状，未提交执行"))
    entries.append({**common, "id": "geometry-next-cases", "title": "32个下一状态：两类X条件×16个F偏移，后继均有原字节", "kind": "research_gap", "status": "unknown",
        "summary": "X==1后继RVA0x1987a66f、源0x15451570、key0x1954e45aa；X!=1后继RVA0x197ce3af、源0x1545148a、key0x195459a90。两类保存游标都为-72，16个F偏移分别保留；下一原形状均符合已知context传送，但尚未从32个条件状态继续投影。",
        "code": [block(compact, "32个条件后继的确切来源、偏移、key及效果；完整统一字节快照在每个case JSON")]+target_code+[
            {"language": "powershell", "label": "完整模块复现，不启动游戏", "sourceKind": "project_source", "content": "python -X utf8 tools/game-research/geometry_probe.py\npython -X utf8 tools/game-research/validate_geometry.py\npython -X utf8 tools/game-research/build_geometry_reference.py"}],
        "evidence": [original, evidence(OUT / "summary.json", "32分支完整数据入口与SHA")]+[evidence(ROOT / p, "条件下一根原字节，尚未加到case三步trace") for p in s["conditional_target_graphs"]],
        "relations": [relation("源流切换方法", "geometry-source-switch"), relation("整体缺口", "chain-coverage"), relation("方法注册仍缺", "core-method-gap")],
        "unknowns": ["后续应同时保存X==1/X!=1约束，只有flags的相关bit被约束，完整flags仍不可设成常数。", "每条case的alternatives带条件后内存、状态与key；不能任选一路或丢弃F几何。", "完整引导/Reader/方法注册/玩法方法及准确判定时窗仍未恢复，真实游戏继续暂缓。"]})
    (DOC / "reference/entries-core-geometry.json").write_text(json.dumps(entries, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    table = "\n".join(f"| {c['S_mod16']} | {c['repair_steps'][0]} | {c['repair_displacements_bytes'][0]} | {c['final_frame_offset_from_S']} |" for c in compact)
    report = f"""# 帧几何、原地搬移与编码流条件分支

第二十阶段，2026-10-23。原GameAssembly.dll SHA256 `{s['source']['sha256']}`。原安装目录只读，未执行/加载/仿真DLL、未访问宿主栈。项目函数/符号名称与原反汇编区分。

## 这轮实际恢复了什么

从上一阶段RVA0x1984a1cc之前的已提交终态出发，分别保留全部16个S mod16；每种各3步frame push，共48个带条件步骤实例，仅有3个已提交handler位置，不能说成48个不同函数。各路径搬移一次后到达原RVA0x198850b2。

这次取得前阶段X!=1值的实际消费者：它通过64位掩码选两个首选VA，再加DIR64 delta，形成栈顶源指针。原source switch取此指针，更新R10/RDI并从新编码流分发。两类X×16几何共32个条件后继均保留，未指定实际X。

## 统一字节坐标与三步搬移

原F域和S域现在放入同一S相对坐标的稀疏字节字典，保持真实地址重叠。搬移时原物理字节保持原地址，目的未知源清除旧知识，未补零；模型也记录已审查的key/target/PUSHFQ和分发残留槽。普通push/pop平衡不代表内存字节没变化；jmp尾留下更新key，push RSI/RET尾留下目标指针。

偏移均byte，初始F=S-384-a（a=S mod16）。三步保存游标分别到S-64、S-72、S-80。16种情况均恰一次复制256B，搬移时机和距离如下：

| S mod16 | 搬移step（0起） | F下移byte | 最终F相对S |
| --- | --- | --- | --- |
{table}

余数0与8是在比较相等时搬移64B；其余14种因R9更低，CF=1，搬移80B。搬移后的F明确变化，后续比较按实际F计算，未套用旧unchanged-frame契约。每条完整初态、逐步读取、原数据、写入和终态在[summary.json](../../artifacts/game-research/core-geometry/summary.json)列出的case文件中。

## 0/1值的原始消费者

前阶段X保留为RVA0x197c549a的RDX push快照低32位，B=uint64(X!=1)。此前计算得到M=B-1 modulo2^64，选址为：

```text
preferred = (~M & 0x19545148e) + (M & 0x195451574)
loaded_pointer = preferred + DIR64_load_delta  (modulo2^64)
```

B=0即X==1时preferred为0x195451574；B=1即X!=1时为0x19545148e。原RVA0x198850b2的34指令读取栈顶到R8、将R9加8，再R10=R8，进入原共享尾部RVA0x197c557d：

```text
RDI = R10 - DIR64_load_delta
RSI = runtime_image_base + 0x197c5591
R10 -= 4
word = DWORD[R10]
n = 1 - ((word XOR low32(RDI)) + 0x2bfd132e)   (modulo2^32)
RDI ^= zero_extend(n)
RSI += sign_extend(n)
JMP RSI
```

原movabs R11,0立即数字段RVA0x197c5582、8字节raw0，经手工PE目录解析再次确认type10/DIR64。[Microsoft PE Format](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format#base-relocation-types)规定DIR64对64位字段应用基址差，因此正常重定位前提下为delta，不能忽略而设运行时R11=0。公式消除delta，得到首选VA作为新的64位整数key。

| 条件 | 新读取DWORD RVA / raw hex | 下一handler RVA | 更新key | 新保存游标 |
| --- | --- | --- | --- | --- |
| X==1 | 0x15451570 / 818eb246 | 0x1987a66f | 0x1954e45aa | -72 |
| X!=1 | 0x1545148a / 3b4a4741 | 0x197ce3af | 0x195459a90 | -72 |

两条下一根都取得原位图，并匹配此前context_qword_transport形状；本阶段尚未沿32个条件后继继续提交步骤。每个case.frontier.alternatives包含完整条件后统一字节快照、帧偏移、key、来源读取与下一状态。X的实际含义仍未知，不能将本引导代码称作振刀/闪避判断或直接命名为Windows加载参数。

## 集中核验

6份原位图（4个到达根及2个下一候选）共342不同原指令地址、50相对边、57活跃写入、3段保留flags。数字含旧重叠及未选候选，不直接累加函数数。

16情况各16数学环境，独立逐字节检查2560次存储、256次实际路径复制、768个对齐分支；2560个任意flags相关位/正负delta检查通过。96个稀疏复制fixture覆盖未知空洞、部分区间与16/64/80/128/256/272B位移，10个负例拒绝未知指针、活跃写入、额外内存/栈、预算截断和非法余数/帧。完整[validation.json](../../artifacts/game-research/core-geometry/validation.json)记录源、工具与所有输出SHA。

```powershell
python -X utf8 tools/game-research/geometry_probe.py
python -X utf8 tools/game-research/validate_geometry.py
python -X utf8 tools/game-research/build_geometry_reference.py
```

这些是原文件固定规则和纯整数/字节字典检查，不是原生指令仿真、动态游戏观测或完整机器快照。未知flags、非建模寄存器和周围内存保留缺口。

## 下一路径

继续32个条件后继时同时保存X==1/X!=1与各自F几何，不能因共享原handler形状就合并路径；只约束相关flags bit，完整flags不可置常数。下一从两类context传送继续，优先追编码流终止/返回、原方法注册及metadata读取的实际消费者。

完整引导、虚拟节、metadata Reader、方法注册、输入/攻击/闪避/振刀函数、碰撞有效窗口和网络/服务器确认仍缺。没有新增游戏包解码或运行，TN4.2便携ZIP保持已交付快照，全链路目标继续。
"""
    (DOC / "core-geometry.md").write_text(report, encoding="utf-8")
    print(json.dumps({"entries": len(entries), "alignment_cases": len(cases), "conditional_successors": 32, "report": str(DOC / "core-geometry.md")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
