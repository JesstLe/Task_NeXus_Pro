"""One fixed R10-reverse to RSI-reverse source handoff after Phase35.

The caller proves the saved pointer, original whole-DLL hash, and raw-zero
DIR64 relocation separately. Only graph guards and a pure integer decoder
are provided. No DLL loading, native interpreter or process access occurs.
"""
from copy import deepcopy
import hashlib
import struct

from layout_transport_model import review_layout

M32=(1<<32)-1
M64=(1<<64)-1
IMAGE_BASE=0x180000000
ORIGINAL_SHA256='09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'
RECIPE='exit_r10_reverse_to_rsi_reverse_v1'
PROFILE={
    'root_rva':'0x19868617','recipe':RECIPE,'input_mode':'r10_reverse','mode':'rsi_reverse',
    'instructions':42,'native_bytes':152,
    'signature':'2f41721a0d45e18c1c8d29927409fe735d656b842baa1208ecfd877a048497ab',
    'original_bytes_sha256':'596faa54d7a8de85ea3f2eab4304005d266121aad78f45f980bc602e4c45fb72',
    'locations_sha256':'3000eace87d3769e9a8ccae54ce3215d142641a55e35dce12b4e71151abcec43',
    'blocks':['0x19868617','0x19831cf4','0x197fbb5e','0x19825b9c','0x1981054e','0x19876a7c','0x197f6f2b'],
    'edges':[['0x1986862b','0x19831cf4','direct_jump'],['0x19831d2c','0x197fbb5e','direct_jump'],
             ['0x197fbb61','0x19825b9c','direct_jump'],['0x19825b9e','0x1981054e','direct_jump'],
             ['0x19810571','0x19876a7c','direct_jump'],['0x19876a7f','0x197f6f2b','direct_jump']],
}


def source_contract():
    return {'recipe':RECIPE,'input_mode':'r10_reverse','mode':'rsi_reverse',
        'source_register':'rsi','saved_cursor_register':'rdi','input_saved_cursor_register':'r9',
        'key_register':'r8','target_register':'r11','dispatch_form':'jmp_r11',
        'native_residual_kind':'updated_key','anchor_rva':'0x19831d10',
        'delta_field_rva':'0x19831cfc','delta_field_file_offset':'0x74410fc',
        'source_direction':'reverse','source_read_bias':-4,'source_advance_after_read':0,
        'saved_advance_bytes':8,'dispatch_stack_net_bytes':0,'native_residual_offset_from_F':-8,
        'relocation_type':10,'relocation_raw_hex':'00'*8}


def recognize_switch(graph,input_mode):
    if input_mode!='r10_reverse':return {'supported':False,'reason':'exit_switch_input_mode_mismatch'}
    if graph.get('truncated') or graph.get('pending_frontier') or graph.get('root_rvas')!=[PROFILE['root_rva']]:
        return {'supported':False,'reason':'exit_switch_bound_or_root'}
    blocks=graph.get('blocks',[]);rows=[r for b in blocks for r in b.get('instructions',[])]
    text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
    locations='\n'.join('|'.join((r['rva'],r.get('file_offset',''),r['bytes'])) for r in rows)
    raw=b''.join(bytes.fromhex(r['bytes']) for r in rows)
    if (len(rows)!=PROFILE['instructions'] or len(raw)!=PROFILE['native_bytes'] or
        [b['rva'] for b in blocks]!=PROFILE['blocks'] or
        hashlib.sha256(text.encode()).hexdigest()!=PROFILE['signature'] or
        hashlib.sha256(locations.encode()).hexdigest()!=PROFILE['locations_sha256'] or
        hashlib.sha256(raw).hexdigest()!=PROFILE['original_bytes_sha256']):
        return {'supported':False,'reason':'exit_switch_profile_or_location_mismatch'}
    if [[e['from'],e['to'],e['kind']] for e in graph.get('edges',[])]!=PROFILE['edges']:
        return {'supported':False,'reason':'exit_switch_edges_mismatch'}
    if [b['stop'] for b in blocks]!=['direct_jump']*6+['indirect_jump_unresolved']:
        return {'supported':False,'reason':'exit_switch_terminal_mismatch'}
    for block in blocks:
        rs=block['instructions']
        if not rs or rs[0]['rva']!=block['rva']:return {'supported':False,'reason':'exit_switch_block_entry_mismatch'}
        for r in rs:
            if int(r['va'],16)!=IMAGE_BASE+int(r['rva'],16):return {'supported':False,'reason':'exit_switch_preferred_va_mismatch'}
        for a,b in zip(rs,rs[1:]):
            if int(a['rva'],16)+len(bytes.fromhex(a['bytes']))!=int(b['rva'],16):
                return {'supported':False,'reason':'exit_switch_noncontiguous'}
            if a['mnemonic'].startswith(('j','loop','call')) or a['mnemonic'] in ('ret','retf','iret','iretd','iretq'):
                return {'supported':False,'reason':'internal_block_control_transfer'}
    roles=[('pointer_load','mov','r11, qword ptr [r9]'),('saved_advance','add','r9, 8'),
        ('source_assign','mov','rsi, r11'),('saved_assign','mov','rdi, r9'),
        ('key_assign','mov','r8, rsi'),('delta_load','movabs','r9, 0'),
        ('key_normalize','sub','r8, r9'),('anchor','lea','r11, [rip - 7]'),
        ('word_pointer','sub','rsi, 4'),('word_load','mov','ecx, dword ptr [rsi]'),
        ('word_xor','xor','ecx, r8d'),('word_neg1','neg','ecx'),
        ('word_add','add','ecx, 0x6493121c'),('word_rol','rol','ecx, 1'),('word_neg2','neg','ecx'),
        ('key_save','push','r8'),('key_word_update','xor','dword ptr [rsp], ecx'),('key_restore','pop','r8'),
        ('word_sign','movsxd','rcx, ecx'),('target_add','add','r11, rcx'),('dispatch','jmp','r11')]
    stack=['key_save','key_restore']
    guards=[('r11','pointer_load','source_assign',['pointer_load']),
        ('r9',None,'saved_assign',['saved_advance']),('rdi','saved_assign',None,['saved_assign']),
        ('rsi','source_assign',None,['source_assign','word_pointer']),
        ('r8','key_assign','key_save',['key_assign','key_normalize']),('r8','key_restore',None,['key_restore']),
        ('r9','delta_load','key_normalize',['delta_load']),('r11','anchor',None,['anchor','target_add']),
        ('rcx','word_load',None,['word_load','word_xor','word_neg1','word_add','word_rol','word_neg2','word_sign']),
        ('rsp',None,None,stack)]
    proof=review_layout(graph,'rsi_reverse',RECIPE,roles,guards,
                        ['pointer_load','word_load','key_word_update'],stack)
    if not proof['supported']:return proof
    proof.update(deepcopy(PROFILE));proof.update(source_contract())
    proof.update(original_sha256=ORIGINAL_SHA256,profile_kind='whole_fixed_native_instruction_and_location_signature',
        scratch_kills=[{'family':'rdi','scratch_rva':'0x1986861a','full_kill_rva':'0x19868628',
                        'basis':'MOVSX EDI is replaced by the advanced saved cursor in R9.'},
                       {'family':'r9','scratch_rva':'0x19831cf7','full_kill_rva':'0x19831cfa',
                        'basis':'SUB R9B is replaced by the full MOVABS relocation field.'},
                       {'family':'r11','scratch_rva':'0x19831d04','full_kill_rva':'0x19831d10',
                        'basis':'BTR of the old pointer is replaced by the complete RIP-relative target anchor.'},
                       {'family':'rcx','last_scratch_rva':'0x19831d27','full_kill_rva':'0x19831d29',
                        'basis':'MOV ECX,[RSI] replaces all CH/CL scratch and zeroes high32.'},
                       {'family':'r8','last_scratch_rva':'0x19810567','full_kill_rva':'0x1981056b',
                        'basis':'OR/MOVZX after PUSH R8 cannot change the saved key; POP restores low-DWORD-updated key.'}],
        key_update='Only low32 of PUSH R8 snapshot is XORed; POP preserves high32.',
        flags_semantics='No PUSHFQ/POPFQ or conditional edge; scratch arithmetic flags are not projected.',
        original_source_hash_verification='Caller verifies the whole DLL; graph equality alone does not.',
        required_source_pointer='Saved QWORD must be proved equal to preferred pointer + DIR64_load_delta.',
        limits='One original fixed source handoff. Requires original hash, raw-zero DIR64, pointer proof, flat64/no-wrap and normal completion. No native execution.')
    return proof


def switch_dispatch(recipe,preferred,word):
    if recipe!=RECIPE:raise ValueError('Unknown fixed RSI handoff')
    if type(preferred) is not int or not 0<=preferred<=M64 or type(word) is not int or not 0<=word<=M32:
        raise ValueError('Expected preferred u64 and encoded u32')
    n=(-(word^(preferred&M32))+0x6493121c)&M32
    n=((n<<1)|(n>>31))&M32;n=(-n)&M32
    signed=struct.unpack('<i',struct.pack('<I',n))[0];source=(preferred-4)&M64
    return {**source_contract(),'normalized_key_hex':hex(preferred),'decoded_offset_u32':n,
        'signed_offset':signed,'next_target_rva':hex(0x19831d10+signed),'rolling_key_hex':hex(preferred^n),
        'source_read_preferred_va_hex':hex(source),'source_cursor_preferred_va_hex':hex(source),
        'source_cursor_rva':hex(source-IMAGE_BASE)}
