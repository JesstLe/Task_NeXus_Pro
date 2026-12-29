"""One original RSI cursor-push graph and its taken geometry path.

The pushed QWORD is the old saved-cursor address, not its contents. All78
original rows and the39-row taken path have independent fixed signatures.
The false frame-copy arm and all scratch SP/rotate values stay unevaluated.
"""
from copy import deepcopy
import hashlib

from layout_transport_model import review_layout
from loader_callbacks_rsi_model import cursor_dispatch
from loader_resume_classic_model import _structure_guard
from stack_value_model import selected_candidate

ORIGINAL_SHA256 = '09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'
RECIPE = 'init_rsi_saved_cursor_push_v1'
PROFILE = {
    'root_rva': '0x1983c55c', 'graph_instructions': 78, 'graph_native_bytes': 268,
    'graph_signature': 'fe6f3647a1a5a2c87de8cc28d25da7e83c6c129ca8bc6f4de5f65be94d216249',
    'graph_locations_sha256': 'f56810034deeb214d48fe42b50bf468ee4ae2a4c429ed055290dc2d7d3fffb6d',
    'graph_raw_sha256': '324fc611c35ef71da51e235e55d6a68d00c7b1865a43daa250ef277021cb75e5',
    'selected_instructions': 39, 'selected_native_bytes': 134,
    'selected_signature': '063878765c7f03a99e75c4661d5e3b320727e7f611e37f5ebdfe29f00cb7a4d6',
    'selected_locations_sha256': '599cbfdab3285dc45ce8740645901e7e8c7de77e985266287e8fadb73528907e',
    'selected_raw_sha256': 'eef148249ac645dfea63b7a1803af27695105cfa97c4209eb4b1923707798c01',
    'blocks': ['0x1983c55c', '0x1982731f', '0x198ad536', '0x1984b9ff', '0x198560c9',
               '0x1988132c', '0x198560da', '0x1982f188', '0x197c175a', '0x19867e98',
               '0x1985f103', '0x198dc270'],
    'selected_blocks': ['0x1983c55c', '0x1982731f', '0x198ad536', '0x1984b9ff',
                        '0x198560c9', '0x1988132c'],
    'edges': [['0x1983c581', '0x1982731f', 'direct_jump'],
              ['0x19827322', '0x198ad536', 'direct_jump'],
              ['0x198ad56c', '0x1984b9ff', 'direct_jump'],
              ['0x1984b9ff', '0x198560c9', 'direct_jump'],
              ['0x198560d4', '0x1988132c', 'direct_jump'],
              ['0x198560d4', '0x198560da', 'conditional_fallthrough'],
              ['0x1985610a', '0x1982f188', 'direct_jump'],
              ['0x1982f18b', '0x197c175a', 'direct_jump'],
              ['0x197c175d', '0x19867e98', 'direct_jump'],
              ['0x19867eb8', '0x1985f103', 'direct_jump'],
              ['0x1985f104', '0x198dc270', 'direct_jump'],
              ['0x198dc281', '0x1988132c', 'direct_jump']],
}


def _signature(rows):
    raw = b''.join(bytes.fromhex(r['bytes']) for r in rows)
    text = '\n'.join('|'.join((r['rva'], r['bytes'], r['mnemonic'], r['operands'])) for r in rows)
    locations = '\n'.join('|'.join((r['rva'], r.get('file_offset', ''), r['bytes'])) for r in rows)
    return (len(rows), len(raw), hashlib.sha256(text.encode()).hexdigest(),
            hashlib.sha256(locations.encode()).hexdigest(), hashlib.sha256(raw).hexdigest())


def recognize_rsi_cursor(graph, mode):
    if mode != 'rsi_reverse':
        return {'supported': False, 'reason': 'different_init_cursor_layout'}
    if (graph.get('truncated') or graph.get('pending_frontier') or
            graph.get('root_rvas') != [PROFILE['root_rva']]):
        return {'supported': False, 'reason': 'init_cursor_bound_or_root'}
    invalid = _structure_guard(graph)
    if invalid:
        return invalid
    blocks = graph['blocks']
    if (_signature([r for b in blocks for r in b['instructions']]) != (
            PROFILE['graph_instructions'], PROFILE['graph_native_bytes'], PROFILE['graph_signature'],
            PROFILE['graph_locations_sha256'], PROFILE['graph_raw_sha256']) or
            [b['rva'] for b in blocks] != PROFILE['blocks']):
        return {'supported': False, 'reason': 'init_cursor_graph_profile_or_location_mismatch'}
    if ([[e['from'], e['to'], e['kind']] for e in graph.get('edges', [])] != PROFILE['edges'] or
            [b['stop'] for b in blocks] != ['direct_jump'] * 5 + ['return_target_unresolved'] + ['direct_jump'] * 6):
        return {'supported': False, 'reason': 'init_cursor_graph_edges_or_terminal_mismatch'}
    for block in blocks:
        for row in block['instructions']:
            if int(row['va'], 16) != 0x180000000 + int(row['rva'], 16):
                return {'supported': False, 'reason': 'init_cursor_preferred_va_mismatch'}
        for a, b in zip(block['instructions'], block['instructions'][1:]):
            if int(a['rva'], 16) + len(bytes.fromhex(a['bytes'])) != int(b['rva'], 16):
                return {'supported': False, 'reason': 'init_cursor_noncontiguous'}
    selected, reason = selected_candidate(graph, 1)
    if reason:
        return {'supported': False, 'reason': 'init_cursor_taken_path_not_reviewed', 'path_reason': reason}
    if (_signature([r for b in selected['blocks'] for r in b['instructions']]) != (
            PROFILE['selected_instructions'], PROFILE['selected_native_bytes'], PROFILE['selected_signature'],
            PROFILE['selected_locations_sha256'], PROFILE['selected_raw_sha256']) or
            [b['rva'] for b in selected['blocks']] != PROFILE['selected_blocks']):
        return {'supported': False, 'reason': 'init_cursor_selected_profile_mismatch'}
    roles = [
        ('cursor_copy', 'mov', 'rbx, rdi'), ('stack_allocate', 'sub', 'rdi, 8'),
        ('stack_store', 'mov', 'qword ptr [rdi], rbx'),
        ('scratch_copy16', 'movzx', 'dx, dl'), ('word_pointer', 'sub', 'rsi, 4'),
        ('scratch_dec', 'dec', 'edx'), ('scratch_copy8', 'movzx', 'dx, r13b'),
        ('word_load', 'mov', 'edx, dword ptr [rsi]'), ('word_xor', 'xor', 'edx, r8d'),
        ('word_inc', 'inc', 'edx'), ('word_neg', 'neg', 'edx'),
        ('word_xor2', 'xor', 'edx, 0x3fcd6085'), ('word_not', 'not', 'edx'),
        ('key_save', 'push', 'r8'), ('key_scratch_SP', 'sub', 'r8w, sp'),
        ('key_scratch_rotate', 'rcl', 'r8b, 0xde'), ('key_scratch_variable', 'ror', 'r8b, cl'),
        ('key_word_update', 'xor', 'dword ptr [rsp], edx'), ('key_scratch_bit', 'bts', 'r8, r8'),
        ('key_restore', 'pop', 'r8'), ('word_sign', 'movsxd', 'rdx, edx'),
        ('target_add', 'add', 'r11, rdx'), ('frame_limit', 'lea', 'rdx, [rsp + 0x140]'),
        ('stack_compare', 'cmp', 'rdi, rdx'), ('guard_ja', 'ja', '0x1988132c'),
        ('dispatch_push', 'push', 'r11'), ('dispatch', 'ret', ''),
    ]
    stack = ['key_save', 'key_restore', 'dispatch_push', 'dispatch']
    guards = [
        ('rdi', None, None, ['stack_allocate']), ('rsi', None, None, ['word_pointer']),
        ('rbx', 'cursor_copy', 'stack_store', ['cursor_copy']),
        ('r8', None, 'key_save', []), ('r8', 'key_restore', None, ['key_restore']),
        ('r11', None, None, ['target_add']),
        ('rdx', 'word_load', 'target_add', ['word_load', 'word_xor', 'word_inc', 'word_neg',
                                         'word_xor2', 'word_not', 'word_sign']),
        ('rdx', 'frame_limit', 'guard_ja', ['frame_limit']), ('rsp', None, None, stack),
    ]
    proof = review_layout(graph, mode, RECIPE, roles, guards,
                          ['stack_store', 'word_load', 'key_word_update'], stack, selected=selected)
    if not proof['supported']:
        return proof
    points = proof['checkpoints']
    proof.update(
        mode=mode, dispatch_form='push_r11_ret', source_register='rsi', saved_cursor_register='rdi',
        key_register='r8', target_register='r11', operand_bytes=0, value_bytes=8,
        saved_adjust_bytes=-8, source_advance_bytes=-4, original_sha256=ORIGINAL_SHA256,
        profile=deepcopy(PROFILE), profile_kind='whole_original_graph_and_selected_path_signature',
        reused_decoder_interface={'helper': 'loader_callbacks_rsi_model.cursor_dispatch',
            'formula': 'n=NOT32(NEG32(INC32(word XOR key.low32)) XOR 0x3fcd6085); key=key XOR n; target+=SIGN32(n)'},
        value_effect='Copy old saved-cursor address; decrement saved by8 and write that full8B address at new saved. This is not a load of the old saved contents.',
        scratch_review=[{
            'family': 'rdx', 'instructions': [points[n]['instruction'] for n in (
                'scratch_copy16', 'scratch_dec', 'scratch_copy8')],
            'full_kill': points['word_load']['instruction'], 'result_evaluated': False,
            'basis': 'Only dead DX/EDX is modified before the full DWORD load, which zero extends. TEST SPL and the earlier partial arithmetic do not supply a retained flags value.'}, {
            'family': 'r8', 'instructions': [points[n]['instruction'] for n in (
                'key_scratch_SP', 'key_scratch_rotate', 'key_scratch_variable', 'key_scratch_bit')],
            'full_kill': points['key_restore']['instruction'], 'result_evaluated': False,
            'concrete_SP_acquired': False,
            'basis': 'PUSH R8 precedes all scratch writes. Only XOR DWORD[RSP],EDX changes the saved key. POP restores the complete key and keeps its high32. Scratch rotate/BTS results and flags do not escape; target ADD and final geometry CMP replace the relevant flags.'}],
        flags_effect='The only projected conditional flags come from CMP RDI,RDX immediately before JA. No flags snapshot is projected. Flat64 separate stack/image domains, no address wrap and normal completion remain conditions.',
        geometry_contract={'new_saved_delta_bytes': -8, 'limit_from_frame_bytes': 320,
                           'condition': 'unsigned(new saved) > unsigned(frame+320)',
                           'taken_only': True},
        dispatch_stack_effect={'net_rsp_adjust_bytes': 0, 'final_frame_minus_8': 'updated target pointer',
                               'basis': 'PUSH R11/RET replaces the earlier key residual at frame-8.'},
        requires_taken_branch_proof=True,
        repair_profile={'supported': False, 'reason': 'The false frame relocation/copy path is retained in the full signature but not enabled.'},
        limits='One fixed78-row original graph and39-row taken cursor path. Caller proves the actual JA condition before commit and verifies original DLL/hash closure. No false-arm copy, scratch value, SP address, process memory or gameplay identity is inferred.')
    return proof


def cursor_specs():
    return {RECIPE: {'operation': 'cursor', 'operand_bytes': 0, 'value_bytes': 8,
                     'allows_literal_repair': False, 'decode': cursor_dispatch}}
