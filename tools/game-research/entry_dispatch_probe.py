"""Recover one initial indirect target from verified code, data and relocations."""
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/game-research/core-static"
GAME = Path(r"D:\Games\yjwj\Naraka\program")
sys.path.insert(0, str(Path(__file__).parent))
from core_static_probe import map_rva, candidate_graph
from entry_dispatch_model import preferred_stream_pointer, first_dispatch, first_context_transfer
import pefile


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    report = read(OUT / "GameAssembly.dll.json")
    data = (GAME / report["file"]).read_bytes()
    if sha(data) != report["sha256"]:
        raise ValueError("Fixed core PE changed")
    layout = report["layout"]
    by_rva = {int(i["rva"], 16): i for b in report["graph"]["blocks"] for i in b["instructions"]}
    # Pin the projection to this exact binary and these observed instructions.
    roles = [(0x12409e61, "push", "0x55492443"), (0x12409e66, "call", "0x197c5493"),
             (0x197c54d5, "movabs", "rbx, 0"), (0x197c54f1, "mov", "r10, qword ptr [rsp + 0x90]"),
             (0x197c54fd, "bswap", "r10d"), (0x197c550a, "not", "r10d"), (0x197c5519, "sub", "r10d, 0x78c27115"),
             (0x197c552a, "bswap", "r10d"), (0x197c5534, "lea", "r10, [r10 + rbx]"),
             (0x197c5541, "movabs", "r8, 0x100000000"), (0x197c5556, "lea", "r10, [r10 + r8]"),
             (0x197c555d, "mov", "r9, rsp"), (0x197c556a, "sub", "rsp, 0x180"), (0x197c5571, "and", "rsp, 0xfffffffffffffff0"),
             (0x197c557d, "mov", "rdi, r10"), (0x197c5580, "movabs", "r11, 0"), (0x197c558e, "sub", "rdi, r11"),
             (0x197c5591, "lea", "rsi, [rip - 7]"), (0x197c559b, "sub", "r10, 4"), (0x197c55a5, "mov", "ebx, dword ptr [r10]"),
             (0x19842b89, "xor", "ebx, edi"), (0x19842b8c, "add", "ebx, 0x2bfd132e"), (0x19842b92, "neg", "ebx"),
             (0x19842b94, "not", "ebx"), (0x197c7c5b, "neg", "ebx"), (0x197c7c61, "push", "rdi"),
             (0x197c7c62, "xor", "dword ptr [rsp], ebx"), (0x197c7c65, "pop", "rdi"),
             (0x197c7c66, "movsxd", "rbx, ebx"), (0x197c7c69, "add", "rsi, rbx"), (0x197c7c6c, "jmp", "rsi")]
    projection = []
    for rva, mnemonic, operands in roles:
        i = by_rva[rva]
        if (i["mnemonic"], i["operands"]) != (mnemonic, operands):
            raise ValueError("Instruction projection changed")
        off = int(i["file_offset"], 16)
        if data[off:off + len(bytes.fromhex(i["bytes"]))].hex() != i["bytes"]:
            raise ValueError("Instruction source differs")
        projection.append(i)
    initial = next(b for b in report["graph"]["blocks"] if b["rva"] == "0x197c5493")
    prefix = [i for i in initial["instructions"] if int(i["rva"], 16) < 0x197c54f1]
    pushes = [i for i in prefix if i["mnemonic"] in ("push", "pushfq")]
    if len(pushes) != 17:
        raise ValueError("Stack seed projection changed")
    if pushes[-1]["operands"] != "rbx" or not 0x197c54d5 < int(pushes[-1]["rva"], 16) < 0x197c54f1:
        raise ValueError("Top saved stack value is not the relocated zero immediate")
    pe = pefile.PE(data=data, fast_load=True)
    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_BASERELOC"]])
    relocations = {e.rva: e.type for b in pe.DIRECTORY_ENTRY_BASERELOC for e in b.entries}
    relocation_slots = [0x197c54d7, 0x197c5582]
    if any(relocations.get(rva) != 10 for rva in relocation_slots):
        raise ValueError("Expected DIR64 relocation absent")
    seed = struct.unpack_from("<I", data, int(by_rva[0x12409e61]["file_offset"], 16) + 1)[0]
    pointer = preferred_stream_pointer(seed)
    source_rva = pointer - 4 - int(layout["image_base"], 16)
    mapping = map_rva(layout, source_rva, 4)
    if not mapping["file_backed"]:
        raise ValueError("Encoded DWORD not file-backed")
    cipher = struct.unpack_from("<I", data, mapping["file_offset"])[0]
    result = first_dispatch(seed, cipher, int(layout["image_base"], 16), 0x197c5591)
    target = int(result["target_rva"], 16)
    if target != 0x1984d83a or not map_rva(layout, target)["file_backed"]:
        raise ValueError("Dispatch did not resolve expected actual bytes")
    graph = candidate_graph(data, layout, [target], {}, 32, 2048)
    save("main-first-target.json", {"file": report["file"], "sha256": report["sha256"], "root_kind": "algebraically_resolved_initial_dispatch", "graph": graph})
    handler_by_rva = {int(i["rva"], 16): i for b in graph["blocks"] for i in b["instructions"]}
    handler_roles = [(0x1984d83a, "mov", "rbx, qword ptr [r9]"), (0x1984d844, "add", "r9, 8"), (0x1984d84b, "sub", "r10, 1"),
                     (0x1984d85a, "movzx", "edx, byte ptr [r10]"), (0x1984d866, "xor", "dl, dil"), (0x1984d870, "ror", "dl, 1"),
                     (0x1984d87d, "xor", "dl, 0xe"), (0x1984d884, "rol", "dl, 1"), (0x1984d889, "add", "dl, 0xef"),
                     (0x1984d88c, "xor", "dil, dl"), (0x1984d897, "mov", "qword ptr [rsp + rdx], rbx"),
                     (0x1984d8a6, "sub", "r10, 4"), (0x1984d8b0, "mov", "ebp, dword ptr [r10]"),
                     (0x1984d8b3, "xor", "ebp, edi"), (0x1984d8b5, "not", "ebp"), (0x1984d8b7, "add", "ebp, 0xbcb4cf8"),
                     (0x1984d8bd, "bswap", "ebp"), (0x1984d8c7, "not", "ebp"), (0x1984d8cd, "push", "rdi"),
                     (0x1984d8ce, "rol", "dil, 0x83"), (0x1984d8d2, "xor", "dword ptr [rsp], ebp"), (0x1984d8db, "pop", "rdi"),
                     (0x1984d8dc, "movsxd", "rbp, ebp"), (0x1984d8df, "add", "rsi, rbp"), (0x198db6d9, "jmp", "rsi")]
    handler_projection = []
    for rva, mnemonic, operands in handler_roles:
        i = handler_by_rva[rva]
        if (i["mnemonic"], i["operands"]) != (mnemonic, operands):
            raise ValueError("First context-transfer projection changed")
        handler_projection.append(i)
    byte_rva, next_word_rva = source_rva - 1, source_rva - 5
    byte_mapping, word_mapping = map_rva(layout, byte_rva), map_rva(layout, next_word_rva, 4)
    operand = data[byte_mapping["file_offset"]]
    next_word = struct.unpack_from("<I", data, word_mapping["file_offset"])[0]
    transfer = first_context_transfer(result, operand, next_word)
    if transfer["context_frame_offset"] != 0x40 or transfer["target_rva"] != "0x1988dfcf":
        raise ValueError("Unexpected context slot or next target")
    next_graph = candidate_graph(data, layout, [int(transfer["target_rva"], 16)], {}, 32, 2048)
    save("main-second-target.json", {"file": report["file"], "sha256": report["sha256"], "root_kind": "algebraically_resolved_context_transfer_dispatch", "graph": next_graph})
    output = {"probe_sha256": sha(Path(__file__).read_bytes()), "model_sha256": sha(Path(__file__).with_name("entry_dispatch_model.py").read_bytes()),
              "core_probe_sha256": sha(Path(__file__).with_name("core_static_probe.py").read_bytes()), "source_file": report["file"], "source_sha256": report["sha256"],
              "instruction_projection": projection, "callee_pushes_before_seed_read": pushes,
              "stack_argument_derivation": {"pushes": 17, "stack_bytes": 17 * 8, "read_displacement": 0x90, "relative_to_callee_entry_rsp": 0x90 - 17 * 8,
                                            "meaning": "+8 points to entry push-imm, after call pushed its return address; no return assumed",
                                            "saved_stack_top": "relocated rbx zero immediate", "saved_stack_base_register": "r9", "scratch_stack_allocation": 0x180,
                                            "scratch_stack_alignment": 16},
              "relocations": [{"rva": hex(rva), "type": relocations[rva], "file_offset": hex(map_rva(layout, rva, 8)["file_offset"]),
                               "on_disk_u64": str(struct.unpack_from("<Q", data, map_rva(layout, rva, 8)["file_offset"])[0])} for rva in relocation_slots],
              "entry_seed_u32": seed, "encoded_dword": {"rva": hex(source_rva), "file_offset": hex(mapping["file_offset"]), "raw_hex": data[mapping["file_offset"]:mapping["file_offset"] + 4].hex(), "value_u32": cipher},
              "result": result, "target_mapping": map_rva(layout, target),
              "target_graph": {"blocks": len(graph["blocks"]), "instructions": graph["instruction_count"], "stops": [b["stop"] for b in graph["blocks"] if b["stop"] not in ("direct_jump", "direct_call")], "truncated": graph["truncated"]},
              "first_context_transfer": {"instruction_projection": handler_projection, "operand_byte": {"rva": hex(byte_rva), "file_offset": hex(byte_mapping["file_offset"]), "value": operand},
                                         "next_encoded_word": {"rva": hex(next_word_rva), "file_offset": hex(word_mapping["file_offset"]), "value_u32": next_word},
                                         "result": transfer, "next_target_mapping": map_rva(layout, int(transfer["target_rva"], 16)),
                                         "known_state_at_next_target": {"rsi_rva": transfer["target_rva"], "r10_current_rva": hex(next_word_rva),
                                                                        "rdi_key_hex": transfer["rolling_key_hex"], "r9_relative_to_saved_stack_start": 8,
                                                                        "scratch_frame_stores": [{"offset": "0x40", "bytes": 8, "value_symbol": "DIR64_load_delta"}],
                                                                        "limits": "Key hex is an integer, not a memory address; other incoming values/flags and later branches remain unproven."},
                                         "next_graph": {"blocks": len(next_graph["blocks"]), "instructions": next_graph["instruction_count"], "truncated": next_graph["truncated"]}},
              "limits": ["Only the fixed main GameAssembly entry, initial dispatch and one context transfer are reconstructed.",
                         "DIR64 deltas are modeled algebraically, not a runtime load or emulation.",
                         "No original gameplay method, metadata reader, full VM semantics or combat window recovered."]}
    save("dispatch-reconstruction.json", output)
    print(json.dumps({"resolved_initial_target": result["target_rva"], "context_slot": transfer["context_frame_offset"], "next_target": transfer["target_rva"], "target_graph": output["target_graph"], "next_graph": output["first_context_transfer"]["next_graph"]}))


if __name__ == "__main__":
    main()
