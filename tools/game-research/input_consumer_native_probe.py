"""Exact input-configuration names/keys in three fingerprinted on-disk PEs.

Reads only the main EXE, UnityPlayer.dll and GameAssembly.dll. Searches exact
UTF8/UTF16LE bytes without case folding or path variants. No DLL loading,
process access, execution, injection, other-module scan or skin work occurs.
A byte occurrence is never reported as a gameplay method or loading caller.
"""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import struct

ROOT = Path(__file__).resolve().parents[2]
GAME = Path(r'D:\Games\yjwj\Naraka\program')
OUT = ROOT / 'artifacts/game-research/input-consumer-native'
INDEX = ROOT / 'artifacts/game-research/native-input/summary.json'
CATALOG = ROOT / 'artifacts/game-research/combat-structured/CAB-51bb9f485c2ef7121c1548b6fc4e670b.1.AssetBundle.json'
FILES = {
    'NarakaBladepoint.exe': (4682744, 'd27d0b18497ee97aa7c2174d9f603b2fd325a5588c95cd914456247355eaf63a'),
    'UnityPlayer.dll': (18727416, '043cb9886e23dee9ba570236758d870311bf299f1fac9d1ea955fef92bb102da'),
    'GameAssembly.dll': (132146168, '09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'),
}
TYPE_NAMES = ['DeviceInputConfig', 'ActionBreakQueueConfig', 'CrossStateInputCacheConfig']
RESOURCE_KEYS = {
    'assets/res/gameplayconfig/inputconfig.asset': '-4900778118229796970',
    'assets/res/gameplayconfig/actionbreakqueueconfig.asset': '8322858256506176295',
    'assets/res/gameplayconfig/cross_state_input_cache_config.asset': '901337601927478837',
}
ENCODINGS = [('UTF8', 'utf-8'), ('UTF16LE', 'utf-16-le')]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def relative_or_absolute(path):
    return str(path.relative_to(ROOT)).replace('\\', '/') if path.is_relative_to(ROOT) else str(path)


def pe_layout(raw):
    at = struct.unpack_from('<I', raw, 0x3c)[0]
    assert raw[:2] == b'MZ' and raw[at:at + 4] == b'PE\0\0'
    machine, count = struct.unpack_from('<HH', raw, at + 4)
    optional_bytes = struct.unpack_from('<H', raw, at + 20)[0]
    opt = at + 24
    assert machine == 0x8664 and struct.unpack_from('<H', raw, opt)[0] == 0x20b
    sections = []
    for i in range(count):
        pos = opt + optional_bytes + 40 * i
        name = raw[pos:pos + 8].rstrip(b'\0').decode('ascii', 'replace')
        virtual_size, rva, raw_size, raw_offset = struct.unpack_from('<4I', raw, pos + 8)
        characteristics = struct.unpack_from('<I', raw, pos + 36)[0]
        sections.append({'name': name, 'rva': rva, 'virtual_size': virtual_size,
                         'raw_size': raw_size, 'raw_offset': raw_offset,
                         'characteristics': characteristics, 'executable': bool(characteristics & 0x20000000),
                         'has_file_backed_bytes': raw_size > 0})
    return {'machine': hex(machine), 'image_base': hex(struct.unpack_from('<Q', raw, opt + 24)[0]),
            'entry_rva': hex(struct.unpack_from('<I', raw, opt + 16)[0]),
            'image_size': struct.unpack_from('<I', raw, opt + 56)[0],
            'header_size': struct.unpack_from('<I', raw, opt + 60)[0],
            'file_size': len(raw), 'sections': sections,
            'relocation_directory': list(struct.unpack_from('<II', raw, opt + 112 + 5 * 8))}


def rva_offset(pe, rva, size):
    if rva < 0 or rva + size > pe['image_size']:
        return None
    if rva < pe['header_size']:
        return rva if rva + size <= min(pe['header_size'], pe['file_size']) else None
    matches = [s for s in pe['sections'] if s['rva'] <= rva < s['rva'] + max(s['virtual_size'], s['raw_size'])]
    if len(matches) != 1:
        return None
    s = matches[0]
    delta = rva - s['rva']
    pos = s['raw_offset'] + delta
    return pos if delta + size <= s['raw_size'] and pos + size <= pe['file_size'] else None


def locate_file_bytes(pe, offset, size):
    if offset < pe['header_size'] and offset + size <= min(pe['header_size'], pe['file_size']):
        return {'section': '<headers>', 'rva': hex(offset), 'file_backed': True, 'region': 'PE_headers'}
    sections = [s for s in pe['sections'] if s['raw_size'] and
                s['raw_offset'] <= offset and offset + size <= s['raw_offset'] + s['raw_size']]
    if len(sections) == 1:
        s = sections[0]
        delta = offset - s['raw_offset']
        rva = s['rva'] + delta
        if rva + size <= pe['image_size']:
            return {'section': s['name'], 'rva': hex(rva), 'file_backed': True,
                    'region': 'PE_section_raw',
                    'past_declared_virtual_size': bool(s['virtual_size'] and delta + size > s['virtual_size'])}
    return {'section': None, 'rva': None, 'file_backed': False,
            'region': 'overlapping_or_unmapped_file_bytes' if sections else 'overlay_or_unmapped_file_bytes',
            'limits': 'Bytes exist on disk but this query range has no unique file-backed PE RVA.'}


def find_all(raw, pattern):
    result, cursor = [], 0
    while True:
        at = raw.find(pattern, cursor)
        if at < 0:
            return result
        result.append(at)
        cursor = at + 1


def direct_pointer_refs(raw, pe, matches):
    """Only exact type10 relocated pointer fields, conditional on real hits.

    These are data-reference evidence, never instruction boundaries or calls.
    No broader disassembly/xref search is silently enabled by this probe.
    """
    mapped = [hit for hit in matches if hit['file_backed']]
    if not matches:
        return {'performed': False, 'reason': 'No exact needle bytes found; direct-reference search was not started.', 'references': []}
    if not mapped:
        return {'performed': False, 'reason': 'Hits have no unique mapped PE address.', 'references': []}
    targets = {}
    base = int(pe['image_base'], 16)
    for hit in mapped:
        targets.setdefault(base + int(hit['rva'], 16), []).append(hit['id'])
    rva, size = pe['relocation_directory']
    at = rva_offset(pe, rva, size) if rva and size else None
    refs = []
    if at is not None:
        cursor, end = at, at + size
        while cursor < end:
            page, block_size = struct.unpack_from('<II', raw, cursor)
            assert block_size >= 8 and block_size % 2 == 0 and cursor + block_size <= end
            for (item,) in struct.iter_unpack('<H', raw[cursor + 8:cursor + block_size]):
                if item >> 12 != 10:
                    continue
                field = page + (item & 4095)
                pos = rva_offset(pe, field, 8)
                if pos is None:
                    continue
                pointer = struct.unpack_from('<Q', raw, pos)[0]
                if pointer in targets:
                    refs.append({'kind': 'DIR64_exact_preferred_pointer_field', 'field_rva': hex(field),
                                 'file_offset': hex(pos), 'raw_hex': raw[pos:pos + 8].hex(),
                                 'preferred_pointer_hex': hex(pointer), 'matched_hit_ids': targets[pointer]})
            cursor += block_size
        assert cursor == end
    return {'performed': True, 'references': refs,
            'scope': 'Exact8B preferred-address fields with original DIR64/type10, within this same PE only.',
            'native_loading_callers_proved': 0,
            'limits': 'A relocated data pointer is not proof of a loading API, function purpose or call path. RIP-relative instruction xrefs and unobserved runtime bytes are outside this narrow follow-up.'}


def main():
    index, catalog = read(INDEX), read(CATALOG)
    indexed = {row['file']: row for row in index['files'] if row['file'] in FILES}
    assert set(indexed) == set(FILES) and Path(index['source_root']) == GAME
    resources = catalog['tree']['m_Container']
    needles = [{'id': 'type-' + text, 'text': text, 'category': 'exact_type_identifier'} for text in TYPE_NAMES]
    for text, path_id in RESOURCE_KEYS.items():
        records = [value for key, value in resources if key == text]
        assert len(records) == 1 and str(records[0]['asset']['m_PathID']) == path_id and records[0]['asset']['m_FileID'] == 0
        needles.append({'id': 'resource-' + text.rsplit('/', 1)[1], 'text': text, 'category': 'exact_resource_key',
                        'catalog': relative_or_absolute(CATALOG), 'asset_path_id': path_id,
                        'asset_file_id': 0, 'preload_index': records[0]['preloadIndex'], 'preload_size': records[0]['preloadSize']})
    inputs = []
    for path, role in [(INDEX, 'frozen native-file fingerprint index'), (CATALOG, 'exact resource-key/PPtr catalog evidence')]:
        data = path.read_bytes()
        inputs.append({'path': relative_or_absolute(path), 'bytes': len(data), 'sha256': sha(data), 'role': role})
    files, checks = [], {'exact_search_count_rechecks': 0, 'hit_original_byte_rechecks': 0, 'mapped_hit_roundtrips': 0}
    for name, (size, digest) in FILES.items():
        assert (indexed[name]['bytes'], indexed[name]['sha256']) == (size, digest)
        path = GAME / name
        raw = path.read_bytes()
        assert len(raw) == size and sha(raw) == digest
        pe = pe_layout(raw)
        assert (pe['machine'], pe['image_base'], pe['entry_rva']) == tuple(indexed[name][key] for key in ('machine', 'image_base', 'entry_rva'))
        inputs.append({'path': str(path), 'bytes': len(raw), 'sha256': digest, 'role': 'original explicitly allowlisted native PE'})
        searches, matches = [], []
        for needle in needles:
            for label, codec in ENCODINGS:
                pattern = needle['text'].encode(codec)
                offsets = find_all(raw, pattern)
                # Resource keys can have an "asset" prefix/suffix overlap.
                # Keep all overlapping find positions, while the separate
                # bytes.count API verifies their greedy nonoverlap subset.
                nonoverlap, after = 0, 0
                for offset in offsets:
                    if offset >= after:
                        nonoverlap += 1
                        after = offset + len(pattern)
                assert raw.count(pattern) == nonoverlap
                checks['exact_search_count_rechecks'] += 1
                hits = []
                for offset in offsets:
                    assert raw[offset:offset + len(pattern)] == pattern
                    checks['hit_original_byte_rechecks'] += 1
                    location = locate_file_bytes(pe, offset, len(pattern))
                    if location['file_backed']:
                        assert rva_offset(pe, int(location['rva'], 16), len(pattern)) == offset
                        checks['mapped_hit_roundtrips'] += 1
                    hit = {'id': f'{name}:{needle["id"]}:{label}:{offset:x}',
                           'file_offset': hex(offset), 'bytes': len(pattern), 'raw_hex': pattern.hex(),
                           'on_disk_bytes': True, 'needle_id': needle['id'], 'encoding': label,
                           **location}
                    hits.append(hit)
                matches.extend(hits)
                searches.append({'needle_id': needle['id'], 'text': needle['text'], 'encoding': label,
                                 'needle_bytes': len(pattern), 'count': len(hits),
                                 'nonoverlapping_count_recheck': nonoverlap, 'hits': hits})
        files.append({'file': name, 'path': str(path), 'bytes': size, 'sha256': digest,
                      'fixed_fingerprint_verified': True, 'pe': pe, 'searches': searches,
                      'direct_reference_audit': direct_pointer_refs(raw, pe, matches)})
    assert len(files) == 3 and len(needles) == 6 and checks['exact_search_count_rechecks'] == 36
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {'schema': 1, 'inputs': inputs,
                'scope': 'Exactly3 original PEs plus2 already saved evidence artifacts. No original resource bundle or other native module was read.'}
    manifest_path = OUT / 'inputs.json'
    save(manifest_path, manifest)
    occurrences = sum(row['count'] for item in files for row in item['searches'])
    summary = {'schema': 1, 'checked_at_utc': datetime.now(timezone.utc).isoformat(),
               'passed': True, 'probe_sha256': sha(Path(__file__).read_bytes()), 'source_root': str(GAME),
               'input_manifest': {'path': relative_or_absolute(manifest_path), 'sha256': sha(manifest_path.read_bytes()), 'count': len(inputs)},
               'needles': needles, 'encodings': [label for label, _ in ENCODINGS], 'files': files,
               'counts': {'original_PE_files': 3, 'original_unique_bytes': sum(item['bytes'] for item in files),
                          'exact_patterns': 6, 'file_pattern_encoding_pairs': 36, 'exact_byte_occurrences': occurrences,
                          'files_with_occurrences': sum(any(row['count'] for row in item['searches']) for item in files),
                          'direct_reference_audits_started': sum(item['direct_reference_audit']['performed'] for item in files),
                          'native_loading_callers_proved': 0},
               'validation': {'all_three_source_hashes_match_fixed_index': True, 'resource_key_bindings': 3, **checks},
               'scope': 'All on-disk bytes of exactly these3 PE files, including headers/raw sections/overlay; six exact names/keys in UTF8 and UTF16LE only. No code/DLL/process execution.',
               'file_backed_meaning': 'Each hit has on_disk_bytes=true; file_backed separately means the whole match has a unique PE RVA backed by these raw bytes. An unmapped file/overlay match does not acquire a virtual address.',
               'limits': ['No hit is a gameplay method, loading caller, active input rule or timing-window proof.',
                          'Zero matches cover only these exact spellings/encodings and3 unchanged disk images. They do not exclude protected/unpacked runtime strings, metadata/resource indirection, hashes or other modules.',
                          'Virtual-only PE ranges have no bytes in this scan; no zero-filled virtual image or process memory was searched.',
                          'Direct-reference work is not started without an actual match. Conditional DIR64 data references, if any, are kept separate from unproved native loading callers.']}
    save(OUT / 'summary.json', summary)
    print(json.dumps({'passed': True, 'counts': summary['counts'], 'validation': checks,
                      'summary': relative_or_absolute(OUT / 'summary.json')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
