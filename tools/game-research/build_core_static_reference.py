"""Publish actual bootstrap bytes, strict address mapping and proved limits."""
from pathlib import Path
import hashlib
import inspect
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/game-research/core-static"
DOC = ROOT / "docs/performance"
TOOLS = Path(__file__).parent
GAME = Path(r"D:\Games\yjwj\Naraka\program")
sys.path.insert(0, str(TOOLS))
from pe_byte_map import map_rva


def read(name):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def block(value, label):
    return {"language": "json", "label": label, "sourceKind": "raw_excerpt", "content": json.dumps(value, ensure_ascii=False, indent=2)}


def assembly(rows, label):
    return {"language": "asm", "label": label, "sourceKind": "disassembly", "content": "\n".join(f"RVA {i['rva']} | file {i['file_offset']} | {i['bytes']:<25} {i['mnemonic']} {i['operands']}" for i in rows)}


def evidence(filename, detail):
    p = OUT / filename
    return {"path": str(p.relative_to(ROOT)), "sha256": sha(p), "detail": detail}


def main():
    s, d, v, metadata = read("summary.json"), read("dispatch-reconstruction.json"), read("validation.json"), read("metadata.json")
    if not v["passed"] or v["validator_sha256"] != sha(TOOLS / "validate_core_static.py"):
        raise ValueError("Validation missing or stale")
    for name, expected in v["outputs_sha256"].items():
        if sha(OUT / name) != expected:
            raise ValueError("Validated output changed: " + name)
    for expected, file in [(s["probe_sha256"], "core_static_probe.py"), (s["mapper_sha256"], "pe_byte_map.py"), (d["probe_sha256"], "entry_dispatch_probe.py"), (d["model_sha256"], "entry_dispatch_model.py")]:
        if sha(TOOLS / file) != expected:
            raise ValueError("Tool changed")
    source_ev = [{"path": str(GAME / r["file"]), "sha256": r["sha256"], "detail": "原文件只读；入口/回调/导出及字节地址按各自PE布局核对。"} for r in s["pe_files"]]
    meta_ev = [{"path": str(GAME / r["file"]), "sha256": r["sha256"], "detail": f"{r['bytes']}字节，实际头/全文magic/名称检索与明确初始头假设，不把熵当作密码识别。"} for r in s["metadata_files"]]
    common = {"module": "核心入口与元数据", "sources": [{"title": "核心入口、字节映射与元数据复审报告", "url": "../core-static.md"}]}
    scope = {"core_pe_files": len(s["pe_files"]), "metadata_files": len(s["metadata_files"]), "exports": sum(r["exports"] for r in s["pe_files"]),
             "file_backed_export_addresses": sum(r["file_backed_exports"] for r in s["pe_files"]), "first_pass_candidate_blocks": sum(r["candidate_blocks"] for r in s["pe_files"]),
             "first_pass_instruction_records": sum(r["instructions"] for r in s["pe_files"]), "tls_callback_records": v["manual_tls_callback_checks"],
             "all_unique_instruction_addresses_checked": v["different_instruction_addresses"], "later_resolved_targets": v["resolved_target_rvas"], "gameplay_methods_recovered_in_this_phase": 0}
    entries = [{**common, "id": "core-static-scope", "title": "6个核心PE复审：1777导出地址无原位函数字节，入口仍可追踪", "kind": "research_map", "status": "observed",
                "summary": "固定6个GameAssembly/UnityPlayer变体和两份元数据。1777个导出地址均落在RawSize=0的虚拟节，导出名不能直接提供磁盘函数体。入口与3个有文件字节的TLS回调得到78个直接地址候选块、1022条指令；后续两处代数重建目标另取得108条，共1130个不同指令地址核对。没有将这些计作玩法方法恢复数。",
                "code": [block(scope, "文件/导出地址/候选块/指令与玩法方法分开计数"), block(s["pe_files"], "六个真实入口地址、raw映射、导出、TLS和初轮停止原因")],
                "evidence": source_ev + [evidence("summary.json", "实际边界、8源指纹和工具版本"), evidence("validation.json", "独立PE字段、1130指令原字节、重定位/代数及元数据核验")],
                "relations": [{"label": "正确的RVA文件映射", "target": "core-rva-file-bytes"}, {"label": "两处间接目标重建", "target": "core-entry-dispatch"}, {"label": "元数据结构线索", "target": "core-metadata-pair"}, {"label": "方法映射缺口", "target": "core-method-gap"}],
                "unknowns": ["导出列表包含数据/函数标签，1777不能写成1777个已恢复函数。", "本批解码的是入口/回调的静态地址候选和两个重建目标，不是完整初始化路径、VM语义或C#原生方法映射。"]}]
    core = read("GameAssembly.dll.json")
    unity = read("UnityPlayer.dll.json")
    export_index_blocks = []
    for item in s["pe_files"]:
        exports = read(item["file"] + ".json")["exports"]
        index = [{"name": x["name"], "ordinal": x["ordinal"], "rva": x["rva"], "file_backed": x["mapping"]["file_backed"], "reason": x["mapping"].get("reason")} for x in exports]
        export_index_blocks.append(block(index, item["file"] + "全部原导出标签索引；可全文搜索，均无目标文件字节"))
    entries.append({**common, "id": "core-rva-file-bytes", "title": "RVA→磁盘字节：RawSize=0必须保留无映射", "kind": "tool", "status": "observed",
                    "signature": "pe_byte_map.map_rva(layout, rva, size=1) — 本项目严格文件范围检查，不是游戏函数",
                    "summary": "核心.text/il2cpp/.rdata等节具有虚拟大小但没有原始字节，不能把PointerToRawData=0当成函数文件偏移0。映射器分别处理头、节、跨界、重叠和文件尾，并保留raw padding标志。UnityPlayer三个变体各有3条TLS回调，其中只有第1条目标有文件字节；另外2条仍无原位代码。",
                    "code": [{"language": "python", "label": "实际文件映射工具；不伪造虚拟内存中尚未取得的字节", "sourceKind": "project_source", "content": inspect.getsource(map_rva)},
                             block({"main_sections": core["layout"]["sections"], "export_examples": core["exports"][:3], "unity_tls": unity["tls"]}, "原节表/导出与TLS回调的实际反例"), block(v["mapper_boundary_cases"], "头、零raw、raw末字节、跨界/越界等10个边界核验")] + export_index_blocks,
                    "evidence": source_ev + [{"path": "tools/game-research/pe_byte_map.py", "sha256": sha(TOOLS / "pe_byte_map.py"), "detail": "文件地址域检查；虚拟地址存在不表示磁盘同偏移有方法体"}],
                    "relations": [{"label": "可读的实际入口字节", "target": "core-entry-dispatch"}, {"label": "原核心文件调查范围", "target": "input-native-scope"}],
                    "unknowns": ["磁盘无原始字节不能推出运行时该区域不存在或不执行；后续可能由加载路径生成/填入，但本批未观察实际运行内存。", "TLS表和静态分支只是定位线索，实际回调、加载顺序和后续页写入没有动态证据。"],
                    "sources": common["sources"] + [{"title": "Microsoft PE格式：节表与RVA", "url": "https://learn.microsoft.com/en-us/windows/win32/debug/pe-format"}]})
    transfer = d["first_context_transfer"]
    entries.append({**common, "id": "core-entry-dispatch", "title": "主GameAssembly入口：重建0x1984d83a→0x1988dfcf与栈槽0x40", "kind": "algorithm_reconstruction", "status": "inferred",
                    "signature": "GameAssembly.dll PE入口 RVA 0x12409e61；研究投影 first_dispatch / first_context_transfer，非原符号函数名",
                    "summary": "从入口push种子0x55492443、17次栈保存、两个DIR64零立即数、原DWORD 0x46bf736e和寄存器变换，得到第一目标RVA0x1984d83a。该目标解出byte0xa0对应栈帧槽0x40，传送8字节保存的加载delta，再从DWORD0x359fcb55得到下一目标0x1988dfcf。5组标准重定位delta的代数模型保持这两个RVA不变；未执行或仿真DLL。",
                    "code": [assembly(d["instruction_projection"], "第一跳完整关键指令投影：原RVA/file/bytes；其他原块完整保存"),
                             assembly(transfer["instruction_projection"], "已还原目标的一次上下文传送及下一跳；仅原字节转写"),
                             {"language": "python", "label": "完整项目代数重建模型；不是原C#函数源码或通用解保护器", "sourceKind": "project_source", "content": (TOOLS / "entry_dispatch_model.py").read_text(encoding="utf-8")},
                             block({"stack": d["stack_argument_derivation"], "relocations": d["relocations"], "word": d["encoded_dword"], "first_result": d["result"], "transfer_result": transfer["result"], "next_state": transfer["known_state_at_next_target"]}, "原位输入、两个模型结果及下一步可复用的已知状态"), block(v["aslr_algebra_cases"], "5组加载delta仅验证标准DIR64代数假设，没有模拟真实加载")],
                    "evidence": [{**source_ev[0], "rva": "0x12409e61", "offset": "0x19261", "detail": "原PE入口的push/call；原指令/原DWORD/重定位与活跃寄存器写入范围核验，数学重建仅适用于此固定版本"}, evidence("dispatch-reconstruction.json", "31处入口关键指令、25处后继投影、源数据/原位和结果"), evidence("main-first-target.json", "第一重建目标2块/51指令原字节"), evidence("main-second-target.json", "第二重建目标3块/57指令原字节")],
                    "relations": [{"label": "RVA与磁盘字节边界", "target": "core-rva-file-bytes"}, {"label": "后续状态和方法缺口", "target": "core-method-gap"}, {"label": "64位动画ID候选是不同问题", "target": "id-hash-native-gap"}],
                    "unknowns": ["只重建主GameAssembly这个固定入口和一次上下文传送，未推广到Super/IBT或所有间接分支。", "数据流投影检查10段活跃寄存器写入，仍以文件字节与标准DIR64模型为前提；没有排除实际加载中其他写入或选择其他变体。", "rolling_key_hex是整数键值，不是可解引用内存地址；保存/栈帧记号是研究解释，原VM上下文类型未恢复。", "这些地址尚未连接玩法方法、元数据Reader或完整加载/解码过程。"]})
    compact_meta = [{k: val for k, val in r.items() if k not in ("head400_hex", "simple_header_candidates")} for r in metadata["files"]]
    entries.append({**common, "id": "core-metadata-pair", "title": "两份元数据的380字节共同段与55.38%同位字节相等", "kind": "research_map", "status": "observed",
                    "summary": "92476000与80908000字节两份global-metadata.dat从offset20到399共380字节完全相等，首MB同位字节相等580682/1048576，整16字节块相等6056/65536。标准magic和四个常用名称的ASCII/UTF16检索未命中；明确1/4/8字节XOR初始头候选均未过所查约束。熵、相等段、长度整除400及滞后统计没有被用来断言某种密码、压缩或400字节头。",
                    "code": [block(compact_meta, "固定源、全文阴性范围、块统计及64KB的1..4096滞后相等统计"), block(metadata["pair"], "共同段、首64KB/1MB同位比较与XOR差异计数"),
                             block([{ "file": r["file"], "head400_hex": r["head400_hex"], "simple_header_candidates": r["simple_header_candidates"]} for r in metadata["files"]], "原400字节摘录与36个明确初始头候选；没有写回或称作解密结果")],
                    "evidence": meta_ev + [evidence("metadata.json", "两份源文件原头、逐项假设与有界统计；未恢复标准元数据表")],
                    "relations": [{"label": "可读核心入口数据流", "target": "core-entry-dispatch"}, {"label": "为何仍无方法映射", "target": "core-method-gap"}],
                    "unknowns": ["共同段与非均匀差异只是结构线索，实际存储格式、变换、key、表/Reader仍未知。", "36项排除仅针对offset0、已列出的输入模型及16..31版本初始约束，不能扩称任何XOR/所有格式均不可能。", "文件名和Server/RPC类型名称不能证明源码部署位置；没有运营方服务端实现。"],
                    "sources": common["sources"] + [{"title": "Il2CppDumper Metadata初始校验规则", "url": "https://github.com/Perfare/Il2CppDumper/blob/master/Il2CppDumper/Il2Cpp/Metadata.cs"}, {"title": "Il2CppDumper初始Header字段", "url": "https://github.com/Perfare/Il2CppDumper/blob/master/Il2CppDumper/Il2Cpp/MetadataClass.cs"}]})
    nextstate = transfer["known_state_at_next_target"]
    entries.append({**common, "id": "core-method-gap", "title": "下一状态已固定：后续间接目标、元数据Reader和玩法方法仍缺", "kind": "research_gap", "status": "unknown",
                    "summary": "初轮直接地址图没有耗尽设定预算，止于寄存器跳转或push/ret式目标未明；主入口现额外重建两处目标，但第二目标之后仍未解释。下一已知状态保存rsi RVA、r10当前源RVA、整数rolling key、r9相对保存栈偏移及scratch槽。它提供具体的后续静态入口，不等于完整VM或玩法函数恢复。",
                    "code": [block(nextstate, "后续可复用状态；只保存已由当前投影支持的值，未知寄存器/标志不补造"),
                             block({k: val for k, val in v.items() if k not in ("outputs_sha256", "mapper_boundary_cases", "aslr_algebra_cases")}, "独立字段/原字节/控制转移/活跃写入/代数核验与限制"),
                             {"language": "powershell", "label": "完整模块复现；只读原始文件，不运行游戏", "sourceKind": "project_source", "content": "python -X utf8 tools/game-research/core_static_probe.py\npython -X utf8 tools/game-research/entry_dispatch_probe.py\npython -X utf8 tools/game-research/validate_core_static.py\npython -X utf8 tools/game-research/build_core_static_reference.py"}],
                    "evidence": [evidence("dispatch-reconstruction.json", "源指纹、固定版本投影及第二目标的已知状态"), evidence("validation.json", "1130不同指令地址、72个相对转移、10段活跃写入与5组重定位delta")],
                    "relations": [{"label": "原生数据流重建", "target": "core-entry-dispatch"}, {"label": "全链路当前范围", "target": "chain-coverage"}, {"label": "玩法判定窗口缺口", "target": "combat-window-evidence-gap"}],
                    "unknowns": ["后续间接目标、原虚拟节内容、元数据表、原生方法注册/Reader与调用者仍未恢复。", "没有将解码一段保护引导代码称为恢复出刀、闪避、振刀方法或有效窗口。", "下一步沿已知编码流和数据流继续有界分析；未知输入、标志和间接地址若不能证明，仍须留为未知，不凭可解码字节猜执行。"]})
    (DOC / "reference/entries-core-static.json").write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report = f"""# 核心入口、文件地址和元数据静态复审

更新于2026-10-23，第十五阶段。原文件只读，不加载、执行、仿真游戏DLL，不启动游戏或注入。本批首次对六个核心变体的真实入口/可读TLS目标建立有界直接地址图，并对主GameAssembly的两处间接分发作版本固定的代数重建；核心玩法方法与准确窗口仍未恢复。

## 哪些原字节确实可获得

6个GameAssembly/UnityPlayer变体共1777个导出地址均位于RawSize=0的虚拟节。导出表本身有文件数据，但导出目标的磁盘方法体不可直接按RVA取出；导出列表也含数据标签，不能当1777个函数。必须区别RVA、preferred VA、文件offset及运行时生成内容。

严格文件映射器检查header、节范围、RawSize、文件尾和重叠；零raw节不返回文件偏移0，也不把MZ头当方法代码。映射规则参考[Microsoft PE格式](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format)；实际文件节表、源SHA和每个地址的结果另存，不据规范推断保护器的具体恢复方式。

全部1777个原导出name/ordinal/RVA及无文件字节原因已按文件纳入参考库代码块，可直接全文搜索导出标签。标签仍不等同已取得的函数体；没有将虚拟目标补成反汇编。

6个PE入口均有文件字节。GameAssembly三个变体的TLS callbacks指针均为0；UnityPlayer三个变体各有3条回调，第一条位于有原始字节的.vmp命名节，另外两条目标在无raw的.text。9条回调地址和结尾0均从原表复核，没有猜这些回调运行内容。

初轮9个可读根（6入口+3回调）得到78候选块、1022条指令。仅沿直接call/jmp地址追踪，call后的顺序位置保留为未验证返回续点；不把其后的随机/内联数据盲当执行代码。寄存器跳转、未明ret、解码异常和预算边界都明确记录。此轮没有预算截断，但间接目标仍是实际停止点，不称作控制流全部恢复。

## 主入口的第一处确定目标

GameAssembly.dll SHA256=09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0。PE入口RVA0x12409e61/file0x19261：push 0x55492443，随后call RVA0x197c5493。callee在读取[rsp+0x90]前有17次8字节保存，读取位置相对callee入口栈为+8，对应前一push的编码种子；没有假设call会按常规返回。

movabs rbx,0与movabs r11,0的立即数字段RVA0x197c54d7/0x197c5582均有DIR64重定位。以标准加载delta为符号，按bswap32/not/sub/bswap32、加高位常量及两个delta的加入/抵消，得到preferred源指针0x195451944，实际读取DWORD的RVA0x15451940/file0x3060d40，原值0x46bf736e。

xor/add/neg/not/neg按32位逐步投影后，偏移为557737；加到RVA0x197c5591的RIP相对锚，第一目标为0x1984d83a/file0x745cc3a。它有实际原字节，第一条为mov rbx,qword ptr [r9]。这是文件与指令投影支持的地址重建，不是已验证的运行时加载结果。

## 一次上下文传送与下一目标

已解目标读取保存栈首项、r9增加8；编码源指针先减1，从RVA0x1545193f读取byte0xa0，经当前整数rolling key及8位xor/ror/xor/rol/add，解出0x40。原指令mov qword ptr [rsp+rdx],rbx将8字节保存值放到scratch帧偏移0x40。该保存值来自前述relocated zero，即标准模型中的加载delta；分配0x180并16字节对齐的scratch区与原保存栈分别记录。

随后从RVA0x1545193b读取DWORD0x359fcb55，经实际xor/not/add/bswap/not和32位符号扩展得到264085，加到当前分发地址得到下一RVA0x1988dfcf。两处目标分别另取2块/51指令及3块/57指令。合并本阶段共1130个不同指令地址逐字节核对，未将它们命名为原C#方法。

entry_dispatch_model.py保存完整项目重建代码，entry_dispatch_probe.py固定原指令/常量/重定位和数据位置；参考库同时保留原反汇编与project_source标签。10段活跃寄存器写入范围检查包含部分寄存器覆写，核对被省略噪声不会在这些投影区间偷偷改动活跃值；右移/旋转、32位溢出、sign-extension和push/xor/pop对键的影响都保留。

5组加载delta（含负delta、高地址）在标准DIR64代数假设下保持两个RVA和槽0x40一致。没有观察真实ASLR加载，也没有排除实际外部加载路径中的其他写入或选用不同变体。rolling_key_hex只是64位整数的hex展示，不是内存地址。两个项目函数并非通用解保护器、游戏API或完整VM语义。

下一已知状态为：

```json
{json.dumps(nextstate, ensure_ascii=False, indent=2)}
```

## 两份元数据的实际结构线索

普通与super global-metadata.dat分别92476000与80908000字节，沿用固定源SHA。共同段严格为offset20..399共380字节，offset400首次不同。首64KB同位相等38348/65536，整16字节块相等391/4096；首MB相等580682/1048576（约55.38%），整块6056/65536（约9.24%）。

两文件首MB各有65536个不同的对齐16字节块。前64KB按1..4096字节lag计算同位相等数，最高约0.00497，没有把统计相近当作密码类型识别。文件大小都能被400整除、共同段到400结束，也不足以证明400字节头或特定容器。

全文标准magic af1bb1fa及Assembly-CSharp/mscorlib/UnityEngine/System.String的ASCII/UTF16LE均未命中。首MB熵约7.9998，但高熵不能单独区分压缩、加密或自定义表示。初始格式假设参考[Il2CppDumper的Header字段](https://github.com/Perfare/Il2CppDumper/blob/master/Il2CppDumper/Il2Cpp/MetadataClass.cs)和[该工具的校验规则](https://github.com/Perfare/Il2CppDumper/blob/master/Il2CppDumper/Il2Cpp/Metadata.cs)，不是声称取得Unity原Reader。

每文件只明确试了单字节XOR、由magic强制的4字节重复key、以及16..31版本强制的8字节重复key共18个初始头候选。两份共36项未通过所查magic/有符号version/首string-literal范围约束。没有把其扩张成所有XOR或任意偏移/格式都被排除，没有解出标准元数据表或方法注册。

## 集中核验与可复现文件

```powershell
python -X utf8 tools/game-research/core_static_probe.py
python -X utf8 tools/game-research/entry_dispatch_probe.py
python -X utf8 tools/game-research/validate_core_static.py
python -X utf8 tools/game-research/build_core_static_reference.py
```

独立从DOS/PE/COFF/optional/section字段读取真实布局；1777导出目标、9回调及零结尾、1130原指令和72个相对转移位移、2个DIR64零字段、10段活跃写入、逐条宽度投影及5个delta代数检查通过。10个映射边界案例、两份原元数据及共同段/相等统计、明确初始头假设也集中核验，JSON无不安全64位整数。

ignored artifacts/game-research/core-static中六份PE JSON保留完整节/导出/TLS/候选指令图，metadata.json保存原400字节及所有统计/初始头候选；dispatch-reconstruction.json保存原指令投影、源DWORD/byte、重定位和两个模型结果，main-first/second-target.json保存新地址的完整候选块。summary/validation记录源指纹、工具、限制与输出SHA。可检索入口：[核心入口与元数据](reference/index.html#entry=core-static-scope)。页面验收另见reference/README.md。

## 未恢复与下一步

从已知RVA0x1988dfcf、编码源位置和rolling key继续有界数据流审查，未知初始寄存器、flags或间接目标不能补成常数。当前还没有原虚拟节内容、完整引导/变换、元数据Reader、方法注册、C#方法到地址映射或玩法消费者。

实际攻击、闪避、振刀、碰撞启用与服务器确认仍需后续代码；两处保护引导目标不提供任何战斗窗口或性能收益。Server/RPC名称也不表示服务端源码已取得。全链路目标继续进行，真实游戏仍暂缓、TN4.2交付ZIP保持原快照。
"""
    (DOC / "core-static.md").write_text(report, encoding="utf-8")
    print(json.dumps({"entries": len(entries), "native_instruction_addresses": v["different_instruction_addresses"], "resolved_targets": v["resolved_target_rvas"]}))


if __name__ == "__main__":
    main()
