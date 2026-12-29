"""Adapt observed classic R10-reverse effects to the current engine schema.

This layout uses R10 for the reverse encoded source, R9 for the saved cursor,
RDI for the rolling key, and RSI for the dispatch target. Only the four old
effects observed after root 0x1988dfcf are enabled. Frozen recognizers and
pure decoders retain their original semantics; the original proof is kept.
No legacy false-arm repair is enabled, and no native interpreter is added.
"""
from copy import deepcopy
from functools import partial

from context_transport_model import recognize_transport
from entry_dispatch_model import first_context_transfer
from stack_value_model import recognize_value, selected_candidate, fold_value


PREFIX = 'r10_reverse_'
CONTRACTS = {
    'context_qword_transport_v1': ('transport', 1, 8),
    'constant_qword_push_v1': ('constant', 8, 8),
    'frame_qword_push_v1': ('frame', 1, 8),
    'stack_add64_flags_v1': ('add', 0, 8),
}


def classic_dispatch(kind, key, operand, word, target):
    """Run only the frozen pure decoder and normalize its result field names."""
    if kind not in CONTRACTS:
        raise ValueError('Classic decoder has no reviewed named effect')
    if kind == 'context_qword_transport_v1':
        original = first_context_transfer(
            {'rolling_key_hex': hex(key), 'target_rva': hex(target)}, operand, word)
        # first_context_transfer's stored_symbol describes its original first
        # transfer, not an arbitrary current saved value. Do not propagate it.
        return {
            'frame_offset_bytes': original['context_frame_offset'],
            'key_after_operand_hex': original['key_after_operand'],
            'decoded_offset_u32': original['decoded_u32'],
            'signed_offset': original['signed_offset'],
            'next_target_rva': original['target_rva'],
            'rolling_key_hex': original['rolling_key_hex'],
        }
    return fold_value(kind, key, operand, word, target)


def _dispatch_without_operand(kind, key, word, target):
    return classic_dispatch(kind, key, None, word, target)


def _structure_guard(graph):
    if graph.get('truncated') or len(graph.get('root_rvas', [])) != 1:
        return {'supported': False, 'reason': 'classic_bounded_or_multiple_roots'}
    blocks = graph.get('blocks', [])
    if not blocks or len({b['rva'] for b in blocks}) != len(blocks):
        return {'supported': False, 'reason': 'classic_missing_or_duplicate_blocks'}
    if blocks[0]['rva'] != graph['root_rvas'][0]:
        return {'supported': False, 'reason': 'classic_root_order_mismatch'}
    for block in blocks:
        rows = block.get('instructions', [])
        if not rows or rows[0]['rva'] != block['rva']:
            return {'supported': False, 'reason': 'classic_block_entry_mismatch'}
        for row in rows[:-1]:
            mnemonic = row.get('mnemonic', '')
            if mnemonic.startswith(('j', 'loop', 'call')) or mnemonic in (
                    'ret', 'retf', 'iret', 'iretd', 'iretq'):
                return {'supported': False, 'reason': 'internal_block_control_transfer',
                        'rva': row.get('rva')}
    return None


def _normalize_proof(graph, legacy):
    guarded = bool(legacy.get('requires_taken_branch_proof'))
    selected, reason = selected_candidate(graph, int(guarded))
    if reason:
        return {'supported': False, 'reason': 'classic_path_not_reviewed',
                'path_reason': reason}
    block_rvas = [b['rva'] for b in selected['blocks']]
    old_blocks = legacy.get('selected_candidate_block_rvas')
    if old_blocks is not None and old_blocks != block_rvas:
        return {'supported': False, 'reason': 'classic_selected_path_disagrees'}
    rows = [row for block in selected['blocks'] for row in block['instructions']]
    points = legacy['checkpoints']
    for point in points.values():
        index = point['index']
        if not 0 <= index < len(rows) or point['instruction'] != rows[index]:
            return {'supported': False, 'reason': 'classic_checkpoint_index_disagrees'}
    if points['dispatch']['index'] != len(rows) - 1:
        return {'supported': False, 'reason': 'classic_dispatch_not_terminal'}
    dispatch = (rows[-1]['mnemonic'], rows[-1]['operands'])
    if dispatch == ('jmp', 'rsi'):
        form = 'jmp_rsi'
    elif (dispatch == ('ret', '') and len(rows) >= 2
          and (rows[-2]['mnemonic'], rows[-2]['operands']) == ('push', 'rsi')):
        form = 'push_rsi_ret'
    else:
        return {'supported': False, 'reason': 'classic_dispatch_form_not_reviewed'}
    if legacy['dispatch_form'] != form:
        return {'supported': False, 'reason': 'classic_dispatch_form_disagrees'}
    old_branch = legacy.get('conditional_candidate')
    if ([old_branch] if old_branch else []) != selected['branches']:
        return {'supported': False, 'reason': 'classic_condition_disagrees'}
    spans = deepcopy(legacy.get('retained_flags_spans', []))
    single = legacy.get('retained_flags_span')
    if not spans and single and single.get('from') is not None:
        spans = [deepcopy(single)]
    if guarded and not any(s['from'] == 'stack_compare' and s['to'] == 'guard_ja'
                           for s in spans):
        return {'supported': False, 'reason': 'classic_geometry_flags_missing'}
    proof = deepcopy(legacy)
    proof.update(
        recipe=PREFIX + legacy['recipe'], mode='r10_reverse',
        legacy_recipe=legacy['recipe'], legacy_proof=deepcopy(legacy),
        selected_candidate_block_rvas=block_rvas,
        conditional_candidates=deepcopy(selected['branches']),
        retained_flags_spans=spans, register_effect_adjustments=[],
        candidate_instruction_records=len(rows), dispatch_form=form,
        source_register='r10', saved_cursor_register='r9',
        key_register='rdi', target_register='rsi',
        repair_profile={
            'supported': False,
            'reason': 'Classic false-arm repair is not adapted; stop before committing a false geometry branch.',
        },
        adapter_scope='Schema normalization only. Frozen checkpoints, liveness, memory widths, flag guards and decoder formulas remain authoritative.',
    )
    return proof


def recognize_classic(graph, mode):
    if mode != 'r10_reverse':
        return {'supported': False, 'reason': 'different_classic_register_layout'}
    invalid = _structure_guard(graph)
    if invalid:
        return invalid
    attempts = {}
    for kind in CONTRACTS:
        try:
            proof = (recognize_transport(graph) if kind == 'context_qword_transport_v1'
                     else recognize_value(graph, kind))
        except (StopIteration, ValueError):
            proof = {'supported': False, 'reason': 'classic_instruction_decode_failed'}
        attempts[kind] = _normalize_proof(graph, proof) if proof['supported'] else proof
    accepted = [p for p in attempts.values() if p['supported']]
    return accepted[0] if len(accepted) == 1 else {
        'supported': False,
        'reason': 'ambiguous_classic_rule' if accepted else 'no_reviewed_classic_rule',
        'attempts': attempts,
    }


def classic_specs():
    return {
        PREFIX + kind: {
            'operation': operation, 'operand_bytes': operand_bytes,
            'value_bytes': value_bytes, 'allows_literal_repair': False,
            'decode': partial(classic_dispatch, kind) if operand_bytes
                      else partial(_dispatch_without_operand, kind),
        }
        for kind, (operation, operand_bytes, value_bytes) in CONTRACTS.items()
    }
