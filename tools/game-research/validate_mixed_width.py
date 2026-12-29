"""Independent fixed-formula and sparse-byte oracles for Phase24.

Synthetic integers exercise conditional projections; no native evaluator,
game/DLL execution, host stack or process memory is involved.
"""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-mixed'
sys.path[:0]=[str(TOOLS),str(TOOLS/'python')]
import capstone as cs
from capstone.x86 import X86_OP_IMM
from validate_core_static import manual_pe,independent_offset,safe_json
from validate_flag_flow import number,evaluate,flatten,shadow_read,shadow_store,flag_word,random_word
from validate_branch_streams import environment
from validate_layout_transports import family_writes
from validate_conditional_follow import formula as previous_formula
from stack_logic_model import term
from word_trace_memory import WordTraceMemory
import mixed_width_model as model

M64=(1<<64)-1


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def formula(kind,key,operand,word,target):
    """Independent bit-string rotations and simplified integer identities."""
    u=lambda n,bits=32:n%(1<<bits)
    def rol(n,bits,count):
        text=f'{u(n,bits):0{bits}b}'
        return int(text[count:]+text[:count],2)
    def swap(n):return struct.unpack('<I',struct.pack('>I',u(n)))[0]
    extra={};intermediate=key
    if kind=='rdi_nand64_flags_v1':n=u(0x2e7b5f39-(swap(word^u(key))^0x2cfc3577))
    elif kind=='forward_constant_word_v1':
        v=rol(0x5ae5-rol((operand^u(key,16))+1,16,15),16,15)
        intermediate=key^v
        n=u(~(word^u(intermediate)^0x15fb0b5e)-0x795f2ae5)^0x1a574895
        extra={'decoded_value_u16':v,'key_after_operand_hex':hex(intermediate)}
    elif kind=='rdi_saved_qword_load_v1':n=swap(~u((word^u(key)^0x2960529c)-1))
    elif kind=='forward_shr64_bytecount_v1':n=swap(u(0x3c5e22bc-u(~(word^u(key))))^0x35df3fb7)
    elif kind=='rdi_nor64_flags_v1':n=swap(~u(rol(0x2ca40333-u(~(word^u(key))),32,2)+1))
    elif kind=='forward_nand64_flags_v1':n=rol(~rol((word^u(key))-0x0ef77863,32,31),32,30)
    elif kind=='rdi_saved_cursor_reset_v1':
        n=rol(rol(swap(rol(word^u(key),32,3))-1,32,1)+1,32,1)^0x3d0a026c
    else:return previous_formula('forward_saved_qword_load_v1' if kind=='forward_saved_qword_ret_v1' else kind,key,operand,word,target)
    signed=struct.unpack('<i',struct.pack('<I',n))[0]
    return {**extra,'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(intermediate^n)}


def sub_flags(record,a,b,env):
    result=(a-b)&M64
    known={'CF':int(a<b),'PF':int((result&255).bit_count()%2==0),'AF':int(bool((a^b^result)&16)),
           'ZF':int(result==0),'SF':result>>63,'OF':int(bool((a^b)&(a^result)&(1<<63)))}
    n=random_word(record['symbol'],env)
    for k,bit in {'CF':0,'PF':2,'AF':4,'ZF':6,'SF':7,'OF':11}.items():n=(n&~(1<<bit))|(known[k]<<bit)
    env[record['symbol']]=n
    return n


def opaque_symbols(t):
    if isinstance(t,dict):
        if t.get('op')=='opaque':yield t['symbol']
        for v in t.values():yield from opaque_symbols(v)
    elif isinstance(t,list):
        for v in t:yield from opaque_symbols(v)


def initial_environment(case,sample):
    env=environment(case['boolean_value'],case['S_mod16'],sample)
    definitions=case['initial']['symbol_definitions'];done=set();active=set()
    corners=[0,1,2,M64,M64-1,1<<63,(1<<32)-1,1<<32]
    def resolve(symbol):
        if symbol in done or symbol not in definitions:return
        assert symbol not in active,'Circular symbolic definition'
        active.add(symbol);d=definitions[symbol];record=d['record']
        if d['kind']=='external_snapshot':env[symbol]=corners[sample] if sample<len(corners) else random_word(symbol,env)
        elif d['kind']=='logical_flags':
            for dependency in opaque_symbols(record['result_term']):resolve(dependency)
            result=evaluate(record['result_term'],env)
            flag_word(record,'logical',0,0,result,64,env)
        else:raise AssertionError('Unreviewed inherited definition '+d['kind'])
        active.remove(symbol);done.add(symbol)
    for symbol in definitions:resolve(symbol)
    return env


def repair_rows(graph,profile):
    blocks={b['rva']:b for b in graph['blocks']}
    return [r for name in profile['block_rvas'] for r in blocks[name]['instructions']]


def main():
    s=read(OUT/'summary.json')
    for item in s['helper_hashes']+s['dependencies']:assert sha(ROOT/item['path'])==item['sha256'],item['path']
    prior=read(ROOT/'artifacts/game-research/core-follow/validation.json')
    for path,expected in prior['outputs_sha256'].items():assert sha(ROOT/path)==expected
    raw=Path(s['source']['path']).read_bytes();assert hashlib.sha256(raw).hexdigest()==s['source']['sha256']
    pe,_=manual_pe(raw)
    decoder=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64);decoder.detail=True
    cases=[read(ROOT/m['path']) for m in s['cases']]
    assert {(c['boolean_value'],c['S_mod16']) for c in cases}=={(b,a) for b in (0,1) for a in range(16)}
    paths=sorted({r['handler_file'] for c in cases for r in c['steps']}|{c['frontier']['handler_file'] for c in cases})
    reports={};native={};edges=spans=flags_spans=metadata=repairs_reviewed=sib_checks=0
    for path in paths:
        h=read(ROOT/path);reports[path]=h;g=h['graph'];p=h['recognition']
        assert model.recognize_mixed(g,h['mode'])==p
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
        for e in g['edges']:
            ins=local[e['from']];assert ins.group(cs.CS_GRP_JUMP) and ins.operands[0].type==X86_OP_IMM
            assert int(e['to'],16)==(ins.address+ins.size if e['kind']=='conditional_fallthrough' else ins.operands[0].imm);edges+=1
        if not p['supported']:continue
        blocks={b['rva']:b for b in g['blocks']}
        rows=[r for name in p['selected_candidate_block_rvas'] for r in blocks[name]['instructions']]
        for checkpoint in p['checkpoints'].values():assert rows[checkpoint['index']]==checkpoint['instruction']
        for guard in p['live_register_guards']:
            assert [r['rva'] for r in rows[slice(*guard['span'])] if guard['family'] in family_writes(local[r['rva']])]==guard['writes'];spans+=1
        for span in p['retained_flags_spans']:
            a,b=[p['checkpoints'][span[k]]['index'] for k in ('from','to')]
            assert not any(family_writes(local[r['rva']])&{'rflags','eflags'} for r in rows[a+1:b]);flags_spans+=1
        for change in p['register_effect_adjustments']:
            ins=local[change['rva']];assert family_writes(ins)=={'rdx'}
            assert change['capstone_writes']==[ins.reg_name(n) for n in ins.regs_access()[1]];metadata+=1
        if p.get('repair_profile',{}).get('supported'):
            rows=repair_rows(g,p['repair_profile'])
            text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
            assert len(rows)==29 and hashlib.sha256(text.encode()).hexdigest()=='1907b29a27f7bfb9ed908efd0c5bd8a7c395f557a2fbaac7c699e0a599dc6937'
            assert [(r['mnemonic'],r['operands']) for r in rows if r['mnemonic'] in ('rep movsb','cld','pushfq','popfq')]==[('pushfq',''),('cld',''),('rep movsb','byte ptr [rdi], byte ptr [rsi]'),('popfq','')]
            repairs_reviewed+=1
        if p['recipe']=='rdi_saved_qword_load_v1':
            code=bytes.fromhex(p['checkpoints']['indirect_load']['instruction']['bytes'])
            rex,opcode,modrm,sib,disp=code
            assert (rex,opcode,modrm>>6,(modrm>>0)&7,(sib>>3)&7,sib&7,disp)==(0x48,0x8b,1,4,4,5,0)
            assert not rex&2 and rex&8;sib_checks+=1
    counts=Counter();steps=reads=stores=ja=repair_checks=predicate_checks=word_overlap=reset_checks=boundary=0
    geometry=[];boundary_alternatives=[]
    for meta,c in zip(s['cases'],cases):
        assert sha(ROOT/meta['path'])==meta['sha256']
        bv,residue=c['boolean_value'],c['S_mod16']
        parent=read(ROOT/c['initial']['parent_file'])
        assert sha(ROOT/c['initial']['parent_file'])==c['initial']['parent_sha256']
        assert c['initial']['state']==parent['frontier']['state'] and c['initial']['memory']==parent['final_memory']
        assert len(c['steps'])==meta['projected_steps']==(91 if bv==0 else 59)
        assert not c['conditional_external_reads'] and c['constraints']==parent['constraints']
        # Structural proof of the final selector, beyond the numeric samples.
        top=term(WordTraceMemory.from_dump('saved_stack_base',c['final_memory']).get(c['frontier']['state']['saved_cursor_offset_from_S']))
        delta={'op':'opaque','symbol':'DIR64_load_delta'}
        if bv==0:assert top=={'op':'add','args':[{'op':'const','hex':'0x192b752d6'},delta]}
        else:
            predicate=c['steps'][8]['derived_predicate'];U=predicate['input_term'];P=predicate['projection_term']
            assert U['op']=='opaque' and c['initial']['symbol_definitions'][U['symbol']]['kind']=='external_snapshot'
            assert c['initial']['symbol_definitions'][predicate['flags_symbol']]['record']['result_term']==U
            mask={'op':'add','args':[P,{'op':'const','hex':'0xffffffffffffffff'}]}
            choices={'op':'add','args':[{'op':'and','args':[{'op':'not','arg':mask},{'op':'const','hex':'0x198e6187a'}]},
                                       {'op':'and','args':[mask,{'op':'const','hex':'0x198e61794'}]}]}
            assert top=={'op':'add','args':[choices,delta]}
            for bit in (0,1):
                m=(bit-1)&M64
                assert (((~m&M64)&0x198e6187a)+(m&0x198e61794))==(0x198e6187a if bit else 0x198e61794)
        for sample in range(16):
            env=initial_environment(c,sample);memory=flatten(c['initial']['memory'],env);state=c['initial']['state']
            for j,row in enumerate(c['steps']):
                assert row['step']==j and row['input_state']==state
                h=reports[row['handler_file']];p=h['recognition'];kind=row['recipe'];op=row['named_operation']
                assert sha(ROOT/row['handler_file'])==row['handler_sha256'] and p['recipe']==kind and h['root_rva']==state['handler_rva']
                width=row['operand_bytes'];size=row['value_bytes'];cursor=int(state['source_cursor_rva'],16)
                saved,F=state['saved_cursor_offset_from_S'],state['frame_offset_from_S']
                positions=(([(cursor-width,width)] if width else [])+[(cursor-width-4,4)]) if bv==0 else (([(cursor,width)] if width else [])+[(cursor+width,4)])
                assert len(positions)==len(row['source_reads'])
                for r,(rva,n) in zip(row['source_reads'],positions):
                    pos=independent_offset(pe,rva,n)
                    assert (r['rva'],int(r['file_offset'],16),r['bytes'],r['raw_hex'])==(hex(rva),pos,n,raw[pos:pos+n].hex())
                operand=int.from_bytes(bytes.fromhex(row['source_reads'][0]['raw_hex']),'little') if width else None
                word=int.from_bytes(bytes.fromhex(row['source_reads'][-1]['raw_hex']),'little')
                result=formula(kind,int(state['rolling_key_hex'],16),operand,word,int(state['handler_rva'],16))
                assert row['result']==result,(bv,residue,j,kind)
                expected_reads=[]
                if op=='constant':
                    value=int(result['decoded_value_hex'],16) if size==8 else result['decoded_value_u16']
                    new=saved-size;outputs=[(new,size,value,'constant_push')]
                    if size==2:
                        assert value==6 and new==78
                        # Partial overwrite must retain the six lower bytes of S+72.
                        before=bytes(memory.get(72+k,0) for k in range(6));word_overlap+=1
                elif op=='cursor':new=saved-8;outputs=[(new,8,env['S']+saved,'saved_cursor_push')]
                elif op in ('add','nor','nand'):
                    a,b=shadow_read(memory,saved,8),shadow_read(memory,saved+8,8);assert a is not None and b is not None
                    expected_reads=[(saved,8,a),(saved+8,8,b)]
                    value=(a+b)&M64 if op=='add' else (~(a|b) if op=='nor' else ~(a&b))&M64
                    flags=flag_word(row['effects'][1]['value'],'add' if op=='add' else 'logical',a,b,value,64,env)
                    new=saved;outputs=[(saved+8,8,value,op+'64_result'),(saved,8,flags,op+'64_flags')]
                elif op=='shr64_bytecount':
                    a,b=shadow_read(memory,saved,8),shadow_read(memory,saved+8,1);assert a is not None and b==6
                    new=saved-6;value=a>>(b&63)
                    flags=flag_word(row['effects'][1]['value'],'shr',a,b,value,64,env)
                    outputs=[(new+8,8,value,'shr64_result'),(new,8,flags,'shr64_flags')]
                    expected_reads=[(saved,8,a),(saved+8,1,b)]
                    predicate=row['derived_predicate'];assert predicate and predicate['kind']=='zero_test_u64'
                    U=evaluate(predicate['input_term'],env);assert value==int(U==0)
                    assert number(row['effects'][0]['value'],env)==value;predicate_checks+=1
                elif op in ('saved_read','cursor_reset'):
                    pointer=shadow_read(memory,saved,8);assert pointer is not None
                    at=pointer-env['S'];expected_reads=[(saved,8,pointer)]
                    if op=='cursor_reset':
                        assert at==-1600;new=at;outputs=[];reset_checks+=1
                    else:
                        value=shadow_read(memory,at,8);assert value is not None
                        expected_reads.append((at,8,value));new=saved;outputs=[(saved,8,value,'saved_indirect_qword')]
                elif op in ('frame','transport'):
                    at=F+result['frame_offset_bytes'] if op=='frame' else saved;value=shadow_read(memory,at,8);assert value is not None
                    expected_reads=[(at,8,value)];new=saved-8 if op=='frame' else saved+8
                    outputs=[(new if op=='frame' else F+result['frame_offset_bytes'],8,value,'frame_qword_push' if op=='frame' else 'qword_frame_transport')]
                else:raise AssertionError('Unreviewed operation '+op)
                assert len(expected_reads)==len(row['value_reads'])
                for r,(at,n,v) in zip(row['value_reads'],expected_reads):
                    assert (r['offset_from_S'],r['bytes'],number(r['value'],env))==(at,n,v);reads+=1
                condition=row['branch_condition'];newF=F
                if condition:
                    left,right=env['S']+new,env['S']+F+320;diff=left-right
                    assert (condition['difference_bytes'],condition['CF'],condition['ZF'],condition['JA_taken'])==(diff,int(left<right),int(left==right),left>right)
                    if left<=right:newF=((env['S']+new-128)&~15)-256-env['S']
                    assert newF==condition['new_frame_offset_from_S'];ja+=1
                ret=p['checkpoints']['dispatch']['instruction']['mnemonic']=='ret'
                tail=(env['runtime_image_base']+int(result['next_target_rva'],16))&M64 if ret else int(result['rolling_key_hex'],16)
                outputs.append((F-8,8,tail,'native_dispatch_residual' if ret else 'native_key_residual'))
                if newF!=F:
                    repair=row['frame_repair'];assert repair and repair['profile']==p['repair_profile'] and bv==0 and not ret
                    assert (repair['old_frame_offset_from_S'],repair['new_frame_offset_from_S'],repair['saved_source_cursor_rva'])==(F,newF,hex(cursor-width-4))
                    record=row['effects'][-1]['value'];d=record['arithmetic_definition']
                    assert (d['instruction_rva'],d['operation'],evaluate(d['left_term'],env),evaluate(d['right_term'],env),evaluate(d['result_term'],env))==('0x197aa45e','sub64',env['S']+newF+256,256,env['S']+newF)
                    f=sub_flags(record,env['S']+newF+256,256,env)
                    outputs.extend([(newF-8,8,(env['runtime_image_base']+cursor-width-4)&M64,'repair_source_save'),(newF-16,8,f,'repair_flags_save')])
                else:assert not row['frame_repair'] and not row['memory_copy']
                assert len(outputs)==len(row['effects'])
                for r,(at,n,v,purpose) in zip(row['effects'],outputs):
                    assert (r['offset_from_S'],r['bytes'],r['purpose'],number(r['value'],env))==(at,n,purpose,v),(bv,residue,j,purpose)
                    old=shadow_read(memory,at,n)
                    assert (r['overwritten'] is None and old is None) or (r['overwritten'] is not None and number(r['overwritten'],env)==old)
                    shadow_store(memory,at,n,v);stores+=1
                if op=='constant' and size==2:assert bytes(memory.get(72+k,0) for k in range(6))==before
                if newF!=F:
                    event=row['memory_copy'];assert event['source_offset_from_S']==F and event['destination_offset_from_S']==newF and event['bytes']==256
                    assert newF<F and (F-newF)%16==0
                    source={k:memory[F+k] for k in range(256) if F+k in memory}
                    assert event['known_source_bytes']==len(source) and event['unknown_source_bytes']==256-len(source)
                    for k in range(256):memory.pop(newF+k,None)
                    for k,v in source.items():memory[newF+k]=v
                    repair_checks+=1
                    if sample==0:geometry.append({'S_mod16':residue,'step':j,'operation':op,'old_F':F,'new_F':newF,'move_bytes':F-newF,'known_copy_bytes':len(source)})
                state={'handler_rva':result['next_target_rva'],'source_cursor_rva':hex(cursor+(-width-4 if bv==0 else width+4)),
                       'rolling_key_hex':result['rolling_key_hex'],'saved_cursor_offset_from_S':new,'frame_offset_from_S':newF}
                assert row['output_state']==state;steps+=1
                if sample==0:counts[kind]+=1
            assert c['frontier']['reason']=='no_reviewed_stage_recipe' and state==c['frontier']['state']
            assert flatten(c['final_memory'],env)==memory
            pointer=shadow_read(memory,state['saved_cursor_offset_from_S'],8)
            preferred=(pointer-random_word('DIR64_load_delta',env))&M64
            expected=0x192b752d6 if bv==0 else 0x198e6187a if sample==0 else 0x198e61794
            assert preferred==expected;boundary+=1
            if sample in (0,1):boundary_alternatives.append({'boolean_value':bv,'S_mod16':residue,'synthetic_U_zero':sample==0 if bv==1 else None,'preferred_source_va':hex(preferred),'actual_value_acquired':False})
    specs=model.recipe_specs();formula_checks=0
    for kind,spec in specs.items():
        width=spec['operand_bytes'];operands=range(256) if width==1 else [0,1,1<<(width*8-1),(1<<(width*8))-1] if width else [None]
        for key in (0,1,255,256,1<<63,M64):
            for operand in operands:
                for word in (0,1,0x7fffffff,0x80000000,0xffffffff):
                    actual=spec['decode'](key,word,0x197c0000) if operand is None else spec['decode'](key,operand,word,0x197c0000)
                    assert actual==formula(kind,key,operand,word,0x197c0000);formula_checks+=1
    for operand in range(65536):
        key=0x98765432abcdef01
        a=model.word_dispatch(key,operand,0xdeadbeef,0x197c0000)
        assert a==formula('forward_constant_word_v1',key,operand,0xdeadbeef,0x197c0000)
        assert int(a['key_after_operand_hex'],16)>>16==key>>16 and int(a['rolling_key_hex'],16)>>32==key>>32
        formula_checks+=1
    representatives={}
    for h in reports.values():
        if h['recognition']['supported']:representatives.setdefault(h['recognition']['recipe'],h)
    fixtures=[]
    def reject(label,h,profile_only=False):
        p=model.recognize_mixed(h['graph'],h['mode'])
        assert not p['supported'] or profile_only and not p.get('repair_profile',{}).get('supported'),label
        fixtures.append({'label':label,'reason':p.get('reason') or p['repair_profile']['reason']})
    def insert(h,label,code):
        changed=deepcopy(h);before=h['recognition']['checkpoints'][label]['instruction']['rva'];ins=next(decoder.disasm(bytes.fromhex(code),0xf0000000))
        r={'rva':hex(ins.address),'va':hex(ins.address+int(pe['image_base'],16)),'file_offset':'0x0','bytes':code,'mnemonic':ins.mnemonic,'operands':ins.op_str}
        for b in changed['graph']['blocks']:
            for i,row in enumerate(b['instructions']):
                if row['rva']==before:b['instructions'].insert(i,r);return changed
        raise AssertionError('No insertion point')
    for kind,h in representatives.items():
        changed=deepcopy(h);changed['graph']['truncated']=True;reject(kind+': bound',changed)
        reject(kind+': extra-push',insert(h,'word_xor','56'))
        reject(kind+': extra-store',insert(h,'word_xor','488918'))
        if h['recognition']['conditional_candidates']:reject(kind+': flags-clobber',insert(h,'guard_ja','f9'))
    for name,code in [('word-upper-key-clobber','48bf0000000000000000'),('word-half-clobber','66bf0100')]:
        reject(name,insert(representatives['forward_constant_word_v1'],'value_xor',code))
    reset=representatives['rdi_saved_cursor_reset_v1']
    for mnemonic,code in [('rep movsb','f348a5'),('cld','fd'),('popfq','90')]:
        changed=deepcopy(reset)
        row=next(r for b in changed['graph']['blocks'] for r in b['instructions'] if r['mnemonic']==mnemonic)
        ins=next(decoder.disasm(bytes.fromhex(code),int(row['rva'],16)));row.update(bytes=code,mnemonic=ins.mnemonic,operands=ins.op_str)
        reject('repair-'+mnemonic,changed,True)
    result={'passed':True,'validator_sha256':sha(Path(__file__)),'cases':32,'recipe_case_counts':dict(counts),
            'different_reached_layout_roots':len(reports),'different_native_instruction_addresses':len(native),
            'relative_edges':edges,'live_register_spans':spans,'retained_flags_spans':flags_spans,'metadata_adjustments':metadata,
            'literal_repair_profiles_reviewed':repairs_reviewed,'literal_sib_no_index_checks':sib_checks,
            'mathematical_samples_per_case':16,'step_formula_checks':steps,'shadow_value_reads':reads,'shadow_store_checks':stores,
            'geometry_ja_checks':ja,'frame_copy_checks':repair_checks,'zero_predicate_checks':predicate_checks,'word_partial_overwrite_checks':word_overlap,
            'cursor_reset_checks':reset_checks,'conditional_source_selection_checks':boundary,'formula_boundary_cases':formula_checks,
            'structural_source_selector_proofs':32,'boolean_mask_algebra_cases':32,
            'frame_geometry_instances':geometry,'conditional_boundary_sources':boundary_alternatives,'synthetic_negative_fixtures':fixtures,
            'independent_helpers':[{'path':str((TOOLS/n).relative_to(ROOT)),'sha256':sha(TOOLS/n)} for n in
                ('validate_mixed_width.py','validate_conditional_follow.py','validate_layout_transports.py','validate_core_static.py','validate_flag_flow.py','validate_branch_streams.py')],
            'outputs_sha256':{str(p.relative_to(ROOT)):sha(p) for p in [OUT/'summary.json']+[ROOT/m['path'] for m in s['cases']]+[ROOT/p for p in paths]},
            'limits':'Fixed conditional static projections and independent synthetic integer/byte checks; no actual U, game timing, native emulation, runtime function recovery or game execution.'}
    safe_json(result);(OUT/'validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('outputs_sha256','independent_helpers','recipe_case_counts','frame_geometry_instances','conditional_boundary_sources','synthetic_negative_fixtures')},ensure_ascii=False))


if __name__=='__main__':main()
