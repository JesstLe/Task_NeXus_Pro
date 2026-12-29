"""One fixed RDI source-reset profile following the two literal masks."""
import hashlib
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).parent/'python'))
import capstone as cs
from layout_terminal_model import terminal_dispatch

SIGNATURE='bece5b5896b0e4bc48cd446236b45d98254294a049ed714445de52be47e52253'
BLOCKS=['0x1986184e','0x197e0c23','0x198dbbe8','0x197e363b','0x198cca4f']


def recognize_source(graph,mode):
    if mode!='rdi_reverse' or graph.get('truncated') or graph.get('root_rvas')!=['0x1986184e']:
        return {'supported':False,'reason':'different_mask_source_root_or_bound'}
    rows=[r for b in graph.get('blocks',[]) for r in b['instructions']]
    text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
    if len(rows)!=47 or [b['rva'] for b in graph['blocks']]!=BLOCKS or hashlib.sha256(text.encode()).hexdigest()!=SIGNATURE:
        return {'supported':False,'reason':'mask_source_profile_mismatch'}
    decoder=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64)
    for row in rows:
        decoded=list(decoder.disasm(bytes.fromhex(row['bytes']),int(row['rva'],16)))
        if len(decoded)!=1 or (decoded[0].size,decoded[0].mnemonic,decoded[0].op_str)!=(len(bytes.fromhex(row['bytes'])),row['mnemonic'],row['operands']):
            return {'supported':False,'reason':'mask_source_text_bytes_mismatch'}
    for left,right in zip(graph['blocks'],graph['blocks'][1:]):
        row=left['instructions'][-1];edges=[e for e in graph['edges'] if e['from']==row['rva']]
        if left['stop']!='direct_jump' or (row['mnemonic'],row['operands'])!=('jmp',right['rva']) or len(edges)!=1 or (edges[0]['kind'],edges[0]['to'])!=('direct_jump',right['rva']):
            return {'supported':False,'reason':'mask_source_edge_mismatch'}
    if len(graph['edges'])!=4 or graph['blocks'][-1]['stop']!='indirect_jump_unresolved':
        return {'supported':False,'reason':'mask_source_terminal_mismatch'}
    return {'supported':True,'recipe':'rdi_mask_source_reset_v1','instructions':47,'signature':SIGNATURE,'blocks':BLOCKS,
        'profile_kind':'whole_fixed_native_instruction_signature','delta_field_rva':'0x198dbbf3','anchor_rva':'0x198dbc10',
        'source_read_bias':-4,'source_advance_after_read':0,'saved_advance_bytes':8,
        'mode':'rdi_reverse','source_register':'rdi','saved_cursor_register':'r8','key_register':'r11','target_register':'r9','dispatch_form':'jmp_r9',
        'limits':'The fixed prefix loads and advances the saved pointer, replaces RDI, then subtracts the raw-zero DIR64 delta into R11. CWD affects only DX and is killed by MOVABS RDX. Normal flat64/no-wrap completion remains conditional.'}


def source_specs():
    return {'rdi_mask_source_reset_v1':{'operation':'source_reset','operand_bytes':0,'value_bytes':8,'decode':terminal_dispatch}}
