"""Explicit named effects observed after the fixed RSI-reverse handoff.

RSI is the reverse encoded source, RDI the saved cursor, R8 the key and
R11 the dispatch target. Rules do not infer a register renaming, execute
instructions, evaluate dead scratch or enable an unreviewed false arm.
"""
import struct
from layout_transport_model import review_layout
from loader_resume_classic_model import _structure_guard
from stack_value_model import selected_candidate

M32=(1<<32)-1
M64=(1<<64)-1
TRANSPORT='rsi_context_qword_reverse_v1'
CONSTANT='rsi_constant_qword_reverse_v1'
FRAME='rsi_frame_qword_reverse_v1'
ADD='rsi_add64_flags_reverse_v1'


def rol(value,count,bits):
    value&=(1<<bits)-1
    return ((value<<count)|(value>>(bits-count)))&((1<<bits)-1)


def result(key,n,target):
    n&=M32;signed=struct.unpack('<i',struct.pack('<I',n))[0]
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


def transport_dispatch(key,operand,word,target):
    offset=rol((~(operand^(key&255))+0xd4)&255,7,8)^0xcd
    intermediate=key^offset
    n=rol((word^(intermediate&M32))+0x318268d1,1,32)
    n=((n+0x3e481f5f)&M32)^0x22191246
    return {'frame_offset_bytes':offset,'key_after_operand_hex':hex(intermediate),**result(intermediate,n,target)}


def constant_dispatch(key,operand,word,target):
    value=int.from_bytes(((-((operand^key)^0x28436fa0))&M64).to_bytes(8,'little'),'big')
    intermediate=key^value
    n=rol((~((word^(intermediate&M32))+1)-0x2a1718b)&M32,2,32)^0x7c75887
    return {'decoded_value_hex':hex(value),'key_after_operand_hex':hex(intermediate),**result(intermediate,n,target)}


def frame_dispatch(key,operand,word,target):
    offset=(rol(~((operand^(key&255))+1),1,8)+0x65)&255
    intermediate=key^offset
    n=(-(word^(intermediate&M32)))&M32;n=((n^0x59f84915)+1)&M32
    n=int.from_bytes(n.to_bytes(4,'little'),'big');n=(1-n)&M32
    return {'frame_offset_bytes':offset,'key_after_operand_hex':hex(intermediate),**result(intermediate,n,target)}


def add_dispatch(key,word,target):
    n=int.from_bytes((word^(key&M32)).to_bytes(4,'little'),'big')
    n=rol((n+1)&M32,29,32);n=rol((n+0x16dd51ef)&M32,30,32)
    return result(key,n,target)


def _review(graph,recipe,roles,guards,memory_roles,guarded=False,allowed_tails=('push_r11_ret','jmp_r11'),extra_stack=(),flags_pairs=()):
    invalid=_structure_guard(graph)
    if invalid:return invalid
    selected=None
    if guarded:
        selected,reason=selected_candidate(graph,1)
        if reason:return {'supported':False,'reason':'rsi_geometry_path_not_reviewed','path_reason':reason}
    rows=[r for b in (selected['blocks'] if selected else graph.get('blocks',[])) for r in b['instructions']]
    if not rows:return {'supported':False,'reason':'empty_rsi_candidate'}
    last=rows[-1]
    if (last['mnemonic'],last['operands'])==('jmp','r11'):
        tail='jmp_r11';stack=['key_save','key_restore'];end=[('dispatch','jmp','r11')]
    elif len(rows)>1 and (last['mnemonic'],last['operands'])==('ret','') and (rows[-2]['mnemonic'],rows[-2]['operands'])==('push','r11'):
        tail='push_r11_ret';stack=['key_save','key_restore','dispatch_push','dispatch'];end=[('dispatch_push','push','r11'),('dispatch','ret','')]
    else:return {'supported':False,'reason':'different_rsi_dispatch_boundary'}
    if tail not in allowed_tails:return {'supported':False,'reason':'unreviewed_rsi_dispatch_form'}
    stack=list(extra_stack)+stack
    proof=review_layout(graph,'rsi_reverse',recipe,roles+end,guards+[('rsp',None,None,stack)],memory_roles,stack,selected=selected,flags_pairs=flags_pairs)
    if proof['supported']:
        proof.update(mode='rsi_reverse',dispatch_form=tail,source_register='rsi',saved_cursor_register='rdi',
            key_register='r8',target_register='r11',requires_taken_branch_proof=guarded,
            repair_profile={'supported':False,'reason':'RSI false-arm repair is not reviewed; stop before committing it.'},
            limits='Fixed named effects with guarded values/addresses and explicit RSI layout. Dead scratch is not evaluated; no arbitrary instruction interpretation.')
    return proof


def recognize_transport(graph):
    roles=[('source_load','mov','rdx, qword ptr [rdi]'),('saved_advance','add','rdi, 8'),
        ('operand_pointer','sub','rsi, 1'),('operand_load','movzx','ebx, byte ptr [rsi]'),
        ('operand_xor','xor','bl, r8b'),('operand_not','not','bl'),('operand_add','add','bl, 0xd4'),
        ('operand_ror','ror','bl, 1'),('operand_xor2','xor','bl, 0xcd'),
        ('key_byte_update','xor','r8b, bl'),('frame_store','mov','qword ptr [rsp + rbx], rdx'),
        ('word_pointer','sub','rsi, 4'),('word_load','mov','edx, dword ptr [rsi]'),
        ('word_xor','xor','edx, r8d'),('word_add1','add','edx, 0x318268d1'),('word_rol','rol','edx, 1'),
        ('word_add2','add','edx, 0x3e481f5f'),('word_xor2','xor','edx, 0x22191246'),
        ('key_save','push','r8'),('key_word_update','xor','dword ptr [rsp], edx'),('key_restore','pop','r8'),
        ('word_sign','movsxd','rdx, edx'),('target_add','add','r11, rdx')]
    guards=[('rdi',None,None,['saved_advance']),('rsi',None,None,['operand_pointer','word_pointer']),
        ('r8',None,'key_save',['key_byte_update']),('r8','key_restore',None,['key_restore']),
        ('r11',None,None,['target_add']),('rdx','source_load','frame_store',['source_load']),
        ('rbx','operand_load','frame_store',['operand_load','operand_xor','operand_not','operand_add','operand_ror','operand_xor2']),
        ('rdx','word_load','target_add',['word_load','word_xor','word_add1','word_rol','word_add2','word_xor2','word_sign'])]
    return _review(graph,TRANSPORT,roles,guards,['source_load','operand_load','frame_store','word_load','key_word_update'])


def recognize_constant(graph):
    roles=[('operand_pointer','sub','rsi, 8'),('operand_load','mov','r9, qword ptr [rsi]'),
        ('value_xor','xor','r9, r8'),('value_xor2','xor','r9, 0x28436fa0'),
        ('value_not','not','r9'),('value_inc','inc','r9'),('value_swap','bswap','r9'),
        ('key_value_update','xor','r8, r9'),('saved_reserve','sub','rdi, 8'),('value_store','mov','qword ptr [rdi], r9'),
        ('word_pointer','sub','rsi, 4'),('word_load','mov','ecx, dword ptr [rsi]'),
        ('word_xor','xor','ecx, r8d'),('word_inc','inc','ecx'),('word_not','not','ecx'),
        ('word_sub','sub','ecx, 0x2a1718b'),('word_rol','rol','ecx, 2'),('word_xor2','xor','ecx, 0x7c75887'),
        ('key_save','push','r8'),('key_word_update','xor','dword ptr [rsp], ecx'),('key_restore','pop','r8'),
        ('word_sign','movsxd','rcx, ecx'),('target_add','add','r11, rcx'),
        ('frame_limit','lea','rdx, [rsp + 0x140]'),('stack_compare','cmp','rdi, rdx'),('guard_ja','ja','0x1988132c')]
    guards=[('rsi',None,None,['operand_pointer','word_pointer']),('rdi',None,None,['saved_reserve']),
        ('r8',None,'key_save',['key_value_update']),('r8','key_restore',None,['key_restore']),
        ('r11',None,None,['target_add']),('r9','operand_load','value_store',['operand_load','value_xor','value_xor2','value_not','value_inc','value_swap']),
        ('rcx','word_load','target_add',['word_load','word_xor','word_inc','word_not','word_sub','word_rol','word_xor2','word_sign']),
        ('rdx','frame_limit','guard_ja',['frame_limit'])]
    return _review(graph,CONSTANT,roles,guards,['operand_load','value_store','word_load','key_word_update'],True,('push_r11_ret',))


def recognize_frame(graph):
    roles=[('operand_pointer','sub','rsi, 1'),('operand_load','movzx','ecx, byte ptr [rsi]'),
        ('operand_xor','xor','cl, r8b'),('operand_inc','inc','cl'),('operand_not','not','cl'),
        ('operand_rol','rol','cl, 1'),('operand_add','add','cl, 0x65'),('key_byte_update','xor','r8b, cl'),
        ('frame_load','mov','rdx, qword ptr [rsp + rcx]'),('saved_reserve','sub','rdi, 8'),('value_store','mov','qword ptr [rdi], rdx'),
        ('word_pointer','sub','rsi, 4'),('word_load','mov','ecx, dword ptr [rsi]'),
        ('word_xor','xor','ecx, r8d'),('word_not','not','ecx'),('word_inc1','inc','ecx'),
        ('word_xor2','xor','ecx, 0x59f84915'),('word_inc2','inc','ecx'),('word_swap','bswap','ecx'),
        ('word_dec','dec','ecx'),('word_neg','neg','ecx'),
        ('key_save','push','r8'),('key_word_update','xor','dword ptr [rsp], ecx'),('key_restore','pop','r8'),
        ('word_sign','movsxd','rcx, ecx'),('target_add','add','r11, rcx'),
        ('frame_limit','lea','rdx, [rsp + 0x140]'),('stack_compare','cmp','rdi, rdx'),('guard_ja','ja','0x1988132c')]
    guards=[('rsi',None,None,['operand_pointer','word_pointer']),('rdi',None,None,['saved_reserve']),
        ('r8',None,'key_save',['key_byte_update']),('r8','key_restore',None,['key_restore']),('r11',None,None,['target_add']),
        ('rcx','operand_load','frame_load',['operand_load','operand_xor','operand_inc','operand_not','operand_rol','operand_add']),
        ('rdx','frame_load','value_store',['frame_load']),
        ('rcx','word_load','target_add',['word_load','word_xor','word_not','word_inc1','word_xor2','word_inc2','word_swap','word_dec','word_neg','word_sign']),
        ('rdx','frame_limit','guard_ja',['frame_limit'])]
    proof=_review(graph,FRAME,roles,guards,['operand_load','frame_load','value_store','word_load','key_word_update'],True,('push_r11_ret',))
    if proof['supported']:
        blocks={b['rva']:b for b in graph['blocks']};rows=[r for name in proof['selected_candidate_block_rvas'] for r in blocks[name]['instructions']]
        a,b=[proof['checkpoints'][name]['index'] for name in ('key_save','key_restore')]
        scans=[r for r in rows[a+1:b] if r['mnemonic'] in ('bsf','bsr')]
        if any((r['bytes'],r['mnemonic'],r['operands'])!=('66450fbdc0','bsr','r8w, r8w') for r in scans):
            return {'supported':False,'reason':'unreviewed_rsi_frame_key_scan'}
        proof['conditional_undefined_scratch_results']=[{'instruction':r,'undefined_when':'r8w == 0',
            'destination_result':'not evaluated','full_overwrite':proof['checkpoints']['key_restore']['instruction'],
            'basis':'BSR16 is after PUSH R8; only XOR DWORD[RSP] modifies the saved key, and POP R8 replaces all scratch data. XOR writes its own flags before the saved key is restored.'} for r in scans]
    return proof


def recognize_add(graph):
    roles=[('left_load','mov','rax, qword ptr [rdi]'),('right_load','mov','rbp, qword ptr [rdi + 8]'),
        ('undefined_scan','bsr','dx, bp'),('value_add','add','rax, rbp'),('scratch_kill','movsxd','rdx, r11d'),
        ('result_store','mov','qword ptr [rdi + 8], rax'),('flags_save','pushfq',''),('flags_store','pop','qword ptr [rdi]'),
        ('word_pointer','sub','rsi, 4'),('word_load','mov','edx, dword ptr [rsi]'),
        ('word_xor','xor','edx, r8d'),('word_swap','bswap','edx'),('word_inc','inc','edx'),
        ('word_ror1','ror','edx, 3'),('word_add','add','edx, 0x16dd51ef'),('word_ror2','ror','edx, 2'),
        ('key_save','push','r8'),('key_word_update','xor','dword ptr [rsp], edx'),('key_restore','pop','r8'),
        ('word_sign','movsxd','rdx, edx'),('target_add','add','r11, rdx')]
    guards=[('rdi',None,None,[]),('rsi',None,None,['word_pointer']),
        ('r8',None,'key_save',[]),('r8','key_restore',None,['key_restore']),('r11',None,None,['target_add']),
        ('rax','left_load','result_store',['left_load','value_add']),('rbp','right_load','value_add',['right_load']),
        ('rdx','word_load','target_add',['word_load','word_xor','word_swap','word_inc','word_ror1','word_add','word_ror2','word_sign'])]
    proof=_review(graph,ADD,roles,guards,['left_load','right_load','result_store','flags_store','word_load','key_word_update'],
        False,('jmp_r11',),('flags_save','flags_store'),(('value_add','flags_save'),))
    if proof['supported']:
        points=proof['checkpoints']
        proof['conditional_undefined_scratch_results']=[{'instruction':points['undefined_scan']['instruction'],
            'undefined_when':'bp == 0','destination_result':'not evaluated',
            'full_overwrite':points['scratch_kill']['instruction'],
            'scratch_flags_overwrite':points['value_add']['instruction'],
            'basis':'BSR DX,BP writes only scratch DX; ADD RAX,RBP replaces all six arithmetic flags, and MOVSXD RDX,R11D replaces the full scratch family before any RDX use. The saved PUSHFQ belongs to ADD64.'}]
    return proof


def recognize_rsi(graph,mode):
    if mode!='rsi_reverse':return {'supported':False,'reason':'different_exit_rsi_layout'}
    invalid=_structure_guard(graph)
    if invalid:return invalid
    attempts={'transport':recognize_transport(graph),'constant':recognize_constant(graph),'frame':recognize_frame(graph),'add':recognize_add(graph)}
    accepted=[p for p in attempts.values() if p['supported']]
    return accepted[0] if len(accepted)==1 else {'supported':False,
        'reason':'ambiguous_exit_rsi_rule' if accepted else 'no_reviewed_exit_rsi_rule','attempts':attempts}


def rsi_specs():
    return {TRANSPORT:{'operation':'transport','operand_bytes':1,'value_bytes':8,'decode':transport_dispatch},
        CONSTANT:{'operation':'constant','operand_bytes':8,'value_bytes':8,'allows_literal_repair':False,'decode':constant_dispatch},
        FRAME:{'operation':'frame','operand_bytes':1,'value_bytes':8,'allows_literal_repair':False,'decode':frame_dispatch},
        ADD:{'operation':'add','operand_bytes':0,'value_bytes':8,'decode':add_dispatch}}
