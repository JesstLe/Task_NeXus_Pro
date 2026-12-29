"""Independent raw-PE, capture-liveness and conditional-state equivalence checks."""
from collections import Counter
from copy import deepcopy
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
from validate_core_static import manual_pe, independent_offset, safe_json
from validate_flag_flow import evaluate, flatten, number, flag_word, random_word
from validate_branch_streams import environment
from validate_mixed_width import opaque_symbols, sub_flags
from stack_logic_model import term
from word_trace_memory import WordTraceMemory
import entry_role_model as model

M32 = (1 << 32)-1
M64 = (1 << 64)-1


def read(p): return json.loads(p.read_text(encoding='utf-8'))
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def rel(p): return str(p.relative_to(ROOT)).replace('\\', '/')


def load_environment(parent, reason, sample, definitions, counters):
    """Constrain ABI inputs before materializing any inherited flag/read definition."""
    env = environment(int(reason != 1), 0, sample)
    high = random_word(model.RDX_FREE, env) & 0xffffffff00000000
    env[model.RDX] = high | reason
    env[model.RCX] = env['runtime_image_base']
    reserved = [0, 1, M64, 0x8000000000000000][sample % 4]
    env[model.RESERVED] = reserved; env[model.R8] = reserved
    done, active = set(), set()
    def resolve(symbol):
        if symbol in done or symbol not in definitions: return
        assert symbol not in active; active.add(symbol)
        definition = definitions[symbol]; record = definition['record']; kind = definition['kind']
        if kind == 'external_snapshot':
            values = [1, 2, M64, M64-1, 1 << 63, M32, 1 << 32, 1 << 16]
            offsets = [-600, -500, -88, -80, 68, 72, 79, 88]
            env[symbol] = 0 if parent['condition']['predicate_bit'] == 1 else values[sample] if sample < 8 else env['S']+offsets[sample-8]-0x118
        elif kind in ('logical_flags', 'logical_flags32'):
            for dep in opaque_symbols(record['result_term']): resolve(dep)
            flag_word(record, 'logical', 0, 0, evaluate(record['result_term'], env), 32 if kind.endswith('32') else 64, env)
        elif kind == 'shift_flags':
            projection = definition['projection']
            for dep in opaque_symbols(projection['normalized_source']): resolve(dep)
            a = evaluate(projection['normalized_source'], env); b = projection['effective_count']
            flag_word(record, 'shr', a, b, a >> b, 64, env)
        elif kind == 'arithmetic_flags':
            d = record['arithmetic_definition']
            for dep in opaque_symbols(d): resolve(dep)
            sub_flags(record, evaluate(d['left_term'], env), evaluate(d['right_term'], env), env)
        elif kind in ('addition_flags', 'addition_flags32'):
            for dep in opaque_symbols(definition['operand_terms']): resolve(dep)
            a, b = [evaluate(t, env) for t in definition['operand_terms']]; bits = definition['bits']
            flag_word(record, 'add', a, b, (a+b) % (1 << bits), bits, env)
        elif kind == 'conditional_dword_read':
            for dep in opaque_symbols(term(record['address_value'])): resolve(dep)
            for cell in record['known_stack_before_read'].values():
                for dep in opaque_symbols(term(cell['value'])): resolve(dep)
            snapshot = flatten(record['known_stack_before_read'], env)
            pointer = number(record['address_value'], env)-env['S']
            fallback = [0, 1, M32, M32-1, 1 << 31, 0x55555555, 0xaaaaaaaa, 0x12345678][sample] if sample < 8 else random_word(symbol, env) & M32
            parts = [(snapshot[pointer+j] if pointer+j in snapshot else (fallback >> (8*j)) & 255) for j in range(4)]
            env[symbol] = int.from_bytes(bytes(parts), 'little')
            assert number(record['value'], env) == env[symbol]
            counters['alias_known_byte_counts'][sum(pointer+j in snapshot for j in range(4))] += 1
        else: raise AssertionError('Unreviewed definition ' + kind)
        active.remove(symbol); done.add(symbol)
    for symbol in definitions: resolve(symbol)
    return env


def term_pairs(a, b):
    """Check value leaves plus all explicit nested expressions, including read snapshots."""
    if isinstance(a, dict):
        if 'op' in a:
            yield a, b
        else:
            if 'symbol' in a and 'source' in a: yield term(a), term(b)
            for key, value in a.items():
                if key != 'term' or not ('symbol' in a and 'source' in a):
                    yield from term_pairs(value, b[key])
    elif isinstance(a, list):
        assert len(a) == len(b)
        for x, y in zip(a, b): yield from term_pairs(x, y)


def main():
    summary = read(OUT / 'summary.json')
    for item in summary['helper_hashes']+summary['dependencies']+[summary['prior_summary'], summary['prior_validation']]:
        assert sha(ROOT / item['path']) == item['sha256']
    prior_validation = read(ROOT / summary['prior_validation']['path'])
    assert prior_validation['passed'] and prior_validation['validator_sha256'] == sha(TOOLS / 'validate_add32.py')
    for path, digest in prior_validation['outputs_sha256'].items(): assert sha(ROOT / path) == digest
    raw = Path(summary['source']['path']).read_bytes(); assert hashlib.sha256(raw).hexdigest() == summary['source']['sha256']
    layout, directories = manual_pe(raw); pe_at = struct.unpack_from('<I', raw, 0x3c)[0]
    assert struct.unpack_from('<H', raw, pe_at+22)[0] == 0x2022
    assert layout['entry_rva'] == 0x12409e61
    prefix = read(OUT / 'entry-prefix.json'); assert prefix['layout'] == layout
    decoder = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64); decoder.detail = True
    instructions = []
    for group in prefix['prefixes']:
        start = int(group['rva'], 16); offset = independent_offset(layout, start, group['bytes'])
        data = raw[offset:offset+group['bytes']]; assert hashlib.sha256(data).hexdigest() == group['sha256']
        decoded = list(decoder.disasm(data, start)); assert sum(i.size for i in decoded) == len(data)
        assert len(decoded) == len(group['instructions'])
        for ins, row in zip(decoded, group['instructions']):
            assert (hex(ins.address), hex(offset+ins.address-start), ins.bytes.hex(), ins.mnemonic, ins.op_str) == (row['rva'], row['file_offset'], row['bytes'], row['mnemonic'], row['operands'])
            assert row['writes'] == [ins.reg_name(x) for x in ins.regs_access()[1]]
        instructions.extend(decoded)
    assert instructions[0].bytes.hex() == '6843244955'
    assert instructions[1].mnemonic == 'call' and instructions[1].operands[0].imm == 0x197c5493
    prolog = instructions[2:]
    # Fixed raw opcodes independently specify all pushes and saved argument identities.
    expected = [(0x197c5493,'50'),(0x197c5494,'4151'),(0x197c5499,'56'),(0x197c549a,'52'),
                (0x197c549e,'57'),(0x197c549f,'9c'),(0x197c54a1,'53'),(0x197c54a2,'4155'),
                (0x197c54aa,'51'),(0x197c54ab,'4156'),(0x197c54b6,'4154'),(0x197c54b8,'4150'),
                (0x197c54ba,'55'),(0x197c54c1,'4153'),(0x197c54c3,'4152'),(0x197c54d0,'4157'),(0x197c54ea,'53')]
    pushes = [i for i in prolog if i.mnemonic in ('push','pushfq')]
    assert [(i.address,i.bytes.hex()) for i in pushes] == expected
    assert [(int(x['rva'],16),x['slot_offset_from_S']) for x in prefix['pushes']] == [(a,128-i*8) for i,(a,_) in enumerate(expected)]
    families = {'rdx': {'rdx','edx','dx','dl','dh'}, 'rcx': {'rcx','ecx','cx','cl','ch'}, 'r8': {'r8','r8d','r8w','r8b'}}
    liveness = 0
    for reg, site in [('rdx',0x197c549a),('rcx',0x197c54aa),('r8',0x197c54b8)]:
        before = [i for i in prolog if i.address < site]
        for ins in before:
            assert not families[reg].intersection(ins.reg_name(x) for x in ins.regs_access()[1]); liveness += 1
    for ins in prolog:
        assert ins.mnemonic not in ('call','ret','pop','popfq') and not ins.mnemonic.startswith('j')
        writes = {ins.reg_name(x) for x in ins.regs_access()[1]}
        if writes.intersection({'rsp','esp','sp','spl'}): assert ins in pushes
    assert prolog[-1].bytes.hex() == '4c8bcc'
    displacement = -(8+8+8*len(pushes)); assert displacement == prefix['S_offset_from_entry_RSP'] == -152
    assert (8+displacement) % 16 == prefix['conditional_alignment']['S_mod16'] == 0
    inventory = read(OUT / 'exports-tls.json'); export_rva, export_size = directories[0]
    e = struct.unpack_from('<IIHHIIIIIII', raw, independent_offset(layout, export_rva, 40))
    base,nfunctions,nnames,eat,names,ordinals = e[5:]
    assert nfunctions == inventory['directory_slots'] == 503 and nnames == inventory['directory_names'] == 503
    targets = struct.unpack_from('<'+'I'*nfunctions,raw,independent_offset(layout,eat,nfunctions*4))
    name_ptrs = struct.unpack_from('<'+'I'*nnames,raw,independent_offset(layout,names,nnames*4))
    indexes = struct.unpack_from('<'+'H'*nnames,raw,independent_offset(layout,ordinals,nnames*2))
    names_by_slot = {}; zero_names = []
    for table_index,(pointer,index) in enumerate(zip(name_ptrs,indexes)):
        off = independent_offset(layout,pointer,1); end = raw.index(b'\0',off,off+16384)
        assert index < nfunctions
        if targets[index]: names_by_slot[index] = raw[off:end].decode('ascii')
        else: zero_names.append((index,base+index,table_index,hex(pointer),end-off,hashlib.sha256(raw[off:end]).hexdigest()))
    assert zero_names == [(x['slot_index'],x['ordinal'],x['name_table_index'],x['name_rva'],x['name_byte_length'],x['name_bytes_sha256']) for x in inventory['zero_eat_slots']]
    fresh = {(names_by_slot.get(i),base+i,hex(rva)) for i,rva in enumerate(targets) if rva}
    assert fresh == {(x['name'],x['ordinal'],x['rva']) for x in inventory['exports']}
    assert len(fresh) == inventory['nonzero_exports'] == 502 and sum(rva==0 for rva in targets) == 1
    for row in inventory['exports']:
        rva = int(row['rva'],16)
        assert not (export_rva <= rva < export_rva+export_size)
        assert independent_offset(layout,rva,1) is None and not row['mapping']['file_backed']
    tls_rva, tls_size = directories[9]; tls_values = struct.unpack_from('<4Q2I',raw,independent_offset(layout,tls_rva,40))
    assert tls_rva == int(inventory['tls']['directory_rva'],16) and tls_size == inventory['tls']['directory_size']
    assert tls_values[3] == 0 and inventory['tls']['fields']['callbacks_va'] == '0x0'
    cases = [read(ROOT / x['path']) for x in summary['contexts']]
    expected_domain = {(1,None)} | {(r,b) for r in (0,2,3) for b in (0,1)}
    assert {(c['reason'],c['condition']['predicate_bit']) for c in cases} == expected_domain and len(cases) == 7
    counters = {'alias_known_byte_counts': Counter()}; byte_checks = expressions = definition_checks = 0
    for context in cases:
        assert sha(ROOT/context['parent_file']) == context['parent_sha256']
        parent = read(ROOT/context['parent_file']); reason = context['reason']
        assert context['state'] == parent['frontier']['state'] and context['S_mod16'] == 0 and not context['continuation_projected']
        assert set(context['symbol_definitions']) == set(parent['symbol_definitions'])
        assert {k:d['kind'] for k,d in context['symbol_definitions'].items()} == {k:d['kind'] for k,d in parent['symbol_definitions'].items()}
        WordTraceMemory.from_dump('saved_stack_base',context['memory']).audit()
        for sample in range(16):
            original_env = load_environment(parent,reason,sample,parent['symbol_definitions'],counters)
            refined_env = load_environment(parent,reason,sample,context['symbol_definitions'],counters)
            for symbol in context['symbol_definitions']:
                assert original_env[symbol] == refined_env[symbol]; definition_checks += 1
            before,after = flatten(parent['final_memory'],original_env),flatten(context['memory'],refined_env)
            assert before == after; byte_checks += len(before)
            for original,refined in term_pairs(parent['symbol_definitions'],context['symbol_definitions']):
                assert evaluate(original,original_env) == evaluate(refined,refined_env); expressions += 1
            assert original_env[model.RDX] & M32 == reason
            assert original_env[model.RDX] >> 32 == original_env[model.RDX_FREE] >> 32
            assert evaluate(context['bindings'][model.RCX],refined_env) == original_env['runtime_image_base']
            assert evaluate(context['bindings'][model.R8],refined_env) == original_env[model.R8]
    rejected = []
    parent = read(ROOT/cases[0]['parent_file'])
    for reason in (-1,4,2**32,True,None,'1'):
        try: model.bindings(reason)
        except ValueError: rejected.append('reason-'+repr(reason))
        else: raise AssertionError('Invalid reason accepted')
    for field,value in [('S_mod16',1),('boolean_value',0)]:
        changed=deepcopy(parent); changed[field]=value
        try: model.prepare_context(changed,0,'fixture','fixture')
        except ValueError: rejected.append('parent-'+field)
        else: raise AssertionError('Invalid parent accepted')
    outputs = [OUT/'summary.json',OUT/'entry-prefix.json',OUT/'exports-tls.json']+[ROOT/x['path'] for x in summary['contexts']]
    result = {'passed': True, 'validator_sha256': sha(Path(__file__)), 'original_instruction_checks': len(instructions),
              'argument_live_instruction_checks': liveness, 'push_checks': len(pushes), 'S_displacement_bytes': displacement,
              'main_export_slots':nfunctions,'main_nonzero_export_targets':len(fresh),'main_zero_eat_slots':1,'main_file_backed_exports':0,
              'conditional_contexts':7,'mathematical_environments':112,'memory_byte_equivalence_checks':byte_checks,
              'definition_value_equivalence_checks':definition_checks,'nested_expression_equivalence_checks':expressions,
              'conditional_read_alias_counts_both_models':dict(counters['alias_known_byte_counts']),
              'synthetic_negative_fixtures':rejected,'new_trace_steps':0,
              'independent_helpers':[{'path':rel(TOOLS/name),'sha256':sha(TOOLS/name)} for name in ('validate_core_static.py','validate_flag_flow.py','validate_branch_streams.py','validate_mixed_width.py','word_trace_memory.py')],
              'outputs_sha256':{rel(p):sha(p) for p in outputs},
              'limits':'Raw prefix/export/TLS checks plus conditional mathematical equivalence. No actual DLL load, new continuation, runtime read, recovered combat method or timing window.'}
    safe_json(result); (OUT/'validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('outputs_sha256','independent_helpers')},ensure_ascii=False))


if __name__ == '__main__': main()
