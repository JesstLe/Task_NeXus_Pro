"""One original R10 NAND32 graph and its taken geometry path.

Two distinct4B inputs, result4B and flags8B retain exact widths. Prefix RSI
scratch and saved-key scratch have no escaping value. Neither native code
nor the unreviewed false frame-copy arm is executed.
"""
from copy import deepcopy
import hashlib

from layout_transport_model import review_layout
from loader_logic_nand_model import nand32_dispatch
from loader_resume_classic_model import _structure_guard
from stack_value_model import selected_candidate

ORIGINAL_SHA256 = '09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'
RECIPE = 'init_r10_nand32_v1'
PROFILE = {
    'root_rva': '0x1986d61f', 'graph_instructions': 88, 'graph_native_bytes': 313,
    'graph_signature': '43d96fcc8748afc364f03318fd3c4ea793233ac9e0dc6e6a6d982d0b3e5eb480',
    'graph_locations_sha256': '1dbf83520c5a37a22dfc83ccaad76ac795a41e5976eb219e47bd00b8a73ae92e',
    'graph_raw_sha256': '55ffb8da4b6bb86307b2e8f88cef61b15c9c593c1ba817fa81470a0d89d2f7ab',
    'selected_instructions': 54, 'selected_native_bytes': 196,
    'selected_signature': '30ca368bac718f294fada44370bd541d10392e7c944e607c5804e590037cfaa6',
    'selected_locations_sha256': '0b4a7a30aa0a4ad038bc79d7d4a7d89b3ed6530c3f9da748bd09ee810990da2f',
    'selected_raw_sha256': 'c8f19ead7f29ca2362bb1536be2bd06a55483fc61fdd582b1aba724039137cf5',
    'blocks': ['0x1986d61f', '0x19851141', '0x19891db3', '0x19852e5a', '0x1986051f',
               '0x1984d64e', '0x1980ebba', '0x198916c7', '0x198c3416', '0x19863f29',
               '0x198c341c', '0x198793cc', '0x19888705', '0x1988c0a8'],
    'selected_blocks': ['0x1986d61f', '0x19851141', '0x19891db3', '0x19852e5a', '0x1986051f',
                        '0x1984d64e', '0x1980ebba', '0x198916c7', '0x198c3416', '0x19863f29'],
    'edges': [['0x1986d642', '0x19851141', 'direct_jump'],
              ['0x1985114a', '0x19891db3', 'direct_jump'],
              ['0x19891dd0', '0x19852e5a', 'direct_jump'],
              ['0x19852e61', '0x1986051f', 'direct_jump'],
              ['0x19860522', '0x1984d64e', 'direct_jump'],
              ['0x1984d680', '0x1980ebba', 'direct_jump'],
              ['0x1980ebba', '0x198916c7', 'direct_jump'],
              ['0x198916d6', '0x198c3416', 'direct_jump'],
              ['0x198c3416', '0x19863f29', 'direct_jump'],
              ['0x198c3416', '0x198c341c', 'conditional_fallthrough'],
              ['0x198c3457', '0x198793cc', 'direct_jump'],
              ['0x198793e8', '0x19888705', 'direct_jump'],
              ['0x19888706', '0x1988c0a8', 'direct_jump'],
              ['0x1988c0b1', '0x19863f29', 'direct_jump']],
}


def _signature(rows):
    raw = b''.join(bytes.fromhex(r['bytes']) for r in rows)
    text = '\n'.join('|'.join((r['rva'], r['bytes'], r['mnemonic'], r['operands'])) for r in rows)
    locations = '\n'.join('|'.join((r['rva'], r.get('file_offset', ''), r['bytes'])) for r in rows)
    return (len(rows), len(raw), hashlib.sha256(text.encode()).hexdigest(),
            hashlib.sha256(locations.encode()).hexdigest(), hashlib.sha256(raw).hexdigest())


def recognize_nand32(graph, mode):
    if mode != 'r10_forward':
        return {'supported': False, 'reason': 'different_init_nand32_layout'}
    if (graph.get('truncated') or graph.get('pending_frontier') or
            graph.get('root_rvas') != [PROFILE['root_rva']]):
        return {'supported': False, 'reason': 'init_nand32_bound_or_root'}
    invalid = _structure_guard(graph)
    if invalid:
        return invalid
    blocks = graph['blocks']
    if (_signature([r for b in blocks for r in b['instructions']]) != (
            PROFILE['graph_instructions'], PROFILE['graph_native_bytes'], PROFILE['graph_signature'],
            PROFILE['graph_locations_sha256'], PROFILE['graph_raw_sha256']) or
            [b['rva'] for b in blocks] != PROFILE['blocks']):
        return {'supported': False, 'reason': 'init_nand32_graph_profile_or_location_mismatch'}
    if ([[e['from'], e['to'], e['kind']] for e in graph.get('edges', [])] != PROFILE['edges'] or
            [b['stop'] for b in blocks] != ['direct_jump'] * 9 + ['return_target_unresolved'] + ['direct_jump'] * 4):
        return {'supported': False, 'reason': 'init_nand32_graph_edges_or_terminal_mismatch'}
    for block in blocks:
        for row in block['instructions']:
            if int(row['va'], 16) != 0x180000000 + int(row['rva'], 16):
                return {'supported': False, 'reason': 'init_nand32_preferred_va_mismatch'}
        for a, b in zip(block['instructions'], block['instructions'][1:]):
            if int(a['rva'], 16) + len(bytes.fromhex(a['bytes'])) != int(b['rva'], 16):
                return {'supported': False, 'reason': 'init_nand32_noncontiguous'}
    selected, reason = selected_candidate(graph, 1)
    if reason:
        return {'supported': False, 'reason': 'init_nand32_taken_path_not_reviewed', 'path_reason': reason}
    if (_signature([r for b in selected['blocks'] for r in b['instructions']]) != (
            PROFILE['selected_instructions'], PROFILE['selected_native_bytes'], PROFILE['selected_signature'],
            PROFILE['selected_locations_sha256'], PROFILE['selected_raw_sha256']) or
            [b['rva'] for b in selected['blocks']] != PROFILE['selected_blocks']):
        return {'supported': False, 'reason': 'init_nand32_selected_profile_mismatch'}
    roles = [
        ('left_load', 'mov', 'r8d, dword ptr [r9]'),
        ('right_scratch_shift', 'sal', 'sil, cl'), ('right_scratch_shld', 'shld', 'si, si, 0xc8'),
        ('right_scratch_setle', 'setle', 'sil'), ('right_load', 'mov', 'esi, dword ptr [r9 + 4]'),
        ('saved_reserve', 'sub', 'r9, 4'), ('left_not', 'not', 'r8d'), ('right_not', 'not', 'esi'),
        ('value_logic', 'or', 'r8d, esi'), ('result_store', 'mov', 'dword ptr [r9 + 8], r8d'),
        ('scratch_copy16', 'movzx', 'r8w, bl'), ('flags_save', 'pushfq', ''),
        ('flags_store', 'pop', 'qword ptr [r9]'), ('scratch_literal', 'mov', 'r8w, 0x193f'),
        ('scratch_dec', 'dec', 'r8b'), ('scratch_bit', 'btc', 'r8d, r15d'),
        ('word_load', 'mov', 'r8d, dword ptr [r10]'), ('word_pointer', 'add', 'r10, 4'),
        ('word_xor', 'xor', 'r8d, r11d'), ('word_neg1', 'neg', 'r8d'), ('word_dec', 'dec', 'r8d'),
        ('word_neg2', 'neg', 'r8d'), ('word_not', 'not', 'r8d'),
        ('key_save', 'push', 'r11'), ('key_scratch_xadd', 'xadd', 'r11b, r11b'),
        ('key_word_update', 'xor', 'dword ptr [rsp], r8d'), ('key_scratch_or', 'or', 'r11, 0x7c843d40'),
        ('key_restore', 'pop', 'r11'), ('word_sign', 'movsxd', 'r8, r8d'),
        ('target_add', 'add', 'rdi, r8'), ('frame_limit', 'lea', 'r8, [rsp + 0x140]'),
        ('stack_compare', 'cmp', 'r9, r8'), ('guard_ja', 'ja', '0x19863f29'),
        ('dispatch_push', 'push', 'rdi'), ('dispatch', 'ret', ''),
    ]
    stack = ['flags_save', 'flags_store', 'key_save', 'key_restore', 'dispatch_push', 'dispatch']
    guards = [
        ('r9', None, None, ['saved_reserve']), ('r10', None, None, ['word_pointer']),
        ('rdi', None, None, ['target_add']), ('r11', None, 'key_save', []),
        ('r11', 'key_restore', None, ['key_restore']),
        ('r8', 'left_load', 'result_store', ['left_load', 'left_not', 'value_logic']),
        ('rsi', 'right_load', 'value_logic', ['right_load', 'right_not']),
        ('r8', 'word_load', 'target_add', ['word_load', 'word_xor', 'word_neg1', 'word_dec',
                                        'word_neg2', 'word_not', 'word_sign']),
        ('r8', 'frame_limit', 'guard_ja', ['frame_limit']), ('rsp', None, None, stack),
    ]
    proof = review_layout(graph, mode, RECIPE, roles, guards,
                          ['left_load', 'right_load', 'result_store', 'flags_store', 'word_load', 'key_word_update'],
                          stack, selected=selected,
                          flags_pairs=(('value_logic', 'flags_save'),))
    if not proof['supported']:
        return proof
    points = proof['checkpoints']
    proof.update(
        mode=mode, dispatch_form='push_rdi_ret', source_register='r10', saved_cursor_register='r9',
        key_register='r11', target_register='rdi', operand_bytes=0, value_bytes=4,
        saved_adjust_bytes=-4, source_advance_bytes=4, original_sha256=ORIGINAL_SHA256,
        profile=deepcopy(PROFILE), profile_kind='whole_original_graph_and_selected_path_signature',
        reused_decoder_interface={'helper': 'loader_logic_nand_model.nand32_dispatch',
            'formula': 'n=NOT32(NEG32(DEC32(NEG32(word XOR key.low32)))); key=key XOR n; target+=SIGN32(n)'},
        value_effect='Read DWORDs at old saved and old saved+4; reserve4B. Store NAND32 result at new saved+8 and flags8B at new saved, without widening adjacent4B values.',
        flags_effect='NOT32 operands then OR32 produce NAND32 status flags; MOV result, MOVZX R8W and direct JMP preserve them until PUSHFQ. Later DEC/BTC cannot change that saved word. CMP R9,R8 independently supplies the taken JA flags.',
        scratch_review=[{
            'family': 'rsi', 'instructions': [points[n]['instruction'] for n in (
                'right_scratch_shift', 'right_scratch_shld', 'right_scratch_setle')],
            'full_kill': points['right_load']['instruction'], 'result_evaluated': False,
            'basis': 'The16-bit SHLD encoded count0xc8 masks to8; its OF for multi-bit shifting is undefined. SETLE can consume that dead flag result, but MOV ESI replaces the full family before the right NAND operand; value OR later defines the retained status flags.'}, {
            'family': 'r8', 'instructions': [points[n]['instruction'] for n in (
                'scratch_copy16', 'scratch_literal', 'scratch_dec', 'scratch_bit')],
            'full_kill': points['word_load']['instruction'], 'result_evaluated': False,
            'basis': 'The result DWORD is stored before partial R8 scratch. MOVZX does not change saved OR flags; DEC/BTC occur after PUSHFQ/POP. MOV R8D,[R10] replaces all64 bits before decoder use.'}, {
            'family': 'r11', 'instructions': [points[n]['instruction'] for n in (
                'key_scratch_xadd', 'key_scratch_or')], 'full_kill': points['key_restore']['instruction'],
            'result_evaluated': False,
            'basis': 'PUSH R11 precedes same-register byte XADD and OR scratch. Only XOR DWORD[RSP],R8D updates the saved key. POP restores all64 bits; target ADD and final geometry CMP overwrite scratch flags.'}],
        geometry_contract={'new_saved_delta_bytes': -4, 'limit_from_frame_bytes': 320,
                           'condition': 'unsigned(new saved) > unsigned(frame+320)', 'taken_only': True},
        dispatch_stack_effect={'net_rsp_adjust_bytes': 0, 'final_frame_minus_8': 'updated target pointer',
                               'basis': 'PUSH RDI/RET replaces the earlier saved-key residual at frame-8.'},
        requires_taken_branch_proof=True,
        repair_profile={'supported': False, 'reason': 'The false geometry frame-copy arm is not enabled.'},
        limits='One fixed88-row NAND32 original graph and54-row taken path. Operand values come from actual represented4B state and are not assigned by this profile. Caller verifies actual JA and DLL/hash closure; no undefined scratch, false repair, process memory or gameplay identity is inferred.')
    return proof


def nand_specs():
    return {RECIPE: {'operation': 'nand32', 'operand_bytes': 0, 'value_bytes': 4,
                     'saved_adjust_bytes': -4, 'allows_literal_repair': False, 'decode': nand32_dispatch}}
