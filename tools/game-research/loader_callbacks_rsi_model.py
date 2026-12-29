"""One reviewed RSI cursor-push effect after the frozen Phase36 frontier.

The pushed value is the old saved-cursor address, not the contents at that
address. Only the taken geometry path is enabled. No false-arm relocation,
native interpreter, process-memory access or original DLL execution occurs.
"""
import struct

from loader_exit_rsi_model import _review

RECIPE='rsi_saved_cursor_push_v1'
M32=(1<<32)-1


def cursor_dispatch(key,word,target):
    value=((word^(key&M32))+1)&M32
    value=(~(((-value)&M32)^0x3fcd6085))&M32
    signed=struct.unpack('<i',struct.pack('<I',value))[0]
    return {'decoded_offset_u32':value,'signed_offset':signed,
        'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^value)}


def recognize_rsi_cursor(graph,mode):
    if mode!='rsi_reverse':return {'supported':False,'reason':'different_callbacks_rsi_layout'}
    roles=[('cursor_copy','mov','rbx, rdi'),('stack_allocate','sub','rdi, 8'),
        ('stack_store','mov','qword ptr [rdi], rbx'),('word_pointer','sub','rsi, 4'),
        ('word_load','mov','edx, dword ptr [rsi]'),('word_xor','xor','edx, r8d'),
        ('word_inc','inc','edx'),('word_neg','neg','edx'),
        ('word_xor2','xor','edx, 0x3fcd6085'),('word_not','not','edx'),
        ('key_save','push','r8'),('key_word_update','xor','dword ptr [rsp], edx'),
        ('undefined_scan','bsf','r8w, r11w'),('key_restore','pop','r8'),
        ('word_sign','movsxd','rdx, edx'),('target_add','add','r11, rdx'),
        ('frame_limit','lea','rdx, [rsp + 0x140]'),('stack_compare','cmp','rdi, rdx'),
        ('guard_ja','ja','0x1988132c')]
    guards=[('rdi',None,None,['stack_allocate']),('rbx','cursor_copy','stack_store',['cursor_copy']),
        ('rsi',None,None,['word_pointer']),('r8',None,'key_save',[]),
        ('r8','key_restore',None,['key_restore']),('r11',None,None,['target_add']),
        ('rdx','word_load','target_add',['word_load','word_xor','word_inc','word_neg','word_xor2','word_not','word_sign']),
        ('rdx','frame_limit','guard_ja',['frame_limit'])]
    proof=_review(graph,RECIPE,roles,guards,['stack_store','word_load','key_word_update'],True,('push_r11_ret',))
    if not proof['supported']:return proof
    blocks={b['rva']:b for b in graph['blocks']}
    rows=[r for name in proof['selected_candidate_block_rvas'] for r in blocks[name]['instructions']]
    points=proof['checkpoints'];a,b=[points[n]['index'] for n in ('key_save','key_restore')]
    scans=[r for r in rows[a+1:b] if r['mnemonic'] in ('bsf','bsr')]
    if (len(scans)!=1 or scans[0]!=points['undefined_scan']['instruction'] or
            (scans[0]['bytes'],scans[0]['mnemonic'],scans[0]['operands'])!=('66450fbcc3','bsf','r8w, r11w')):
        return {'supported':False,'reason':'unreviewed_callbacks_rsi_key_scan'}
    proof.update(
        operand_bytes=0,value_bytes=8,saved_adjust_bytes=-8,source_advance_bytes=-4,
        pushed_value='The full old RDI saved-cursor address; no dereference of that cursor is performed.',
        conditional_undefined_scratch_results=[{
            'instruction':scans[0],'undefined_when':'r11w == 0','destination_result':'not evaluated',
            'source_register':'r11w','source_width_bits':16,
            'source_target_before_add':True,
            'full_overwrite':points['key_restore']['instruction'],
            'saved_key_update_precedes_scan':points['key_word_update']['instruction'],
            'scratch_flags_overwrite':points['target_add']['instruction'],
            'final_geometry_flags_write':points['stack_compare']['instruction'],
            'basis':'The saved key is pushed before BSF and changed only through XOR DWORD[RSP]. BSF writes scratch R8W, then POP R8 fully replaces it. No memory/control/flag consumer uses the BSF result or flags before ADD target and the later CMP. No concrete scan result is inferred.',
        }],
        limits='One explicit RSI saved-cursor push shape. Cursor/source/key/target and CMP-to-JA flags are guarded. False-arm repair is disabled; normal completion and inherited address-domain conditions remain.')
    return proof


def cursor_specs():
    return {RECIPE:{'operation':'cursor','operand_bytes':0,'value_bytes':8,
        'allows_literal_repair':False,'decode':cursor_dispatch}}
