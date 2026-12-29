"""Three reviewed static shapes after the conditional DLL-loader frontier."""
from layout_transport_model import review_layout
from conditional_follow_model import select_follow_path
from layout_chain_model import review_r10_repair
from mixed_width_model import review_reset_repair
from add32_model import recognize_following as previous_recognize, recipe_specs as previous_specs
from add32_model import recognize_switch, switch_dispatch
from stack_logic_model import term, constant, not64, or64, from_term
from flag_flow_model import normalize
from trace_memory import extract

M32=(1<<32)-1


def dispatch_result(key,n,target):
    n &= M32
    return {'decoded_offset_u32':n,'signed_offset':n if n<1<<31 else n-(1<<32),
            'next_target_rva':hex(target+(n if n<1<<31 else n-(1<<32))),'rolling_key_hex':hex(key^n)}


def r10_cursor_dispatch(key,word,target):
    n=(-(word^(key&M32))+0x40c603db)&M32
    n=(((n>>1)|(n<<31))+1)&M32
    return dispatch_result(key,n,target)


def reverse_transport32_dispatch(key,operand,word,target):
    slot=((0x11-(operand^(key&255)))&255)^0x30
    intermediate=key^slot
    n=(~(word^(intermediate&M32))+1)&M32
    n=((n>>1)|(n<<31))&M32
    n=(-n-0x1561602d)&M32
    n=int.from_bytes(n.to_bytes(4,'little'),'big')
    return {**dispatch_result(intermediate,n,target),'frame_offset_bytes':slot,'key_after_operand_hex':hex(intermediate)}


def rdi_nor32_dispatch(key,word,target):
    n=((word^(key&M32))-0x19d60882)&M32
    n=((n<<1)|(n>>31))&M32
    n=((n^0x6e027459)+0x737917db)&M32
    n=(((n>>3)|(n<<29))-0x2d7d4160)&M32
    return dispatch_result(key,n,target)


def recognize_r10_cursor(graph):
    selected,reason=select_follow_path(graph,'rdi',1)
    if reason:return {'supported':False,'reason':reason}
    roles=[('cursor_capture','mov','rdx, r9'),('stack_allocate','sub','r9, 8'),('stack_store','mov','qword ptr [r9], rdx'),
      ('word_load','mov','ebp, dword ptr [r10]'),('word_pointer','add','r10, 4'),('word_xor','xor','ebp, r11d'),('word_neg','neg','ebp'),
      ('word_add','add','ebp, 0x40c603db'),('word_ror','ror','ebp, 1'),('word_inc','inc','ebp'),('key_save','push','r11'),
      ('key_word_update','xor','dword ptr [rsp], ebp'),('key_restore','pop','r11'),('word_sign','movsxd','rbp, ebp'),('target_add','add','rdi, rbp'),
      ('frame_limit','lea','r8, [rsp + 0x140]'),('stack_compare','cmp','r9, r8'),('guard_ja','ja',selected['branches'][0]['taken']),
      ('dispatch_push','push','rdi'),('dispatch','ret','')]
    stack=['key_save','key_restore','dispatch_push','dispatch']
    guards=[('r9',None,None,['stack_allocate']),('r10',None,None,['word_pointer']),('rdi',None,None,['target_add']),('rsp',None,None,stack),
      ('rdx','cursor_capture','stack_store',['cursor_capture']),('r11',None,'key_save',[]),('r11','key_restore',None,['key_restore']),
      ('rbp','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer']),('r8','frame_limit','stack_compare',['frame_limit'])]
    p=review_layout(graph,'r10_forward','r10_cursor_push_v1',roles,guards,['stack_store','word_load','key_word_update'],stack,selected)
    if p['supported']:p['dispatch_form']='push_rdi_ret';p['repair_profile']=review_r10_repair(graph,selected)
    return p


def recognize_reverse_transport32(graph):
    selected,reason=select_follow_path(graph,'rbx',0)
    if reason:return {'supported':False,'reason':reason}
    roles=[('source_load','mov','ebp, dword ptr [r8]'),('saved_advance','add','r8, 4'),('operand_pointer','sub','r11, 1'),
      ('operand_load','movzx','r10d, byte ptr [r11]'),('operand_xor','xor','r10b, dil'),('operand_sub','sub','r10b, 0x11'),('operand_neg','neg','r10b'),
      ('operand_xor2','xor','r10b, 0xcf'),('operand_not','not','r10b'),('key_byte_update','xor','dil, r10b'),('frame_store','mov','dword ptr [rsp + r10], ebp'),
      ('word_pointer','sub','r11, 4'),('word_load','mov','edx, dword ptr [r11]'),('word_xor','xor','edx, edi'),('word_not','not','edx'),('word_inc','inc','edx'),
      ('word_ror','ror','edx, 1'),('word_neg','neg','edx'),('word_sub','sub','edx, 0x1561602d'),('word_swap','bswap','edx'),
      ('key_save','push','rdi'),('key_word_update','xor','dword ptr [rsp], edx'),('key_restore','pop','rdi'),('word_sign','movsxd','rdx, edx'),
      ('target_add','add','rbx, rdx'),('dispatch_push','push','rbx'),('dispatch','ret','')]
    stack=['key_save','key_restore','dispatch_push','dispatch']
    guards=[('r8',None,None,['saved_advance']),('r11',None,None,['operand_pointer','word_pointer']),('rbx',None,None,['target_add']),('rsp',None,None,stack),
      ('rdi',None,'key_save',['key_byte_update']),('rdi','key_restore',None,['key_restore']),('rbp','source_load','frame_store',['source_load']),
      ('r10','operand_load','frame_store',[k for k,_,_ in roles if k.startswith('operand_') and k!='operand_pointer']),
      ('rdx','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer'])]
    p=review_layout(graph,'reverse','reverse_dword_transport_v1',roles,guards,['source_load','operand_load','frame_store','word_load','key_word_update'],stack)
    if p['supported']:p['dispatch_form']='push_rbx_ret';p['value_bytes']=4;p['saved_advance_bytes']=4
    return p


def recognize_rdi_nor32(graph):
    selected,reason=select_follow_path(graph,'r9',1)
    if reason:return {'supported':False,'reason':reason}
    roles=[('left_load','mov','ebx, dword ptr [r8]'),('right_load','mov','esi, dword ptr [r8 + 4]'),('stack_allocate','sub','r8, 4'),
      ('left_not','not','ebx'),('right_not','not','esi'),('value_logic','and','ebx, esi'),('result_store','mov','dword ptr [r8 + 8], ebx'),
      ('flags_save','pushfq',''),('flags_store','pop','qword ptr [r8]'),('word_pointer','sub','rdi, 4'),('word_load','mov','ebx, dword ptr [rdi]'),
      ('word_xor','xor','ebx, r11d'),('word_sub','sub','ebx, 0x19d60882'),('word_rol','rol','ebx, 1'),('word_xor2','xor','ebx, 0x6e027459'),
      ('word_add','add','ebx, 0x737917db'),('word_ror','ror','ebx, 3'),('word_sub2','sub','ebx, 0x2d7d4160'),
      ('key_save','push','r11'),('key_word_update','xor','dword ptr [rsp], ebx'),('key_restore','pop','r11'),('word_sign','movsxd','rbx, ebx'),('target_add','add','r9, rbx'),
      ('frame_limit','lea','rbx, [rsp + 0x140]'),('stack_compare','cmp','r8, rbx'),('guard_ja','ja',selected['branches'][0]['taken']),('dispatch','jmp','r9')]
    stack=['flags_save','flags_store','key_save','key_restore']
    guards=[('r8',None,None,['stack_allocate']),('rdi',None,None,['word_pointer']),('r9',None,None,['target_add']),('rsp',None,None,stack),
      ('r11',None,'key_save',[]),('r11','key_restore',None,['key_restore']),('rbx','left_load','result_store',['left_load','left_not','value_logic']),
      ('rsi','right_load','value_logic',['right_load','right_not']),
      ('rbx','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer']),('rbx','frame_limit','stack_compare',['frame_limit'])]
    p=review_layout(graph,'rdi_reverse','rdi_nor32_flags_v1',roles,guards,['left_load','right_load','result_store','flags_store','word_load','key_word_update'],stack,selected,flags_pairs=[('value_logic','flags_save')])
    if p['supported']:p['dispatch_form']='jmp_r9';p['repair_profile']=review_reset_repair(graph,selected)
    return p


def nor32_value(left,right,label):
    result=normalize(extract(not64(or64(extract(term(left),0,32),extract(term(right),0,32))),0,32))
    value=from_term(result,'nor32_result('+label+')','symbolic_nor32')
    known={'CF':0,'OF':0}
    if result['op']=='const':
        n=int(result['hex'],16);known.update(ZF=int(n==0),SF=(n>>31)&1,PF=int((n&255).bit_count()%2==0))
    flags={'symbol':'pushfq_after_nor32('+label+')','source':'pushfq_after_nor32','result_term':result,
           'arithmetic_width_bits':32,'known_arithmetic_bits':known,'undefined_arithmetic_bits':['AF'],
           'limits':'AND32 status bits at PUSHFQ; other RFLAGS bits remain unknown.'}
    return value,flags


def recognize_following(graph,mode):
    attempts={'previous':previous_recognize(graph,mode)}
    if mode=='r10_forward':attempts['source_reset']=recognize_switch(graph)
    new={'r10_forward':recognize_r10_cursor,'reverse':recognize_reverse_transport32,'rdi_reverse':recognize_rdi_nor32}.get(mode)
    if new:attempts['new']=new(graph)
    supported=[p for p in attempts.values() if p['supported']]
    return supported[0] if len(supported)==1 else {'supported':False,'reason':'ambiguous_loader_follow_rule' if supported else 'no_reviewed_loader_follow_rule','attempts':attempts}


def recipe_specs():
    result=previous_specs()
    result['r10_cursor_push_v1']={'operation':'cursor','operand_bytes':0,'decode':r10_cursor_dispatch,'allows_literal_repair':True}
    result['reverse_dword_transport_v1']={'operation':'transport','operand_bytes':1,'value_bytes':4,'decode':reverse_transport32_dispatch}
    result['rdi_nor32_flags_v1']={'operation':'nor32','operand_bytes':0,'value_bytes':4,'saved_adjust_bytes':-4,'decode':rdi_nor32_dispatch,'allows_literal_repair':True}
    result['r10_source_reset_v1']={'operation':'source_reset','operand_bytes':0,'decode':switch_dispatch}
    return result
