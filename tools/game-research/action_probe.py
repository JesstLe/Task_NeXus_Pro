"""只读、有限范围的动作资源索引；不启动游戏、不加载 DLL、不访问网络。

默认只扫描显式选择的普通配置/Unity 资源；目录清单只记录文件名和大小。
输出限定在本仓库 ignored artifacts/game-research/combat，字符串仅作线索。
"""
from __future__ import annotations

import argparse
import collections
import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import re
import struct
import sys
import zipfile

BASE = Path(__file__).resolve().parents[2]
OUTPUT = BASE / "artifacts/game-research/combat"
TERMS = ["combat", "attack", "dodge", "parry", "counter", "deflect", "charge",
         "hitbox", "hurtbox", "invulner", "inputbuffer", "cancelwindow", "combo",
         "振刀", "闪避", "蓄力", "攻击", "无敌", "判定", "弹反"]
SELECTED = [
    "version.txt", "NarakaBladepoint_Data/boot.config",
    "NarakaBladepoint_Data/StreamingAssets/ani",
    "NarakaBladepoint_Data/StreamingAssets/AppRes.info",
    "NarakaBladepoint_Data/StreamingAssets/GameInit",
    "NarakaBladepoint_Data/StreamingAssets/GameVersion.info",
    "NarakaBladepoint_Data/StreamingAssets/dlcinfo",
    "NarakaBladepoint_Data/StreamingAssets/performance.json",
    "NarakaBladepoint_Data/StreamingAssets/locale/config.json",
    "NarakaBladepoint_Data/globalgamemanagers",
    "NarakaBladepoint_Data/globalgamemanagers.assets",
    "NarakaBladepoint_Data/resources.assets",
    "NarakaBladepoint_Data/sharedassets0.assets",
    "NarakaBladepoint_Data/level0",
]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def entropy(data: bytes) -> float:
    counts = collections.Counter(data)
    return -sum(n / len(data) * math.log2(n / len(data)) for n in counts.values()) if data else 0


def matches(data: bytes) -> list[dict]:
    found = []
    for term in TERMS:
        encodings = ["utf-8", "utf-16-le"]
        for encoding in encodings:
            needle = term.encode(encoding)
            pattern = re.compile(re.escape(needle), re.I if term.isascii() else 0)
            hits = list(pattern.finditer(data))
            if not hits:
                continue
            examples = []
            for match in hits[:12]:
                start = max(0, match.start() - 72)
                end = min(len(data), match.end() + 110)
                if encoding == "utf-16-le":
                    start += (match.start() - start) % 2
                    end -= (end - start) % 2
                context = data[start:end].decode(encoding, "replace")
                context = "".join(c if c.isprintable() else "·" for c in context)
                examples.append({"offset": hex(match.start()), "context_start": hex(start),
                                 "context": context})
            found.append({"term": term, "encoding": encoding, "total": len(hits), "examples": examples})
    return found


def inspect(path: Path, relative: str) -> dict:
    data = path.read_bytes()
    record = {"path": relative, "bytes": len(data), "sha256": digest(data),
              "head32": data[:32].hex(), "entropy_first_64k": entropy(data[:65536]),
              "strings": matches(data), "level": "string_or_container_only"}
    if data.startswith(b"UnityFS"):
        record["container_magic"] = "UnityFS"
    elif data.startswith(b"UnityRaw"):
        record["container_magic"] = "UnityRaw"
    else:
        record["container_magic"] = None
    return record


def read_index_string(data: bytes, position: int) -> tuple[str, int, int]:
    """只解析目录中观测到的 7bit 字节长度前缀；不推断游戏代码调用关系。"""
    length = 0
    for shift in range(0, 35, 7):
        value = data[position]
        position += 1
        length |= (value & 127) << shift
        if not value & 128:
            break
    else:
        raise ValueError("目录字符串长度前缀超限")
    if length > 4096 or position + length > len(data):
        raise ValueError("目录字符串边界异常")
    start = position
    return data[position:position + length].decode("utf-8"), position + length, start


def bundle_record(data: bytes, bundle: str) -> dict:
    """读取一个明确选中的索引记录，并验证路径数量和磁盘指纹。"""
    needle = bytes([len(bundle)]) + bundle.encode("ascii")
    prefix = data.index(needle)
    if data.find(needle, prefix + 1) != -1:
        raise ValueError("索引内包名不唯一")
    position = prefix + 1
    first_hash = data[position - 70:position - 38].decode("ascii")
    second_hash = data[position - 37:position - 5].decode("ascii")
    if not re.fullmatch("[0-9a-f]{32}", first_hash) or not re.fullmatch("[0-9a-f]{32}", second_hash):
        raise ValueError("索引记录中的 hash 字段格式不符")
    declared_size = struct.unpack_from("<I", data, position - 5)[0]
    cursor = position + len(bundle)
    sentinel, flags, count = struct.unpack_from("<iiH", data, cursor)
    cursor += 10
    if sentinel != -1 or flags != 2 or count > 10000:
        raise ValueError("不支持的索引记录结构")
    assets = []
    for _ in range(count):
        value, cursor, offset = read_index_string(data, cursor)
        if not value.startswith("assets/"):
            raise ValueError("目录资源路径前缀异常")
        assets.append({"path": value, "index_data_offset": hex(offset)})
    return {"bundle": bundle, "index_data_bundle_offset": hex(position),
            "index_record_end": hex(cursor), "asset_count": count, "assets": assets,
            "declared_size": declared_size, "index_hash_first_unknown_semantics": first_hash,
            "index_hash_second_md5": second_hash}


def extract_index(root: Path) -> bytes:
    path = root / "NarakaBladepoint_Data/StreamingAssets/AppRes.info"
    archive_bytes = path.read_bytes()
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        if len(entries) != 1 or entries[0].filename != "data" or entries[0].file_size > 128 * 1024 * 1024:
            raise ValueError("资源索引不满足单 data 条目和大小限制")
        entry = entries[0]
        data = archive.read(entry)  # zipfile 同时校验 ZIP CRC32。
    (OUTPUT / "appres-index.dat").write_bytes(data)
    (OUTPUT / "index-audit.json").write_text(json.dumps({
        "source": str(path), "sha256": digest(archive_bytes), "bytes": len(archive_bytes),
        "entry": "data", "entry_sha256": digest(data), "entry_bytes": len(data),
        "entry_crc32": hex(entry.CRC), "zip_method": entry.compress_type,
        "entry_local_header_offset": hex(entry.header_offset),
        "zip_crc_verified": True, "offset_domain": "ZIP解压后的data字节偏移，非原ZIP文件偏移"
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def header_total_relation(declared_total: int, source_size: int, compressed_info_bytes: int) -> tuple[str, int]:
    """Two observed container declarations; does not relax payload coverage checks."""
    if not 0 < compressed_info_bytes <= 65536:
        raise ValueError("块目录压缩长度超出有界范围")
    start = ((4096 + compressed_info_bytes + 4095) // 4096) * 4096
    padding = start - 4096 - compressed_info_bytes
    if declared_total == source_size + 30:
        return "source_size_plus_30", padding
    if compressed_info_bytes <= 4096 and declared_total == source_size + 30 - padding:
        return "source_size_plus_30_minus_directory_zero_padding", padding
    raise ValueError("当前样本头部总长关系未通过验证")


def decode_resource_bundle(root: Path, index: bytes, bundle: str, max_bundle_mib: int = 32, directory_only: bool = False) -> dict:
    """核验并解出当前样本的普通资源容器；只写本地派生 CAB。

    头部变换是本轮多个样本的观测，不冒充官方通用格式：声明总长+30，
    部分小目录样本再减目录零填充；两种关系保留，
    块目录压缩长+150、解压长+130，目录位于0x1000，每块4KiB对齐。
    任何边界、零填充、长度、hash不一致都停止，禁止容错输出假成功。
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent / "python"))
    import lz4.block
    if not re.fullmatch(r"[0-9a-f]/[0-9a-f]/[0-9a-f]{16}", bundle):
        raise ValueError("包路径必须是明确的普通资源索引路径")
    record = bundle_record(index, bundle)
    path = root / "NarakaBladepoint_Data/StreamingAssets" / bundle
    source_size = path.stat().st_size
    if not 1 <= max_bundle_mib <= 256 or source_size > max_bundle_mib * 1024 * 1024:
        raise ValueError("超过明确指定的单包上限，最大允许256MiB")
    source_sha, source_md5 = hashlib.sha256(), hashlib.md5()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            source_sha.update(chunk)
            source_md5.update(chunk)
        stream.seek(0)
        data = stream.read(4096)
    if source_size != record["declared_size"] or source_md5.hexdigest() != record["index_hash_second_md5"]:
        raise ValueError("资源包长度/MD5与索引不符")
    if data[:8] != bytes.fromhex("151e1c0d0d232100") or data[8:12] != struct.pack(">I", 7):
        raise ValueError("当前只接受已经观察到的样本容器头")
    cursor = data.index(0, 12) + 1
    engine_end = data.index(0, cursor)
    engine = data[cursor:engine_end].decode("ascii")
    header_at = engine_end + 1
    declared_total, declared_compressed, declared_decoded, flags = struct.unpack_from(">QIII", data, header_at)
    if flags != 0x246:
        raise ValueError("当前样本头部flags未通过验证")
    compressed_size, decoded_size = declared_compressed - 150, declared_decoded - 130
    if not 0 < compressed_size <= 65536 or not 0 < decoded_size <= 65536 or decoded_size % 4096:
        raise ValueError("当前样本块目录长度不支持")
    block_data_start = ((4096 + compressed_size + 4095) // 4096) * 4096
    total_relation, directory_zero_padding = header_total_relation(declared_total, source_size, compressed_size)
    with path.open("rb") as stream:
        stream.seek(4096)
        compressed_info = stream.read(compressed_size)
        padding = stream.read(block_data_start - 4096 - compressed_size)
    info = lz4.block.decompress(compressed_info, uncompressed_size=decoded_size)
    if len(info) != decoded_size or any(padding):
        raise ValueError("块目录长度/零填充不符")
    block_count = struct.unpack_from(">I", info, 16)[0]
    if block_count > 6000 or 20 + block_count * 10 + 4 > len(info):
        raise ValueError("块数量超出此次有界研究范围")
    blocks = [struct.unpack_from(">IIH", info, 20 + i * 10) for i in range(block_count)]
    cursor = 20 + block_count * 10
    node_count = struct.unpack_from(">I", info, cursor)[0]
    cursor += 4
    nodes = []
    for _ in range(node_count):
        offset, size, node_flags = struct.unpack_from(">QQI", info, cursor)
        cursor += 20
        end = info.index(0, cursor)
        name = info[cursor:end].decode("ascii")
        if not re.fullmatch(r"CAB-[0-9a-f]{32}(?:\.resS)?", name):
            raise ValueError("CAB 节点名称不符")
        nodes.append({"offset": offset, "bytes": size, "flags": node_flags, "name": name})
        cursor = end + 1
    if any(info[cursor:]):
        raise ValueError("块目录尾部不是已观察到的零填充")
    total_decoded = sum(block[0] for block in blocks)
    if total_decoded > 512 * 1024 * 1024:
        raise ValueError("解压总大小超过512MiB上限")
    next_offset = 0
    for node in nodes:
        if node["offset"] != next_offset:
            raise ValueError("CAB节点有未解释的空洞或重叠")
        next_offset += node["bytes"]
    if next_offset != total_decoded:
        raise ValueError("CAB节点没有覆盖全部解压数据")
    folder = OUTPUT / bundle.split("/")[-1]
    folder.mkdir(exist_ok=True)
    if directory_only:
        result = {"source": str(path), "source_sha256": source_sha.hexdigest(), "source_bytes": source_size,
                  "index_record": record, "block_count": block_count, "total_decoded": total_decoded,
                  "nodes": nodes, "directory_only": True, "block_data_start": hex(block_data_start),
                  "declared_total_relation": total_relation, "directory_zero_padding_bytes": directory_zero_padding}
        (folder / "directory-audit.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        return result
    offset = block_data_start
    decoded_offset = 0
    audit = []
    node_hashes = [hashlib.sha256() for _ in nodes]
    writers = [(folder / node["name"]).open("wb") for node in nodes]
    try:
        with path.open("rb") as stream:
            stream.seek(offset)
            for i, (uncompressed, compressed, block_flags) in enumerate(blocks):
                if max(uncompressed, compressed) > 16 * 1024 * 1024:
                    raise ValueError("单块内存超过16MiB限制")
                end = offset + compressed
                aligned_end = offset + ((compressed + 4095) // 4096) * 4096
                packed = stream.read(compressed)
                padding = stream.read(aligned_end - end)
                if len(packed) != compressed or aligned_end > source_size or any(padding):
                    raise ValueError("数据块边界/零填充异常")
                if block_flags == 0:
                    decoded = packed
                elif block_flags == 6:
                    decoded = lz4.block.decompress(packed, uncompressed_size=uncompressed)
                else:
                    raise ValueError("未经验证的数据块 flags")
                if len(decoded) != uncompressed:
                    raise ValueError("数据块解压长度与目录不符")
                audit.append({"block": i, "file_offset": hex(offset), "compressed_bytes": compressed,
                              "decoded_offset": decoded_offset, "decoded_bytes": uncompressed,
                              "flags": block_flags, "decoded_sha256": digest(decoded)})
                for j, node in enumerate(nodes):
                    start = max(decoded_offset, node["offset"])
                    stop = min(decoded_offset + uncompressed, node["offset"] + node["bytes"])
                    if start < stop:
                        piece = decoded[start - decoded_offset:stop - decoded_offset]
                        writers[j].write(piece)
                        node_hashes[j].update(piece)
                offset = aligned_end
                decoded_offset += uncompressed
    finally:
        for writer in writers:
            writer.close()
    if offset != source_size or decoded_offset != total_decoded:
        raise ValueError("最终文件结束/解压总长不符")
    for node, node_hash in zip(nodes, node_hashes):
        if (folder / node["name"]).stat().st_size != node["bytes"]:
            raise ValueError("CAB输出字节数不符")
        node["sha256"] = node_hash.hexdigest()
    result = {"source": str(path), "source_sha256": source_sha.hexdigest(), "source_bytes": source_size,
              "index_record": record, "engine_in_container_header": engine,
              "declared_header": {"total_bytes": declared_total, "compressed_info": declared_compressed,
                                  "decoded_info": declared_decoded, "flags": hex(flags)},
              "validated_info": {"file_offset": "0x1000", "compressed_bytes": compressed_size,
                                 "decoded_bytes": decoded_size, "sha256": digest(info),
                                 "declared_total_relation": total_relation, "directory_zero_padding_bytes": directory_zero_padding},
              "blocks": audit, "nodes": nodes, "total_decoded": total_decoded, "file_end_exact": True,
              "scope": "容器与资源字节已核验，游戏执行调用链尚未恢复"}
    (folder / "block-audit.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def export_text_assets(cab: Path, names: list[str]) -> list[dict]:
    """仅取派生 CAB 中明确点名的 TextAsset，避免导出整包对象树。"""
    sys.path.insert(0, str(Path(__file__).resolve().parent / "python"))
    import UnityPy
    cab = cab.resolve()
    if OUTPUT.resolve() not in cab.parents:
        raise ValueError("CAB 必须来自本轮 ignored 输出目录")
    environment = UnityPy.load(str(cab))
    selected = set(names)
    result = []
    for logical_path, reference in environment.container.items():
        if Path(logical_path).stem not in selected:
            continue
        obj = reference.deref()
        if obj.type.name != "TextAsset":
            raise ValueError("目标不是 TextAsset")
        raw = obj.get_raw_data()
        name_size = struct.unpack_from("<i", raw, 0)[0]
        name = raw[4:4 + name_size].decode("utf-8")
        if not re.fullmatch(r"[A-Za-z0-9_]+", name):
            raise ValueError("TextAsset 名称不能用于安全本地导出")
        position = ((4 + name_size + 3) // 4) * 4
        size = struct.unpack_from("<i", raw, position)[0]
        end = position + 4 + size
        if size < 0 or end > len(raw) or (end + 3) // 4 * 4 != len(raw) or any(raw[end:]):
            raise ValueError("TextAsset 载荷边界/填充不符")
        payload = raw[position + 4:end]
        output = OUTPUT / (name + ".bytes")
        output.write_bytes(payload)
        result.append({"path": logical_path, "name": name, "path_id": str(obj.path_id),
                       "cab": str(cab), "object_offset": hex(obj.byte_start), "object_bytes": obj.byte_size,
                       "payload_offset_in_object": hex(position + 4),
                       "payload_cab_offset": hex(obj.byte_start + position + 4), "bytes": size,
                       "sha256": digest(payload), "head32": payload[:32].hex(), "export": str(output)})
    if len(result) != len(selected):
        raise ValueError("有目标没有唯一匹配到包内 TextAsset")
    (OUTPUT / (cab.name + "-selected-text-assets.json")).write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--extra", action="append", default=[], help="额外只读普通资源的安装目录相对路径")
    parser.add_argument("--index-only", action="store_true", help="只解析明确目标的资源索引及容器，不重复扫描目录/字符串")
    parser.add_argument("--bundle", action="append", default=[], help="明确选中的普通资源包路径，可重复")
    parser.add_argument("--max-bundle-mib", type=int, default=32, help="明确目标包上限；默认32，最多256；逐块流式输出")
    parser.add_argument("--directory-only", action="store_true", help="仅核验压缩目录与总大小，不解出CAB")
    parser.add_argument("--cab", type=Path, help="明确的本轮派生 CAB 路径，只读提取目标 TextAsset")
    parser.add_argument("--text-asset", action="append", default=[], help="明确目标资源文件stem，可重复")
    args = parser.parse_args()
    root = args.root.resolve()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    if args.cab:
        if not args.text_asset:
            parser.error("--cab 必须同时点名 --text-asset")
        print(json.dumps(export_text_assets(args.cab, args.text_asset), ensure_ascii=False, indent=2))
        return
    if args.index_only:
        index = extract_index(root)
        decoded = [decode_resource_bundle(root, index, bundle, args.max_bundle_mib, args.directory_only) for bundle in args.bundle]
        print(json.dumps([{"bundle": x["index_record"]["bundle"], "blocks": x.get("block_count", len(x.get("blocks", []))),
                           "assets": x["index_record"]["asset_count"], "decoded_bytes": x["total_decoded"],
                           "nodes": x["nodes"]} for x in decoded], ensure_ascii=False, indent=2))
        return
    result = {"created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "root": str(root), "python": sys.version.split()[0], "scope": "offline_plain_resources_only",
              "terms": TERMS, "files": [], "inventory": {}}
    names = []
    excluded = {"il2cpp_data", "il2cpp_data_super", "Plugins", "DownloadCache"}
    data_root = root / "NarakaBladepoint_Data"
    for directory, children, files in os.walk(data_root):
        children[:] = [x for x in children if x not in excluded]
        for name in files:
            path = Path(directory) / name
            names.append({"path": path.relative_to(root).as_posix(), "bytes": path.stat().st_size})
    extensions = collections.Counter(Path(x["path"]).suffix.lower() or "<none>" for x in names)
    relevant_names = [x for x in names if any(term in x["path"].lower() for term in TERMS)]
    result["inventory"] = {"count": len(names), "total_bytes_metadata_only": sum(x["bytes"] for x in names),
                           "extensions": dict(extensions.most_common()), "target_names": relevant_names,
                           "excluded_directory_names": sorted(excluded)}
    (OUTPUT / "inventory.json").write_text(json.dumps(names, ensure_ascii=False, indent=2), encoding="utf-8")
    for relative in dict.fromkeys(SELECTED + args.extra):
        path = (root / relative).resolve()
        if root not in path.parents:
            raise ValueError("额外资源必须位于安装目录")
        if not path.is_file():
            result["files"].append({"path": relative, "missing": True})
            continue
        if path.stat().st_size > 32 * 1024 * 1024:
            result["files"].append({"path": relative, "skipped": "超过单文件32MiB上限"})
            continue
        result["files"].append(inspect(path, relative))
    (OUTPUT / "action-probe.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"inventory_files": len(names), "target_names": relevant_names[:30],
                      "scanned_files": len(result["files"]),
                      "hits": [{"path": f["path"], "terms": [{"term": s["term"], "count": s["total"]} for s in f.get("strings", [])]} for f in result["files"] if f.get("strings")],
                      "output": str(OUTPUT / "action-probe.json")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
