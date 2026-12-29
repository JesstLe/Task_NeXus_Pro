"""Independent source-switch, Boolean refinement and byte-shadow checks."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-source-forks'
sys.path[:0]=[str(TOOLS),str(TOOLS/'python')]
import capstone as cs
from capstone.x86 import X86_OP_IMM
from validate_core_static import manual_pe,independent_offset,safe_json
from validate_flag_flow import number,evaluate,flatten,shadow_read,shadow_store,flag_word,random_word
from validate_branch_streams import environment
from validate_layout_transports import family_writes
from validate_mixed_width import formula as previous_formula,opaque_symbols,sub_flags
from stack_logic_model import term
import source_fork_model as model

M64=(1<<64)-1


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def rol(n,bits,count):
    text=f'{n%(1<<bits):0{bits}b}';return int(text[count:]+text[:count],2)
def swap(n):return struct.unpack('<I',struct.pack('>I',n%(1<<32)))[0]


def switch_formula(kind,preferred,word):
    n=word^(preferred%(1<<32))
    if kind=='rdi_to_r10_source_switch_v1':n=rol(((0x7b12712e-swap(n))%(1<<32))^0x4ff36434,32,29);anchor=0x198af5a0
    else:
        assert kind=='forward_source_reset_v1'
        n=rol(0x0f2f007a-n,32,1);anchor=0x1987173f
    signed=struct.unpack('<i',struct.pack('<I',n))[0]
    return {'normalized_key_hex':hex(preferred),'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(anchor+signed),'rolling_key_hex':hex(preferred^n)}


def formula(kind,key,operand,word,target):
    if kind=='r10_context_qword_v1':
        slot=(254-rol((operand^(key%256))-1,8,7))%256;intermediate=key^slot
        n=(swap((word^(intermediate%(1<<32)))-1)+1)%(1<<32)
        extra={'frame_offset_bytes':slot,'key_after_operand_hex':hex(intermediate)}
    elif kind=='r10_constant_qword_v1':
        value=((operand^key)+3)&M64;intermediate=key^value
        n=rol(swap(word^(intermediate%(1<<32)))^0x226d6de1,32,3)^0x6f5e0aa9
        extra={'decoded_value_hex':hex(value),'key_after_operand_hex':hex(intermediate)}
    else:return previous_formula(kind,key,operand,word,target)
    signed=struct.unpack('<i',struct.pack('<I',n))[0]
    return {**extra,'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(intermediate^n)}


def initial_environment(case,sample):
    env=environment(case['boolean_value'],case['S_mod16'],sample);defs=case['initial']['symbol_definitions'];done=set();active=set()
    nonzero=[1,2,M64,M64-1,1<<63,(1<<32)-1,1<<32,1<<16]
    def resolve(symbol):
        if symbol in done or symbol not in defs:return
        assert symbol not in active;active.add(symbol);d=defs[symbol];r=d['record'];kind=d['kind']
        if kind=='external_snapshot':
            assert case['boolean_value']==1
            env[symbol]=0 if case['condition']['predicate_bit']==1 else nonzero[sample] if sample<len(nonzero) else max(1,random_word(symbol,env))
        elif kind=='logical_flags':
            for dep in opaque_symbols(r['result_term']):resolve(dep)
            value=evaluate(r['result_term'],env);flag_word(r,'logical',0,0,value,64,env)
        elif kind=='shift_flags':
            p=d['projection']
            for dep in opaque_symbols(p['normalized_source']):resolve(dep)
            a=evaluate(p['normalized_source'],env);b=p['effective_count'];value=a>>b
            assert value==evaluate(p['result_term'],env)
            flag_word(r,'shr',a,b,value,64,env)
        elif kind=='arithmetic_flags':
            p=r['arithmetic_definition']
            assert p['operation']=='sub64'
            for dep in opaque_symbols(p):resolve(dep)
            sub_flags(r,evaluate(p['left_term'],env),evaluate(p['right_term'],env),env)
        else:raise AssertionError(kind)
        active.remove(symbol);done.add(symbol)
    for symbol in defs:resolve(symbol)
    return env


def main():
    s=read(OUT/'summary.json')
    for item in s['helper_hashes']+s['dependencies']:assert sha(ROOT/item['path'])==item['sha256'],item['path']
    old=read(ROOT/'artifacts/game-research/core-mixed/validation.json')
    for path,expected in old['outputs_sha256'].items():assert sha(ROOT/path)==expected
    raw=Path(s['source']['path']).read_bytes();assert hashlib.sha256(raw).hexdigest()==s['source']['sha256']
    pe,directories=manual_pe(raw);start,length=directories[5];at=independent_offset(pe,start,length);end=at+length;relocations={}
    while at<end:
        page,size=struct.unpack_from('<II',raw,at);assert size>=8 and size%2==0 and at+size<=end
        for slot in range(at+8,at+size,2):
            value=struct.unpack_from('<H',raw,slot)[0];relocations[page+(value&4095)]=value>>12
        at+=size
    assert at==end
    decoder=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64);decoder.detail=True
    cases=[read(ROOT/m['path']) for m in s['cases']]
    assert len(cases)==48 and len({c['id'] for c in cases})==48
    assert {(c['boolean_value'],c['S_mod16'],c['condition']['predicate_bit']) for c in cases}=={(0,a,None) for a in range(16)}|{(1,a,b) for a in range(16) for b in (0,1)}
    following_paths={r['handler_file'] for c in cases for r in c['steps']}|{c['frontier']['handler_file'] for c in cases}
    switch_paths={c['initial']['source_switch']['handler_file'] for c in cases}
    paths=sorted(following_paths|switch_paths);reports={};native={};edges=spans=flag_spans=metadata=profile_instructions=0
    for path in paths:
        h=read(ROOT/path);reports[path]=h;g=h['graph'];p=h['recognition']
        assert (model.recognize_switch(g) if path in switch_paths else model.recognize_following(g,h['mode']))==p
        local={}
        for b in g['blocks']:
            for r in b['instructions']:
                code=bytes.fromhex(r['bytes']);rva=int(r['rva'],16);pos=independent_offset(pe,rva,len(code))
                assert (int(r['file_offset'],16),raw[pos:pos+len(code)])==(pos,code)
                ins=list(decoder.disasm(code,rva));assert len(ins)==1
                assert (ins[0].mnemonic,ins[0].op_str,ins[0].size)==(r['mnemonic'],r['operands'],len(code))
                assert int(r['va'],16)==int(pe['image_base'],16)+rva
                assert r['rva'] not in native or native[r['rva']]==r
                native[r['rva']]=r;local[r['rva']]=ins[0]
        for edge in g['edges']:
            ins=local[edge['from']];assert ins.group(cs.CS_GRP_JUMP) and ins.operands[0].type==X86_OP_IMM
            assert int(edge['to'],16)==(ins.address+ins.size if edge['kind']=='conditional_fallthrough' else ins.operands[0].imm);edges+=1
        if not p['supported']:continue
        if path in switch_paths:
            rows=[r for b in g['blocks'] for r in b['instructions']]
            text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
            expected=('199d9391295934162ad0b341eee25d1ad861c3e27bf5032af8b83d7464bb27dc',46) if h['root_rva']=='0x198a493b' else ('a39918f1179328f288099cd4e45c960294a06194b54b74336aaca9a421aa2fb5',52)
            assert (hashlib.sha256(text.encode()).hexdigest(),len(rows))==expected;profile_instructions+=len(rows)
            field=int(p['delta_field_rva'],16);pos=independent_offset(pe,field,8);assert relocations[field]==10 and raw[pos:pos+8]==bytes(8)
            assert all(b['stop']=='direct_jump' for b in g['blocks'][:-1])
            continue
        blocks={b['rva']:b for b in g['blocks']};rows=[r for name in p['selected_candidate_block_rvas'] for r in blocks[name]['instructions']]
        for point in p['checkpoints'].values():assert rows[point['index']]==point['instruction']
        for guard in p['live_register_guards']:
            assert [r['rva'] for r in rows[slice(*guard['span'])] if guard['family'] in family_writes(local[r['rva']])]==guard['writes'];spans+=1
        for f in p['retained_flags_spans']:
            a,b=[p['checkpoints'][f[k]]['index'] for k in ('from','to')]
            assert not any(family_writes(local[r['rva']])&{'rflags','eflags'} for r in rows[a+1:b]);flag_spans+=1
        for change in p['register_effect_adjustments']:
            ins=local[change['rva']];assert family_writes(ins)=={'rdx'}
            assert change['capstone_writes']==[ins.reg_name(n) for n in ins.regs_access()[1]];metadata+=1
    counts=Counter();step_checks=reads=stores=ja=initial_bytes=switch_checks=refinement_checks=0;contracts=[]
    for meta,c in zip(s['cases'],cases):
        assert sha(ROOT/meta['path'])==meta['sha256'] and meta['condition']==c['condition']
        bv,residue=c['boolean_value'],c['S_mod16'];bit=c['condition']['predicate_bit']
        parent=read(ROOT/c['initial']['parent_file']);old_state=parent['frontier']['state']
        assert sha(ROOT/c['initial']['parent_file'])==c['initial']['parent_sha256']
        assert c['initial']['symbol_definitions']==parent['symbol_definitions']
        assert len(c['steps'])==meta['projected_steps']==(20 if bv==0 else 44)
        assert c['constraints']==parent['constraints'] and not c['conditional_external_reads']
        if bv:
            assert c['condition']['predicate']==parent['steps'][8]['derived_predicate']
            assert c['condition']['U_condition']==('U==0' if bit else 'U!=0')
        else:assert bit is None and c['condition']['U_condition'] is None and c['initial']['refinement_audit']['changed_cells']==0
        switch=c['initial']['source_switch'];h=reports[switch['handler_file']];p=h['recognition']
        assert sha(ROOT/switch['handler_file'])==switch['handler_sha256'] and switch['input_state']==old_state
        assert switch['next_contract']=={k:p[k] for k in ('mode','source_register','saved_cursor_register','key_register','target_register','dispatch_form')}
        for sample in range(16):
            p=reports[switch['handler_file']]['recognition']
            env=initial_environment(c,sample);memory=flatten(parent['final_memory'],env)
            saved,F=old_state['saved_cursor_offset_from_S'],old_state['frame_offset_from_S']
            pointer=shadow_read(memory,saved,8);assert pointer==number(switch['pointer_value'],env)
            preferred=(pointer-random_word('DIR64_load_delta',env))&M64
            assert preferred==(0x192b752d6 if bv==0 else 0x198e6187a if bit else 0x198e61794)
            field=int(p['delta_field_rva'],16);pos=independent_offset(pe,field,8)
            assert switch['relocation']=={'field_rva':hex(field),'type':10,'raw_hex':'00'*8,'file_offset':hex(pos)}
            rva=preferred-int(pe['image_base'],16);pos=independent_offset(pe,rva,4);word=int.from_bytes(raw[pos:pos+4],'little')
            assert switch['source_read']=={'rva':hex(rva),'bytes':4,'file_offset':hex(pos),'raw_hex':raw[pos:pos+4].hex()}
            expected=switch_formula(p['recipe'],preferred,word);assert switch['result']==expected
            tail=(env['runtime_image_base']+int(expected['next_target_rva'],16))&M64 if p['dispatch_form'].endswith('_ret') else int(expected['rolling_key_hex'],16)
            residual=switch['native_residual'];assert (residual['offset_from_S'],residual['bytes'],number(residual['value'],env))==(F-8,8,tail)
            old_value=shadow_read(memory,F-8,8)
            assert (residual['overwritten'] is None and old_value is None) or number(residual['overwritten'],env)==old_value
            shadow_store(memory,F-8,8,tail)
            state={'handler_rva':expected['next_target_rva'],'source_cursor_rva':hex(rva+4),'rolling_key_hex':expected['rolling_key_hex'],
                   'saved_cursor_offset_from_S':saved+8,'frame_offset_from_S':F}
            assert switch['output_state']==c['initial']['state']==state
            assert flatten(c['initial']['memory'],env)==memory
            initial_bytes+=len(memory);switch_checks+=1
            if bv:refinement_checks+=1
            for j,row in enumerate(c['steps']):
                assert row['step']==j and row['input_state']==state
                h=reports[row['handler_file']];p=h['recognition'];kind=row['recipe'];op=row['named_operation']
                assert sha(ROOT/row['handler_file'])==row['handler_sha256'] and p['recipe']==kind and h['root_rva']==state['handler_rva']
                assert row['value_bytes']==8 and op in ('transport','frame','constant','add')
                width=row['operand_bytes'];cursor=int(state['source_cursor_rva'],16);saved,F=state['saved_cursor_offset_from_S'],state['frame_offset_from_S']
                positions=([(cursor,width)] if width else [])+[(cursor+width,4)]
                assert len(positions)==len(row['source_reads'])
                for r,(rva,size) in zip(row['source_reads'],positions):
                    pos=independent_offset(pe,rva,size)
                    assert (r['rva'],int(r['file_offset'],16),r['bytes'],r['raw_hex'])==(hex(rva),pos,size,raw[pos:pos+size].hex())
                operand=int.from_bytes(bytes.fromhex(row['source_reads'][0]['raw_hex']),'little') if width else None
                word=int.from_bytes(bytes.fromhex(row['source_reads'][-1]['raw_hex']),'little')
                expected=formula(kind,int(state['rolling_key_hex'],16),operand,word,int(state['handler_rva'],16));assert row['result']==expected
                expected_reads=[]
                if op=='constant':new=saved-8;outputs=[(new,int(expected['decoded_value_hex'],16),'constant_push')]
                elif op=='add':
                    a,b=shadow_read(memory,saved,8),shadow_read(memory,saved+8,8);assert a is not None and b is not None
                    value=(a+b)&M64;flags=flag_word(row['effects'][1]['value'],'add',a,b,value,64,env)
                    expected_reads=[(saved,a),(saved+8,b)];new=saved;outputs=[(saved+8,value,'add64_result'),(saved,flags,'add64_flags')]
                else:
                    at=F+expected['frame_offset_bytes'] if op=='frame' else saved;value=shadow_read(memory,at,8);assert value is not None
                    expected_reads=[(at,value)];new=saved-8 if op=='frame' else saved+8
                    outputs=[(new if op=='frame' else F+expected['frame_offset_bytes'],value,'frame_qword_push' if op=='frame' else 'qword_frame_transport')]
                assert len(expected_reads)==len(row['value_reads'])
                for r,(at,v) in zip(row['value_reads'],expected_reads):assert (r['offset_from_S'],r['bytes'],number(r['value'],env))==(at,8,v);reads+=1
                condition=row['branch_condition']
                if condition:
                    diff=new-F-320;assert diff>0
                    assert (condition['difference_bytes'],condition['CF'],condition['ZF'],condition['JA_taken'],condition['new_frame_offset_from_S'])==(diff,0,0,True,F);ja+=1
                assert row['frame_repair'] is None and row['memory_copy'] is None and row['conditional_external_read'] is None
                ret=p['checkpoints']['dispatch']['instruction']['mnemonic']=='ret'
                tail=(env['runtime_image_base']+int(expected['next_target_rva'],16))&M64 if ret else int(expected['rolling_key_hex'],16)
                outputs.append((F-8,tail,'native_dispatch_residual' if ret else 'native_key_residual'))
                assert len(outputs)==len(row['effects'])
                for r,(at,v,purpose) in zip(row['effects'],outputs):
                    assert (r['offset_from_S'],r['bytes'],r['purpose'],number(r['value'],env))==(at,8,purpose,v)
                    before=shadow_read(memory,at,8)
                    assert (r['overwritten'] is None and before is None) or r['overwritten'] is not None and number(r['overwritten'],env)==before
                    shadow_store(memory,at,8,v);stores+=1
                state={'handler_rva':expected['next_target_rva'],'source_cursor_rva':hex(cursor+width+4),'rolling_key_hex':expected['rolling_key_hex'],
                       'saved_cursor_offset_from_S':new,'frame_offset_from_S':F}
                assert row['output_state']==state;step_checks+=1
                if sample==0:counts[kind]+=1
            assert c['frontier']['reason']=='no_reviewed_stage_recipe' and state==c['frontier']['state'] and flatten(c['final_memory'],env)==memory
        contracts.append({'id':c['id'],'condition':c['condition']['U_condition'],'mode':c['mode'],'state':c['frontier']['state']})
    formulas=0
    for kind,fn,operands in [('r10_context_qword_v1',model.r10_dispatch,range(256)),('r10_constant_qword_v1',model.r10_constant_dispatch,[0,1,2,1<<63,M64-1,M64])]:
        for key in (0,1,255,256,1<<63,M64):
            for operand in operands:
                for word in (0,1,0x7fffffff,0x80000000,0xffffffff):assert fn(key,operand,word,0x197c0000)==formula(kind,key,operand,word,0x197c0000);formulas+=1
    for recipe in ('rdi_to_r10_source_switch_v1','forward_source_reset_v1'):
        for preferred in (0,1,0x180000000,0x192b752d6,0x198e6187a,M64):
            for word in (0,1,0x7fffffff,0x80000000,0xffffffff):assert model.switch_dispatch(recipe,preferred,word)==switch_formula(recipe,preferred,word);formulas+=1
    fixtures=[]
    def reject(label,h,switch=False):
        p=model.recognize_switch(h['graph']) if switch else model.recognize_following(h['graph'],h['mode'])
        assert not p['supported'],label;fixtures.append({'label':label,'reason':p['reason']})
    for path in switch_paths:
        h=reports[path]
        for field in ('truncated','edge','byte'):
            changed=deepcopy(h)
            if field=='truncated':changed['graph']['truncated']=True
            elif field=='edge':changed['graph']['edges'].pop()
            else:changed['graph']['blocks'][0]['instructions'][0]['bytes']='90'
            reject(h['root_rva']+': '+field,changed,True)
    reps={}
    for path in following_paths:
        h=reports[path]
        if h['recognition']['supported']:reps.setdefault(h['recognition']['recipe'],h)
    def insert(h,label,code):
        changed=deepcopy(h);before=h['recognition']['checkpoints'][label]['instruction']['rva'];ins=next(decoder.disasm(bytes.fromhex(code),0xf0000000))
        record={'rva':hex(ins.address),'va':hex(ins.address+int(pe['image_base'],16)),'file_offset':'0x0','bytes':code,'mnemonic':ins.mnemonic,'operands':ins.op_str}
        for b in changed['graph']['blocks']:
            for i,r in enumerate(b['instructions']):
                if r['rva']==before:b['instructions'].insert(i,record);return changed
        raise AssertionError('Missing fixture point')
    for kind,h in reps.items():
        changed=deepcopy(h);changed['graph']['truncated']=True;reject(kind+': bound',changed)
        reject(kind+': extra-push',insert(h,'word_xor','56'));reject(kind+': extra-store',insert(h,'word_xor','488918'))
        if h['recognition']['conditional_candidates']:reject(kind+': flags-clobber',insert(h,'guard_ja','f9'))
    reject('R10-live-source-low-write',insert(reps['r10_context_qword_v1'],'word_xor','41b201'))
    reject('R11-live-key-low-write',insert(reps['r10_context_qword_v1'],'word_xor','41b301'))
    c=next(c for c in cases if c['boolean_value']==1);P=c['condition']['predicate']['projection_term'];U=c['condition']['predicate']['input_term']
    refinement_fixtures=0
    for bit in (0,1):
        assert model.refine_term(P,P,bit)=={'op':'const','hex':hex(bit)}
        assert model.refine_term(U,P,bit)==U and model.refine_term(P['arg'],P,bit)==P['arg']
        other={**P,'lsb':5};assert model.refine_term(other,P,bit)==other
        refinement_fixtures+=4
    for bad in (-1,2):
        try:model.refine_term(P,P,bad)
        except ValueError:refinement_fixtures+=1
        else:raise AssertionError('Invalid predicate accepted')
    result={'passed':True,'validator_sha256':sha(Path(__file__)),'cases':48,'source_switch_profiles':2,'fixed_profile_native_instructions':profile_instructions,
        'different_reached_following_roots':len(following_paths),'different_native_instruction_addresses_including_switches':len(native),
        'relative_edges':edges,'live_register_spans':spans,'retained_flags_spans':flag_spans,'metadata_adjustments':metadata,
        'mathematical_samples_per_case':16,'initial_shadow_byte_checks':initial_bytes,'switch_contract_checks':switch_checks,
        'predicate_memory_equivalence_checks':refinement_checks,'step_formula_checks':step_checks,'shadow_value_reads':reads,'shadow_store_checks':stores,'geometry_ja_checks':ja,
        'formula_boundary_cases':formulas,'predicate_refinement_fixtures':refinement_fixtures,'synthetic_negative_fixtures':fixtures,'recipe_case_counts':dict(counts),'next_contracts':contracts,
        'independent_helpers':[{'path':str((TOOLS/n).relative_to(ROOT)),'sha256':sha(TOOLS/n)} for n in ('validate_source_forks.py','validate_mixed_width.py','validate_layout_transports.py','validate_core_static.py','validate_flag_flow.py','validate_branch_streams.py')],
        'outputs_sha256':{str(p.relative_to(ROOT)):sha(p) for p in [OUT/'summary.json']+[ROOT/m['path'] for m in s['cases']]+[ROOT/p for p in paths]},
        'limits':'Fixed conditional static projections, not arbitrary native interpretation or real U sampling. No game/DLL execution, host memory access, gameplay method/window proof, server implementation or performance acceptance.'}
    safe_json(result);(OUT/'validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('outputs_sha256','independent_helpers','recipe_case_counts','next_contracts','synthetic_negative_fixtures')},ensure_ascii=False))


if __name__=='__main__':main()
