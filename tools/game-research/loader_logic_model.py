"""Ordinary fixed effects for Phase39; source events use the frozen registry."""
from loader_stream_model import recognize_following as previous_recognize,recipe_specs as previous_specs
from loader_logic_rsi_model import recognize_rsi_add,rsi_add_specs
from loader_logic_nand_model import recognize_nand32,nand_specs
from loader_logic_store_model import recognize_store,store_specs
from loader_logic_add32_model import recognize_add32,add32_specs


def recognize_following(graph,mode):
    parent=previous_recognize(graph,mode)
    if not parent['supported'] and parent.get('reason')=='internal_block_control_transfer':return parent
    attempts={'previous':parent,'rsi_add':recognize_rsi_add(graph,mode),'nand32':recognize_nand32(graph,mode),
        'saved_write64':recognize_store(graph,mode),'add32':recognize_add32(graph,mode)}
    accepted=[p for p in attempts.values() if p['supported']]
    return accepted[0] if len(accepted)==1 else {'supported':False,
        'reason':'ambiguous_loader_logic_rule' if accepted else 'no_reviewed_loader_logic_rule','attempts':attempts}


def recipe_specs():
    specs=previous_specs()
    for extra in (rsi_add_specs(),nand_specs(),store_specs(),add32_specs()):
        if set(specs)&set(extra):raise ValueError('Duplicate fixed recipe')
        specs.update(extra)
    return specs
