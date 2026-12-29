"""One fixed R10-forward NAND32 after the Phase38 frontier.

The full graph has 97 original instructions; only the 63-instruction taken
geometry path is enabled. A stored DWORD and a later flags QWORD remain
separate widths. Undefined BSWAP16 scratch is never evaluated.
"""
from copy import deepcopy
import hashlib
import struct

from layout_transport_model import review_layout
from loader_resume_classic_model import _structure_guard
from stack_value_model import selected_candidate

M32=(1<<32)-1
M64=(1<<64)-1
ORIGINAL_SHA256='09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'
RECIPE='logic_r10_nand32_v1'
PROFILE={
    'root_rva':'0x19896371','graph_instructions':97,'graph_native_bytes':342,
    'graph_signature':'7dc238b1a4be4540ca15e2acdc379ad47526ba07011e64a4f14d536682b0eb4d',
    'graph_locations_sha256':'7b1f9e230ffa0fbd05f69b80c0c40ace127626191bc5775640a8307dc7f4d25f',
    'graph_raw_sha256':'cb645e5e37021119093ff30e3a9ce8feb31887b8ecccfe2be30fa400fe39e458',
    'selected_instructions':63,'selected_native_bytes':225,
    'selected_signature':'e8f35c28770630248b11ac6d4317782457e1ccdace64ac1e8404328754c746dd',
    'selected_locations_sha256':'37e993facdd45021cbba47156da20933c06a2a2132d7b6c5f5e401007d065d71',
    'selected_raw_sha256':'d0ffc6ed0a41968a10ca8def77c776d87d4ce6f6367e336fabb880258db7a2ac',
    'blocks':['0x19896371','0x198b5e29','0x19854cec','0x198916c7','0x198c3416','0x19863f29',
              '0x198c341c','0x198793cc','0x19888705','0x1988c0a8'],
    'selected_blocks':['0x19896371','0x198b5e29','0x19854cec','0x198916c7','0x198c3416','0x19863f29'],
    'edges':[['0x198963e0','0x198b5e29','direct_jump'],['0x198b5e70','0x19854cec','direct_jump'],
             ['0x19854cec','0x198916c7','direct_jump'],['0x198916d6','0x198c3416','direct_jump'],
             ['0x198c3416','0x19863f29','direct_jump'],['0x198c3416','0x198c341c','conditional_fallthrough'],
             ['0x198c3457','0x198793cc','direct_jump'],['0x198793e8','0x19888705','direct_jump'],
             ['0x19888706','0x1988c0a8','direct_jump'],['0x1988c0b1','0x19863f29','direct_jump']],
}


def _signature(rows):
    raw=b''.join(bytes.fromhex(r['bytes']) for r in rows)
    text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
    locations='\n'.join('|'.join((r['rva'],r.get('file_offset',''),r['bytes'])) for r in rows)
    return (len(rows),len(raw),hashlib.sha256(text.encode()).hexdigest(),
            hashlib.sha256(locations.encode()).hexdigest(),hashlib.sha256(raw).hexdigest())


def nand32_dispatch(key,word,target):
    """Exact XOR/NEG/DEC/NEG/NOT chain, each step modulo2^32."""
    if type(key) is not int or not 0<=key<=M64 or type(word) is not int or not 0<=word<=M32 or type(target) is not int:
        raise ValueError('Expected u64 rolling key, u32 encoded DWORD and integer target RVA')
    n=word^(key&M32)
    n=(-n)&M32
    n=(n-1)&M32
    n=(-n)&M32
    n=(~n)&M32
    signed=struct.unpack('<i',struct.pack('<I',n))[0]
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


def recognize_nand32(graph,mode):
    if mode!='r10_forward':return {'supported':False,'reason':'different_logic_nand32_layout'}
    if graph.get('truncated') or graph.get('pending_frontier') or graph.get('root_rvas')!=[PROFILE['root_rva']]:
        return {'supported':False,'reason':'logic_nand32_bound_or_root'}
    invalid=_structure_guard(graph)
    if invalid:return invalid
    blocks=graph['blocks'];rows=[r for b in blocks for r in b['instructions']]
    if (_signature(rows)!=(PROFILE['graph_instructions'],PROFILE['graph_native_bytes'],PROFILE['graph_signature'],
                            PROFILE['graph_locations_sha256'],PROFILE['graph_raw_sha256']) or
            [b['rva'] for b in blocks]!=PROFILE['blocks']):
        return {'supported':False,'reason':'logic_nand32_graph_profile_or_location_mismatch'}
    if ([[e['from'],e['to'],e['kind']] for e in graph.get('edges',[])]!=PROFILE['edges'] or
            [b['stop'] for b in blocks]!=['direct_jump']*5+['return_target_unresolved']+['direct_jump']*4):
        return {'supported':False,'reason':'logic_nand32_graph_edges_or_terminal_mismatch'}
    for block in blocks:
        for r in block['instructions']:
            if int(r['va'],16)!=0x180000000+int(r['rva'],16):return {'supported':False,'reason':'logic_nand32_preferred_va_mismatch'}
        for a,b in zip(block['instructions'],block['instructions'][1:]):
            if int(a['rva'],16)+len(bytes.fromhex(a['bytes']))!=int(b['rva'],16):
                return {'supported':False,'reason':'logic_nand32_noncontiguous'}
    selected,reason=selected_candidate(graph,1)
    if reason:return {'supported':False,'reason':'logic_nand32_taken_path_not_reviewed','path_reason':reason}
    chosen=[r for b in selected['blocks'] for r in b['instructions']]
    if (_signature(chosen)!=(PROFILE['selected_instructions'],PROFILE['selected_native_bytes'],PROFILE['selected_signature'],
                              PROFILE['selected_locations_sha256'],PROFILE['selected_raw_sha256']) or
            [b['rva'] for b in selected['blocks']]!=PROFILE['selected_blocks']):
        return {'supported':False,'reason':'logic_nand32_selected_profile_mismatch'}
    roles=[('left_load','mov','r8d, dword ptr [r9]'),('right_load','mov','esi, dword ptr [r9 + 4]'),
        ('saved_reserve','sub','r9, 4'),('left_not','not','r8d'),('right_not','not','esi'),
        ('value_logic','or','r8d, esi'),('result_store','mov','dword ptr [r9 + 8], r8d'),
        ('scratch_copy16','mov','r8w, r9w'),('scratch_copy64','movsx','r8, r14w'),('undefined_bswap','bswap','r8w'),
        ('flags_save','pushfq',''),('scratch_rcr','rcr','r8w, 6'),('scratch_inc','inc','r8b'),
        ('flags_store','pop','qword ptr [r9]'),('word_load','mov','r8d, dword ptr [r10]'),
        ('word_pointer','add','r10, 4'),('word_xor','xor','r8d, r11d'),('word_neg1','neg','r8d'),
        ('word_dec','dec','r8d'),('word_neg2','neg','r8d'),('word_not','not','r8d'),
        ('key_save','push','r11'),('key_word_update','xor','dword ptr [rsp], r8d'),('key_restore','pop','r11'),
        ('word_sign','movsxd','r8, r8d'),('target_add','add','rdi, r8'),
        ('frame_limit','lea','r8, [rsp + 0x140]'),('stack_compare','cmp','r9, r8'),
        ('guard_ja','ja','0x19863f29'),('dispatch_push','push','rdi'),('dispatch','ret','')]
    stack=['flags_save','flags_store','key_save','key_restore','dispatch_push','dispatch']
    guards=[('r9',None,None,['saved_reserve']),('r10',None,None,['word_pointer']),('rdi',None,None,['target_add']),
        ('r11',None,'key_save',[]),('r11','key_restore',None,['key_restore']),
        ('r8','left_load','result_store',['left_load','left_not','value_logic']),('rsi','right_load','value_logic',['right_load','right_not']),
        ('r8','word_load','target_add',['word_load','word_xor','word_neg1','word_dec','word_neg2','word_not','word_sign']),
        ('r8','frame_limit','guard_ja',['frame_limit']),('rsp',None,None,stack)]
    proof=review_layout(graph,mode,RECIPE,roles,guards,
        ['left_load','right_load','result_store','flags_store','word_load','key_word_update'],stack,
        selected=selected,flags_pairs=(('value_logic','flags_save'),))
    if not proof['supported']:return proof
    points=proof['checkpoints']
    proof.update(mode=mode,dispatch_form='push_rdi_ret',source_register='r10',saved_cursor_register='r9',
        key_register='r11',target_register='rdi',operand_bytes=0,value_bytes=4,saved_adjust_bytes=-4,
        source_advance_bytes=4,requires_taken_branch_proof=True,original_sha256=ORIGINAL_SHA256,
        profile=deepcopy(PROFILE),profile_kind='whole_original_graph_and_selected_path_signature',
        flags_effect='OR of NOT32(left) and NOT32(right) produces NAND32 flags. No flag writer lies between that OR and PUSHFQ; undefined BSWAP16 does not modify flags. Later RCR/INC cannot change the saved word.',
        value_effect='Read two DWORDs at old saved/saved+4, reserve four bytes, write DWORD result at new+8 and flags QWORD at new. Unknown adjacent bytes are not widened to zero.',
        undefined_scratch_results=[{'instruction':points['undefined_bswap']['instruction'],
            'destination_result':'undefined; never evaluated','written_register':'r8w',
            'stored_dword_precedes_undefined_result':points['result_store']['instruction'],
            'flags_saved_before_partial_scratch_uses':points['flags_save']['instruction'],
            'partial_scratch_uses':[points['scratch_rcr']['instruction'],points['scratch_inc']['instruction']],
            'full_r8_kill':points['word_load']['instruction'],
            'basis':'BSWAP R8W is register-only and flags-neutral. PUSHFQ captures the earlier OR32 flags. RCR/INC use only dead scratch after that snapshot; POP stores the independent snapshot and MOV R8D,[R10] replaces the full scratch family before decoding.'}],
        repair_profile={'supported':False,'reason':'The false geometry arm is not reviewed; stop before committing it.'},
        limits='One original NAND32 profile with exact widths and taken geometry. Caller verifies original DLL/hash closure. No undefined scratch value, false-arm repair, native execution or gameplay interpretation.')
    return proof


def nand_specs():
    return {RECIPE:{'operation':'nand32','operand_bytes':0,'value_bytes':4,'saved_adjust_bytes':-4,
        'allows_literal_repair':False,'decode':nand32_dispatch}}
