"""Fixed R10-forward DWORD frame push after the Phase37 frontier.

Only the complete original graph at 0x198b9ba6 is accepted. Its selected
taken path has 68 instructions; 34 other graph instructions belong to an
unreviewed false arm. Values move in four-byte units, selectors in one byte,
and native key/target stack snapshots remain eight bytes.
"""
from copy import deepcopy
import hashlib
import json

from layout_transport_model import review_layout
from loader_resume_classic_model import _structure_guard
from stack_value_model import selected_candidate
from loader_callbacks_dword_model import frame_dword_dispatch

M8=(1<<8)-1
M32=(1<<32)-1
M64=(1<<64)-1
ORIGINAL_SHA256='09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'
RECIPE='stream_r10_frame_dword_v1'
PROFILE={
    'root_rva':'0x198b9ba6','graph_instructions':102,'graph_native_bytes':362,
    'graph_signature':'cbefc17df40ab96109c67088e96d1570a926af25513cddf9e026c41c75b54fee',
    'graph_raw_sha256':'4c0d98e8514d1f66aa2d5ddcdf93cb96d6e9ce491468f78f813cc8be62496b6f',
    'graph_locations_sha256':'8d5893bfb4328eb7a2058331d1e2adbb88ab2f53405a1964bc1adb8da8718a89',
    'graph_shape_sha256':'1a0938a0908fe5691d6cf1b755cdcefac3e0a4f5cf46c042b087119093a5278f',
    'selected_instructions':68,'selected_native_bytes':245,
    'selected_signature':'d3cf2eba2f6e4403ea7cf25351d7c63db69f783b9e7a176fefedd3b4320454d5',
    'selected_raw_sha256':'18b05426632d55a434b95f3734bf971ba6d6465812011f1d210264a0b7510e06',
    'selected_locations_sha256':'a5b7bd4ea0c8ce05022cf8752ec17882c9592d804413bb71f67df1d46823e40b',
    'selected_blocks':['0x198b9ba6','0x197d4490','0x198741a3','0x19805000',
                       '0x198916c7','0x198c3416','0x19863f29'],
}


def _signature(rows):
    text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
    locations='\n'.join('|'.join((r['rva'],r.get('file_offset',''),r['bytes'])) for r in rows)
    raw=b''.join(bytes.fromhex(r['bytes']) for r in rows)
    return len(rows),len(raw),hashlib.sha256(text.encode()).hexdigest(),hashlib.sha256(raw).hexdigest(),hashlib.sha256(locations.encode()).hexdigest()


def recognize_dword_frame(graph,mode):
    """Review only the original four-byte frame push and its taken geometry."""
    if mode!='r10_forward':return {'supported':False,'reason':'different_stream_dword_layout'}
    invalid=_structure_guard(graph)
    if invalid:return invalid
    if graph.get('pending_frontier') or graph.get('root_rvas')!=[PROFILE['root_rva']]:
        return {'supported':False,'reason':'stream_dword_bound_or_root'}
    all_rows=[r for b in graph.get('blocks',[]) for r in b.get('instructions',[])]
    expected=(PROFILE['graph_instructions'],PROFILE['graph_native_bytes'],PROFILE['graph_signature'],
              PROFILE['graph_raw_sha256'],PROFILE['graph_locations_sha256'])
    if _signature(all_rows)!=expected:return {'supported':False,'reason':'stream_dword_profile_or_location_mismatch'}
    shape={'blocks':[[b['rva'],b['stop']] for b in graph['blocks']],
           'edges':[[e['from'],e['to'],e['kind']] for e in graph.get('edges',[])]}
    if hashlib.sha256(json.dumps(shape,separators=(',',':')).encode()).hexdigest()!=PROFILE['graph_shape_sha256']:
        return {'supported':False,'reason':'stream_dword_graph_edges_mismatch'}
    for block in graph['blocks']:
        for row in block['instructions']:
            if int(row['va'],16)!=0x180000000+int(row['rva'],16):
                return {'supported':False,'reason':'stream_dword_preferred_va_mismatch'}
        for a,b in zip(block['instructions'],block['instructions'][1:]):
            if int(a['rva'],16)+len(bytes.fromhex(a['bytes']))!=int(b['rva'],16):
                return {'supported':False,'reason':'stream_dword_noncontiguous'}
    selected,reason=selected_candidate(graph,1)
    if reason:return {'supported':False,'reason':'stream_dword_path_not_reviewed','path_reason':reason}
    rows=[r for b in selected['blocks'] for r in b['instructions']]
    expected=(PROFILE['selected_instructions'],PROFILE['selected_native_bytes'],PROFILE['selected_signature'],
              PROFILE['selected_raw_sha256'],PROFILE['selected_locations_sha256'])
    if _signature(rows)!=expected or [b['rva'] for b in selected['blocks']]!=PROFILE['selected_blocks']:
        return {'supported':False,'reason':'stream_dword_selected_profile_mismatch'}
    if selected['branches']!=[{'rva':'0x198c3416','taken':'0x19863f29','unselected':'0x198c341c'}]:
        return {'supported':False,'reason':'stream_dword_geometry_edge_mismatch'}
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
    decoder_roles={
        'operand_load':'450fb602','operand_xor':'4532c3','operand_inc':'41fec0',
        'operand_neg':'41f6d8','operand_add':'4180c065','operand_not':'41f6d0',
        'operand_rol':'41d0c0','operand_sub':'4180e8b0','key_byte_update':'4532d8',
        'word_load':'418b12','word_xor':'4133d3','word_inc':'ffc2','word_swap1':'0fca',
        'word_ror':'d1ca','word_add':'81c28b63c903','word_swap2':'0fca',
        'key_save':'4153','key_word_update':'311424','key_restore':'415b',
        'word_sign':'4863d2','target_add':'4803fa'}
    if any(proof['checkpoints'][label]['instruction']['bytes']!=code for label,code in decoder_roles.items()):
        return {'supported':False,'reason':'stream_dword_reused_decoder_encoding_mismatch'}
    points=proof['checkpoints']
    if (points['frame_load']['instruction']['bytes'],points['value_store']['instruction']['bytes'],
        points['saved_reserve']['instruction']['bytes'])!=('428b0404','418901','4981e904000000'):
        return {'supported':False,'reason':'stream_dword_width_encoding_mismatch'}
    proof.update(mode=mode,dispatch_form='push_rdi_ret',operand_bytes=1,value_bytes=4,
        source_register='r10',saved_cursor_register='r9',key_register='r11',target_register='rdi',
        saved_adjust_bytes=-4,source_advance_bytes=5,requires_taken_branch_proof=True,
        original_sha256=ORIGINAL_SHA256,profile=deepcopy(PROFILE),
        reused_decoder_dependencies=[{'path':'tools/game-research/loader_callbacks_dword_model.py','sha256':'ea805a1334f5afc66eff679de61be31e265e34fd26da748f0e396ed141b6f415','symbols':['frame_dword_dispatch']}],
        reused_decoder_encoding_checks=decoder_roles,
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
