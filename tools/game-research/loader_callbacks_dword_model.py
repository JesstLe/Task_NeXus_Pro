"""Fixed R10-forward DWORD frame push after the Phase36 frontier.

Only the complete original graph at 0x198aec5e is accepted. Its selected
taken path has 65 instructions; 34 other graph instructions belong to an
unreviewed false arm. Values move in four-byte units, selectors in one byte,
and native key/target stack snapshots remain eight bytes.
"""
from copy import deepcopy
import hashlib
import json

from layout_transport_model import review_layout
from loader_resume_classic_model import _structure_guard
from stack_value_model import selected_candidate

M8=(1<<8)-1
M32=(1<<32)-1
M64=(1<<64)-1
ORIGINAL_SHA256='09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'
RECIPE='callbacks_r10_frame_dword_v1'
PROFILE={
    'root_rva':'0x198aec5e','graph_instructions':99,'graph_native_bytes':341,
    'graph_signature':'ca932112e66da7b3790d86d6ad842bc4112439b51b8b7a85bdf93cca243429ae',
    'graph_raw_sha256':'e00899d421cc08adce4fcac77746cfed34832ed9b9c56bfc223c62b5d26be8c9',
    'graph_locations_sha256':'c0de8e28b628d8e4b450914da495c325db814424989964a45ce0b8f87f73a633',
    'graph_shape_sha256':'2b1e3c0b8d6f667f831956f0d40e5b7624c5d24dff6a7f213ffc75e2459d3594',
    'selected_instructions':65,'selected_native_bytes':224,
    'selected_signature':'5988747a779a3e59df925df4a14b9e036d725dc8462f900e71025ff002fa4525',
    'selected_raw_sha256':'f8f7e4a8db7fbeba0ba340febec1e00493ccfc31e402412f52661bfef1e1bac3',
    'selected_locations_sha256':'dd38eea5307e345fbe7925795237515bd2826a125ec2ca86015474134107a310',
    'selected_blocks':['0x198aec5e','0x19861131','0x198da0f3','0x198989bf',
                       '0x19859c43','0x198916c7','0x198c3416','0x19863f29'],
}


def _signature(rows):
    text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
    locations='\n'.join('|'.join((r['rva'],r.get('file_offset',''),r['bytes'])) for r in rows)
    raw=b''.join(bytes.fromhex(r['bytes']) for r in rows)
    return len(rows),len(raw),hashlib.sha256(text.encode()).hexdigest(),hashlib.sha256(raw).hexdigest(),hashlib.sha256(locations.encode()).hexdigest()


def frame_dword_dispatch(key,operand,word,target):
    """Decode BYTE selector and DWORD delta; no value or native evaluation."""
    if (type(key) is not int or not 0<=key<=M64 or type(operand) is not int or not 0<=operand<=M8 or
        type(word) is not int or not 0<=word<=M32 or type(target) is not int):
        raise ValueError('Expected u64 key, u8 selector operand, u32 encoded word and integer RVA')
    slot=((operand^(key&M8))+1)&M8
    slot=(-slot)&M8
    slot=(slot+0x65)&M8
    slot=(~slot)&M8
    slot=((slot<<1)|(slot>>7))&M8
    slot=(slot-0xb0)&M8
    intermediate=key^slot
    n=((word^(intermediate&M32))+1)&M32
    n=int.from_bytes(n.to_bytes(4,'little'),'big')
    n=((n>>1)|(n<<31))&M32
    n=(n+0x03c9638b)&M32
    n=int.from_bytes(n.to_bytes(4,'little'),'big')
    signed=n if n<1<<31 else n-(1<<32)
    return {'frame_offset_bytes':slot,'key_after_operand_hex':hex(intermediate),
        'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),
        'rolling_key_hex':hex(intermediate^n)}


def recognize_dword_frame(graph,mode):
    """Review only the original four-byte frame push and its taken geometry."""
    if mode!='r10_forward':return {'supported':False,'reason':'different_callbacks_dword_layout'}
    invalid=_structure_guard(graph)
    if invalid:return invalid
    if graph.get('pending_frontier') or graph.get('root_rvas')!=[PROFILE['root_rva']]:
        return {'supported':False,'reason':'callbacks_dword_bound_or_root'}
    all_rows=[r for b in graph.get('blocks',[]) for r in b.get('instructions',[])]
    expected=(PROFILE['graph_instructions'],PROFILE['graph_native_bytes'],PROFILE['graph_signature'],
              PROFILE['graph_raw_sha256'],PROFILE['graph_locations_sha256'])
    if _signature(all_rows)!=expected:return {'supported':False,'reason':'callbacks_dword_profile_or_location_mismatch'}
    shape={'blocks':[[b['rva'],b['stop']] for b in graph['blocks']],
           'edges':[[e['from'],e['to'],e['kind']] for e in graph.get('edges',[])]}
    if hashlib.sha256(json.dumps(shape,separators=(',',':')).encode()).hexdigest()!=PROFILE['graph_shape_sha256']:
        return {'supported':False,'reason':'callbacks_dword_graph_edges_mismatch'}
    for block in graph['blocks']:
        for row in block['instructions']:
            if int(row['va'],16)!=0x180000000+int(row['rva'],16):
                return {'supported':False,'reason':'callbacks_dword_preferred_va_mismatch'}
        for a,b in zip(block['instructions'],block['instructions'][1:]):
            if int(a['rva'],16)+len(bytes.fromhex(a['bytes']))!=int(b['rva'],16):
                return {'supported':False,'reason':'callbacks_dword_noncontiguous'}
    selected,reason=selected_candidate(graph,1)
    if reason:return {'supported':False,'reason':'callbacks_dword_path_not_reviewed','path_reason':reason}
    rows=[r for b in selected['blocks'] for r in b['instructions']]
    expected=(PROFILE['selected_instructions'],PROFILE['selected_native_bytes'],PROFILE['selected_signature'],
              PROFILE['selected_raw_sha256'],PROFILE['selected_locations_sha256'])
    if _signature(rows)!=expected or [b['rva'] for b in selected['blocks']]!=PROFILE['selected_blocks']:
        return {'supported':False,'reason':'callbacks_dword_selected_profile_mismatch'}
    if selected['branches']!=[{'rva':'0x198c3416','taken':'0x19863f29','unselected':'0x198c341c'}]:
        return {'supported':False,'reason':'callbacks_dword_geometry_edge_mismatch'}
    roles=[
        ('operand_load','movzx','r8d, byte ptr [r10]'),('operand_pointer','add','r10, 1'),
        ('operand_xor','xor','r8b, r11b'),('operand_inc','inc','r8b'),('operand_neg','neg','r8b'),
        ('operand_add','add','r8b, 0x65'),('operand_not','not','r8b'),('operand_rol','rol','r8b, 1'),
        ('operand_sub','sub','r8b, 0xb0'),('key_byte_update','xor','r11b, r8b'),
        ('frame_load','mov','eax, dword ptr [rsp + r8]'),('saved_reserve','sub','r9, 4'),
        ('value_store','mov','dword ptr [r9], eax'),('word_load','mov','edx, dword ptr [r10]'),
        ('word_pointer','add','r10, 4'),('word_xor','xor','edx, r11d'),('word_inc','inc','edx'),
        ('word_swap1','bswap','edx'),('word_ror','ror','edx, 1'),('word_add','add','edx, 0x3c9638b'),
        ('word_swap2','bswap','edx'),('key_save','push','r11'),('key_word_update','xor','dword ptr [rsp], edx'),
        ('key_restore','pop','r11'),('word_sign','movsxd','rdx, edx'),('target_add','add','rdi, rdx'),
        ('frame_limit','lea','r8, [rsp + 0x140]'),('stack_compare','cmp','r9, r8'),
        ('guard_ja','ja','0x19863f29'),('dispatch_push','push','rdi'),('dispatch','ret',''),
    ]
    stack=['key_save','key_restore','dispatch_push','dispatch']
    guards=[('r9',None,None,['saved_reserve']),('r10',None,None,['operand_pointer','word_pointer']),
        ('rdi',None,None,['target_add']),('rsp',None,None,stack),
        ('r11',None,'key_save',['key_byte_update']),('r11','key_restore',None,['key_restore']),
        ('r8','operand_load','frame_load',[k for k,_,_ in roles if k.startswith('operand_') and k!='operand_pointer']),
        ('rax','frame_load','value_store',['frame_load']),
        ('rdx','word_load','target_add',[k for k,_,_ in roles if k.startswith('word_') and k!='word_pointer']),
        ('r8','frame_limit','stack_compare',['frame_limit'])]
    proof=review_layout(graph,mode,RECIPE,roles,guards,
        ['operand_load','frame_load','value_store','word_load','key_word_update'],stack,selected=selected)
    if not proof['supported']:return proof
    points=proof['checkpoints']
    if (points['frame_load']['instruction']['bytes'],points['value_store']['instruction']['bytes'],
        points['saved_reserve']['instruction']['bytes'])!=('428b0404','418901','4981e904000000'):
        return {'supported':False,'reason':'callbacks_dword_width_encoding_mismatch'}
    proof.update(mode=mode,dispatch_form='push_rdi_ret',operand_bytes=1,value_bytes=4,
        source_register='r10',saved_cursor_register='r9',key_register='r11',target_register='rdi',
        saved_adjust_bytes=-4,source_advance_bytes=5,requires_taken_branch_proof=True,
        original_sha256=ORIGINAL_SHA256,profile=deepcopy(PROFILE),
        profile_kind='whole_original_graph_and_selected_path_signature',
        operand_effect='Only decoded low8 changes R11B; zero-extended R8D makes frame selector range0..255.',
        value_effect='Read exactly4B from frame+selector, reserve4B at saved−4 and store exactly4B; adjacent represented bytes retain their old values.',
        key_effect='BYTE XOR updates only low8; PUSH R11 / XOR DWORD [RSP],EDX / POP R11 updates only low32 and preserves high32.',
        flags_effect='No value PUSHFQ/POPFQ. Geometry JA uses the last CMP R9,R8, not the earlier scratch CMP DX,R8W; the intervening direct JMP preserves CF/ZF.',
        scratch_kills=[{'family':'rax','full_kill':points['frame_load']['instruction'],
                        'basis':'MOV EAX replaces prior AL/AH/AX conditional scratch and zero-extends high32 before the 4B store.'},
                       {'family':'rdx','full_kill':points['word_load']['instruction'],
                        'basis':'MOV EDX replaces all earlier BTR/MOVSX/shift scratch before the decoder.'},
                       {'family':'r11','full_kill':points['key_restore']['instruction'],
                        'basis':'All native R11 scratch occurs after PUSH; POP restores the independent low-DWORD-updated key snapshot.'}],
        repair_profile={'supported':False,'reason':'The false geometry arm is not reviewed; stop before committing it.'},
        dispatch_stack_effect={'net_rsp_adjust_bytes':0,'final_frame_minus_8':'runtime target address',
                               'basis':'Final PUSH RDI/RET replaces the preceding saved-key residual with target.'},
        limits='One fixed original four-byte frame push under separately proved taken JA. No QWORD widening, native execution, false-arm repair or gameplay interpretation.')
    return proof


def dword_specs():
    return {RECIPE:{'operation':'frame','operand_bytes':1,'value_bytes':4,
        'allows_literal_repair':False,'decode':frame_dword_dispatch}}
