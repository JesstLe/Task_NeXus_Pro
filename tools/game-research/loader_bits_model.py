"""Strict next loader bit/WORD shapes layered on frozen Phase31 rules."""
from loader_consumers_model import recognize_following as previous_recognize, recipe_specs as previous_specs
from loader_bitlogic_model import recognize_bitlogic,bitlogic_specs
from loader_word_model import recognize_word_boundary,word_specs
from loader_bits_access_model import recognize_access,access_specs


def recognize_following(graph,mode):
    parent=previous_recognize(graph,mode)
    # Preserve Phase31's global basic-block boundary rejection for NEW rules
    # too; it must not merely reject the old-recipe branch of this dispatcher.
    if not parent['supported'] and parent.get('reason')=='internal_block_control_transfer':return parent
    attempts={'previous':parent,'bitlogic':recognize_bitlogic(graph,mode),'word':recognize_word_boundary(graph,mode),'access':recognize_access(graph,mode)}
    accepted=[p for p in attempts.values() if p['supported']]
    return accepted[0] if len(accepted)==1 else {'supported':False,
        'reason':'ambiguous_loader_bits_rule' if accepted else 'no_reviewed_loader_bits_rule','attempts':attempts}


def recipe_specs():
    specs=previous_specs();specs.update(bitlogic_specs());specs.update(word_specs());specs.update(access_specs())
    return specs
