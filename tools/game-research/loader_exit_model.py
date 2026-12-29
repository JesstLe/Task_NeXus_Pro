"""Fixed continuation effects after the Phase35 native-exit frontiers."""
from loader_handoff_model import recognize_following as previous_recognize,recipe_specs as previous_specs
from loader_exit_bitlogic_model import recognize_bitlogic,bitlogic_specs
from loader_exit_rsi_model import recognize_rsi,rsi_specs


def recognize_following(graph,mode):
    parent=previous_recognize(graph,mode)
    if not parent['supported'] and parent.get('reason')=='internal_block_control_transfer':return parent
    attempts={'previous':parent,'bitlogic':recognize_bitlogic(graph,mode),'rsi':recognize_rsi(graph,mode)}
    accepted=[p for p in attempts.values() if p['supported']]
    return accepted[0] if len(accepted)==1 else {'supported':False,
        'reason':'ambiguous_loader_exit_rule' if accepted else 'no_reviewed_loader_exit_rule','attempts':attempts}


def recipe_specs():
    specs=previous_specs();specs.update(bitlogic_specs());specs.update(rsi_specs());return specs
