"""Narrow only a proved inverse-ZF bit of each notification's NOR32 result."""
from copy import deepcopy
from stack_logic_model import term,from_term,constant
from flag_flow_model import normalize


def refine_seed(seed,parent):
    if parent['mode']!='rdi_reverse':return seed
    reason=parent['constraints']['reason']
    split=parent['condition'].get('v_split',{})
    if reason not in (0,2,3) or parent['condition']['predicate_bit']!=0 or split.get('operator')!='ne':
        raise ValueError('Notification inverse-ZF outside reviewed inherited V!=1 domain')
    nor=parent['steps'][87]
    symbol=f'pushfq_after_nor32(phase35_{parent["id"]}_step87)'
    definition=parent['symbol_definitions'][symbol];record=definition['record']
    expected_input=constant((~reason)&0xffffffff)
    if (nor['recipe']!='rdi_nor32_flags_v1' or len(nor['value_reads'])!=2 or
        any(r['bytes']!=4 or term(r['value'])!=expected_input for r in nor['value_reads']) or
        nor['effects'][1]['value']['symbol']!=symbol or
        definition['kind']!='logical_flags32' or definition['bits']!=32 or
        record['source']!='pushfq_after_nor32' or record['result_term']!=constant(reason) or
        record['known_arithmetic_bits']['ZF']!=int(reason==0)):
        raise ValueError('Case-specific NOR32 data or flags source changed')
    pattern={'op':'extract','arg':{'op':'not','arg':{'op':'opaque','symbol':symbol}},'lsb':6,'bits':1}
    replacement=constant(int(reason!=0));count=0
    def walk(node):
        nonlocal count
        if node==pattern:count+=1;return deepcopy(replacement)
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
    if count!=5 or sorted(c['offset_from_S'] for c in changes)!=[-448,-408,-80] or any(c['bytes']!=8 for c in changes):
        raise ValueError('Changed retained notification-bit consumer coverage')
    seed=deepcopy(seed);seed['memory']=memory
    seed['refinement_audit'].update(new_predicate_replacements=count,
        inverse_zf_refinement={'flags_symbol':symbol,'source_definition':deepcopy(definition),
            'pattern':pattern,'replacement':replacement,'reason':reason,'changes':changes,
            'limits':'Only the exact inverse-ZF bit is narrowed. Each notification keeps its own full flags, U/V definitions, V split and read-before byte aliases. No new partition or external value is introduced.'})
    return seed
