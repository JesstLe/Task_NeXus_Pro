"""Independent PE-field/byte checks and algebraic bootstrap verification."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import math
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/game-research/core-static"
GAME = Path(r"D:\Games\yjwj\Naraka\program")
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent / "python"))
from pe_byte_map import map_rva
from entry_dispatch_model import first_dispatch, first_context_transfer
import capstone as cs
import numpy as np


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def manual_pe(raw):
    at = struct.unpack_from("<I", raw, 0x3c)[0]
    assert raw[:2] == b"MZ" and raw[at:at + 4] == b"PE\0\0"
    machine, count = struct.unpack_from("<HH", raw, at + 4)
    optional_bytes = struct.unpack_from("<H", raw, at + 20)[0]
    opt = at + 24
    assert machine == 0x8664 and struct.unpack_from("<H", raw, opt)[0] == 0x20b
    sections = []
    for i in range(count):
        off = opt + optional_bytes + i * 40
        name = raw[off:off + 8].rstrip(b"\0").decode("ascii", "replace")
        virtual_size, rva, raw_size, raw_offset = struct.unpack_from("<4I", raw, off + 8)
        flags = struct.unpack_from("<I", raw, off + 36)[0]
        sections.append({"name": name, "rva": rva, "virtual_size": virtual_size, "raw_offset": raw_offset, "raw_size": raw_size, "characteristics": flags})
    layout = {"file_size": len(raw), "image_size": struct.unpack_from("<I", raw, opt + 56)[0], "header_size": struct.unpack_from("<I", raw, opt + 60)[0],
              "image_base": hex(struct.unpack_from("<Q", raw, opt + 24)[0]), "entry_rva": struct.unpack_from("<I", raw, opt + 16)[0], "sections": sections}
    directories = [struct.unpack_from("<II", raw, opt + 112 + i * 8) for i in range(16)]
    return layout, directories


def independent_offset(layout, rva, size):
    if not 0 <= rva or rva + size > layout["image_size"]:
        return None
    if rva < layout["header_size"]:
        return rva if rva + size <= min(layout["header_size"], layout["file_size"]) else None
    match = [x for x in layout["sections"] if x["rva"] <= rva < x["rva"] + max(x["raw_size"], x["virtual_size"])]
    if len(match) != 1:
        return None
    s = match[0]
    relative = rva - s["rva"]
    if s["raw_size"] < relative + size:
        return None
    pos = s["raw_offset"] + relative
    return pos if pos + size <= layout["file_size"] else None


def safe_json(value):
    if isinstance(value, dict):
        for x in value.values():
            safe_json(x)
    elif isinstance(value, list):
        for x in value:
            safe_json(x)
    elif isinstance(value, int):
        assert abs(value) <= 2 ** 53 - 1


def main():
    summary = read(OUT / "summary.json")
    dispatch = read(OUT / "dispatch-reconstruction.json")
    for expected, name in [(summary["probe_sha256"], "core_static_probe.py"), (summary["mapper_sha256"], "pe_byte_map.py"),
                           (dispatch["probe_sha256"], "entry_dispatch_probe.py"), (dispatch["model_sha256"], "entry_dispatch_model.py"),
                           (dispatch["core_probe_sha256"], "core_static_probe.py")]:
        assert expected == sha(Path(__file__).with_name(name).read_bytes())
    decoder = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    decoder.detail = True
    instruction_checks, export_checks, tls_checks, direct_checks = 0, 0, 0, 0
    unique_addresses = set()
    loaded, layouts, directories_by_name = {}, {}, {}
    for info in summary["pe_files"]:
        raw = (GAME / info["file"]).read_bytes()
        assert sha(raw) == info["sha256"]
        report = read(OUT / (info["file"] + ".json"))
        layout, directories = manual_pe(raw)
        assert layout == report["layout"]
        loaded[info["file"]], layouts[info["file"]], directories_by_name[info["file"]] = raw, layout, directories
        export_rva, _ = directories[0]
        export_at = independent_offset(layout, export_rva, 40)
        base, function_count, name_count, address_table, _, _ = struct.unpack_from("<6I", raw, export_at + 16)
        pointer_at = independent_offset(layout, address_table, function_count * 4)
        all_rvas = struct.unpack_from("<" + "I" * function_count, raw, pointer_at)
        for e in report["exports"]:
            rva = int(e["rva"], 16)
            assert all_rvas[e["ordinal"] - base] == rva
            expected = independent_offset(layout, rva, 1)
            assert expected is None and not e["mapping"]["file_backed"]
            assert e["mapping"]["reason"] == "virtual_only_no_raw_bytes"
            export_checks += 1
        assert len(report["exports"]) == info["exports"]
        tls = report["tls"]
        if tls["present"]:
            tls_rva, _ = directories[9]
            off = independent_offset(layout, tls_rva, 40)
            header = struct.unpack_from("<4Q2I", raw, off)
            assert int(tls["fields"]["callbacks_va"], 16) == header[3]
            for c in tls["callbacks"]:
                off = independent_offset(layout, int(c["table_rva"], 16), 8)
                actual_va = struct.unpack_from("<Q", raw, off)[0]
                assert actual_va == int(c["va"], 16) and int(c["rva"], 16) == actual_va - int(layout["image_base"], 16)
                assert c["mapping"]["file_backed"] == (independent_offset(layout, int(c["rva"], 16), 1) is not None)
                tls_checks += 1
            if header[3]:
                terminal = header[3] - int(layout["image_base"], 16) + len(tls["callbacks"]) * 8
                assert struct.unpack_from("<Q", raw, independent_offset(layout, terminal, 8))[0] == 0
            assert tls["terminated"]
        expected_roots = [hex(layout["entry_rva"])] + [c["rva"] for c in tls["callbacks"] if c["mapping"]["file_backed"]]
        assert report["graph"]["root_rvas"] == list(dict.fromkeys(expected_roots))
        graphs = [report["graph"]]
        if info["file"] == "GameAssembly.dll":
            graphs += [read(OUT / n)["graph"] for n in ("main-first-target.json", "main-second-target.json")]
        for graph in graphs:
            assert not graph["truncated"] and not graph["pending_frontier"]
            by_address = {}
            for block in graph["blocks"]:
                payload = b""
                for i in block["instructions"]:
                    rva = int(i["rva"], 16)
                    encoded = bytes.fromhex(i["bytes"])
                    off = independent_offset(layout, rva, len(encoded))
                    assert off == int(i["file_offset"], 16) and raw[off:off + len(encoded)] == encoded
                    assert int(i["va"], 16) == int(layout["image_base"], 16) + rva
                    decoded = list(decoder.disasm(encoded, rva))
                    assert len(decoded) == 1 and decoded[0].size == len(encoded)
                    assert (decoded[0].mnemonic, decoded[0].op_str) == (i["mnemonic"], i["operands"])
                    by_address[rva] = encoded
                    unique_addresses.add((info["file"], rva))
                    payload += encoded
                    instruction_checks += 1
                assert len(payload) == block.get("decoded_bytes", 0) and sha(payload) == block.get("decoded_sha256", sha(b""))
            for edge in graph["edges"]:
                origin = int(edge["from"], 16)
                encoded = by_address[origin]
                if encoded[0] in (0xe8, 0xe9) and len(encoded) == 5:
                    assert origin + 5 + struct.unpack_from("<i", encoded, 1)[0] == int(edge["to"], 16)
                    direct_checks += 1
                elif encoded[0] == 0xeb and len(encoded) == 2:
                    assert origin + 2 + struct.unpack_from("<b", encoded, 1)[0] == int(edge["to"], 16)
                    direct_checks += 1
    assert export_checks == 1777 and tls_checks == 9
    raw, layout = loaded["GameAssembly.dll"], layouts["GameAssembly.dll"]
    reloc_rva, reloc_size = directories_by_name["GameAssembly.dll"][5]
    at = independent_offset(layout, reloc_rva, reloc_size)
    cursor, relocations = at, {}
    while cursor < at + reloc_size:
        page, size = struct.unpack_from("<II", raw, cursor)
        assert size >= 8 and size % 2 == 0 and cursor + size <= at + reloc_size
        for (v,) in struct.iter_unpack("<H", raw[cursor + 8:cursor + size]):
            relocations[page + (v & 0xfff)] = v >> 12
        cursor += size
    for r in dispatch["relocations"]:
        rva = int(r["rva"], 16)
        assert relocations[rva] == 10 and struct.unpack_from("<Q", raw, independent_offset(layout, rva, 8))[0] == 0
    seed = dispatch["entry_seed_u32"]
    first_word = dispatch["encoded_dword"]["value_u32"]
    first_at = independent_offset(layout, int(dispatch["encoded_dword"]["rva"], 16), 4)
    assert struct.unpack_from("<I", raw, first_at)[0] == first_word
    transfer = dispatch["first_context_transfer"]
    operand = raw[independent_offset(layout, int(transfer["operand_byte"]["rva"], 16), 1)]
    next_word = struct.unpack_from("<I", raw, independent_offset(layout, int(transfer["next_encoded_word"]["rva"], 16), 4))[0]
    # Independent literal-width projection follows the native neg/not/neg
    # sequence instead of the model's closed-form 1-(x+constant).
    p = int.from_bytes(seed.to_bytes(4, "little"), "big")
    p = (~p) % (2 ** 32)
    p = (p - 0x78c27115) % (2 ** 32)
    preferred = int.from_bytes(p.to_bytes(4, "little"), "big") + 2 ** 32
    value = first_word ^ (preferred % (2 ** 32))
    value = (value + 0x2bfd132e) % (2 ** 32)
    value = (-value) % (2 ** 32)
    value = (~value) % (2 ** 32)
    value = (-value) % (2 ** 32)
    signed = struct.unpack("<i", struct.pack("<I", value))[0]
    assert value == dispatch["result"]["decoded_u32"] and signed == 557737
    assert 0x197c5591 + signed == 0x1984d83a
    key = preferred ^ value
    slot = operand ^ (key & 255)
    slot = int(f"{slot:08b}"[-1] + f"{slot:08b}"[:-1], 2)
    slot ^= 14
    slot = int(f"{slot:08b}"[1:] + f"{slot:08b}"[:1], 2)
    slot = (slot + 239) % 256
    assert slot == transfer["result"]["context_frame_offset"] == 64
    key ^= slot
    next_decoded = (~(next_word ^ (key & 0xffffffff))) % (2 ** 32)
    next_decoded = (next_decoded + 0x0bcb4cf8) % (2 ** 32)
    next_decoded = (~int.from_bytes(next_decoded.to_bytes(4, "little"), "big")) % (2 ** 32)
    next_signed = struct.unpack("<i", struct.pack("<I", next_decoded))[0]
    assert 0x1984d83a + next_signed == 0x1988dfcf and next_signed == 264085
    # Check all writes to live register families across the projected spans,
    # including partial-register writes hidden among irrelevant instructions.
    aliases = {x: root for root, names in {
        "rbx": ("rbx", "ebx", "bx", "bh", "bl"), "rdi": ("rdi", "edi", "di", "dil"),
        "rsi": ("rsi", "esi", "si", "sil"), "rdx": ("rdx", "edx", "dx", "dh", "dl"),
        "rbp": ("rbp", "ebp", "bp", "bpl"), "rsp": ("rsp", "esp", "sp", "spl")}.items() for x in names}
    for n in (9, 10):
        aliases.update({f"r{n}" + suffix: f"r{n}" for suffix in ("", "d", "w", "b")})
    def instructions_of(filename):
        g = read(OUT / filename)["graph"]
        return [next(decoder.disasm(bytes.fromhex(i["bytes"]), int(i["rva"], 16))) for b in g["blocks"] for i in b["instructions"]]
    def writes_between(trace, family, first, last):
        points = [i.address for i in trace]
        section = trace[points.index(first):points.index(last) + 1]
        return [i.address for i in section if family in {aliases.get(decoder.reg_name(r)) for r in i.regs_access()[1]}]
    first_trace = instructions_of("GameAssembly.dll.json")
    handler_trace = instructions_of("main-first-target.json")
    write_checks = [
        (first_trace, "rbx", 0x197c54d5, 0x197c5534, [0x197c54d5]),
        (first_trace, "r10", 0x197c54f1, 0x197c55a5, [0x197c54f1, 0x197c54fd, 0x197c550a, 0x197c5519, 0x197c552a, 0x197c5534, 0x197c5556, 0x197c559b]),
        (first_trace, "rdi", 0x197c557d, 0x197c7c6c, [0x197c557d, 0x197c558e, 0x197c7c65]),
        (first_trace, "rsi", 0x197c5591, 0x197c7c6c, [0x197c5591, 0x197c7c69]),
        (first_trace, "rbx", 0x197c55a5, 0x197c7c66, [0x197c55a5, 0x19842b89, 0x19842b8c, 0x19842b92, 0x19842b94, 0x197c7c5b, 0x197c7c66]),
        (handler_trace, "rdx", 0x1984d85a, 0x1984d897, [0x1984d85a, 0x1984d866, 0x1984d870, 0x1984d87d, 0x1984d884, 0x1984d889]),
        (handler_trace, "r10", 0x1984d83a, 0x198db6d9, [0x1984d84b, 0x1984d8a6]),
        (handler_trace, "rbp", 0x1984d8b0, 0x198db6d9, [0x1984d8b0, 0x1984d8b3, 0x1984d8b5, 0x1984d8b7, 0x1984d8bd, 0x1984d8c7, 0x1984d8dc]),
        (handler_trace, "rdi", 0x1984d83a, 0x1984d8b0, [0x1984d88c]),
        (handler_trace, "rdi", 0x1984d8cd, 0x1984d8db, [0x1984d8ce, 0x1984d8db])]
    for trace, family, first, last, expected in write_checks:
        assert writes_between(trace, family, first, last) == expected
    aslr = []
    base = int(layout["image_base"], 16)
    for delta in (0, 0x100000, -0x100000, 0x100000000, 0x7ff000000000 - base):
        result = first_dispatch(seed, first_word, base, 0x197c5591, delta)
        after = first_context_transfer(result, operand, next_word)
        assert result["target_rva"] == "0x1984d83a" and after["target_rva"] == "0x1988dfcf" and after["context_frame_offset"] == 64
        assert int(result["loaded_target_va"], 16) - base - delta == 0x1984d83a
        aslr.append({"load_delta": hex(delta), "loaded_target_va": result["loaded_target_va"], "same_rvas": True})
    metadata = read(OUT / "metadata.json")
    blobs = []
    for info in metadata["files"]:
        data = (GAME / info["file"]).read_bytes()
        assert sha(data) == info["sha256"] and len(data) == info["bytes"]
        assert data[:400].hex() == info["head400_hex"] and data.find(bytes.fromhex("af1bb1fa")) == -1
        hist = np.bincount(np.frombuffer(data[:1048576], dtype=np.uint8), minlength=256)
        ent = -sum(float(x) / 1048576 * math.log2(float(x) / 1048576) for x in hist if x)
        assert abs(ent - info["entropy_first_mib"]) < 1e-12
        for term in info["known_strings"]:
            assert data.find(term["text"].encode(term["encoding"])) == term["offset"] == -1
        for lag in info["lag_top10"]:
            sample = data[:65536]
            assert sum(a == b for a, b in zip(sample[:-lag["lag"]], sample[lag["lag"]:])) == lag["equal_pairs"]
        candidates = info["simple_header_candidates"]
        forced = bytes(data[i] ^ bytes.fromhex("af1bb1fa")[i] for i in range(4))
        assert forced.hex() == candidates["forced_key4_hex"] and len(set(forced)) != 1
        key4_head = bytes(data[i] ^ forced[i % 4] for i in range(8))
        key4_version = int.from_bytes(key4_head[4:8], "little", signed=True)
        assert key4_version == candidates["key4_candidate_version"] and not 16 <= key4_version <= 31 and not candidates["key4_version_16_to_31"]
        for candidate in candidates["key8_initial_header_range_cases"]:
            key = bytes.fromhex(candidate["key_hex"])
            decoded = bytes(data[i] ^ key[i % 8] for i in range(16))
            assert decoded[:4] == bytes.fromhex("af1bb1fa") and int.from_bytes(decoded[4:8], "little") == candidate["expected_version"]
            offset = int.from_bytes(decoded[8:12], "little")
            length = int.from_bytes(decoded[12:16], "little", signed=True)
            plausible = 8 <= offset <= len(data) and 0 <= length <= len(data) - offset
            assert plausible == candidate["initial_range_plausible"] is False
        blobs.append(data)
    a, b = blobs
    assert a[20:400] == b[20:400] and a[400] != b[400]
    for sample in metadata["pair"]["same_position_samples"]:
        n = sample["sample_bytes"]
        x, y = np.frombuffer(a[:n], dtype=np.uint8), np.frombuffer(b[:n], dtype=np.uint8)
        assert int(np.count_nonzero(x == y)) == sample["equal_bytes"]
        assert int(np.count_nonzero(np.all(x.reshape(-1, 16) == y.reshape(-1, 16), axis=1))) == sample["equal_aligned_16byte_blocks"]
    tiny = {"file_size": 0x400, "image_size": 0x4000, "header_size": 0x200, "sections": [
        {"name": ".text", "rva": 0x1000, "virtual_size": 0x800, "raw_size": 0, "raw_offset": 0, "characteristics": 0x20000000},
        {"name": ".packed", "rva": 0x2000, "virtual_size": 0x300, "raw_size": 0x200, "raw_offset": 0x200, "characteristics": 0x20000000}]}
    cases = []
    for rva, size, expected in [(0x100, 1, 0x100), (0x1ff, 2, None), (0x1000, 1, None), (0x2000, 1, 0x200), (0x21ff, 1, 0x3ff), (0x21ff, 2, None), (0x2200, 1, None), (0x4000, 1, None), (-1, 1, None), (0, 0, None)]:
        result = map_rva(tiny, rva, size)
        assert result.get("file_offset") == expected and result["file_backed"] == (expected is not None)
        cases.append({"rva": rva, "bytes": size, "expected_offset": expected})
    for path in OUT.glob("*.json"):
        safe_json(read(path))
    result = {"passed": True, "validator_sha256": sha(Path(__file__).read_bytes()), "original_pe_files": 6, "original_metadata_files": 2,
              "manual_export_address_checks": export_checks, "manual_tls_callback_checks": tls_checks,
              "instruction_record_byte_checks": instruction_checks, "different_instruction_addresses": len(unique_addresses), "relative_transfer_checks": direct_checks,
              "dir64_zero_immediates": 2, "literal_instruction_projection_matches": True, "live_register_write_span_checks": len(write_checks), "resolved_target_rvas": ["0x1984d83a", "0x1988dfcf"],
              "context_store_offset": slot, "aslr_algebra_cases": aslr, "mapper_boundary_cases": cases,
              "metadata_pair_byte_checks": True, "explicit_initial_xor_header_candidates_rejected": 36, "safe_json_integers": True,
              "outputs_sha256": {p.name: sha(p.read_bytes()) for p in OUT.glob("*.json") if p.name != "validation.json"},
              "limits": "On-disk structure, decoder bytes and version-specific algebra; no DLL execution/emulation, full VM or gameplay method recovery."}
    (OUT / "validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: value for k, value in result.items() if k not in ("outputs_sha256", "aslr_algebra_cases", "mapper_boundary_cases")}))


if __name__ == "__main__":
    main()
