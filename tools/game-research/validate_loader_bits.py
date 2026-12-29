"""Independent original-byte, flags, mixed-width and saved-byte checks for Phase32."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-loader-bits'
sys.path[:0]=[str(TOOLS),str(TOOLS/'python')]
import capstone as cs
from capstone.x86 import X86_OP_IMM,X86_OP_MEM
from validate_core_static import manual_pe,independent_offset,safe_json
from validate_flag_flow import number,evaluate,flatten,shadow_read,shadow_store,flag_word,random_word
from validate_layout_transports import family_writes
from validate_entry_role import load_environment
from validate_loader_consumers import formula as old_formula
from validate_add32 import switch_formula
from stack_logic_model import term
import loader_bits_model as model
import loader_bitlogic_model as bitlogic_model
import loader_word_model as word_model
import loader_bits_access_model as access_model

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


def formula(kind,key,operand,word,target):
    if kind=='r10_nor64_flags_v1':
        n=((rotate(-(word^(key&M32)),32,29)+0x64373a6c)^0x5d2d2539)+1
        return result(key,n,target)
    if kind=='reverse_nand64_flags_v1':
        # The native ADD precedes BSWAP; keep it explicit to avoid carrying
        # a Python precedence assumption into the independent decoder.
        mixed=(((word^(key&M32))-1)&M32)^0x33265a66
        n=0x22a5084d-swap32(mixed+0x53bd3d79)
        return result(key,n,target)
    if kind=='rdi_constant_word_v1':
        # ROR16 followed by DEC, NEG, NOT, ADD(0x3e1b) is
        # ROR16(...) + 0x3e19 modulo 2^16. Native DWORD decoding follows.
        value=(rotate(operand^(key&0xffff)^0x7122,16,15)+0x3e19)%65536
        intermediate=key^value
        n=(~(swap32((word^(intermediate&M32))-1)+1))&M32
        return {**result(intermediate,n,target),'decoded_value_u16':value,'key_after_operand_hex':hex(intermediate)}
    if kind=='rdi_shr64_bytecount_v1':
        n=rotate(((word^(key&M32))-0x2798195e)^0x286d61d4,32,29)+0x3bd760ce
        return result(key,n,target)
    if kind=='r10_saved_qword_ss_v1':
        n=rotate(((-swap32(word^(key&M32)))^0x60fb35f1)+0x7bf11c24,32,29)
        return result(key,n,target)
    if kind=='reverse_saved_qword_ss_v1':
        n=swap32((rotate(-(word^(key&M32)),32,2)^0x7a567e02)+1)
        n=0x3f142792-rotate(n+0x071e674a,32,29)
        return result(key,n,target)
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


def bit_audit_structure(case,parent):
    """Locate consumers by data and recipe, never frozen parent step indexes."""
    rows=case['steps'];mode=case['mode'];definitions=parent['symbol_definitions']
    audit={'id':case['id'],'mode':mode,'reason':case['constraints']['reason'],'sample_checks':0}
    def op_rows(operation):return [r for r in rows if r['named_operation']==operation]
    def result_term(row):return term(row['effects'][0]['value'])
    def producer(value,before):
        return only([r for r in rows[:before] if r['effects'] and r['effects'][0]['value']==value])
    def preserved(first,last,at,size):
        count=0
        for r in rows[first+1:last]:
            assert r['memory_copy'] is None
            for effect in r['effects']+r['post_copy_effects']:
                assert effect['offset_from_S']+effect['bytes']<=at or effect['offset_from_S']>=at+size
                count+=1
        return count
    if mode=='r10_forward':
        nors=[r for r in rows if r['recipe']=='r10_nor64_flags_v1']
        assert len(nors)==2
        first,last=nors;base=term(first['value_reads'][0]['value'])
        assert base==term(first['value_reads'][1]['value'])
        assert base=={'op':'add','args':[constant(0x180000000),opaque('DIR64_load_delta')]}
        complement={'op':'not','arg':base}
        assert result_term(first)==complement and result_term(last)==base
        add=only(op_rows('add'));assert sorted([term(v['value'])==complement for v in add['value_reads']])==[False,True]
        assert constant(0) in [term(v['value']) for v in add['value_reads']] and result_term(add)==complement
        access=only([r for r in rows if r['recipe']=='r10_saved_qword_ss_v1'])
        assert access['value_reads'][1]['value']==add['effects'][0]['value']
        assert [v['value'] for v in last['value_reads']]==[add['effects'][0]['value']]*2
        cursor=producer(access['value_reads'][0]['value'],access['step'])
        assert cursor['named_operation']=='cursor'
        transports=[r for r in op_rows('transport') if r['value_reads'][0]['value']==last['effects'][0]['value']]
        transport=only(transports)
        audit.update(kind='runtime_image_base_double_complement',first_nor_step=first['step'],add_zero_step=add['step'],
                     cursor_step=cursor['step'],ss_read_step=access['step'],second_nor_step=last['step'],transport_step=transport['step'],
                     source_term=base,complement_term=complement,restored_term=result_term(last),
                     ss_read_offset_from_S=access['value_reads'][1]['offset_from_S'],transport_offset_from_S=transport['effects'][0]['offset_from_S'])
    elif mode=='reverse':
        nand=only([r for r in rows if r['recipe']=='reverse_nand64_flags_v1'])
        operands=[term(v['value']) for v in nand['value_reads']]
        assert constant(M64^0x815) in operands
        source=only([t['symbol'] for t in operands if t['op']=='opaque'])
        definition=definitions[source]
        assert definition['kind']=='logical_flags32' and definition['record']['source']=='pushfq_after_nand32'
        assert result_term(nand)=={'op':'or','args':[{'op':'not','arg':opaque(source)},constant(0x815)]}
        access=only([r for r in rows if r['recipe']=='reverse_saved_qword_ss_v1'])
        assert access['value_reads'][1]['value']==nand['effects'][0]['value']
        cursor=producer(access['value_reads'][0]['value'],access['step']);assert cursor['named_operation']=='cursor'
        nor=only([r for r in op_rows('nor') if [v['value'] for v in r['value_reads']]==[nand['effects'][0]['value']]*2])
        assert result_term(nor)=={'op':'and','args':[constant(M64^0x815),opaque(source)]}
        merged=only([r for r in op_rows('add') if masked_flags(result_term(r)) is not None]);parts=masked_flags(result_term(merged))
        assert parts[M64^0x815]==source
        old=parts[0x815];assert definitions[old]['kind']=='addition_flags32'
        assert definitions[old]['record']['source']=='pushfq_after_add32'
        assert nor['effects'][0]['value'] in [v['value'] for v in merged['value_reads']]
        other=only([v['value'] for v in merged['value_reads'] if v['value']!=nor['effects'][0]['value']])
        assert term(other)=={'op':'and','args':[constant(0x815),opaque(old)]}
        transport=only([r for r in op_rows('transport') if r['value_reads'][0]['value']==merged['effects'][0]['value']])
        audit.update(kind='nand32_flags_complement_mask_merge',source_flags_symbol=source,source_flags_definition=definition,
                     old_add_flags_symbol=old,old_add_flags_definition=definitions[old],mask_hex='0x815',nand_step=nand['step'],
                     cursor_step=cursor['step'],ss_read_step=access['step'],nor_step=nor['step'],merge_step=merged['step'],
                     transport_step=transport['step'],transport_offset_from_S=transport['effects'][0]['offset_from_S'],
                     complement_term=result_term(nand),masked_term=result_term(nor),merged_term=result_term(merged),
                     merge_rule='(old_ADD32_flags & 0x815) | (NAND32_flags & ~0x815); disjoint add equals OR')
    else:
        assert mode=='rdi_reverse'
        shift=only(op_rows('shr64_bytecount'));word=only([r for r in rows if r['recipe']=='rdi_constant_word_v1'])
        count=shift['value_reads'][1];literal=word['effects'][0]
        assert literal['bytes']==2 and term(literal['value'])==constant(6)
        assert count['bytes']==1 and count['offset_from_S']==literal['offset_from_S'] and term(count['value'])==constant(6)
        retained=preserved(word['step'],shift['step'],literal['offset_from_S'],2)
        parent_merge=only([r for r in parent['steps'] if r['named_operation']=='add' and masked_flags(term(r['effects'][0]['value'])) is not None])
        merged=term(parent_merge['effects'][0]['value']);parts=masked_flags(merged);logical=parts[M64^0x815];old=parts[0x815]
        assert definitions[logical]['kind']=='logical_flags32' and definitions[logical]['record']['source']=='pushfq_after_nor32'
        assert definitions[logical]['record']['result_term']==constant(case['constraints']['reason'])
        assert definitions[old]['kind']=='addition_flags32'
        frame=only([r for r in op_rows('frame') if r['effects'][0]['value']==parent_merge['effects'][0]['value']])
        gate=producer(shift['value_reads'][0]['value'],shift['step']);assert gate['named_operation']=='nor'
        assert [term(v['value']) for v in gate['value_reads']]==[constant(M64^0x40),merged]
        inverse_zf={'op':'extract','arg':{'op':'not','arg':opaque(logical)},'lsb':6,'bits':1}
        assert result_term(shift)==inverse_zf and shift['data_projection']['effective_count']==6
        decrement=only([r for r in op_rows('add') if shift['effects'][0]['value'] in [v['value'] for v in r['value_reads']]])
        assert constant(M64) in [term(v['value']) for v in decrement['value_reads']]
        mask=result_term(decrement);assert mask=={'op':'add','args':[inverse_zf,constant(M64)]}
        flag_transport=only([r for r in op_rows('transport') if r['value_reads'][0]['value']==decrement['effects'][1]['value']])
        mask_transport=only([r for r in op_rows('transport') if r['value_reads'][0]['value']==decrement['effects'][0]['value']])
        assert flag_transport['step']<mask_transport['step']
        assert flag_transport['effects'][0]['offset_from_S']==mask_transport['effects'][0]['offset_from_S']
        assert mask_transport['effects'][0]['overwritten']==decrement['effects'][1]['value']
        mask_frames=[r for r in op_rows('frame') if r['effects'][0]['value']==decrement['effects'][0]['value']]
        assert len(mask_frames)==3
        assert all(r['value_reads'][0]['offset_from_S']==mask_transport['effects'][0]['offset_from_S'] for r in mask_frames)
        # The subsequent NOR/NAND/known-stack-read consumers select literal
        # fragments. These are data terms; no target execution is inferred.
        nands=op_rows('nand');assert len(nands)==2
        nand1,nand2=nands
        complement=only([r for r in op_rows('nor') if [term(v['value']) for v in r['value_reads']]==[mask,mask]])
        assert result_term(complement)=={'op':'not','arg':mask}
        a=only([int(term(v['value'])['hex'],16) for v in nand1['value_reads'] if term(v['value'])['op']=='const'])
        b=only([int(term(v['value'])['hex'],16) for v in nand2['value_reads'] if term(v['value'])['op']=='const'])
        assert complement['effects'][0]['value'] in [v['value'] for v in nand1['value_reads']]
        assert decrement['effects'][0]['value'] in [v['value'] for v in nand2['value_reads']]
        readback=only([r for r in op_rows('saved_read') if r['value_reads'][1]['value']==nand1['effects'][0]['value']])
        select=only([r for r in op_rows('nor') if [v['value'] for v in r['value_reads']]==[nand1['effects'][0]['value']]*2])
        assert result_term(select)=={'op':'and','args':[{'op':'not','arg':mask},constant(a)]}
        assert result_term(nand2)=={'op':'or','args':[{'op':'not','arg':mask},constant(M64^b)]}
        audit.update(kind='word_to_CL_inverse_ZF_and_literal_masks',word_step=word['step'],word_hex='0x6',word_store_bytes=2,
                     count_load_bytes=1,count_offset_from_S=count['offset_from_S'],count_retention_effect_checks=retained,
                     parent_merge_step=parent_merge['step'],parent_merge_term=merged,frame_step=frame['step'],mask_step=gate['step'],
                     shift_step=shift['step'],effective_shift_count=6,count_unit='bit_count',source_flags_symbol=logical,
                     source_flags_definition=definitions[logical],old_add_flags_symbol=old,shift_result_term=inverse_zf,
                     decrement_step=decrement['step'],decrement_result_term=mask,complement_step=complement['step'],
                     flags_transport_step=flag_transport['step'],mask_transport_step=mask_transport['step'],
                     mask_replaces_flags_offset_from_S=mask_transport['effects'][0]['offset_from_S'],
                     mask_frame_steps=[r['step'] for r in mask_frames],
                     first_nand_step=nand1['step'],readback_step=readback['step'],literal_select_step=select['step'],
                     second_nand_step=nand2['step'],literal_a_hex=hex(a),literal_b_hex=hex(b),
                     literal_select_term=result_term(select),second_nand_term=result_term(nand2),
                     conditional_result=int(case['constraints']['reason']!=0),
                     geometry_only_JA_steps=[r['step'] for r in rows if r['branch_condition']],
                     literal_selection_boundary='Two intermediate fragments only: ~M & A and ~(M & B). No merge or source-switch is projected.')
    return audit


def check_bit_audit_sample(case,audit,env):
    rows=case['steps']
    value=lambda step:number(rows[step]['effects'][0]['value'],env)
    if audit['mode']=='r10_forward':
        base=env['runtime_image_base'];assert evaluate(audit['source_term'],env)==base
        for name in ('first_nor_step','add_zero_step','ss_read_step'):assert value(audit[name])==M64^base
        for name in ('second_nor_step','transport_step'):assert value(audit[name])==base
    elif audit['mode']=='reverse':
        old=env[audit['old_add_flags_symbol']];logical=env[audit['source_flags_symbol']]
        complement=(~logical|0x815)&M64;masked=logical&(M64^0x815);a=old&0x815
        assert not a&masked and a+masked==a|masked
        for name in ('nand_step','ss_read_step'):assert value(audit[name])==complement
        assert value(audit['nor_step'])==masked
        for name in ('merge_step','transport_step'):assert value(audit[name])==a|masked
        definition=audit['source_flags_definition'];dword_result=evaluate(definition['record']['result_term'],env)
        old_result=evaluate(audit['old_add_flags_definition']['record']['result_term'],env)
        assert dword_result==(~old_result)&M32
    else:
        source=env[audit['source_flags_symbol']];merged=evaluate(audit['parent_merge_term'],env)
        assert (0x815&0x40)==0 and ((merged^source)&0x40)==0
        extracted=1-((source>>6)&1)
        assert value(audit['mask_step'])==((~merged)&0x40)
        assert value(audit['shift_step'])==extracted==audit['conditional_result']
        mask=(extracted-1)&M64;assert value(audit['decrement_step'])==mask
        assert value(audit['mask_transport_step'])==mask
        assert all(value(step)==mask for step in audit['mask_frame_steps'])
        assert value(audit['complement_step'])==M64^mask
        a=int(audit['literal_a_hex'],16);b=int(audit['literal_b_hex'],16)
        assert value(audit['first_nand_step'])==value(audit['readback_step'])==((mask|~a)&M64)
        assert value(audit['literal_select_step'])==(a if extracted else 0)
        assert value(audit['second_nand_step'])==(M64 if extracted else M64^b)
    audit['sample_checks']+=1


def main():
    s=read(OUT/'summary.json')
    for item in s['helper_hashes']+s['dependencies']:assert sha(ROOT/item['path'])==item['sha256'],item['path']
    prior=read(ROOT/'artifacts/game-research/core-loader-consumers/validation.json')
    assert prior['passed'] and prior['validator_sha256']==sha(TOOLS/'validate_loader_consumers.py')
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
    paths=sorted({r['handler_file'] for c in cases for r in c['steps']}|{c['frontier']['handler_file'] for c in cases})
    reports={};native={};edges=spans=flags_spans=adjustments=repair_profiles=switch_native=undefined_scratch=ss_address_checks=0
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
        if p['recipe']=='r10_source_reset_v1':
            rows=[r for b in g['blocks'] for r in b['instructions']]
            text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
            assert len(rows)==48 and hashlib.sha256(text.encode()).hexdigest()=='461c9ad86b00f1e847ab7fcc6d174feb931f4e04f4ada780a7aa5d6f95850694'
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
            q=p['repair_profile'];rows=[r for name in q['block_rvas'] for r in blocks[name]['instructions']]
            text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
            expected=(36,'39538feca651dd2582ac51faa39ed5b86f479933239c2874b582e0c4d55a9234') if q['kind']=='literal_r10_target_frame_repair_v1' else (29,'1907b29a27f7bfb9ed908efd0c5bd8a7c395f557a2fbaac7c699e0a599dc6937')
            assert (len(rows),hashlib.sha256(text.encode()).hexdigest())==expected;repair_profiles+=1
        for dependency in p.get('reused_decoder_dependencies',[]):
            assert sha(ROOT/dependency['path'])==dependency['sha256']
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
    stats=Counter();aliases={'alias_known_byte_counts':Counter()};recipe_counts=Counter();data_rows=[];bit_audits=[]
    for meta,c in zip(s['cases'],cases):
        assert sha(ROOT/meta['path'])==meta['sha256']
        parent=read(ROOT/c['initial']['parent_file']);assert sha(ROOT/c['initial']['parent_file'])==c['initial']['parent_sha256']
        reason=c['constraints']['reason'];mode=c['mode'];bit=c['condition']['predicate_bit']
        assert c['S_mod16']==0 and c['boolean_value']==int(reason!=1)
        assert c['initial']['symbol_definitions']==parent['symbol_definitions'] and c['initial']['memory']==parent['final_memory']
        assert c['condition']==parent['condition'] and c['constraints']==parent['constraints']
        assert len(c['steps'])==meta['projected_steps']
        assert c['initial']['state']==parent['frontier']['state'] and c['mode']==parent['mode']
        assert all(c['symbol_definitions'][name]==definition for name,definition in parent['symbol_definitions'].items())
        assert not c['conditional_external_reads'] and not any(r['conditional_external_read'] for r in c['steps'])
        bit_audit=bit_audit_structure(c,parent);bit_audits.append(bit_audit)
        for sample in range(16):
            env=load_environment(parent,reason,sample,parent['symbol_definitions'],aliases)
            memory=flatten(parent['final_memory'],env);state=parent['frontier']['state'];stats['initial_shadow_bytes']+=len(memory)
            for j,row in enumerate(c['steps']):
                assert row['step']==j and row['input_state']==state
                h=reports[row['handler_file']];p=h['recognition'];kind=row['recipe'];op=row['named_operation'];width=row['operand_bytes'];size=row['value_bytes']
                assert sha(ROOT/row['handler_file'])==row['handler_sha256'] and p['recipe']==kind and h['root_rva']==state['handler_rva']
                cursor=int(state['source_cursor_rva'],16);saved,F=state['saved_cursor_offset_from_S'],state['frame_offset_from_S'];reverse=mode in ('reverse','rdi_reverse')
                if op=='source_reset':
                    pointer=shadow_read(memory,saved,8);preferred=(pointer-random_word('DIR64_load_delta',env))&M64
                    assert preferred==int(row['source_reset']['preferred_pointer_hex'],16)
                    source_rva=preferred-int(pe['image_base'],16);positions=[(source_rva,4)]
                else:positions=([(cursor-width,width)] if width else [])+[(cursor-width-4,4)] if reverse else ([(cursor,width)] if width else [])+[(cursor+width,4)]
                assert len(positions)==len(row['source_reads'])
                for r,(rva,n) in zip(row['source_reads'],positions):
                    pos=independent_offset(pe,rva,n);assert (r['rva'],r['bytes'],int(r['file_offset'],16),r['raw_hex'])==(hex(rva),n,pos,raw[pos:pos+n].hex())
                operand=int.from_bytes(bytes.fromhex(row['source_reads'][0]['raw_hex']),'little') if width else None
                word=int.from_bytes(bytes.fromhex(row['source_reads'][-1]['raw_hex']),'little')
                expected=switch_formula(preferred,word) if op=='source_reset' else formula(kind,int(state['rolling_key_hex'],16),operand,word,int(state['handler_rva'],16))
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
                elif op=='shr64_bytecount':
                    assert kind=='rdi_shr64_bytecount_v1'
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
                if row['branch_condition']:
                    condition=row['branch_condition'];diff=new-F-320
                    assert diff>0 and (condition['difference_bytes'],condition['CF'],condition['ZF'],condition['JA_taken'],condition['new_frame_offset_from_S'])==(diff,0,0,True,F)
                    stats['geometry_ja_checks']+=1
                assert row['frame_repair'] is None and row['memory_copy'] is None and row['post_copy_effects']==[]
                ret=p['dispatch_form'].endswith('_ret');tail=(env['runtime_image_base']+int(expected['next_target_rva'],16))&M64 if ret else int(expected['rolling_key_hex'],16)
                outputs.append((F-8,8,tail,'native_dispatch_residual' if ret else 'native_key_residual'))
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
                state={'handler_rva':expected['next_target_rva'],'source_cursor_rva':hex(source_rva+4 if op=='source_reset' else cursor+(-width-4 if reverse else width+4)),
                       'rolling_key_hex':expected['rolling_key_hex'],'saved_cursor_offset_from_S':new,'frame_offset_from_S':F}
                assert row['output_state']==state;stats['conditional_step_checks']+=1
                if sample==0:recipe_counts[kind]+=1
            assert state==c['frontier']['state'] and c['frontier']['reason']=='no_reviewed_stage_recipe' and flatten(c['final_memory'],env)==memory
            check_bit_audit_sample(c,bit_audit,env)
        data_rows.append({'id':c['id'],'reason':reason,'steps':len(c['steps']),'next':c['frontier']['state']})
    formulas=0
    for kind,fn in (('r10_nor64_flags_v1',bitlogic_model.r10_nor64_dispatch),('reverse_nand64_flags_v1',bitlogic_model.reverse_nand64_dispatch),
                    ('rdi_shr64_bytecount_v1',word_model.rdi_shift_dispatch),('r10_saved_qword_ss_v1',access_model.r10_saved_qword_dispatch),
                    ('reverse_saved_qword_ss_v1',access_model.reverse_saved_qword_dispatch)):
        for key in (0,1,255,256,1<<63,M64):
            for word in (0,1,0x7fffffff,0x80000000,M32):
                assert fn(key,word,0x197c0000)==formula(kind,key,None,word,0x197c0000)
                formulas+=1
    for key in (0,1,0xffff,0x10000,0x100000001,M64):
        for operand in (0,1,2,0xff,0x100,0x7fff,0x8000,0xfffe,0xffff):
            for word in (0,1,0x7fffffff,0x80000000,M32):
                value=word_model.rdi_word_dispatch(key,operand,word,0x198d2be1)
                assert value==formula('rdi_constant_word_v1',key,operand,word,0x198d2be1)
                assert int(value['key_after_operand_hex'],16)>>16==key>>16
                assert int(value['rolling_key_hex'],16)>>32==key>>32
                formulas+=1
    # Exhaust the bounded WORD input for one key/word, while the independent
    # corner grid above varies all operand widths and key upper fragments.
    for operand in range(65536):
        assert word_model.rdi_word_dispatch(0x198f07eb8,operand,0x3f5f7abf,0x198d2be1)==formula('rdi_constant_word_v1',0x198f07eb8,operand,0x3f5f7abf,0x198d2be1)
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
    new_kinds=('r10_nor64_flags_v1','reverse_nand64_flags_v1','rdi_constant_word_v1','rdi_shr64_bytecount_v1','r10_saved_qword_ss_v1','reverse_saved_qword_ss_v1')
    for kind in new_kinds:
        h=reps[kind];q=deepcopy(h);q['graph']['truncated']=True;reject(kind+':bound',q)
        reject(kind+':extra-store',insert(h,'word_xor','488918'))
        reject(kind+':extra-push',insert(h,'word_xor','56'))
        reject(kind+':wrong-target',replace(h,'dispatch','41ffe3'))
    for kind,code in (('r10_nor64_flags_v1','33db'),('reverse_nand64_flags_v1','4533c9')):
        h=reps[kind]
        reject(kind+':left-clobber',insert(h,'value_logic',code))
        reject(kind+':saved-flags-clobber',insert(h,'flags_save','f9'))
    h=reps['rdi_constant_word_v1']
    reject('word:decoded-value-clobber',insert(h,'stack_store','6633d2'))
    reject('word:wrong-source-width',replace(h,'value_load','0fb617'))
    reject('word:wrong-store-width',replace(h,'stack_store','418910'))
    reject('word:wrong-source-step',replace(h,'value_pointer','4881ef04000000'))
    reject('word:wrong-saved-step',replace(h,'stack_allocate','4981e804000000'))
    reject('word:wrong-key-width',replace(h,'key_half_update','4433da'))
    reject('word:JA-flags-clobber',insert(h,'guard_ja','f9'))
    h=reps['rdi_shr64_bytecount_v1']
    reject('shift:count-clobber',insert(h,'value_shift','33c9'))
    reject('shift:value-clobber',insert(h,'value_shift','33ed'))
    reject('shift:flags-clobber',insert(h,'flags_save','f9'))
    reject('shift:JA-flags-clobber',insert(h,'guard_ja','f9'))
    reject('shift:wrong-saved-step',replace(h,'stack_allocate','4981e807000000'))
    for kind,pointer_clobber,value_clobber in [('r10_saved_qword_ss_v1','4533c0','33d2'),('reverse_saved_qword_ss_v1','33f6','33ed')]:
        h=reps[kind];code=h['recognition']['checkpoints']['indirect_load']['instruction']['bytes']
        reject(kind+':pointer-clobber',insert(h,'indirect_load',pointer_clobber))
        reject(kind+':value-clobber',insert(h,'indirect_store',value_clobber))
        reject(kind+':FS-instead-of-SS',replace(h,'indirect_load','64'+code[2:]))
        reject(kind+':address-size-override',replace(h,'indirect_load','3667'+code[2:]))
    h=only([h for h in reports.values() if h['recognition'].get('recipe')=='r10_nor64_flags_v1' and h['recognition'].get('undefined_scratch_results')])
    for record in h['recognition']['undefined_scratch_results']:
        for label,point,code in [('undefined-destination',record['instruction'],'660fc8'),('missing-full-kill',record['immediate_full_rbp_kill'],'488bed')]:
            q=deepcopy(h);ins=next(decoder.disasm(bytes.fromhex(code),int(point['rva'],16)))
            for block in q['graph']['blocks']:
                for row in block['instructions']:
                    if row['rva']==point['rva']:row.update(bytes=code,mnemonic=ins.mnemonic,operands=ins.op_str)
            proof=reject('r10-nor64:'+label,q)
            assert proof['attempts']['bitlogic']['reason']=='unreviewed_undefined_bswap_destination'
            negatives[-1].update(shape_reason=proof['attempts']['bitlogic']['reason'],root_rva=h['root_rva'])
    h=only([h for h in reports.values() if h['recognition'].get('recipe')=='r10_saved_qword_ss_v1' and h['recognition'].get('undefined_scratch_results')])
    for record in h['recognition']['undefined_scratch_results']:
        q=deepcopy(h);point=record['instruction'];code='660fc8';ins=next(decoder.disasm(bytes.fromhex(code),int(point['rva'],16)))
        for block in q['graph']['blocks']:
            for row in block['instructions']:
                if row['rva']==point['rva']:row.update(bytes=code,mnemonic=ins.mnemonic,operands=ins.op_str)
        for label,fixture in [('undefined-destination',q),('kill-not-immediate',insert(h,'word_load','90'))]:
            proof=reject('r10-SS-read:'+label,fixture)
            assert proof['attempts']['access']['reason']=='unreviewed_undefined_bswap_destination'
            negatives[-1].update(shape_reason=proof['attempts']['access']['reason'],root_rva=h['root_rva'])
    control_rejects=0
    for kind in new_kinds:
        h=reps[kind]
        reject(kind+':internal-immediate-jmp',insert(h,'word_xor','e900000000'),'internal_block_control_transfer');control_rejects+=1
        if 'dispatch_push' in h['recognition']['checkpoints']:
            reject(kind+':jmp-before-dispatch-push',insert(h,'dispatch_push','e900000000'),'internal_block_control_transfer');control_rejects+=1
            reject(kind+':jmp-between-dispatch-push-ret',insert(h,'dispatch','e900000000'),'internal_block_control_transfer');control_rejects+=1
    h=reps['rdi_constant_word_v1']
    for label,code in [('conditional-jump','7500'),('loop','e200'),('early-ret','c3')]:
        reject('word:internal-'+label,insert(h,'word_xor',code),'internal_block_control_transfer');control_rejects+=1
    result_record={'passed':True,'validator_sha256':sha(Path(__file__)),'cases':7,'new_conditional_step_instances':sum(len(c['steps']) for c in cases),
      'different_native_instruction_addresses':len(native),'relative_edges':edges,'live_register_spans':spans,'retained_flags_spans':flags_spans,
      'metadata_adjustments':adjustments,'literal_repair_profiles_reviewed':repair_profiles,'fixed_reset_native_instructions':switch_native,'undefined_scratch_results_checked':undefined_scratch,'ss_qword_address_encoding_checks':ss_address_checks,
      'mathematical_samples_per_case':16,**stats,'known_stack_alias_byte_counts':dict(aliases['alias_known_byte_counts']),
      'formula_boundary_cases':formulas,'synthetic_negative_fixtures':negatives,'internal_control_rejection_checks':control_rejects,'recipe_case_counts':dict(recipe_counts),'frontiers':data_rows,
      'bit_consumer_audit':{'passed':True,'cases':bit_audits,'sample_checks':sum(a['sample_checks'] for a in bit_audits),'limits':'Conditional bitvector and byte-dictionary facts only. WORD 6 is a CL bit count. Literal fragments are not executed targets or gameplay timing.'},
      'independent_helpers':[{'path':rel(TOOLS/n),'sha256':sha(TOOLS/n)} for n in ('validate_loader_consumers.py','validate_loader_follow.py','validate_entry_role.py','validate_add32.py','validate_dword_read.py','validate_layout_chain.py','validate_source_forks.py','validate_mixed_width.py','validate_layout_transports.py','validate_core_static.py','validate_flag_flow.py','validate_branch_streams.py')],
      'outputs_sha256':{rel(p):sha(p) for p in [OUT/'summary.json']+[ROOT/m['path'] for m in s['cases']]+[ROOT/p for p in paths]},
      'limits':'Seven conditional standard-loader continuations; counts refer to named-effect instances. No actual U/V read, DLL execution, arbitrary native interpretation, restored combat method/window or performance proof.'}
    safe_json(result_record);(OUT/'validation.json').write_text(json.dumps(result_record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result_record.items() if k not in ('independent_helpers','outputs_sha256','synthetic_negative_fixtures','recipe_case_counts','frontiers','bit_consumer_audit')},ensure_ascii=False))


if __name__=='__main__':main()
