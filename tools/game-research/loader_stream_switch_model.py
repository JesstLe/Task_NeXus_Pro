"""A finite registry of five previously reviewed source/layout handoffs.

Every route is an exact (input mode, original root RVA) pair. Recognition
delegates to an immutable fixed-profile helper and keeps its proof unchanged.
This registry adds no native instruction evaluation, general register
renaming, process access, source-memory acquisition or new profile shape.
The caller must verify whole-DLL/helper hashes, pointer provenance, raw-zero
DIR64 and the original encoded DWORD before committing any projected effect.
"""
from copy import deepcopy
from functools import partial

import loader_resume_switch_model as resume
import loader_handoff_switch_model as handoff
import loader_exit_switch_model as exit_switch

ORIGINAL_SHA256 = '09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'

# input_mode, root_rva, output_mode, frozen_helper_family, original_recipe.
# Do not infer additional routes from a root prefix, register name or suffix.
_ROUTES = (
    ('reverse', '0x197eab94', 'reverse', 'resume', 'resume_reverse_source_v1'),
    ('rdi_reverse', '0x197f732b', 'r10_reverse', 'resume', 'resume_rdi_to_r10_reverse_v1'),
    ('reverse', '0x1979a9f8', 'r10_forward', 'handoff', 'handoff_reverse_to_r10_forward_v1'),
    ('reverse', '0x1989245f', 'rdi_reverse', 'handoff', 'handoff_reverse_to_rdi_reverse_v1'),
    ('r10_reverse', '0x19868617', 'rsi_reverse', 'exit', 'exit_r10_reverse_to_rsi_reverse_v1'),
)
_HELPERS = {
    'resume': {'file': 'loader_resume_switch_model.py',
               'sha256': '0a0974d21368f2e09dd6b527d30587f737c47c712c9ad2e14784a0eef309c5d2'},
    'handoff': {'file': 'loader_handoff_switch_model.py',
                'sha256': '33cd3126563d4506c8cf5634ad137856714703706248743e6438d21719404921'},
    'exit': {'file': 'loader_exit_switch_model.py',
             'sha256': '654b827beccbae5f185bc487b106abb346f398776d7d426f27408c422c796e31'},
}


def _source_versions_agree():
    return all(value == ORIGINAL_SHA256 for value in (
        resume.ORIGINAL_SHA256, handoff.ORIGINAL_SHA256, exit_switch.ORIGINAL_SHA256))


def _profile_contract(route):
    input_mode, root, output_mode, family, recipe = route
    if family == 'resume':
        contract = resume._contract(resume.PROFILES[root])
    elif family == 'handoff':
        contract = handoff._contract(handoff.PROFILES[root])
    elif family == 'exit':
        contract = exit_switch.source_contract()
    else:
        raise ValueError('Unknown frozen switch helper family')
    if (contract['recipe'] != recipe or contract['input_mode'] != input_mode or
            contract['mode'] != output_mode or contract['saved_advance_bytes'] != 8 or
            contract['dispatch_stack_net_bytes'] != 0 or contract['native_residual_offset_from_F'] != -8 or
            contract['relocation_type'] != 10 or contract['relocation_raw_hex'] != '00' * 8):
        raise ValueError('Frozen switch contract disagrees with its finite registry route')
    return deepcopy(contract)


def _route_for_recipe(recipe):
    routes = [route for route in _ROUTES if route[4] == recipe]
    if len(routes) != 1:
        raise ValueError('Ambiguous reviewed source-switch recipe' if routes else 'Unknown reviewed source-switch recipe')
    return routes[0]


def recognize_switch(graph, input_mode):
    """Dispatch exactly one registered input-mode/root pair, preserving proof."""
    if not _source_versions_agree():
        return {'supported': False, 'reason': 'stream_switch_source_version_disagreement'}
    if (graph.get('truncated') or graph.get('pending_frontier') or
            len(graph.get('root_rvas', [])) != 1):
        return {'supported': False, 'reason': 'stream_switch_bound_or_roots'}
    root = graph['root_rvas'][0]
    routes = [route for route in _ROUTES if (route[0], route[1]) == (input_mode, root)]
    if len(routes) > 1:
        return {'supported': False, 'reason': 'ambiguous_stream_switch_route'}
    if not routes:
        expected_modes = sorted({route[0] for route in _ROUTES if route[1] == root})
        return {'supported': False,
                'reason': 'stream_switch_input_mode_mismatch' if expected_modes else 'unregistered_stream_switch_root',
                'input_mode': input_mode, 'root_rva': root, 'expected_input_modes': expected_modes}
    route = routes[0]
    family = route[3]
    # The older resume API has no input-mode argument, so its exact mode is
    # guarded above and checked again in the returned immutable contract.
    if family == 'resume':
        proof = resume.recognize_switch(graph)
    elif family == 'handoff':
        proof = handoff.recognize_switch(graph, input_mode)
    elif family == 'exit':
        proof = exit_switch.recognize_switch(graph, input_mode)
    else:
        return {'supported': False, 'reason': 'unregistered_stream_switch_helper'}
    if not proof['supported']:
        return deepcopy(proof)
    contract = _profile_contract(route)
    if (any(proof.get(key) != value for key, value in contract.items()) or
            proof.get('original_sha256') != ORIGINAL_SHA256):
        return {'supported': False, 'reason': 'stream_switch_proof_contract_disagreement'}
    # No recipe, signature, byte/location digest, guard, scratch theorem or
    # legacy proof is renamed, removed or widened by the registry.
    return deepcopy(proof)


def switch_dispatch(recipe, preferred, word):
    """Delegate only one of the five frozen pure integer source decoders."""
    if not _source_versions_agree():
        raise ValueError('Frozen source versions disagree')
    route = _route_for_recipe(recipe)
    if route[3] == 'resume':
        result = resume.switch_dispatch(recipe, preferred, word)
    elif route[3] == 'handoff':
        result = handoff.switch_dispatch(recipe, preferred, word)
    elif route[3] == 'exit':
        result = exit_switch.switch_dispatch(recipe, preferred, word)
    else:
        raise ValueError('Unknown frozen switch helper family')
    if any(result.get(key) != value for key, value in _profile_contract(route).items()):
        raise ValueError('Frozen decoder result disagrees with its reviewed source contract')
    return deepcopy(result)


def switch_specs():
    """Return source-effect contracts, deliberately without ordinary op fields.

    decode accepts (preferred_u64, encoded_u32). The helper hashes are frozen
    requirements for the caller; this pure registry does not hash filesystem
    contents or assert that a source DWORD has actually been acquired.
    """
    if (len(_ROUTES) != 5 or len({(r[0], r[1]) for r in _ROUTES}) != len(_ROUTES) or
            len({r[4] for r in _ROUTES}) != len(_ROUTES)):
        raise ValueError('Ambiguous or changed finite source-switch registry')
    if not _source_versions_agree():
        raise ValueError('Frozen source versions disagree')
    result = {}
    for route in _ROUTES:
        helper = _HELPERS[route[3]]
        result[route[4]] = {
            'input_mode': route[0], 'root_rva': route[1], 'mode': route[2],
            'decode': partial(switch_dispatch, route[4]),
            'profile_contract': _profile_contract(route),
            'recognizer_helper': helper['file'],
            'recognizer_helper_path': 'tools/game-research/' + helper['file'],
            'recognizer_helper_sha256': helper['sha256'],
            'original_sha256': ORIGINAL_SHA256,
        }
    return result
