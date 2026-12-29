"""Bounded core PE byte/control-flow audit and two metadata-file comparison.

Reads original files only. No loading DLLs, emulation, injection or game start.
Decoded blocks are reachable-address candidates, not restored game methods.
"""
from collections import Counter, deque
from pathlib import Path
import argparse
import hashlib
import importlib.metadata
import json
import math
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/game-research"
OUT = ART / "core-static"
GAME = Path(r"D:\Games\yjwj\Naraka\program")
PE_NAMES = ["GameAssembly.dll", "GameAssembly_Super.dll", "GameAssembly_Super_IBT.dll", "UnityPlayer.dll", "UnityPlayer_LVB.dll", "UnityPlayer_LVB_IBT.dll"]
META_NAMES = ["NarakaBladepoint_Data/il2cpp_data/Metadata/global-metadata.dat", "NarakaBladepoint_Data/il2cpp_data_super/Metadata/global-metadata.dat"]
MAGIC = bytes.fromhex("af1bb1fa")
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent / "python"))
from pe_byte_map import map_rva
import pefile
import capstone as cs
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_REG_RIP
import numpy as np


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(name, data):
    (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def layout_of(pe, length):
    return {"file_size": length, "image_size": pe.OPTIONAL_HEADER.SizeOfImage, "header_size": pe.OPTIONAL_HEADER.SizeOfHeaders,
            "image_base": hex(pe.OPTIONAL_HEADER.ImageBase), "entry_rva": pe.OPTIONAL_HEADER.AddressOfEntryPoint,
            "sections": [{"name": s.Name.rstrip(b"\0").decode("ascii", "replace"), "rva": s.VirtualAddress, "virtual_size": s.Misc_VirtualSize,
                          "raw_offset": s.PointerToRawData, "raw_size": s.SizeOfRawData, "characteristics": s.Characteristics} for s in pe.sections]}


def tls_info(pe, layout, data):
    directory = pe.OPTIONAL_HEADER.DATA_DIRECTORY[9]
    if not directory.VirtualAddress:
        return {"present": False, "callbacks": []}
    result = {"present": True, "directory_rva": hex(directory.VirtualAddress), "directory_size": directory.Size, "callbacks": []}
    mapping = map_rva(layout, directory.VirtualAddress, 40)
    result["mapping"] = mapping
    if not mapping["file_backed"]:
        return result
    values = struct.unpack_from("<4Q2I", data, mapping["file_offset"])
    result["fields"] = {k: hex(v) for k, v in zip(("raw_start_va", "raw_end_va", "index_va", "callbacks_va", "zero_fill", "characteristics"), values)}
    pointer = values[3]
    if not pointer:
        result["terminated"] = True
        return result
    base = int(layout["image_base"], 16)
    for i in range(64):
        at = pointer - base + i * 8
        m = map_rva(layout, at, 8)
        if not m["file_backed"]:
            result.update(terminated=False, stop_reason=m["reason"], stop_table_rva=hex(at))
            break
        value = struct.unpack_from("<Q", data, m["file_offset"])[0]
        if value == 0:
            result["terminated"] = True
            break
        rva = value - base
        result["callbacks"].append({"ordinal": i, "table_rva": hex(at), "table_file_offset": hex(m["file_offset"]), "va": hex(value), "rva": hex(rva), "mapping": map_rva(layout, rva)})
    else:
        result.update(terminated=False, stop_reason="callback_bound")
    return result


def candidate_graph(data, layout, roots, iat, max_blocks, max_instructions):
    decoder = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    decoder.detail = True
    queue = deque(roots)
    queued = set(roots)
    blocks, edges, total = [], [], 0
    while queue and len(blocks) < max_blocks and total < max_instructions:
        start = queue.popleft()
        mapping = map_rva(layout, start)
        row = {"rva": hex(start), "mapping": mapping, "instructions": []}
        if not mapping["file_backed"] or not mapping.get("executable"):
            row["stop"] = mapping.get("reason", "non_executable_file_region")
            blocks.append(row)
            continue
        offset = mapping["file_offset"]
        raw = data[offset:offset + min(1024, mapping["raw_remaining"])]
        consumed = 0
        for instruction in decoder.disasm(raw, start):
            if total >= max_instructions or len(row["instructions"]) >= 256:
                row["stop"] = "instruction_bound"
                break
            encoded = bytes(instruction.bytes)
            item = {"rva": hex(instruction.address), "va": hex(int(layout["image_base"], 16) + instruction.address),
                    "file_offset": hex(offset + consumed), "bytes": encoded.hex(), "mnemonic": instruction.mnemonic, "operands": instruction.op_str}
            consumed += instruction.size
            total += 1
            for operand in instruction.operands:
                if operand.type == X86_OP_MEM and operand.mem.base == X86_REG_RIP:
                    target = instruction.address + instruction.size + operand.mem.disp
                    ref = {"rva": hex(target), "mapping": map_rva(layout, target)}
                    if target in iat:
                        ref["iat_symbol"] = iat[target]
                    item.setdefault("rip_references", []).append(ref)
            row["instructions"].append(item)
            kind = "call" if instruction.group(cs.CS_GRP_CALL) else "jump" if instruction.group(cs.CS_GRP_JUMP) else None
            if kind:
                direct = len(instruction.operands) == 1 and instruction.operands[0].type == X86_OP_IMM
                if direct:
                    target = instruction.operands[0].imm
                    edge = {"from": hex(instruction.address), "to": hex(target), "kind": "direct_" + kind, "mapping": map_rva(layout, target)}
                    edges.append(edge)
                    if target not in queued:
                        queue.append(target)
                        queued.add(target)
                    if kind == "jump" and instruction.mnemonic != "jmp":
                        fall = instruction.address + instruction.size
                        edges.append({"from": hex(instruction.address), "to": hex(fall), "kind": "conditional_fallthrough", "mapping": map_rva(layout, fall)})
                        if fall not in queued:
                            queue.append(fall)
                            queued.add(fall)
                    row["stop"] = "direct_" + kind
                else:
                    row["stop"] = "indirect_" + kind + "_unresolved"
                if kind == "call":
                    row["unverified_call_return_continuation_rva"] = hex(instruction.address + instruction.size)
                break
            if instruction.group(cs.CS_GRP_RET) or instruction.group(cs.CS_GRP_IRET):
                row["stop"] = "return_target_unresolved"
                break
            if instruction.group(cs.CS_GRP_INT) or instruction.group(cs.CS_GRP_PRIVILEGE) or instruction.mnemonic in ("ud2", "hlt", "syscall", "sysenter"):
                row["stop"] = "exception_or_privileged_boundary"
                break
        if "stop" not in row:
            row["stop"] = "byte_window_bound" if consumed == len(raw) else "decoder_stopped"
        row.update(decoded_bytes=consumed, decoded_sha256=sha(raw[:consumed]))
        blocks.append(row)
    return {"root_rvas": [hex(x) for x in roots], "blocks": blocks, "edges": edges, "instruction_count": total,
            "bounds": {"max_blocks": max_blocks, "max_instructions": max_instructions, "max_block_bytes": 1024, "max_block_instructions": 256},
            "pending_frontier": [hex(x) for x in queue], "truncated": bool(queue),
            "limits": "Static direct-address candidates only. Calls do not assume a return; branch conditions and indirect targets are not executed or resolved."}


def entropy(raw):
    return -sum(n / len(raw) * math.log2(n / len(raw)) for n in Counter(raw).values())


def metadata_info(name, data):
    first = data[:1048576]
    blocks = Counter(first[i:i + 16] for i in range(0, len(first), 16))
    magic_key = bytes(data[i] ^ MAGIC[i] for i in range(4))
    key4_head = bytes(v ^ magic_key[i % 4] for i, v in enumerate(data[:16]))
    key8_cases = []
    for version in range(16, 32):
        expected = MAGIC + struct.pack("<I", version)
        key = bytes(x ^ y for x, y in zip(data[:8], expected))
        decoded = bytes(v ^ key[i % 8] for i, v in enumerate(data[:16]))
        offset, size = struct.unpack_from("<Ii", decoded, 8)
        key8_cases.append({"expected_version": version, "key_hex": key.hex(), "candidate_string_literal_offset": offset, "candidate_string_literal_size": size,
                           "initial_range_plausible": 8 <= offset <= len(data) and 0 <= size <= len(data) - offset})
    x = np.frombuffer(data[:65536], dtype=np.uint8)
    lags = [{"lag": lag, "equal_pairs": int(np.count_nonzero(x[:-lag] == x[lag:])), "compared_pairs": len(x) - lag} for lag in range(1, 4097)]
    best = sorted(lags, key=lambda r: r["equal_pairs"] / r["compared_pairs"], reverse=True)[:10]
    return {"file": name, "bytes": len(data), "sha256": sha(data), "head400_hex": data[:400].hex(), "tail32_hex": data[-32:].hex(),
            "standard_magic_offset": data.find(MAGIC), "size_mod_400": len(data) % 400, "entropy_first_mib": entropy(first),
            "known_strings": [{"text": t, "encoding": e, "offset": data.find(t.encode(e))} for t in ("Assembly-CSharp", "mscorlib", "UnityEngine", "System.String") for e in ("ascii", "utf-16-le")],
            "block16_first_mib": {"count": sum(blocks.values()), "unique": len(blocks), "largest_repeat": blocks.most_common(1)[0][1]},
            "lag_equality_sample_bytes": len(x), "lag_scan_range": [1, 4096], "lag_top10": best,
            "simple_header_candidates": {"single_xor_byte_can_form_magic": len(set(magic_key)) == 1, "forced_key4_hex": magic_key.hex(),
                                          "key4_candidate_version": struct.unpack_from("<i", key4_head, 4)[0], "key4_version_16_to_31": 16 <= struct.unpack_from("<i", key4_head, 4)[0] <= 31,
                                          "key8_initial_header_range_cases": key8_cases},
            "limits": "Statistics and explicit initial-header candidates only; not a format, cipher, key recovery or metadata reconstruction."}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--max-blocks", type=int, default=128)
    ap.add_argument("--max-instructions", type=int, default=4096)
    args = ap.parse_args()
    if not 1 <= args.max_blocks <= 1024 or not 1 <= args.max_instructions <= 32768:
        raise ValueError("Bounds outside allowed offline budget")
    OUT.mkdir(parents=True, exist_ok=True)
    expected = {r["file"]: r["sha256"] for r in read(ART / "probe.json")["files"] if r.get("sha256")}
    reports = []
    for name in PE_NAMES:
        data = (GAME / name).read_bytes()
        if sha(data) != expected[name]:
            raise ValueError("Original PE fingerprint changed")
        pe = pefile.PE(data=data, fast_load=True)
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_EXPORT"], pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
        if pe.FILE_HEADER.Machine != 0x8664:
            raise ValueError("Audit only supports observed AMD64 images")
        layout = layout_of(pe, len(data))
        exports = [{"name": e.name.decode("ascii", "replace") if e.name else None, "ordinal": e.ordinal, "rva": hex(e.address),
                    "forwarder": e.forwarder.decode("ascii", "replace") if e.forwarder else None, "mapping": map_rva(layout, e.address)} for e in pe.DIRECTORY_ENTRY_EXPORT.symbols]
        iat = {i.address - pe.OPTIONAL_HEADER.ImageBase: {"dll": d.dll.decode("ascii", "replace"), "symbol": i.name.decode("ascii", "replace") if i.name else f"ordinal:{i.ordinal}"}
               for d in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []) for i in d.imports}
        tls = tls_info(pe, layout, data)
        roots = [layout["entry_rva"]] + [int(c["rva"], 16) for c in tls["callbacks"] if c["mapping"]["file_backed"]]
        graph = candidate_graph(data, layout, list(dict.fromkeys(roots)), iat, args.max_blocks, args.max_instructions)
        report = {"file": name, "bytes": len(data), "sha256": expected[name], "layout": layout, "exports": exports, "tls": tls,
                  "iat": [{"rva": hex(k), **v} for k, v in iat.items()], "graph": graph}
        save(name + ".json", report)
        reports.append({"file": name, "sha256": expected[name], "entry_rva": hex(layout["entry_rva"]), "entry_mapping": map_rva(layout, layout["entry_rva"]),
                        "exports": len(exports), "file_backed_exports": sum(x["mapping"]["file_backed"] for x in exports),
                        "export_mapping_reasons": dict(Counter(x["mapping"].get("reason", "file_backed") for x in exports)),
                        "tls_callbacks": len(tls["callbacks"]), "candidate_blocks": len(graph["blocks"]), "instructions": graph["instruction_count"],
                        "stop_reasons": dict(Counter(x["stop"] for x in graph["blocks"])), "truncated": graph["truncated"]})
    metadata, blobs = [], []
    for name in META_NAMES:
        data = (GAME / name).read_bytes()
        if sha(data) != expected[name]:
            raise ValueError("Original metadata fingerprint changed")
        metadata.append(metadata_info(name, data))
        blobs.append(data)
    a, b = blobs
    at, minimum = 20, min(len(a), len(b))
    while at < minimum:
        end = min(minimum, at + 65536)
        if a[at:end] != b[at:end]:
            at += next(i for i, (x, y) in enumerate(zip(a[at:end], b[at:end])) if x != y)
            break
        at = end
    pair = {"matching_run_from_offset20": {"start": 20, "end_exclusive": at, "bytes": at - 20},
            "same_position_samples": [{"sample_bytes": n, "equal_bytes": sum(x == y for x, y in zip(a[:n], b[:n])),
                                       "equal_aligned_16byte_blocks": sum(a[i:i + 16] == b[i:i + 16] for i in range(0, n - 15, 16)),
                                       "xor_top8": Counter(x ^ y for x, y in zip(a[:n], b[:n])).most_common(8)} for n in (65536, 1048576)],
            "header_first20_xor_hex": bytes(x ^ y for x, y in zip(a[:20], b[:20])).hex(),
            "limits": "Same-position comparisons do not identify an encryption/compression algorithm or prove a 400-byte container header."}
    save("metadata.json", {"files": metadata, "pair": pair})
    summary = {"probe_sha256": sha(Path(__file__).read_bytes()), "mapper_sha256": sha(Path(__file__).with_name("pe_byte_map.py").read_bytes()),
               "tools": {k: importlib.metadata.version(k) for k in ("pefile", "capstone", "numpy")},
               "pe_files": reports, "metadata_files": [{k: r[k] for k in ("file", "bytes", "sha256", "standard_magic_offset", "entropy_first_mib")} for r in metadata],
               "metadata_pair": pair, "limits": ["No DLL/game execution or emulation. Entry/callback/direct-edge bytes are candidates, not reconstructed methods.",
                                               "Export labels and virtual-only addresses do not provide on-disk function bodies.", "Metadata schema, deciphering, readers and core combat timing remain unrecovered."]}
    save("summary.json", summary)
    print(json.dumps({"pe_files": len(reports), "exports": sum(r["exports"] for r in reports), "file_backed_exports": sum(r["file_backed_exports"] for r in reports),
                      "candidate_blocks": sum(r["candidate_blocks"] for r in reports), "instructions": sum(r["instructions"] for r in reports), "metadata_shared_run": pair["matching_run_from_offset20"]}))


if __name__ == "__main__":
    main()
