"""A fixed native return boundary, separate from the named-effect step count."""
from copy import deepcopy
import hashlib
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).parent/'python'))
import capstone as cs
from layout_transport_model import reviewed_write_families
from word_trace_memory import WordTraceMemory
from stack_logic_model import term

SIGNATURE='b8586ecb5b0496e27a86c1a4b8e721f027a9dadc5fa81e3a74abd81c3eb0b1be'
POP_ORDER=['rcx','rax','r13','rsi','r15','rflags','rdi','r10','rbx','r11','r14','r12','r9','rdx','r8','rbp']


def review_return(graph,case):
    if graph.get('root_rvas')!=['0x198be7f7'] or graph.get('truncated'):
        return {'supported':False,'reason':'different_native_return_root_or_bound'}
    if case['mode']!='rdi_reverse' or case['constraints']['reason'] not in (2,3) or case['condition']['predicate_bit']!=1:
        return {'supported':False,'reason':'native_return_context_not_reviewed'}
    rows=[r for b in graph['blocks'] for r in b['instructions']]
    text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
    if len(rows)!=38 or hashlib.sha256(text.encode()).hexdigest()!=SIGNATURE:
        return {'supported':False,'reason':'native_return_profile_mismatch'}
    if ([b['rva'] for b in graph['blocks']]!=['0x198be7f7','0x1980622b'] or
        graph['blocks'][0]['stop']!='direct_jump' or graph['blocks'][1]['stop']!='return_target_unresolved' or
        len(graph['edges'])!=1 or (graph['edges'][0]['from'],graph['edges'][0]['to'],graph['edges'][0]['kind'])!=('0x198be857','0x1980622b','direct_jump')):
        return {'supported':False,'reason':'native_return_edge_mismatch'}
    decoder=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64);decoder.detail=True
    decoded=[];writes=[];adjustments=[]
    for row in rows:
        ins=list(decoder.disasm(bytes.fromhex(row['bytes']),int(row['rva'],16)))
        if len(ins)!=1 or (ins[0].size,ins[0].mnemonic,ins[0].op_str)!=(len(bytes.fromhex(row['bytes'])),row['mnemonic'],row['operands']):
            return {'supported':False,'reason':'native_return_text_bytes_mismatch'}
        families,adjustment=reviewed_write_families(ins[0],decoder)
        decoded.append(ins[0]);writes.append(families)
        if adjustment:adjustments.append(adjustment)
    pops=[(i,'rflags' if row['mnemonic']=='popfq' else row['operands']) for i,row in enumerate(rows) if row['mnemonic'] in ('pop','popfq')]
    if [reg for _,reg in pops]!=POP_ORDER or rows[0]['mnemonic']!='mov' or rows[0]['operands']!='rsp, r8':
        return {'supported':False,'reason':'native_return_pop_sequence_mismatch'}
    start=case['frontier']['state']['saved_cursor_offset_from_S']
    if start!=24:return {'supported':False,'reason':'native_return_saved_position_not_reviewed'}
    memory=WordTraceMemory.from_dump('saved_stack_base',case['final_memory']);reads=[]
    for n,(i,reg) in enumerate(pops):
        value=memory.get(start+8*n,8)
        if value is None:return {'supported':False,'reason':'native_return_saved_bytes_unknown','offset_from_S':start+8*n}
        families={'rflags','eflags'} if reg=='rflags' else {reg}
        if any(families & w for w in writes[i+1:]):
            return {'supported':False,'reason':'native_return_restored_value_clobbered','register':reg}
        reads.append({'register':reg,'instruction':deepcopy(rows[i]),'offset_from_S':start+8*n,'bytes':8,'value':deepcopy(value)})
    rax=next(x for x in reads if x['register']=='rax')
    condition=case['condition']['predicate']
    if condition['kind']!='zero_test_u64' or term(rax['value'])!=condition['input_term']:
        return {'supported':False,'reason':'native_return_rax_condition_not_proved'}
    flags=next(x for x in reads if x['register']=='rflags')
    definition=case['symbol_definitions'].get(flags['value']['symbol'])
    if not definition or definition['kind']!='addition_flags':
        return {'supported':False,'reason':'native_return_flags_source_not_reviewed'}
    scratch=next(row for row in rows if row['bytes']=='660fcd')
    return {'supported':True,'kind':'conditional_native_entry_return_v1','instructions':38,'signature':SIGNATURE,
        'source_register':'r8','saved_start_offset_from_S':24,'pop_reads':reads,'implicit_definition_adjustments':adjustments,
        'restored_rax':{'term':deepcopy(term(rax['value'])),'conditional_value_u64_hex':'0x0','basis':'Inherited U==0 condition; no actual external read acquired.'},
        'flags_restore':{'instruction':deepcopy(flags['instruction']),'source_definition':deepcopy(definition),
            'arithmetic_bits_restored':['CF','PF','AF','ZF','SF','OF'],
            'limits':'POPFQ after this point has no further arithmetic-flags writer; privileged/reserved/IF/IOPL/RF/VM handling is not equated to an unrestricted whole-word assignment.'},
        'undefined_scratch':{'instruction':deepcopy(scratch),'full_kill':deepcopy(reads[-1]['instruction']),
            'limits':'BSWAP BP result is undefined; POP RBP fully replaces it before the return. No BP value is invented.'},
        'return_slot_offset_from_S':152,'return_address_value':deepcopy(memory.get(152,8)),
        'entry_rsp_offset_from_S':152,'post_ret_rsp_offset_from_S':160,
        'entry_caller_target_observed':False,
        'limits':'Fixed static normal-completion profile for these two conditional contexts only. Original entry-caller return address remains unknown; this is not a live RET or recovered gameplay method.'}
