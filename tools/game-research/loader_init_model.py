"""Phase40 fixed original profiles; older rules and source registry stay frozen."""
from loader_logic_model import recognize_following as previous_recognize,recipe_specs as previous_specs
from loader_init_rsi_model import recognize_rsi_add,rsi_add_specs
from loader_init_read_model import recognize_read,read_specs
from loader_init_cursor_model import recognize_rsi_cursor,cursor_specs
from loader_init_nand_model import recognize_nand32,nand_specs


def recognize_following(graph,mode):
    parent=previous_recognize(graph,mode)
    if not parent['supported'] and parent.get('reason')=='internal_block_control_transfer':return parent
    attempts={'previous':parent,'rsi_add':recognize_rsi_add(graph,mode),'read32':recognize_read(graph,mode),
        'cursor':recognize_rsi_cursor(graph,mode),'nand32':recognize_nand32(graph,mode)}
    accepted=[p for p in attempts.values() if p['supported']]
    return accepted[0] if len(accepted)==1 else {'supported':False,
        'reason':'ambiguous_loader_init_rule' if accepted else 'no_reviewed_loader_init_rule','attempts':attempts}


def recipe_specs():
    specs=previous_specs()
    for extra in (rsi_add_specs(),read_specs(),cursor_specs(),nand_specs()):
        if set(specs)&set(extra):raise ValueError('Duplicate fixed recipe')
        specs.update(extra)
    return specs
