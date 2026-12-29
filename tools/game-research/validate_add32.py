"""Independent ADD32 effects, inherited byte aliases and equality-to-one flags."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-add32'
sys.path[:0]=[str(TOOLS),str(TOOLS/'python')]
import capstone as cs
from capstone.x86 import X86_OP_IMM
from validate_core_static import manual_pe,independent_offset,safe_json
from validate_flag_flow import number,evaluate,flatten,shadow_read,shadow_store,flag_word,random_word
from validate_branch_streams import environment
from validate_layout_transports import family_writes
from validate_mixed_width import opaque_symbols,sub_flags
from validate_source_forks import rol,swap
from validate_layout_chain import formula as previous_formula
from stack_logic_model import term
from word_trace_memory import WordTraceMemory
import add32_model as model
from validate_dword_read import formula as preceding_formula,constrain_read32

M32=(1<<32)-1
M64=(1<<64)-1


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def formula(kind,key,operand,word,target):
    if kind=='reverse_add32_flags_v1':
        n=(rol(swap(rol(word^(key&M32),32,31))+0x7f253863,32,2)+0x14576694)&M32
    elif kind=='rdi_add32_flags_v1':
        n=rol(~(swap(rol(rol(word^(key&M32),32,31)-1,32,1))^0x6619396a),32,30)
    else:return preceding_formula(kind,key,operand,word,target)
    signed=struct.unpack('<i',struct.pack('<I',n))[0]
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


def switch_formula(preferred,word):
    n=rol(((0x7b12712e-swap(word^(preferred&M32)))&M32)^0x4ff36434,32,29)
    signed=struct.unpack('<i',struct.pack('<I',n))[0]
    return {'normalized_key_hex':hex(preferred),'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(0x198af5a0+signed),'rolling_key_hex':hex(preferred^n)}


def initial_environment(case,sample):
    env=environment(case['boolean_value'],case['S_mod16'],sample);defs=case['initial']['symbol_definitions'];done=set();active=set()
    corners=[1,2,M64,M64-1,1<<63,(1<<32)-1,1<<32,1<<16]
    alias_offsets=[-600,-500,-88,-80,68,72,79,88]
    def resolve(symbol):
        if symbol in done or symbol not in defs:return
        assert symbol not in active;active.add(symbol);d=defs[symbol];r=d['record'];kind=d['kind']
        if kind=='external_snapshot':env[symbol]=0 if case['condition']['predicate_bit']==1 else corners[sample] if sample<8 else env['S']+alias_offsets[sample-8]-0x118
        elif kind in ('logical_flags','logical_flags32'):
            for dep in opaque_symbols(r['result_term']):resolve(dep)
            flag_word(r,'logical',0,0,evaluate(r['result_term'],env),32 if kind=='logical_flags32' else 64,env)
        elif kind=='shift_flags':
            p=d['projection']
            for dep in opaque_symbols(p['normalized_source']):resolve(dep)
            a=evaluate(p['normalized_source'],env);b=p['effective_count'];flag_word(r,'shr',a,b,a>>b,64,env)
        elif kind=='arithmetic_flags':
            p=r['arithmetic_definition']
            for dep in opaque_symbols(p):resolve(dep)
            sub_flags(r,evaluate(p['left_term'],env),evaluate(p['right_term'],env),env)
        elif kind in ('addition_flags','addition_flags32'):
            for dep in opaque_symbols(d['operand_terms']):resolve(dep)
            a,b=[evaluate(t,env) for t in d['operand_terms']];bits=d['bits'];flag_word(r,'add',a,b,(a+b)% (1<<bits),bits,env)
        elif kind=='conditional_dword_read':
            for dep in opaque_symbols(term(r['address_value'])):resolve(dep)
            for cell in r['known_stack_before_read'].values():
                for dep in opaque_symbols(term(cell['value'])):resolve(dep)
            snapshot=flatten(r['known_stack_before_read'],env);pointer=number(r['address_value'],env)
            fallback=[0,1,M32,M32-1,1<<31,0x55555555,0xaaaaaaaa,0x12345678][sample] if sample<8 else random_word(symbol,env)&M32
            value,mask=constrain_read32(snapshot,pointer-env['S'],fallback);env[symbol]=value
            assert number(r['value'],env)==value
        else:raise AssertionError('Unreviewed inherited kind '+kind)
        active.remove(symbol);done.add(symbol)
    for symbol in defs:resolve(symbol)
    return env


def constrain_read32(memory,offset,fallback):
    """Byte oracle: overlays only captured known S bytes, including partial hits."""
    result=fallback&M32;mask=0
    for j in range(4):
        if offset+j in memory:
            result=(result&~(255<<(8*j)))|(memory[offset+j]<<(8*j));mask|=255<<(8*j)
    return result,mask


def main():
    s=read(OUT/'summary.json')
    for item in s['helper_hashes']+s['dependencies']:assert sha(ROOT/item['path'])==item['sha256'],item['path']
    prior=read(ROOT/'artifacts/game-research/core-dword-read/validation.json')
    for path,expected in prior['outputs_sha256'].items():assert sha(ROOT/path)==expected
    raw=Path(s['source']['path']).read_bytes();assert hashlib.sha256(raw).hexdigest()==s['source']['sha256']
    pe,directories=manual_pe(raw)
    start,length=directories[5];at=independent_offset(pe,start,length);end=at+length;relocations={}
    while at<end:
        page,size=struct.unpack_from('<II',raw,at);assert size>=8 and size%2==0 and at+size<=end
        for offset in range(at+8,at+size,2):
            entry=struct.unpack_from('<H',raw,offset)[0];relocations[page+(entry&4095)]=entry>>12
        at+=size
    assert at==end
    decoder=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64);decoder.detail=True
    cases=[read(ROOT/m['path']) for m in s['cases']]
    assert len(cases)==48 and len({c['id'] for c in cases})==48
    assert {(c['boolean_value'],c['S_mod16'],c['condition']['predicate_bit']) for c in cases}=={(0,a,None) for a in range(16)}|{(1,a,b) for a in range(16) for b in (0,1)}
    paths=sorted({r['handler_file'] for c in cases for r in c['steps']}|{c['frontier']['handler_file'] for c in cases})
    switch_paths={c['initial']['source_switch']['handler_file'] for c in cases if c['initial']['source_switch']}
    paths=sorted(set(paths)|switch_paths)
    reports={};native={};edges=spans=flags_spans=metadata=repair_profiles=sib=switch_native=0
    for path in paths:
        h=read(ROOT/path);reports[path]=h;g=h['graph'];p=h['recognition'];assert (model.recognize_switch(g) if path in switch_paths else model.recognize_following(g,h['mode']))==p
        local={}
        for b in g['blocks']:
            for r in b['instructions']:
                code=bytes.fromhex(r['bytes']);rva=int(r['rva'],16);pos=independent_offset(pe,rva,len(code))
                assert (int(r['file_offset'],16),raw[pos:pos+len(code)])==(pos,code)
                ins=list(decoder.disasm(code,rva));assert len(ins)==1 and (ins[0].mnemonic,ins[0].op_str,ins[0].size)==(r['mnemonic'],r['operands'],len(code))
                assert int(r['va'],16)==int(pe['image_base'],16)+rva
                assert r['rva'] not in native or native[r['rva']]==r
                native[r['rva']]=r;local[r['rva']]=ins[0]
        for e in g['edges']:
            ins=local[e['from']];assert ins.group(cs.CS_GRP_JUMP) and ins.operands[0].type==X86_OP_IMM
            assert int(e['to'],16)==(ins.address+ins.size if e['kind']=='conditional_fallthrough' else ins.operands[0].imm);edges+=1
        if not p['supported']:continue
        if path in switch_paths:
            rows=[r for b in g['blocks'] for r in b['instructions']];text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
            assert len(rows)==48 and hashlib.sha256(text.encode()).hexdigest()=='461c9ad86b00f1e847ab7fcc6d174feb931f4e04f4ada780a7aa5d6f95850694'
            field=int(p['delta_field_rva'],16);pos=independent_offset(pe,field,8);assert relocations[field]==10 and raw[pos:pos+8]==bytes(8);switch_native+=len(rows)
            continue
        blocks={b['rva']:b for b in g['blocks']};rows=[r for name in p['selected_candidate_block_rvas'] for r in blocks[name]['instructions']]
        for point in p['checkpoints'].values():assert rows[point['index']]==point['instruction']
        for guard in p['live_register_guards']:
            assert [r['rva'] for r in rows[slice(*guard['span'])] if guard['family'] in family_writes(local[r['rva']])]==guard['writes'];spans+=1
        for span in p['retained_flags_spans']:
            a,b=[p['checkpoints'][span[k]]['index'] for k in ('from','to')]
            assert not any(family_writes(local[r['rva']])&{'rflags','eflags'} for r in rows[a+1:b]);flags_spans+=1
        for change in p['register_effect_adjustments']:
            ins=local[change['rva']];assert family_writes(ins)=={'rdx'} and change['capstone_writes']==[ins.reg_name(n) for n in ins.regs_access()[1]];metadata+=1
        if p.get('repair_profile',{}).get('supported'):
            q=p['repair_profile'];rows=[r for name in q['block_rvas'] for r in blocks[name]['instructions']]
            text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
            expected=(36,'39538feca651dd2582ac51faa39ed5b86f479933239c2874b582e0c4d55a9234') if q['kind']=='literal_r10_target_frame_repair_v1' else (29,'1907b29a27f7bfb9ed908efd0c5bd8a7c395f557a2fbaac7c699e0a599dc6937')
            assert (len(rows),hashlib.sha256(text.encode()).hexdigest())==expected;repair_profiles+=1
        if p['recipe']=='rdi_saved_dword_read_v1':
            code=bytes.fromhex(p['checkpoints']['indirect_load']['instruction']['bytes']);op,modrm,sib_byte,disp=code
            assert (op,modrm>>6,modrm&7,(sib_byte>>3)&7,sib_byte&7,disp)==(0x8b,1,4,4,5,0);sib+=1
    stats=Counter();alias_masks=Counter();recipe_counts=Counter();symbols=set();alias_examples=[]
    for meta,c in zip(s['cases'],cases):
        assert sha(ROOT/meta['path'])==meta['sha256']
        parent=read(ROOT/c['initial']['parent_file']);assert sha(ROOT/c['initial']['parent_file'])==c['initial']['parent_sha256']
        assert c['initial']['symbol_definitions']==parent['symbol_definitions']
        assert c['condition']==parent['condition'] and c['constraints']==parent['constraints']
        bv,mode,bit=c['boolean_value'],c['mode'],c['condition']['predicate_bit']
        assert len(c['steps'])==meta['projected_steps']==(24 if bv==0 else 6 if bit==0 else 4)
        assert all(c['symbol_definitions'][name]==definition for name,definition in c['initial']['symbol_definitions'].items())
        if bv==1:
            first=c['steps'][0];prior_nand=next(row for row in parent['steps'] if row['named_operation']=='nand32')
            left=term(first['value_reads'][0]['value']);right=term(first['value_reads'][1]['value'])
            assert left==term(prior_nand['effects'][0]['value']) and right=={'op':'const','hex':'0x1' if bit==0 else '0x0'}
            expected={'op':'extract','arg':{'op':'add','args':[left,right]},'lsb':0,'bits':32} if bit==0 else left
            assert term(first['effects'][0]['value'])==expected;stats['structural_add32_input_proofs']+=1
            if bit==0:
                second=c['steps'][4]
                assert second['named_operation']=='nand32' and all(term(r['value'])==expected for r in second['value_reads'])
                stats['structural_field_compare_proofs']+=1
        snaps=[r for r in c['steps'] if r['conditional_external_read']]
        assert not snaps and not c['conditional_external_reads']
        for sample in range(16):
            env=initial_environment(c,sample);memory=flatten(parent['final_memory'],env);state=c['initial']['state'];V=None
            inherited_reads=[d['record'] for d in c['initial']['symbol_definitions'].values() if d['kind']=='conditional_dword_read']
            if bv==1 and bit==0:
                assert len(inherited_reads)==1
                V=number(inherited_reads[0]['value'],env);r=inherited_reads[0];pointer=number(r['address_value'],env)
                snapshot=flatten(r['known_stack_before_read'],env);_,mask=constrain_read32(snapshot,pointer-env['S'],0)
                alias_masks[mask.bit_count()//8]+=1;stats['inherited_alias_definition_checks']+=1
            switch=c['initial']['source_switch']
            if bv==0:
                assert switch and switch['input_state']==parent['frontier']['state']
                p=reports[switch['handler_file']]['recognition'];assert sha(ROOT/switch['handler_file'])==switch['handler_sha256']
                old=parent['frontier']['state'];saved,F=old['saved_cursor_offset_from_S'],old['frame_offset_from_S'];pointer=shadow_read(memory,saved,8)
                preferred=(pointer-random_word('DIR64_load_delta',env))&M64;assert preferred==0x198e7112e
                rva=preferred-int(pe['image_base'],16);pos=independent_offset(pe,rva,4);word=int.from_bytes(raw[pos:pos+4],'little')
                assert switch['source_read']=={'rva':hex(rva),'bytes':4,'file_offset':hex(pos),'raw_hex':raw[pos:pos+4].hex()}
                expected=switch_formula(preferred,word);assert switch['result']==expected
                field=int(p['delta_field_rva'],16);assert switch['relocation']=={'field_rva':hex(field),'type':10,'raw_hex':'00'*8,'file_offset':hex(independent_offset(pe,field,8))}
                e=switch['native_residual'];tail=(env['runtime_image_base']+int(expected['next_target_rva'],16))&M64
                assert (e['offset_from_S'],e['bytes'],number(e['value'],env))==(F-8,8,tail) and number(e['overwritten'],env)==shadow_read(memory,F-8,8)
                shadow_store(memory,F-8,8,tail)
                assert state==switch['output_state']=={'handler_rva':expected['next_target_rva'],'source_cursor_rva':hex(rva+4),'rolling_key_hex':expected['rolling_key_hex'],'saved_cursor_offset_from_S':saved+8,'frame_offset_from_S':F}
                stats['switch_contract_checks']+=1
            else:assert switch is None and state==parent['frontier']['state']
            assert flatten(c['initial']['memory'],env)==memory
            stats['initial_shadow_byte_checks']+=len(memory)
            for j,row in enumerate(c['steps']):
                assert row['step']==j and row['input_state']==state
                h=reports[row['handler_file']];p=h['recognition'];kind=row['recipe'];op=row['named_operation'];width=row['operand_bytes'];size=row['value_bytes']
                assert sha(ROOT/row['handler_file'])==row['handler_sha256'] and p['recipe']==kind and h['root_rva']==state['handler_rva']
                cursor=int(state['source_cursor_rva'],16);saved,F=state['saved_cursor_offset_from_S'],state['frame_offset_from_S'];reverse=mode in ('reverse','rdi_reverse')
                positions=([(cursor-width,width)] if width else [])+[(cursor-width-4,4)] if reverse else ([(cursor,width)] if width else [])+[(cursor+width,4)]
                assert len(positions)==len(row['source_reads'])
                for r,(rva,n) in zip(row['source_reads'],positions):
                    pos=independent_offset(pe,rva,n);assert (r['rva'],r['bytes'],int(r['file_offset'],16),r['raw_hex'])==(hex(rva),n,pos,raw[pos:pos+n].hex())
                operand=int.from_bytes(bytes.fromhex(row['source_reads'][0]['raw_hex']),'little') if width else None;word=int.from_bytes(bytes.fromhex(row['source_reads'][-1]['raw_hex']),'little')
                result=formula(kind,int(state['rolling_key_hex'],16),operand,word,int(state['handler_rva'],16));assert row['result']==result,(c['id'],j,kind)
                expected_reads=[]
                if op=='constant':
                    value=int(result['decoded_value_hex'],16) if size==8 else result['decoded_value_u32'];new=saved-size;outputs=[(new,size,value,'constant_push')]
                    if size==4:
                        assert int(result['key_after_operand_hex'],16)>>32==int(state['rolling_key_hex'],16)>>32;stats['dword_constant_checks']+=1
                elif op=='cursor':new=saved-8;outputs=[(new,8,env['S']+saved,'saved_cursor_push')]
                elif op in ('saved_read32','saved_write32'):
                    pointer_record=row['value_reads'][0]['value'];t=term(pointer_record)
                    assert t.get('op')=='address' and t.get('base')=='saved_stack_base'
                    at=t['offset_bytes'];pointer=shadow_read(memory,saved,8);assert pointer==env['S']+at
                    source=at if op=='saved_read32' else saved+8;value=shadow_read(memory,source,4);assert value is not None
                    expected_reads=[(saved,8,pointer),(source,4,value)];new=saved+4 if op=='saved_read32' else saved+12
                    outputs=[(new if op=='saved_read32' else at,4,value,'saved_indirect_dword' if op=='saved_read32' else 'saved_dword_indirect_write')]
                    stats['saved_dword_read_checks' if op=='saved_read32' else 'saved_dword_write_checks']+=1
                    if op=='saved_write32':raise AssertionError('Unexpected write in this stage')
                elif op=='nand32':
                    a,b=shadow_read(memory,saved,4),shadow_read(memory,saved+4,4);assert a is not None and b is not None
                    value=(~(a&b))&M32;r=row['effects'][1]['value'];flag=flag_word(r,'logical',a,b,value,32,env)
                    assert c['symbol_definitions'][r['symbol']]=={'kind':'logical_flags32','record':r,'bits':32}
                    assert a==b and ((flag>>6)&1)==int(a==M32);stats['nand32_same_operand_zf_checks']+=1
                    if mode=='reverse':
                        assert V is not None and a==(-V)&M32 and value==(V-1)&M32 and ((flag>>6)&1)==int(V==1);stats['field_equals_one_zf_checks']+=1
                    new=saved-4;outputs=[(new+8,4,value,'nand32_result'),(new,8,flag,'nand32_flags')];expected_reads=[(saved,4,a),(saved+4,4,b)]
                elif op=='add32':
                    a,b=shadow_read(memory,saved,4),shadow_read(memory,saved+4,4);assert a is not None and b is not None
                    value=(a+b)&M32;r=row['effects'][1]['value'];flag=flag_word(r,'add',a,b,value,32,env)
                    assert c['symbol_definitions'][r['symbol']]=={'kind':'addition_flags32','record':r,'operand_terms':[term(v0['value']) for v0 in row['value_reads']],'bits':32}
                    assert r['result_term']==term(row['effects'][0]['value']) and r['arithmetic_width_bits']==32
                    if mode=='reverse':
                        assert V is not None and b==1 and a==(V^M32) and value==(-V)&M32
                        assert (flag&1)==int(V==0) and ((flag>>6)&1)==int(V==0) and ((flag>>11)&1)==int(V==1<<31)
                        stats['negated_V_cf_zf_of_checks']+=1
                    else:
                        X=random_word('snapshot(rdx@0x197c549a)',env)&M32
                        assert b==0 and a==(X^M32) and value==a and flag&0x811==0
                        stats['raw_X_add_zero_checks']+=1
                    new=saved-4;outputs=[(new+8,4,value,'add32_result'),(new,8,flag,'add32_flags')];expected_reads=[(saved,4,a),(saved+4,4,b)]
                elif op=='add':
                    a,b=shadow_read(memory,saved,8),shadow_read(memory,saved+8,8);value=(a+b)&M64;r=row['effects'][1]['value'];flag=flag_word(r,'add',a,b,value,64,env)
                    new=saved;outputs=[(saved+8,8,value,'add64_result'),(saved,8,flag,'add64_flags')];expected_reads=[(saved,8,a),(saved+8,8,b)]
                elif op in ('transport','frame'):
                    at=F+result['frame_offset_bytes'] if op=='frame' else saved;value=shadow_read(memory,at,8);assert value is not None
                    expected_reads=[(at,8,value)];new=saved-8 if op=='frame' else saved+8
                    outputs=[(new if op=='frame' else F+result['frame_offset_bytes'],8,value,'frame_qword_push' if op=='frame' else 'qword_frame_transport')]
                else:raise AssertionError('Missing named data oracle '+op)
                assert len(expected_reads)==len(row['value_reads'])
                for r,(at,n,v) in zip(row['value_reads'],expected_reads):assert (r['offset_from_S'],r['bytes'],number(r['value'],env))==(at,n,v);stats['shadow_value_reads']+=1
                condition=row['branch_condition']
                if condition:
                    diff=new-F-320;assert diff>0 and (condition['difference_bytes'],condition['CF'],condition['ZF'],condition['JA_taken'],condition['new_frame_offset_from_S'])==(diff,0,0,True,F);stats['geometry_ja_checks']+=1
                assert row['frame_repair'] is None and row['memory_copy'] is None and row['post_copy_effects']==[]
                ret=p['dispatch_form'].endswith('_ret');tail=(env['runtime_image_base']+int(result['next_target_rva'],16))&M64 if ret else int(result['rolling_key_hex'],16)
                outputs.append((F-8,8,tail,'native_dispatch_residual' if ret else 'native_key_residual'))
                assert len(outputs)==len(row['effects'])
                for r,(at,n,v,purpose) in zip(row['effects'],outputs):
                    assert (r['offset_from_S'],r['bytes'],r['purpose'],number(r['value'],env))==(at,n,purpose,v)
                    before=shadow_read(memory,at,n)
                    assert (before is None and r['overwritten'] is None) or r['overwritten'] is not None and number(r['overwritten'],env)==before
                    shadow_store(memory,at,n,v);stats['shadow_store_checks']+=1
                state={'handler_rva':result['next_target_rva'],'source_cursor_rva':hex(cursor+(-width-4 if reverse else width+4)),'rolling_key_hex':result['rolling_key_hex'],'saved_cursor_offset_from_S':new,'frame_offset_from_S':F}
                assert row['output_state']==state;stats['step_formula_checks']+=1
                if sample==0:recipe_counts[kind]+=1
            assert state==c['frontier']['state'] and c['frontier']['reason']=='no_reviewed_stage_recipe' and flatten(c['final_memory'],env)==memory
    assert not symbols
    formulas=0
    for kind,fn in [('reverse_add32_flags_v1',model.reverse_add32_dispatch),('rdi_add32_flags_v1',model.rdi_add32_dispatch)]:
        for key in (0,1,255,256,1<<63,M64):
            for word in (0,1,0x7fffffff,0x80000000,M32):
                assert fn(key,word,0x197c0000)==formula(kind,key,None,word,0x197c0000);formulas+=1
    for preferred in (0,1,0x180000000,0x198e7112e,M64):
        for word in (0,1,0x7fffffff,0x80000000,M32):assert model.switch_dispatch(preferred,word)==switch_formula(preferred,word);formulas+=1
    reps={}
    for h in reports.values():
        if h['recognition']['supported'] and 'mode' in h:reps.setdefault(h['recognition']['recipe'],h)
    negatives=[]
    def reject(label,h):
        p=model.recognize_following(h['graph'],h['mode']);assert not p['supported'],label;negatives.append({'label':label,'reason':p['reason']})
    def insert(h,label,code):
        q=deepcopy(h);before=h['recognition']['checkpoints'][label]['instruction']['rva'];ins=next(decoder.disasm(bytes.fromhex(code),0xf0000000))
        r={'rva':hex(ins.address),'va':hex(ins.address+int(pe['image_base'],16)),'file_offset':'0x0','bytes':code,'mnemonic':ins.mnemonic,'operands':ins.op_str}
        for b in q['graph']['blocks']:
            for i,row in enumerate(b['instructions']):
                if row['rva']==before:b['instructions'].insert(i,r);return q
        raise AssertionError('No fixture point')
    for kind,h in reps.items():
        q=deepcopy(h);q['graph']['truncated']=True;reject(kind+': bound',q)
        reject(kind+': extra-store',insert(h,'word_xor','488918'));reject(kind+': extra-push',insert(h,'word_xor','56'))
        if h['recognition']['conditional_candidates']:reject(kind+': JA-flags-clobber',insert(h,'guard_ja','f9'))
    for kind in ('reverse_add32_flags_v1','rdi_add32_flags_v1'):
        reject(kind+': saved-ADD-flags-clobber',insert(reps[kind],'flags_save','f9'))
    for path in switch_paths:
        h=reports[path]
        for field in ('truncated','edge','byte'):
            q=deepcopy(h)
            if field=='truncated':q['graph']['truncated']=True
            elif field=='edge':q['graph']['edges'].pop()
            else:q['graph']['blocks'][0]['instructions'][0]['bytes']='90'
            p=model.recognize_switch(q['graph']);assert not p['supported'];negatives.append({'label':'reset-'+field,'reason':p['reason']})
    # Exhaust relevant arithmetic boundaries independently of actual U/V.
    arithmetic_boundary_checks=0
    for value in [0,1,2,15,16,0x7fffffff,0x80000000,0xfffffffe,M32]:
        a=value^M32;b=1;result=(a+b)&M32
        CF=int(a+b> M32);OF=int(bool((~(a^b)&(a^result))&(1<<31)))
        assert result==(-value)&M32 and CF==int(value==0) and OF==int(value==1<<31)
        assert ((~result)&M32)==(value-1)&M32
        arithmetic_boundary_checks+=1
    result={'passed':True,'validator_sha256':sha(Path(__file__)),'cases':48,'different_native_instruction_addresses':len(native),'relative_edges':edges,
        'live_register_spans':spans,'retained_flags_spans':flags_spans,'metadata_adjustments':metadata,'literal_repair_profiles_reviewed':repair_profiles,'literal_dword_sib_checks':sib,
        'mathematical_samples_per_case':16,**stats,'known_stack_alias_byte_counts':dict(alias_masks),'arithmetic_boundary_checks':arithmetic_boundary_checks,'fixed_switch_native_instructions':switch_native,
        'formula_boundary_cases':formulas,'synthetic_negative_fixtures':negatives,'recipe_case_counts':dict(recipe_counts),'synthetic_alias_examples':alias_examples,
        'independent_helpers':[{'path':str((TOOLS/n).relative_to(ROOT)),'sha256':sha(TOOLS/n)} for n in ('validate_add32.py','validate_dword_read.py','validate_layout_chain.py','validate_source_forks.py','validate_mixed_width.py','validate_layout_transports.py','validate_core_static.py','validate_flag_flow.py','validate_branch_streams.py')],
        'outputs_sha256':{str(p.relative_to(ROOT)):sha(p) for p in [OUT/'summary.json']+[ROOT/m['path'] for m in s['cases']]+[ROOT/p for p in paths]},
        'limits':'Inherited conditional read definitions and pre-read byte aliases retained. ADD32 status widths are mathematical constraints, normal completion not observed. Synthetic environments/aliases are not actual memory. No game/DLL execution, arbitrary native interpretation, gameplay function/window or performance proof.'}
    safe_json(result);(OUT/'validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('outputs_sha256','independent_helpers','synthetic_negative_fixtures','recipe_case_counts','synthetic_alias_examples')},ensure_ascii=False))


if __name__=='__main__':main()
