"""Read-only audio configuration and selected ordinary Wwise native functions."""
from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).with_name("python")))
import capstone
import pefile
import UnityPy

ART = ROOT / "artifacts/game-research/audio"
CAB = ROOT / "artifacts/game-research/combat/a89c86ec6df2a5d1/CAB-51bb9f485c2ef7121c1548b6fc4e670b"
DLL = Path(r"D:\Games\yjwj\Naraka\program\NarakaBladepoint_Data\Plugins\x86_64\AkSoundEngine.dll")
EXPECTED_CAB = "f6e06ef65ff07cf78b1e87c14a6661edfa18227047bb4a6f12fdfbcc66c0a17d"
EXPECTED_DLL = "c99b877750890af46e6e5dfde67d9f98811f9697bdecf911f5e8760d15795373"
ASSETS = ["statesetsoundconfig", "soundredirect", "reference_sound_config", "audio_config_pc"]
FUNCTIONS = ["CSharp_GetIDFromString__SWIG_0", "CSharp_PostEvent__SWIG_3", "CSharp_PostEvent__SWIG_7",
             "?GetIDFromString@SoundEngine@AK@@YAKPEBD@Z",
             "?GetIDFromString@SoundEngine@AK@@YAKPEB_W@Z",
             "?PostEvent@SoundEngine@AK@@YAKPEBD_KKP6AXW4AkCallbackType@@PEAUAkCallbackInfo@@@ZPEAXKPEAUAkExternalSourceInfo@@K@Z",
             "?PostEvent@SoundEngine@AK@@YAKPEB_W_KKP6AXW4AkCallbackType@@PEAUAkCallbackInfo@@@ZPEAXKPEAUAkExternalSourceInfo@@K@Z",
             "?PostEvent@SoundEngine@AK@@YAKK_KKP6AXW4AkCallbackType@@PEAUAkCallbackInfo@@@ZPEAXKPEAUAkExternalSourceInfo@@K@Z"]
# A RUNTIME_FUNCTION entry may cover only a fragment, not a whole C++ function.
# These adjacent fragments were joined after inspecting their direct branches.
JOINED_FRAGMENTS = {0x76de0: [0x76de0, 0x76dfc, 0x76e0e, 0x76e60, 0x76ec0],
                    0x76ef0: [0x76ef0, 0x76f06, 0x77000]}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ART.mkdir(parents=True, exist_ok=True)
    if sha(CAB.read_bytes()) != EXPECTED_CAB:
        raise ValueError("Previously audited gameplay CAB differs")
    env = UnityPy.load(str(CAB))
    configs = []
    for name in ASSETS:
        path = "assets/res/gameplayconfig/" + name + ".asset"
        obj = env.container[path].deref()
        record = {"path": path, "path_id": str(obj.path_id), "byte_offset": hex(obj.byte_start),
                  "byte_size": obj.byte_size, "object_sha256": sha(obj.get_raw_data())}
        try:
            tree = obj.read_typetree(check_read=True)
            record.update(fully_read=True, tree=tree)
            structure = obj.dump_typetree_structure()
            (ART / (name + ".typetree.txt")).write_text(structure, encoding="utf-8")
        except Exception as error:
            record.update(fully_read=False, error=str(error))
        (ART / (name + ".json")).write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        configs.append(record)
    raw = DLL.read_bytes()
    if sha(raw) != EXPECTED_DLL:
        raise ValueError("DLL changed; reviewed fragment ranges no longer apply")
    pe = pefile.PE(data=raw, fast_load=True)
    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_EXPORT"],
                                        pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_EXCEPTION"],
                                        pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
    exports = {e.name.decode("ascii"): e for e in pe.DIRECTORY_ENTRY_EXPORT.symbols if e.name}
    # 从真实导入表解析 RIP 相对调用；名称不能仅靠调用位置猜测。
    imports = {item.address - pe.OPTIONAL_HEADER.ImageBase:
               {"dll": desc.dll.decode("ascii"),
                "symbol": item.name.decode("ascii") if item.name else f"ordinal:{item.ordinal}"}
               for desc in pe.DIRECTORY_ENTRY_IMPORT for item in desc.imports}
    ends = {e.struct.BeginAddress: e.struct.EndAddress for e in pe.DIRECTORY_ENTRY_EXCEPTION}
    disassembler = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    disassembler.detail = True
    functions = []
    for name in FUNCTIONS:
        export = exports[name]
        start = export.address
        end = ends.get(start)
        fragments = JOINED_FRAGMENTS.get(start, [start] if end is not None else [])
        for i, fragment in enumerate(fragments):
            if fragment not in ends or (i and ends[fragments[i - 1]] != fragment):
                raise ValueError("Reviewed adjacent fragment sequence differs")
        if fragments:
            end = ends[fragments[-1]]
        # Leaf jump stubs can have no unwind entry; retain a bounded excerpt.
        region_end = end if end is not None else start + 96
        if region_end - start > 4096:
            raise ValueError("Unexpectedly large selected function")
        instructions = []
        for i in disassembler.disasm(pe.get_data(start, region_end - start), start):
            instruction = {"rva": hex(i.address), "file_offset": hex(pe.get_offset_from_rva(i.address)),
                           "bytes": i.bytes.hex(" "), "mnemonic": i.mnemonic, "operands": i.op_str}
            if (i.mnemonic in ("call", "jmp") and i.operands
                    and i.operands[0].type == capstone.x86.X86_OP_MEM
                    and i.operands[0].mem.base == capstone.x86.X86_REG_RIP):
                slot = i.address + i.size + i.operands[0].mem.disp
                instruction["indirect_slot_rva"] = hex(slot)
                if slot in imports:
                    instruction["import"] = imports[slot]
            instructions.append(instruction)
            if end is None and i.mnemonic in ("ret", "jmp"):
                break
        total = sum(len(bytes.fromhex(i["bytes"])) for i in instructions)
        if end is not None and total != end - start:
            raise ValueError("Disassembler did not consume complete unwind-described region")
        functions.append({"export": name, "rva": hex(start), "file_offset": hex(pe.get_offset_from_rva(start)),
                          "boundary_source": "reviewed adjacent .pdata fragments" if len(fragments) > 1 else ".pdata region (not automatically whole function)" if end is not None else "bounded leaf-stub excerpt",
                          "unwind_regions": [{"begin": hex(f), "end_exclusive": hex(ends[f])} for f in fragments],
                          "end_exclusive": hex(start + total), "snippet_sha256": sha(pe.get_data(start, total)),
                          "instructions": instructions})
    report = {"source": str(DLL), "sha256": sha(raw), "source_bytes": len(raw),
              "analysis": "Static PE/export/unwind/disassembly only; no game DLL was loaded or called.",
              "cab": str(CAB), "cab_sha256": EXPECTED_CAB, "configs": configs, "functions": functions}
    (ART / "audio-probe.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"configs": [{"name": a["path"], "fully_read": a["fully_read"],
                   "keys": list(a.get("tree", {}))} for a in configs], "functions": [
                   {k: f[k] for k in ("export", "rva", "end_exclusive", "boundary_source")} for f in functions],
                   "source_sha256": report["sha256"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
