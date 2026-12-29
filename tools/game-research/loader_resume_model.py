"""Fixed continuation rules after the Phase33 return/source frontiers."""
from loader_masks_model import recognize_following as previous_recognize,recipe_specs as previous_specs
from loader_resume_read_model import recognize_read,read_specs
from loader_resume_classic_model import recognize_classic,classic_specs


def recognize_following(graph,mode):
    parent=previous_recognize(graph,mode)
    if not parent['supported'] and parent.get('reason')=='internal_block_control_transfer':return parent
    attempts={'previous':parent,'read':recognize_read(graph,mode),'classic':recognize_classic(graph,mode)}
    accepted=[p for p in attempts.values() if p['supported']]
    return accepted[0] if len(accepted)==1 else {'supported':False,
        'reason':'ambiguous_loader_resume_rule' if accepted else 'no_reviewed_loader_resume_rule','attempts':attempts}


def recipe_specs():
    specs=previous_specs();specs.update(read_specs());specs.update(classic_specs());return specs
