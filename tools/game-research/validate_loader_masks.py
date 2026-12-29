"""Independent original-byte, flags, mixed-width and saved-byte checks for Phase33."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-loader-masks'
FIX=ROOT/'artifacts/game-research/core-loader-masks-fixtures'
sys.path[:0]=[str(TOOLS),str(TOOLS/'python')]
import capstone as cs
from capstone.x86 import X86_OP_IMM,X86_OP_MEM
from validate_core_static import manual_pe,independent_offset,safe_json
from validate_flag_flow import number,evaluate,flatten,shadow_read,shadow_store,flag_word,random_word
from validate_layout_transports import family_writes
from validate_entry_role import load_environment
from validate_mixed_width import sub_flags
from validate_loader_bits import formula as old_formula
from validate_add32 import switch_formula
from stack_logic_model import term
import loader_masks_model as model
import loader_mask_boundary_model as boundary_model
import loader_mask_word_model as word_model
import loader_masks_source_model as source_model
import loader_masks_return_model as return_model

M32=(1<<32)-1
M64=(1<<64)-1


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def rel(p):return str(p.relative_to(ROOT)).replace('\\','/')


def rotate(n,bits,count):
    text=f'{n % (1<<bits):0{bits}b}';count%=bits
    return int(text[count:]+text[:count],2)


def result(key,n,target):
    n%=1<<32;signed=struct.unpack('<i',struct.pack('<I',n))[0]
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


def swap32(n):
    return struct.unpack('<I',struct.pack('>I',n&M32))[0]


def rdi_reset_formula(preferred,word):
    n=-rotate(swap32(word^(preferred&M32))-0x64d001b3,32,31)-2
    return {'normalized_key_hex':hex(preferred),**result(preferred,n,0x198dbc10)}


def formula(kind,key,operand,word,target):
    if kind=='r10_saved_qword_write_ss_v1':
        return result(key,swap32(~rotate(word^(key&M32),32,30))+0x259f1263,target)
    if kind=='reverse_shr64_bytecount_v1':
        return result(key,-(rotate(word^(key&M32),32,30)+0x52e9024b),target)
    if kind=='r10_mask_nand64_flags_v1':
        n=rotate(rotate(rotate((word^(key&M32))+0x78ec7d2e,32,2)-1,32,31)-0x790f10f9,32,1)
        return result(key,n,target)
    if kind=='rdi_saved_qword_pushret_v1':
        return result(key,swap32(-(word^(key&M32)^0x2960529c)),target)
    if kind=='reverse_constant_word_v1':
        # ADD 29aa, NOT, ADD 111c is -x-188f modulo 2^16.
        value=rotate(-(operand^(key&0xffff))-0x188f,16,15)
        intermediate=key^value
        n=((1-rotate((word^(intermediate&M32))-0x451500fc,32,2))&M32)^0x3c0a0aa9
        return {**result(intermediate,n-1,target),'decoded_value_u16':value,'key_after_operand_hex':hex(intermediate)}
    return old_formula(kind,key,operand,word,target)


def only(items):
    assert len(items)==1,len(items)
    return items[0]


def constant(value):return {'op':'const','hex':hex(value)}
def opaque(symbol):return {'op':'opaque','symbol':symbol}


def masked_flags(value):
    """Extract two disjoint literal masks without using the engine normalizer."""
    if value.get('op')!='or':return None
    parts={}
    for arg in value['args']:
        if arg.get('op')!='and' or len(arg['args'])!=2:return None
        literals=[v for v in arg['args'] if v.get('op')=='const']
        symbols=[v for v in arg['args'] if v.get('op')=='opaque']
        if len(literals)!=1 or len(symbols)!=1:return None
        parts[int(literals[0]['hex'],16)]=symbols[0]['symbol']
    return parts if set(parts)=={0x815,M64^0x815} else None


def refinement_structure(case,parent):
    old=parent['final_memory'];new=case['initial']['memory'];audit=case['initial']['refinement_audit']
    if case['mode']!='rdi_reverse':
        assert old==new and 'inverse_zf_refinement' not in audit
        return None
    r=audit['inverse_zf_refinement'];reason=case['constraints']['reason'];symbol=r['flags_symbol']
    definition=parent['symbol_definitions'][symbol]
    assert r['source_definition']==definition and definition['kind']=='logical_flags32' and definition['bits']==32
    assert definition['record']['source']=='pushfq_after_nor32' and definition['record']['result_term']==constant(reason)
    assert definition['record']['known_arithmetic_bits']['ZF']==int(reason==0)
    pattern={'op':'extract','arg':{'op':'not','arg':opaque(symbol)},'lsb':6,'bits':1}
    replacement=constant(int(reason!=0));assert (r['pattern'],r['replacement'],r['reason'])==(pattern,replacement,reason)
    assert set(old)==set(new)
    def rewrite(node):
        if node==pattern:return replacement,1
        if isinstance(node,list):
            pairs=[rewrite(v) for v in node];return [v for v,n in pairs],sum(n for v,n in pairs)
        if not isinstance(node,dict):return node,0
        pairs={k:rewrite(v) for k,v in node.items()};count=sum(n for v,n in pairs.values())
        if not count:return node,0
        rebuilt={k:v for k,(v,n) in pairs.items()}
        # Every currently changed term has only constants once the one proved
        # bit is substituted. Refuse an unreviewed symbolic rewrite instead of
        # invoking the production normalizer as an oracle.
        if 'op' in rebuilt:
            def leaves(t):
                if isinstance(t,dict):
                    assert t.get('op') not in ('opaque','address')
                    for v in t.values():leaves(v)
                elif isinstance(t,list):
                    for v in t:leaves(v)
            leaves(rebuilt);rebuilt=constant(evaluate(rebuilt,{}))
        return rebuilt,count
    changes=[];count=0
    for at,before in old.items():
        after=new[at];assert before['bytes']==after['bytes']
        expected,n=rewrite(term(before['value']));count+=n
        if not n:assert before==after
        else:
            assert term(after['value'])==expected
            ignored={'symbol','term','value_u64_hex','base','offset_bytes'}
            assert {k:v for k,v in before['value'].items() if k not in ignored}=={k:v for k,v in after['value'].items() if k not in ignored}
            changes.append({'offset_from_S':int(at),'bytes':before['bytes'],'before':before['value'],'after':after['value']})
    assert changes==r['changes'] and count==audit['new_predicate_replacements']
    return {'id':case['id'],'flags_symbol':symbol,'reason':reason,'pattern':pattern,'replacement':replacement,
            'changed_cells':len(changes),'exact_node_replacements':count,'changes':changes,'sample_checks':0}


def fixture_initial_memory(case,parent):
    audit=case['initial']['refinement_audit'];F=audit['synthetic_F']
    assert audit['synthetic_only'] is True and F in (-240,-224,-208)
    state=deepcopy(parent['frontier']['state']);state['frame_offset_from_S']=F
    assert case['initial']['state']==state and state['saved_cursor_offset_from_S']==80
    assert audit['original_parent_F']==parent['frontier']['state']['frame_offset_from_S'] and audit['expected_new_F']==-320
    memory={}
    for at,n,value in ((F,8,0x123456789abcdef0),(F+64,4,0x13572468),(F+120,2,0xa55a),(F+248,8,0xfedcba9876543210),(-296,8,0xdeadbeef)):
        shadow_store(memory,at,n,value)
    assert flatten(case['initial']['memory'],{})==memory
    return memory


def mask_consumer_structure(case,parent):
    rows=case['steps'];mode=case['mode'];definitions=case['initial']['symbol_definitions']
    audit={'id':case['id'],'mode':mode,'reason':case['constraints']['reason'],'sample_checks':0}
    def rt(row):return term(row['effects'][0]['value'])
    resets=[r for r in rows if r['named_operation']=='source_reset']
    audit['source_resets']=[{'step':r['step'],'recipe':r['recipe'],'pointer_term':term(r['value_reads'][0]['value']),
      'preferred_pointer_hex':r['source_reset']['preferred_pointer_hex'],'raw_encoded_read':r['source_reads'][0],
      'relocation':r['source_reset']['relocation'],'decoded_result':r['result'],'post_read_source_rva':r['output_state']['source_cursor_rva'],
      'frame_residual_purpose':r['effects'][0]['purpose']} for r in resets]
    if mode=='rdi_reverse':
        reset=only([r for r in resets if r['recipe']=='rdi_mask_source_reset_v1'])
        q=int(case['constraints']['reason']!=0)
        def literal(t):return only([int(x['hex'],16) for x in t['args'] if x['op']=='const'])
        parent_a=term(parent['final_memory']['72']['value']);parent_b=term(parent['final_memory']['64']['value'])
        assert parent_a['op']=='and' and parent_b['op']=='or'
        a=literal(parent_a);b=M64^literal(parent_b);selected=a if q else b
        assert term(case['initial']['memory']['72']['value'])==constant(a if q else 0)
        assert term(case['initial']['memory']['64']['value'])==constant(M64 if q else M64^b)
        prefix=rows[:reset['step']]
        readback=only([r for r in prefix if r['recipe']=='rdi_saved_qword_pushret_v1'])
        assert readback['value_reads'][1]['offset_from_S']==64
        complement=only([r for r in prefix if r['named_operation']=='nand'])
        assert [v['value'] for v in complement['value_reads']]==[readback['effects'][0]['value']]*2
        selection=only([r for r in prefix if r['named_operation']=='add' and rt(r)==constant(selected)])
        assert sorted(int(term(v['value'])['hex'],16) for v in selection['value_reads'])==[0,selected]
        pointer={'op':'add','args':[constant(selected),opaque('DIR64_load_delta')]}
        relocated=only([r for r in prefix if r['named_operation']=='add' and rt(r)==pointer])
        assert term(reset['value_reads'][0]['value'])==pointer
        assert reset['source_reset']['preferred_pointer_hex']==hex(selected)
        assert reset['source_reads'][0]['rva']==hex(selected-0x180000000-4)
        assert reset['output_state']['source_cursor_rva']==reset['source_reads'][0]['rva']
        audit.update(kind='conditional_literal_selection_consumed_by_RDI_source_reset',q=q,literal_a_hex=hex(a),literal_b_hex=hex(b),selected_preferred_hex=hex(selected),
                     readback_step=readback['step'],complement_step=complement['step'],selection_step=selection['step'],relocation_add_step=relocated['step'],reset_step=reset['step'])
    elif mode=='reverse':
        assert not resets
        word=only([r for r in rows if r['recipe']=='reverse_constant_word_v1'])
        shift=only([r for r in rows if r['recipe']=='reverse_shr64_bytecount_v1'])
        assert rt(word)==constant(6) and word['effects'][0]['bytes']==2
        at=word['effects'][0]['offset_from_S'];assert (shift['value_reads'][1]['offset_from_S'],shift['value_reads'][1]['bytes'],term(shift['value_reads'][1]['value']))==(at,1,constant(6))
        for row in rows[word['step']+1:shift['step']]:
            for e in row['effects']+row['post_copy_effects']:assert e['offset_from_S']+e['bytes']<=at or e['offset_from_S']>=at+2
        q=rt(shift);assert q['op']=='extract' and q['lsb']==6 and q['bits']==1 and q['arg']['op']=='not' and q['arg']['arg']['op']=='opaque'
        symbol=q['arg']['arg']['symbol'];definition=definitions[symbol]
        assert definition['kind']=='logical_flags32' and definition['record']['source']=='pushfq_after_nand32'
        def opaque_leaves(node):
            if isinstance(node,dict):
                if node.get('op')=='opaque':yield node['symbol']
                for value in node.values():yield from opaque_leaves(value)
            elif isinstance(node,list):
                for value in node:yield from opaque_leaves(value)
        symbols=set(opaque_leaves(definition['record']['result_term']))
        snapshot=only([s for s in symbols if definitions.get(s,{}).get('kind')=='conditional_dword_read'])
        assert symbols=={snapshot}
        mask={'op':'add','args':[q,constant(M64)]}
        dec=only([r for r in rows if r['named_operation']=='add' and rt(r)==mask])
        selections=[]
        for row in rows:
            t=rt(row)
            if row['named_operation']!='add' or t.get('op')!='add':continue
            parts={}
            for arg in t['args']:
                if arg.get('op')!='and':break
                literals=[v for v in arg['args'] if v['op']=='const'];other=[v for v in arg['args'] if v['op']!='const']
                if len(literals)!=1 or len(other)!=1:break
                if other[0]==mask:parts['zero']=int(literals[0]['hex'],16)
                elif other[0]=={'op':'not','arg':mask}:parts['nonzero']=int(literals[0]['hex'],16)
            if set(parts)=={'zero','nonzero'}:selections.append((row,parts))
        selection,parts=only(selections)
        pointer={'op':'add','args':[rt(selection),opaque('DIR64_load_delta')]}
        relocated=only([r for r in rows if r['named_operation']=='add' and rt(r)==pointer])
        top=case['frontier']['state']['saved_cursor_offset_from_S']
        assert term(case['final_memory'][str(top)]['value'])==pointer
        audit.update(kind='WORD6_to_inverse_NAND32_ZF_and_unconsumed_selected_pointer',word_step=word['step'],word_store_bytes=2,count_load_bytes=1,count_offset_from_S=at,
                     shift_step=shift['step'],effective_count=6,count_unit='bit_count',source_flags_symbol=symbol,source_flags_definition=definition,
                     V_snapshot_symbol=snapshot,V_definition=definitions[snapshot],predicate_term=q,predicate_relation='(V & 0xffffffff) != 1',
                     decrement_step=dec['step'],mask_term=mask,selection_step=selection['step'],nonzero_literal_hex=hex(parts['nonzero']),zero_literal_hex=hex(parts['zero']),
                     relocation_add_step=relocated['step'],final_selected_pointer_term=pointer,final_saved_offset_from_S=top,
                     boundary='Selected pointer is represented; no source-reset step is included for this reverse continuation.')
    else:
        assert mode=='r10_forward'
        merge=only([r for r in rows if r['named_operation']=='add' and masked_flags(rt(r))])
        parts=masked_flags(rt(merge));old,logical=parts[0x815],parts[M64^0x815]
        assert definitions[old]['kind']=='addition_flags' and definitions[logical]['kind']=='logical_flags'
        write=only([r for r in rows if r['named_operation']=='saved_write64'])
        base={'op':'add','args':[constant(0x180000000),opaque('DIR64_load_delta')]}
        assert term(write['value_reads'][1]['value'])==base
        address=term(write['value_reads'][0]['value']);assert address['op']=='address'
        assert address['offset_bytes']==write['effects'][0]['offset_from_S']==-1488
        assert write['value_reads'][0]['offset_from_S']+8==write['value_reads'][1]['offset_from_S']
        audit.update(kind='ADD64_NOR64_flags_merge_and_saved_runtime_image_base_write',merge_step=merge['step'],old_add_flags_symbol=old,logical_flags_symbol=logical,
                     merged_term=rt(merge),write_step=write['step'],write_pointer_term=address,write_value_term=base,write_bytes=8,write_destination_offset_from_S=-1488)
    return audit


def mask_consumer_sample(case,audit,env):
    rows=case['steps'];value=lambda step:number(rows[step]['effects'][0]['value'],env)
    if audit['mode']=='rdi_reverse':
        a=int(audit['literal_a_hex'],16);b=int(audit['literal_b_hex'],16);selected=a if audit['q'] else b
        assert value(audit['selection_step'])==selected
        assert value(audit['relocation_add_step'])==(selected+env['DIR64_load_delta'])&M64
        assert number(rows[audit['reset_step']]['value_reads'][0]['value'],env)==(selected+env['DIR64_load_delta'])&M64
    elif audit['mode']=='reverse':
        v=env[audit['V_snapshot_symbol']]&M32;q=int(v!=1)
        assert evaluate(audit['source_flags_definition']['record']['result_term'],env)==(v-1)&M32
        assert value(audit['shift_step'])==q
        assert value(audit['decrement_step'])==(q-1)&M64
        selected=int(audit['nonzero_literal_hex'] if q else audit['zero_literal_hex'],16)
        assert value(audit['selection_step'])==selected
        assert value(audit['relocation_add_step'])==(selected+env['DIR64_load_delta'])&M64
        assert evaluate(audit['final_selected_pointer_term'],env)==(selected+env['DIR64_load_delta'])&M64
    else:
        old=env[audit['old_add_flags_symbol']]&0x815;logical=env[audit['logical_flags_symbol']]&(M64^0x815)
        assert not old&logical and value(audit['merge_step'])==old+logical==old|logical
        assert value(audit['write_step'])==env['runtime_image_base']
    audit['sample_checks']+=1


def return_structure(report,case,handler,decoder):
    proof=report['proof'];graph=handler['graph'];assert return_model.review_return(graph,case)==proof
    rows=[r for b in graph['blocks'] for r in b['instructions']]
    signature=hashlib.sha256('\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows).encode()).hexdigest()
    assert len(rows)==38 and signature=='b8586ecb5b0496e27a86c1a4b8e721f027a9dadc5fa81e3a74abd81c3eb0b1be'
    assert rows[0]['bytes']=='498be0' and rows[-1]['bytes']=='c3'
    instructions=[only(list(decoder.disasm(bytes.fromhex(r['bytes']),int(r['rva'],16)))) for r in rows]
    pops=[(i,'rflags' if r['mnemonic']=='popfq' else r['operands']) for i,r in enumerate(rows) if r['mnemonic'] in ('pop','popfq')]
    order=['rcx','rax','r13','rsi','r15','rflags','rdi','r10','rbx','r11','r14','r12','r9','rdx','r8','rbp']
    assert [reg for i,reg in pops]==order
    assert case['frontier']['state']['saved_cursor_offset_from_S']==24
    for n,((i,reg),read_) in enumerate(zip(pops,proof['pop_reads'])):
        assert (read_['register'],read_['offset_from_S'],read_['bytes'],read_['instruction'])==(reg,24+8*n,8,rows[i])
        family={'rflags','eflags'} if reg=='rflags' else {reg}
        assert not any(family&family_writes(ins) for ins in instructions[i+1:])
    assert len(proof['pop_reads'])==16
    flags=proof['pop_reads'][5];rax=proof['pop_reads'][1]
    assert term(rax['value'])==case['condition']['predicate']['input_term']
    assert case['condition']['predicate_bit']==1 and case['constraints']['reason'] in (2,3)
    assert proof['restored_rax']['term']==term(rax['value']) and proof['restored_rax']['conditional_value_u64_hex']=='0x0'
    definition=case['symbol_definitions'][flags['value']['symbol']]
    assert definition['kind']=='addition_flags' and proof['flags_restore']['source_definition']==definition
    assert proof['flags_restore']['arithmetic_bits_restored']==['CF','PF','AF','ZF','SF','OF']
    assert proof['flags_restore']['instruction']==flags['instruction']
    scratch=proof['undefined_scratch'];assert scratch['instruction']['bytes']=='660fcd' and scratch['full_kill']==proof['pop_reads'][-1]['instruction']
    i=rows.index(scratch['instruction']);assert rows[i+1]==scratch['full_kill'] and scratch['full_kill']['bytes']=='5d'
    adjustments=proof['implicit_definition_adjustments'];assert {r['bytes'] for r in adjustments}=={'4899','99'}
    for r in adjustments:
        ins=only([i for i in instructions if hex(i.address)==r['rva']])
        assert r['capstone_writes']==[ins.reg_name(n) for n in ins.regs_access()[1]]
        assert family_writes(ins)=={'rdx'} and r['reviewed_write_families']==['rdx'] and r['unchanged_family']=='rax'
    entry=read(ROOT/'artifacts/game-research/core-entry-role/entry-prefix.json')
    assert -entry['S_offset_from_entry_RSP']==24+8*len(pops)==152
    assert (proof['return_slot_offset_from_S'],proof['entry_rsp_offset_from_S'],proof['post_ret_rsp_offset_from_S'])==(152,152,160)
    assert proof['return_address_value'] is None and proof['entry_caller_target_observed'] is False
    return {'id':case['id'],'pop_count':16,'pop_order':order,'saved_start_offset_from_S':24,'return_slot_offset_from_S':152,
            'entry_rsp_offset_from_S':152,'post_ret_rsp_offset_from_S':160,'conditional_RAX_hex':'0x0','flags_symbol':flags['value']['symbol'],
            'arithmetic_flags_bits':['CF','PF','AF','ZF','SF','OF'],'full_RFLAGS_equated':False,'unknown_return_target':True,
            'sample_checks':0,'limits':'Fixed normal-completion return boundary only; privileged/reserved POPFQ effects and the caller target are not inferred.'}




def main():
    s=read(OUT/'summary.json')
    f=read(FIX/'summary.json')
    for summary in (s,f):
        for item in summary['helper_hashes']+summary['dependencies']:assert sha(ROOT/item['path'])==item['sha256'],item['path']
    assert s['source']==f['source']
    prior=read(ROOT/'artifacts/game-research/core-loader-bits/validation.json')
    assert prior['passed'] and prior['validator_sha256']==sha(TOOLS/'validate_loader_bits.py')
    for path,digest in prior['outputs_sha256'].items():assert sha(ROOT/path)==digest
    raw=Path(s['source']['path']).read_bytes();assert hashlib.sha256(raw).hexdigest()==s['source']['sha256']
    pe,directories=manual_pe(raw);start,length=directories[5];at=independent_offset(pe,start,length);end=at+length;relocations={}
    while at<end:
        page,size=struct.unpack_from('<II',raw,at);assert size>=8 and size%2==0 and at+size<=end
        for offset in range(at+8,at+size,2):
            entry=struct.unpack_from('<H',raw,offset)[0];relocations[page+(entry&4095)]=entry>>12
        at+=size
    assert at==end
    decoder=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64);decoder.detail=True
    cases=[read(ROOT/m['path']) for m in s['cases']]
    assert len(cases)==7 and {(c['constraints']['reason'],c['condition']['predicate_bit']) for c in cases}=={(1,None)}|{(r,b) for r in (0,2,3) for b in (0,1)}
    fixtures=[read(ROOT/m['path']) for m in f['cases']]
    assert len(fixtures)==3 and {c['initial']['state']['frame_offset_from_S'] for c in fixtures}=={-240,-224,-208}
    paths=sorted({r['handler_file'] for c in cases+fixtures for r in c['steps']}|{c['frontier']['handler_file'] for c in cases+fixtures if 'handler_file' in c['frontier']})
    return_reports=read(OUT/'return-boundaries.json')
    assert return_reports['named_step_count_unchanged'] is True and len(return_reports['reports'])==2
    reports={};native={};edges=spans=flags_spans=adjustments=repair_profiles=switch_native=undefined_scratch=ss_address_checks=sib_address_checks=conditional_undefined=0
    for path in paths:
        h=read(ROOT/path);reports[path]=h;g=h['graph'];p=h['recognition']
        assert model.recognize_following(g,h['mode'])==p
        local={}
        for b in g['blocks']:
            for index,r in enumerate(b['instructions']):
                code=bytes.fromhex(r['bytes']);rva=int(r['rva'],16);pos=independent_offset(pe,rva,len(code))
                assert pos is not None and (int(r['file_offset'],16),raw[pos:pos+len(code)])==(pos,code)
                ins=list(decoder.disasm(code,rva));assert len(ins)==1 and (ins[0].mnemonic,ins[0].op_str,ins[0].size)==(r['mnemonic'],r['operands'],len(code))
                if index+1<len(b['instructions']):
                    assert not ins[0].group(cs.CS_GRP_JUMP) and not ins[0].group(cs.CS_GRP_RET)
                    assert not ins[0].mnemonic.startswith('loop') and ins[0].mnemonic not in ('iret','iretd','iretq')
                assert int(r['va'],16)==int(pe['image_base'],16)+rva
                assert r['rva'] not in native or native[r['rva']]==r
                native[r['rva']]=r;local[r['rva']]=ins[0]
        for e in g['edges']:
            ins=local[e['from']];assert ins.group(cs.CS_GRP_JUMP) and ins.operands[0].type==X86_OP_IMM
            assert int(e['to'],16)==(ins.address+ins.size if e['kind']=='conditional_fallthrough' else ins.operands[0].imm);edges+=1
        if not p['supported']:continue
        if p['recipe'] in ('r10_source_reset_v1','rdi_mask_source_reset_v1'):
            rows=[r for b in g['blocks'] for r in b['instructions']]
            text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
            expected=(48,'461c9ad86b00f1e847ab7fcc6d174feb931f4e04f4ada780a7aa5d6f95850694') if p['recipe']=='r10_source_reset_v1' else (47,'bece5b5896b0e4bc48cd446236b45d98254294a049ed714445de52be47e52253')
            assert (len(rows),hashlib.sha256(text.encode()).hexdigest())==expected
            if p['recipe']=='rdi_mask_source_reset_v1':
                assert (p['delta_field_rva'],p['anchor_rva'],p['source_read_bias'],p['source_advance_after_read'],p['saved_advance_bytes'],p['dispatch_form'])==('0x198dbbf3','0x198dbc10',-4,0,8,'jmp_r9')
                assert {k:p[k] for k in ('mode','source_register','saved_cursor_register','key_register','target_register')}=={'mode':'rdi_reverse','source_register':'rdi','saved_cursor_register':'r8','key_register':'r11','target_register':'r9'}
                by_rva={r['rva']:r for r in rows}
                for address,code,mnemonic,operands in [('0x1986184e','498b00','mov','rax, qword ptr [r8]'),('0x19861858','4981c008000000','add','r8, 8'),('0x19861867','488bf8','mov','rdi, rax'),('0x198dbbe8','4c8bdf','mov','r11, rdi'),('0x198dbbef','6699','cwd',''),('0x198dbbf1','48ba0000000000000000','movabs','rdx, 0'),('0x198dbc02','4c2bda','sub','r11, rdx'),('0x198dbc10','4c8d0df9ffffff','lea','r9, [rip - 7]'),('0x198dbc1e','4881ef04000000','sub','rdi, 4'),('0x198dbc28','8b0f','mov','ecx, dword ptr [rdi]')]:
                    instruction=by_rva[address];assert (instruction['bytes'],instruction['mnemonic'],instruction['operands'])==(code,mnemonic,operands)
            pos=independent_offset(pe,int(p['delta_field_rva'],16),8);assert raw[pos:pos+8]==bytes(8) and relocations[int(p['delta_field_rva'],16)]==10
            switch_native+=len(rows);continue
        blocks={b['rva']:b for b in g['blocks']};rows=[r for name in p['selected_candidate_block_rvas'] for r in blocks[name]['instructions']]
        for point in p['checkpoints'].values():assert rows[point['index']]==point['instruction']
        for guard in p['live_register_guards']:
            assert [r['rva'] for r in rows[slice(*guard['span'])] if guard['family'] in family_writes(local[r['rva']])]==guard['writes'];spans+=1
        for span in p['retained_flags_spans']:
            a,b=[p['checkpoints'][span[k]]['index'] for k in ('from','to')]
            assert not any(family_writes(local[r['rva']])&{'rflags','eflags'} for r in rows[a+1:b]);flags_spans+=1
        for change in p['register_effect_adjustments']:
            ins=local[change['rva']]
            assert family_writes(ins)=={'rdx'} and change['capstone_writes']==[ins.reg_name(n) for n in ins.regs_access()[1]]
            adjustments+=1
        if p.get('repair_profile',{}).get('supported'):
            q=p['repair_profile'];repair_rows=[r for name in q['block_rvas'] for r in blocks[name]['instructions']]
            text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in repair_rows)
            expected=(36,'39538feca651dd2582ac51faa39ed5b86f479933239c2874b582e0c4d55a9234') if q['kind']=='literal_r10_target_frame_repair_v1' else (34,'bbe94bbd25cc6e97cde628a5df61c68f7cc1e61a9dec5ccc11214ed8cbebef28') if q['kind']=='literal_reverse_key_frame_repair_v1' else (29,'1907b29a27f7bfb9ed908efd0c5bd8a7c395f557a2fbaac7c699e0a599dc6937')
            assert (len(repair_rows),hashlib.sha256(text.encode()).hexdigest())==expected;repair_profiles+=1
        for dependency in p.get('reused_decoder_dependencies',[]):
            assert sha(ROOT/dependency['path'])==dependency['sha256']
        if p['recipe']=='r10_mask_nand64_flags_v1':
            by_rva={r['rva']:index for index,r in enumerate(rows)}
            expected=[r for r in rows if r['mnemonic'] in ('bsf','bsr')]
            records=p['conditional_undefined_scratch_results']
            assert [r['instruction'] for r in records]==expected
            for record in records:
                ins=record['instruction'];index=by_rva[ins['rva']]
                assert (ins['bytes'],ins['mnemonic'],ins['operands'])==('4d0fbcdd','bsf','r11, r13')
                assert p['checkpoints']['key_save']['index']<index<p['checkpoints']['key_restore']['index']
                assert record['full_overwrite']==p['checkpoints']['key_restore']['instruction']
                assert record['full_overwrite']['bytes']=='415b'
                assert record['undefined_when']=='r13 == 0' and record['destination_result']=='not evaluated'
                conditional_undefined+=1
        if p['recipe']=='rdi_saved_qword_pushret_v1':
            instruction=p['checkpoints']['indirect_load']['instruction'];ins=local[instruction['rva']]
            assert instruction['bytes']=='488b5c2500' and ins.addr_size==8
            operand=ins.operands[1];assert operand.type==X86_OP_MEM and operand.size==8
            assert ins.reg_name(operand.mem.base)=='rbp' and ins.reg_name(operand.mem.index)=='riz' and operand.mem.disp==0
            encoding=p['literal_address_encoding'];assert encoding['instruction']==instruction
            assert {k:encoding[k] for k in ('REX_W','REX_X','mod','sib_scale','sib_index','sib_base','disp8','address_bits','operand_bits')}=={'REX_W':1,'REX_X':0,'mod':1,'sib_scale':0,'sib_index':4,'sib_base':5,'disp8':0,'address_bits':64,'operand_bits':64}
            sib_address_checks+=1
        if p['recipe']=='r10_saved_qword_write_ss_v1':
            instruction=p['checkpoints']['indirect_store']['instruction'];ins=local[instruction['rva']]
            assert instruction['bytes']=='3648892e' and ins.addr_size==8
            operand=ins.operands[0];assert operand.type==X86_OP_MEM and operand.size==8
            assert ins.reg_name(operand.mem.segment)=='ss' and ins.reg_name(operand.mem.base)=='rsi' and operand.mem.index==0 and operand.mem.disp==0
            assert ins.reg_name(ins.operands[1].reg)=='rbp'
            assert p['segment_review']['instruction']==instruction and p['saved_adjust_bytes']==16
            ss_address_checks+=1
        if p['recipe']=='reverse_shr64_bytecount_v1':
            records=p['undefined_scratch_results'];assert len(records)==1
            record=records[0];index=only([i for i,r in enumerate(rows) if r==record['instruction']])
            expected=[('66410fca','bswap','r10w'),('41d2ea','shr','r10b, cl'),('4981e806000000','sub','r8, 6'),('48d3ee','shr','rsi, cl'),('4c63d6','movsxd','r10, esi')]
            assert [(r['bytes'],r['mnemonic'],r['operands']) for r in rows[index:index+5]]==expected
            assert record['partial_scratch_use']==rows[index+1] and record['full_r10_kill']==rows[index+4]
            assert record['final_decoder_r10d_load']==p['checkpoints']['word_load']['instruction']
            assert p['checkpoints']['count_load']['index']<index and p['checkpoints']['value_shift']['index']==index+3
            assert index+4<p['checkpoints']['word_load']['index']
            assert not family_writes(local[record['instruction']['rva']])&{'rflags','eflags'}
            undefined_scratch+=1
        if p['recipe']=='r10_nor64_flags_v1':
            by_rva={r['rva']:index for index,r in enumerate(rows)}
            expected=[r for r in rows if local[r['rva']].mnemonic=='bswap' and local[r['rva']].operands[0].size==2]
            assert [record['instruction'] for record in p['undefined_scratch_results']]==expected
            for record in p['undefined_scratch_results']:
                instruction=record['instruction'];index=by_rva[instruction['rva']]
                assert (instruction['bytes'],instruction['mnemonic'],instruction['operands'])==('660fcd','bswap','bp')
                assert rows[index+1]==record['immediate_full_rbp_kill']
                assert (rows[index+1]['bytes'],rows[index+1]['mnemonic'],rows[index+1]['operands'])==('4863eb','movsxd','rbp, ebx')
                assert record['final_decoder_ebp_load']==p['checkpoints']['word_load']['instruction']
                assert p['checkpoints']['value_logic']['index']<index<p['checkpoints']['flags_save']['index']
                assert not family_writes(local[instruction['rva']])&{'rflags','eflags'}
                undefined_scratch+=1
        if p['recipe'] in ('r10_saved_qword_ss_v1','reverse_saved_qword_ss_v1'):
            instruction=p['checkpoints']['indirect_load']['instruction'];ins=local[instruction['rva']]
            code,base=('36498b10','r8') if p['recipe']=='r10_saved_qword_ss_v1' else ('36488b2e','rsi')
            assert instruction['bytes']==code and ins.addr_size==8
            operand=ins.operands[1];assert operand.type==X86_OP_MEM and operand.size==8
            assert ins.reg_name(operand.mem.segment)=='ss' and ins.reg_name(operand.mem.base)==base
            assert operand.mem.index==0 and operand.mem.disp==0
            assert p['segment_review']['instruction']==instruction and p['segment_review']['literal_segment_prefix_hex']=='36'
            assert (p['segment_review']['address_bits'],p['segment_review']['operand_bits'])==(64,64)
            ss_address_checks+=1
            if p['recipe']=='r10_saved_qword_ss_v1':
                by_rva={r['rva']:index for index,r in enumerate(rows)}
                expected=[r for r in rows if local[r['rva']].mnemonic=='bswap' and local[r['rva']].operands[0].size==2]
                assert [record['instruction'] for record in p['undefined_scratch_results']]==expected
                for record in p['undefined_scratch_results']:
                    index=by_rva[record['instruction']['rva']]
                    assert record['instruction']['bytes']=='660fca'
                    assert rows[index+1]==record['immediate_full_rdx_kill']==p['checkpoints']['word_load']['instruction']
                    assert rows[index+1]['bytes']=='418b12'
                    assert p['checkpoints']['indirect_store']['index']<index
                    undefined_scratch+=1
    return_audits={};return_by_id={r['id']:r for r in return_reports['reports']}
    for r in return_reports['reports']:
        assert sha(ROOT/r['case_file'])==r['case_sha256'] and sha(ROOT/r['handler_file'])==r['handler_sha256']
        case=only([c for c in cases if c['id']==r['id']])
        return_audits[r['id']]=return_structure(r,case,reports[r['handler_file']],decoder)
    assert set(return_audits)=={'dll-2-uzero','dll-3-uzero'}
    stats=Counter();aliases={'alias_known_byte_counts':Counter()};recipe_counts=Counter();data_rows=[];mask_audits=[];refinements=[];fixture_rows=[]
    entries=[(m,c,False) for m,c in zip(s['cases'],cases)]+[(m,c,True) for m,c in zip(f['cases'],fixtures)]
    for meta,c,is_fixture in entries:
        assert sha(ROOT/meta['path'])==meta['sha256']
        parent=read(ROOT/c['initial']['parent_file']);assert sha(ROOT/c['initial']['parent_file'])==c['initial']['parent_sha256']
        reason=c['constraints']['reason'];mode=c['mode'];bit=c['condition']['predicate_bit']
        assert c['S_mod16']==0 and c['boolean_value']==int(reason!=1)
        assert c['initial']['symbol_definitions']==parent['symbol_definitions']
        assert c['condition']==parent['condition'] and c['constraints']==parent['constraints']
        assert len(c['steps'])==meta['projected_steps']
        assert c['mode']==parent['mode']
        if is_fixture:
            fixture_initial_memory(c,parent);refinement=None
            assert len(c['steps'])==1 and c['mode']=='reverse'
        else:
            assert c['initial']['state']==parent['frontier']['state']
            refinement=refinement_structure(c,parent)
            if refinement:refinements.append(refinement)
            consumer_audit=mask_consumer_structure(c,parent);mask_audits.append(consumer_audit)
        assert all(c['symbol_definitions'][name]==definition for name,definition in parent['symbol_definitions'].items())
        assert not c['conditional_external_reads'] and not any(r['conditional_external_read'] for r in c['steps'])
        for sample in range(16):
            env=load_environment(parent,reason,sample,parent['symbol_definitions'],aliases)
            memory=flatten(c['initial']['memory'],env);state=c['initial']['state'];stats['initial_shadow_bytes']+=len(memory)
            if not is_fixture:assert memory==flatten(parent['final_memory'],env)
            if refinement:
                assert evaluate(refinement['pattern'],env)==evaluate(refinement['replacement'],env)
                refinement['sample_checks']+=1
            for j,row in enumerate(c['steps']):
                assert row['step']==j and row['input_state']==state
                h=reports[row['handler_file']];p=h['recognition'];kind=row['recipe'];op=row['named_operation'];width=row['operand_bytes'];size=row['value_bytes']
                assert sha(ROOT/row['handler_file'])==row['handler_sha256'] and p['recipe']==kind and h['root_rva']==state['handler_rva']
                cursor=int(state['source_cursor_rva'],16);saved,F=state['saved_cursor_offset_from_S'],state['frame_offset_from_S'];reverse=mode in ('reverse','rdi_reverse')
                if op=='source_reset':
                    pointer=shadow_read(memory,saved,8);preferred=(pointer-random_word('DIR64_load_delta',env))&M64
                    assert preferred==int(row['source_reset']['preferred_pointer_hex'],16)
                    source_rva=preferred-int(pe['image_base'],16)+(-4 if kind=='rdi_mask_source_reset_v1' else 0);positions=[(source_rva,4)]
                else:positions=([(cursor-width,width)] if width else [])+[(cursor-width-4,4)] if reverse else ([(cursor,width)] if width else [])+[(cursor+width,4)]
                assert len(positions)==len(row['source_reads'])
                for r,(rva,n) in zip(row['source_reads'],positions):
                    pos=independent_offset(pe,rva,n);assert (r['rva'],r['bytes'],int(r['file_offset'],16),r['raw_hex'])==(hex(rva),n,pos,raw[pos:pos+n].hex())
                operand=int.from_bytes(bytes.fromhex(row['source_reads'][0]['raw_hex']),'little') if width else None
                word=int.from_bytes(bytes.fromhex(row['source_reads'][-1]['raw_hex']),'little')
                expected=(rdi_reset_formula(preferred,word) if kind=='rdi_mask_source_reset_v1' else switch_formula(preferred,word)) if op=='source_reset' else formula(kind,int(state['rolling_key_hex'],16),operand,word,int(state['handler_rva'],16))
                assert row['result']==expected,(c['id'],j,kind)
                expected_reads=[]
                if op=='constant':
                    value=int(expected['decoded_value_hex'],16) if size==8 else expected['decoded_value_u16'] if size==2 else expected['decoded_value_u32'];new=saved-size
                    outputs=[(new,size,value,'constant_push')]
                    if size==2:
                        assert width==2 and new==saved-2 and 0<=value<65536
                        assert int(expected['key_after_operand_hex'],16)>>16==int(state['rolling_key_hex'],16)>>16
                        assert int(expected['rolling_key_hex'],16)>>32==int(state['rolling_key_hex'],16)>>32
                        stats['word_constant_width_and_key_checks']+=1
                elif op=='cursor':new=saved-8;outputs=[(new,8,env['S']+saved,'saved_cursor_push')]
                elif op=='cursor_reset':
                    address=term(row['value_reads'][0]['value']);assert address.get('op')=='address' and address.get('base')=='saved_stack_base'
                    pointer=shadow_read(memory,saved,8);assert pointer==env['S']+address['offset_bytes']
                    new=address['offset_bytes'];outputs=[];expected_reads=[(saved,8,pointer)];stats['saved_cursor_reset_checks']+=1
                elif op=='shr64_bytecount':
                    assert kind in ('rdi_shr64_bytecount_v1','reverse_shr64_bytecount_v1')
                    a=shadow_read(memory,saved,8);count=shadow_read(memory,saved+8,1)
                    assert a is not None and count is not None and 1<=count&63<=63
                    effective=count&63;value=a>>effective;r=row['effects'][1]['value']
                    flag=flag_word(r,'shr',a,effective,value,64,env)
                    projection=row['data_projection']
                    assert projection['raw_count_byte']==count and projection['effective_count']==effective
                    assert projection['count_mask']==63 and projection['known_nonzero'] is True
                    assert evaluate(projection['normalized_source'],env)==a
                    assert evaluate(projection['result_term'],env)==value
                    assert c['symbol_definitions'][r['symbol']]=={'kind':'shift_flags','record':r,'projection':projection}
                    new=saved-6;outputs=[(new+8,8,value,'shr64_result'),(new,8,flag,'shr64_flags')]
                    expected_reads=[(saved,8,a),(saved+8,1,count)];stats['nonzero_count_shr64_checks']+=1
                elif op=='saved_read':
                    pointer_record=row['value_reads'][0]['value'];address=term(pointer_record)
                    assert address.get('op')=='address' and address.get('base')=='saved_stack_base'
                    at=address['offset_bytes'];pointer=shadow_read(memory,saved,8)
                    assert pointer==env['S']+at
                    value=shadow_read(memory,at,8);assert value is not None
                    expected_reads=[(saved,8,pointer),(at,8,value)];new=saved
                    outputs=[(new,8,value,'saved_indirect_qword')];stats['saved_qword_read_checks']+=1
                elif op=='saved_write64':
                    assert kind=='r10_saved_qword_write_ss_v1'
                    address=term(row['value_reads'][0]['value']);assert address.get('op')=='address' and address.get('base')=='saved_stack_base'
                    at=address['offset_bytes'];pointer=shadow_read(memory,saved,8)
                    assert pointer==env['S']+at
                    value=shadow_read(memory,saved+8,8);assert value is not None
                    expected_reads=[(saved,8,pointer),(saved+8,8,value)];new=saved+16
                    outputs=[(at,8,value,'saved_qword_indirect_write')];stats['saved_qword_write_checks']+=1
                elif op in ('saved_read32','saved_write32'):
                    pointer_record=row['value_reads'][0]['value'];address=term(pointer_record)
                    assert address.get('op')=='address' and address.get('base')=='saved_stack_base'
                    at=address['offset_bytes'];pointer=shadow_read(memory,saved,8)
                    assert pointer==env['S']+at
                    source=at if op=='saved_read32' else saved+8
                    value=shadow_read(memory,source,4);assert value is not None
                    expected_reads=[(saved,8,pointer),(source,4,value)]
                    new=saved+4 if op=='saved_read32' else saved+12
                    outputs=[(new if op=='saved_read32' else at,4,value,'saved_indirect_dword' if op=='saved_read32' else 'saved_dword_indirect_write')]
                    stats['saved_dword_read_checks' if op=='saved_read32' else 'saved_dword_write_checks']+=1
                elif op in ('nor32','nand32','add32','nor','nand','add'):
                    bits=32 if op.endswith('32') else 64;n=bits//8;mask=(1<<bits)-1
                    a,b=shadow_read(memory,saved,n),shadow_read(memory,saved+n,n)
                    assert a is not None and b is not None
                    arithmetic=op.removesuffix('32')
                    value=((a+b) if arithmetic=='add' else ~(a|b) if arithmetic=='nor' else ~(a&b))&mask
                    r=row['effects'][1]['value'];flag=flag_word(r,'add' if arithmetic=='add' else 'logical',a,b,value,bits,env)
                    definition={'kind':('addition_flags' if arithmetic=='add' else 'logical_flags')+('32' if bits==32 else ''),'record':r}
                    if arithmetic=='add':definition.update(operand_terms=[term(x['value']) for x in row['value_reads']],bits=bits)
                    elif bits==32:definition['bits']=32
                    assert c['symbol_definitions'][r['symbol']]==definition
                    new=saved-4 if bits==32 else saved
                    outputs=[(new+8,n,value,arithmetic+str(bits)+'_result'),(new,8,flag,arithmetic+str(bits)+'_flags')]
                    expected_reads=[(saved,n,a),(saved+n,n,b)]
                    stats['binary_'+str(bits)+'bit_checks']+=1
                elif op in ('transport','frame'):
                    at=F+expected['frame_offset_bytes'] if op=='frame' else saved;value=shadow_read(memory,at,size);assert value is not None
                    expected_reads=[(at,size,value)];new=saved-size if op=='frame' else saved+size
                    outputs=[(new if op=='frame' else F+expected['frame_offset_bytes'],size,value,'frame_value_push' if op=='frame' else 'frame_transport_'+str(size)+'B')]
                    if size==4:
                        stats['dword_transport_checks']+=1
                elif op=='source_reset':
                    field=int(p['delta_field_rva'],16)
                    assert row['source_reset']['relocation']=={'field_rva':hex(field),'type':10,'raw_hex':'00'*8,'file_offset':hex(independent_offset(pe,field,8))}
                    assert row['source_reset']['next_contract']=={k:p[k] for k in ('mode','source_register','saved_cursor_register','key_register','target_register','dispatch_form')}
                    new=saved+8;outputs=[];expected_reads=[(saved,8,pointer)];stats['source_reset_checks']+=1
                else:raise AssertionError('Missing independently reviewed operation '+op)
                assert len(expected_reads)==len(row['value_reads'])
                for r,(at,n,value) in zip(row['value_reads'],expected_reads):
                    assert (r['offset_from_S'],r['bytes'],number(r['value'],env))==(at,n,value);stats['shadow_value_reads']+=1
                newF=F
                if row['branch_condition']:
                    condition=row['branch_condition'];diff=new-F-320
                    taken=diff>0
                    if not taken:newF=((env['S']+new-128)&~15)-256-env['S']
                    assert (condition['difference_bytes'],condition['CF'],condition['ZF'],condition['JA_taken'],condition['new_frame_offset_from_S'])==(diff,int(diff<0),int(diff==0),taken,newF)
                    stats['geometry_ja_checks']+=1
                repair=row['frame_repair'];ret=p['dispatch_form'].endswith('_ret');target=(env['runtime_image_base']+int(expected['next_target_rva'],16))&M64
                key=int(expected['rolling_key_hex'],16)
                tail=target if ret and not repair else key
                outputs.append((F-8,8,tail,'native_dispatch_residual' if ret and not repair else 'native_key_residual'))
                if repair:
                    assert is_fixture and ret and newF==-320 and kind=='reverse_constant_word_v1'
                    assert repair['profile']==p['repair_profile'] and repair['profile']['kind']=='literal_reverse_key_frame_repair_v1'
                    assert (repair['old_frame_offset_from_S'],repair['new_frame_offset_from_S'],repair['saved_role'],repair['saved_value_hex'],repair['copy_bytes'])==(F,newF,'rolling_key',expected['rolling_key_hex'],256)
                    assert 'saved_value_rva' not in repair
                    r=row['effects'][-1]['value'];d=r['arithmetic_definition']
                    assert (d['operation'],d['instruction_rva'],evaluate(d['left_term'],env),evaluate(d['right_term'],env),evaluate(d['result_term'],env))==('sub64','0x197e25a0',env['S']+newF+256,256,env['S']+newF)
                    flag=sub_flags(r,env['S']+newF+256,256,env)
                    assert c['symbol_definitions'][r['symbol']]=={'kind':'arithmetic_flags','record':r}
                    outputs.extend([(newF-8,8,key,'repair_key_save'),(newF-16,8,flag,'repair_flags_save')])
                else:assert newF==F and row['memory_copy'] is None and row['post_copy_effects']==[]
                assert len(outputs)==len(row['effects'])
                preserved_low_pointer=shadow_read(memory,saved,4) if op=='saved_read32' else None
                preserved_word_neighbors={at:memory.get(at) for at in range(new+2,new+8)} if op=='constant' and size==2 else None
                for r,(at,n,value,purpose) in zip(row['effects'],outputs):
                    assert (r['offset_from_S'],r['bytes'],r['purpose'],number(r['value'],env))==(at,n,purpose,value)
                    before=shadow_read(memory,at,n)
                    assert (before is None and r['overwritten'] is None) or r['overwritten'] is not None and number(r['overwritten'],env)==before
                    shadow_store(memory,at,n,value);stats['shadow_store_checks']+=1
                if op=='saved_read32':
                    assert shadow_read(memory,saved,4)==preserved_low_pointer
                    stats['read32_preserved_pointer_low_dword_checks']+=1
                if preserved_word_neighbors is not None:
                    assert {at:memory.get(at) for at in preserved_word_neighbors}==preserved_word_neighbors
                    stats['word_constant_six_neighbor_bytes_retained_checks']+=1
                if repair:
                    assert shadow_read(memory,F-8,8)==shadow_read(memory,newF-8,8)==key
                    assert shadow_read(memory,newF-16,8)==flag
                    event=row['memory_copy'];known=sum(F+k in memory for k in range(256))
                    assert (event['source_offset_from_S'],event['destination_offset_from_S'],event['bytes'],event['known_source_bytes'],event['unknown_source_bytes'],event['direction'])==(F,newF,256,known,256-known,'forward')
                    assert newF<F and (F-newF)%16==0 and known==22
                    # Byte-at-a-time forward dictionary oracle preserves real
                    # source/destination aliasing and erases unknown sources.
                    for k in range(256):
                        if F+k in memory:memory[newF+k]=memory[F+k]
                        else:memory.pop(newF+k,None)
                    assert all(newF+24+k not in memory for k in range(8))
                    assert all(F-8+k not in memory for k in range(8))
                    assert len(row['post_copy_effects'])==1
                    e=row['post_copy_effects'][0]
                    assert (e['offset_from_S'],e['bytes'],e['purpose'],number(e['value'],env),number(e['overwritten'],env))==(newF-8,8,'native_dispatch_residual_after_copy',target,key)
                    shadow_store(memory,newF-8,8,target)
                    assert shadow_read(memory,newF-16,8)==flag
                    stats['synthetic_frame_copy_checks']+=1;stats['synthetic_unknown_target_bytes_erased']+=234;stats['synthetic_post_copy_ret_checks']+=1
                    if sample==0:fixture_rows.append({'id':c['id'],'old_F':F,'new_F':newF,'JA_difference':diff,'known_copy_bytes':known,'unknown_copy_bytes':256-known,'saved_role':'rolling_key','saved_value_hex':hex(key),'old_frame_minus_8_after_copy':'unknown; overwritten by unknown copied bytes','post_copy_frame_minus_8':'runtime target address','source_cursor_unchanged_by_repair':True})
                advance=0 if kind=='rdi_mask_source_reset_v1' else 4
                state={'handler_rva':expected['next_target_rva'],'source_cursor_rva':hex(source_rva+advance if op=='source_reset' else cursor+(-width-4 if reverse else width+4)),
                       'rolling_key_hex':expected['rolling_key_hex'],'saved_cursor_offset_from_S':new,'frame_offset_from_S':newF}
                assert row['output_state']==state;stats['synthetic_step_checks' if is_fixture else 'conditional_step_checks']+=1
                if sample==0 and not is_fixture:recipe_counts[kind]+=1
            assert state==c['frontier']['state'] and c['frontier']['reason']==('projection_step_bound' if is_fixture else 'no_reviewed_stage_recipe') and flatten(c['final_memory'],env)==memory
            if not is_fixture:mask_consumer_sample(c,consumer_audit,env)
            if c['id'] in return_audits:
                proof=return_by_id[c['id']]['proof']
                for r in proof['pop_reads']:assert shadow_read(memory,r['offset_from_S'],8)==number(r['value'],env)
                assert number(proof['pop_reads'][1]['value'],env)==0
                assert number(proof['pop_reads'][0]['value'],env)==env['runtime_image_base']
                assert shadow_read(memory,152,8) is None
                return_audits[c['id']]['sample_checks']+=1
        if not is_fixture:data_rows.append({'id':c['id'],'reason':reason,'steps':len(c['steps']),'next':c['frontier']['state']})
    formulas=0
    for kind,fn in (('r10_mask_nand64_flags_v1',boundary_model.r10_mask_nand64_dispatch),('rdi_saved_qword_pushret_v1',boundary_model.rdi_saved_qword_pushret_dispatch),
                    ('r10_saved_qword_write_ss_v1',boundary_model.r10_saved_qword_write_dispatch),('reverse_shr64_bytecount_v1',word_model.reverse_shift_dispatch)):
        for key in (0,1,255,256,1<<63,M64):
            for word in (0,1,0x7fffffff,0x80000000,M32):
                assert fn(key,word,0x197c0000)==formula(kind,key,None,word,0x197c0000)
                formulas+=1
    for key in (0,1,0xffff,0x10000,0x100000001,M64):
        for operand in (0,1,2,0xff,0x100,0x7fff,0x8000,0xfffe,0xffff):
            for word in (0,1,0x7fffffff,0x80000000,M32):
                value=word_model.reverse_word_dispatch(key,operand,word,0x197edae2)
                assert value==formula('reverse_constant_word_v1',key,operand,word,0x197edae2)
                assert int(value['key_after_operand_hex'],16)>>16==key>>16
                assert int(value['rolling_key_hex'],16)>>32==key>>32
                formulas+=1
    for operand in range(65536):
        assert word_model.reverse_word_dispatch(0x1670145ca,operand,0x3f5f7abf,0x197edae2)==formula('reverse_constant_word_v1',0x1670145ca,operand,0x3f5f7abf,0x197edae2)
        formulas+=1
    for preferred in (0,1,0x180000000,0x198e32d54,0x198e7c184,M64):
        for word in (0,1,0x7fffffff,0x80000000,M32):
            assert source_model.source_specs()['rdi_mask_source_reset_v1']['decode'](preferred,word)==rdi_reset_formula(preferred,word)
            formulas+=1
    reps={}
    for h in reports.values():
        if h['recognition']['supported']:reps.setdefault(h['recognition']['recipe'],h)
    negatives=[]
    def reject(label,h,expected_reason=None):
        proof=model.recognize_following(h['graph'],h['mode']);assert not proof['supported'],label
        if expected_reason is not None:assert proof['reason']==expected_reason,(label,proof)
        else:assert proof['reason']!='internal_block_control_transfer',(label,proof)
        negatives.append({'label':label,'reason':proof['reason']})
        return proof
    def insert(h,label,code):
        q=deepcopy(h);before=h['recognition']['checkpoints'][label]['instruction']['rva'];ins=next(decoder.disasm(bytes.fromhex(code),0xf0000000))
        row={'rva':hex(ins.address),'va':hex(ins.address+int(pe['image_base'],16)),'file_offset':'0x0','bytes':code,'mnemonic':ins.mnemonic,'operands':ins.op_str}
        for b in q['graph']['blocks']:
            for i,r in enumerate(b['instructions']):
                if r['rva']==before:b['instructions'].insert(i,row);return q
        raise AssertionError('No fixture point')
    def replace(h,label,code):
        q=deepcopy(h);before=h['recognition']['checkpoints'][label]['instruction']['rva'];ins=next(decoder.disasm(bytes.fromhex(code),int(before,16)))
        for b in q['graph']['blocks']:
            for r in b['instructions']:
                if r['rva']==before:r.update(bytes=code,mnemonic=ins.mnemonic,operands=ins.op_str);return q
        raise AssertionError('No replacement point')
    new_kinds=('r10_mask_nand64_flags_v1','rdi_saved_qword_pushret_v1','reverse_constant_word_v1','r10_saved_qword_write_ss_v1','reverse_shr64_bytecount_v1')
    for kind in new_kinds:
        h=reps[kind];q=deepcopy(h);q['graph']['truncated']=True;reject(kind+':bound',q)
        reject(kind+':extra-store',insert(h,'word_xor','488918'))
        reject(kind+':extra-push',insert(h,'word_xor','56'))
        reject(kind+':wrong-target',replace(h,'dispatch','41ffe3'))
    h=reps['r10_mask_nand64_flags_v1']
    reject('r10-nand:left-clobber',insert(h,'value_logic','33f6'))
    reject('r10-nand:flags-clobber',insert(h,'flags_save','f9'))
    h=only([h for h in reports.values() if h['recognition'].get('recipe')=='r10_mask_nand64_flags_v1' and h['recognition'].get('conditional_undefined_scratch_results')])
    for record in h['recognition']['conditional_undefined_scratch_results']:
        q=deepcopy(h);point=record['instruction'];code='4d0fbce5';ins=next(decoder.disasm(bytes.fromhex(code),int(point['rva'],16)))
        for block in q['graph']['blocks']:
            for row in block['instructions']:
                if row['rva']==point['rva']:row.update(bytes=code,mnemonic=ins.mnemonic,operands=ins.op_str)
        proof=reject('r10-nand:unreviewed-undefined-destination',q)
        shape=boundary_model.recognize_r10_mask_nand64(q['graph'])
        assert shape['reason']=='unreviewed_conditional_undefined_bit_scan'
        negatives[-1]['shape_reason']=shape['reason']
    assert len([n for n in negatives if n.get('shape_reason')=='unreviewed_conditional_undefined_bit_scan'])==conditional_undefined
    h=reps['rdi_saved_qword_pushret_v1']
    reject('rdi-SIB:pointer-clobber',insert(h,'indirect_load','33ed'))
    reject('rdi-SIB:value-clobber',insert(h,'indirect_store','33db'))
    reject('rdi-SIB:real-index',replace(h,'indirect_load','4a8b5c2500'))
    reject('rdi-SIB:wrong-displacement',replace(h,'indirect_load','488b5c2501'))
    reject('rdi-SIB:wrong-width',replace(h,'indirect_load','8b5c2500'))
    h=reps['reverse_constant_word_v1']
    reject('word:decoded-value-clobber',insert(h,'stack_store','6633f6'))
    reject('word:wrong-source-width',replace(h,'value_load','410fb633'))
    reject('word:wrong-store-width',replace(h,'stack_store','418930'))
    reject('word:wrong-source-step',replace(h,'value_pointer','4981eb04000000'))
    reject('word:wrong-saved-step',replace(h,'stack_allocate','4981e804000000'))
    reject('word:wrong-key-width',replace(h,'key_half_update','33fe'))
    reject('word:JA-flags-clobber',insert(h,'guard_ja','f9'))
    h=reps['r10_saved_qword_write_ss_v1']
    reject('write64:pointer-clobber',insert(h,'indirect_store','33f6'))
    reject('write64:value-clobber',insert(h,'indirect_store','33ed'))
    reject('write64:wrong-advance',replace(h,'saved_advance','4983c108'))
    reject('write64:FS-instead-of-SS',replace(h,'indirect_store','6448892e'))
    reject('write64:address32',replace(h,'indirect_store','366748892e'))
    reject('write64:wrong-width',replace(h,'indirect_store','36892e'))
    h=reps['reverse_shr64_bytecount_v1']
    reject('shift:count-clobber',insert(h,'value_shift','33c9'))
    reject('shift:value-clobber',insert(h,'value_shift','33f6'))
    reject('shift:flags-clobber',insert(h,'flags_save','f9'))
    reject('shift:JA-flags-clobber',insert(h,'guard_ja','f9'))
    reject('shift:wrong-saved-step',replace(h,'stack_allocate','4981e807000000'))
    for record in h['recognition']['undefined_scratch_results']:
        for label,point,code in [('wrong-undefined-destination',record['instruction'],'660fc8'),('missing-full-kill',record['full_r10_kill'],'4d8bd2')]:
            q=deepcopy(h);ins=next(decoder.disasm(bytes.fromhex(code),int(point['rva'],16)))
            for block in q['graph']['blocks']:
                for row in block['instructions']:
                    if row['rva']==point['rva']:row.update(bytes=code,mnemonic=ins.mnemonic,operands=ins.op_str)
            proof=reject('reverse-shift:'+label,q)
            reason=proof['attempts']['word']['attempts']['shift']['reason']
            assert reason=='unreviewed_shift_undefined_bswap_destination'
            negatives[-1]['shape_reason']=reason
    h=reps['reverse_constant_word_v1']
    for label,at,code in [('wrong-key-save','0x197e25af','4153'),('wrong-flags-restore','0x197dcf47','58')]:
        q=deepcopy(h);ins=next(decoder.disasm(bytes.fromhex(code),int(at,16)))
        for block in q['graph']['blocks']:
            for row in block['instructions']:
                if row['rva']==at:row.update(bytes=code,mnemonic=ins.mnemonic,operands=ins.op_str)
        proof=reject('key-repair:'+label,q)
        nested=proof['attempts']['word']['attempts']['word']
        assert nested['reason']=='reverse_word_literal_repair_not_reviewed' and nested['repair_review']['reason']=='reverse_key_repair_profile_mismatch'
        negatives[-1]['shape_reason']=nested['repair_review']['reason']
    control_rejects=0
    for kind in new_kinds:
        h=reps[kind]
        reject(kind+':internal-immediate-jmp',insert(h,'word_xor','e900000000'),'internal_block_control_transfer');control_rejects+=1
        if 'dispatch_push' in h['recognition']['checkpoints']:
            reject(kind+':jmp-before-dispatch-push',insert(h,'dispatch_push','e900000000'),'internal_block_control_transfer');control_rejects+=1
            reject(kind+':jmp-between-dispatch-push-ret',insert(h,'dispatch','e900000000'),'internal_block_control_transfer');control_rejects+=1
    h=reps['reverse_constant_word_v1']
    for label,code in [('conditional-jump','7500'),('loop','e200'),('early-ret','c3')]:
        reject('word:internal-'+label,insert(h,'word_xor',code),'internal_block_control_transfer');control_rejects+=1
    h=deepcopy(reps['rdi_mask_source_reset_v1']);first=h['graph']['blocks'][0]['instructions'][0]
    h['recognition']['checkpoints']={'first':{'instruction':first}}
    q=deepcopy(h);q['graph']['truncated']=True;reject('source-reset:bound',q)
    reject('source-reset:profile-change',insert(h,'first','90'))
    reject('source-reset:internal-immediate-jmp',insert(h,'first','e900000000'),'internal_block_control_transfer');control_rejects+=1
    return_negatives=[]
    r=return_by_id['dll-2-uzero'];g=reports[r['handler_file']]['graph'];c=only([c for c in cases if c['id']=='dll-2-uzero'])
    def reject_return(label,graph,case,expected):
        p=return_model.review_return(graph,case)
        assert not p['supported'] and p['reason']==expected,(label,p)
        return_negatives.append({'label':label,'reason':p['reason']})
    q=deepcopy(g);q['truncated']=True;reject_return('bound',q,c,'different_native_return_root_or_bound')
    q=deepcopy(c);q['constraints']['reason']=0;reject_return('reason0',g,q,'native_return_context_not_reviewed')
    q=deepcopy(c);q['condition']['predicate_bit']=0;reject_return('U-nonzero',g,q,'native_return_context_not_reviewed')
    q=deepcopy(c);q['frontier']['state']['saved_cursor_offset_from_S']=32;reject_return('wrong-saved-position',g,q,'native_return_saved_position_not_reviewed')
    q=deepcopy(c);q['final_memory'].pop('32');reject_return('unknown-rax-slot',g,q,'native_return_saved_bytes_unknown')
    q=deepcopy(c);q['final_memory']['32']['value']={'symbol':'0x1','value_u64_hex':'0x1','source':'synthetic'};reject_return('unproved-rax-condition',g,q,'native_return_rax_condition_not_proved')
    for label,code in [('late-register-write','48ffc1'),('late-flags-write','f9'),('extra-stack-pop','58')]:
        q=deepcopy(g);ins=next(decoder.disasm(bytes.fromhex(code),0xf0000000))
        q['blocks'][-1]['instructions'].insert(0,{'rva':hex(ins.address),'va':hex(ins.address+int(pe['image_base'],16)),'file_offset':'0x0','bytes':code,'mnemonic':ins.mnemonic,'operands':ins.op_str})
        reject_return(label,q,c,'native_return_profile_mismatch')
    result_record={'passed':True,'validator_sha256':sha(Path(__file__)),'cases':7,'new_conditional_step_instances':sum(len(c['steps']) for c in cases),
      'synthetic_repair_cases':len(fixtures),'synthetic_step_instances':sum(len(c['steps']) for c in fixtures),'synthetic_repair_audit':fixture_rows,
      'initial_refinement_audit':{'cases':refinements,'sample_checks':sum(r['sample_checks'] for r in refinements)},
      'mask_consumer_audit':{'cases':mask_audits,'sample_checks':sum(r['sample_checks'] for r in mask_audits),'limits':'Conditional static named effects and byte dictionaries. Reverse V remains a historical snapshot, not a live memory read. Return boundary work is separate from these step counts.'},
      'return_boundary_audit':{'cases':list(return_audits.values()),'sample_checks':sum(r['sample_checks'] for r in return_audits.values()),'negative_fixtures':return_negatives,'included_in_named_step_count':False},
      'different_native_instruction_addresses':len(native),'relative_edges':edges,'live_register_spans':spans,'retained_flags_spans':flags_spans,
      'metadata_adjustments':adjustments,'literal_repair_profiles_reviewed':repair_profiles,'fixed_reset_native_instructions':switch_native,'undefined_scratch_results_checked':undefined_scratch,'ss_qword_address_encoding_checks':ss_address_checks,
      'sib_qword_address_encoding_checks':sib_address_checks,'conditional_undefined_scratch_results_checked':conditional_undefined,
      'mathematical_samples_per_case':16,**stats,'known_stack_alias_byte_counts':dict(aliases['alias_known_byte_counts']),
      'formula_boundary_cases':formulas,'synthetic_negative_fixtures':negatives,'internal_control_rejection_checks':control_rejects,'recipe_case_counts':dict(recipe_counts),'frontiers':data_rows,
      'independent_helpers':[{'path':rel(TOOLS/n),'sha256':sha(TOOLS/n)} for n in ('validate_loader_bits.py','validate_loader_consumers.py','validate_loader_follow.py','validate_entry_role.py','validate_add32.py','validate_dword_read.py','validate_layout_chain.py','validate_source_forks.py','validate_mixed_width.py','validate_layout_transports.py','validate_core_static.py','validate_flag_flow.py','validate_branch_streams.py')],
      'outputs_sha256':{rel(p):sha(p) for p in [OUT/'summary.json',FIX/'summary.json',OUT/'return-boundaries.json']+[ROOT/m['path'] for m in s['cases']+f['cases']]+[ROOT/p for p in paths]},
      'limits':'Seven conditional standard-loader continuations; counts refer to named-effect instances. No actual U/V read, DLL execution, arbitrary native interpretation, restored combat method/window or performance proof.'}
    safe_json(result_record);(OUT/'validation.json').write_text(json.dumps(result_record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result_record.items() if k not in ('independent_helpers','outputs_sha256','synthetic_negative_fixtures','recipe_case_counts','frontiers','mask_consumer_audit','initial_refinement_audit','synthetic_repair_audit','return_boundary_audit')},ensure_ascii=False))


if __name__=='__main__':main()
