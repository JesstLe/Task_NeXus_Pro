"""Reviewed DWORD literals and alias-constrained conditional DWORD reads."""
from copy import deepcopy
from layout_transport_model import review_layout
from conditional_follow_model import select_follow_path
from mixed_width_model import review_reset_repair,dispatch_tail
from layout_chain_model import recognize_following as previous_recognize,recipe_specs as previous_specs,review_r10_repair

R10_DWORD=[('value_load','mov','ebx, dword ptr [r10]'),('value_pointer','add','r10, 4'),('value_xor','xor','ebx, r11d'),
 ('value_ror1','ror','ebx, 3'),('value_add','add','ebx, 0xe633283'),('value_ror2','ror','ebx, 1'),('value_inc','inc','ebx'),('value_not','not','ebx'),('value_neg','neg','ebx'),
 ('key1_save','push','r11'),('key1_update','xor','dword ptr [rsp], ebx'),('key1_restore','pop','r11'),('stack_allocate','sub','r9, 4'),('stack_store','mov','dword ptr [r9], ebx'),
 ('word_load','mov','eax, dword ptr [r10]'),('word_pointer','add','r10, 4'),('word_xor','xor','eax, r11d'),('word_ror','ror','eax, 1'),('word_add','add','eax, 0x7dd32250'),
 ('word_not','not','eax'),('word_swap1','bswap','eax'),('word_dec','dec','eax'),('word_swap2','bswap','eax'),
 ('key_save','push','r11'),('key_word_update','xor','dword ptr [rsp], eax'),('key_restore','pop','r11'),('word_sign','movsxd','rax, eax'),('target_add','add','rdi, rax')]


def recognize_r10_dword(graph):
    selected,reason=select_follow_path(graph,'rdi',1)
    if reason:return {'supported':False,'reason':reason}
    roles=R10_DWORD+[('frame_limit','lea','r8, [rsp + 0x140]'),('stack_compare','cmp','r9, r8'),('guard_ja','ja',selected['branches'][0]['taken']),('dispatch_push','push','rdi'),('dispatch','ret','')]
    stack=['key1_save','key1_restore','key_save','key_restore','dispatch_push','dispatch']
    guards=[('r9',None,None,['stack_allocate']),('r10',None,None,['value_pointer','word_pointer']),('rdi',None,None,['target_add']),('rsp',None,None,stack),
        ('r11',None,'key1_save',[]),('r11','key1_restore','key_save',['key1_restore']),('r11','key_restore',None,['key_restore']),
        ('rbx','value_load','stack_store',[k for k,_,_ in roles if k.startswith('value_') and k!='value_pointer']),
        ('rax','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer']),('r8','frame_limit','stack_compare',['frame_limit'])]
    p=review_layout(graph,'r10_forward','r10_constant_dword_v1',roles,guards,['value_load','key1_update','stack_store','word_load','key_word_update'],stack,selected)
    if p['supported']:p['dispatch_form']='push_rdi_ret';p['repair_profile']=review_r10_repair(graph,selected)
    return p


RDI_DWORD=[('value_pointer','sub','rdi, 4'),('value_load','mov','ecx, dword ptr [rdi]'),('value_xor','xor','ecx, r11d'),('value_rol','rol','ecx, 1'),
 ('value_inc','inc','ecx'),('value_ror','ror','ecx, 1'),('value_xor2','xor','ecx, 0x744106d1'),('key1_save','push','r11'),('key1_update','xor','dword ptr [rsp], ecx'),('key1_restore','pop','r11'),
 ('stack_allocate','sub','r8, 4'),('stack_store','mov','dword ptr [r8], ecx'),('word_pointer','sub','rdi, 4'),('word_load','mov','edx, dword ptr [rdi]'),('word_xor','xor','edx, r11d'),
 ('word_neg1','neg','edx'),('word_dec1','dec','edx'),('word_neg2','neg','edx'),('word_dec2','dec','edx'),('word_ror','ror','edx, 1'),
 ('key_save','push','r11'),('key_word_update','xor','dword ptr [rsp], edx'),('key_restore','pop','r11'),('word_sign','movsxd','rdx, edx'),('target_add','add','r9, rdx')]


def recognize_rdi_dword(graph):
    selected,reason=select_follow_path(graph,'r9',1)
    if reason:return {'supported':False,'reason':reason}
    roles=RDI_DWORD+[('frame_limit','lea','rbx, [rsp + 0x140]'),('stack_compare','cmp','r8, rbx'),('guard_ja','ja',selected['branches'][0]['taken']),('dispatch','jmp','r9')]
    stack=['key1_save','key1_restore','key_save','key_restore']
    guards=[('r8',None,None,['stack_allocate']),('rdi',None,None,['value_pointer','word_pointer']),('r9',None,None,['target_add']),('rsp',None,None,stack),
        ('r11',None,'key1_save',[]),('r11','key1_restore','key_save',['key1_restore']),('r11','key_restore',None,['key_restore']),
        ('rcx','value_load','stack_store',[k for k,_,_ in roles if k.startswith('value_') and k!='value_pointer']),
        ('rdx','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer']),('rbx','frame_limit','stack_compare',['frame_limit'])]
    p=review_layout(graph,'rdi_reverse','rdi_constant_dword_v1',roles,guards,['value_load','key1_update','stack_store','word_load','key_word_update'],stack,selected)
    if p['supported']:p['dispatch_form']='jmp_r9';p['repair_profile']=review_reset_repair(graph,selected)
    return p


REVERSE_READ32=[('address_load','mov','rsi, qword ptr [r8]'),('indirect_load','mov','eax, dword ptr [rsi]'),('stack_advance','add','r8, 4'),('result_store','mov','dword ptr [r8], eax'),
 ('word_pointer','sub','r11, 4'),('word_load','mov','ebp, dword ptr [r11]'),('word_xor','xor','ebp, edi'),('word_rol','rol','ebp, 1'),('word_sub1','sub','ebp, 0x2c335f7d'),('word_swap','bswap','ebp'),('word_sub2','sub','ebp, 0x586f6d57'),('word_neg','neg','ebp'),
 ('key_save','push','rdi'),('key_word_update','xor','dword ptr [rsp], ebp'),('key_restore','pop','rdi'),('word_sign','movsxd','rbp, ebp'),('target_add','add','rbx, rbp'),('dispatch','jmp','rbx')]


def recognize_reverse_read32(graph):
    roles=REVERSE_READ32;stack=['key_save','key_restore']
    guards=[('r8',None,None,['stack_advance']),('r11',None,None,['word_pointer']),('rbx',None,None,['target_add']),('rsp',None,None,stack),
        ('rdi',None,'key_save',[]),('rdi','key_restore',None,['key_restore']),('rsi','address_load','indirect_load',['address_load']),('rax','indirect_load','result_store',['indirect_load']),
        ('rbp','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer'])]
    p=review_layout(graph,'reverse','layout_indirect_dword_reverse_v1',roles,guards,['address_load','indirect_load','result_store','word_load','key_word_update'],stack)
    if p['supported']:p['dispatch_form']='jmp_rbx';p['indirect_read_bytes']=4;p['saved_advance_bytes']=4
    return p


def r10_dword_dispatch(key,operand,word,target):
    v=operand^(key&0xffffffff);v=((v>>3)|(v<<29))&0xffffffff;v=(v+0x0e633283)&0xffffffff;v=((v>>1)|(v<<31))&0xffffffff
    v=(v+1)&0xffffffff;v=(~v)&0xffffffff;v=(-v)&0xffffffff;intermediate=key^v
    n=word^(intermediate&0xffffffff);n=((n>>1)|(n<<31))&0xffffffff;n=(n+0x7dd32250)&0xffffffff;n=(~n)&0xffffffff
    n=int.from_bytes(n.to_bytes(4,'little'),'big');n=(n-1)&0xffffffff;n=int.from_bytes(n.to_bytes(4,'little'),'big');signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_value_u32':v,'key_after_operand_hex':hex(intermediate),'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(intermediate^n)}


def rdi_dword_dispatch(key,operand,word,target):
    v=operand^(key&0xffffffff);v=((v<<1)|(v>>31))&0xffffffff;v=(v+1)&0xffffffff;v=((v>>1)|(v<<31))&0xffffffff;v^=0x744106d1
    intermediate=key^v;n=word^(intermediate&0xffffffff);n=(-n)&0xffffffff;n=(n-1)&0xffffffff;n=(-n)&0xffffffff;n=(n-1)&0xffffffff;n=((n>>1)|(n<<31))&0xffffffff
    signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_value_u32':v,'key_after_operand_hex':hex(intermediate),'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(intermediate^n)}


def read32_dispatch(key,word,target):
    n=word^(key&0xffffffff);n=((n<<1)|(n>>31))&0xffffffff;n=(n-0x2c335f7d)&0xffffffff;n=int.from_bytes(n.to_bytes(4,'little'),'big');n=(n-0x586f6d57)&0xffffffff;n=(-n)&0xffffffff
    signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


def conditional_dword_snapshot(label,pointer,instruction_rva,memory):
    """A32bit abstract read tied to all known pre-read S-byte aliases.

    The opaque symbol is constrained by the definition, not independent of
    captured known bytes. Other domains remain unknown under normal completion.
    """
    symbol=f'conditional_dword_snapshot({label})'
    value={'symbol':symbol,'source':'conditional_arbitrary_dword_snapshot','term':{'op':'and','args':[{'op':'opaque','symbol':symbol},{'op':'const','hex':'0xffffffff'}]},
        'origin':{'instruction_rva':instruction_rva,'address_value':deepcopy(pointer),'bytes':4,'actual_data_read':False},
        'limits':'Normal-completion read variable, constrained bytewise by known S aliases; no actual pointer/value acquired.'}
    record={'id':label,'value':deepcopy(value),'address_value':deepcopy(pointer),'instruction_rva':instruction_rva,'bytes':4,
        'actual_data_read':False,'known_stack_before_read':deepcopy(memory.dump()),
        'alias_policy':'At each of4 addressed bytes, a known captured S byte fixes that result byte; other bytes remain unknown. No independence claim for aliases.',
        'limits':'Snapshot before the destination store. Unknown external domains retain conservative values; no concrete object type, provenance domain or read success asserted.'}
    return value,{'kind':'conditional_dword_read','record':record}


def recognize_following(graph,mode):
    previous=previous_recognize(graph,mode)
    rules={'r10_forward':[recognize_r10_dword,recognize_r10_write32],'rdi_reverse':[recognize_rdi_dword,recognize_rdi_saved32,lambda g:recognize_nand32(g,'rdi_reverse')],
           'reverse':[recognize_reverse_read32,recognize_reverse_saved32,lambda g:recognize_nand32(g,'reverse')]}.get(mode,[])
    attempts={'previous':previous,**{fn.__name__:fn(graph) for fn in rules}}
    supported=[p for p in attempts.values() if p['supported']]
    return supported[0] if len(supported)==1 else {'supported':False,'reason':'ambiguous_dword_read_rule' if supported else 'no_reviewed_dword_read_rule','attempts':attempts}


def recipe_specs():
    result=previous_specs()
    result['r10_constant_dword_v1']={'operation':'constant','operand_bytes':4,'value_bytes':4,'decode':r10_dword_dispatch,'allows_literal_repair':True}
    result['rdi_constant_dword_v1']={'operation':'constant','operand_bytes':4,'value_bytes':4,'decode':rdi_dword_dispatch,'allows_literal_repair':True}
    result['layout_indirect_dword_reverse_v1']={'operation':'indirect_read32','operand_bytes':0,'value_bytes':4,'decode':read32_dispatch}
    result['r10_saved_dword_write_v1']={'operation':'saved_write32','operand_bytes':0,'value_bytes':4,'decode':write32_dispatch}
    result['reverse_saved_dword_read_v1']={'operation':'saved_read32','operand_bytes':0,'value_bytes':4,'decode':reverse_saved32_dispatch}
    result['rdi_saved_dword_read_v1']={'operation':'saved_read32','operand_bytes':0,'value_bytes':4,'decode':rdi_saved32_dispatch}
    result['reverse_nand32_flags_v1']={'operation':'nand32','operand_bytes':0,'value_bytes':4,'saved_adjust_bytes':-4,'decode':reverse_nand32_dispatch}
    result['rdi_nand32_flags_v1']={'operation':'nand32','operand_bytes':0,'value_bytes':4,'saved_adjust_bytes':-4,'decode':rdi_nand32_dispatch,'allows_literal_repair':True}
    return result


def recognize_nand32(graph,mode):
    reverse=mode=='reverse';target='rbx' if reverse else 'r9';key='rdi' if reverse else 'r11';source='r11' if reverse else 'rdi';left='r9d' if reverse else 'esi';right='edx' if reverse else 'ebp';word='esi' if reverse else 'edx'
    selected,reason=select_follow_path(graph,target,1)
    if reason:return {'supported':False,'reason':reason}
    roles=[('left_load','mov',left+', dword ptr [r8]'),('right_load','mov',right+', dword ptr [r8 + 4]'),('stack_allocate','sub','r8, 4'),
        ('left_not','not',left),('right_not','not',right),('value_logic','or',left+', '+right),('result_store','mov','dword ptr [r8 + 8], '+left),('flags_save','pushfq',''),('flags_store','pop','qword ptr [r8]'),
        ('word_pointer','sub',source+', 4'),('word_load','mov',word+', dword ptr ['+source+']'),('word_xor','xor',word+', '+('edi' if reverse else 'r11d'))]
    if reverse:roles += [('word_neg1','neg','esi'),('word_rol','rol','esi, 1'),('word_neg2','neg','esi'),('word_xor2','xor','esi, 0x68da49cd')]
    else:roles += [('word_xor2','xor','edx, 0x511f39c8'),('word_add1','add','edx, 0x5895328e'),('word_xor3','xor','edx, 0x5a4b16af'),('word_swap','bswap','edx'),('word_add2','add','edx, 0x9c31518')]
    roles += [('key_save','push',key),('key_word_update','xor','dword ptr [rsp], '+word),('key_restore','pop',key),('word_sign','movsxd',('rsi, esi' if reverse else 'rdx, edx')),('target_add','add',target+', '+('rsi' if reverse else 'rdx')),
        ('frame_limit','lea',('r9' if reverse else 'rbx')+', [rsp + 0x140]'),('stack_compare','cmp','r8, '+('r9' if reverse else 'rbx')),('guard_ja','ja',selected['branches'][0]['taken'])]
    stack=['flags_save','flags_store','key_save','key_restore']
    if reverse:roles += [('dispatch_push','push','rbx'),('dispatch','ret','')];stack += ['dispatch_push','dispatch']
    else:roles += [('dispatch','jmp','r9')]
    family_left='r9' if reverse else 'rsi';family_right='rdx' if reverse else 'rbp';family_word='rsi' if reverse else 'rdx';limit='r9' if reverse else 'rbx'
    guards=[('r8',None,None,['stack_allocate']),(source,None,None,['word_pointer']),(target,None,None,['target_add']),('rsp',None,None,stack),
        (key,None,'key_save',[]),(key,'key_restore',None,['key_restore']),(family_left,'left_load','result_store',['left_load','left_not','value_logic']),
        (family_right,'right_load','value_logic',['right_load','right_not']),(family_word,'word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer']),
        (limit,'frame_limit','stack_compare',['frame_limit'])]
    p=review_layout(graph,mode,'reverse_nand32_flags_v1' if reverse else 'rdi_nand32_flags_v1',roles,guards,['left_load','right_load','result_store','flags_store','word_load','key_word_update'],stack,selected,flags_pairs=[('value_logic','flags_save')])
    if p['supported']:
        p['dispatch_form']='push_rbx_ret' if reverse else 'jmp_r9';p['value_result_bits']=32
        if not reverse:p['repair_profile']=review_reset_repair(graph,selected)
    return p


def reverse_nand32_dispatch(key,word,target):
    n=(-(word^(key&0xffffffff)))&0xffffffff;n=((n<<1)|(n>>31))&0xffffffff;n=(-n)&0xffffffff;n^=0x68da49cd
    signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


def rdi_nand32_dispatch(key,word,target):
    n=word^(key&0xffffffff)^0x511f39c8;n=(n+0x5895328e)&0xffffffff;n^=0x5a4b16af;n=int.from_bytes(n.to_bytes(4,'little'),'big');n=(n+0x09c31518)&0xffffffff
    signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


R10_WRITE32=[('address_load','mov','rdx, qword ptr [r9]'),('value_load','mov','ebx, dword ptr [r9 + 8]'),('stack_advance','add','r9, 0xc'),('indirect_store','mov','dword ptr [rdx], ebx'),
 ('word_load','mov','edx, dword ptr [r10]'),('word_pointer','add','r10, 4'),('word_xor','xor','edx, r11d'),('word_not1','not','edx'),('word_dec','dec','edx'),('word_ror','ror','edx, 2'),('word_inc','inc','edx'),('word_not2','not','edx'),
 ('key_save','push','r11'),('key_word_update','xor','dword ptr [rsp], edx'),('key_restore','pop','r11'),('word_sign','movsxd','rdx, edx'),('target_add','add','rdi, rdx')]


def recognize_r10_write32(graph):
    roles,stack,dispatch=dispatch_tail(graph,R10_WRITE32,'rdi',['key_save','key_restore'])
    if roles is None:return {'supported':False,'reason':'different_write32_dispatch'}
    guards=[('r9',None,None,['stack_advance']),('r10',None,None,['word_pointer']),('rdi',None,None,['target_add']),('rsp',None,None,stack),
        ('r11',None,'key_save',[]),('r11','key_restore',None,['key_restore']),('rdx','address_load','indirect_store',['address_load']),('rbx','value_load','indirect_store',['value_load']),
        ('rdx','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer'])]
    p=review_layout(graph,'r10_forward','r10_saved_dword_write_v1',roles,guards,['address_load','value_load','indirect_store','word_load','key_word_update'],stack)
    if p['supported']:p['dispatch_form']=dispatch;p['saved_advance_bytes']=12;p['address_domain_required']='saved_stack_base'
    return p


REVERSE_SAVED32=[('address_load','mov','r10, qword ptr [r8]'),('indirect_load','mov','eax, dword ptr ss:[r10]'),('stack_advance','add','r8, 4'),('result_store','mov','dword ptr [r8], eax'),
 ('word_pointer','sub','r11, 4'),('word_load','mov','ebp, dword ptr [r11]'),('word_xor','xor','ebp, edi'),('word_dec','dec','ebp'),('word_rol','rol','ebp, 3'),('word_xor2','xor','ebp, 0xf652e15'),('word_sub','sub','ebp, 0x467a69'),
 ('key_save','push','rdi'),('key_word_update','xor','dword ptr [rsp], ebp'),('key_restore','pop','rdi'),('word_sign','movsxd','rbp, ebp'),('target_add','add','rbx, rbp'),('dispatch_push','push','rbx'),('dispatch','ret','')]
RDI_SAVED32=[('address_load','mov','rbp, qword ptr [r8]'),('indirect_load','mov','eax, dword ptr [rbp + riz]'),('stack_advance','add','r8, 4'),('result_store','mov','dword ptr [r8], eax'),
 ('word_pointer','sub','rdi, 4'),('word_load','mov','esi, dword ptr [rdi]'),('word_xor','xor','esi, r11d'),('word_sub','sub','esi, 0x16a46aa2'),('word_not','not','esi'),('word_add','add','esi, 0x79c27dd9'),('word_neg1','neg','esi'),('word_ror','ror','esi, 3'),('word_inc','inc','esi'),('word_swap','bswap','esi'),('word_neg2','neg','esi'),
 ('key_save','push','r11'),('key_word_update','xor','dword ptr [rsp], esi'),('key_restore','pop','r11'),('word_sign','movsxd','rsi, esi'),('target_add','add','r9, rsi'),('dispatch','jmp','r9')]


def recognize_reverse_saved32(graph):
    roles=REVERSE_SAVED32;stack=['key_save','key_restore','dispatch_push','dispatch']
    guards=[('r8',None,None,['stack_advance']),('r11',None,None,['word_pointer']),('rbx',None,None,['target_add']),('rsp',None,None,stack),
        ('rdi',None,'key_save',[]),('rdi','key_restore',None,['key_restore']),('r10','address_load','indirect_load',['address_load']),('rax','indirect_load','result_store',['indirect_load']),
        ('rbp','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer'])]
    p=review_layout(graph,'reverse','reverse_saved_dword_read_v1',roles,guards,['address_load','indirect_load','result_store','word_load','key_word_update'],stack)
    if p['supported']:p['dispatch_form']='push_rbx_ret';p['saved_advance_bytes']=4
    return p


def recognize_rdi_saved32(graph):
    roles=RDI_SAVED32;stack=['key_save','key_restore']
    guards=[('r8',None,None,['stack_advance']),('rdi',None,None,['word_pointer']),('r9',None,None,['target_add']),('rsp',None,None,stack),
        ('r11',None,'key_save',[]),('r11','key_restore',None,['key_restore']),('rbp','address_load','indirect_load',['address_load']),('rax','indirect_load','result_store',['indirect_load']),
        ('rsi','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer'])]
    p=review_layout(graph,'rdi_reverse','rdi_saved_dword_read_v1',roles,guards,['address_load','indirect_load','result_store','word_load','key_word_update'],stack)
    if p['supported']:
        row=p['checkpoints']['indirect_load']['instruction']
        if row['bytes']!='8b442500':return {'supported':False,'reason':'different_dword_sib_encoding'}
        p['dispatch_form']='jmp_r9';p['saved_advance_bytes']=4;p['literal_address_encoding']={'bytes':row['bytes'],'REX_X':0,'sib_index':4,'sib_base':5,'disp8':0,'meaning':'RBP+0, no index, 32bit value'}
    return p


def write32_dispatch(key,word,target):
    n=(~(word^(key&0xffffffff)))&0xffffffff;n=(n-1)&0xffffffff;n=((n>>2)|(n<<30))&0xffffffff;n=(n+1)&0xffffffff;n=(~n)&0xffffffff
    signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


def reverse_saved32_dispatch(key,word,target):
    n=((word^(key&0xffffffff))-1)&0xffffffff;n=((n<<3)|(n>>29))&0xffffffff;n^=0x0f652e15;n=(n-0x00467a69)&0xffffffff
    signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


def rdi_saved32_dispatch(key,word,target):
    n=((word^(key&0xffffffff))-0x16a46aa2)&0xffffffff;n=(~n)&0xffffffff;n=(n+0x79c27dd9)&0xffffffff;n=(-n)&0xffffffff
    n=((n>>3)|(n<<29))&0xffffffff;n=(n+1)&0xffffffff;n=int.from_bytes(n.to_bytes(4,'little'),'big');n=(-n)&0xffffffff
    signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}
