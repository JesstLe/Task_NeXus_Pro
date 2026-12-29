"""Ordinary named effects for the bounded Phase38 event stream."""
from loader_callbacks_model import recognize_following as previous_recognize,recipe_specs as previous_specs
from loader_stream_rsi_model import recognize_rsi_add,rsi_add_specs
from loader_stream_dword_model import recognize_dword_frame,dword_specs


def recognize_following(graph,mode):
    parent=previous_recognize(graph,mode)
    if not parent['supported'] and parent.get('reason')=='internal_block_control_transfer':return parent
    attempts={'previous':parent,'rsi_add':recognize_rsi_add(graph,mode),'dword_frame':recognize_dword_frame(graph,mode)}
    accepted=[p for p in attempts.values() if p['supported']]
    return accepted[0] if len(accepted)==1 else {'supported':False,
        'reason':'ambiguous_loader_stream_rule' if accepted else 'no_reviewed_loader_stream_rule','attempts':attempts}


def recipe_specs():
    specs=previous_specs();specs.update(rsi_add_specs());specs.update(dword_specs());return specs
