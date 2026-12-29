"""Read-only entry-role audit plus seven prepared conditional loader states."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
OUT = ROOT / 'artifacts/game-research/core-entry-role'
sys.path[:0] = [str(TOOLS), str(TOOLS / 'python')]
import capstone as cs
import pefile
from core_static_probe import layout_of, tls_info
from pe_byte_map import map_rva
from context_transport_model import register_family
from entry_role_model import prepare_context, ASSUMPTIONS

GAME = Path(r'D:\Games\yjwj\Naraka\program\GameAssembly.dll')
SOURCE_SHA = '09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'
PREFIXES = [(0x12409e61, 10, '35516b877a58c9a0544c55f6ec41bd94399d822ca582f86eac468099da66c9e3'),
            (0x197c5493, 205, 'e65b6ffb7a4864efadf221b9645c2055b8b2057e6b44802b62a3e8da82ce348e')]


def read(p): return json.loads(p.read_text(encoding='utf-8'))
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def relative(p): return str(p.relative_to(ROOT)).replace('\\', '/')
def evidence(p): return {'path': relative(p), 'sha256': sha(p)}
def save(p, v): p.write_text(json.dumps(v, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    OUT.mkdir(exist_ok=True); (OUT / 'contexts').mkdir(exist_ok=True)
    raw = GAME.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA: raise ValueError('Changed source')
    image = pefile.PE(data=raw, fast_load=True)
    layout = layout_of(image, len(raw))
    if image.FILE_HEADER.Machine != 0x8664 or not image.FILE_HEADER.Characteristics & 0x2000:
        raise ValueError('Not reviewed AMD64 DLL')
    if layout['entry_rva'] != PREFIXES[0][0]: raise ValueError('Changed entry')
    decoder = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64); decoder.detail = True
    groups = []
    for rva, size, digest in PREFIXES:
        at = map_rva(layout, rva, size)['file_offset']; data = raw[at:at+size]
        if hashlib.sha256(data).hexdigest() != digest: raise ValueError('Unreviewed prefix')
        instructions = list(decoder.disasm(data, rva))
        if sum(i.size for i in instructions) != size: raise ValueError('Incomplete decode')
        groups.append({'rva': hex(rva), 'file_offset': hex(at), 'bytes': size, 'sha256': digest,
                       'instructions': [{'rva': hex(i.address), 'file_offset': hex(at+i.address-rva),
                                         'bytes': i.bytes.hex(), 'mnemonic': i.mnemonic, 'operands': i.op_str,
                                         'writes': [i.reg_name(x) for x in i.regs_access()[1]]} for i in instructions]})
    prolog = groups[1]['instructions']; pushes = [x for x in prolog if x['mnemonic'] in ('push', 'pushfq')]
    if len(pushes) != 17 or (prolog[-1]['mnemonic'], prolog[-1]['operands']) != ('mov', 'r9, rsp'):
        raise ValueError('Changed stack capture')
    preservation = []
    for reg, site in [('rdx', 0x197c549a), ('rcx', 0x197c54aa), ('r8', 0x197c54b8)]:
        before = [x for x in prolog if int(x['rva'], 16) < site]
        if any(reg in {register_family(w) for w in x['writes']} for x in before):
            raise ValueError('Argument overwritten before capture')
        preservation.append({'register': reg, 'capture_rva': hex(site), 'preceding_instructions': len(before), 'writes_to_family': 0})
    for row in prolog:
        if 'rsp' in {register_family(w) for w in row['writes']} and row['mnemonic'] not in ('push', 'pushfq'):
            raise ValueError('Unreviewed RSP effect')
    push_rows = [{**row, 'slot_offset_from_S': (16-i)*8} for i, row in enumerate(pushes)]
    pe_at = struct.unpack_from('<I', raw, 0x3c)[0]
    prefix = {'source': {'path': str(GAME), 'sha256': SOURCE_SHA, 'bytes': len(raw)}, 'layout': layout,
              'coff': {'pe_offset': hex(pe_at), 'machine': hex(image.FILE_HEADER.Machine),
                       'characteristics': hex(image.FILE_HEADER.Characteristics), 'IMAGE_FILE_DLL': True},
              'prefixes': groups, 'argument_preservation': preservation, 'pushes': push_rows,
              'entry_seed_and_call_bytes': 16, 'callee_push_bytes': 136, 'S_offset_from_entry_RSP': -152,
              'conditional_alignment': {'entry_RSP_mod16': 8, 'S_mod16': 0, 'basis': 'Standard x64 caller alignment; S=entry_RSP-152.'},
              'assumptions': ASSUMPTIONS, 'actual_entry_symbol': None, 'actual_loader_path_observed': False}
    save(OUT / 'entry-prefix.json', prefix)
    image.parse_data_directories(directories=[0])
    exports = [{'name': x.name.decode('ascii') if x.name else None, 'ordinal': x.ordinal, 'rva': hex(x.address),
                'forwarder': x.forwarder.decode('ascii') if x.forwarder else None, 'mapping': map_rva(layout, x.address, 1)}
               for x in image.DIRECTORY_ENTRY_EXPORT.symbols]
    ed = image.DIRECTORY_ENTRY_EXPORT.struct
    eat_at = map_rva(layout, ed.AddressOfFunctions, ed.NumberOfFunctions*4)['file_offset']
    name_at = map_rva(layout, ed.AddressOfNames, ed.NumberOfNames*4)['file_offset']
    ordinal_at = map_rva(layout, ed.AddressOfNameOrdinals, ed.NumberOfNames*2)['file_offset']
    zero_slots = []
    for index in range(ed.NumberOfNames):
        slot = struct.unpack_from('<H', raw, ordinal_at+2*index)[0]
        if struct.unpack_from('<I', raw, eat_at+4*slot)[0] != 0: continue
        pointer = struct.unpack_from('<I', raw, name_at+4*index)[0]
        at = map_rva(layout, pointer, 1)['file_offset']; end = raw.index(b'\0', at, at+16384)
        zero_slots.append({'slot_index': slot, 'ordinal': ed.Base+slot, 'name_table_index': index,
                           'name_rva': hex(pointer), 'name_byte_length': end-at,
                           'name_bytes_sha256': hashlib.sha256(raw[at:end]).hexdigest(),
                           'function_rva': '0x0', 'limits': 'Null EAT target; name bytes are not treated as a callable function or decoded as ASCII.'})
    inventory = {'source': prefix['source'], 'nonzero_exports': len(exports),
                 'file_backed_targets': sum(x['mapping']['file_backed'] for x in exports),
                 'forwarded_exports': sum(x['forwarder'] is not None for x in exports),
                 'target_sections': dict(Counter(x['mapping']['section'] for x in exports)),
                 'directory_slots': image.DIRECTORY_ENTRY_EXPORT.struct.NumberOfFunctions,
                 'directory_names': image.DIRECTORY_ENTRY_EXPORT.struct.NumberOfNames,
                 'zero_eat_slots': zero_slots,
                 'exports': exports, 'tls': tls_info(image, layout, raw),
                 'limits': 'Main GameAssembly only. Other five core PEs have separate Phase15 records. Raw TLS callback pointer 0 is a file observation, not proof of runtime absence.'}
    save(OUT / 'exports-tls.json', inventory)
    prior_path = ROOT / 'artifacts/game-research/core-add32/summary.json'; prior = read(prior_path)
    parents = [x for x in prior['cases'] if read(ROOT / x['path'])['S_mod16'] == 0]
    contexts = []
    for reason in (0, 1, 2, 3):
        for meta in parents:
            parent = read(ROOT / meta['path'])
            if parent['boolean_value'] != int(reason != 1): continue
            if sha(ROOT / meta['path']) != meta['sha256']: raise ValueError('Changed parent')
            context = prepare_context(parent, reason, meta['path'], meta['sha256'])
            path = OUT / 'contexts' / (context['id'] + '.json'); save(path, context); contexts.append(evidence(path))
    summary = {'source': prefix['source'], 'phase': 29, 'prior_summary': evidence(prior_path),
               'prior_validation': evidence(ROOT / 'artifacts/game-research/core-add32/validation.json'),
               'contexts': contexts, 'prepared_contexts': len(contexts), 'new_trace_steps': 0,
               'entry_evidence': evidence(OUT / 'entry-prefix.json'), 'exports_tls_evidence': evidence(OUT / 'exports-tls.json'),
               'helper_hashes': [evidence(TOOLS / name) for name in ('entry_role_model.py', 'entry_role_probe.py', 'stack_logic_model.py', 'core_static_probe.py', 'pe_byte_map.py', 'context_transport_model.py')],
               'dependencies': [evidence(Path(cs.__file__)), evidence(Path(pefile.__file__))],
               'tools': {'capstone': cs.__version__, 'pefile': pefile.__version__},
               'scope': 'Conditional role audit and context refinement only; loader entry is not a recovered combat method. Frozen48 general cases are retained.'}
    if len(contexts) != 7: raise ValueError('Wrong context coverage')
    save(OUT / 'summary.json', summary)
    print(json.dumps({'prepared_contexts': len(contexts), 'new_trace_steps': 0, 'main_exports': len(exports), 'prefix_instructions': sum(len(x['instructions']) for x in groups)}))


if __name__ == '__main__': main()
