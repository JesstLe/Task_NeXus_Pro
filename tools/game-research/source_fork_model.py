"""Fixed source switches, predicate-only refinement and new R10 transport."""
from copy import deepcopy
import hashlib
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).parent/'python'))
import capstone as cs
from layout_transport_model import review_layout
from conditional_follow_model import select_follow_path
from mixed_width_model import recognize_mixed,recipe_specs as previous_specs,dispatch_tail
from stack_logic_model import term,from_term
from flag_flow_model import normalize
from trace_memory import concatenate

PROFILES={
 '0x198a493b':{'recipe':'rdi_to_r10_source_switch_v1','instructions':46,
  'signature':'199d9391295934162ad0b341eee25d1ad861c3e27bf5032af8b83d7464bb27dc',
  'blocks':['0x198a493b','0x198af587','0x198a732a','0x197d424c','0x1982537f','0x198906ad','0x198b2851'],
  'delta_field_rva':'0x198af591','anchor_rva':'0x198af5a0','mode':'r10_forward',
  'source_register':'r10','saved_cursor_register':'r9','key_register':'r11','target_register':'rdi','dispatch_form':'push_rdi_ret'},
 '0x198bcde3':{'recipe':'forward_source_reset_v1','instructions':52,
  'signature':'a39918f1179328f288099cd4e45c960294a06194b54b74336aaca9a421aa2fb5',
  'blocks':['0x198bcde3','0x19809f2c','0x19871716','0x197e0181','0x197af187','0x197ac584','0x1985d54a'],
  'delta_field_rva':'0x19871722','anchor_rva':'0x1987173f','mode':'forward',
  'source_register':'r8','saved_cursor_register':'r11','key_register':'rdi','target_register':'rbp','dispatch_form':'jmp_rbp'}}


def recognize_switch(graph):
    if graph.get('truncated'):return {'supported':False,'reason':'switch_graph_bound'}
    roots=graph.get('root_rvas',[])
    if len(roots)!=1 or roots[0] not in PROFILES:return {'supported':False,'reason':'different_switch_root'}
    p=PROFILES[roots[0]];rows=[r for b in graph['blocks'] for r in b['instructions']]
    text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
    if len(rows)!=p['instructions'] or [b['rva'] for b in graph['blocks']]!=p['blocks'] or hashlib.sha256(text.encode()).hexdigest()!=p['signature']:
        return {'supported':False,'reason':'switch_whole_profile_mismatch'}
    decoder=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    for r in rows:
        ins=list(decoder.disasm(bytes.fromhex(r['bytes']),int(r['rva'],16)))
        if len(ins)!=1 or (ins[0].mnemonic,ins[0].op_str,ins[0].size)!=(r['mnemonic'],r['operands'],len(bytes.fromhex(r['bytes']))):
            return {'supported':False,'reason':'switch_bytes_text_disagree'}
    for left,right in zip(graph['blocks'],graph['blocks'][1:]):
        row=left['instructions'][-1];edges=[e for e in graph['edges'] if e['from']==row['rva']]
        if left['stop']!='direct_jump' or (row['mnemonic'],row['operands'])!=('jmp',right['rva']) or len(edges)!=1 or (edges[0]['kind'],edges[0]['to'])!=('direct_jump',right['rva']):
            return {'supported':False,'reason':'switch_chain_mismatch'}
    if len(graph['edges'])!=len(graph['blocks'])-1:return {'supported':False,'reason':'switch_extra_edge'}
    expected='return_target_unresolved' if p['dispatch_form'].endswith('_ret') else 'indirect_jump_unresolved'
    if graph['blocks'][-1]['stop']!=expected:return {'supported':False,'reason':'switch_dispatch_boundary'}
    return {'supported':True,**p,'profile_kind':'whole_fixed_native_instruction_signature',
        'source_read_bias':0,'source_advance_after_read':4,'saved_advance_bytes':8,
        'limits':'Fixed unchanged bytes and proved raw-zero DIR64. Normal completion, flat64/no wrap, no asynchronous changes. No arbitrary native evaluation.'}


def switch_dispatch(recipe,preferred,word):
    n=word^(preferred&0xffffffff)
    if recipe=='rdi_to_r10_source_switch_v1':
        n=int.from_bytes(n.to_bytes(4,'little'),'big');n=(-n+0x7b12712e)&0xffffffff;n^=0x4ff36434
        n=((n>>3)|(n<<29))&0xffffffff;anchor=0x198af5a0
    elif recipe=='forward_source_reset_v1':
        n=(-((n-0x0f2f0079)&0xffffffff)+1)&0xffffffff;n=((n<<1)|(n>>31))&0xffffffff;anchor=0x1987173f
    else:raise ValueError('Unreviewed source-switch formula')
    signed=n if n<1<<31 else n-(1<<32)
    return {'normalized_key_hex':hex(preferred),'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(anchor+signed),'rolling_key_hex':hex(preferred^n)}


def refine_term(t,predicate,bit):
    """Only a proved one-bit extraction is narrowed; U and full flags remain."""
    if bit not in (0,1) or predicate.get('op')!='extract' or predicate.get('bits')!=1:raise ValueError('Not a proved Boolean extraction')
    if t==predicate:return {'op':'const','hex':hex(bit)}
    out=deepcopy(t)
    if 'arg' in t:out['arg']=refine_term(t['arg'],predicate,bit)
    if 'args' in t:out['args']=[refine_term(a,predicate,bit) for a in t['args']]
    if 'parts' in t:out['parts']=[{**p,'term':refine_term(p['term'],predicate,bit)} for p in t['parts']]
    out=normalize(out)
    if out['op']=='concat_le':out=concatenate([(p['term'],p['bits']) for p in out['parts']])
    return out


def refine_memory(memory,predicate,bit):
    result=deepcopy(memory)
    for cell in result.cells.values():
        value=cell['value'];old=term(value);new=refine_term(old,predicate,bit)
        if old!=new:
            # from_term carries canonical term/value keys, not stale literal keys.
            merged={k:deepcopy(v) for k,v in value.items() if k not in ('term','value_u64_hex')}
            merged.update(from_term(new,value['symbol'],value.get('source','conditional_predicate')))
            cell['value']=merged
    result.audit();return result


R10_CONTEXT=[('source_load','mov','r8, qword ptr [r9]'),('saved_advance','add','r9, 8'),
 ('operand_load','movzx','esi, byte ptr [r10]'),('operand_pointer','add','r10, 1'),('operand_xor','xor','sil, r11b'),
 ('operand_dec','dec','sil'),('operand_ror','ror','sil, 1'),('operand_inc','inc','sil'),('operand_not','not','sil'),
 ('key_byte_update','xor','r11b, sil'),('frame_store','mov','qword ptr [rsp + rsi], r8'),
 ('word_load','mov','eax, dword ptr [r10]'),('word_pointer','add','r10, 4'),('word_xor','xor','eax, r11d'),
 ('word_dec','dec','eax'),('word_swap','bswap','eax'),('word_not','not','eax'),('word_neg','neg','eax'),
 ('key_save','push','r11'),('key_word_update','xor','dword ptr [rsp], eax'),('key_restore','pop','r11'),
 ('word_sign','movsxd','rax, eax'),('target_add','add','rdi, rax'),('dispatch_push','push','rdi'),('dispatch','ret','')]


def recognize_r10_context(graph):
    roles,stack,dispatch=dispatch_tail(graph,R10_CONTEXT[:-2],'rdi',['key_save','key_restore'])
    if roles is None:return {'supported':False,'reason':'different_r10_dispatch'}
    guards=[('r9',None,None,['saved_advance']),('r10',None,None,['operand_pointer','word_pointer']),
       ('rdi',None,None,['target_add']),('rsp',None,None,stack),('r11',None,'key_save',['key_byte_update']),('r11','key_restore',None,['key_restore']),
       ('r8','source_load','frame_store',['source_load']),('rsi','operand_load','frame_store',[k for k,_,_ in roles if k.startswith('operand_') and k!='operand_pointer']),
       ('rax','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer'])]
    proof=review_layout(graph,'r10_forward','r10_context_qword_v1',roles,guards,['source_load','operand_load','frame_store','word_load','key_word_update'],stack)
    if proof['supported']:
        proof['dispatch_form']=dispatch
        proof['normal_completion_note']='Scratch LAHF requires supported64bit LAHF/SAHF CPUID; no flags snapshot is inferred from it.'
    return proof


def recognize_following(graph,mode):
    if mode=='r10_forward':
        attempts={'context':recognize_r10_context(graph),'constant':recognize_r10_constant(graph)}
        supported=[p for p in attempts.values() if p['supported']]
        if len(supported)==1:return supported[0]
        return {'supported':False,'reason':'ambiguous_r10_rule' if supported else 'no_reviewed_r10_rule','attempts':attempts}
    return recognize_mixed(graph,mode)


def r10_dispatch(key,operand,word,target):
    slot=((operand^(key&255))-1)&255;slot=((slot>>1)|(slot<<7))&255;slot=(~((slot+1)&255))&255
    intermediate=key^slot;n=((word^(intermediate&0xffffffff))-1)&0xffffffff
    n=int.from_bytes(n.to_bytes(4,'little'),'big');n=(-((~n)&0xffffffff))&0xffffffff
    signed=n if n<1<<31 else n-(1<<32)
    return {'frame_offset_bytes':slot,'key_after_operand_hex':hex(intermediate),'decoded_offset_u32':n,'signed_offset':signed,
        'next_target_rva':hex(target+signed),'rolling_key_hex':hex(intermediate^n)}


def recipe_specs():
    result=previous_specs();result['r10_context_qword_v1']={'operation':'transport','operand_bytes':1,'decode':r10_dispatch}
    result['r10_constant_qword_v1']={'operation':'constant','operand_bytes':8,'value_bytes':8,'decode':r10_constant_dispatch}
    return result


R10_CONSTANT=[('value_load','mov','rsi, qword ptr [r10]'),('value_pointer','add','r10, 8'),('value_xor','xor','rsi, r11'),
 ('value_not1','not','rsi'),('value_neg1','neg','rsi'),('value_inc','inc','rsi'),('value_not2','not','rsi'),('value_neg2','neg','rsi'),
 ('key_value_update','xor','r11, rsi'),('stack_allocate','sub','r9, 8'),('stack_store','mov','qword ptr [r9], rsi'),
 ('word_load','mov','ebp, dword ptr [r10]'),('word_pointer','add','r10, 4'),('word_xor','xor','ebp, r11d'),
 ('word_swap','bswap','ebp'),('word_xor2','xor','ebp, 0x226d6de1'),('word_rol','rol','ebp, 3'),('word_xor3','xor','ebp, 0x6f5e0aa9'),
 ('key_save','push','r11'),('key_word_update','xor','dword ptr [rsp], ebp'),('key_restore','pop','r11'),('word_sign','movsxd','rbp, ebp'),
 ('target_add','add','rdi, rbp')]


def recognize_r10_constant(graph):
    selected,reason=select_follow_path(graph,'rdi',1)
    if reason:return {'supported':False,'reason':reason}
    roles=R10_CONSTANT+[('frame_limit','lea','r8, [rsp + 0x140]'),('stack_compare','cmp','r9, r8'),
        ('guard_ja','ja',selected['branches'][0]['taken']),('dispatch_push','push','rdi'),('dispatch','ret','')]
    stack=['key_save','key_restore','dispatch_push','dispatch']
    guards=[('r9',None,None,['stack_allocate']),('r10',None,None,['value_pointer','word_pointer']),('rdi',None,None,['target_add']),('rsp',None,None,stack),
       ('r11',None,'key_save',['key_value_update']),('r11','key_restore',None,['key_restore']),
       ('rsi','value_load','stack_store',[k for k,_,_ in roles if k.startswith('value_') and k!='value_pointer']),
       ('rbp','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer']),('r8','frame_limit','stack_compare',['frame_limit'])]
    p=review_layout(graph,'r10_forward','r10_constant_qword_v1',roles,guards,['value_load','stack_store','word_load','key_word_update'],stack,selected)
    if p['supported']:p['dispatch_form']='push_rdi_ret'
    return p


def r10_constant_dispatch(key,operand,word,target):
    value=(operand^key)&((1<<64)-1)
    value=(~value)&((1<<64)-1);value=(-value)&((1<<64)-1);value=(value+1)&((1<<64)-1)
    value=(~value)&((1<<64)-1);value=(-value)&((1<<64)-1)
    intermediate=key^value;n=word^(intermediate&0xffffffff);n=int.from_bytes(n.to_bytes(4,'little'),'big')^0x226d6de1
    n=((n<<3)|(n>>29))&0xffffffff;n^=0x6f5e0aa9;signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_value_hex':hex(value),'key_after_operand_hex':hex(intermediate),'decoded_offset_u32':n,'signed_offset':signed,
        'next_target_rva':hex(target+signed),'rolling_key_hex':hex(intermediate^n)}
