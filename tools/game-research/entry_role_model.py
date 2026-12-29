"""Conditional standard-loader bindings, not a native executor or new handler."""
from copy import deepcopy
from stack_logic_model import term, constant, and64, or64, add64

IMAGE_BASE = 0x180000000
RDX = 'snapshot(rdx@0x197c549a)'
RDX_FREE = 'upper32(' + RDX + ')'
RCX = 'snapshot(rcx@0x197c54aa)'
R8 = 'snapshot(r8@0x197c54b8)'
RESERVED = 'entry_lpvReserved'
REASONS = {0: 'DLL_PROCESS_DETACH', 1: 'DLL_PROCESS_ATTACH',
           2: 'DLL_THREAD_ATTACH', 3: 'DLL_THREAD_DETACH'}
ASSUMPTIONS = [
    'The standard Windows DLL loader calls this PE AddressOfEntryPoint.',
    'The entry is called using the documented Windows x64 ABI.',
    'The reviewed prefix completes normally without an intervening asynchronous modification.',
    'Inherited Phase28 conditional projections and their memory/read constraints apply.',
]


def bindings(reason):
    if type(reason) is not int or reason not in REASONS:
        raise ValueError('Only the four documented DLL notifications')
    return {RDX: or64(and64({'op': 'opaque', 'symbol': RDX_FREE}, constant(0xffffffff00000000)), constant(reason)),
            RCX: add64(constant(IMAGE_BASE), {'op': 'opaque', 'symbol': 'DIR64_load_delta'}),
            R8: {'op': 'opaque', 'symbol': RESERVED}}


def refine_term(expression, reason):
    """Substitute leaves only; do not discard alias snapshots or infer flags."""
    replacement = bindings(reason)
    def walk(item):
        if isinstance(item, list):
            return [walk(x) for x in item]
        if not isinstance(item, dict):
            return item
        if item.get('op') == 'opaque' and item.get('symbol') in replacement:
            return deepcopy(replacement[item['symbol']])
        return {key: walk(value) for key, value in item.items()}
    return walk(expression)


def refine_tree(tree, reason):
    """Rewrite explicit terms and implicit symbolic value leaves recursively."""
    bindings(reason)
    if isinstance(tree, list):
        return [refine_tree(x, reason) for x in tree]
    if not isinstance(tree, dict):
        return tree
    if 'op' in tree:
        return refine_term(tree, reason)
    result = {key: refine_tree(value, reason) for key, value in tree.items()}
    if 'symbol' in tree and 'source' in tree:
        original = term(tree)
        refined = refine_term(original, reason)
        if original != refined:
            result.pop('value_u64_hex', None)
            result['term'] = refined
    return result


def prepare_context(parent, reason, parent_file, parent_sha):
    """Prepare a refined Phase28 frontier; does not project its next handler."""
    expected = int(reason != 1)
    bindings(reason)
    if parent['boolean_value'] != expected or parent['S_mod16'] != 0:
        raise ValueError('Parent is not in the standard-loader subdomain')
    bit = parent['condition']['predicate_bit']
    if (expected == 0 and bit is not None) or (expected == 1 and bit not in (0, 1)):
        raise ValueError('Lost the parent U condition')
    suffix = '' if bit is None else '-u' + ('zero' if bit else 'nonzero')
    return {'id': 'dll-' + str(reason) + suffix, 'reason': reason, 'reason_name': REASONS[reason],
            'assumptions': deepcopy(ASSUMPTIONS), 'parent_file': parent_file, 'parent_sha256': parent_sha,
            'parent_id': parent['id'], 'boolean_value': expected, 'S_mod16': 0,
            'condition': deepcopy(parent['condition']), 'mode': parent['mode'],
            'bindings': bindings(reason), 'rdx_upper32_remains_unknown': True,
            'entry_lpvReserved_observed': False, 'continuation_projected': False,
            'state': deepcopy(parent['frontier']['state']),
            'memory': refine_tree(parent['final_memory'], reason),
            'symbol_definitions': refine_tree(parent['symbol_definitions'], reason),
            'limits': 'Prepared conditional state only. U/V and normal completion remain assumptions; no actual loader call, gameplay execution or additional trace step observed.'}
