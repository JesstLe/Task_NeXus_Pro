"""Fixed named effects after the Phase34 source/layout boundaries."""
from loader_resume_model import recognize_following as previous_recognize,recipe_specs as previous_specs
from loader_handoff_classic_model import recognize_cursor,cursor_specs
from loader_handoff_access_model import recognize_access,access_specs


def recognize_following(graph,mode):
    parent=previous_recognize(graph,mode)
    if not parent['supported'] and parent.get('reason')=='internal_block_control_transfer':return parent
    attempts={'previous':parent,'cursor':recognize_cursor(graph,mode),'access':recognize_access(graph,mode)}
    accepted=[p for p in attempts.values() if p['supported']]
    return accepted[0] if len(accepted)==1 else {'supported':False,
        'reason':'ambiguous_loader_handoff_rule' if accepted else 'no_reviewed_loader_handoff_rule','attempts':attempts}


def recipe_specs():
    specs=previous_specs();specs.update(cursor_specs());specs.update(access_specs());return specs
