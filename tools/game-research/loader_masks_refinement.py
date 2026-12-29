"""Refine only the proved inverse-ZF bit in three frozen loader contexts."""
from copy import deepcopy
from stack_logic_model import term,from_term,constant
from flag_flow_model import normalize


def refine_seed(seed,parent):
    if parent['mode']!='rdi_reverse':return seed
    reason=parent['constraints']['reason']
    if reason not in (0,2,3) or parent['condition']['predicate_bit']!=1:
        raise ValueError('Inverse notification-ZF refinement outside reviewed domain')
    symbol=f'pushfq_after_nor32(phase30_{parent["id"]}_step0)'
    definition=parent['symbol_definitions'][symbol]
    record=definition['record']
    if (definition['kind']!='logical_flags32' or definition['bits']!=32 or
        record['source']!='pushfq_after_nor32' or record['result_term']!=constant(reason) or
        record['known_arithmetic_bits']['ZF']!=int(reason==0)):
        raise ValueError('Inverse-ZF source definition changed')
    pattern={'op':'extract','arg':{'op':'not','arg':{'op':'opaque','symbol':symbol}},'lsb':6,'bits':1}
    replacement=constant(int(reason!=0));count=0
    def walk(node):
        nonlocal count
        if node==pattern:
            count+=1;return deepcopy(replacement)
        if isinstance(node,list):return [walk(x) for x in node]
        if not isinstance(node,dict):return node
        rewritten={key:walk(value) for key,value in node.items()}
        return normalize(rewritten) if 'op' in node and rewritten!=node else rewritten
    memory=deepcopy(seed['memory']);changes=[]
    for at,cell in memory.items():
        before=cell['value'];original=term(before);refined=walk(original)
        if refined==original:continue
        after=deepcopy(before)
        for key in ('value_u64_hex','base','offset_bytes'):after.pop(key,None)
        after.update(from_term(refined,before['symbol'],before.get('source','conditional_value')))
        cell['value']=after
        changes.append({'offset_from_S':int(at),'bytes':cell['bytes'],'before':deepcopy(before),'after':deepcopy(after)})
    if not changes or count==0:raise ValueError('Expected retained inverse-ZF consumers missing')
    seed=deepcopy(seed);seed['memory']=memory
    seed['refinement_audit'].update(new_predicate_replacements=count,
        inverse_zf_refinement={'flags_symbol':symbol,'source_definition':deepcopy(definition),
            'pattern':pattern,'replacement':replacement,'reason':reason,'changes':changes,
            'limits':'Only this one extracted inverse-ZF bit is replaced by the proved notification result; the complete flags words, U/V snapshots and all symbol definitions remain unchanged.'})
    return seed
