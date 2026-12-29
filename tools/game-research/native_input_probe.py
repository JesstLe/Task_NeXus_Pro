"""Read-only, targeted native input surface research; never loads game DLLs.

Enumerates only root/plugin filenames, then reads an explicit ordinary-module
allowlist. Protected core modules are limited to PE headers/imports/exports and
named API byte searches; no protected/VM section is disassembled.
"""
from pathlib import Path
import argparse
import bisect
import hashlib
import importlib.metadata
import json
import re
import struct
import sys

WORKSPACE = Path(__file__).resolve().parents[2]
OUTPUT = WORKSPACE / "artifacts/game-research/native-input"
sys.path.insert(0, str(WORKSPACE / "tools/game-research/python"))
import capstone
import pefile

PLUGIN_PREFIX = "NarakaBladepoint_Data/Plugins/x86_64/"
CORE = ["NarakaBladepoint.exe", "GameAssembly.dll", "GameAssembly_Super.dll", "GameAssembly_Super_IBT.dll",
        "UnityPlayer.dll", "UnityPlayer_LVB.dll", "UnityPlayer_LVB_IBT.dll"]
PLUGINS = ["SDL.dll", "LhyhPlugin.dll", "UnityClipboard.dll", "libOni.dll",
           "XGamingRuntimeThunks.dll", "Microsoft_Xbox_Services_141_GDK_C_Thunks.dll",
           "MicroCloudSDK.dll", "WinCC.dll", "GfxReflexPluginWrapper.dll", "GfxPluginNVIDIAReflex.dll",
           "CCVideoPlayer.exe", "MLiveCCPlayer.dll", "MLiveCCPlayer64.dll", "MLiveCCPlayerApp.exe", "VideoPlayer.dll"]
SELECTED = [*CORE, *[PLUGIN_PREFIX + name for name in PLUGINS]]
EXPECTED_SHA256 = {
    "NarakaBladepoint.exe": "d27d0b18497ee97aa7c2174d9f603b2fd325a5588c95cd914456247355eaf63a",
    "GameAssembly.dll": "09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0",
    "GameAssembly_Super.dll": "cd82103e27c2a5ee4b74b7427e0601f70a9ddf0a332b44fa0d13e0b03bdf534c",
    "GameAssembly_Super_IBT.dll": "50a4f3c99746f661ef986cda3daedefbf6800feebd8a78d257b38c032d4092d9",
    "UnityPlayer.dll": "043cb9886e23dee9ba570236758d870311bf299f1fac9d1ea955fef92bb102da",
    "UnityPlayer_LVB.dll": "b6bf577c6b65102f092fa62f714edda419b4b89c98dbfdb4a2ad4265b2556ddd",
    "UnityPlayer_LVB_IBT.dll": "05525aa6bb31d0b4f9a5e2a5e37a5dd96b5e1cfcebe5d50acfa61fe2821b85d7",
    "SDL.dll": "bd4042e365401dea5d83360f46fb5006df82ab341340889a0273e30095f538bd",
    "LhyhPlugin.dll": "644e229fa0eb69e4bd9022e405f042c0f377231dfa523f8aece9d9f91af1d1fd",
    "UnityClipboard.dll": "61227c3f75dc743d63e8f49c9399dfbb331ef0c2b9198ae2a038cc0d0dfee865",
    "libOni.dll": "7e3a4686c0584875ceeaa104c6ba80d3c3c74a0d1561d113aa328da46f202854",
    "XGamingRuntimeThunks.dll": "980ce5afbd9277698dbcdd0f20f18ffb29c351b525f27ec2e02b1288a27b0c9b",
    "Microsoft_Xbox_Services_141_GDK_C_Thunks.dll": "01b474b568e0ef438af7cac43b197e262d694099d3d345366ec76f93af8a8bfa",
    "MicroCloudSDK.dll": "f890269107c9064b5d17bc4142c2b503816b6a3fb7ad81ce7ae7fc9de91886a4",
    "WinCC.dll": "03d1ba605b28fcd2f6eb73b9bbc46c6d67480ca797259d82293477818357182c",
    "GfxReflexPluginWrapper.dll": "2ee74f7676867684ac783f6c9a86b6edff4f6eca6aa55ff1668ba85d6525d537",
    "GfxPluginNVIDIAReflex.dll": "4fa395f4e0ed9af9354d43eed8e50d6aefb2a48df45a4c6b5749383f49e58764",
    "CCVideoPlayer.exe": "f4527784267f57c0cf374b82d60e5fad7f62dbf49a758c8779f8793dbba6eef4",
    "MLiveCCPlayer.dll": "f6d49c7489adcb17b82e124fc36c6b8421fe850746723addd259d02019b36358",
    "MLiveCCPlayer64.dll": "90cf090dc131de64caf17ac27ea304059998bc12cb40ca0771eb8a5265ee4ffa",
    "MLiveCCPlayerApp.exe": "1f29b2febf6705a8451ae9f9a0b7f0b5a6b820e68f15648c32d1b5d7a110e7cb",
    "VideoPlayer.dll": "a666ce88faec11131789de04960f1ed1a12429bbea173ca5be8502022dc90892",
}
API_RE = re.compile(r"RawInput|DirectInput|XInput|GameInput|GetAsyncKeyState|GetKeyState|GetKeyboardState|"
                    r"GetCursorPos|PeekMessage|GetMessage[AW]?$|DispatchMessage|TranslateMessage|"
                    r"QueryPerformance|GetTickCount|timeGetTime|timeBeginPeriod|SDL_.*(?:Event|Key|Mouse|Joystick|Ticks|Performance)", re.I)
SEARCH_TERMS = ["GetRawInputData", "GetRawInputBuffer", "RegisterRawInputDevices", "DirectInput8Create",
                "DirectInputCreateA", "XInputGetState", "XInputGetKeystroke", "GameInputCreate",
                "GetAsyncKeyState", "GetKeyboardState", "QueryPerformanceCounter", "input-worker-thread",
                "SDL_PumpEvents", "SDL_PollEvent", "SDL_GetKeyState", "SDL.dll", "UnityMain"]


def decoded(value):
    return value.decode("utf-8", "replace") if value else ""


def backed_offset(pe, rva, count=1):
    """Do not let pefile map a virtual-only section back into PE headers."""
    for section in pe.sections:
        delta = rva - section.VirtualAddress
        if 0 <= delta and delta + count <= section.SizeOfRawData:
            return section.PointerToRawData + delta
    return None


def emit_instruction(pe, insn):
    return {"rva": hex(insn.address), "offset": hex(backed_offset(pe, insn.address, insn.size)),
            "bytes": insn.bytes.hex(" "), "mnemonic": insn.mnemonic, "operands": insn.op_str}


def x86_export_graphs(pe, raw, exports, imports):
    """Bounded traversal anchored at seven exact exports; not inferred symbols."""
    cs = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    cs.detail = True
    base = pe.OPTIONAL_HEADER.ImageBase
    names = {int(e["rva"], 16): e["name"] for e in exports}
    targets = [e for e in exports if e["name"] in ["SDL_PumpEvents", "SDL_PollEvent", "SDL_GetKeyState",
                                                "SDL_GetMouseState", "SDL_GetTicks", "SDL_WaitEvent", "SDL_JoystickUpdate"]]
    graphs = []
    for exp in targets:
        start = int(exp["rva"], 16)
        queue, instructions, edges, stops = [start], {}, [], []
        while queue and len(instructions) < 512:
            current = queue.pop()
            while current not in instructions and len(instructions) < 512:
                if not start <= current < start + 2048:
                    stops.append({"rva": hex(current), "reason": "outside_export_window"})
                    break
                offset = backed_offset(pe, current, 15)
                if offset is None:
                    stops.append({"rva": hex(current), "reason": "not_file_backed"})
                    break
                insn = next(cs.disasm(raw[offset:offset+15], current, count=1), None)
                if insn is None:
                    stops.append({"rva": hex(current), "reason": "decode_failed"})
                    break
                instructions[current] = emit_instruction(pe, insn)
                branch = insn.group(capstone.CS_GRP_JUMP)
                call = insn.group(capstone.CS_GRP_CALL)
                if branch or call:
                    operand = insn.operands[0]
                    edge = {"rva": hex(current), "operation": insn.mnemonic}
                    if operand.type == capstone.x86.X86_OP_IMM:
                        target = operand.imm
                        edge.update(target_rva=hex(target), target_export=names.get(target))
                        if branch:
                            queue.append(target)
                    elif operand.type == capstone.x86.X86_OP_MEM and operand.mem.base == 0 and operand.mem.index == 0:
                        target = operand.mem.disp - base
                        edge.update(pointer_rva=hex(target), imported_api=imports.get(target))
                    else:
                        edge["indirect_unresolved"] = insn.op_str
                    edges.append(edge)
                    if insn.mnemonic == "jmp":
                        break
                if insn.group(capstone.CS_GRP_RET) or insn.mnemonic in ["int3", "ud2"]:
                    break
                current += insn.size
        if len(instructions) >= 512:
            stops.append({"reason": "instruction_limit"})
        graphs.append({"name": exp["name"], "start_rva": hex(start),
            "boundary": "export-anchored reachable instructions, forward 2048-byte / 512-instruction bound; not original function size",
            "instructions": [instructions[k] for k in sorted(instructions)], "edges": edges, "unresolved_traversal": stops})
    return graphs


def inspect(relative, root):
    path = root / relative
    if not path.is_file():
        raise FileNotFoundError(f"Fixed snapshot input is missing: {relative}")
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != EXPECTED_SHA256[path.name]:
        raise ValueError(f"Source fingerprint changed for {relative}; re-establish evidence before changing the expected hash.")
    pe = pefile.PE(data=raw, fast_load=True)
    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY[x] for x in [
        "IMAGE_DIRECTORY_ENTRY_IMPORT", "IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT",
        "IMAGE_DIRECTORY_ENTRY_EXPORT", "IMAGE_DIRECTORY_ENTRY_EXCEPTION"]])
    protected = relative in CORE
    base = pe.OPTIONAL_HEADER.ImageBase
    result = {"file": relative, "bytes": len(raw), "sha256": digest, "fixed_fingerprint_verified": True,
              "machine": hex(pe.FILE_HEADER.Machine), "image_base": hex(base),
              "entry_rva": hex(pe.OPTIONAL_HEADER.AddressOfEntryPoint),
              "scope": "protected_core_surface_only" if protected else "ordinary_pe_surface_and_targeted_text_xrefs",
              "sections": [], "imports": [], "exports": [], "api_strings": [], "iat_references": [], "export_regions": [], "xref_regions": []}
    for s in pe.sections:
        result["sections"].append({"name": decoded(s.Name.rstrip(b"\0")), "rva": hex(s.VirtualAddress),
            "virtual_size": s.Misc_VirtualSize, "raw_offset": hex(s.PointerToRawData),
            "raw_size": s.SizeOfRawData, "executable": bool(s.Characteristics & 0x20000000),
            "file_backed": s.SizeOfRawData > 0})
    imports = {}
    for attr, delayed in [("DIRECTORY_ENTRY_IMPORT", False), ("DIRECTORY_ENTRY_DELAY_IMPORT", True)]:
        for module in getattr(pe, attr, []):
            for imp in module.imports:
                name = decoded(imp.name) or "ordinal_" + str(imp.ordinal)
                row = {"dll": decoded(module.dll), "name": name, "iat_rva": hex(imp.address - base),
                       "name_offset": hex(imp.name_offset) if getattr(imp, "name_offset", None) is not None else None,
                       "delay_import": delayed, "input_or_timing_match": bool(API_RE.search(name))}
                result["imports"].append(row)
                imports[imp.address - base] = row
    for exp in getattr(getattr(pe, "DIRECTORY_ENTRY_EXPORT", None), "symbols", []):
        name = decoded(exp.name) or "ordinal_" + str(exp.ordinal)
        offset = backed_offset(pe, exp.address)
        result["exports"].append({"name": name, "rva": hex(exp.address),
            "offset": hex(offset) if offset is not None else None,
            "forwarder": decoded(exp.forwarder) or None, "input_or_timing_match": bool(API_RE.search(name))})
    for term in SEARCH_TERMS:
        for encoding in ["ascii", "utf-16-le"]:
            needle = term.encode(encoding)
            hits = [m.start() for m in re.finditer(re.escape(needle), raw)]
            if hits:
                result["api_strings"].append({"term": term, "encoding": encoding,
                                              "count": len(hits), "offsets": [hex(x) for x in hits[:20]]})
    if protected:
        result["disassembly_skipped"] = "Core protected module: no payload/VM disassembly; import absence is not runtime API absence."
        return result
    if relative == PLUGIN_PREFIX + "SDL.dll" and pe.FILE_HEADER.Machine == 0x14c:
        result["export_regions"] = x86_export_graphs(pe, raw, result["exports"], imports)
        result["scan_limits"] = {"scope": "Seven named SDL exports only; bounded direct control flow, calls not recursively traversed."}
        return result
    if pe.FILE_HEADER.Machine != 0x8664:
        result["disassembly_skipped"] = "Surface only; x86 function inspection restricted to named SDL exports."
        return result
    cs = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    cs.detail = True
    functions = sorted({(x.struct.BeginAddress, x.struct.EndAddress) for x in getattr(pe, "DIRECTORY_ENTRY_EXCEPTION", [])})
    starts = [x[0] for x in functions]
    result["runtime_function_count"] = len(functions)
    result["scan_limits"] = {"section_names": [".text"], "max_anchored_region_bytes": 32768,
                             "reference_encoding": "FF 15/25 disp32 RIP-relative indirect call/jmp", "not_exhaustive": True}
    cache = {}

    def function_at(rva):
        index = bisect.bisect_right(starts, rva) - 1
        return functions[index] if index >= 0 and rva < functions[index][1] else None

    def instructions_for(bounds):
        if not bounds or bounds[1] - bounds[0] > 32768:
            return {}
        if bounds not in cache:
            offset = backed_offset(pe, bounds[0], bounds[1] - bounds[0])
            if offset is None:
                cache[bounds] = {}
            else:
                cache[bounds] = {i.address: i for i in cs.disasm(raw[offset:offset + bounds[1] - bounds[0]], bounds[0])}
        return cache[bounds]

    for section in pe.sections:
        if section.Name.rstrip(b"\0") != b".text" or not section.Characteristics & 0x20000000:
            continue
        data = section.get_data()
        for match in re.finditer(rb"\xff[\x15\x25]", data):
            pos = match.start()
            if pos + 6 > len(data):
                continue
            rva = section.VirtualAddress + pos
            target = rva + 6 + struct.unpack_from("<i", data, pos + 2)[0]
            if target not in imports or not imports[target]["input_or_timing_match"]:
                continue
            bounds = function_at(rva)
            instructions = instructions_for(bounds)
            insn = instructions.get(rva)
            anchored = bool(insn and insn.size == 6 and insn.mnemonic in ["call", "jmp"])
            row = {"rva": hex(rva), "offset": hex(section.PointerToRawData + pos),
                   "bytes": data[pos:pos+6].hex(" "), "import": imports[target],
                   "instruction_boundary_verified_from_pdata": anchored,
                   "function_range": [hex(x) for x in bounds] if bounds else None}
            if anchored:
                ordered = list(instructions)
                at = ordered.index(rva)
                row["context"] = [emit_instruction(pe, instructions[x]) for x in ordered[max(0, at-6):at+5]]
            result["iat_references"].append(row)
    for bounds in sorted({tuple(int(x, 16) for x in row["function_range"]) for row in result["iat_references"]
                          if row["instruction_boundary_verified_from_pdata"]}):
        if bounds[1] - bounds[0] > 512:
            continue
        instructions = instructions_for(bounds)
        if sum(i.size for i in instructions.values()) != bounds[1] - bounds[0]:
            continue
        emitted = []
        for insn in instructions.values():
            row = emit_instruction(pe, insn)
            for op in insn.operands:
                if op.type == capstone.x86.X86_OP_MEM and op.mem.base == capstone.x86.X86_REG_RIP:
                    target = insn.address + insn.size + op.mem.disp
                    if target in imports:
                        row["imported_api"] = imports[target]["name"]
            emitted.append(row)
        result["xref_regions"].append({"start_rva": hex(bounds[0]), "end_exclusive_rva": hex(bounds[1]),
            "boundary": "PE x64 RUNTIME_FUNCTION begin/end", "instructions": emitted})
    for exp in result["exports"]:
        if not exp["input_or_timing_match"] or exp["forwarder"] or exp["offset"] is None:
            continue
        start = int(exp["rva"], 16)
        bounds = function_at(start)
        if not bounds or bounds[0] != start or bounds[1] - start > 1536:
            continue
        instructions = instructions_for(bounds)
        if not instructions or sum(i.size for i in instructions.values()) != bounds[1] - start:
            continue
        result["export_regions"].append({"name": exp["name"], "boundary": "PE x64 RUNTIME_FUNCTION begin/end",
            "start_rva": hex(start), "end_exclusive_rva": hex(bounds[1]),
            "instructions": [emit_instruction(pe, i) for i in instructions.values()]})
    return result


def write_documents(report):
    """Generate only this module's curated notes and entries from fixed evidence."""
    files = {Path(f["file"]).name: f for f in report["files"]}
    sdl = files["SDL.dll"]
    unity = files["UnityPlayer.dll"]
    wrapper = files["GfxReflexPluginWrapper.dll"]
    regions = {r["name"]: r for r in sdl["export_regions"]}
    source_root = Path(report["source_root"])
    sources = [{"title": "原生输入研究记录", "url": "../native-input.md"},
               {"title": "只读复现脚本", "url": "../../../tools/game-research/native_input_probe.py"}]

    def evidence(file, detail, rva=None, offset=None):
        row = {"path": str(source_root / file["file"]), "sha256": file["sha256"], "detail": detail}
        if rva:
            row["rva"] = rva
        if offset:
            row["offset"] = offset
        return row

    def assembly(region, label):
        content = "; 地址列为 RVA / file offset；分支操作数以 RVA 解码，绝对内存操作数保留首选 VA。\n"
        content += "\n".join(f"{i['rva']:>9} / {i['offset']:>9}  {i['bytes']:<30} {i['mnemonic']} {i['operands']}"
                             + (f" ; IAT: {i['imported_api']}" if i.get("imported_api") else "") for i in region["instructions"])
        return {"language": "asm", "label": label, "sourceKind": "disassembly", "content": content}

    def entry(id, title, kind, summary, **kwargs):
        return {"id": id, "title": title, "kind": kind, "module": "原生输入", "status": "observed",
                "summary": summary, "sources": list(sources), **kwargs}

    sections = [{"file": f["file"], "sha256": f["sha256"], "machine": f["machine"],
                 "text": [s for s in f["sections"] if s["name"] == ".text"], "scope": f["scope"]} for f in report["files"]]
    rows = [i for i in unity["imports"] if i["name"] in ["GetRawInputDeviceList", "RegisterRawInputDevices", "GetRawInputDeviceInfoW",
            "GetRawInputData", "GetAsyncKeyState", "GetKeyState", "GetMessageW", "PeekMessageA", "TranslateMessage", "DispatchMessageW"]]
    timing_region = next(r for r in wrapper["xref_regions"] if r["start_rva"] == "0x2194")
    entries = [
        entry("input-native-scope", "原生输入研究范围与可读边界", "research_map",
              "137 个根级/插件 PE 文件只枚举路径和大小；显式选择 22 个文件读取内容并固定 SHA256。主 EXE、三份 GameAssembly 和三份 UnityPlayer 的 .text 原始大小均为 0，未反汇编其 VM 载荷。普通插件中保留可读导出短链和定向 IAT 引用。未读取反作弊模块内容、未启动游戏、未加载 DLL。",
              code=[{"language": "json", "label": "22 个受检文件的 PE 表面摘要，不是源码", "sourceKind": "raw_excerpt",
                     "content": json.dumps(sections, ensure_ascii=False, indent=2)}],
              relations=[{"label": "核心引擎输入导入", "target": "input-native-unity-imports"},
                         {"label": "SDL 静态短链", "target": "input-native-sdl-events"},
                         {"label": "全链路缺口", "target": "chain-overview"}],
              evidence=[evidence(files["NarakaBladepoint.exe"], "machine=0x8664；.text raw_size=0；只读 PE 表面。"),
                        evidence(sdl, "目录名为 x86_64，但 PE machine=0x14c；首选 ImageBase=0x68100000。")],
              unknowns=["未恢复主游戏的原生输入采样方法体、调用频率及实际启用的核心 DLL 版本。",
                        "22 文件是定向 allowlist，未查全部 137 个文件内容，更未逐条反汇编全部安装目录。",
                        "静态导入和导出不证明运行时加载或调用。"],
              researchNotes=["先获得同版本公开符号/未保护发行构建或文档，沿 Unity 的 Raw Input IAT 引用恢复采样函数；当前不盲解 VM 载荷。",
                             "普通模块只扫描 .text 中 FF15/FF25 RIP 相对引用；其他编码、间接动态解析及函数指针链未穷尽。"]),
        entry("input-native-unity-imports", "UnityPlayer：Raw Input 与消息循环导入表", "type_locator",
              "三个 UnityPlayer 变体均声明 Raw Input 注册/读取、消息循环和按键状态 API。这里展示真实导入名称、IAT RVA 和名称文件偏移，尚无可读的核心采样调用点。IAT RVA 属于加载映像地址域，名称偏移属于磁盘文件；不能把导入槽称为采样函数体。",
              signature="USER32!RegisterRawInputDevices / GetRawInputData / GetAsyncKeyState（导入符号）",
              code=[{"language": "json", "label": "UnityPlayer.dll 定向导入记录；非反汇编", "sourceKind": "raw_excerpt",
                     "content": json.dumps(rows, ensure_ascii=False, indent=2)}],
              relations=[{"label": "读取范围", "target": "input-native-scope"},
                         {"label": "资源输入配置，运行时消费者尚未接通", "target": "combat-input-config"}],
              evidence=[evidence(unity, "GetRawInputData 的 IAT RVA 与名称文件偏移；.text 没有文件原始字节。", "0x3c53ab8", "0x1c59f2"),
                        evidence(files["UnityPlayer_LVB.dll"], "独立核对导入表，存在同组 Raw Input API。"),
                        evidence(files["UnityPlayer_LVB_IBT.dll"], "独立核对导入表，存在同组 Raw Input API。")],
              unknowns=["注册 RAWINPUTDEVICE 的设备、flags、窗口、线程未知；WM_INPUT 处理函数和 GetRawInputData 的调用频率未知。",
                        "未证实输入事件如何写入游戏输入缓存或驱动攻击/闪避/振刀状态机。",
                        "22 文件的导入中未找到 XInput/DirectInput 命名入口；定向检索 XInputGetState/XInputGetKeystroke 未命中，不排除动态解析或保护载荷。"],
              researchNotes=["Microsoft 文档说明 Raw Input 注册和 WM_INPUT 读取的一般关系；这不等于已经证实本游戏的调用顺序。",
                             "SDL 中另有 DirectInputCreateA 字符串（file offset 0x43286），目前只有字符串证据。"],
              sources=sources + [{"title": "Microsoft Raw Input Overview", "url": "https://learn.microsoft.com/en-us/windows/win32/inputdev/about-raw-input"}]),
        entry("input-native-sdl-events", "SDL.dll：PollEvent → PumpEvents / PeepEvents", "function",
              "32 位 SDL 的真实导出短链。PollEvent 先调用 PumpEvents，再以常量 1、2、0xffffffff 调用 PeepEvents，最后返回结果是否大于 0。PumpEvents 调用对象偏移 +0x130 的未解析函数指针，调用内部 RVA 0x72f0，并按条件尾跳 SDL_JoystickUpdate。尚未恢复该指针的实际初始化者和 OS 事件后端。",
              signature="SDL_PollEvent @ RVA 0x6b70；SDL_PumpEvents @ RVA 0x6b20（真实导出名；未编造原始 C 签名）",
              code=[assembly(regions["SDL_PollEvent"], "SDL_PollEvent：导出锚定可达指令"),
                    assembly(regions["SDL_PumpEvents"], "SDL_PumpEvents：包含未解析间接调用和已识别尾跳")],
              relations=[{"label": "缓存状态读取", "target": "input-native-sdl-state"},
                         {"label": "同库计时路径", "target": "input-native-sdl-timer"},
                         {"label": "主引擎表面线索", "target": "input-native-unity-imports"}],
              evidence=[evidence(sdl, "PE machine=0x14c；PollEvent 两个 E8 直接调用目标分别吻合导出表 PumpEvents/PeepEvents。", "0x6b70", regions["SDL_PollEvent"]["instructions"][0]["offset"])],
              unknowns=["22 个 allowlist 模块未找到 SDL.dll 的静态/延迟导入者，定向 SDL.dll 字符串只见 SDL 本身；实际加载者未知。",
                        "64 位进程不能作为可执行模块直接加载 32 位 DLL；不能将本 SDL 短链称为 64 位 Naraka 主进程调用链。",
                        "没有运行时证据证明该库参与游戏键鼠采样；同目录 32 位播放器的存在也不证明它们调用 SDL。",
                        "按导出入口做有界控制流遍历（2048 字节 / 512 指令），不是原始调试符号给出的完整函数范围。"],
              researchNotes=["若普通辅助模块出现确定的 LoadLibrary/GetProcAddress 引用，再沿调用点核对 SDL 的角色；不要只凭目录名推断。",
                             "下一条可读链入口是 PumpEvents 的对象 +0x130 回调赋值；未解析前不能命名为 Win32/DirectInput 消费函数。"],
              sources=sources + [{"title": "Microsoft Running 32-bit Applications", "url": "https://learn.microsoft.com/en-us/windows/win32/winprog64/running-32-bit-applications"}]),
        entry("input-native-sdl-state", "SDL_GetKeyState / SDL_GetMouseState：库内缓存读取", "function",
              "GetKeyState 可选写出 0x143，随后返回首选 VA 0x68148980；该短函数没有 OS 按键读取调用。GetMouseState 从两个 word 和一个 byte 全局位置取值。这里只确认指令的数据来源；缓存更新者、状态枚举和与游戏角色输入的对应关系未恢复。",
              signature="SDL_GetKeyState @ RVA 0x6eb0；SDL_GetMouseState @ RVA 0x7ea0",
              code=[assembly(regions["SDL_GetKeyState"], "SDL_GetKeyState：9 条可达指令"),
                    assembly(regions["SDL_GetMouseState"], "SDL_GetMouseState：15 条可达指令")],
              relations=[{"label": "事件泵静态调用", "target": "input-native-sdl-events"},
                         {"label": "资源缓存配置；未建立消费者关联", "target": "combat-cross-state-input-cache"}],
              evidence=[evidence(sdl, "GetKeyState 返回 VA 0x68148980（RVA 0x48980）的缓存地址。", "0x6eb0", regions["SDL_GetKeyState"]["instructions"][0]["offset"])],
              unknowns=["未找出这些全局缓存的实际写入路径，也未核验本库运行时被加载。",
                        "0x143 不可直接解释为游戏支持的键位数量；这里只保留导出函数写出的整数。"],
              researchNotes=["在已确认加载者之后，定向查找缓存地址的写入引用并恢复事件到缓存的转换；目前不以名字相似连接资源配置。"]),
        entry("input-native-sdl-timer", "SDL_GetTicks：timeGetTime 与 QPC 分支", "function",
              "可读指令按全局标志分支：一支调用 timeGetTime 并与保存值做差；另一支调用 QueryPerformanceCounter、读取保存计数、使用 1000 常量，再调用内部 RVA 0x3c680。该内部算术例程未恢复，因此不补造完整 C 算式。SDL_WaitEvent 另有无事件时调用 SDL_Delay(10) 的代码，不能把它称为主游戏 10ms 输入轮询。",
              signature="SDL_GetTicks @ RVA 0x3af20；SDL_WaitEvent @ RVA 0x6bb0",
              code=[assembly(regions["SDL_GetTicks"], "SDL_GetTicks：包含两个真实 IAT 调用"),
                    assembly(regions["SDL_WaitEvent"], "SDL_WaitEvent：循环与 SDL_Delay(10) 指令")],
              relations=[{"label": "SDL 所属路径尚未确认", "target": "input-native-sdl-events"},
                         {"label": "普通插件计时调用的误归因边界", "target": "input-native-qpc-boundary"}],
              evidence=[evidence(sdl, "timeGetTime call RVA 0x3af30 / IAT RVA 0x516fc；QPC call RVA 0x3af5b / IAT RVA 0x514c0。", "0x3af20", regions["SDL_GetTicks"]["instructions"][0]["offset"])],
              unknowns=["分支初始化、内部算术例程及实际调用者尚未恢复。",
                        "计时 API 的存在不证明输入采样率、输入延迟或它与渲染帧的对齐关系。"],
              researchNotes=["先沿有效调用者确认使用场景，再研究计时基准初始化；不要从等待常量反推战斗输入窗口。"]),
        entry("input-native-qpc-boundary", "普通插件 QPC 引用：初始化代码与采样用途边界", "function",
              "GfxReflexPluginWrapper 的一个可读短例程同时调用系统时间、线程 ID、进程 ID 和 QPC，混合异或局部地址，掩码为 48 位后写出一个值及其按位取反。该例程含 0x2b992ddfa232 常量。它呈现常见 CRT 安全 cookie 初始化形态（用途判断为模式推断，无原始函数符号）；本条不能充当 Reflex 输入采样或低延迟计时链证据。",
              signature="研究位置 RVA 0x2194–0x2240（末端不含；PE RUNTIME_FUNCTION 边界，无原始函数名）",
              code=[assembly(timing_region, "QPC 所在的可读短例程；IAT 注释由本文件导入表解析")],
              relations=[{"label": "既有 Reflex 专项证据", "target": "reflex-wrapper"},
                         {"label": "研究范围", "target": "input-native-scope"}],
              evidence=[evidence(wrapper, "QPC 调用处 RVA 0x21ea，文件偏移 0x15ea；RUNTIME_FUNCTION 范围 [0x2194,0x2240)。", "0x2194", "0x1594")],
              unknowns=["原始函数符号未取得；CRT 安全 cookie 用途是依据常量和数据流的解释。",
                        "其余普通模块虽有定向计时调用记录，未逐一恢复高层用途，不能归为输入采样或游戏逻辑。"],
              researchNotes=["后续引用计时 API 必须同时记录调用上下文，排除通用运行库初始化；函数名和实际用途需要独立符号或调用链佐证。"]),
    ]
    # Existing ids are checked here so generated module data cannot silently add a dead link.
    known = {e["id"] for e in entries}
    reference = WORKSPACE / "docs/performance/reference"
    for existing in reference.glob("entries-*.json"):
        if existing.name != "entries-input-native.json":
            known.update(e["id"] for e in json.loads(existing.read_text(encoding="utf-8-sig")))
    missing = [rel["target"] for e in entries for rel in e.get("relations", []) if rel["target"] not in known]
    if missing:
        raise ValueError(f"Unresolved reference targets: {missing}")
    (reference / "entries-input-native.json").write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    fingerprints = "\n".join(f"| `{Path(f['file']).name}` | `{f['machine']}` | `{f['sha256']}` |" for f in report["files"])
    content = """# 原生输入链静态研究

更新：2026-10-23。当前增量是**输入 API 表面与普通 SDL 的可读短链**；主游戏输入采样实现、事件到战斗状态的消费者仍未恢复。

## 范围与复现

本轮枚举安装目录根级及 `NarakaBladepoint_Data/Plugins/x86_64` 的 137 个 `.dll/.exe/.sys` 文件名和大小，定向读取 22 个 allowlist 文件。文件名枚举不等于内容解析。反作弊模块和用途不明确的 libenvsdk 未纳入内容读取；未启动游戏、加载 DLL、访问进程或注入代码。源目录只读，产物写入工作区。

```powershell
& 'C:\\Users\\Administrator\\.cache\\codex-runtimes\\codex-primary-runtime\\dependencies\\python\\python.exe' tools/game-research/native_input_probe.py 'D:\\Games\\yjwj\\Naraka\\program' --write-docs
```

默认仅写 `artifacts/game-research/native-input/summary.json`；`--write-docs` 同时生成本记录与 `reference/entries-input-native.json`，不生成 portal、不修改其他条目。22 个源 SHA256 已固定在脚本中；源缺失或 hash 改变立即失败，不能沿用旧偏移。依赖复用 `tools/game-research/python` 的 pefile / Capstone，不执行目标文件。

产物记录工具版本、源 hash、PE machine、节表、完整普通/延迟导入、导出、有限 API 字符串命中、定向调用引用与必要的指令摘录。所有 RVA、磁盘偏移和首选 VA 明确区分。

## 主要发现

| 路径 | 已取得 | 未证明 |
| --- | --- | --- |
| 主 EXE + 3 个 GameAssembly + 3 个 UnityPlayer | PE 节表；所有 `.text` 的 `SizeOfRawData=0`；UnityPlayer 三版均保留 Raw Input / 消息循环导入 | VM 载荷中的采样函数、实际启用的 DLL 版本、运行时调用关系 |
| `SDL.dll` | machine `0x14c`（32 位）；7 个命名导出的有界指令图；PollEvent→PumpEvents/PeepEvents；缓存读取与计时分支 | 与 64 位主游戏进程的输入消费关系；真实加载者；间接事件后端 |
| 其他普通插件 | 文件指纹、导入/导出表；部分 `.text` 计时 IAT 引用和短例程 | 高频输入采样、延迟收益或战斗逻辑用途 |

### Unity 原生输入表面

`UnityPlayer.dll` 的 `GetRawInputData` 导入槽 RVA 为 `0x3c53ab8`，名称文件偏移为 `0x1c59f2`；`RegisterRawInputDevices` 分别为 `0x3c53aa8` / `0xf2463a`。这属于导入表证据，不是函数反汇编。Microsoft 的 [Raw Input 说明](https://learn.microsoft.com/en-us/windows/win32/inputdev/about-raw-input) 描述注册和 WM_INPUT 读取的一般 API 关系，不能替代游戏调用证据。

当前未取得注册 flags、目标设备、窗口、线程、处理频率、输入队列更新点及其与攻击/闪避/振刀状态机的关系。22 文件导入中未找到 XInput/DirectInput 命名入口；定向 XInputGetState/XInputGetKeystroke 字符串搜索未命中。SDL 的 `DirectInputCreateA` 字符串位于 `0x43286`，未追到实际解析/调用点。上述阴性结果不排除动态查找或受保护内容。

### SDL 可读调用链与架构边界

`SDL_PollEvent @ 0x6b70` 在 `0x6b76` 直接调用 `SDL_PumpEvents @ 0x6b20`，在 `0x6b99` 调用 `SDL_PeepEvents @ 0x67f0`。PumpEvents 在 `0x6b3e` 调用 `[eax+0x130]`，这是当前未解析的回调；`0x6b5f` 条件路径尾跳 `SDL_JoystickUpdate @ 0x2ba00`。未用猜测的函数名替代该回调。

`SDL_GetKeyState @ 0x6eb0` 可选写出 `0x143`，返回缓存 VA `0x68148980`；`SDL_GetMouseState @ 0x7ea0` 读全局 word/byte。它们的短函数体没有即时 OS 输入读取调用，缓存写入路径仍未知。

`SDL_GetTicks @ 0x3af20` 分支调用 timeGetTime 或 QPC；含 1000 常量和内部算术例程 `0x3c680`。`SDL_WaitEvent` 存在调用 SDL_Delay(10) 的等待分支，但不能把它解释为主游戏输入轮询周期。

虽然位于 x86_64 目录，SDL 本身为 32 位 PE；主 EXE 为 64 位。Microsoft 明确说明 [64 位进程不能直接加载 32 位 DLL 执行](https://learn.microsoft.com/en-us/windows/win32/winprog64/running-32-bit-applications)。选定的 22 个模块中未找到 SDL 静态/延迟导入者，SDL.dll 定向字符串仅命中它自身；同目录存在 32 位播放器也不证明它们使用 SDL。因此这里是安装文件中的可读输入库代码，尚非主游戏输入链证据。

### 计时导入的用途边界

`GfxReflexPluginWrapper.dll` 的 `.pdata` 范围 `[0x2194,0x2240)` 中，QPC 调用位于 RVA `0x21ea` / file offset `0x15ea`。整个短例程混合系统时间、PID、TID、QPC 和局部地址，生成值及其取反；含 `0x2b992ddfa232` 常量，表现为 CRT 安全 cookie 初始化形态。用途解释是模式推断，原始函数符号未知。不能把这样的 QPC 命中计入 Reflex 输入采样链或延迟改善证据。

## 指令边界与校验范围

- x64 普通模块只在文件可读 `.text` 中定向寻找 `FF 15/25 disp32`；从 `.pdata` RUNTIME_FUNCTION 开始解码并检查目标指令边界。未覆盖所有调用编码和动态函数指针，不声称穷尽。
- x86 SDL 从真实导出入口按条件跳转遍历，限制 2048 字节/512 条指令；函数调用不自动递归。间接目标未解、尾跳出窗口保留记录，不以首次 ret 猜整个函数范围。
- 主 EXE、UnityPlayer、GameAssembly 的 VM/保护节未反汇编。虚拟节没有磁盘字节时不让 RVA 回落到 PE 头伪造代码。
- 本批脚本成功核验 22 个固定指纹并输出 7 个 SDL 导出图；文档条目引用生成前检查真实 ID。没有运行目标 DLL 或游戏实机验证。

## 下一步

1. 获得同版本可合法使用的公开符号、普通构建或输入后端文档后，优先找 Unity Raw Input IAT 的实际可读调用者。
2. 若普通模块出现确定的 SDL 加载引用，沿该调用者核对角色；否则不把它连接到主游戏。SDL 内可继续定位 `+0x130` 回调赋值、缓存写入以及计时初始化。
3. 将原生采样事件连接到现有输入配置/跨状态缓存条目需要真实消费者代码；资源命名、DLL 导入、数值相似都不足以完成该连接。

## 固定文件指纹

下表仅为本轮 22 个实际读取文件；完整相对路径在 summary.json 和脚本 allowlist。插件名均位于 `NarakaBladepoint_Data/Plugins/x86_64`。

| 文件 | PE machine | SHA256 |
| --- | --- | --- |
""" + fingerprints + "\n"
    (WORKSPACE / "docs/performance/native-input.md").write_text(content, encoding="utf-8")
    return len(entries)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_root", type=Path)
    parser.add_argument("--write-docs", action="store_true", help="Regenerate only native-input.md and entries-input-native.json from this fixed snapshot.")
    args = parser.parse_args()
    root = args.game_root.resolve(strict=True)
    inventory = []
    for folder in [root, root / PLUGIN_PREFIX]:
        for path in sorted(folder.iterdir()):
            if path.is_file() and path.suffix.lower() in [".dll", ".exe", ".sys"]:
                relative = path.relative_to(root).as_posix()
                inventory.append({"file": relative, "bytes": path.stat().st_size,
                                  "content_selected": relative in SELECTED})
    report = {"schema": 1, "source_root": str(root),
        "method": "Read-only allowlisted PE analysis; no loading/execution, process access, injection or anti-cheat content inspection.",
        "tools": {"python": sys.version.split()[0], "pefile": pefile.__version__,
                  "capstone_distribution": importlib.metadata.version("capstone"), "capstone_binding": capstone.__version__},
        "inventory": inventory, "selected_files": SELECTED, "files": [inspect(name, root) for name in SELECTED]}
    report["sdl_importers_in_allowlist"] = [{"file": f["file"], "machine": f.get("machine"), "sha256": f.get("sha256"),
        "imports": [i for i in f.get("imports", []) if i["dll"].lower() == "sdl.dll"]}
        for f in report["files"] if any(i["dll"].lower() == "sdl.dll" for i in f.get("imports", []))]
    OUTPUT.mkdir(parents=True, exist_ok=True)
    destination = OUTPUT / "summary.json"
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.write_docs:
        print(json.dumps({"reference_entries": write_documents(report)}, ensure_ascii=False))
    print(json.dumps({"output": str(destination), "inventory": len(inventory), "selected": len(SELECTED),
        "matches": [{"file": f["file"], "input_timing_imports": [i["name"] for i in f.get("imports", []) if i["input_or_timing_match"]],
                     "verified_xrefs": sum(x["instruction_boundary_verified_from_pdata"] for x in f.get("iat_references", [])),
                     "input_timing_exports": [e["name"] for e in f.get("exports", []) if e["input_or_timing_match"]]}
                    for f in report["files"]]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
