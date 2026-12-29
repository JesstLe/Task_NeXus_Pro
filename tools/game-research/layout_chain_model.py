"""Reviewed R10 frame push/repair and two new reverse-source switches."""
from copy import deepcopy
import hashlib
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).parent/'python'))
import capstone as cs
from layout_transport_model import review_layout,recognize_layout,decode_transport,decode_constant,decode_frame,decode_add,decode_cursor
from layout_switch_model import layout_dispatch
from layout_terminal_model import terminal_dispatch
from conditional_follow_model import select_follow_path
from source_fork_model import recognize_following as previous_recognize,recipe_specs as previous_specs
from mixed_width_model import dispatch_tail

PROFILES={
 '0x197dd002':{'recipe':'fork_nonzero_reverse_switch_v1','instructions':49,'signature':'8b532a4c26905cfc1fcc236d36ff243f2953c0683ec96ca91451de25061d1d20',
  'blocks':['0x197dd002','0x197d6017','0x1982086e','0x197f6056'],'delta_field_rva':'0x197d6024','anchor_rva':'0x197d6033',
  'mode':'reverse','source_register':'r11','saved_cursor_register':'r8','key_register':'rdi','target_register':'rbx','dispatch_form':'push_rbx_ret'},
 '0x1988e09b':{'recipe':'fork_zero_rdi_switch_v1','instructions':48,'signature':'45d4e919132427da7a5082b7c8682d40793a5aac710d95001176434cfe87015c',
  'blocks':['0x1988e09b','0x198cc0f1','0x198dbbe8','0x197e363b','0x198cca4f'],'delta_field_rva':'0x198dbbf3','anchor_rva':'0x198dbc10',
  'mode':'rdi_reverse','source_register':'rdi','saved_cursor_register':'r8','key_register':'r11','target_register':'r9','dispatch_form':'jmp_r9'}}


def recognize_switch(graph):
    if graph.get('truncated') or len(graph.get('root_rvas',[]))!=1:return {'supported':False,'reason':'switch_bound_or_roots'}
    p=PROFILES.get(graph['root_rvas'][0])
    if p is None:return {'supported':False,'reason':'different_chain_switch_root'}
    rows=[r for b in graph['blocks'] for r in b['instructions']]
    text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
    if len(rows)!=p['instructions'] or [b['rva'] for b in graph['blocks']]!=p['blocks'] or hashlib.sha256(text.encode()).hexdigest()!=p['signature']:
        return {'supported':False,'reason':'chain_switch_profile_mismatch'}
    decoder=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    for r in rows:
        ins=list(decoder.disasm(bytes.fromhex(r['bytes']),int(r['rva'],16)))
        if len(ins)!=1 or (ins[0].mnemonic,ins[0].op_str,ins[0].size)!=(r['mnemonic'],r['operands'],len(bytes.fromhex(r['bytes']))):return {'supported':False,'reason':'chain_switch_text_mismatch'}
    for left,right in zip(graph['blocks'],graph['blocks'][1:]):
        row=left['instructions'][-1];edges=[e for e in graph['edges'] if e['from']==row['rva']]
        if left['stop']!='direct_jump' or (row['mnemonic'],row['operands'])!=('jmp',right['rva']) or len(edges)!=1 or (edges[0]['kind'],edges[0]['to'])!=('direct_jump',right['rva']):return {'supported':False,'reason':'chain_switch_edge_mismatch'}
    if len(graph['edges'])!=len(graph['blocks'])-1:return {'supported':False,'reason':'chain_switch_extra_edge'}
    if graph['blocks'][-1]['stop']!=('return_target_unresolved' if p['dispatch_form'].endswith('_ret') else 'indirect_jump_unresolved'):return {'supported':False,'reason':'chain_switch_terminal_mismatch'}
    return {'supported':True,**p,'source_read_bias':-4,'source_advance_after_read':0,'saved_advance_bytes':8,
        'profile_kind':'whole_fixed_native_instruction_signature','limits':'Proved raw-zero DIR64 and fixed bytes, normal completion/flat64/no wrap. Not arbitrary native evaluation.'}


def switch_dispatch(recipe,preferred,word):
    if recipe=='fork_nonzero_reverse_switch_v1':return layout_dispatch('layout_switch_reverse_v1',preferred,word)
    if recipe=='fork_zero_rdi_switch_v1':return terminal_dispatch(preferred,word)
    raise ValueError('Unknown reviewed chain switch')


R10_FRAME=[('operand_load','movzx','ecx, byte ptr [r10]'),('operand_pointer','add','r10, 1'),('operand_xor','xor','cl, r11b'),
 ('operand_neg','neg','cl'),('operand_sub','sub','cl, 0x3f'),('operand_ror','ror','cl, 1'),('operand_xor2','xor','cl, 0x4c'),('operand_dec','dec','cl'),
 ('key_byte_update','xor','r11b, cl'),('frame_load','mov','rbx, qword ptr [rsp + rcx]'),('stack_allocate','sub','r9, 8'),('stack_store','mov','qword ptr [r9], rbx'),
 ('word_load','mov','r8d, dword ptr [r10]'),('word_pointer','add','r10, 4'),('word_xor','xor','r8d, r11d'),
 ('word_sub','sub','r8d, 0x6b0b1ab6'),('word_xor2','xor','r8d, 0x79d45305'),('word_not1','not','r8d'),('word_rol1','rol','r8d, 1'),
 ('word_swap','bswap','r8d'),('word_not2','not','r8d'),('word_rol2','rol','r8d, 1'),('word_not3','not','r8d'),('word_ror','ror','r8d, 1'),
 ('key_save','push','r11'),('key_word_update','xor','dword ptr [rsp], r8d'),('key_restore','pop','r11'),('word_sign','movsxd','r8, r8d'),('target_add','add','rdi, r8')]
REPAIR_SIGNATURE='39538feca651dd2582ac51faa39ed5b86f479933239c2874b582e0c4d55a9234'


def review_r10_repair(graph,selected):
    blocks={b['rva']:b for b in graph['blocks']};current=selected['branches'][0]['unselected'];seen=set();path=[];rows=[]
    while current not in seen:
        seen.add(current);b=blocks.get(current)
        if not b or not b['instructions']:return {'supported':False,'reason':'r10_repair_missing_block'}
        path.append(current);rows+=b['instructions'];row=b['instructions'][-1]
        if (row['mnemonic'],row['operands'])==('ret',''):
            if b['stop']!='return_target_unresolved':return {'supported':False,'reason':'r10_repair_wrong_terminal'}
            break
        edges=[e for e in graph['edges'] if e['from']==row['rva']]
        if b['stop']!='direct_jump' or row['mnemonic']!='jmp' or len(edges)!=1 or (edges[0]['kind'],edges[0]['to'])!=('direct_jump',row['operands']):return {'supported':False,'reason':'r10_repair_nonlinear'}
        current=row['operands']
    else:return {'supported':False,'reason':'r10_repair_cycle'}
    text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
    if len(rows)!=36 or hashlib.sha256(text.encode()).hexdigest()!=REPAIR_SIGNATURE:return {'supported':False,'reason':'r10_repair_profile_mismatch'}
    return {'supported':True,'kind':'literal_r10_target_frame_repair_v1','instructions':36,'signature':REPAIR_SIGNATURE,'block_rvas':path,'copy_bytes':256,
        'source_frame_register':'rbp','destination_register':'rbx','restored_target_register':'rdi','retained_source_register':'r10','retained_saved_cursor_register':'r9','retained_key_register':'r11',
        'flags_arithmetic_instruction_rva':'0x198c344d','flags_operation':'sub64_aligned_destination_minus_256',
        'limits':'Saves dispatch target, not encoded source. Fixed profile includes the final PUSH RDI/RET at the new frame; projects dictionary bytes only.'}


def recognize_r10_frame(graph):
    selected,reason=select_follow_path(graph,'rdi',1)
    if reason:return {'supported':False,'reason':reason}
    roles=R10_FRAME+[('frame_limit','lea','r8, [rsp + 0x140]'),('stack_compare','cmp','r9, r8'),('guard_ja','ja',selected['branches'][0]['taken']),('dispatch_push','push','rdi'),('dispatch','ret','')]
    stack=['key_save','key_restore','dispatch_push','dispatch']
    guards=[('r9',None,None,['stack_allocate']),('r10',None,None,['operand_pointer','word_pointer']),('rdi',None,None,['target_add']),('rsp',None,None,stack),
       ('r11',None,'key_save',['key_byte_update']),('r11','key_restore',None,['key_restore']),('rcx','operand_load','frame_load',[k for k,_,_ in roles if k.startswith('operand_') and k!='operand_pointer']),
       ('rbx','frame_load','stack_store',['frame_load']),('r8','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer']),('r8','frame_limit','stack_compare',['frame_limit'])]
    p=review_layout(graph,'r10_forward','r10_frame_qword_v1',roles,guards,['operand_load','frame_load','stack_store','word_load','key_word_update'],stack,selected)
    if p['supported']:
        p['dispatch_form']='push_rdi_ret';p['repair_profile']=review_r10_repair(graph,selected)
    return p


def r10_frame_dispatch(key,operand,word,target):
    slot=(-(operand^(key&255))-0x3f)&255;slot=((slot>>1)|(slot<<7))&255;slot=((slot^0x4c)-1)&255
    intermediate=key^slot;n=((word^(intermediate&0xffffffff))-0x6b0b1ab6)&0xffffffff;n^=0x79d45305;n=(~n)&0xffffffff
    n=((n<<1)|(n>>31))&0xffffffff;n=int.from_bytes(n.to_bytes(4,'little'),'big')
    n=(~n)&0xffffffff;n=((n<<1)|(n>>31))&0xffffffff;n=(~n)&0xffffffff;n=((n>>1)|(n<<31))&0xffffffff
    signed=n if n<1<<31 else n-(1<<32)
    return {'frame_offset_bytes':slot,'key_after_operand_hex':hex(intermediate),'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(intermediate^n)}


def recognize_following(graph,mode):
    if mode=='reverse':
        attempts={'previous':recognize_layout(graph,'reverse'),'dword':recognize_reverse_dword(graph)}
        supported=[p for p in attempts.values() if p['supported']]
        return supported[0] if len(supported)==1 else {'supported':False,'reason':'ambiguous_chain_reverse' if supported else 'no_reviewed_chain_reverse_rule','attempts':attempts}
    previous=previous_recognize(graph,mode)
    if mode=='rdi_reverse':
        decoder=recognize_rdi_decoder(graph)
        if previous['supported'] and decoder['supported']:return {'supported':False,'reason':'ambiguous_rdi_decoder'}
        return previous if previous['supported'] else decoder if decoder['supported'] else {'supported':False,'reason':'no_reviewed_chain_rdi_rule','attempts':{'previous':previous,'decoder':decoder}}
    if mode!='r10_forward':return previous
    candidates=[recognize_r10_frame(graph),recognize_r10_add(graph)]
    supported=[p for p in [previous]+candidates if p['supported']]
    if len(supported)>1:return {'supported':False,'reason':'ambiguous_chain_r10_rule'}
    if any(p['supported'] for p in candidates):return next(p for p in candidates if p['supported'])
    if previous['supported']:
        p=deepcopy(previous)
        if p.get('conditional_candidates'):p['repair_profile']=review_r10_repair(graph,{'branches':p['conditional_candidates']})
        return p
    return {'supported':False,'reason':'no_reviewed_chain_r10_rule','attempts':{'previous':previous,'frame':candidates[0],'add':candidates[1]}}


def recipe_specs():
    specs=previous_specs();specs['r10_frame_qword_v1']={'operation':'frame','operand_bytes':1,'decode':r10_frame_dispatch,'allows_literal_repair':True}
    specs['r10_constant_qword_v1']['allows_literal_repair']=True
    specs['r10_add64_flags_v1']={'operation':'add','operand_bytes':0,'decode':r10_add_dispatch}
    specs['rdi_anchor_decoder_v1']={'operation':'decode_only','operand_bytes':0,'decode':rdi_decoder_dispatch}
    specs['layout_constant_dword_reverse_v1']={'operation':'constant','operand_bytes':4,'value_bytes':4,'decode':reverse_dword_dispatch}
    for name,op,size,fn in [('context','transport',1,decode_transport),('constant','constant',8,decode_constant),('frame','frame',1,decode_frame),('add64','add',0,decode_add),('cursor','cursor',0,decode_cursor)]:
        kind=f'layout_{name}_qword_reverse_v1' if name in ('context','constant','frame') else 'layout_add64_reverse_v1' if name=='add64' else 'layout_cursor_push_reverse_v1'
        specs[kind]={'operation':op,'operand_bytes':size,'value_bytes':8,'decode':lambda key,*args,f=fn:f('reverse',key,*args)}
    return specs


R10_ADD=[('left_load','mov','rcx, qword ptr [r9]'),('right_load','mov','r8, qword ptr [r9 + 8]'),('value_add','add','rcx, r8'),
 ('result_store','mov','qword ptr [r9 + 8], rcx'),('flags_save','pushfq',''),('flags_store','pop','qword ptr [r9]'),
 ('word_load','mov','esi, dword ptr [r10]'),('word_pointer','add','r10, 4'),('word_xor','xor','esi, r11d'),('word_not1','not','esi'),
 ('word_neg1','neg','esi'),('word_not2','not','esi'),('word_sub','sub','esi, 0x1676694f'),('word_neg2','neg','esi'),
 ('key_save','push','r11'),('key_word_update','xor','dword ptr [rsp], esi'),('key_restore','pop','r11'),('word_sign','movsxd','rsi, esi'),('target_add','add','rdi, rsi')]


def recognize_r10_add(graph):
    roles,stack,dispatch=dispatch_tail(graph,R10_ADD,'rdi',['flags_save','flags_store','key_save','key_restore'])
    if roles is None:return {'supported':False,'reason':'different_r10_add_dispatch'}
    guards=[('r9',None,None,[]),('r10',None,None,['word_pointer']),('rdi',None,None,['target_add']),('rsp',None,None,stack),
        ('r11',None,'key_save',[]),('r11','key_restore',None,['key_restore']),('rcx','left_load','result_store',['left_load','value_add']),
        ('r8','right_load','value_add',['right_load']),('rsi','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer'])]
    p=review_layout(graph,'r10_forward','r10_add64_flags_v1',roles,guards,['left_load','right_load','result_store','flags_store','word_load','key_word_update'],stack,flags_pairs=[('value_add','flags_save')])
    if p['supported']:p['dispatch_form']=dispatch
    return p


def r10_add_dispatch(key,word,target):
    n=(~(word^(key&0xffffffff)))&0xffffffff;n=(-n)&0xffffffff;n=(~n)&0xffffffff;n=(n-0x1676694f)&0xffffffff;n=(-n)&0xffffffff
    signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


RDI_DECODER=[('anchor_set','lea','r9, [rip - 7]'),('word_pointer','sub','rdi, 4'),('word_load','mov','ecx, dword ptr [rdi]'),('word_xor','xor','ecx, r11d'),
 ('word_swap','bswap','ecx'),('word_sub','sub','ecx, 0x64d001b3'),('word_ror','ror','ecx, 1'),('word_not','not','ecx'),('word_dec','dec','ecx'),
 ('key_save','push','r11'),('key_word_update','xor','dword ptr [rsp], ecx'),('key_restore','pop','r11'),('word_sign','movsxd','rcx, ecx'),('target_add','add','r9, rcx'),('dispatch','jmp','r9')]


def recognize_rdi_decoder(graph):
    stack=['key_save','key_restore'];roles=RDI_DECODER
    guards=[('r8',None,None,[]),('rdi',None,None,['word_pointer']),('r9',None,None,['anchor_set','target_add']),('rsp',None,None,stack),
        ('r11',None,'key_save',[]),('r11','key_restore',None,['key_restore']),('rcx','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer'])]
    p=review_layout(graph,'rdi_reverse','rdi_anchor_decoder_v1',roles,guards,['word_load','key_word_update'],stack)
    if p['supported']:
        row=p['checkpoints']['anchor_set']['instruction']
        if (row['rva'],row['bytes'])!=('0x198dbc10','4c8d0df9ffffff'):return {'supported':False,'reason':'different_rdi_anchor_literal'}
        p['dispatch_form']='jmp_r9';p['fixed_anchor_rva']='0x198dbc10'
    return p


def rdi_decoder_dispatch(key,word,target):
    result=terminal_dispatch(key,word);result.pop('normalized_key_hex');return result


REVERSE_DWORD=[('value_pointer','sub','r11, 4'),('value_load','mov','r9d, dword ptr [r11]'),('value_xor','xor','r9d, edi'),
 ('value_ror','ror','r9d, 2'),('value_neg1','neg','r9d'),('value_add','add','r9d, 0x321e1269'),('value_xor2','xor','r9d, 0x4b114cb'),
 ('value_dec','dec','r9d'),('value_swap','bswap','r9d'),('value_inc1','inc','r9d'),('value_rol','rol','r9d, 3'),('value_neg2','neg','r9d'),
 ('value_inc2','inc','r9d'),('value_xor3','xor','r9d, 0x3ddf1f4f'),('value_not','not','r9d'),
 ('key1_save','push','rdi'),('key1_update','xor','dword ptr [rsp], r9d'),('key1_restore','pop','rdi'),('stack_allocate','sub','r8, 4'),('stack_store','mov','dword ptr [r8], r9d'),
 ('word_pointer','sub','r11, 4'),('word_load','mov','r10d, dword ptr [r11]'),('word_xor','xor','r10d, edi'),('word_inc1','inc','r10d'),
 ('word_swap','bswap','r10d'),('word_add','add','r10d, 0x807cbc'),('word_not','not','r10d'),('word_inc2','inc','r10d'),('word_rol','rol','r10d, 1'),('word_inc3','inc','r10d'),
 ('key_save','push','rdi'),('key_word_update','xor','dword ptr [rsp], r10d'),('key_restore','pop','rdi'),('word_sign','movsxd','r10, r10d'),('target_add','add','rbx, r10')]


def recognize_reverse_dword(graph):
    selected,reason=select_follow_path(graph,'rbx',1)
    if reason:return {'supported':False,'reason':reason}
    roles=REVERSE_DWORD+[('frame_limit','lea','r9, [rsp + 0x140]'),('stack_compare','cmp','r8, r9'),('guard_ja','ja',selected['branches'][0]['taken']),('dispatch_push','push','rbx'),('dispatch','ret','')]
    stack=['key1_save','key1_restore','key_save','key_restore','dispatch_push','dispatch']
    guards=[('r8',None,None,['stack_allocate']),('r11',None,None,['value_pointer','word_pointer']),('rbx',None,None,['target_add']),('rsp',None,None,stack),
        ('rdi',None,'key1_save',[]),('rdi','key1_restore','key_save',['key1_restore']),('rdi','key_restore',None,['key_restore']),
        ('r9','value_load','stack_store',[k for k,_,_ in roles if k.startswith('value_') and k!='value_pointer']),
        ('r10','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer']),('r9','frame_limit','stack_compare',['frame_limit'])]
    p=review_layout(graph,'reverse','layout_constant_dword_reverse_v1',roles,guards,['value_load','key1_update','stack_store','word_load','key_word_update'],stack,selected)
    if p['supported']:p['dispatch_form']='push_rbx_ret'
    return p


def reverse_dword_dispatch(key,operand,word,target):
    v=operand^(key&0xffffffff);v=((v>>2)|(v<<30))&0xffffffff;v=(-v+0x321e1269)&0xffffffff;v^=0x04b114cb;v=(v-1)&0xffffffff
    v=int.from_bytes(v.to_bytes(4,'little'),'big');v=(v+1)&0xffffffff;v=((v<<3)|(v>>29))&0xffffffff;v=(-v+1)&0xffffffff;v^=0x3ddf1f4f;v=(~v)&0xffffffff
    intermediate=key^v;n=((word^(intermediate&0xffffffff))+1)&0xffffffff;n=int.from_bytes(n.to_bytes(4,'little'),'big');n=(n+0x807cbc)&0xffffffff
    n=((~n)+1)&0xffffffff;n=((n<<1)|(n>>31))&0xffffffff;n=(n+1)&0xffffffff;signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_value_u32':v,'key_after_operand_hex':hex(intermediate),'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(intermediate^n)}
