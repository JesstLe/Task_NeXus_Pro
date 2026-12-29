"""Independent byte, integer, opaque-value and geometry checks for Phase23."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-follow'
sys.path[:0]=[str(TOOLS),str(TOOLS/'python')]
import capstone as cs
from capstone.x86 import X86_OP_IMM
from validate_core_static import manual_pe,independent_offset,safe_json
from validate_flag_flow import number,flatten,shadow_read,shadow_store,flag_word,random_word
from validate_branch_streams import environment
from validate_layout_transports import formula as previous_formula,family_writes
from stack_logic_model import term
import conditional_follow_model as model


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def formula(kind,key,operand,word,target):
    """Separate integer derivation, including two simplified byte identities."""
    u=lambda n,bits=32:n%(1<<bits)
    def rol(n,bits,count):
        text=f'{u(n,bits):0{bits}b}'
        return int(text[count:]+text[:count],2)
    def swap(n,bits=32):return int.from_bytes(u(n,bits).to_bytes(bits//8,'big'),'little')
    result={};intermediate=key
    if kind.startswith('layout_') and kind!='layout_indirect_qword_forward_v1':
        return previous_formula(kind,key,operand,word,target)
    if kind=='rdi_context_qword_v1':
        slot=u(1-(operand^u(key,8)),8)
        intermediate=key^slot
        n=u(~u((rol((~((word^u(intermediate))-0x08a02a78))^0x580a0edf,32,3)+0x328c401d)))
        result={'frame_offset_bytes':slot,'key_after_operand_hex':hex(intermediate)}
    elif kind=='rdi_frame_qword_v1':
        slot=operand^u(key,8)
        intermediate=key^slot
        n=rol(word^u(intermediate),32,29)
        # BSWAP(~x) == ~BSWAP(x), with both NOTs present in the raw code.
        n=u(swap(n+0x47b326d9)-0x56a44aac)^0x09ca1648
        result={'frame_offset_bytes':slot,'key_after_operand_hex':hex(intermediate)}
    elif kind=='rdi_constant_qword_v1':
        v=rol(operand^key,64,3);v=rol(v-1,64,6);v=swap(-v-1,64)
        intermediate=key^v
        n=u(-rol((word^u(intermediate))-1,32,29)+0x60aa193a)
        result={'decoded_value_hex':hex(v),'key_after_operand_hex':hex(intermediate)}
    elif kind=='rdi_add64_flags_v1':
        n=rol(word^u(key),32,30);n=rol(-n,32,31)
        n=u(swap(n+0x537449f5)+0x0d4f0c55)
    elif kind=='rdi_cursor_push_v1':
        n=u(~(word^u(key)))^0x5d9647ca
        n=u(n+0x431f21b8)
        n=rol(n+2,32,3)
    elif kind=='layout_indirect_qword_forward_v1':
        n=rol((word^u(key))-0x0c8931d4,32,3)
        n=u(rol(-n,32,29)-1)
    elif kind=='forward_nor64_flags_v1':
        n=rol(word^u(key),32,30);n=rol(n+1,32,3)
        n=swap(~n+0x535d5126)
    elif kind=='forward_cursor_push_v1':
        n=swap(rol(word^u(key),32,2));n=u((~u(n-1))+0x72cd1757)
    elif kind=='forward_saved_qword_load_v1':
        n=rol(word^u(key),32,29)^0x109b1d3a
        n=rol(swap(n)+0x35a12ca3,32,1)
    else:raise AssertionError('Missing independent formula '+kind)
    signed=struct.unpack('<i',struct.pack('<I',n))[0]
    return {**result,'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(intermediate^n)}


def main():
    s=read(OUT/'summary.json')
    for item in s['helper_hashes']+s['dependencies']:assert sha(ROOT/item['path'])==item['sha256']
    old=read(ROOT/'artifacts/game-research/core-layouts/validation.json')
    for path,expected in old['outputs_sha256'].items():assert sha(ROOT/path)==expected
    raw=Path(s['source']['path']).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==s['source']['sha256']
    layout,_=manual_pe(raw)
    decoder=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64);decoder.detail=True
    cases=[read(ROOT/c['path']) for c in s['cases']]
    assert {(c['boolean_value'],c['S_mod16']) for c in cases}=={(b,a) for b in (0,1) for a in range(16)}
    paths=sorted({r['handler_file'] for c in cases for r in c['steps']}|{c['frontier']['handler_file'] for c in cases})
    assert len(paths)==s['different_reached_layout_roots']
    reports={};native={};edges=spans=flags_spans=metadata_adjustments=0
    for path in paths:
        h=read(ROOT/path);g=h['graph'];p=h['recognition'];reports[path]=h
        assert model.recognize_follow(g,h['mode'])==p
        local={}
        for b in g['blocks']:
            for r in b['instructions']:
                code=bytes.fromhex(r['bytes']);rva=int(r['rva'],16);pos=independent_offset(layout,rva,len(code))
                assert (int(r['file_offset'],16),raw[pos:pos+len(code)])==(pos,code)
                ins=list(decoder.disasm(code,rva))
                assert len(ins)==1 and (ins[0].mnemonic,ins[0].op_str,ins[0].size)==(r['mnemonic'],r['operands'],len(code))
                assert int(r['va'],16)==int(layout['image_base'],16)+rva
                assert r['rva'] not in native or native[r['rva']]==r
                native[r['rva']]=r;local[r['rva']]=ins[0]
        for edge in g['edges']:
            ins=local[edge['from']]
            assert ins.group(cs.CS_GRP_JUMP) and ins.operands[0].type==X86_OP_IMM
            assert int(edge['to'],16)==(ins.address+ins.size if edge['kind']=='conditional_fallthrough' else ins.operands[0].imm)
            edges+=1
        if not p['supported']:continue
        blocks={b['rva']:b for b in g['blocks']}
        rows=[r for name in p['selected_candidate_block_rvas'] for r in blocks[name]['instructions']]
        for point in p['checkpoints'].values():assert rows[point['index']]==point['instruction']
        for guard in p['live_register_guards']:
            actual=[r['rva'] for r in rows[slice(*guard['span'])] if guard['family'] in family_writes(local[r['rva']])]
            assert actual==guard['writes'];spans+=1
        for retained in p['retained_flags_spans']:
            a,b=[p['checkpoints'][retained[k]]['index'] for k in ('from','to')]
            assert not any(family_writes(local[r['rva']])&{'rflags','eflags'} for r in rows[a+1:b]);flags_spans+=1
        for change in p['register_effect_adjustments']:
            ins=local[change['rva']]
            assert family_writes(ins)=={'rdx'} and change['capstone_writes']==[ins.reg_name(n) for n in ins.regs_access()[1]]
            metadata_adjustments+=1
    counts=Counter();step_checks=value_reads=stores=ja_checks=snapshot_checks=identity_checks=saved_address_checks=0
    differences=[]
    for meta,c in zip(s['cases'],cases):
        assert sha(ROOT/meta['path'])==meta['sha256']
        bv,residue=c['boolean_value'],c['S_mod16']
        assert len(c['steps'])==meta['projected_steps']==(97 if bv==0 else 11)
        parent_path=ROOT/c['initial']['parent_file'];parent=read(parent_path)
        assert sha(parent_path)==c['initial']['parent_sha256'] and c['constraints']==parent['constraints']
        original=parent['frontier']['post_memory'] if bv==0 else parent['final_memory']
        assert c['initial']['memory']==original
        if bv==0:
            contract=parent['frontier']['next_contract']
            expected_state={'handler_rva':contract['target_rva'],'source_cursor_rva':contract['source_cursor_rva'],'rolling_key_hex':contract['rolling_key_hex'],
                            'saved_cursor_offset_from_S':contract['saved_cursor_offset_from_S'],'frame_offset_from_S':contract['frame_offset_from_S']}
        else:expected_state=parent['frontier']['state']
        assert c['initial']['state']==expected_state
        opaque_rows=[r for r in c['steps'] if r['conditional_external_read']]
        assert len(opaque_rows)==(0 if bv==0 else 1)
        for sample in range(16):
            env=environment(bv,residue,sample);memory=flatten(original,env);state=c['initial']['state']
            for j,row in enumerate(c['steps']):
                assert row['step']==j and row['input_state']==state
                h=reports[row['handler_file']];p=h['recognition'];kind=row['recipe']
                assert sha(ROOT/row['handler_file'])==row['handler_sha256'] and p['recipe']==kind and h['root_rva']==state['handler_rva']
                constant=kind.startswith('layout_constant_') or kind=='rdi_constant_qword_v1'
                frame=kind.startswith('layout_frame_') or kind=='rdi_frame_qword_v1'
                add=kind.startswith('layout_add64_') or kind=='rdi_add64_flags_v1'
                nor=kind=='forward_nor64_flags_v1'
                cursor_push=kind.startswith('layout_cursor_') or kind in ('forward_cursor_push_v1','rdi_cursor_push_v1')
                external=kind=='layout_indirect_qword_forward_v1'
                stack_read=kind=='forward_saved_qword_load_v1'
                width=8 if constant else 0 if external or stack_read or add or nor or cursor_push else 1
                cursor,saved,F=int(state['source_cursor_rva'],16),state['saved_cursor_offset_from_S'],state['frame_offset_from_S']
                locations=(([(cursor-width,width)] if width else [])+[(cursor-width-4,4)]) if bv==0 else (([(cursor,width)] if width else [])+[(cursor+width,4)])
                assert len(locations)==len(row['source_reads'])
                for r,(rva,size) in zip(row['source_reads'],locations):
                    pos=independent_offset(layout,rva,size)
                    assert (r['rva'],int(r['file_offset'],16),r['bytes'],r['raw_hex'])==(hex(rva),pos,size,raw[pos:pos+size].hex())
                operand=int.from_bytes(bytes.fromhex(row['source_reads'][0]['raw_hex']),'little') if width else None
                word=int.from_bytes(bytes.fromhex(row['source_reads'][-1]['raw_hex']),'little')
                expected=formula(kind,int(state['rolling_key_hex'],16),operand,word,int(state['handler_rva'],16))
                assert row['result']==expected,(bv,residue,j,kind)
                expected_reads=[]
                if external:
                    snap=row['conditional_external_read'];value=row['effects'][0]['value'];symbol=value['symbol']
                    assert snap and snap['actual_data_read'] is False and snap['value']==value
                    assert value['source']=='conditional_external_read_snapshot' and term(value)=={'op':'opaque','symbol':symbol}
                    corners=[0,1,2,(1<<64)-1,(1<<64)-2,1<<63,(1<<32)-1,1<<32]
                    env[symbol]=corners[sample] if sample<len(corners) else random_word(symbol,env)
                    pointer=shadow_read(memory,saved,8)
                    assert pointer is not None and pointer==number(value['origin']['address_value'],env)
                    preferred=(pointer-random_word('DIR64_load_delta',env))%(1<<64)
                    assert preferred==int(snap['preferred_va'],16)==0x18f7038d0
                    rva=preferred-int(layout['image_base'],16)
                    section=next(x for x in layout['sections'] if x['name']=='.vmp0')
                    assert section['raw_size']==0 and section['rva']<=rva<rva+section['virtual_size']
                    assert value['origin']['instruction_rva']==p['checkpoints']['indirect_load']['instruction']['rva']=='0x19892fab'
                    new=saved;outputs=[(saved,env[symbol],'conditional_indirect_qword')];expected_reads=[(saved,pointer)]
                    snapshot_checks+=1
                elif stack_read:
                    pointer=shadow_read(memory,saved,8);at=pointer-env['S']
                    value=shadow_read(memory,at,8);assert value is not None
                    expected_reads=[(saved,pointer),(at,value)];new=saved;outputs=[(saved,value,'saved_indirect_qword')]
                    assert at==72;saved_address_checks+=1
                elif constant:new=saved-8;outputs=[(new,int(expected['decoded_value_hex'],16),'constant_qword_push')]
                elif cursor_push:new=saved-8;outputs=[(new,env['S']+saved,'saved_cursor_push')]
                elif add or nor:
                    a,b=shadow_read(memory,saved,8),shadow_read(memory,saved+8,8)
                    assert a is not None and b is not None
                    expected_reads=[(saved,a),(saved+8,b)]
                    value=(~(a|b))% (1<<64) if nor else (a+b)% (1<<64)
                    flag=flag_word(row['effects'][1]['value'],'logical' if nor else 'add',a,b,value,64,env)
                    new=saved;outputs=[(saved+8,value,'nor64_result' if nor else 'add64_result'),(saved,flag,'nor64_flags' if nor else 'add64_flags')]
                else:
                    at=F+expected['frame_offset_bytes'] if frame else saved;value=shadow_read(memory,at,8)
                    assert value is not None
                    expected_reads=[(at,value)];new=saved-8 if frame else saved+8
                    outputs=[(new if frame else F+expected['frame_offset_bytes'],value,'frame_qword_push' if frame else 'qword_frame_transport')]
                assert len(expected_reads)==len(row['value_reads'])
                for r,(pos,value) in zip(row['value_reads'],expected_reads):
                    assert (r['offset_from_S'],r['bytes'],number(r['value'],env))==(pos,8,value);value_reads+=1
                condition=row['branch_condition']
                if constant or frame or cursor_push:
                    assert condition
                    left,right=env['S']+new,env['S']+F+320;diff=left-right
                    assert (condition['difference_bytes'],condition['CF'],condition['ZF'],condition['JA_taken'])==(diff,int(left<right),int(left==right),left>right)
                    assert diff>0 and condition['new_frame_offset_from_S']==F;ja_checks+=1;differences.append(diff)
                else:assert condition is None
                ret=p['checkpoints']['dispatch']['instruction']['mnemonic']=='ret'
                tail=(env['runtime_image_base']+int(expected['next_target_rva'],16))%(1<<64) if ret else int(expected['rolling_key_hex'],16)
                outputs.append((F-8,tail,'native_dispatch_residual' if ret else 'native_key_residual'))
                assert len(outputs)==len(row['effects'])
                for r,(pos,value,purpose) in zip(row['effects'],outputs):
                    assert (r['offset_from_S'],r['bytes'],r['purpose'],number(r['value'],env))==(pos,8,purpose,value)
                    before=shadow_read(memory,pos,8)
                    assert (r['overwritten'] is None and before is None) or (r['overwritten'] is not None and number(r['overwritten'],env)==before)
                    shadow_store(memory,pos,8,value);stores+=1
                state={'handler_rva':expected['next_target_rva'],'source_cursor_rva':hex(cursor+(-width-4 if bv==0 else width+4)),
                       'rolling_key_hex':expected['rolling_key_hex'],'saved_cursor_offset_from_S':new,'frame_offset_from_S':F}
                assert row['output_state']==state;step_checks+=1
                if sample==0:counts[kind]+=1
            assert state==c['frontier']['state'] and flatten(c['final_memory'],env)==memory
            if bv==1:
                original_term=term(c['steps'][0]['effects'][0]['value'])
                assert term(c['steps'][4]['effects'][0]['value'])=={'op':'not','arg':original_term}
                assert term(c['steps'][8]['effects'][0]['value'])==original_term
                first,second=c['steps'][4]['effects'][1]['value'],c['steps'][8]['effects'][1]['value']
                U=env[original_term['symbol']]
                assert ((number(first,env)>>6)&1)==int(U==(1<<64)-1)
                assert ((number(second,env)>>6)&1)==int(U==0)
                identity_checks+=1
        assert c['conditional_external_reads']==[r['conditional_external_read']['id'] for r in opaque_rows]
        assert c['frontier']['reason']=='no_reviewed_follow_recipe'
    dispatchers={'rdi_context_qword_v1':model.rdi_dispatch,'rdi_constant_qword_v1':model.rdi_constant_dispatch,
                 'rdi_frame_qword_v1':model.rdi_frame_dispatch,'rdi_add64_flags_v1':model.rdi_add_dispatch,
                 'rdi_cursor_push_v1':model.rdi_cursor_dispatch,'layout_indirect_qword_forward_v1':model.indirect_forward_dispatch,
                 'forward_nor64_flags_v1':model.forward_nor_dispatch,'forward_cursor_push_v1':model.forward_cursor_dispatch,
                 'forward_saved_qword_load_v1':model.forward_stack_read_dispatch}
    formula_checks=0
    for kind,fn in dispatchers.items():
        operands=range(256) if kind in ('rdi_context_qword_v1','rdi_frame_qword_v1') else [0,1,(1<<63),(1<<64)-1] if kind=='rdi_constant_qword_v1' else [None]
        for key in (0,1,255,256,1<<63,(1<<64)-1):
            for operand in operands:
                for word in (0,1,0x7fffffff,0x80000000,0xffffffff):
                    actual=fn(key,word,0x197c0000) if operand is None else fn(key,operand,word,0x197c0000)
                    assert actual==formula(kind,key,operand,word,0x197c0000);formula_checks+=1
    representatives={}
    for h in reports.values():
        if h['recognition']['supported']:representatives.setdefault(h['recognition']['recipe'],h)
    fixtures=[]
    def reject(label,h):
        p=model.recognize_follow(h['graph'],h['mode']);assert not p['supported'],label
        fixtures.append({'label':label,'reason':p['reason']})
    def insert(h,label,code):
        changed=deepcopy(h);before=h['recognition']['checkpoints'][label]['instruction']['rva']
        ins=next(decoder.disasm(bytes.fromhex(code),0xf0000000))
        record={'rva':hex(ins.address),'va':hex(ins.address+int(layout['image_base'],16)),'file_offset':'0x0','bytes':code,'mnemonic':ins.mnemonic,'operands':ins.op_str}
        for b in changed['graph']['blocks']:
            for i,r in enumerate(b['instructions']):
                if r['rva']==before:b['instructions'].insert(i,record);return changed
        raise AssertionError('No fixture insertion point')
    for kind,h in representatives.items():
        changed=deepcopy(h);changed['graph']['truncated']=True;reject(kind+': bound',changed)
        reject(kind+': unexpected-push',insert(h,'word_xor','56'))
        reject(kind+': unexpected-store',insert(h,'word_xor','488918'))
        if h['recognition']['conditional_candidates']:reject(kind+': flags-clobber',insert(h,'guard_ja','f9'))
    rdi=representatives['rdi_context_qword_v1'];reject('R11-low-key-clobber',insert(rdi,'word_xor','41b311'))
    changed=deepcopy(rdi);changed['graph']['edges'][0]['to']='0x1';reject('direct-edge-mismatch',changed)
    # Same address does not prove equal future reads; source objects are isolated.
    address={'symbol':'address','term':{'op':'const','hex':'0x1234'}}
    one=model.external_snapshot('fixture_read_1',address,'0x1');two=model.external_snapshot('fixture_read_2',address,'0x1')
    assert term(one)!=term(two) and 'value_u64_hex' not in one and 'value_u64_hex' not in two
    address['symbol']='changed';assert one['origin']['address_value']['symbol']=='address'
    output_paths=[OUT/'summary.json']+[ROOT/p for p in paths]+[ROOT/m['path'] for m in s['cases']]
    helpers=['validate_layout_transports.py','validate_core_static.py','validate_flag_flow.py','validate_stack_logic.py','validate_branch_streams.py']
    result={'passed':True,'validator_sha256':sha(Path(__file__)),'cases':32,'steps_by_boolean':{'0':97,'1':11},
            'conditional_step_instances':s['total_conditional_step_instances'],'recipe_case_counts':dict(counts),
            'different_native_instruction_addresses':len(native),'relative_edges':edges,'live_register_spans':spans,
            'retained_flags_spans':flags_spans,'sign_extension_metadata_adjustments':metadata_adjustments,
            'mathematical_samples_per_case':16,'step_formula_checks':step_checks,'shadow_value_reads':value_reads,'shadow_store_checks':stores,
            'geometry_ja_checks':ja_checks,'minimum_positive_difference_bytes':min(differences),
            'conditional_external_snapshot_checks':snapshot_checks,'opaque_nor_roundtrip_checks':identity_checks,
            'saved_indirect_address_checks':saved_address_checks,'formula_boundary_cases':formula_checks,
            'fresh_snapshot_isolation_checks':3,'synthetic_negative_fixtures':fixtures,
            'independent_helpers':[{'path':str((TOOLS/n).relative_to(ROOT)),'sha256':sha(TOOLS/n)} for n in helpers],
            'outputs_sha256':{str(p.relative_to(ROOT)):sha(p) for p in output_paths},
            'limits':'Conditional static integer and sparse-byte projection. Unknown values remain fresh variables; synthetic samples are not game data. No DLL execution, host memory access, instruction emulation, gameplay or timing acceptance.'}
    safe_json(result)
    (OUT/'validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('outputs_sha256','independent_helpers','synthetic_negative_fixtures','recipe_case_counts')},ensure_ascii=False))


if __name__=='__main__':main()
