"""Read the installed NVPF patch directory, skipping all payloads. No game code."""
import collections
import hashlib
import json
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[3]
PATCH = Path('D:/Games/yjwj/Naraka/patch/patch_2026-10-09-22-00_2026-10-20-21-00.yjwjp')
OUT = ROOT / 'artifacts/game-research/chain-sword-star/yunqing/patch-catalog.json'


def main():
    stat = PATCH.stat()
    with PATCH.open('rb') as f:
        header = f.read(152)
        assert header[:4] == b'NVPF' and not any(header[4:128])
        assert header[128:132] == b'FPTH'
        unknown_marker, unknown_pointer, version, directory_size = struct.unpack_from('<IQII', header, 132)
        assert directory_size < 8 * 1024 * 1024
        directory = f.read(directory_size)
        entries = []
        pos = 0
        while pos < len(directory):
            n = struct.unpack_from('<I', directory, pos)[0]
            assert 1 <= n <= 1024 and pos+4+n+32 <= len(directory)
            name = directory[pos+4:pos+4+n].decode('utf-8')
            assert name.startswith('/') and '..' not in name.split('/')
            hashes = directory[pos+4+n:pos+4+n+32]
            entries.append({'path': name, 'hash_first': hashes[:16].hex(), 'hash_second': hashes[16:].hex()})
            pos += 4+n+32
        assert pos == len(directory)
        records = []
        while f.tell() < stat.st_size:
            start = f.tell()
            kind, size, n = struct.unpack('<III', f.read(12))
            assert kind in (0, 1, 2) and 1 <= n <= 1024
            assert size >= 4+n and start+8+size <= stat.st_size
            name = f.read(n).decode('utf-8')
            assert name.startswith('/') and '..' not in name.split('/')
            offset, length = f.tell(), size-4-n
            prefix = f.read(min(length, 64))
            records.append({'kind': kind, 'path': name, 'record_offset': start, 'record_bytes': 8+size,
                            'payload_offset': offset, 'payload_bytes': length, 'payload_head64': prefix.hex()})
            f.seek(start+8+size)
        assert f.tell() == stat.st_size
    assert PATCH.stat().st_size == stat.st_size and PATCH.stat().st_mtime_ns == stat.st_mtime_ns
    result = {'source': str(PATCH), 'source_bytes': stat.st_size, 'source_mtime_ns': stat.st_mtime_ns,
              'directory_sha256': hashlib.sha256(directory).hexdigest(), 'version': version,
              'unknown_marker': unknown_marker, 'unknown_pointer': unknown_pointer,
              'directory': entries, 'records': records,
              'limits': ['Observed structural catalog only. Operation semantics not assumed; delta data not executed or applied.']}
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), 'utf-8')
    print(json.dumps({'directory_entries': len(entries), 'records': len(records),
                      'record_kinds': dict(collections.Counter(r['kind'] for r in records)),
                      'sample': records[:4], 'last': records[-1]}))


if __name__ == '__main__':
    main()
