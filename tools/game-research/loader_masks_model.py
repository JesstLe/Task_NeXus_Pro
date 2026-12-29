"""Reviewed loader mask consumers after the frozen Phase32 frontiers."""
from loader_bits_model import recognize_following as previous_recognize,recipe_specs as previous_specs
from loader_mask_boundary_model import recognize_boundary,boundary_specs
from loader_mask_word_model import recognize_word,word_specs
from loader_masks_source_model import recognize_source,source_specs


def recognize_following(graph,mode):
    parent=previous_recognize(graph,mode)
    if not parent['supported'] and parent.get('reason')=='internal_block_control_transfer':return parent
    attempts={'previous':parent,'boundary':recognize_boundary(graph,mode),'word':recognize_word(graph,mode),'source':recognize_source(graph,mode)}
    accepted=[p for p in attempts.values() if p['supported']]
    return accepted[0] if len(accepted)==1 else {'supported':False,
        'reason':'ambiguous_loader_masks_rule' if accepted else 'no_reviewed_loader_masks_rule','attempts':attempts}


def recipe_specs():
    specs=previous_specs();specs.update(boundary_specs());specs.update(word_specs());specs.update(source_specs())
    return specs
