"""Partition the proved V==1 bit without inventing a value for the DWORD read."""
from copy import deepcopy
from stack_logic_model import term,from_term,constant
from flag_flow_model import normalize


def slice32(arg):return {'op':'extract','arg':arg,'lsb':0,'bits':32}


def fork_v(parent):
    if parent['mode']!='reverse' or parent['condition']['predicate_bit']!=0:
        raise ValueError('V partition outside reviewed nonzero-U contract')
    shifts=[r for r in parent['steps'] if r['recipe']=='reverse_shr64_bytecount_v1']
    if len(shifts)!=1:raise ValueError('Expected the frozen V bit consumer')
    pattern=term(shifts[0]['effects'][0]['value']);flag_symbol=pattern['arg']['arg']['symbol']
    if pattern!={'op':'extract','arg':{'op':'not','arg':{'op':'opaque','symbol':flag_symbol}},'lsb':6,'bits':1}:
        raise ValueError('Not the reviewed inverse-ZF projection')
    flags=parent['symbol_definitions'][flag_symbol]
    if flags['kind']!='logical_flags32' or flags['bits']!=32 or flags['record']['source']!='pushfq_after_nand32':
        raise ValueError('Unexpected flag definition')
    candidates=[name for name,d in parent['symbol_definitions'].items() if d['kind']=='conditional_dword_read']
    if len(candidates)!=1:raise ValueError('Ambiguous V snapshot')
    symbol=candidates[0];vdef=parent['symbol_definitions'][symbol]
    if vdef['record']['bytes']!=4 or vdef['record']['actual_data_read']:
        raise ValueError('V must remain the frozen conditional DWORD snapshot')
    v=slice32({'op':'opaque','symbol':symbol})
    neg=slice32({'op':'add','args':[slice32({'op':'not','arg':v}),constant(1)]})
    expected=slice32({'op':'not','arg':neg})
    if flags['record']['result_term']!=expected:
        raise ValueError('NAND32 result is not the reviewed V-1 modulo2^32')
    outputs=[]
    for equal in (True,False):
        replacement=constant(int(not equal));count=0
        def walk(node):
            nonlocal count
            if node==pattern:count+=1;return deepcopy(replacement)
            if isinstance(node,list):return [walk(x) for x in node]
            if not isinstance(node,dict):return node
            changed={key:walk(value) for key,value in node.items()}
            return normalize(changed) if 'op' in node and changed!=node else changed
        memory=deepcopy(parent['final_memory']);changes=[]
        for at,cell in memory.items():
            before=cell['value'];original=term(before);refined=walk(original)
            if refined==original:continue
            after=deepcopy(before)
            for key in ('value_u64_hex','base','offset_bytes'):after.pop(key,None)
            after.update(from_term(refined,before['symbol'],before.get('source','conditional_value')))
            cell['value']=after
            changes.append({'offset_from_S':int(at),'bytes':cell['bytes'],'before':deepcopy(before),'after':deepcopy(after)})
        if count==0:raise ValueError('V source-selection expressions missing')
        condition=deepcopy(parent['condition']);condition['v_split']={'symbol':symbol,'operator':'eq' if equal else 'ne',
            'value_u32':1,'required_predicate_bit':int(not equal),'flags_symbol':flag_symbol}
        outputs.append({'id':parent['id']+('-veq1' if equal else '-vne1'),'condition':condition,'memory':memory,
            'refinement_audit':{'new_predicate_replacements':count,'loader_bindings_inherited':True,
                'V_read_before_stack_aliases_preserved':True,'predicate_refinement':{'pattern':deepcopy(pattern),'replacement':replacement,
                    'source_flags_definition':deepcopy(flags),'V_symbol':symbol,'V_condition':deepcopy(condition['v_split']),
                    'changes':changes,'algebra':'~((~V32+1) mod2^32) mod2^32 = V32-1; inverse ZF iff V32!=1.',
                    'limits':'Conditional partition only. Complete flags and V/read-before alias definitions remain untouched. No arbitrary V representative is assigned.'}}})
    return outputs
