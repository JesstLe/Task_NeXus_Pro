"""Raw-byte and independent byte-shadow checks of the seven loader continuations."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-loader-follow'
sys.path[:0]=[str(TOOLS),str(TOOLS/'python')]
import capstone as cs
from capstone.x86 import X86_OP_IMM
from validate_core_static import manual_pe,independent_offset,safe_json
from validate_flag_flow import number,flatten,shadow_read,shadow_store,flag_word,random_word
from validate_layout_transports import family_writes
from validate_entry_role import load_environment
from validate_add32 import formula as old_formula,switch_formula
from stack_logic_model import term
import loader_follow_model as model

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


def formula(kind,key,operand,word,target):
    if kind=='r10_cursor_push_v1':
        n=rotate(0x40c603db-(word^(key&M32)),32,31)+1
        return result(key,n,target)
    if kind=='reverse_dword_transport_v1':
        slot=operand^(key&255);slot=(slot-0x11)%256;slot=(-slot)%256;slot^=0xcf;slot=(~slot)%256
        intermediate=key^slot
        n=rotate((~(word^(intermediate&M32)))+1,32,31)
        n=struct.unpack('<I',struct.pack('>I',(-n-0x1561602d)&M32))[0]
        return {**result(intermediate,n,target),'frame_offset_bytes':slot,'key_after_operand_hex':hex(intermediate)}
    if kind=='rdi_nor32_flags_v1':
        n=rotate((word^(key&M32))-0x19d60882,32,1)^0x6e027459
        n=rotate(n+0x737917db,32,29)-0x2d7d4160
        return result(key,n,target)
    return old_formula(kind,key,operand,word,target)


def main():
    s=read(OUT/'summary.json')
    for item in s['helper_hashes']+s['dependencies']:assert sha(ROOT/item['path'])==item['sha256'],item['path']
    prior=read(ROOT/'artifacts/game-research/core-entry-role/validation.json')
    assert prior['passed'] and prior['validator_sha256']==sha(TOOLS/'validate_entry_role.py')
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
    reports={};native={};edges=spans=flags_spans=adjustments=repair_profiles=switch_native=0
    for path in paths:
        h=read(ROOT/path);reports[path]=h;g=h['graph'];p=h['recognition']
        assert model.recognize_following(g,h['mode'])==p
        local={}
        for b in g['blocks']:
            for r in b['instructions']:
                code=bytes.fromhex(r['bytes']);rva=int(r['rva'],16);pos=independent_offset(pe,rva,len(code))
                assert pos is not None and (int(r['file_offset'],16),raw[pos:pos+len(code)])==(pos,code)
                ins=list(decoder.disasm(code,rva));assert len(ins)==1 and (ins[0].mnemonic,ins[0].op_str,ins[0].size)==(r['mnemonic'],r['operands'],len(code))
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
            ins=local[change['rva']];assert family_writes(ins)=={'rdx'};adjustments+=1
        if p.get('repair_profile',{}).get('supported'):
            q=p['repair_profile'];rows=[r for name in q['block_rvas'] for r in blocks[name]['instructions']]
            text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
            expected=(36,'39538feca651dd2582ac51faa39ed5b86f479933239c2874b582e0c4d55a9234') if q['kind']=='literal_r10_target_frame_repair_v1' else (29,'1907b29a27f7bfb9ed908efd0c5bd8a7c395f557a2fbaac7c699e0a599dc6937')
            assert (len(rows),hashlib.sha256(text.encode()).hexdigest())==expected;repair_profiles+=1
    stats=Counter();aliases={'alias_known_byte_counts':Counter()};recipe_counts=Counter();data_rows=[]
    for meta,c in zip(s['cases'],cases):
        assert sha(ROOT/meta['path'])==meta['sha256']
        parent=read(ROOT/c['initial']['parent_file']);assert sha(ROOT/c['initial']['parent_file'])==c['initial']['parent_sha256']
        reason=c['constraints']['reason'];mode=c['mode'];bit=c['condition']['predicate_bit']
        assert c['S_mod16']==0 and c['boolean_value']==int(reason!=1)
        assert c['initial']['symbol_definitions']==parent['symbol_definitions'] and c['initial']['memory']==parent['memory']
        assert c['condition']==parent['condition'] and c['constraints']=={k:parent[k] for k in ('reason','reason_name','bindings','assumptions')}
        assert len(c['steps'])==meta['projected_steps']==(85 if reason==1 else 3 if bit==0 else 2)
        assert all(c['symbol_definitions'][name]==definition for name,definition in parent['symbol_definitions'].items())
        assert not c['conditional_external_reads'] and not any(r['conditional_external_read'] for r in c['steps'])
        for sample in range(16):
            env=load_environment(parent,reason,sample,parent['symbol_definitions'],aliases)
            memory=flatten(parent['memory'],env);state=parent['state'];stats['initial_shadow_bytes']+=len(memory)
            for j,row in enumerate(c['steps']):
                assert row['step']==j and row['input_state']==state
                h=reports[row['handler_file']];p=h['recognition'];kind=row['recipe'];op=row['named_operation'];width=row['operand_bytes'];size=row['value_bytes']
                assert sha(ROOT/row['handler_file'])==row['handler_sha256'] and p['recipe']==kind and h['root_rva']==state['handler_rva']
                cursor=int(state['source_cursor_rva'],16);saved,F=state['saved_cursor_offset_from_S'],state['frame_offset_from_S'];reverse=mode in ('reverse','rdi_reverse')
                if op=='source_reset':
                    pointer=shadow_read(memory,saved,8);preferred=(pointer-random_word('DIR64_load_delta',env))&M64
                    assert preferred==int(row['source_reset']['preferred_pointer_hex'],16)==0x192b69484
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
                    value=int(expected['decoded_value_hex'],16) if size==8 else expected['decoded_value_u32'];new=saved-size
                    outputs=[(new,size,value,'constant_push')]
                elif op=='cursor':new=saved-8;outputs=[(new,8,env['S']+saved,'saved_cursor_push')]
                elif op=='nor32':
                    a,b=shadow_read(memory,saved,4),shadow_read(memory,saved+4,4)
                    value=(a|b)^M32;r=row['effects'][1]['value'];flag=flag_word(r,'logical',a,b,value,32,env)
                    assert a==b==reason^M32 and value==reason and ((flag>>6)&1)==int(reason==0)
                    assert r['arithmetic_width_bits']==32 and r['known_arithmetic_bits']['SF']==0
                    assert c['symbol_definitions'][r['symbol']]=={'kind':'logical_flags32','record':r,'bits':32}
                    new=saved-4;outputs=[(new+8,4,value,'nor32_result'),(new,8,flag,'nor32_flags')]
                    expected_reads=[(saved,4,a),(saved+4,4,b)];stats['notification_nor32_checks']+=1
                elif op=='add':
                    a,b=shadow_read(memory,saved,8),shadow_read(memory,saved+8,8);value=(a+b)&M64;r=row['effects'][1]['value']
                    flag=flag_word(r,'add',a,b,value,64,env)
                    assert c['symbol_definitions'][r['symbol']]=={'kind':'addition_flags','record':r,'operand_terms':[term(x['value']) for x in row['value_reads']],'bits':64}
                    new=saved;outputs=[(saved+8,8,value,'add64_result'),(saved,8,flag,'add64_flags')];expected_reads=[(saved,8,a),(saved+8,8,b)]
                elif op in ('transport','frame'):
                    at=F+expected['frame_offset_bytes'] if op=='frame' else saved;value=shadow_read(memory,at,size);assert value is not None
                    expected_reads=[(at,size,value)];new=saved-size if op=='frame' else saved+size
                    outputs=[(new if op=='frame' else F+expected['frame_offset_bytes'],size,value,'frame_value_push' if op=='frame' else 'frame_transport_'+str(size)+'B')]
                    if size==4:
                        assert mode=='reverse' and op=='transport' and at==76 and expected['frame_offset_bytes']==0
                        read_def=next(d['record'] for d in c['initial']['symbol_definitions'].values() if d['kind']=='conditional_dword_read')
                        V=number(read_def['value'],env);assert value==(V-1)&M32
                        assert term(row['value_reads'][0]['value'])==term(parent['memory']['76']['value'])
                        stats['V_minus_one_dword_transport_checks']+=1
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
                for r,(at,n,value,purpose) in zip(row['effects'],outputs):
                    assert (r['offset_from_S'],r['bytes'],r['purpose'],number(r['value'],env))==(at,n,purpose,value)
                    before=shadow_read(memory,at,n)
                    assert (before is None and r['overwritten'] is None) or r['overwritten'] is not None and number(r['overwritten'],env)==before
                    shadow_store(memory,at,n,value);stats['shadow_store_checks']+=1
                state={'handler_rva':expected['next_target_rva'],'source_cursor_rva':hex(source_rva+4 if op=='source_reset' else cursor+(-width-4 if reverse else width+4)),
                       'rolling_key_hex':expected['rolling_key_hex'],'saved_cursor_offset_from_S':new,'frame_offset_from_S':F}
                assert row['output_state']==state;stats['conditional_step_checks']+=1
                if sample==0:recipe_counts[kind]+=1
            assert state==c['frontier']['state'] and c['frontier']['reason']=='no_reviewed_stage_recipe' and flatten(c['final_memory'],env)==memory
        data_rows.append({'id':c['id'],'reason':reason,'steps':len(c['steps']),'next':c['frontier']['state']})
    formulas=0
    for kind,fn in [('r10_cursor_push_v1',model.r10_cursor_dispatch),('rdi_nor32_flags_v1',model.rdi_nor32_dispatch)]:
        for key in (0,1,255,256,1<<63,M64):
            for word in (0,1,0x7fffffff,0x80000000,M32):
                assert fn(key,word,0x197c0000)==formula(kind,key,None,word,0x197c0000);formulas+=1
    for key in (0,1,255,256,0x100000001,M64):
        for operand in range(256):
            for word in (0,M32):
                actual=model.reverse_transport32_dispatch(key,operand,word,0x197c0000)
                assert actual==formula('reverse_dword_transport_v1',key,operand,word,0x197c0000)
                assert int(actual['rolling_key_hex'],16)>>32==key>>32;formulas+=1
    # Representative recognizer mutations must fail with correctly decoded bytes.
    reps={}
    for h in reports.values():
        if h['recognition']['supported']:reps.setdefault(h['recognition']['recipe'],h)
    negatives=[]
    def reject(label,h):
        proof=model.recognize_following(h['graph'],h['mode']);assert not proof['supported'],label;negatives.append({'label':label,'reason':proof['reason']})
    def insert(h,label,code):
        q=deepcopy(h);before=h['recognition']['checkpoints'][label]['instruction']['rva'];ins=next(decoder.disasm(bytes.fromhex(code),0xf0000000))
        row={'rva':hex(ins.address),'va':hex(ins.address+int(pe['image_base'],16)),'file_offset':'0x0','bytes':code,'mnemonic':ins.mnemonic,'operands':ins.op_str}
        for b in q['graph']['blocks']:
            for i,r in enumerate(b['instructions']):
                if r['rva']==before:b['instructions'].insert(i,row);return q
        raise AssertionError('No fixture point')
    for kind in ('r10_cursor_push_v1','reverse_dword_transport_v1','rdi_nor32_flags_v1'):
        h=reps[kind];q=deepcopy(h);q['graph']['truncated']=True;reject(kind+':bound',q)
        reject(kind+':extra-store',insert(h,'word_xor','488918'))
        reject(kind+':extra-push',insert(h,'word_xor','56'))
        if h['recognition']['conditional_candidates']:reject(kind+':JA-flags',insert(h,'guard_ja','f9'))
    reject('cursor:captured-rdx-clobber',insert(reps['r10_cursor_push_v1'],'stack_store','33d2'))
    reject('transport:offset-register-clobber',insert(reps['reverse_dword_transport_v1'],'frame_store','4533d2'))
    reject('NOR32:saved-flags-clobber',insert(reps['rdi_nor32_flags_v1'],'flags_save','f9'))
    for label,field in [('width','source_load'),('advance','saved_advance')]:
        h=deepcopy(reps['reverse_dword_transport_v1']);point=h['recognition']['checkpoints'][field]['instruction']['rva']
        code='498b28' if label=='width' else '4981c008000000';ins=next(decoder.disasm(bytes.fromhex(code),0))
        for block in h['graph']['blocks']:
            for row in block['instructions']:
                if row['rva']==point:row.update(bytes=code,mnemonic=ins.mnemonic,operands=ins.op_str)
        reject('transport:wrong-'+label,h)
    for field in ('truncated','edge','byte'):
        h=deepcopy(reps['r10_source_reset_v1'])
        if field=='truncated':h['graph']['truncated']=True
        elif field=='edge':h['graph']['edges'].pop()
        else:h['graph']['blocks'][0]['instructions'][0]['bytes']='90'
        reject('reset:'+field,h)
    result_record={'passed':True,'validator_sha256':sha(Path(__file__)),'cases':7,'new_conditional_step_instances':100,
      'different_native_instruction_addresses':len(native),'relative_edges':edges,'live_register_spans':spans,'retained_flags_spans':flags_spans,
      'metadata_adjustments':adjustments,'literal_repair_profiles_reviewed':repair_profiles,'fixed_reset_native_instructions':switch_native,
      'mathematical_samples_per_case':16,**stats,'known_stack_alias_byte_counts':dict(aliases['alias_known_byte_counts']),
      'formula_boundary_cases':formulas,'synthetic_negative_fixtures':negatives,'recipe_case_counts':dict(recipe_counts),'frontiers':data_rows,
      'independent_helpers':[{'path':rel(TOOLS/n),'sha256':sha(TOOLS/n)} for n in ('validate_entry_role.py','validate_add32.py','validate_dword_read.py','validate_layout_chain.py','validate_source_forks.py','validate_mixed_width.py','validate_layout_transports.py','validate_core_static.py','validate_flag_flow.py','validate_branch_streams.py')],
      'outputs_sha256':{rel(p):sha(p) for p in [OUT/'summary.json']+[ROOT/m['path'] for m in s['cases']]+[ROOT/p for p in paths]},
      'limits':'Seven conditional standard-loader states,100 further named-effect instances. No actual U/V read, DLL execution, arbitrary native interpretation, restored combat method/window or performance proof.'}
    safe_json(result_record);(OUT/'validation.json').write_text(json.dumps(result_record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result_record.items() if k not in ('independent_helpers','outputs_sha256','synthetic_negative_fixtures','recipe_case_counts','frontiers')},ensure_ascii=False))


if __name__=='__main__':main()
