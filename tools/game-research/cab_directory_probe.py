"""Find exact external CAB identities by inspecting only bounded bundle metadata.

Does not decode resource payload blocks. Priority is based on the first indexed
asset path; scanning stops once the explicit CAB targets are found. Every read
bundle is recorded so directory coverage is not confused with full extraction.
"""
from pathlib import Path
from collections import Counter
import hashlib
import json
import re
import struct
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
GAME = Path(r"D:\Games\yjwj\Naraka\program")
BASE = ROOT / "artifacts/game-research/combat"
OUT = ROOT / "artifacts/game-research/cab-directories"
MIB = 1024 * 1024
TARGETS = {"cab-e15dc1efac9670ca4dc3d3d074edd0b0", "cab-5d283f70cd4f69fefe7293c1f3e344e1", "cab-bfb8b979a2516848bc4ba6d2d504e7ee"}
sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent / "python")]
import lz4.block
from action_probe import read_index_string


def sha(data):
    return hashlib.sha256(data).hexdigest()


def inspect(record):
    source = GAME / "NarakaBladepoint_Data/StreamingAssets" / record["bundle"]
    stat = source.stat()
    if stat.st_size != record["declared_size"]:
        raise ValueError("Source size differs from index")
    with source.open("rb") as f:
        header = f.read(4096)
        if header[:12] != bytes.fromhex("151e1c0d0d23210000000007"):
            raise ValueError("Not the observed ordinary resource header")
        at = header.index(0, 12) + 1
        end = header.index(0, at)
        total, packed_size, raw_size, flags = struct.unpack_from(">QIII", header, end + 1)
        packed_size -= 150
        raw_size -= 130
        if flags != 0x246 or not 0 < packed_size <= 4*MIB or not 0 < raw_size <= 4*MIB or raw_size % 4096:
            raise ValueError("Directory bounds/flags differ")
        data_start = (4096 + packed_size + 4095) // 4096 * 4096
        padding_bytes = data_start - 4096 - packed_size
        if total != stat.st_size + 30 and not (packed_size <= 4096 and total == stat.st_size + 30 - padding_bytes):
            raise ValueError("Unknown total-length relation")
        f.seek(4096)
        packed = f.read(packed_size)
        padding = f.read(padding_bytes)
    if len(packed) != packed_size or len(padding) != padding_bytes or any(padding):
        raise ValueError("Directory read/zero padding failed")
    info = lz4.block.decompress(packed, uncompressed_size=raw_size)
    if len(info) != raw_size:
        raise ValueError("Directory decoded size differs")
    n = struct.unpack_from(">I", info, 16)[0]
    if n > 200000 or 24 + n*10 > len(info):
        raise ValueError("Block metadata exceeds bound")
    disk, decoded = data_start, 0
    blocks = []
    for i in range(n):
        us, cs, fl = struct.unpack_from(">IIH", info, 20 + i*10)
        if not 0 < min(us, cs) or max(us, cs) > 16*MIB or fl not in (0, 6):
            raise ValueError("Block dimensions/flags differ")
        blocks.append({"file_offset": disk, "decoded_offset": decoded, "compressed_bytes": cs, "decoded_bytes": us, "flags": fl})
        disk += (cs + 4095) // 4096 * 4096
        decoded += us
    if disk != stat.st_size or decoded > 8*1024*MIB:
        raise ValueError("Block metadata does not cover file")
    pos = 20 + n*10
    nodes_n = struct.unpack_from(">I", info, pos)[0]
    pos += 4
    if nodes_n > 256:
        raise ValueError("Too many node descriptors")
    nodes, covered = [], 0
    for _ in range(nodes_n):
        start, size, fl = struct.unpack_from(">QQI", info, pos)
        pos += 20
        end = info.index(0, pos)
        name = info[pos:end].decode("ascii", "strict")
        pos = end + 1
        if not re.fullmatch(r"CAB-[0-9a-f]{32}(?:\.resS)?", name) or start != covered:
            raise ValueError("Node name/coverage differs")
        covered += size
        nodes.append({"name": name, "offset": start, "bytes": size, "flags": fl})
    if covered != decoded or any(info[pos:]):
        raise ValueError("Node coverage/directory tail differs")
    if source.stat().st_mtime_ns != stat.st_mtime_ns:
        raise ValueError("Source changed while metadata was read")
    return {"source": str(source), "source_bytes": stat.st_size, "source_mtime_ns": stat.st_mtime_ns,
            "bundle": record["bundle"], "index_md5": record["md5"], "index_data_bundle_offset": record["index_offset"],
            "header_sha256": sha(header), "directory_packed_sha256": sha(packed), "directory_decoded_sha256": sha(info),
            "source_bytes_read": len(header)+len(packed)+len(padding), "nodes": nodes, "blocks": blocks,
            "total_decoded": decoded, "payload_blocks_read": 0, "source_full_hash_checked": False}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    index = (BASE / "appres-index.dat").read_bytes()
    audit = json.loads((BASE / "index-audit.json").read_text(encoding="utf-8"))
    if sha(index) != audit["entry_sha256"]:
        raise ValueError("Reused AppRes index changed")
    records = []
    for m in re.finditer(rb"\x20[0-9a-f]{32}\x20[0-9a-f]{32}", index):
        name, pos, start = read_index_string(index, m.end()+4)
        if not re.fullmatch(r"[a-z0-9]/[a-z0-9]/[a-z0-9_]+", name):
            continue
        sentinel, flags, count = struct.unpack_from("<iiH", index, pos)
        if sentinel != -1 or flags != 2:
            continue
        first, _, _ = read_index_string(index, pos+10) if count else ("", 0, 0)
        priority = 0 if first.endswith(".anim") else 1 if "/animation/" in first or "/animclip" in first else 2 if "fxattack" in first else 3 if "wanxiang" in first or "zhumu" in first else 4
        records.append({"bundle": name, "index_offset": start, "declared_size": struct.unpack_from("<I", index, m.end())[0],
                        "md5": index[m.end()-32:m.end()].decode("ascii"), "first_asset": first, "priority": priority})
    records.sort(key=lambda r:(r["priority"], r["bundle"]))
    found, counts, samples = {}, Counter(), []
    elapsed = time.monotonic()
    read_bytes = 0
    with (OUT / "scan-records.jsonl").open("w", encoding="utf-8") as log:
        for i, record in enumerate(records):
            try:
                info = inspect(record)
                counts["metadata_valid"] += 1
                read_bytes += info["source_bytes_read"]
                log.write(json.dumps({k:v for k,v in info.items() if k != "blocks"}, ensure_ascii=False) + "\n")
                for node in info["nodes"]:
                    if node["name"].casefold() in TARGETS:
                        found[node["name"].casefold()] = info
                        (OUT / (node["name"] + ".directory.json")).write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                        print(json.dumps({"found": node["name"], "bundle": record["bundle"], "source_bytes": info["source_bytes"], "decoded_bytes": info["total_decoded"]}), flush=True)
            except (ValueError, OSError, struct.error, UnicodeDecodeError) as error:
                counts["metadata_rejected"] += 1
                failure = {"bundle": record["bundle"], "error": str(error)}
                log.write(json.dumps(failure, ensure_ascii=False) + "\n")
                if len(samples) < 20:
                    samples.append(failure)
            if (i+1) % 500 == 0:
                log.flush()
                print(json.dumps({"inspected": i+1, "index_records": len(records), "found": len(found), "elapsed_s": round(time.monotonic()-elapsed,1)}), flush=True)
            if set(found) == TARGETS:
                break
    report = {"probe_sha256": sha(Path(__file__).read_bytes()), "index_sha256": sha(index), "index_records": len(records),
              "inspected_records": i+1, "source_bytes_read_on_valid_metadata": read_bytes, "counts": dict(counts),
              "targets": sorted(TARGETS), "found": {k:{x:y for x,y in v.items() if x != "blocks"} for k,v in found.items()},
              "missing_targets": sorted(TARGETS-set(found)), "rejection_samples": samples,
              "elapsed_s": time.monotonic()-elapsed, "scope": "Only bounded header/directory reads; payload blocks not decoded, no full source-file hash verification"}
    (OUT / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"inspected": i+1, "found": len(found), "missing": report["missing_targets"], "counts": dict(counts)}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
