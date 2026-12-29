"""Fixed RDI-source transport and conditional external-read projections."""
from layout_transport_model import review_layout, recognize_layout
from copy import deepcopy

RDI_TRANSPORT=[
    ('source_load','mov','rcx, qword ptr [r8]'),('saved_advance','add','r8, 8'),
    ('operand_pointer','sub','rdi, 1'),('operand_load','movzx','edx, byte ptr [rdi]'),
    ('operand_xor','xor','dl, r11b'),('operand_neg1','neg','dl'),('operand_dec1','dec','dl'),
    ('operand_not','not','dl'),('operand_dec2','dec','dl'),('operand_neg2','neg','dl'),
    ('key_byte_update','xor','r11b, dl'),('frame_store','mov','qword ptr [rsp + rdx], rcx'),
    ('word_pointer','sub','rdi, 4'),('word_load','mov','ebx, dword ptr [rdi]'),
    ('word_xor','xor','ebx, r11d'),('word_sub','sub','ebx, 0x8a02a78'),('word_not1','not','ebx'),
    ('word_xor2','xor','ebx, 0x580a0edf'),('word_rol','rol','ebx, 3'),
    ('word_add','add','ebx, 0x328c401d'),('word_not2','not','ebx'),
    ('key_save','push','r11'),('key_word_update','xor','dword ptr [rsp], ebx'),('key_restore','pop','r11'),
    ('word_sign','movsxd','rbx, ebx'),('target_add','add','r9, rbx')]


def recognize_rdi(graph):
    rows=[r for b in graph['blocks'] for r in b['instructions']]
    endings=[(r['mnemonic'],r['operands']) for r in rows[-2:]]
    stack=['key_save','key_restore']
    if endings and endings[-1]==('jmp','r9'):
        tail=[('dispatch','jmp','r9')];dispatch='jmp_r9'
    elif endings==[('push','r9'),('ret','')]:
        tail=[('dispatch_push','push','r9'),('dispatch','ret','')]
        stack+=['dispatch_push','dispatch'];dispatch='push_r9_ret'
    else:return {'supported':False,'reason':'different_rdi_dispatch'}
    roles=RDI_TRANSPORT+tail
    guards=[('r8',None,None,['saved_advance']),('rdi',None,None,['operand_pointer','word_pointer']),
            ('r9',None,None,['target_add']),('rsp',None,None,stack),
            ('r11',None,'key_save',['key_byte_update']),('r11','key_restore',None,['key_restore']),
            ('rcx','source_load','frame_store',['source_load']),
            ('rdx','operand_load','frame_store',[k for k,_,_ in roles if k.startswith('operand_') and k!='operand_pointer']),
            ('rbx','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer'])]
    proof=review_layout(graph,'rdi_reverse','rdi_context_qword_v1',roles,guards,
                        ['source_load','operand_load','frame_store','word_load','key_word_update'],stack)
    if proof['supported']:proof['dispatch_form']=dispatch
    return proof


def select_follow_path(graph,target,required_branches):
    """Review only a named JA-taken candidate; prove its condition separately."""
    if graph.get('truncated') or len(graph['root_rvas'])!=1:return None,'bounded_or_multiple_roots'
    blocks={b['rva']:b for b in graph['blocks']}
    current=graph['root_rvas'][0];path=[];branches=[];seen=set()
    while current not in seen:
        seen.add(current)
        block=blocks.get(current)
        if not block or not block['instructions']:return None,'missing_candidate_block'
        path.append(block);last=block['instructions'][-1]
        if (last['mnemonic'],last['operands']) in (('jmp',target),('ret','')):
            stop='indirect_jump_unresolved' if last['mnemonic']=='jmp' else 'return_target_unresolved'
            if block['stop']!=stop or len(branches)!=required_branches:return None,'different_dispatch_boundary'
            return {'blocks':path,'branches':branches},None
        if last['mnemonic'] not in ('jmp','ja') or not last['operands'].startswith('0x'):return None,'unreviewed_control_effect'
        edges=[e for e in graph['edges'] if e['from']==last['rva']]
        if last['mnemonic']=='jmp':
            if len(edges)!=1 or edges[0]['to']!=last['operands'] or edges[0]['kind']!='direct_jump':return None,'direct_edge_mismatch'
        else:
            taken=[e for e in edges if e['to']==last['operands']]
            fall=[e for e in edges if e['kind']=='conditional_fallthrough']
            if len(edges)!=2 or len(taken)!=1 or len(fall)!=1:return None,'conditional_edge_mismatch'
            if int(fall[0]['to'],16)!=int(last['rva'],16)+len(bytes.fromhex(last['bytes'])):return None,'fallthrough_address_mismatch'
            branches.append({'rva':last['rva'],'taken':last['operands'],'unselected':fall[0]['to']})
        current=last['operands']
    return None,'candidate_cycle'


RDI_CONSTANT=[
    ('value_pointer','sub','rdi, 8'),('value_load','mov','rcx, qword ptr [rdi]'),
    ('value_xor','xor','rcx, r11'),('value_rol1','rol','rcx, 3'),('value_dec1','dec','rcx'),
    ('value_rol2','rol','rcx, 6'),('value_neg','neg','rcx'),('value_dec2','dec','rcx'),('value_swap','bswap','rcx'),
    ('key_value_update','xor','r11, rcx'),('stack_allocate','sub','r8, 8'),('stack_store','mov','qword ptr [r8], rcx'),
    ('word_pointer','sub','rdi, 4'),('word_load','mov','ecx, dword ptr [rdi]'),('word_xor','xor','ecx, r11d'),
    ('word_dec','dec','ecx'),('word_ror','ror','ecx, 3'),('word_neg','neg','ecx'),('word_add','add','ecx, 0x60aa193a'),
    ('key_save','push','r11'),('key_word_update','xor','dword ptr [rsp], ecx'),('key_restore','pop','r11'),
    ('word_sign','movsxd','rcx, ecx'),('target_add','add','r9, rcx')]


def recognize_rdi_constant(graph):
    selected,reason=select_follow_path(graph,'r9',1)
    if reason:return {'supported':False,'reason':reason}
    roles=RDI_CONSTANT+[('frame_limit','lea','rbx, [rsp + 0x140]'),('stack_compare','cmp','r8, rbx'),
                       ('guard_ja','ja',selected['branches'][0]['taken']),('dispatch','jmp','r9')]
    stack=['key_save','key_restore']
    guards=[('r8',None,None,['stack_allocate']),('rdi',None,None,['value_pointer','word_pointer']),
            ('r9',None,None,['target_add']),('rsp',None,None,stack),
            ('r11',None,'key_save',['key_value_update']),('r11','key_restore',None,['key_restore']),
            ('rcx','value_load','stack_store',[k for k,_,_ in roles if k.startswith('value_') and k!='value_pointer']),
            ('rcx','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer']),
            ('rbx','frame_limit','stack_compare',['frame_limit'])]
    proof=review_layout(graph,'rdi_reverse','rdi_constant_qword_v1',roles,guards,['value_load','stack_store','word_load','key_word_update'],stack,selected)
    if proof['supported']:proof['dispatch_form']='jmp_r9'
    return proof


FORWARD_NOR=[
    ('left_load','mov','rax, qword ptr [r11]'),('right_load','mov','rdx, qword ptr [r11 + 8]'),
    ('left_not','not','rax'),('right_not','not','rdx'),('value_logic','and','rax, rdx'),
    ('result_store','mov','qword ptr [r11 + 8], rax'),('flags_save','pushfq',''),('flags_store','pop','qword ptr [r11]'),
    ('word_load','mov','esi, dword ptr [r8]'),('word_pointer','add','r8, 4'),('word_xor','xor','esi, edi'),
    ('word_ror','ror','esi, 2'),('word_inc','inc','esi'),('word_rol','rol','esi, 3'),('word_not','not','esi'),
    ('word_add','add','esi, 0x535d5126'),('word_swap','bswap','esi'),
    ('key_save','push','rdi'),('key_word_update','xor','dword ptr [rsp], esi'),('key_restore','pop','rdi'),
    ('word_sign','movsxd','rsi, esi'),('target_add','add','rbp, rsi'),('dispatch_push','push','rbp'),('dispatch','ret','')]


def recognize_forward_nor(graph):
    rows=[r for b in graph['blocks'] for r in b['instructions']]
    endings=[(r['mnemonic'],r['operands']) for r in rows[-2:]]
    stack=['flags_save','flags_store','key_save','key_restore']
    if endings and endings[-1]==('jmp','rbp'):
        roles=FORWARD_NOR[:-2]+[('dispatch','jmp','rbp')];dispatch='jmp_rbp'
    elif endings==[('push','rbp'),('ret','')]:
        roles=FORWARD_NOR;stack+=['dispatch_push','dispatch'];dispatch='push_rbp_ret'
    else:return {'supported':False,'reason':'different_nor_dispatch'}
    guards=[('r11',None,None,[]),('r8',None,None,['word_pointer']),('rbp',None,None,['target_add']),('rsp',None,None,stack),
            ('rdi',None,'key_save',[]),('rdi','key_restore',None,['key_restore']),
            ('rax','left_load','result_store',['left_load','left_not','value_logic']),('rdx','right_load','value_logic',['right_load','right_not']),
            ('rsi','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer'])]
    proof=review_layout(graph,'forward','forward_nor64_flags_v1',roles,guards,
                        ['left_load','right_load','result_store','flags_store','word_load','key_word_update'],stack,
                        flags_pairs=[('value_logic','flags_save')])
    if proof['supported']:proof['dispatch_form']=dispatch
    return proof


RDI_FRAME=[
    ('operand_pointer','sub','rdi, 1'),('operand_load','movzx','r10d, byte ptr [rdi]'),('operand_xor','xor','r10b, r11b'),
    ('operand_neg1','neg','r10b'),('operand_dec1','dec','r10b'),('operand_not1','not','r10b'),
    ('operand_neg2','neg','r10b'),('operand_dec2','dec','r10b'),('operand_not2','not','r10b'),
    ('key_byte_update','xor','r11b, r10b'),('frame_load','mov','rbp, qword ptr [rsp + r10]'),
    ('stack_allocate','sub','r8, 8'),('stack_store','mov','qword ptr [r8], rbp'),
    ('word_pointer','sub','rdi, 4'),('word_load','mov','edx, dword ptr [rdi]'),('word_xor','xor','edx, r11d'),
    ('word_ror','ror','edx, 3'),('word_add','add','edx, 0x47b326d9'),('word_not1','not','edx'),('word_swap','bswap','edx'),
    ('word_not2','not','edx'),('word_sub','sub','edx, 0x56a44aac'),('word_xor2','xor','edx, 0x9ca1648'),
    ('key_save','push','r11'),('key_word_update','xor','dword ptr [rsp], edx'),('key_restore','pop','r11'),
    ('word_sign','movsxd','rdx, edx'),('target_add','add','r9, rdx')]


def recognize_rdi_frame(graph):
    selected,reason=select_follow_path(graph,'r9',1)
    if reason:return {'supported':False,'reason':reason}
    roles=RDI_FRAME+[('frame_limit','lea','rbx, [rsp + 0x140]'),('stack_compare','cmp','r8, rbx'),
                    ('guard_ja','ja',selected['branches'][0]['taken']),('dispatch','jmp','r9')]
    stack=['key_save','key_restore']
    guards=[('r8',None,None,['stack_allocate']),('rdi',None,None,['operand_pointer','word_pointer']),
            ('r9',None,None,['target_add']),('rsp',None,None,stack),('r11',None,'key_save',['key_byte_update']),
            ('r11','key_restore',None,['key_restore']),('rbp','frame_load','stack_store',['frame_load']),
            ('r10','operand_load','frame_load',[k for k,_,_ in roles if k.startswith('operand_') and k!='operand_pointer']),
            ('rdx','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer']),
            ('rbx','frame_limit','stack_compare',['frame_limit'])]
    proof=review_layout(graph,'rdi_reverse','rdi_frame_qword_v1',roles,guards,['operand_load','frame_load','stack_store','word_load','key_word_update'],stack,selected)
    if proof['supported']:proof['dispatch_form']='jmp_r9'
    return proof


FORWARD_CURSOR=[
    ('cursor_copy','mov','rbx, r11'),('stack_allocate','sub','r11, 8'),('stack_store','mov','qword ptr [r11], rbx'),
    ('word_load','mov','r9d, dword ptr [r8]'),('word_pointer','add','r8, 4'),('word_xor','xor','r9d, edi'),
    ('word_rol','rol','r9d, 2'),('word_swap','bswap','r9d'),('word_dec','dec','r9d'),('word_not','not','r9d'),
    ('word_add','add','r9d, 0x72cd1757'),('key_save','push','rdi'),('key_word_update','xor','dword ptr [rsp], r9d'),
    ('key_restore','pop','rdi'),('word_sign','movsxd','r9, r9d'),('target_add','add','rbp, r9')]


def recognize_forward_cursor(graph):
    selected,reason=select_follow_path(graph,'rbp',1)
    if reason:return {'supported':False,'reason':reason}
    roles=FORWARD_CURSOR+[('frame_limit','lea','r9, [rsp + 0x140]'),('stack_compare','cmp','r11, r9'),
        ('guard_ja','ja',selected['branches'][0]['taken']),('dispatch_push','push','rbp'),('dispatch','ret','')]
    stack=['key_save','key_restore','dispatch_push','dispatch']
    guards=[('r11',None,None,['stack_allocate']),('r8',None,None,['word_pointer']),('rbp',None,None,['target_add']),
            ('rsp',None,None,stack),('rdi',None,'key_save',[]),('rdi','key_restore',None,['key_restore']),
            ('rbx','cursor_copy','stack_store',['cursor_copy']),
            ('r9','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer']),
            ('r9','frame_limit','stack_compare',['frame_limit'])]
    proof=review_layout(graph,'forward','forward_cursor_push_v1',roles,guards,['stack_store','word_load','key_word_update'],stack,selected)
    if proof['supported']:proof['dispatch_form']='push_rbp_ret'
    return proof


RDI_ADD=[
    ('left_load','mov','rax, qword ptr [r8]'),('right_load','mov','r10, qword ptr [r8 + 8]'),
    ('value_add','add','rax, r10'),('result_store','mov','qword ptr [r8 + 8], rax'),
    ('flags_save','pushfq',''),('flags_store','pop','qword ptr [r8]'),
    ('word_pointer','sub','rdi, 4'),('word_load','mov','r10d, dword ptr [rdi]'),('word_xor','xor','r10d, r11d'),
    ('word_ror1','ror','r10d, 2'),('word_neg','neg','r10d'),('word_ror2','ror','r10d, 1'),
    ('word_add1','add','r10d, 0x537449f5'),('word_swap','bswap','r10d'),('word_add2','add','r10d, 0xd4f0c55'),
    ('key_save','push','r11'),('key_word_update','xor','dword ptr [rsp], r10d'),('key_restore','pop','r11'),
    ('word_sign','movsxd','r10, r10d'),('target_add','add','r9, r10'),('dispatch','jmp','r9')]


def recognize_rdi_add(graph):
    rows=[r for b in graph['blocks'] for r in b['instructions']]
    endings=[(r['mnemonic'],r['operands']) for r in rows[-2:]]
    stack=['flags_save','flags_store','key_save','key_restore']
    if endings and endings[-1]==('jmp','r9'):
        roles=RDI_ADD;dispatch='jmp_r9'
    elif endings==[('push','r9'),('ret','')]:
        roles=RDI_ADD[:-1]+[('dispatch_push','push','r9'),('dispatch','ret','')]
        stack+=['dispatch_push','dispatch'];dispatch='push_r9_ret'
    else:return {'supported':False,'reason':'different_rdi_add_dispatch'}
    guards=[('r8',None,None,[]),('rdi',None,None,['word_pointer']),('r9',None,None,['target_add']),('rsp',None,None,stack),
            ('r11',None,'key_save',[]),('r11','key_restore',None,['key_restore']),
            ('rax','left_load','result_store',['left_load','value_add']),('r10','right_load','value_add',['right_load']),
            ('r10','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer'])]
    proof=review_layout(graph,'rdi_reverse','rdi_add64_flags_v1',roles,guards,
                        ['left_load','right_load','result_store','flags_store','word_load','key_word_update'],stack,
                        flags_pairs=[('value_add','flags_save')])
    if proof['supported']:proof['dispatch_form']=dispatch
    return proof


FORWARD_STACK_READ=[
    ('address_load','mov','r10, qword ptr [r11]'),('indirect_load','mov','r9, qword ptr ss:[r10]'),
    ('indirect_store','mov','qword ptr [r11], r9'),('word_load','mov','r10d, dword ptr [r8]'),
    ('word_pointer','add','r8, 4'),('word_xor','xor','r10d, edi'),('word_ror','ror','r10d, 3'),
    ('word_xor2','xor','r10d, 0x109b1d3a'),('word_swap','bswap','r10d'),('word_add','add','r10d, 0x35a12ca3'),
    ('word_rol','rol','r10d, 1'),('key_save','push','rdi'),('key_word_update','xor','dword ptr [rsp], r10d'),
    ('key_restore','pop','rdi'),('word_sign','movsxd','r10, r10d'),('target_add','add','rbp, r10'),('dispatch','jmp','rbp')]


def recognize_forward_stack_read(graph):
    roles=FORWARD_STACK_READ;stack=['key_save','key_restore']
    guards=[('r11',None,None,[]),('r8',None,None,['word_pointer']),('rbp',None,None,['target_add']),('rsp',None,None,stack),
            ('rdi',None,'key_save',[]),('rdi','key_restore',None,['key_restore']),
            ('r10','address_load','indirect_load',['address_load']),('r9','indirect_load','indirect_store',['indirect_load']),
            ('r10','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer'])]
    proof=review_layout(graph,'forward','forward_saved_qword_load_v1',roles,guards,
                        ['address_load','indirect_load','indirect_store','word_load','key_word_update'],stack)
    if proof['supported']:proof['dispatch_form']='jmp_rbp'
    return proof


RDI_CURSOR=[
    ('cursor_copy','mov','rcx, r8'),('stack_allocate','sub','r8, 8'),('stack_store','mov','qword ptr [r8], rcx'),
    ('word_pointer','sub','rdi, 4'),('word_load','mov','edx, dword ptr [rdi]'),('word_xor','xor','edx, r11d'),
    ('word_not1','not','edx'),('word_xor2','xor','edx, 0x5d9647ca'),('word_add','add','edx, 0x431f21b8'),
    ('word_not2','not','edx'),('word_neg','neg','edx'),('word_inc','inc','edx'),('word_rol','rol','edx, 3'),
    ('key_save','push','r11'),('key_word_update','xor','dword ptr [rsp], edx'),('key_restore','pop','r11'),
    ('word_sign','movsxd','rdx, edx'),('target_add','add','r9, rdx')]


def recognize_rdi_cursor(graph):
    selected,reason=select_follow_path(graph,'r9',1)
    if reason:return {'supported':False,'reason':reason}
    roles=RDI_CURSOR+[('frame_limit','lea','rbx, [rsp + 0x140]'),('stack_compare','cmp','r8, rbx'),
                      ('guard_ja','ja',selected['branches'][0]['taken']),('dispatch','jmp','r9')]
    stack=['key_save','key_restore']
    guards=[('r8',None,None,['stack_allocate']),('rdi',None,None,['word_pointer']),('r9',None,None,['target_add']),
            ('rsp',None,None,stack),('r11',None,'key_save',[]),('r11','key_restore',None,['key_restore']),
            ('rcx','cursor_copy','stack_store',['cursor_copy']),
            ('rdx','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer']),
            ('rbx','frame_limit','stack_compare',['frame_limit'])]
    proof=review_layout(graph,'rdi_reverse','rdi_cursor_push_v1',roles,guards,['stack_store','word_load','key_word_update'],stack,selected)
    if proof['supported']:proof['dispatch_form']='jmp_r9'
    return proof


def recognize_follow(graph,mode):
    attempts=({'transport':recognize_rdi(graph),'constant':recognize_rdi_constant(graph),'frame':recognize_rdi_frame(graph),'add':recognize_rdi_add(graph),'cursor':recognize_rdi_cursor(graph)} if mode=='rdi_reverse' else
              {'previous_layout_rules':recognize_layout(graph,'forward'),'nor64':recognize_forward_nor(graph),'cursor':recognize_forward_cursor(graph),'saved_read':recognize_forward_stack_read(graph)} if mode=='forward' else {})
    supported=[p for p in attempts.values() if p['supported']]
    if len(supported)>1:return {'supported':False,'reason':'ambiguous_follow_rules','attempts':attempts}
    return supported[0] if supported else {'supported':False,'reason':'no_reviewed_follow_rule','attempts':attempts}


def rdi_dispatch(key,operand,word,target):
    v=operand^(key&255)
    v=(-v)&255;v=(v-1)&255;v=(~v)&255;v=(v-1)&255;v=(-v)&255
    intermediate=key^v
    n=(word^(intermediate&0xffffffff))-0x08a02a78
    n=((~n)&0xffffffff)^0x580a0edf
    n=((n<<3)|(n>>29))&0xffffffff
    n=(~((n+0x328c401d)&0xffffffff))&0xffffffff
    signed=n if n<1<<31 else n-(1<<32)
    return {'frame_offset_bytes':v,'key_after_operand_hex':hex(intermediate),'decoded_offset_u32':n,
            'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(intermediate^n)}


def indirect_forward_dispatch(key,word,target):
    n=((word^(key&0xffffffff))-0x0c8931d4)&0xffffffff
    n=((n<<3)|(n>>29))&0xffffffff
    n=(-n)&0xffffffff
    n=((n>>3)|(n<<29))&0xffffffff
    n=(n-1)&0xffffffff
    signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


def external_snapshot(label,address,site):
    """A fresh, unconstrained read result under normal completion, never a read."""
    name=f'external_qword_snapshot({label})'
    return {'symbol':name,'source':'conditional_external_read_snapshot','term':{'op':'opaque','symbol':name},
            'origin':{'address_value':deepcopy(address),'instruction_rva':site,'bytes':8},
            'limits':'Unknown result of this single conditional read occurrence. No actual memory sampled; equal-address future reads are not assumed equal.'}


def rdi_constant_dispatch(key,operand,word,target):
    mask=(1<<64)-1
    v=operand^key
    v=((v<<3)|(v>>61))&mask;v=(v-1)&mask
    v=((v<<6)|(v>>58))&mask;v=(-v-1)&mask
    v=int.from_bytes(v.to_bytes(8,'little'),'big')
    intermediate=key^v
    n=((word^(intermediate&0xffffffff))-1)&0xffffffff
    n=((n>>3)|(n<<29))&0xffffffff
    n=(-n+0x60aa193a)&0xffffffff
    signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_value_hex':hex(v),'key_after_operand_hex':hex(intermediate),'decoded_offset_u32':n,
            'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(intermediate^n)}


def forward_nor_dispatch(key,word,target):
    n=word^(key&0xffffffff)
    n=((n>>2)|(n<<30))&0xffffffff;n=(n+1)&0xffffffff
    n=((n<<3)|(n>>29))&0xffffffff;n=((~n)+0x535d5126)&0xffffffff
    n=int.from_bytes(n.to_bytes(4,'little'),'big')
    signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


def rdi_frame_dispatch(key,operand,word,target):
    v=operand^(key&255)
    v=(-v)&255;v=(v-1)&255;v=(~v)&255;v=(-v)&255;v=(v-1)&255;v=(~v)&255
    intermediate=key^v
    n=word^(intermediate&0xffffffff)
    n=((n>>3)|(n<<29))&0xffffffff;n=(n+0x47b326d9)&0xffffffff
    n=(~n)&0xffffffff;n=int.from_bytes(n.to_bytes(4,'little'),'big');n=(~n)&0xffffffff
    n=((n-0x56a44aac)&0xffffffff)^0x09ca1648
    signed=n if n<1<<31 else n-(1<<32)
    return {'frame_offset_bytes':v,'key_after_operand_hex':hex(intermediate),'decoded_offset_u32':n,
            'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(intermediate^n)}


def forward_cursor_dispatch(key,word,target):
    n=word^(key&0xffffffff)
    n=((n<<2)|(n>>30))&0xffffffff;n=int.from_bytes(n.to_bytes(4,'little'),'big')
    n=((~((n-1)&0xffffffff))+0x72cd1757)&0xffffffff
    signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


def rdi_add_dispatch(key,word,target):
    n=word^(key&0xffffffff);n=((n>>2)|(n<<30))&0xffffffff;n=(-n)&0xffffffff
    n=((n>>1)|(n<<31))&0xffffffff;n=(n+0x537449f5)&0xffffffff
    n=int.from_bytes(n.to_bytes(4,'little'),'big');n=(n+0x0d4f0c55)&0xffffffff
    signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


def forward_stack_read_dispatch(key,word,target):
    n=word^(key&0xffffffff);n=((n>>3)|(n<<29))&0xffffffff;n^=0x109b1d3a
    n=int.from_bytes(n.to_bytes(4,'little'),'big');n=(n+0x35a12ca3)&0xffffffff
    n=((n<<1)|(n>>31))&0xffffffff
    signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


def rdi_cursor_dispatch(key,word,target):
    n=(~(word^(key&0xffffffff)))&0xffffffff;n^=0x5d9647ca
    n=(n+0x431f21b8)&0xffffffff;n=(~n)&0xffffffff;n=(-n+1)&0xffffffff
    n=((n<<3)|(n>>29))&0xffffffff
    signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}
