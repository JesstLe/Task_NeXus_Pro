"""One fixed R10-forward ADD32/flags shape after the Phase39 frontier.

The original graph has88 rows; only its54-row taken geometry path is enabled.
Two4B inputs, a4B result and an8B flags word retain different widths. BSWAP16
and BSR scratch are discarded before the encoded-word load; no native
instruction, false-arm repair or process-memory action is executed.
"""
from copy import deepcopy
import hashlib
import struct

from layout_transport_model import review_layout
from loader_resume_classic_model import _structure_guard
from stack_value_model import selected_candidate

M32 = (1 << 32) - 1
M64 = (1 << 64) - 1
ORIGINAL_SHA256 = '09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'
RECIPE = 'logic_r10_add32_v1'
PROFILE = {
    'root_rva': '0x1979ab69', 'graph_instructions': 88, 'graph_native_bytes': 321,
    'graph_signature': 'd7899f9ae2044257eb5c57d427d2e49c617f76891465f5286556b68f5f3cbe43',
    'graph_locations_sha256': 'c1ded1e05817a7ade6d2c8be39c2d4ec05e11ba9973ee4470fa1a12c1f6f55d2',
    'graph_raw_sha256': '39fbd1fbe165327066d7db4c616e9927f3016ff016759c8a436300a5025b3bcf',
    'selected_instructions': 54, 'selected_native_bytes': 204,
    'selected_signature': 'e1843968c9b703a71c3269696b790cfd6b74dd10314b5b609ff077cdf3806b89',
    'selected_locations_sha256': 'fc494fd67624b3341bb66bd89c8084a7513f287c473027bce9c124a207298516',
    'selected_raw_sha256': 'e8b72c0ab4204ea0043665e36b87e1b045cbecd3bc3b8f47a5ff234b50ea82f9',
    'blocks': ['0x1979ab69', '0x19899746', '0x197b8a2c', '0x1983ecb8', '0x197a1348',
               '0x197ace0b', '0x1980ef63', '0x198916c7', '0x198c3416', '0x19863f29',
               '0x198c341c', '0x198793cc', '0x19888705', '0x1988c0a8'],
    'selected_blocks': ['0x1979ab69', '0x19899746', '0x197b8a2c', '0x1983ecb8', '0x197a1348',
                        '0x197ace0b', '0x1980ef63', '0x198916c7', '0x198c3416', '0x19863f29'],
    'edges': [['0x1979ab76', '0x19899746', 'direct_jump'], ['0x1989975a', '0x197b8a2c', 'direct_jump'],
              ['0x197b8a64', '0x1983ecb8', 'direct_jump'], ['0x1983ecbb', '0x197a1348', 'direct_jump'],
              ['0x197a1376', '0x197ace0b', 'direct_jump'], ['0x197ace0e', '0x1980ef63', 'direct_jump'],
              ['0x1980ef63', '0x198916c7', 'direct_jump'], ['0x198916d6', '0x198c3416', 'direct_jump'],
              ['0x198c3416', '0x19863f29', 'direct_jump'], ['0x198c3416', '0x198c341c', 'conditional_fallthrough'],
              ['0x198c3457', '0x198793cc', 'direct_jump'], ['0x198793e8', '0x19888705', 'direct_jump'],
              ['0x19888706', '0x1988c0a8', 'direct_jump'], ['0x1988c0b1', '0x19863f29', 'direct_jump']],
}


def add32_dispatch(key, word, target):
    if (type(key) is not int or not 0 <= key <= M64 or
            type(word) is not int or not 0 <= word <= M32 or type(target) is not int):
        raise ValueError('Expected u64 key, encoded u32 and integer target RVA')
    n = ((word ^ (key & M32)) - 1) & M32
    n ^= 0x1bdb5f16
    n = ((n << 3) | (n >> 29)) & M32
    n = (~n) & M32
    signed = struct.unpack('<i', struct.pack('<I', n))[0]
    return {'decoded_offset_u32': n, 'signed_offset': signed,
            'next_target_rva': hex(target + signed), 'rolling_key_hex': hex(key ^ n)}


def _signature(rows):
    raw = b''.join(bytes.fromhex(r['bytes']) for r in rows)
    text = '\n'.join('|'.join((r['rva'], r['bytes'], r['mnemonic'], r['operands'])) for r in rows)
    locations = '\n'.join('|'.join((r['rva'], r.get('file_offset', ''), r['bytes'])) for r in rows)
    return (len(rows), len(raw), hashlib.sha256(text.encode()).hexdigest(),
            hashlib.sha256(locations.encode()).hexdigest(), hashlib.sha256(raw).hexdigest())


def recognize_add32(graph, mode):
    if mode != 'r10_forward':
        return {'supported': False, 'reason': 'different_logic_add32_layout'}
    if (graph.get('truncated') or graph.get('pending_frontier') or
            graph.get('root_rvas') != [PROFILE['root_rva']]):
        return {'supported': False, 'reason': 'logic_add32_bound_or_root'}
    invalid = _structure_guard(graph)
    if invalid:
        return invalid
    blocks = graph['blocks']
    rows = [r for b in blocks for r in b['instructions']]
    if (_signature(rows) != (PROFILE['graph_instructions'], PROFILE['graph_native_bytes'], PROFILE['graph_signature'],
                             PROFILE['graph_locations_sha256'], PROFILE['graph_raw_sha256']) or
            [b['rva'] for b in blocks] != PROFILE['blocks']):
        return {'supported': False, 'reason': 'logic_add32_graph_profile_or_location_mismatch'}
    if ([[e['from'], e['to'], e['kind']] for e in graph.get('edges', [])] != PROFILE['edges'] or
            [b['stop'] for b in blocks] != ['direct_jump'] * 9 + ['return_target_unresolved'] + ['direct_jump'] * 4):
        return {'supported': False, 'reason': 'logic_add32_graph_edges_or_terminal_mismatch'}
    for block in blocks:
        for row in block['instructions']:
            if int(row['va'], 16) != 0x180000000 + int(row['rva'], 16):
                return {'supported': False, 'reason': 'logic_add32_preferred_va_mismatch'}
        for a, b in zip(block['instructions'], block['instructions'][1:]):
            if int(a['rva'], 16) + len(bytes.fromhex(a['bytes'])) != int(b['rva'], 16):
                return {'supported': False, 'reason': 'logic_add32_noncontiguous'}
    selected, reason = selected_candidate(graph, 1)
    if reason:
        return {'supported': False, 'reason': 'logic_add32_taken_path_not_reviewed', 'path_reason': reason}
    chosen = [r for b in selected['blocks'] for r in b['instructions']]
    if (_signature(chosen) != (PROFILE['selected_instructions'], PROFILE['selected_native_bytes'], PROFILE['selected_signature'],
                               PROFILE['selected_locations_sha256'], PROFILE['selected_raw_sha256']) or
            [b['rva'] for b in selected['blocks']] != PROFILE['selected_blocks']):
        return {'supported': False, 'reason': 'logic_add32_selected_profile_mismatch'}
    if selected['branches'] != [{'rva': '0x198c3416', 'taken': '0x19863f29', 'unselected': '0x198c341c'}]:
        return {'supported': False, 'reason': 'logic_add32_geometry_branch_mismatch'}
    roles = [
        ('left_load', 'mov', 'eax, dword ptr [r9]'), ('right_load', 'mov', 'ecx, dword ptr [r9 + 4]'),
        ('saved_reserve', 'sub', 'r9, 4'), ('value_add', 'add', 'eax, ecx'),
        ('undefined_swap', 'bswap', 'cx'), ('result_store', 'mov', 'dword ptr [r9 + 8], eax'),
        ('flags_save', 'pushfq', ''), ('undefined_scan', 'bsr', 'rcx, r15'),
        ('flags_store', 'pop', 'qword ptr [r9]'), ('word_load', 'mov', 'ecx, dword ptr [r10]'),
        ('word_pointer', 'add', 'r10, 4'), ('word_xor', 'xor', 'ecx, r11d'),
        ('word_dec', 'dec', 'ecx'), ('word_xor2', 'xor', 'ecx, 0x1bdb5f16'),
        ('word_rol', 'rol', 'ecx, 3'), ('word_not', 'not', 'ecx'),
        ('key_save', 'push', 'r11'), ('key_word_update', 'xor', 'dword ptr [rsp], ecx'),
        ('key_restore', 'pop', 'r11'), ('word_sign', 'movsxd', 'rcx, ecx'),
        ('target_add', 'add', 'rdi, rcx'), ('frame_limit', 'lea', 'r8, [rsp + 0x140]'),
        ('stack_compare', 'cmp', 'r9, r8'), ('guard_ja', 'ja', '0x19863f29'),
        ('dispatch_push', 'push', 'rdi'), ('dispatch', 'ret', ''),
    ]
    stack = ['flags_save', 'flags_store', 'key_save', 'key_restore', 'dispatch_push', 'dispatch']
    guards = [
        ('r9', None, None, ['saved_reserve']), ('r10', None, None, ['word_pointer']),
        ('rdi', None, None, ['target_add']), ('r11', None, 'key_save', []),
        ('r11', 'key_restore', None, ['key_restore']),
        ('rax', 'left_load', 'result_store', ['left_load', 'value_add']),
        ('rcx', 'right_load', 'value_add', ['right_load']),
        ('rcx', 'word_load', 'target_add', ['word_load', 'word_xor', 'word_dec', 'word_xor2', 'word_rol', 'word_not', 'word_sign']),
        ('r8', 'frame_limit', 'guard_ja', ['frame_limit']), ('rsp', None, None, stack),
    ]
    proof = review_layout(graph, mode, RECIPE, roles, guards,
                          ['left_load', 'right_load', 'result_store', 'flags_store', 'word_load', 'key_word_update'],
                          stack, selected=selected, flags_pairs=(('value_add', 'flags_save'),))
    if not proof['supported']:
        return proof
    points = proof['checkpoints']
    if (points['undefined_swap']['instruction']['bytes'] != '660fc9' or
            points['undefined_scan']['instruction']['bytes'] != '490fbdcf' or
            points['word_load']['instruction']['bytes'] != '418b0a' or
            points['result_store']['instruction']['bytes'] != '41894108'):
        return {'supported': False, 'reason': 'logic_add32_width_or_dead_scratch_encoding_mismatch'}
    proof.update(
        mode=mode, dispatch_form='push_rdi_ret', source_register='r10', saved_cursor_register='r9',
        key_register='r11', target_register='rdi', operand_bytes=0, value_bytes=4,
        saved_adjust_bytes=-4, source_advance_bytes=4, requires_taken_branch_proof=True,
        original_sha256=ORIGINAL_SHA256, profile=deepcopy(PROFILE),
        profile_kind='whole_original_graph_and_selected_path_signature',
        value_effect='Read two DWORDs at old saved/saved+4, reserve4B, write DWORD sum at new+8 and a distinct8B flags snapshot at new. Adjacent bytes are preserved; EAX zero extension is not an8B memory store.',
        flags_effect='ADD EAX,ECX supplies32-bit arithmetic flags. BSWAP CX, the direct JMP and the result MOV are flags-neutral before PUSHFQ. Later BSR/ADD/OR scratch cannot modify that saved word. Geometry JA uses the last CMP R9,R8.',
        undefined_scratch_results=[{
            'instruction': points['undefined_swap']['instruction'], 'destination_result': 'undefined; not evaluated',
            'written_register': 'cx', 'operands_consumed_before_scratch': points['value_add']['instruction'],
            'full_kill': points['word_load']['instruction'],
            'basis': 'The right DWORD was consumed by ADD before BSWAP CX. BSWAP16 is flags-neutral and cannot alter EAX or its stored result. Only dead RCX scratch is used until MOV ECX,[R10] zero-extends and defines the entire family.'}],
        conditional_undefined_scratch_results=[{
            'instruction': points['undefined_scan']['instruction'], 'undefined_when': 'r15 == 0',
            'destination_result': 'not evaluated', 'full_overwrite': points['word_load']['instruction'],
            'flags_saved_before_scan': points['flags_save']['instruction'],
            'basis': 'BSR RCX,R15 and subsequent CH/RCX arithmetic are register-only after PUSHFQ. No source/saved/key/target or memory sink uses them; MOV ECX,[R10] fully replaces scratch before decoding.'}],
        repair_profile={'supported': False, 'reason': 'The false geometry arm is not reviewed; stop before committing it.'},
        dispatch_stack_effect={'net_rsp_adjust_bytes': 0, 'final_frame_minus_8': 'runtime target address',
                               'basis': 'Saved key low32 is XORed under PUSH/POP; final PUSH RDI/RET leaves target at frame-8.'},
        limits='One fixed ADD32 profile and exact taken geometry. Caller verifies the original DLL/hash closure. No undefined scratch result, false-arm repair, arbitrary CPU interpretation or gameplay window is inferred.')
    return proof


def add32_specs():
    return {RECIPE: {'operation': 'add32', 'operand_bytes': 0, 'value_bytes': 4,
                     'saved_adjust_bytes': -4, 'allows_literal_repair': False, 'decode': add32_dispatch}}
