"""Reviewed NAND64/WORD shapes layered on immutable Phase23 rules."""
import hashlib
from conditional_follow_model import FORWARD_STACK_READ
from layout_transport_model import review_layout,decode_transport,decode_constant,decode_frame,decode_add
from conditional_follow_model import (recognize_follow,select_follow_path,rdi_dispatch,rdi_constant_dispatch,rdi_frame_dispatch,
    rdi_add_dispatch,rdi_cursor_dispatch,indirect_forward_dispatch,forward_nor_dispatch,forward_cursor_dispatch,forward_stack_read_dispatch)

RDI_NAND=[
    ('left_load','mov','rcx, qword ptr [r8]'),('right_load','mov','rdx, qword ptr [r8 + 8]'),
    ('left_not','not','rcx'),('right_not','not','rdx'),('value_logic','or','rcx, rdx'),
    ('result_store','mov','qword ptr [r8 + 8], rcx'),('flags_save','pushfq',''),('flags_store','pop','qword ptr [r8]'),
    ('word_pointer','sub','rdi, 4'),('word_load','mov','edx, dword ptr [rdi]'),('word_xor','xor','edx, r11d'),
    ('word_swap','bswap','edx'),('word_xor2','xor','edx, 0x2cfc3577'),('word_sub','sub','edx, 0x2e7b5f39'),
    ('word_neg','neg','edx'),('key_save','push','r11'),('key_word_update','xor','dword ptr [rsp], edx'),('key_restore','pop','r11'),
    ('word_sign','movsxd','rdx, edx'),('target_add','add','r9, rdx'),('dispatch','jmp','r9')]
FORWARD_WORD=[
    ('value_load','movzx','ecx, word ptr [r8]'),('value_pointer','add','r8, 2'),('value_xor','xor','cx, di'),
    ('value_inc','inc','cx'),('value_ror1','ror','cx, 1'),('value_neg','neg','cx'),('value_add','add','cx, 0x5ae5'),
    ('value_ror2','ror','cx, 1'),('key_half_update','xor','di, cx'),('stack_allocate','sub','r11, 2'),
    ('stack_store','mov','word ptr [r11], cx'),('word_load','mov','ebx, dword ptr [r8]'),('word_pointer','add','r8, 4'),
    ('word_xor','xor','ebx, edi'),('word_xor2','xor','ebx, 0x15fb0b5e'),('word_not','not','ebx'),
    ('word_sub','sub','ebx, 0x795f2ae5'),('word_xor3','xor','ebx, 0x1a574895'),
    ('key_save','push','rdi'),('key_word_update','xor','dword ptr [rsp], ebx'),('key_restore','pop','rdi'),
    ('word_sign','movsxd','rbx, ebx'),('target_add','add','rbp, rbx')]


def dispatch_tail(graph,prefix,target,stack):
    rows=[r for b in graph['blocks'] for r in b['instructions']]
    end=[(r['mnemonic'],r['operands']) for r in rows[-2:]]
    if end and end[-1]==('jmp',target):return prefix+[('dispatch','jmp',target)],stack,'jmp_'+target
    if end==[('push',target),('ret','')]:return prefix+[('dispatch_push','push',target),('dispatch','ret','')],stack+['dispatch_push','dispatch'],'push_'+target+'_ret'
    return None,None,None


def recognize_nand(graph):
    roles,stack,dispatch=dispatch_tail(graph,RDI_NAND[:-1],'r9',['flags_save','flags_store','key_save','key_restore'])
    if roles is None:return {'supported':False,'reason':'different_nand_dispatch'}
    guards=[('r8',None,None,[]),('rdi',None,None,['word_pointer']),('r9',None,None,['target_add']),('rsp',None,None,stack),
            ('r11',None,'key_save',[]),('r11','key_restore',None,['key_restore']),
            ('rcx','left_load','result_store',['left_load','left_not','value_logic']),('rdx','right_load','value_logic',['right_load','right_not']),
            ('rdx','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer'])]
    proof=review_layout(graph,'rdi_reverse','rdi_nand64_flags_v1',roles,guards,
                        ['left_load','right_load','result_store','flags_store','word_load','key_word_update'],stack,
                        flags_pairs=[('value_logic','flags_save')])
    if proof['supported']:proof['dispatch_form']=dispatch
    return proof


def recognize_word(graph):
    selected,reason=select_follow_path(graph,'rbp',1)
    if reason:return {'supported':False,'reason':reason}
    roles=FORWARD_WORD+[('frame_limit','lea','r9, [rsp + 0x140]'),('stack_compare','cmp','r11, r9'),
        ('guard_ja','ja',selected['branches'][0]['taken']),('dispatch_push','push','rbp'),('dispatch','ret','')]
    stack=['key_save','key_restore','dispatch_push','dispatch']
    guards=[('r11',None,None,['stack_allocate']),('r8',None,None,['value_pointer','word_pointer']),
            ('rbp',None,None,['target_add']),('rsp',None,None,stack),('rdi',None,'key_save',['key_half_update']),
            ('rdi','key_restore',None,['key_restore']),
            ('rcx','value_load','stack_store',[k for k,_,_ in roles if k.startswith('value_') and k!='value_pointer']),
            ('rbx','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer']),
            ('r9','frame_limit','stack_compare',['frame_limit'])]
    proof=review_layout(graph,'forward','forward_constant_word_v1',roles,guards,
                        ['value_load','stack_store','word_load','key_word_update'],stack,selected)
    if proof['supported']:proof['dispatch_form']='push_rbp_ret'
    return proof


RDI_SAVED_READ=[
    ('address_load','mov','rbp, qword ptr [r8]'),('indirect_load','mov','rbx, qword ptr [rbp + riz]'),
    ('indirect_store','mov','qword ptr [r8], rbx'),('word_pointer','sub','rdi, 4'),('word_load','mov','ebx, dword ptr [rdi]'),
    ('word_xor','xor','ebx, r11d'),('word_xor2','xor','ebx, 0x2960529c'),('word_dec','dec','ebx'),('word_not','not','ebx'),
    ('word_swap','bswap','ebx'),('key_save','push','r11'),('key_word_update','xor','dword ptr [rsp], ebx'),('key_restore','pop','r11'),
    ('word_sign','movsxd','rbx, ebx'),('target_add','add','r9, rbx'),('dispatch','jmp','r9')]
FORWARD_SHIFT=[
    ('value_load','mov','rbx, qword ptr [r11]'),('count_load','mov','cl, byte ptr [r11 + 8]'),
    ('stack_allocate','sub','r11, 6'),('value_shift','shr','rbx, cl'),('result_store','mov','qword ptr [r11 + 8], rbx'),
    ('flags_save','pushfq',''),('flags_store','pop','qword ptr [r11]'),
    ('word_load','mov','edx, dword ptr [r8]'),('word_pointer','add','r8, 4'),('word_xor','xor','edx, edi'),
    ('word_not','not','edx'),('word_sub','sub','edx, 0x3c5e22bc'),('word_neg','neg','edx'),('word_xor2','xor','edx, 0x35df3fb7'),
    ('word_swap','bswap','edx'),('key_save','push','rdi'),('key_word_update','xor','dword ptr [rsp], edx'),('key_restore','pop','rdi'),
    ('word_sign','movsxd','rdx, edx'),('target_add','add','rbp, rdx')]


def recognize_saved_read(graph):
    roles=RDI_SAVED_READ;stack=['key_save','key_restore']
    guards=[('r8',None,None,[]),('rdi',None,None,['word_pointer']),('r9',None,None,['target_add']),('rsp',None,None,stack),
            ('r11',None,'key_save',[]),('r11','key_restore',None,['key_restore']),
            ('rbp','address_load','indirect_load',['address_load']),('rbx','indirect_load','indirect_store',['indirect_load']),
            ('rbx','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer'])]
    proof=review_layout(graph,'rdi_reverse','rdi_saved_qword_load_v1',roles,guards,
                        ['address_load','indirect_load','indirect_store','word_load','key_word_update'],stack)
    if proof['supported']:
        row=proof['checkpoints']['indirect_load']['instruction']
        if row['bytes']!='488b5c2500':return {'supported':False,'reason':'unreviewed_saved_address_encoding'}
        proof['dispatch_form']='jmp_r9'
        proof['literal_address_encoding']={'instruction_rva':row['rva'],'bytes':row['bytes'],'REX_W':1,'REX_X':0,'mod':1,'sib_index':4,'sib_base':5,'disp8':0,'meaning':'RBP+0; no index register'}
    return proof


def recognize_shift(graph):
    selected,reason=select_follow_path(graph,'rbp',1)
    if reason:return {'supported':False,'reason':reason}
    roles=FORWARD_SHIFT+[('frame_limit','lea','r9, [rsp + 0x140]'),('stack_compare','cmp','r11, r9'),
        ('guard_ja','ja',selected['branches'][0]['taken']),('dispatch_push','push','rbp'),('dispatch','ret','')]
    stack=['flags_save','flags_store','key_save','key_restore','dispatch_push','dispatch']
    guards=[('r11',None,None,['stack_allocate']),('r8',None,None,['word_pointer']),('rbp',None,None,['target_add']),
            ('rsp',None,None,stack),('rdi',None,'key_save',[]),('rdi','key_restore',None,['key_restore']),
            ('rbx','value_load','result_store',['value_load','value_shift']),('rcx','count_load','value_shift',['count_load']),
            ('rdx','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer']),
            ('r9','frame_limit','stack_compare',['frame_limit'])]
    proof=review_layout(graph,'forward','forward_shr64_bytecount_v1',roles,guards,
                        ['value_load','count_load','result_store','flags_store','word_load','key_word_update'],stack,selected,
                        flags_pairs=[('value_shift','flags_save')])
    if proof['supported']:proof['dispatch_form']='push_rbp_ret'
    return proof


RDI_NOR=[
    ('left_load','mov','rsi, qword ptr [r8]'),('right_load','mov','rdx, qword ptr [r8 + 8]'),
    ('left_not','not','rsi'),('right_not','not','rdx'),('value_logic','and','rsi, rdx'),
    ('result_store','mov','qword ptr [r8 + 8], rsi'),('flags_save','pushfq',''),('flags_store','pop','qword ptr [r8]'),
    ('word_pointer','sub','rdi, 4'),('word_load','mov','r10d, dword ptr [rdi]'),('word_xor','xor','r10d, r11d'),
    ('word_not1','not','r10d'),('word_sub','sub','r10d, 0x2ca40333'),('word_neg','neg','r10d'),
    ('word_rol','rol','r10d, 2'),('word_inc','inc','r10d'),('word_not2','not','r10d'),('word_swap','bswap','r10d'),
    ('key_save','push','r11'),('key_word_update','xor','dword ptr [rsp], r10d'),('key_restore','pop','r11'),
    ('word_sign','movsxd','r10, r10d'),('target_add','add','r9, r10'),('dispatch','jmp','r9')]
FORWARD_NAND=[
    ('left_load','mov','rax, qword ptr [r11]'),('right_load','mov','rbx, qword ptr [r11 + 8]'),
    ('left_not','not','rax'),('right_not','not','rbx'),('value_logic','or','rax, rbx'),
    ('result_store','mov','qword ptr [r11 + 8], rax'),('flags_save','pushfq',''),('flags_store','pop','qword ptr [r11]'),
    ('word_load','mov','esi, dword ptr [r8]'),('word_pointer','add','r8, 4'),('word_xor','xor','esi, edi'),
    ('word_sub','sub','esi, 0xef77863'),('word_ror1','ror','esi, 1'),('word_not','not','esi'),('word_ror2','ror','esi, 2'),
    ('key_save','push','rdi'),('key_word_update','xor','dword ptr [rsp], esi'),('key_restore','pop','rdi'),
    ('word_sign','movsxd','rsi, esi'),('target_add','add','rbp, rsi'),('dispatch_push','push','rbp'),('dispatch','ret','')]


def recognize_rdi_nor(graph):
    roles=RDI_NOR;stack=['flags_save','flags_store','key_save','key_restore']
    guards=[('r8',None,None,[]),('rdi',None,None,['word_pointer']),('r9',None,None,['target_add']),('rsp',None,None,stack),
            ('r11',None,'key_save',[]),('r11','key_restore',None,['key_restore']),
            ('rsi','left_load','result_store',['left_load','left_not','value_logic']),('rdx','right_load','value_logic',['right_load','right_not']),
            ('r10','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer'])]
    proof=review_layout(graph,'rdi_reverse','rdi_nor64_flags_v1',roles,guards,
                        ['left_load','right_load','result_store','flags_store','word_load','key_word_update'],stack,
                        flags_pairs=[('value_logic','flags_save')])
    if proof['supported']:proof['dispatch_form']='jmp_r9'
    return proof


def recognize_forward_nand(graph):
    roles,stack,dispatch=dispatch_tail(graph,FORWARD_NAND[:-2],'rbp',['flags_save','flags_store','key_save','key_restore'])
    if roles is None:return {'supported':False,'reason':'different_nand_dispatch'}
    guards=[('r11',None,None,[]),('r8',None,None,['word_pointer']),('rbp',None,None,['target_add']),('rsp',None,None,stack),
            ('rdi',None,'key_save',[]),('rdi','key_restore',None,['key_restore']),
            ('rax','left_load','result_store',['left_load','left_not','value_logic']),('rbx','right_load','value_logic',['right_load','right_not']),
            ('rsi','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer'])]
    proof=review_layout(graph,'forward','forward_nand64_flags_v1',roles,guards,
                        ['left_load','right_load','result_store','flags_store','word_load','key_word_update'],stack,
                        flags_pairs=[('value_logic','flags_save')])
    if proof['supported']:proof['dispatch_form']=dispatch
    return proof


RDI_RESET=[
    ('cursor_reset','mov','r8, qword ptr [r8]'),('word_pointer','sub','rdi, 4'),('word_load','mov','r10d, dword ptr [rdi]'),
    ('word_xor','xor','r10d, r11d'),('word_rol1','rol','r10d, 3'),('word_swap','bswap','r10d'),('word_dec','dec','r10d'),
    ('word_rol2','rol','r10d, 1'),('word_inc','inc','r10d'),('word_rol3','rol','r10d, 1'),('word_xor2','xor','r10d, 0x3d0a026c'),
    ('key_save','push','r11'),('key_word_update','xor','dword ptr [rsp], r10d'),('key_restore','pop','r11'),
    ('word_sign','movsxd','r10, r10d'),('target_add','add','r9, r10')]
REPAIR_SIGNATURE='1907b29a27f7bfb9ed908efd0c5bd8a7c395f557a2fbaac7c699e0a599dc6937'


def review_reset_repair(graph,selected):
    """Literal29-instruction false branch, not a generic REP interpreter."""
    blocks={b['rva']:b for b in graph['blocks']};current=selected['branches'][0]['unselected'];seen=set();path=[];rows=[]
    while current not in seen:
        seen.add(current);block=blocks.get(current)
        if not block or not block['instructions']:return {'supported':False,'reason':'missing_repair_block'}
        path.append(current);rows+=block['instructions'];last=block['instructions'][-1]
        if (last['mnemonic'],last['operands'])==('jmp','r9'):
            if block['stop']!='indirect_jump_unresolved':return {'supported':False,'reason':'repair_terminal_boundary'}
            break
        edges=[e for e in graph['edges'] if e['from']==last['rva']]
        if block['stop']!='direct_jump' or last['mnemonic']!='jmp' or not last['operands'].startswith('0x') or len(edges)!=1 or edges[0]['to']!=last['operands'] or edges[0]['kind']!='direct_jump':
            return {'supported':False,'reason':'repair_not_direct_chain'}
        current=last['operands']
    else:return {'supported':False,'reason':'repair_cycle'}
    text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
    if len(rows)!=29 or hashlib.sha256(text.encode()).hexdigest()!=REPAIR_SIGNATURE:
        return {'supported':False,'reason':'repair_profile_mismatch'}
    return {'supported':True,'kind':'literal_reset_frame_repair_v1','instructions':29,'signature':REPAIR_SIGNATURE,'block_rvas':path,
            'copy_bytes':256,'source_frame_register':'r10','destination_register':'rbx','restored_source_register':'rdi',
            'retained_key_register':'r11','retained_saved_cursor_register':'r8','retained_target_register':'r9',
            'flags_arithmetic_instruction_rva':'0x197aa45e','flags_operation':'sub64_aligned_destination_minus_256',
            'limits':'Normal completion and fixed original bytes; projects known byte ranges and saved slots, not arbitrary native execution.'}


def recognize_reset(graph):
    selected,reason=select_follow_path(graph,'r9',1)
    if reason:return {'supported':False,'reason':reason}
    roles=RDI_RESET+[('frame_limit','lea','rbx, [rsp + 0x140]'),('stack_compare','cmp','r8, rbx'),
                    ('guard_ja','ja',selected['branches'][0]['taken']),('dispatch','jmp','r9')]
    stack=['key_save','key_restore']
    guards=[('r8',None,None,['cursor_reset']),('rdi',None,None,['word_pointer']),('r9',None,None,['target_add']),('rsp',None,None,stack),
            ('r11',None,'key_save',[]),('r11','key_restore',None,['key_restore']),
            ('r10','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer']),
            ('rbx','frame_limit','stack_compare',['frame_limit'])]
    proof=review_layout(graph,'rdi_reverse','rdi_saved_cursor_reset_v1',roles,guards,['cursor_reset','word_load','key_word_update'],stack,selected)
    if proof['supported']:
        repair=review_reset_repair(graph,selected)
        if not repair['supported']:return repair
        proof['dispatch_form']='jmp_r9';proof['repair_profile']=repair
    return proof


def recognize_forward_saved_ret(graph):
    roles=FORWARD_STACK_READ[:-1]+[('dispatch_push','push','rbp'),('dispatch','ret','')]
    stack=['key_save','key_restore','dispatch_push','dispatch']
    guards=[('r11',None,None,[]),('r8',None,None,['word_pointer']),('rbp',None,None,['target_add']),('rsp',None,None,stack),
            ('rdi',None,'key_save',[]),('rdi','key_restore',None,['key_restore']),('r10','address_load','indirect_load',['address_load']),
            ('r9','indirect_load','indirect_store',['indirect_load']),('r10','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer'])]
    proof=review_layout(graph,'forward','forward_saved_qword_ret_v1',roles,guards,['address_load','indirect_load','indirect_store','word_load','key_word_update'],stack)
    if proof['supported']:proof['dispatch_form']='push_rbp_ret'
    return proof


def recognize_mixed(graph,mode):
    attempts={'previous_rules':recognize_follow(graph,mode)}
    if mode=='rdi_reverse':attempts.update(new_nand=recognize_nand(graph),new_nor=recognize_rdi_nor(graph),saved_read=recognize_saved_read(graph),reset=recognize_reset(graph))
    else:attempts.update(new_word=recognize_word(graph),new_shift=recognize_shift(graph),new_nand=recognize_forward_nand(graph),saved_ret=recognize_forward_saved_ret(graph))
    supported=[p for p in attempts.values() if p['supported']]
    if len(supported)>1:return {'supported':False,'reason':'ambiguous_mixed_rule','attempts':attempts}
    if not supported:return {'supported':False,'reason':'no_reviewed_mixed_rule','attempts':attempts}
    proof=supported[0]
    if mode=='rdi_reverse' and proof.get('conditional_candidates'):
        proof['repair_profile']=review_reset_repair(graph,{'branches':proof['conditional_candidates']})
    return proof


def nand_dispatch(key,word,target):
    n=word^(key&0xffffffff);n=int.from_bytes(n.to_bytes(4,'little'),'big');n^=0x2cfc3577
    n=(-((n-0x2e7b5f39)&0xffffffff))&0xffffffff
    signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


def word_dispatch(key,operand,word,target):
    v=((operand^(key&0xffff))+1)&0xffff;v=((v>>1)|(v<<15))&0xffff
    v=(-v+0x5ae5)&0xffff;v=((v>>1)|(v<<15))&0xffff
    intermediate=key^v
    n=(~(word^(intermediate&0xffffffff)^0x15fb0b5e))&0xffffffff
    n=((n-0x795f2ae5)&0xffffffff)^0x1a574895
    signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_value_u16':v,'key_after_operand_hex':hex(intermediate),'decoded_offset_u32':n,
            'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(intermediate^n)}


def saved_dispatch(key,word,target):
    n=word^(key&0xffffffff)^0x2960529c;n=(~((n-1)&0xffffffff))&0xffffffff
    n=int.from_bytes(n.to_bytes(4,'little'),'big');signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


def shift_dispatch(key,word,target):
    n=(~(word^(key&0xffffffff)))&0xffffffff;n=(-((n-0x3c5e22bc)&0xffffffff))&0xffffffff;n^=0x35df3fb7
    n=int.from_bytes(n.to_bytes(4,'little'),'big');signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


def rdi_nor_dispatch(key,word,target):
    n=(~(word^(key&0xffffffff)))&0xffffffff;n=(-((n-0x2ca40333)&0xffffffff))&0xffffffff
    n=((n<<2)|(n>>30))&0xffffffff;n=(~((n+1)&0xffffffff))&0xffffffff;n=int.from_bytes(n.to_bytes(4,'little'),'big')
    signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


def forward_nand_dispatch(key,word,target):
    n=((word^(key&0xffffffff))-0x0ef77863)&0xffffffff;n=((n>>1)|(n<<31))&0xffffffff
    n=(~n)&0xffffffff;n=((n>>2)|(n<<30))&0xffffffff;signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


def reset_dispatch(key,word,target):
    n=word^(key&0xffffffff);n=((n<<3)|(n>>29))&0xffffffff;n=int.from_bytes(n.to_bytes(4,'little'),'big')
    n=(n-1)&0xffffffff;n=((n<<1)|(n>>31))&0xffffffff;n=(n+1)&0xffffffff
    n=((n<<1)|(n>>31))&0xffffffff;n^=0x3d0a026c;signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


def recipe_specs():
    """Only named reviewed data effects, never a native opcode interpreter."""
    result={
        'rdi_context_qword_v1':{'operation':'transport','operand_bytes':1,'decode':rdi_dispatch},
        'rdi_constant_qword_v1':{'operation':'constant','operand_bytes':8,'value_bytes':8,'decode':rdi_constant_dispatch},
        'rdi_frame_qword_v1':{'operation':'frame','operand_bytes':1,'decode':rdi_frame_dispatch},
        'rdi_add64_flags_v1':{'operation':'add','operand_bytes':0,'decode':rdi_add_dispatch},
        'rdi_cursor_push_v1':{'operation':'cursor','operand_bytes':0,'decode':rdi_cursor_dispatch},
        'layout_indirect_qword_forward_v1':{'operation':'external_read','operand_bytes':0,'decode':indirect_forward_dispatch},
        'forward_nor64_flags_v1':{'operation':'nor','operand_bytes':0,'decode':forward_nor_dispatch},
        'forward_cursor_push_v1':{'operation':'cursor','operand_bytes':0,'decode':forward_cursor_dispatch},
        'forward_saved_qword_load_v1':{'operation':'saved_read','operand_bytes':0,'decode':forward_stack_read_dispatch},
        'rdi_nand64_flags_v1':{'operation':'nand','operand_bytes':0,'decode':nand_dispatch},
        'rdi_nor64_flags_v1':{'operation':'nor','operand_bytes':0,'decode':rdi_nor_dispatch},
        'forward_nand64_flags_v1':{'operation':'nand','operand_bytes':0,'decode':forward_nand_dispatch},
        'forward_constant_word_v1':{'operation':'constant','operand_bytes':2,'value_bytes':2,'decode':word_dispatch},
        'rdi_saved_qword_load_v1':{'operation':'saved_read','operand_bytes':0,'decode':saved_dispatch},
        'forward_shr64_bytecount_v1':{'operation':'shr64_bytecount','operand_bytes':0,'saved_adjust_bytes':-6,'decode':shift_dispatch}}
    result['rdi_saved_cursor_reset_v1']={'operation':'cursor_reset','operand_bytes':0,'decode':reset_dispatch,'allows_literal_repair':True}
    result['forward_saved_qword_ret_v1']={'operation':'saved_read','operand_bytes':0,'decode':forward_stack_read_dispatch}
    for name in ('rdi_constant_qword_v1','rdi_frame_qword_v1','rdi_cursor_push_v1'):
        result[name]['allows_literal_repair']=True
    for name,op,operand,fn in [('context','transport',1,decode_transport),('constant','constant',8,decode_constant),('frame','frame',1,decode_frame),('add64','add',0,decode_add)]:
        kind=f'layout_{name}_qword_forward_v1' if name in ('context','constant','frame') else 'layout_add64_forward_v1'
        result[kind]={'operation':op,'operand_bytes':operand,'value_bytes':8,'decode':lambda key,*args,f=fn:f('forward',key,*args)}
    return result
