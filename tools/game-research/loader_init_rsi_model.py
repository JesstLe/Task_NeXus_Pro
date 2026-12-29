"""One fixed42-row RSI ADD64 variant after the frozen Phase39 frontier.

The decoder is the previously reviewed RSI integer formula. This new graph
has distinct SP/SHLD/partial-register scratch and is recognized separately;
no old profile is widened and no dead scratch value is evaluated.
"""
from copy import deepcopy
import hashlib

from layout_transport_model import review_layout
from loader_exit_rsi_model import add_dispatch
from loader_resume_classic_model import _structure_guard

ORIGINAL_SHA256 = '09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'
RECIPE = 'init_rsi_add64_v1'
PROFILE = {
    'root_rva': '0x197e8af8', 'instructions': 42, 'native_bytes': 142,
    'signature': '5574424cd12848e05fdf3531c044af13c59163eb33bdbb5a841e8007f6661167',
    'locations_sha256': 'a09d662345c0d27538d2466804231061906ae96daafba6985e897fd88485cbb2',
    'raw_sha256': '63069671c82f8e64b955b32cc749cbf86af184024d1f47e887634c8ecae0fb31',
    'blocks': ['0x197e8af8', '0x19810d49', '0x197e737c'],
    'edges': [['0x197e8b6a', '0x19810d49', 'direct_jump'],
              ['0x19810d58', '0x197e737c', 'direct_jump']],
}


def _profile_guard(graph):
    if (graph.get('truncated') or graph.get('pending_frontier') or
            graph.get('root_rvas') != [PROFILE['root_rva']]):
        return {'supported': False, 'reason': 'init_rsi_add_bound_or_root'}
    invalid = _structure_guard(graph)
    if invalid:
        return invalid
    blocks = graph['blocks']
    rows = [r for b in blocks for r in b['instructions']]
    raw = b''.join(bytes.fromhex(r['bytes']) for r in rows)
    text = '\n'.join('|'.join((r['rva'], r['bytes'], r['mnemonic'], r['operands'])) for r in rows)
    locations = '\n'.join('|'.join((r['rva'], r.get('file_offset', ''), r['bytes'])) for r in rows)
    if (len(rows) != PROFILE['instructions'] or len(raw) != PROFILE['native_bytes'] or
            hashlib.sha256(text.encode()).hexdigest() != PROFILE['signature'] or
            hashlib.sha256(raw).hexdigest() != PROFILE['raw_sha256'] or
            hashlib.sha256(locations.encode()).hexdigest() != PROFILE['locations_sha256'] or
            [b['rva'] for b in blocks] != PROFILE['blocks']):
        return {'supported': False, 'reason': 'init_rsi_add_profile_or_location_mismatch'}
    if ([[e['from'], e['to'], e['kind']] for e in graph.get('edges', [])] != PROFILE['edges'] or
            [b['stop'] for b in blocks] != ['direct_jump', 'direct_jump', 'indirect_jump_unresolved']):
        return {'supported': False, 'reason': 'init_rsi_add_edges_or_terminal_mismatch'}
    for block in blocks:
        for row in block['instructions']:
            if int(row['va'], 16) != 0x180000000 + int(row['rva'], 16):
                return {'supported': False, 'reason': 'init_rsi_add_preferred_va_mismatch'}
        for a, b in zip(block['instructions'], block['instructions'][1:]):
            if int(a['rva'], 16) + len(bytes.fromhex(a['bytes'])) != int(b['rva'], 16):
                return {'supported': False, 'reason': 'init_rsi_add_noncontiguous'}
    return None


def recognize_rsi_add(graph, mode):
    if mode != 'rsi_reverse':
        return {'supported': False, 'reason': 'different_init_rsi_add_layout'}
    invalid = _profile_guard(graph)
    if invalid:
        return invalid
    roles = [
        ('left_load', 'mov', 'rax, qword ptr [rdi]'),
        ('right_load', 'mov', 'rbp, qword ptr [rdi + 8]'),
        ('value_add', 'add', 'rax, rbp'), ('result_store', 'mov', 'qword ptr [rdi + 8], rax'),
        ('flags_save', 'pushfq', ''), ('scratch_SP_copy', 'movsx', 'rdx, sp'),
        ('flags_store', 'pop', 'qword ptr [rdi]'), ('word_pointer', 'sub', 'rsi, 4'),
        ('undefined_shld', 'shld', 'dx, r13w, 0x34'), ('word_load', 'mov', 'edx, dword ptr [rsi]'),
        ('word_xor', 'xor', 'edx, r8d'), ('word_swap', 'bswap', 'edx'), ('word_inc', 'inc', 'edx'),
        ('word_ror1', 'ror', 'edx, 3'), ('word_add', 'add', 'edx, 0x16dd51ef'),
        ('word_ror2', 'ror', 'edx, 2'), ('key_save', 'push', 'r8'),
        ('key_word_update', 'xor', 'dword ptr [rsp], edx'), ('key_restore', 'pop', 'r8'),
        ('word_sign', 'movsxd', 'rdx, edx'), ('target_add', 'add', 'r11, rdx'), ('dispatch', 'jmp', 'r11'),
    ]
    stack = ['flags_save', 'flags_store', 'key_save', 'key_restore']
    guards = [
        ('rdi', None, None, []), ('rsi', None, None, ['word_pointer']),
        ('r8', None, 'key_save', []), ('r8', 'key_restore', None, ['key_restore']),
        ('r11', None, None, ['target_add']),
        ('rax', 'left_load', 'result_store', ['left_load', 'value_add']),
        ('rbp', 'right_load', 'value_add', ['right_load']),
        ('rdx', 'word_load', 'target_add', ['word_load', 'word_xor', 'word_swap', 'word_inc',
                                         'word_ror1', 'word_add', 'word_ror2', 'word_sign']),
        ('rsp', None, None, stack),
    ]
    proof = review_layout(graph, mode, RECIPE, roles, guards,
                          ['left_load', 'right_load', 'result_store', 'flags_store', 'word_load', 'key_word_update'],
                          stack, flags_pairs=(('value_add', 'flags_save'),))
    if not proof['supported']:
        return proof
    points = proof['checkpoints']
    if (points['scratch_SP_copy']['instruction']['bytes'] != '480fbfd4' or
            points['undefined_shld']['instruction']['bytes'] != '66440fa4ea34' or
            points['word_load']['instruction']['bytes'] != '8b16'):
        return {'supported': False, 'reason': 'init_rsi_add_scratch_encoding_mismatch'}
    proof.update(
        mode=mode, dispatch_form='jmp_r11', source_register='rsi', saved_cursor_register='rdi',
        key_register='r8', target_register='r11', operand_bytes=0, value_bytes=8,
        saved_adjust_bytes=0, source_advance_bytes=-4,
        original_sha256=ORIGINAL_SHA256, profile=deepcopy(PROFILE),
        profile_kind='whole_fixed_native_instruction_and_location_signature',
        reused_decoder_interface={'helper': 'loader_exit_rsi_model.add_dispatch',
            'basis': 'Exact XOR/BSWAP/INC/ROR3/ADD16dd51ef/ROR2 DWORD chain, low32 saved-key XOR and MOVSXD are unchanged. The caller supplies current R11 target RVA.'},
        value_effect='Two QWORD inputs at saved and saved+8 yield an ADD64 result at saved+8 and a distinct flags QWORD at saved; saved does not advance.',
        flags_effect='ADD RAX,RBP immediately precedes the result MOV and PUSHFQ; no flags writer intervenes. Later SP/shift/scratch arithmetic cannot alter the saved word.',
        scratch_review=[{
            'family': 'rbp', 'scratch_rva': '0x197e8afe', 'full_kill': points['right_load']['instruction'],
            'basis': 'CMOVG RBP,R10 is discarded by the full right QWORD load before ADD.'}, {
            'family': 'rdx', 'instruction': points['scratch_SP_copy']['instruction'],
            'full_kill': points['word_load']['instruction'], 'concrete_SP_acquired': False,
            'basis': 'MOVSX RDX,SP occurs after PUSHFQ. All subsequent partial RDX scratch is replaced by MOV EDX,[RSI], including zero extension; no host stack address or scratch value is read by this tool.'}],
        undefined_scratch_results=[{
            'instruction': points['undefined_shld']['instruction'], 'operand_bits': 16,
            'encoded_count_hex': '0x34', 'masked_count': 20,
            'destination_result': 'undefined because masked count20 exceeds operand width16; not evaluated',
            'full_kill': points['word_load']['instruction'],
            'flags_snapshot_precedes_shift': points['flags_save']['instruction'],
            'basis': 'Only dead DX/EDX is affected; BTC/SAR remain in that dead interval, then MOV EDX defines the full family. Saved ADD64 flags, source/saved cursors, key and target do not consume this value.'}],
        key_snapshot_review={'saved': points['key_save']['instruction'], 'updated': points['key_word_update']['instruction'],
                             'restored': points['key_restore']['instruction'],
                             'basis': 'OR R8W,DX follows the saved low-DWORD XOR and affects scratch R8 only. POP R8 restores the saved high32 unchanged.'},
        dispatch_stack_effect={'net_rsp_adjust_bytes': 0, 'final_frame_minus_8': 'updated rolling key',
                               'basis': 'PUSH/XOR DWORD/POP leaves key at frame-8; JMP R11 does not replace it with a target.'},
        requires_taken_branch_proof=False,
        repair_profile={'supported': False, 'reason': 'No geometry branch or frame repair in this exact direct chain.'},
        limits='One fixed42-row ADD64 profile. Original bytes/locations/edges and caller DLL/hash closure are required. SP, undefined double-shift scratch, runtime execution and gameplay semantics are not inferred.')
    return proof


def rsi_add_specs():
    return {RECIPE: {'operation': 'add', 'operand_bytes': 0, 'value_bytes': 8,
                     'allows_literal_repair': False, 'decode': add_dispatch}}
