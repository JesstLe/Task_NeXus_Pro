"""Reviewed indirect saved-DWORD consumer and next loader boundary shapes."""
from layout_transport_model import review_layout
from loader_follow_model import recognize_following as previous_recognize, recipe_specs as previous_specs, dispatch_result
from loader_boundary_model import recognize_boundary, boundary_specs

M32=(1<<32)-1


def r10_read32_dispatch(key,word,target):
    n=(~(word^(key&M32)^0x4c4c515b))&M32
    n=int.from_bytes(n.to_bytes(4,'little'),'big')
    n=(((n>>1)|(n<<31))+0x588c464f)&M32
    n=int.from_bytes(n.to_bytes(4,'little'),'big')
    return dispatch_result(key,n,target)


def recognize_r10_read32(graph):
    roles=[('address_load','mov','rdx, qword ptr [r9]'),('indirect_load','mov','ebx, dword ptr [rdx]'),
      ('saved_advance','add','r9, 4'),('result_store','mov','dword ptr [r9], ebx'),
      ('word_load','mov','ecx, dword ptr [r10]'),('word_pointer','add','r10, 4'),('word_xor','xor','ecx, r11d'),
      ('word_xor2','xor','ecx, 0x4c4c515b'),('word_not','not','ecx'),('word_swap1','bswap','ecx'),('word_ror','ror','ecx, 1'),
      ('word_add','add','ecx, 0x588c464f'),('word_swap2','bswap','ecx'),('key_save','push','r11'),
      ('key_word_update','xor','dword ptr [rsp], ecx'),('key_restore','pop','r11'),('word_sign','movsxd','rcx, ecx'),
      ('target_add','add','rdi, rcx'),('dispatch_push','push','rdi'),('dispatch','ret','')]
    stack=['key_save','key_restore','dispatch_push','dispatch']
    guards=[('r9',None,None,['saved_advance']),('r10',None,None,['word_pointer']),('rdi',None,None,['target_add']),
      ('rsp',None,None,stack),('r11',None,'key_save',[]),('r11','key_restore',None,['key_restore']),
      ('rdx','address_load','indirect_load',['address_load']),('rbx','indirect_load','result_store',['indirect_load']),
      ('rcx','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer'])]
    p=review_layout(graph,'r10_forward','r10_saved_dword_read_v2',roles,guards,
                    ['address_load','indirect_load','result_store','word_load','key_word_update'],stack)
    if p['supported']:
        p['dispatch_form']='push_rdi_ret';p['indirect_read_bytes']=4;p['saved_advance_bytes']=4
    return p


def recognize_following(graph,mode):
    # candidate_graph ends a block at every jump/return. Reject hand-built or
    # corrupted graphs that put a transfer before later instructions; the old
    # frozen layout checker only validates the last direct edge of each block.
    for block in graph.get('blocks',[]):
        for row in block.get('instructions',[])[:-1]:
            mnemonic=row.get('mnemonic','')
            if mnemonic.startswith('j') or mnemonic.startswith('loop') or mnemonic in ('ret','retf','iret','iretd','iretq'):
                return {'supported':False,'reason':'internal_block_control_transfer','rva':row.get('rva')}
    attempts={'previous':previous_recognize(graph,mode),'boundary':recognize_boundary(graph,mode)}
    if mode=='r10_forward':attempts['read32']=recognize_r10_read32(graph)
    accepted=[p for p in attempts.values() if p['supported']]
    return accepted[0] if len(accepted)==1 else {'supported':False,
        'reason':'ambiguous_loader_consumer_rule' if accepted else 'no_reviewed_loader_consumer_rule','attempts':attempts}


def recipe_specs():
    result=previous_specs();result.update(boundary_specs())
    result['r10_saved_dword_read_v2']={'operation':'saved_read32','operand_bytes':0,'value_bytes':4,'decode':r10_read32_dispatch}
    return result
