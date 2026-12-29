"""One complete RSI ADD64 variant after the frozen Phase37 frontier.

This original profile has MOVSX RDX,CX scratch and no BSR DX,BP. The old
recognizer remains unchanged. Only its byte-identical arithmetic decoder is
reused; flags are saved from ADD64, not from the later scratch operations.
No DLL execution, native interpreter or process-memory access occurs.
"""
from copy import deepcopy
import hashlib

from layout_transport_model import review_layout
from loader_exit_rsi_model import add_dispatch

ORIGINAL_SHA256='09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'
RECIPE='stream_rsi_add64_v1'
PROFILE={
    'root_rva':'0x198569b3','instructions':39,'native_bytes':122,
    'signature':'31733201a5df4a26883b108a111ba8a6b0b510ccd23f4e87ae310a049b622624',
    'original_bytes_sha256':'17e2925e317a68f46b6c3aed47767e542b25e279bc9f7ed276d7d2fc835087a6',
    'locations_sha256':'4dda55ff8afc00fc4f0ab88078cc492c779eba30fae1a69ae618dfe7fc169a75',
    'blocks':['0x198569b3','0x197d1544','0x197d51e8','0x19819c9d'],
    'edges':[['0x198569db','0x197d1544','direct_jump'],['0x197d1546','0x197d51e8','direct_jump'],
             ['0x197d5226','0x19819c9d','direct_jump']],
}


def _profile_guard(graph):
    if graph.get('truncated') or graph.get('pending_frontier') or graph.get('root_rvas')!=[PROFILE['root_rva']]:
        return {'supported':False,'reason':'stream_rsi_add_bound_or_root'}
    blocks=graph.get('blocks',[]);rows=[r for b in blocks for r in b.get('instructions',[])]
    encoded=b''.join(bytes.fromhex(r['bytes']) for r in rows)
    text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
    locations='\n'.join('|'.join((r['rva'],r.get('file_offset',''),r['bytes'])) for r in rows)
    if (len(rows)!=PROFILE['instructions'] or len(encoded)!=PROFILE['native_bytes'] or
            [b['rva'] for b in blocks]!=PROFILE['blocks'] or
            hashlib.sha256(encoded).hexdigest()!=PROFILE['original_bytes_sha256'] or
            hashlib.sha256(text.encode()).hexdigest()!=PROFILE['signature'] or
            hashlib.sha256(locations.encode()).hexdigest()!=PROFILE['locations_sha256']):
        return {'supported':False,'reason':'stream_rsi_add_profile_or_location_mismatch'}
    if [[e['from'],e['to'],e['kind']] for e in graph.get('edges',[])]!=PROFILE['edges']:
        return {'supported':False,'reason':'stream_rsi_add_edges_mismatch'}
    if [b['stop'] for b in blocks]!=['direct_jump']*3+['indirect_jump_unresolved']:
        return {'supported':False,'reason':'stream_rsi_add_terminal_mismatch'}
    for block in blocks:
        rs=block['instructions']
        if not rs or rs[0]['rva']!=block['rva']:return {'supported':False,'reason':'stream_rsi_add_block_entry_mismatch'}
        for r in rs:
            if int(r['va'],16)!=0x180000000+int(r['rva'],16):return {'supported':False,'reason':'stream_rsi_add_preferred_va_mismatch'}
        for a,b in zip(rs,rs[1:]):
            if int(a['rva'],16)+len(bytes.fromhex(a['bytes']))!=int(b['rva'],16):
                return {'supported':False,'reason':'stream_rsi_add_noncontiguous'}
            if a['mnemonic'].startswith(('j','loop','call')) or a['mnemonic'] in ('ret','retf','iret','iretd','iretq'):
                return {'supported':False,'reason':'internal_block_control_transfer'}
    return None


def recognize_rsi_add(graph,mode):
    if mode!='rsi_reverse':return {'supported':False,'reason':'different_stream_rsi_add_layout'}
    invalid=_profile_guard(graph)
    if invalid:return invalid
    roles=[('left_load','mov','rax, qword ptr [rdi]'),('right_load','mov','rbp, qword ptr [rdi + 8]'),
        ('value_add','add','rax, rbp'),('scratch_copy','movsx','rdx, cx'),
        ('result_store','mov','qword ptr [rdi + 8], rax'),('flags_save','pushfq',''),
        ('flags_store','pop','qword ptr [rdi]'),('word_pointer','sub','rsi, 4'),
        ('word_load','mov','edx, dword ptr [rsi]'),('word_xor','xor','edx, r8d'),
        ('word_swap','bswap','edx'),('word_inc','inc','edx'),('word_ror1','ror','edx, 3'),
        ('word_add','add','edx, 0x16dd51ef'),('word_ror2','ror','edx, 2'),
        ('key_save','push','r8'),('key_word_update','xor','dword ptr [rsp], edx'),('key_restore','pop','r8'),
        ('word_sign','movsxd','rdx, edx'),('target_add','add','r11, rdx'),('dispatch','jmp','r11')]
    stack=['flags_save','flags_store','key_save','key_restore']
    guards=[('rdi',None,None,[]),('rsi',None,None,['word_pointer']),('r8',None,'key_save',[]),
        ('r8','key_restore',None,['key_restore']),('r11',None,None,['target_add']),
        ('rax','left_load','result_store',['left_load','value_add']),('rbp','right_load','value_add',['right_load']),
        ('rdx','word_load','target_add',['word_load','word_xor','word_swap','word_inc','word_ror1','word_add','word_ror2','word_sign']),
        ('rsp',None,None,stack)]
    proof=review_layout(graph,mode,RECIPE,roles,guards,
        ['left_load','right_load','result_store','flags_store','word_load','key_word_update'],stack,
        flags_pairs=(('value_add','flags_save'),))
    if not proof['supported']:return proof
    points=proof['checkpoints']
    proof.update(mode=mode,dispatch_form='jmp_r11',source_register='rsi',saved_cursor_register='rdi',
        key_register='r8',target_register='r11',operand_bytes=0,value_bytes=8,saved_adjust_bytes=0,
        source_advance_bytes=-4,original_sha256=ORIGINAL_SHA256,profile=deepcopy(PROFILE),
        profile_kind='whole_fixed_native_instruction_and_location_signature',
        reused_decoder_interface={'helper':'loader_exit_rsi_model.add_dispatch',
            'basis':'Exact raw sequence XOR EDX,R8D; BSWAP EDX; INC EDX; ROR EDX,3; ADD EDX,0x16dd51ef; ROR EDX,2; low-DWORD stack XOR; MOVSXD RDX,EDX. The caller supplies the current R11 target RVA.'},
        scratch_review={'instruction':points['scratch_copy']['instruction'],
            'result_evaluated':False,'full_overwrite':points['word_load']['instruction'],
            'arithmetic_flags_saved_before_scratch_OR_ADC':True,
            'basis':'MOVSX RDX,CX does not modify flags. The intervening result MOV also leaves ADD64 flags unchanged through PUSHFQ. Later OR DX/ADC DL scratch has no memory/control sink before MOV EDX,[RSI] completely replaces RDX.'},
        key_snapshot_review={'saved':points['key_save']['instruction'],'updated':points['key_word_update']['instruction'],
            'restored':points['key_restore']['instruction'],
            'basis':'ROL/BTR R8W after PUSH modify only scratch R8; XOR DWORD[RSP] updates saved low32, and POP preserves saved high32.'},
        requires_taken_branch_proof=False,
        repair_profile={'supported':False,'reason':'This exact direct chain has no geometry branch or frame repair.'},
        limits='One original 39-instruction ADD64 variant. Full raw/locations/edges and value/key/address/flags guards are required; caller verifies original DLL/hash closure. No old BSR checkpoint is weakened and no native scratch state is evaluated.')
    return proof


def rsi_add_specs():
    return {RECIPE:{'operation':'add','operand_bytes':0,'value_bytes':8,
        'allows_literal_repair':False,'decode':add_dispatch}}
