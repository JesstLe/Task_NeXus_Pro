"""Independent48-case continuation and16 synthetic R10-repair oracles."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-layout-chain'
FIX=ROOT/'artifacts/game-research/core-layout-chain-fixtures'
sys.path[:0]=[str(TOOLS),str(TOOLS/'python')]
import capstone as cs
from capstone.x86 import X86_OP_IMM
from validate_core_static import manual_pe,independent_offset,safe_json
from validate_flag_flow import number,evaluate,flatten,shadow_read,shadow_store,flag_word,random_word
from validate_branch_streams import environment,independent_layout
from validate_layout_transports import family_writes
from validate_mixed_width import opaque_symbols,sub_flags
from validate_source_forks import formula as previous_formula,rol,swap
from stack_logic_model import term
import layout_chain_model as model

M32=(1<<32)-1
M64=(1<<64)-1


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def terminal_formula(key,word):
    n=rol(swap(word^(key&M32))-0x64d001b3,32,31);n=(~n-1)&M32;signed=struct.unpack('<i',struct.pack('<I',n))[0]
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(0x198dbc10+signed),'rolling_key_hex':hex(key^n)}


def switch_formula(kind,preferred,word):
    if kind=='fork_nonzero_reverse_switch_v1':return independent_layout('layout_switch_reverse_v1',preferred,word)
    assert kind=='fork_zero_rdi_switch_v1'
    return {'normalized_key_hex':hex(preferred),**terminal_formula(preferred,word)}


def formula(kind,key,operand,word,target):
    if kind=='rdi_anchor_decoder_v1':return terminal_formula(key,word)
    if kind=='r10_frame_qword_v1':
        slot=((rol(-(operand^(key&255))-0x3f,8,7)^0x4c)-1)%256;intermediate=key^slot
        n=swap(rol(~((((word^(intermediate&M32))-0x6b0b1ab6)&M32)^0x79d45305),32,1))
        extra={'frame_offset_bytes':slot,'key_after_operand_hex':hex(intermediate)}
    elif kind=='r10_add64_flags_v1':
        intermediate=key;n=((word^(key&M32))+0x16766951)&M32;extra={}
    elif kind=='layout_constant_dword_reverse_v1':
        x=rol(operand^(key&M32),32,30)
        v=swap((((0x321e1269-x)&M32)^0x04b114cb)-1);v=rol(v+1,32,3);v=(~(((1-v)&M32)^0x3ddf1f4f))&M32
        intermediate=key^v;n=(rol(-(swap((word^(intermediate&M32))+1)+0x807cbc),32,1)+1)&M32
        extra={'decoded_value_u32':v,'key_after_operand_hex':hex(intermediate)}
    else:return previous_formula(kind,key,operand,word,target)
    signed=struct.unpack('<i',struct.pack('<I',n))[0]
    return {**extra,'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(intermediate^n)}


def initial_environment(case,sample):
    env=environment(case['boolean_value'],case['S_mod16'],sample);defs=case['initial']['symbol_definitions'];done=set();active=set()
    nonzero=[1,2,M64,M64-1,1<<63,(1<<32)-1,1<<32,1<<16]
    def resolve(symbol):
        if symbol in done or symbol not in defs:return
        assert symbol not in active;active.add(symbol);d=defs[symbol];r=d['record'];kind=d['kind']
        if kind=='external_snapshot':env[symbol]=0 if case['condition']['predicate_bit']==1 else nonzero[sample] if sample<len(nonzero) else max(1,random_word(symbol,env))
        elif kind=='logical_flags':
            for dep in opaque_symbols(r['result_term']):resolve(dep)
            flag_word(r,'logical',0,0,evaluate(r['result_term'],env),64,env)
        elif kind=='shift_flags':
            p=d['projection']
            for dep in opaque_symbols(p['normalized_source']):resolve(dep)
            a=evaluate(p['normalized_source'],env);b=p['effective_count'];value=a>>b;assert value==evaluate(p['result_term'],env)
            flag_word(r,'shr',a,b,value,64,env)
        elif kind=='arithmetic_flags':
            p=r['arithmetic_definition'];assert p['operation']=='sub64'
            for dep in opaque_symbols(p):resolve(dep)
            sub_flags(r,evaluate(p['left_term'],env),evaluate(p['right_term'],env),env)
        elif kind=='addition_flags':
            assert d['bits']==64
            for dep in opaque_symbols(d['operand_terms']):resolve(dep)
            a,b=[evaluate(t,env) for t in d['operand_terms']];flag_word(r,'add',a,b,(a+b)&M64,64,env)
        else:raise AssertionError(kind)
        active.remove(symbol);done.add(symbol)
    for symbol in defs:resolve(symbol)
    return env


def main():
    s,f=read(OUT/'summary.json'),read(FIX/'summary.json')
    for summary in (s,f):
        for item in summary['helper_hashes']+summary['dependencies']:assert sha(ROOT/item['path'])==item['sha256'],item['path']
    prior=read(ROOT/'artifacts/game-research/core-source-forks/validation.json')
    for path,expected in prior['outputs_sha256'].items():assert sha(ROOT/path)==expected
    raw=Path(s['source']['path']).read_bytes();assert hashlib.sha256(raw).hexdigest()==s['source']['sha256']==f['source']['sha256']
    pe,directories=manual_pe(raw);start,length=directories[5];at=independent_offset(pe,start,length);end=at+length;relocations={}
    while at<end:
        page,size=struct.unpack_from('<II',raw,at);assert size>=8 and size%2==0 and at+size<=end
        for offset in range(at+8,at+size,2):
            entry=struct.unpack_from('<H',raw,offset)[0];relocations[page+(entry&4095)]=entry>>12
        at+=size
    assert at==end
    cases=[read(ROOT/m['path']) for m in s['cases']];fixtures=[read(ROOT/m['path']) for m in f['cases']]
    assert len(cases)==48 and len({c['id'] for c in cases})==48 and len(fixtures)==16
    assert {(c['boolean_value'],c['S_mod16'],c['condition']['predicate_bit']) for c in cases}=={(0,a,None) for a in range(16)}|{(1,a,b) for a in range(16) for b in (0,1)}
    following={r['handler_file'] for c in cases+fixtures for r in c['steps']}|{c['frontier']['handler_file'] for c in cases}
    switch_paths={c['initial']['source_switch']['handler_file'] for c in cases if c['initial']['source_switch']}
    paths=sorted(following|switch_paths);decoder=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64);decoder.detail=True
    reports={};native={};edges=spans=flags_spans=metadata=profile_instructions=repair_profiles=0
    for path in paths:
        h=read(ROOT/path);reports[path]=h;g=h['graph'];p=h['recognition']
        assert (model.recognize_switch(g) if path in switch_paths else model.recognize_following(g,h['mode']))==p
        local={}
        for b in g['blocks']:
            for r in b['instructions']:
                code=bytes.fromhex(r['bytes']);rva=int(r['rva'],16);pos=independent_offset(pe,rva,len(code))
                assert (int(r['file_offset'],16),raw[pos:pos+len(code)])==(pos,code)
                ins=list(decoder.disasm(code,rva));assert len(ins)==1 and (ins[0].mnemonic,ins[0].op_str,ins[0].size)==(r['mnemonic'],r['operands'],len(code))
                assert int(r['va'],16)==int(pe['image_base'],16)+rva
                assert r['rva'] not in native or native[r['rva']]==r
                native[r['rva']]=r;local[r['rva']]=ins[0]
        for edge in g['edges']:
            ins=local[edge['from']];assert ins.group(cs.CS_GRP_JUMP) and ins.operands[0].type==X86_OP_IMM
            assert int(edge['to'],16)==(ins.address+ins.size if edge['kind']=='conditional_fallthrough' else ins.operands[0].imm);edges+=1
        if not p['supported']:continue
        if path in switch_paths:
            rows=[r for b in g['blocks'] for r in b['instructions']];text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
            expected=('8b532a4c26905cfc1fcc236d36ff243f2953c0683ec96ca91451de25061d1d20',49) if h['root_rva']=='0x197dd002' else ('45d4e919132427da7a5082b7c8682d40793a5aac710d95001176434cfe87015c',48)
            assert (hashlib.sha256(text.encode()).hexdigest(),len(rows))==expected;profile_instructions+=len(rows)
            field=int(p['delta_field_rva'],16);pos=independent_offset(pe,field,8);assert relocations[field]==10 and raw[pos:pos+8]==bytes(8)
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
        repair=p.get('repair_profile',{})
        if repair.get('supported') and repair['kind']=='literal_r10_target_frame_repair_v1':
            rows=[r for name in repair['block_rvas'] for r in blocks[name]['instructions']]
            text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
            assert len(rows)==36 and hashlib.sha256(text.encode()).hexdigest()=='39538feca651dd2582ac51faa39ed5b86f479933239c2874b582e0c4d55a9234'
            assert rows[-2]['mnemonic']=='push' and rows[-2]['operands']=='rdi' and rows[-1]['mnemonic']=='ret';repair_profiles+=1
    counts=Counter();stats=Counter();geometry=[]
    for is_fixture,metas,group in ((False,s['cases'],cases),(True,f['cases'],fixtures)):
        for meta,c in zip(metas,group):
            assert sha(ROOT/meta['path'])==meta['sha256'] and meta['condition']==c['condition']
            parent=read(ROOT/c['initial']['parent_file']);old=parent['frontier']['state']
            assert sha(ROOT/c['initial']['parent_file'])==c['initial']['parent_sha256'] and c['condition']==parent['condition']
            bv,residue,mode=c['boolean_value'],c['S_mod16'],c['mode'];switch=c['initial']['source_switch']
            assert len(c['steps'])==meta['projected_steps']==(1 if is_fixture else 6 if bv==0 else 29 if c['condition']['predicate_bit']==0 else 73)
            assert not c['conditional_external_reads']
            if is_fixture:
                assert c['initial']['refinement_audit']['synthetic_only'] and bv==0 and c['initial']['state']['frame_offset_from_S']==-1920-residue
            else:
                assert c['constraints']==parent['constraints'] and c['initial']['refinement_audit']['new_predicate_replacements']==0
                expected_defs=deepcopy(parent['symbol_definitions'])
                for row in parent['steps']:
                    if row['named_operation']=='add':
                        r=row['effects'][1]['value'];expected_defs[r['symbol']]={'kind':'addition_flags','record':r,'operand_terms':[term(v['value']) for v in row['value_reads']],'bits':64}
                assert c['initial']['symbol_definitions']==expected_defs
            for sample in range(16):
                env=initial_environment(c,sample)
                memory=flatten(c['initial']['memory'] if is_fixture else parent['final_memory'],env)
                if switch:
                    p=reports[switch['handler_file']]['recognition'];assert sha(ROOT/switch['handler_file'])==switch['handler_sha256'] and switch['input_state']==old
                    saved,F=old['saved_cursor_offset_from_S'],old['frame_offset_from_S'];pointer=shadow_read(memory,saved,8)
                    assert pointer==number(switch['pointer_value'],env);preferred=(pointer-random_word('DIR64_load_delta',env))&M64
                    assert preferred==(0x198e58e5e if c['condition']['predicate_bit']==0 else 0x198e7c4de)
                    rva=preferred-int(pe['image_base'],16)-4;pos=independent_offset(pe,rva,4);word=int.from_bytes(raw[pos:pos+4],'little')
                    assert switch['source_read']=={'rva':hex(rva),'bytes':4,'file_offset':hex(pos),'raw_hex':raw[pos:pos+4].hex()}
                    field=int(p['delta_field_rva'],16);assert switch['relocation']=={'field_rva':hex(field),'type':10,'raw_hex':'00'*8,'file_offset':hex(independent_offset(pe,field,8))}
                    expected=switch_formula(p['recipe'],preferred,word);assert switch['result']==expected
                    tail=(env['runtime_image_base']+int(expected['next_target_rva'],16))&M64 if p['dispatch_form'].endswith('_ret') else int(expected['rolling_key_hex'],16)
                    e=switch['native_residual'];assert (e['offset_from_S'],e['bytes'],number(e['value'],env))==(F-8,8,tail)
                    assert number(e['overwritten'],env)==shadow_read(memory,F-8,8);shadow_store(memory,F-8,8,tail)
                    state={'handler_rva':expected['next_target_rva'],'source_cursor_rva':hex(rva),'rolling_key_hex':expected['rolling_key_hex'],'saved_cursor_offset_from_S':saved+8,'frame_offset_from_S':F}
                    assert state==switch['output_state']==c['initial']['state'];stats['switch_contract_checks']+=1
                else:
                    state=c['initial']['state'];assert is_fixture or state==old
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
                        if size==4:assert int(result['key_after_operand_hex'],16)>>32==int(state['rolling_key_hex'],16)>>32;stats['dword_constant_checks']+=1
                    elif op=='decode_only':new=saved;outputs=[];stats['anchor_only_decoder_checks']+=1
                    elif op=='cursor':new=saved-8;outputs=[(new,8,env['S']+saved,'saved_cursor_push')]
                    elif op=='add':
                        a,b=shadow_read(memory,saved,8),shadow_read(memory,saved+8,8);assert a is not None and b is not None
                        expected_reads=[(saved,8,a),(saved+8,8,b)];value=(a+b)&M64;r=row['effects'][1]['value'];flag=flag_word(r,'add',a,b,value,64,env)
                        assert c['symbol_definitions'][r['symbol']]=={'kind':'addition_flags','record':r,'operand_terms':[term(v['value']) for v in row['value_reads']],'bits':64}
                        new=saved;outputs=[(saved+8,8,value,'add64_result'),(saved,8,flag,'add64_flags')];stats['addition_flag_definition_checks']+=1
                    elif op in ('transport','frame'):
                        at=F+result['frame_offset_bytes'] if op=='frame' else saved;value=shadow_read(memory,at,8);assert value is not None
                        expected_reads=[(at,8,value)];new=saved-8 if op=='frame' else saved+8;outputs=[(new if op=='frame' else F+result['frame_offset_bytes'],8,value,'frame_qword_push' if op=='frame' else 'qword_frame_transport')]
                    else:raise AssertionError('Missing named oracle '+op)
                    assert len(expected_reads)==len(row['value_reads'])
                    for r,(at,n,v) in zip(row['value_reads'],expected_reads):assert (r['offset_from_S'],r['bytes'],number(r['value'],env))==(at,n,v);stats['shadow_value_reads']+=1
                    condition=row['branch_condition'];newF=F
                    if condition:
                        diff=new-F-320;ja=diff>0
                        assert (condition['difference_bytes'],condition['CF'],condition['ZF'],condition['JA_taken'])==(diff,int(diff<0),int(diff==0),ja)
                        if not ja:newF=((env['S']+new-128)&~15)-256-env['S']
                        assert condition['new_frame_offset_from_S']==newF;stats['geometry_ja_checks']+=1
                    ret=p['dispatch_form'].endswith('_ret');repair=row['frame_repair'];target=(env['runtime_image_base']+int(result['next_target_rva'],16))&M64
                    tail=int(result['rolling_key_hex'],16) if repair or not ret else target
                    outputs.append((F-8,8,tail,'native_key_residual' if repair or not ret else 'native_dispatch_residual'))
                    if repair:
                        assert is_fixture and repair['profile']==p['repair_profile'] and repair['profile']['kind']=='literal_r10_target_frame_repair_v1'
                        assert repair['saved_role']=='dispatch_target' and repair['saved_value_rva']==result['next_target_rva']
                        r=row['effects'][-1]['value'];definition=r['arithmetic_definition']
                        assert (definition['operation'],definition['instruction_rva'],evaluate(definition['left_term'],env),evaluate(definition['right_term'],env),evaluate(definition['result_term'],env))==('sub64','0x198c344d',env['S']+newF+256,256,env['S']+newF)
                        flag=sub_flags(r,env['S']+newF+256,256,env);outputs.extend([(newF-8,8,target,'repair_target_save'),(newF-16,8,flag,'repair_flags_save')])
                    else:assert newF==F and row['memory_copy'] is None and row['post_copy_effects']==[]
                    assert len(outputs)==len(row['effects'])
                    for r,(at,n,v,purpose) in zip(row['effects'],outputs):
                        assert (r['offset_from_S'],r['bytes'],r['purpose'],number(r['value'],env))==(at,n,purpose,v)
                        before=shadow_read(memory,at,n)
                        assert (before is None and r['overwritten'] is None) or r['overwritten'] is not None and number(r['overwritten'],env)==before
                        shadow_store(memory,at,n,v);stats['shadow_store_checks']+=1
                    if repair:
                        event=row['memory_copy'];source={k:memory[F+k] for k in range(256) if F+k in memory}
                        assert (event['source_offset_from_S'],event['destination_offset_from_S'],event['bytes'],event['known_source_bytes'],event['unknown_source_bytes'])==(F,newF,256,len(source),256-len(source))
                        for k in range(256):memory.pop(newF+k,None)
                        for k,v in source.items():memory[newF+k]=v
                        assert len(row['post_copy_effects'])==1
                        e=row['post_copy_effects'][0];assert (e['offset_from_S'],e['bytes'],e['purpose'],number(e['value'],env))==(newF-8,8,'native_dispatch_residual_after_copy',target)
                        assert number(e['overwritten'],env)==shadow_read(memory,newF-8,8);shadow_store(memory,newF-8,8,target)
                        stats['synthetic_frame_copy_checks']+=1;stats['synthetic_post_copy_ret_checks']+=1
                        if sample==0:geometry.append({'S_mod16':residue,'old_F':F,'new_F':newF,'move_bytes':F-newF,'known_copy_bytes':len(source),'synthetic_only':True})
                    state={'handler_rva':result['next_target_rva'],'source_cursor_rva':hex(cursor+(-width-4 if reverse else width+4)),'rolling_key_hex':result['rolling_key_hex'],'saved_cursor_offset_from_S':new,'frame_offset_from_S':newF}
                    assert row['output_state']==state;stats['synthetic_step_checks' if is_fixture else 'natural_conditional_step_checks']+=1
                    if sample==0 and not is_fixture:counts[kind]+=1
                assert c['frontier']['state']==state and c['frontier']['reason']==('projection_step_bound' if is_fixture else 'no_reviewed_stage_recipe')
                assert flatten(c['final_memory'],env)==memory
    formula_checks=0
    for kind,fn,operands in [('r10_frame_qword_v1',model.r10_frame_dispatch,range(256)),('r10_add64_flags_v1',model.r10_add_dispatch,[None]),('rdi_anchor_decoder_v1',model.rdi_decoder_dispatch,[None]),('layout_constant_dword_reverse_v1',model.reverse_dword_dispatch,[0,1,0x7fffffff,0x80000000,M32])]:
        for key in (0,1,255,256,1<<63,M64):
            for operand in operands:
                for word in (0,1,0x7fffffff,0x80000000,M32):
                    actual=fn(key,word,0x197c0000) if operand is None else fn(key,operand,word,0x197c0000)
                    assert actual==formula(kind,key,operand,word,0x197c0000);formula_checks+=1
    for recipe in ('fork_nonzero_reverse_switch_v1','fork_zero_rdi_switch_v1'):
        for preferred in (0,1,0x180000000,0x198e58e5e,0x198e7c4de,M64):
            for word in (0,1,0x7fffffff,0x80000000,M32):assert model.switch_dispatch(recipe,preferred,word)==switch_formula(recipe,preferred,word);formula_checks+=1
    negatives=[]
    def reject(label,h,switch=False,profile_only=False):
        p=model.recognize_switch(h['graph']) if switch else model.recognize_following(h['graph'],h['mode'])
        assert not p['supported'] or profile_only and not p.get('repair_profile',{}).get('supported'),label
        negatives.append({'label':label,'reason':p.get('reason') or p['repair_profile']['reason']})
    for path in switch_paths:
        h=reports[path]
        for field in ('truncated','edge','byte'):
            q=deepcopy(h)
            if field=='truncated':q['graph']['truncated']=True
            elif field=='edge':q['graph']['edges'].pop()
            else:q['graph']['blocks'][0]['instructions'][0]['bytes']='90'
            reject(h['root_rva']+': '+field,q,True)
    reps={}
    for path in following:
        h=reports[path]
        if h['recognition']['supported']:reps.setdefault(h['recognition']['recipe'],h)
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
    reject('DWORD-key1-low-write',insert(reps['layout_constant_dword_reverse_v1'],'word_xor','40b711'))
    reject('ADD-flags-clobber-before-save',insert(reps['r10_add64_flags_v1'],'flags_save','f8'))
    for mnemonic,code in [('rep movsb','f348a5'),('cld','fd'),('popfq','90')]:
        q=deepcopy(reps['r10_frame_qword_v1']);row=next(r for b in q['graph']['blocks'] for r in b['instructions'] if r['mnemonic']==mnemonic)
        ins=next(decoder.disasm(bytes.fromhex(code),int(row['rva'],16)));row.update(bytes=code,mnemonic=ins.mnemonic,operands=ins.op_str)
        reject('R10-repair-'+mnemonic,q,profile_only=True)
    output_paths=[OUT/'summary.json',FIX/'summary.json']+[ROOT/m['path'] for m in s['cases']+f['cases']]+[ROOT/p for p in paths]
    result={'passed':True,'validator_sha256':sha(Path(__file__)),'natural_cases':48,'synthetic_repair_cases':16,'fixed_switch_native_instructions':profile_instructions,
        'different_native_instruction_addresses':len(native),'relative_edges':edges,'live_register_spans':spans,'retained_flags_spans':flags_spans,'metadata_adjustments':metadata,
        'literal_r10_repair_profile_instances_reviewed':repair_profiles,'mathematical_samples_per_case':16,**stats,'formula_boundary_cases':formula_checks,
        'synthetic_negative_fixtures':negatives,'recipe_case_counts':dict(counts),'synthetic_repair_geometry':geometry,
        'independent_helpers':[{'path':str((TOOLS/n).relative_to(ROOT)),'sha256':sha(TOOLS/n)} for n in ('validate_layout_chain.py','validate_source_forks.py','validate_mixed_width.py','validate_layout_transports.py','validate_core_static.py','validate_flag_flow.py','validate_branch_streams.py')],
        'outputs_sha256':{str(p.relative_to(ROOT)):sha(p) for p in output_paths},
        'limits':'Natural conditional static continuations and separately labelled synthetic repair fixtures. No actual U, runtime native interpretation, game/DLL execution, host memory, recovered gameplay windows or performance acceptance.'}
    safe_json(result);(OUT/'validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('outputs_sha256','independent_helpers','synthetic_negative_fixtures','recipe_case_counts','synthetic_repair_geometry')},ensure_ascii=False))


if __name__=='__main__':main()
