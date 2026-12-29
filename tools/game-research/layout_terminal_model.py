"""One immutable native profile at the reverse layout's terminal switch."""
import hashlib
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).parent/'python'))
import capstone as cs

SIGNATURE='c38b6a629d662b1825676a09e24e8d2410095fa913d6ee5baf4cb362381660ce'


def recognize_terminal(graph):
    if graph.get('truncated') or graph.get('root_rvas') != ['0x1989245f']:
        return {'supported':False,'reason':'different_terminal_root_or_bound'}
    rows=[r for b in graph['blocks'] for r in b['instructions']]
    text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
    if len(rows)!=47 or hashlib.sha256(text.encode()).hexdigest()!=SIGNATURE:
        return {'supported':False,'reason':'whole_terminal_profile_mismatch'}
    decoder=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    for row in rows:
        result=list(decoder.disasm(bytes.fromhex(row['bytes']),int(row['rva'],16)))
        if len(result)!=1 or (result[0].mnemonic,result[0].op_str,result[0].size)!=(row['mnemonic'],row['operands'],len(bytes.fromhex(row['bytes']))):
            return {'supported':False,'reason':'terminal_text_byte_mismatch'}
    if any(e['kind']!='direct_jump' for e in graph['edges']):
        return {'supported':False,'reason':'terminal_nonlinear_edge'}
    for left,right in zip(graph['blocks'],graph['blocks'][1:]):
        row=left['instructions'][-1]
        edges=[e for e in graph['edges'] if e['from']==row['rva']]
        if left['stop']!='direct_jump' or (row['mnemonic'],row['operands'])!=('jmp',right['rva']) or len(edges)!=1 or edges[0]['to']!=right['rva']:
            return {'supported':False,'reason':'terminal_direct_chain_mismatch'}
    if graph['blocks'][-1]['stop']!='indirect_jump_unresolved':
        return {'supported':False,'reason':'terminal_dispatch_mismatch'}
    return {'supported':True,'recipe':'terminal_reverse_source_switch_v1','profile_kind':'whole_fixed_native_instruction_signature',
            'instructions':47,'signature':SIGNATURE,'relocation_field_rva':'0x198dbbf3','relocation_type':10,
            'anchor_rva':'0x198dbc10','source_cursor_register':'rdi','saved_cursor_register':'r8',
            'rolling_key_register':'r11','dispatch_target_register':'r9','source_direction':'reverse',
            'limits':'Fixed unchanged bytes and standard DIR64 relocation/normal completion; no general register renaming or native instruction evaluator.'}


def terminal_dispatch(preferred,word):
    n=word^(preferred&0xffffffff)
    n=int.from_bytes(n.to_bytes(4,'little'),'big')
    n=(n-0x64d001b3)&0xffffffff
    n=((n>>1)|(n<<31))&0xffffffff
    n=((~n)-1)&0xffffffff
    signed=n if n<1<<31 else n-(1<<32)
    return {'normalized_key_hex':hex(preferred),'decoded_offset_u32':n,'signed_offset':signed,
            'next_target_rva':hex(0x198dbc10+signed),'rolling_key_hex':hex(preferred^n)}
