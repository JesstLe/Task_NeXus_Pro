"""One complete RSI ADD64 variant prepared after the Phase38 frontier.

This profile has MOVSX RDX,R8W and NOT DL before PUSHFQ, then CWD scratch. The old
recognizer remains unchanged. Only its byte-identical arithmetic decoder is
reused; flags are saved from ADD64, not from the later scratch operations.
No DLL execution, native interpreter or process-memory access occurs.
"""
from copy import deepcopy
import hashlib

from layout_transport_model import review_layout
from loader_exit_rsi_model import add_dispatch

ORIGINAL_SHA256='09efcc712628f70636ac22fc23f84844a1ca2ca6a510d3344e39dd4c71b872c0'
RECIPE='logic_rsi_add64_v1'
PROFILE={'root_rva': '0x1987678a', 'instructions': 45, 'native_bytes': 140, 'signature': '5840538d3dbaf8ae1f8b8a6b335bc56eeb2c5492c2f00c22c659ed699e9ebfb9', 'original_bytes_sha256': 'd64f05362e2ff01007e3708dc6dc5f63495c0f007c21cd3294d0e9ce5e4fef7d', 'locations_sha256': 'b883b3cf04e64294497cbd6f1d4c98da8a029d8d4d8d66d97a1a2c701fff98b0', 'blocks': ['0x1987678a', '0x198cc8b6', '0x198acea5', '0x197c0334', '0x1985615c'], 'edges': [['0x198767d1', '0x198cc8b6', 'direct_jump'], ['0x198cc8b8', '0x198acea5', 'direct_jump'], ['0x198acecb', '0x197c0334', 'direct_jump'], ['0x197c033a', '0x1985615c', 'direct_jump']]}


def _profile_guard(graph):
    if graph.get('truncated') or graph.get('pending_frontier') or graph.get('root_rvas')!=[PROFILE['root_rva']]:
        return {'supported':False,'reason':'logic_rsi_add_bound_or_root'}
    blocks=graph.get('blocks',[]);rows=[r for b in blocks for r in b.get('instructions',[])]
    encoded=b''.join(bytes.fromhex(r['bytes']) for r in rows)
    text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
    locations='\n'.join('|'.join((r['rva'],r.get('file_offset',''),r['bytes'])) for r in rows)
    if (len(rows)!=PROFILE['instructions'] or len(encoded)!=PROFILE['native_bytes'] or
            [b['rva'] for b in blocks]!=PROFILE['blocks'] or
            hashlib.sha256(encoded).hexdigest()!=PROFILE['original_bytes_sha256'] or
            hashlib.sha256(text.encode()).hexdigest()!=PROFILE['signature'] or
            hashlib.sha256(locations.encode()).hexdigest()!=PROFILE['locations_sha256']):
        return {'supported':False,'reason':'logic_rsi_add_profile_or_location_mismatch'}
    if [[e['from'],e['to'],e['kind']] for e in graph.get('edges',[])]!=PROFILE['edges']:
        return {'supported':False,'reason':'logic_rsi_add_edges_mismatch'}
    if [b['stop'] for b in blocks]!=['direct_jump']*4+['indirect_jump_unresolved']:
        return {'supported':False,'reason':'logic_rsi_add_terminal_mismatch'}
    for block in blocks:
        rs=block['instructions']
        if not rs or rs[0]['rva']!=block['rva']:return {'supported':False,'reason':'logic_rsi_add_block_entry_mismatch'}
        for r in rs:
            if int(r['va'],16)!=0x180000000+int(r['rva'],16):return {'supported':False,'reason':'logic_rsi_add_preferred_va_mismatch'}
        for a,b in zip(rs,rs[1:]):
            if int(a['rva'],16)+len(bytes.fromhex(a['bytes']))!=int(b['rva'],16):
                return {'supported':False,'reason':'logic_rsi_add_noncontiguous'}
            if a['mnemonic'].startswith(('j','loop','call')) or a['mnemonic'] in ('ret','retf','iret','iretd','iretq'):
                return {'supported':False,'reason':'internal_block_control_transfer'}
    return None


def recognize_rsi_add(graph,mode):
    if mode!='rsi_reverse':return {'supported':False,'reason':'different_logic_rsi_add_layout'}
    invalid=_profile_guard(graph)
    if invalid:return invalid
    roles=[('left_load','mov','rax, qword ptr [rdi]'),('right_load','mov','rbp, qword ptr [rdi + 8]'),
        ('value_add','add','rax, rbp'),('scratch_copy','movsx','rdx, r8w'),
        ('result_store','mov','qword ptr [rdi + 8], rax'),('scratch_not','not','dl'),('flags_save','pushfq',''),
        ('scratch_cwd','cwd',''),('flags_store','pop','qword ptr [rdi]'),('word_pointer','sub','rsi, 4'),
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
            'arithmetic_flags_saved_before_scratch_TEST_CWD':True,
            'basis':'MOVSX RDX,R8W, XCHG DX,DX, result MOV and NOT DL do not modify flags. PUSHFQ saves ADD64 flags before TEST/CWD and later RDX scratch; CWD writes DX only. MOV EDX,[RSI] fully replaces all scratch before the DWORD decoder.'},
        key_snapshot_review={'saved':points['key_save']['instruction'],'updated':points['key_word_update']['instruction'],
            'restored':points['key_restore']['instruction'],
            'basis':'SAR R8B and ROL R8D after PUSH modify only scratch R8; XOR DWORD[RSP] updates saved low32, and POP preserves saved high32.'},
        requires_taken_branch_proof=False,
        repair_profile={'supported':False,'reason':'This exact direct chain has no geometry branch or frame repair.'},
        limits='One original 45-instruction ADD64 variant. Full raw/locations/edges and value/key/address/flags guards are required; caller verifies original DLL/hash closure. No old BSR checkpoint is weakened and no native scratch state is evaluated.')
    return proof


def rsi_add_specs():
    return {RECIPE:{'operation':'add','operand_bytes':0,'value_bytes':8,
        'allows_literal_repair':False,'decode':add_dispatch}}
