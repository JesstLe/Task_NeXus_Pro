"""只读检查已固定版本的普通资源辅助 DLL；不加载或执行任何游戏代码。"""
from pathlib import Path
import argparse
import hashlib
import importlib.metadata
import json
import struct
import sys

WORKSPACE = Path(__file__).resolve().parents[2]
ARTIFACTS = WORKSPACE / "artifacts/game-research/combat"
sys.path.insert(0, str(WORKSPACE / "tools/game-research/python"))
import capstone
import pefile

EXPECTED_SHA256 = "2812f353c839312405bd69520218c4bb0c33dedf0a2650c1dc2f3531043688a0"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game_root", type=Path)
    args = parser.parse_args()
    source = args.game_root / "NarakaBladepoint_Data/Plugins/x86_64/DanluDecrypt.dll"
    raw = source.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != EXPECTED_SHA256:
        raise ValueError("DLL 指纹发生变化；固定 RVA 不再适用，停止分析。")
    pe = pefile.PE(data=raw)
    cs = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    result = {
        "source": str(source.resolve()), "sha256": digest, "bytes": len(raw),
        "analysis": "仅静态反汇编与工作区载荷头比对；未加载 DLL、未调用导出、未执行解密。",
        "tools": {name: importlib.metadata.version(name) for name in ["pefile", "capstone"]},
        "image_base": hex(pe.OPTIONAL_HEADER.ImageBase), "regions": [],
    }
    # 边界由当前指纹对应的 ret/填充区复核；内部例程名称是研究标签，不是原始符号。
    for name, start, end in [
        ("decrypt_from_buffer_to_buffer", 0x1000, 0x118A),
        ("internal_stream_loop", 0x11E0, 0x127D),
        ("internal_state_init", 0x1280, 0x136F),
    ]:
        instructions = [{
            "rva": hex(i.address), "offset": hex(pe.get_offset_from_rva(i.address)),
            "bytes": i.bytes.hex(" "), "mnemonic": i.mnemonic, "operands": i.op_str,
        } for i in cs.disasm(pe.get_data(start, end-start), start)]
        if not instructions or instructions[-1]["mnemonic"] != "ret":
            raise ValueError(f"{name} 的既定末尾不是 ret，停止。")
        result["regions"].append({"name": name, "start": hex(start), "end_exclusive": hex(end), "instructions": instructions})
    pointer = struct.unpack("<Q", pe.get_data(0x4008, 8))[0]
    magic_rva = pointer - pe.OPTIONAL_HEADER.ImageBase
    magic = pe.get_string_at_rva(magic_rva)
    if magic != b"encrypt_rc4_file":
        raise ValueError("常量不符合已核验的输入格式。")
    result["magic"] = {
        "pointer_rva": "0x4008", "string_rva": hex(magic_rva),
        "offset": hex(pe.get_offset_from_rva(magic_rva)), "bytes": magic.hex(),
        "text": magic.decode("ascii"), "requires_trailing_nul": True,
    }
    result["target_payloads"] = []
    for target in json.loads((ARTIFACTS / "target-xls.json").read_text(encoding="utf-8")):
        payload_path = (WORKSPACE / target["export"]).resolve()
        if not payload_path.is_relative_to(ARTIFACTS.resolve()):
            raise ValueError("载荷路径超出工作区派生证据目录。")
        payload = payload_path.read_bytes()
        payload_sha = hashlib.sha256(payload).hexdigest()
        if payload_sha != target["sha256"] or len(payload) != target["bytes"]:
            raise ValueError(f"{target['name']} 载荷与提取记录不一致。")
        result["target_payloads"].append({
            "name": target["name"], "path": target["export"], "bytes": len(payload),
            "sha256": payload_sha, "magic_match": payload.startswith(magic + b"\0"),
            "head32": payload[:32].hex(), "first_embedded_magic_offset": payload.find(magic + b"\0"),
        })
    result["imports"] = [{
        "dll": entry.dll.decode(),
        "functions": [{"name": (x.name or b"").decode(), "rva": hex(x.address - pe.OPTIONAL_HEADER.ImageBase)} for x in entry.imports],
    } for entry in pe.DIRECTORY_ENTRY_IMPORT]
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    output = ARTIFACTS / "danlu-static.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(output), "dll_sha256": digest, "magic": result["magic"], "target_payloads": result["target_payloads"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
