"""Fixed R10 source reset and two32bit addition/flags layouts."""
import hashlib
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).parent/'python'))
import capstone as cs
from layout_transport_model import review_layout
from conditional_follow_model import select_follow_path
from mixed_width_model import review_reset_repair
from source_fork_model import switch_dispatch as source_dispatch
from dword_read_model import recognize_following as previous_recognize,recipe_specs as previous_specs

SWITCH_SIGNATURE='461c9ad86b00f1e847ab7fcc6d174feb931f4e04f4ada780a7aa5d6f95850694'
SWITCH_BLOCKS=['0x1979fea6','0x198b7c78','0x1986e814','0x198af587','0x198a732a','0x197d424c','0x1982537f','0x198906ad','0x198b2851']


def recognize_switch(graph):
    if graph.get('truncated') or graph.get('root_rvas')!=['0x1979fea6']:return {'supported':False,'reason':'different_add32_switch_root_or_bound'}
    rows=[r for b in graph['blocks'] for r in b['instructions']];text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
    if len(rows)!=48 or [b['rva'] for b in graph['blocks']]!=SWITCH_BLOCKS or hashlib.sha256(text.encode()).hexdigest()!=SWITCH_SIGNATURE:return {'supported':False,'reason':'add32_switch_profile_mismatch'}
    decoder=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    for row in rows:
        ins=list(decoder.disasm(bytes.fromhex(row['bytes']),int(row['rva'],16)))
        if len(ins)!=1 or (ins[0].mnemonic,ins[0].op_str,ins[0].size)!=(row['mnemonic'],row['operands'],len(bytes.fromhex(row['bytes']))):return {'supported':False,'reason':'add32_switch_text_mismatch'}
    for left,right in zip(graph['blocks'],graph['blocks'][1:]):
        row=left['instructions'][-1];edges=[e for e in graph['edges'] if e['from']==row['rva']]
        if left['stop']!='direct_jump' or (row['mnemonic'],row['operands'])!=('jmp',right['rva']) or len(edges)!=1 or (edges[0]['kind'],edges[0]['to'])!=('direct_jump',right['rva']):return {'supported':False,'reason':'add32_switch_edge_mismatch'}
    if len(graph['edges'])!=8 or graph['blocks'][-1]['stop']!='return_target_unresolved':return {'supported':False,'reason':'add32_switch_terminal_mismatch'}
    return {'supported':True,'recipe':'r10_source_reset_v1','instructions':48,'signature':SWITCH_SIGNATURE,'blocks':SWITCH_BLOCKS,
        'delta_field_rva':'0x198af591','anchor_rva':'0x198af5a0','source_read_bias':0,'source_advance_after_read':4,'saved_advance_bytes':8,
        'mode':'r10_forward','source_register':'r10','saved_cursor_register':'r9','key_register':'r11','target_register':'rdi','dispatch_form':'push_rdi_ret',
        'limits':'New full native prefix reviewed; scratch R10B writes are killed by MOV R10,R8. Fixed raw-zero DIR64 and normal completion required; no general native evaluation.'}


def switch_dispatch(preferred,word):return source_dispatch('rdi_to_r10_source_switch_v1',preferred,word)


REVERSE_ADD32=[('left_load','mov','ebp, dword ptr [r8]'),('right_load','mov','esi, dword ptr [r8 + 4]'),('stack_allocate','sub','r8, 4'),('value_add','add','ebp, esi'),
 ('result_store','mov','dword ptr [r8 + 8], ebp'),('flags_save','pushfq',''),('flags_store','pop','qword ptr [r8]'),('word_pointer','sub','r11, 4'),('word_load','mov','ebp, dword ptr [r11]'),
 ('word_xor','xor','ebp, edi'),('word_ror','ror','ebp, 1'),('word_swap','bswap','ebp'),('word_add1','add','ebp, 0x7f253863'),('word_rol','rol','ebp, 2'),('word_add2','add','ebp, 0x14576694'),
 ('key_save','push','rdi'),('key_word_update','xor','dword ptr [rsp], ebp'),('key_restore','pop','rdi'),('word_sign','movsxd','rbp, ebp'),('target_add','add','rbx, rbp')]
RDI_ADD32=[('left_load','mov','r10d, dword ptr [r8]'),('right_load','mov','ebp, dword ptr [r8 + 4]'),('stack_allocate','sub','r8, 4'),('value_add','add','r10d, ebp'),
 ('result_store','mov','dword ptr [r8 + 8], r10d'),('flags_save','pushfq',''),('flags_store','pop','qword ptr [r8]'),('word_pointer','sub','rdi, 4'),('word_load','mov','eax, dword ptr [rdi]'),
 ('word_xor','xor','eax, r11d'),('word_ror1','ror','eax, 1'),('word_dec1','dec','eax'),('word_rol','rol','eax, 1'),('word_swap','bswap','eax'),('word_xor2','xor','eax, 0x6619396a'),('word_neg','neg','eax'),('word_dec2','dec','eax'),('word_ror2','ror','eax, 2'),
 ('key_save','push','r11'),('key_word_update','xor','dword ptr [rsp], eax'),('key_restore','pop','r11'),('word_sign','movsxd','rax, eax'),('target_add','add','r9, rax')]


def recognize_add32(graph,mode):
    reverse=mode=='reverse';target='rbx' if reverse else 'r9';source='r11' if reverse else 'rdi';key='rdi' if reverse else 'r11';limit='r9' if reverse else 'rbx'
    selected,reason=select_follow_path(graph,target,1)
    if reason:return {'supported':False,'reason':reason}
    roles=(REVERSE_ADD32 if reverse else RDI_ADD32)+[('frame_limit','lea',limit+', [rsp + 0x140]'),('stack_compare','cmp','r8, '+limit),('guard_ja','ja',selected['branches'][0]['taken'])]
    stack=['flags_save','flags_store','key_save','key_restore']
    if reverse:roles += [('dispatch_push','push','rbx'),('dispatch','ret','')];stack += ['dispatch_push','dispatch']
    else:roles += [('dispatch','jmp','r9')]
    left='rbp' if reverse else 'r10';right='rsi' if reverse else 'rbp';word='rbp' if reverse else 'rax'
    guards=[('r8',None,None,['stack_allocate']),(source,None,None,['word_pointer']),(target,None,None,['target_add']),('rsp',None,None,stack),
        (key,None,'key_save',[]),(key,'key_restore',None,['key_restore']),(left,'left_load','result_store',['left_load','value_add']),(right,'right_load','value_add',['right_load']),
        (word,'word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer']),(limit,'frame_limit','stack_compare',['frame_limit'])]
    p=review_layout(graph,mode,'reverse_add32_flags_v1' if reverse else 'rdi_add32_flags_v1',roles,guards,['left_load','right_load','result_store','flags_store','word_load','key_word_update'],stack,selected,flags_pairs=[('value_add','flags_save')])
    if p['supported']:
        p['dispatch_form']='push_rbx_ret' if reverse else 'jmp_r9';p['value_result_bits']=32
        if not reverse:p['repair_profile']=review_reset_repair(graph,selected)
    return p


def reverse_add32_dispatch(key,word,target):
    n=word^(key&0xffffffff);n=((n>>1)|(n<<31))&0xffffffff;n=int.from_bytes(n.to_bytes(4,'little'),'big');n=(n+0x7f253863)&0xffffffff
    n=((n<<2)|(n>>30))&0xffffffff;n=(n+0x14576694)&0xffffffff;signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


def rdi_add32_dispatch(key,word,target):
    n=word^(key&0xffffffff);n=((n>>1)|(n<<31))&0xffffffff;n=(n-1)&0xffffffff;n=((n<<1)|(n>>31))&0xffffffff
    n=int.from_bytes(n.to_bytes(4,'little'),'big')^0x6619396a;n=(-n-1)&0xffffffff;n=((n>>2)|(n<<30))&0xffffffff;signed=n if n<1<<31 else n-(1<<32)
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


def recognize_following(graph,mode):
    previous=previous_recognize(graph,mode)
    if mode not in ('reverse','rdi_reverse'):return previous
    candidate=recognize_add32(graph,mode)
    if previous['supported'] and candidate['supported']:return {'supported':False,'reason':'ambiguous_add32_rule'}
    return previous if previous['supported'] else candidate if candidate['supported'] else {'supported':False,'reason':'no_reviewed_add32_rule','attempts':{'previous':previous,'add32':candidate}}


def recipe_specs():
    result=previous_specs()
    result['reverse_add32_flags_v1']={'operation':'add32','operand_bytes':0,'value_bytes':4,'saved_adjust_bytes':-4,'decode':reverse_add32_dispatch}
    result['rdi_add32_flags_v1']={'operation':'add32','operand_bytes':0,'value_bytes':4,'saved_adjust_bytes':-4,'decode':rdi_add32_dispatch,'allows_literal_repair':True}
    return result
