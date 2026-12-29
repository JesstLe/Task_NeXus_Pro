"""Original-byte, integer, liveness and sparse-byte checks for Phase22."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).parent
OUT = ROOT / 'artifacts/game-research/core-layouts'
sys.path[:0] = [str(TOOLS), str(TOOLS / 'python')]
import capstone as cs
from capstone.x86 import X86_OP_IMM
from validate_core_static import manual_pe, independent_offset, safe_json
from validate_flag_flow import number, flatten, shadow_read, shadow_store, flag_word, random_word
from validate_branch_streams import environment
from context_transport_model import register_family
import layout_transport_model as model
from layout_terminal_model import recognize_terminal


def read(p):
    return json.loads(p.read_text(encoding='utf-8'))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def formula(recipe, key, operand, word, target):
    """Independent fixed integer formulas using bit strings, not model helpers."""
    layout = 'reverse' if '_reverse_' in recipe else 'forward'
    u = lambda n, bits: n % (1 << bits)
    def rol(n, bits, count):
        text = f'{u(n,bits):0{bits}b}'
        return int(text[count:]+text[:count], 2)
    def swap(n):
        return struct.unpack('<I', struct.pack('>I', n))[0]
    result, intermediate = {}, key
    if recipe.startswith('layout_context_'):
        slot = operand ^ u(key, 8)
        if layout == 'reverse':
            slot = u(rol(slot, 8, 7)+1, 8)
            slot = u(rol(slot, 8, 7)+1, 8)
        else:
            slot = rol(u(~slot+191, 8), 8, 7) ^ 170
            slot = rol(slot, 8, 7)
        intermediate = key ^ slot
        n = word ^ u(intermediate, 32)
        if layout == 'reverse':
            n = u(-u(~rol(n-1, 32, 29), 32), 32)
        else:
            n = rol(1-n, 32, 30)
            n = u(n+0x1aef6e43, 32)
            n = u(-n-0x23b46e71, 32)
            n = u((n ^ 0x52cc269e)+0x012c6ada, 32)
        result = {'frame_offset_bytes': slot, 'key_after_operand_hex': hex(intermediate)}
    elif recipe.startswith('layout_constant_'):
        v = operand ^ key
        if layout == 'reverse':
            v = rol((u(v+1, 64) ^ 0x2f0c5364)-1, 64, 7) ^ 0x339c5a3b
        else:
            v = u(1-(rol(v, 64, 57)+1), 64)
        intermediate = key ^ v
        n = word ^ u(intermediate, 32)
        if layout == 'reverse':
            n = swap(u(rol(swap(n), 32, 1)+1, 32))
        else:
            n = rol((u(n+0x3a571f2b, 32) ^ 0x00ef10f7)+1, 32, 31)
        result = {'decoded_value_hex': hex(v), 'key_after_operand_hex': hex(intermediate)}
    elif recipe.startswith('layout_frame_'):
        slot = operand ^ u(key, 8)
        if layout == 'reverse':
            slot = rol(u(~(u(slot-1, 8) ^ 233)-4, 8), 8, 1)
        else:
            slot = u(-(u(rol(slot, 8, 7)-1, 8) ^ 96), 8)
        intermediate = key ^ slot
        n = word ^ u(intermediate, 32)
        if layout == 'reverse':
            n = u(~u((u(n+1, 32) ^ 0x225821b6)+1, 32), 32)
        else:
            n = rol(swap(u(swap(n)+0x0e042b5c, 32)), 32, 31)
        result = {'frame_offset_bytes': slot, 'key_after_operand_hex': hex(intermediate)}
    elif recipe.startswith('layout_add64_'):
        n = word ^ u(key, 32)
        if layout == 'reverse':
            n = u(-u(~rol(n+0x3db711fc, 32, 3), 32), 32)
        else:
            n = u((u(1-rol(swap(n), 32, 31), 32) ^ 0x292b01b9)+0x02073bb9, 32)
    else:
        assert recipe == 'layout_cursor_push_reverse_v1'
        n = u(-swap(rol(word ^ u(key, 32) ^ 0x7c1e2421, 32, 29)), 32)
    signed = struct.unpack('<i', struct.pack('<I', n))[0]
    return {**result, 'decoded_offset_u32': n, 'signed_offset': signed, 'next_target_rva': hex(target+signed), 'rolling_key_hex': hex(intermediate ^ n)}


def family_writes(ins):
    # Independent use of Intel's three literal encodings; not model's override.
    if (ins.bytes.hex(), ins.mnemonic, ins.op_str) in (('99', 'cdq', ''), ('6699', 'cwd', ''), ('4899', 'cqo', '')):
        return {'rdx'}
    return {register_family(ins.reg_name(n)) for n in ins.regs_access()[1]}


def main():
    s = read(OUT / 'summary.json')
    for item in s['helper_hashes']+s['dependencies']:
        assert sha(ROOT / item['path']) == item['sha256']
    previous = read(ROOT / 'artifacts/game-research/core-branches/validation.json')
    for path, expected in previous['outputs_sha256'].items():
        assert sha(ROOT / path) == expected
    raw = Path(s['source']['path']).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == s['source']['sha256']
    layout, directories = manual_pe(raw)
    decoder = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    decoder.detail = True
    cases = [read(ROOT / c['path']) for c in s['cases']]
    assert {(c['boolean_value'], c['S_mod16']) for c in cases} == {(b,a) for b in (0,1) for a in range(16)}
    paths = sorted({r['handler_file'] for c in cases for r in c['steps']} | {c['frontier']['handler_file'] for c in cases} | set(s['next_layout_handler_files']))
    assert len(paths) == s['different_layout_root_pairs']+len(s['next_layout_handler_files'])
    reports, native = {}, {}
    edges = spans = flags_spans = adjustment_checks = 0
    for path in paths:
        report = read(ROOT / path)
        graph, proof = report['graph'], report['recognition']
        if proof is not None:
            assert model.recognize_layout(graph, report['layout']) == proof
        local = {}
        for block in graph['blocks']:
            for row in block['instructions']:
                rva, code = int(row['rva'],16), bytes.fromhex(row['bytes'])
                pos = independent_offset(layout, rva, len(code))
                assert (int(row['file_offset'],16), raw[pos:pos+len(code)]) == (pos, code)
                assert int(row['va'],16) == int(layout['image_base'],16)+rva
                ins = list(decoder.disasm(code,rva))
                assert len(ins) == 1 and (ins[0].mnemonic,ins[0].op_str,ins[0].size) == (row['mnemonic'],row['operands'],len(code))
                local[row['rva']] = ins[0]
                assert row['rva'] not in native or native[row['rva']] == row
                native[row['rva']] = row
        for edge in graph['edges']:
            ins = local[edge['from']]
            assert ins.group(cs.CS_GRP_JUMP) and ins.operands[0].type == X86_OP_IMM
            assert int(edge['to'],16) == (ins.address+ins.size if edge['kind']=='conditional_fallthrough' else ins.operands[0].imm)
            edges += 1
        if proof and proof['supported']:
            by_rva = {b['rva']:b for b in graph['blocks']}
            rows = [r for name in proof['selected_candidate_block_rvas'] for r in by_rva[name]['instructions']]
            for p in proof['checkpoints'].values():
                assert rows[p['index']] == p['instruction']
            for guard in proof['live_register_guards']:
                actual = [r['rva'] for r in rows[slice(*guard['span'])] if guard['family'] in family_writes(local[r['rva']])]
                assert actual == guard['writes']
                spans += 1
            for retained in proof['retained_flags_spans']:
                a,b = [proof['checkpoints'][retained[k]]['index'] for k in ('from','to')]
                assert not any(family_writes(local[r['rva']]) & {'rflags','eflags'} for r in rows[a+1:b])
                flags_spans += 1
            for change in proof['register_effect_adjustments']:
                ins = local[change['rva']]
                assert change['capstone_writes'] == [ins.reg_name(n) for n in ins.regs_access()[1]]
                assert family_writes(ins) == {'rdx'} and change['reviewed_write_families'] == ['rdx']
                adjustment_checks += 1
        reports[path] = report
    # Validate the zero-valued immediate field in the uncommitted reverse switch.
    reloc_rva, reloc_size = directories[5]
    start = independent_offset(layout, reloc_rva, reloc_size)
    at, relocations = start, {}
    while at < start+reloc_size:
        page,size = struct.unpack_from('<II',raw,at)
        assert size>=8 and size%2==0 and at+size<=start+reloc_size
        for (item,) in struct.iter_unpack('<H',raw[at+8:at+size]):
            relocations[page+(item&4095)] = item>>12
        at += size
    assert relocations[0x198dbbf3] == 10
    assert raw[independent_offset(layout,0x198dbbf3,8):independent_offset(layout,0x198dbbf3,8)+8] == bytes(8)
    reads_count = stores_count = conditions = steps_count = terminal_checks = 0
    counts, differences = Counter(), []
    for meta, case in zip(s['cases'],cases):
        assert sha(ROOT / meta['path']) == meta['sha256']
        bv,residue = case['boolean_value'],case['S_mod16']
        assert len(case['steps']) == meta['projected_steps'] == (63 if bv==0 else 28)
        parent_path = ROOT / case['initial']['parent_file']
        parent = read(parent_path)
        assert sha(parent_path) == case['initial']['parent_sha256']
        assert case['initial']['memory'] == parent['frontier']['post_memory']
        assert case['initial']['contract'] == parent['frontier']['next_contract']
        assert case['constraints'] == parent['constraints']
        for sample in range(16):
            env = environment(bv,residue,sample)
            memory = flatten(case['initial']['memory'],env)
            state = case['initial']['state']
            for j,row in enumerate(case['steps']):
                assert row['step']==j and row['input_state']==state
                h = reports[row['handler_file']]
                assert sha(ROOT/row['handler_file']) == row['handler_sha256']
                proof,kind = h['recognition'],row['recipe']
                assert proof['supported'] and proof['recipe']==kind and h['root_rva']==state['handler_rva']
                constant,frame,add,cursor_push = [kind.startswith('layout_'+n) for n in ('constant_','frame_','add64_','cursor_')]
                width = 8 if constant else 0 if add or cursor_push else 1
                cursor,saved,F = int(state['source_cursor_rva'],16),state['saved_cursor_offset_from_S'],state['frame_offset_from_S']
                locations = (([(cursor-width,width)] if width else [])+[(cursor-width-4,4)]) if bv==0 else (([(cursor,width)] if width else [])+[(cursor+width,4)])
                assert len(locations)==len(row['source_reads'])
                for record,(rva,size) in zip(row['source_reads'],locations):
                    pos = independent_offset(layout,rva,size)
                    assert (record['rva'],int(record['file_offset'],16),record['bytes'],record['raw_hex']) == (hex(rva),pos,size,raw[pos:pos+size].hex())
                word = int.from_bytes(bytes.fromhex(row['source_reads'][-1]['raw_hex']),'little')
                operand = int.from_bytes(bytes.fromhex(row['source_reads'][0]['raw_hex']),'little') if width else None
                expected = formula(kind,int(state['rolling_key_hex'],16),operand,word,int(state['handler_rva'],16))
                assert row['result']==expected,(bv,residue,j)
                expected_reads = []
                if constant:
                    new=saved-8;outputs=[(new,int(expected['decoded_value_hex'],16),'constant_qword_push')]
                elif cursor_push:
                    new=saved-8;outputs=[(new,env['S']+saved,'saved_cursor_push')]
                elif add:
                    a,b=shadow_read(memory,saved,8),shadow_read(memory,saved+8,8)
                    assert a is not None and b is not None
                    expected_reads=[(saved,a),(saved+8,b)]
                    value=(a+b)%(1<<64)
                    flag=flag_word(row['effects'][1]['value'],'add',a,b,value,64,env)
                    new=saved;outputs=[(saved+8,value,'add64_result'),(saved,flag,'add64_flags')]
                else:
                    source=F+expected['frame_offset_bytes'] if frame else saved
                    value=shadow_read(memory,source,8)
                    assert value is not None
                    expected_reads=[(source,value)]
                    new=saved-8 if frame else saved+8
                    outputs=[(new if frame else F+expected['frame_offset_bytes'],value,'frame_qword_push' if frame else 'qword_frame_transport')]
                assert len(row['value_reads'])==len(expected_reads)
                for record,(pos,value) in zip(row['value_reads'],expected_reads):
                    assert (record['offset_from_S'],record['bytes'],number(record['value'],env))==(pos,8,value)
                    reads_count+=1
                condition=row['branch_condition']
                if constant or frame or cursor_push:
                    assert condition is not None
                    left,right=env['S']+new,env['S']+F+320
                    diff=left-right
                    assert (condition['difference_bytes'],condition['CF'],condition['ZF'],condition['JA_taken'])==(diff,int(left<right),int(left==right),left>right)
                    assert diff>0 and condition['new_frame_offset_from_S']==F
                    conditions+=1;differences.append(diff)
                else:assert condition is None
                dispatch=proof['checkpoints']['dispatch']['instruction']['mnemonic']
                tail = (env['runtime_image_base']+int(expected['next_target_rva'],16))%(1<<64) if dispatch=='ret' else int(expected['rolling_key_hex'],16)
                outputs.append((F-8,tail,'native_dispatch_residual' if dispatch=='ret' else 'native_key_residual'))
                assert len(outputs)==len(row['effects'])
                for effect,(pos,value,purpose) in zip(row['effects'],outputs):
                    assert (effect['offset_from_S'],effect['bytes'],effect['purpose'],number(effect['value'],env))==(pos,8,purpose,value)
                    before=shadow_read(memory,pos,8)
                    assert (effect['overwritten'] is None and before is None) or (effect['overwritten'] is not None and number(effect['overwritten'],env)==before)
                    shadow_store(memory,pos,8,value);stores_count+=1
                state={'handler_rva':expected['next_target_rva'],'source_cursor_rva':hex(cursor+(-width-4 if bv==0 else width+4)),
                       'rolling_key_hex':expected['rolling_key_hex'],'saved_cursor_offset_from_S':new,'frame_offset_from_S':F}
                assert row['output_state']==state
                steps_count+=1
                if sample==0:counts[kind]+=1
            assert case['frontier']['state']==state and flatten(case['final_memory'],env)==memory
            if bv==0:
                f=case['frontier']
                assert f['reason']=='register_contract_changed'
                terminal=recognize_terminal(reports[f['handler_file']]['graph'])
                assert terminal==f['layout_transition'] and terminal['supported']
                pointer=f['pointer_read']
                assert pointer['offset_from_S']==state['saved_cursor_offset_from_S']==-88
                assert number(pointer['value'],env)==shadow_read(memory,-88,8)
                assert (number(pointer['value'],env)-random_word('DIR64_load_delta',env))%(1<<64)==0x198e7fa76
                record=f['source_read'];rva=0x18e7fa72;pos=independent_offset(layout,rva,4)
                assert (record['rva'],int(record['file_offset'],16),record['bytes'],record['raw_hex'])==(hex(rva),pos,4,raw[pos:pos+4].hex())
                n=int.from_bytes(raw[pos:pos+4],'little')^(0x198e7fa76%(1<<32))
                n=struct.unpack('<I',struct.pack('>I',n))[0]
                n=(n-0x64d001b3)%(1<<32)
                bits=f'{n:032b}';n=int(bits[-1:]+bits[:-1],2)
                n=(~n-1)%(1<<32)
                signed=struct.unpack('<i',struct.pack('<I',n))[0]
                expected={'normalized_key_hex':'0x198e7fa76','decoded_offset_u32':n,'signed_offset':signed,
                          'next_target_rva':hex(0x198dbc10+signed),'rolling_key_hex':hex(0x198e7fa76^n)}
                assert f['result']==expected
                contract={'source_cursor_register':'rdi','saved_cursor_register':'r8','rolling_key_register':'r11',
                          'dispatch_target_register':'r9','source_direction':'reverse','target_rva':expected['next_target_rva'],
                          'source_cursor_rva':hex(rva),'rolling_key_hex':expected['rolling_key_hex'],
                          'saved_cursor_offset_from_S':-80,'frame_offset_from_S':state['frame_offset_from_S'],'scratch_base_register':'rsp'}
                assert f['next_contract']==contract
                e=f['effect'];at=state['frame_offset_from_S']-8
                assert (e['offset_from_S'],e['bytes'],number(e['value'],env))==(at,8,int(expected['rolling_key_hex'],16))
                assert number(e['overwritten'],env)==shadow_read(memory,at,8)
                post=deepcopy(memory);shadow_store(post,at,8,number(e['value'],env))
                assert flatten(f['post_memory'],env)==post
                assert reports[f['next_handler_file']]['root_rva']==expected['next_target_rva']
                terminal_checks+=1
        f=case['frontier']
        if bv==1:
            assert f['reason']=='indirect_source_without_original_file_bytes'
            indirect=f['uncommitted_indirect_read']
            assert (indirect['preferred_va'],indirect['rva'],indirect['bytes'])==('0x18f7038d0','0xf7038d0',8)
            section=next(v for v in layout['sections'] if v['name']=='.vmp0')
            assert section['raw_size']==0 and section['rva']<=int(indirect['rva'],16)<section['rva']+section['virtual_size']
        else:assert f['reason']=='register_contract_changed' and f['state']['handler_rva']=='0x1989245f'
    # Boundary formulas use all byte operands; separate control from captured cases.
    formula_checks=0
    used=list(counts)
    for kind in used:
        fn=model.decode_transport if kind.startswith('layout_context_') else model.decode_frame if kind.startswith('layout_frame_') else model.decode_constant if kind.startswith('layout_constant_') else model.decode_add if kind.startswith('layout_add64_') else model.decode_cursor
        name='reverse' if '_reverse_' in kind else 'forward'
        operands=range(256) if kind.startswith(('layout_context_','layout_frame_')) else (0,1,(1<<63),(1<<64)-1) if kind.startswith('layout_constant_') else [None]
        for key in (0,1,0xff,0x100,0x8000000000000000,0xffffffffffffffff):
            for operand in operands:
                for word in (0,1,0x7fffffff,0x80000000,0xffffffff):
                    result=fn(name,key,word,0x197c0000) if operand is None else fn(name,key,operand,word,0x197c0000)
                    assert result==formula(kind,key,operand,word,0x197c0000)
                    formula_checks+=1
    # Change semantically live literals and insert clobbers; original files untouched.
    fixtures=[]
    representatives={}
    for h in reports.values():
        if h['recognition'] and h['recognition']['supported']:representatives.setdefault(h['recognition']['recipe'],h)
    def rejected(label, report):
        result=model.recognize_layout(report['graph'],report['layout'])
        assert not result['supported'],label
        fixtures.append({'label':label,'reason':result['reason']})
    for kind,h in representatives.items():
        changed=deepcopy(h)
        rva=h['recognition']['checkpoints']['word_xor']['instruction']['rva']
        row=next(r for b in changed['graph']['blocks'] for r in b['instructions'] if r['rva']==rva)
        row['mnemonic']='nop'
        rejected(kind+': text-byte-disagreement',changed)
        changed=deepcopy(h);changed['graph']['truncated']=True
        rejected(kind+': graph-bound',changed)
    def insert_before(report,label,code):
        changed=deepcopy(report)
        before=report['recognition']['checkpoints'][label]['instruction']['rva']
        ins=next(decoder.disasm(bytes.fromhex(code),0xf0000000))
        row={'rva':hex(ins.address),'va':hex(ins.address+int(layout['image_base'],16)), 'file_offset':'0x0',
             'bytes':code,'mnemonic':ins.mnemonic,'operands':ins.op_str}
        for block in changed['graph']['blocks']:
            for i,existing in enumerate(block['instructions']):
                if existing['rva']==before:
                    block['instructions'].insert(i,row)
                    return changed
        raise AssertionError('Fixture insertion point missing')
    for kind,h in representatives.items():
        rejected(kind+': extra-native-push',insert_before(h,'word_xor','56'))
        rejected(kind+': unexpected-memory-write',insert_before(h,'word_xor','488918'))
        if h['recognition']['conditional_candidates']:
            rejected(kind+': comparison-flags-clobber',insert_before(h,'guard_ja','f9'))
    forward=representatives['layout_constant_qword_forward_v1']
    rejected('partial-AL-clobber-in-live-qword',insert_before(forward,'value_neg','b011'))
    rejected('actual-CDQE-write-in-live-qword',insert_before(forward,'value_neg','4898'))
    changed=deepcopy(forward)
    changed['graph']['edges'][0]['to']='0x1'
    rejected('direct-edge-mismatch',changed)
    terminal_graph=deepcopy(reports[next(c['frontier']['handler_file'] for c in cases if c['boolean_value']==0)]['graph'])
    terminal_graph['blocks'][0]['instructions'][0]['operands']='eax, dword ptr [r8]'
    assert not recognize_terminal(terminal_graph)['supported']
    fixtures.append({'label':'new-layout-full-profile-width-change','reason':'whole_terminal_profile_mismatch'})
    synthetic_instructions=[]
    for code,expected in [('99',{'rdx'}),('6699',{'rdx'}),('4899',{'rdx'}),('98',{'rax'}),('4898',{'rax'}),('6698',{'rax'})]:
        ins=next(decoder.disasm(bytes.fromhex(code),0))
        actual,_=model.reviewed_write_families(ins,decoder)
        assert actual==family_writes(ins)==expected
        synthetic_instructions.append({'bytes':code,'mnemonic':ins.mnemonic,'write_families':sorted(actual)})
    helpers=['validate_core_static.py','validate_flag_flow.py','validate_stack_logic.py','validate_branch_streams.py']
    output_paths=[OUT/'summary.json']+[ROOT/p for p in paths]+[ROOT/c['path'] for c in s['cases']]
    result={'passed':True,'validator_sha256':sha(Path(__file__)),'cases':len(cases),'steps_by_boolean':{'0':63,'1':28},
            'conditional_step_instances':s['total_conditional_step_instances'],'recipe_case_counts':dict(counts),
            'different_native_instruction_addresses':len(native),'relative_edges':edges,'live_register_spans':spans,
            'retained_flags_spans':flags_spans,'sign_extension_metadata_adjustments':adjustment_checks,
            'mathematical_samples_per_case':16,'step_formula_checks':steps_count,'shadow_value_reads':reads_count,
            'shadow_store_checks':stores_count,'geometry_ja_checks':conditions,'minimum_positive_ja_difference_bytes':min(differences),
            'formula_boundary_cases':formula_checks,'synthetic_negative_fixtures':fixtures,'literal_sign_extension_checks':synthetic_instructions,
            'terminal_layout_checks':terminal_checks,'whole_terminal_profile_instructions':47,
            'reverse_next_dir64_field':{'rva':'0x198dbbf3','type':10,'raw_zero':True,'scope':'conditional terminal layout projection'},
            'independent_helpers':[{'path':str((TOOLS/n).relative_to(ROOT)),'sha256':sha(TOOLS/n)} for n in helpers],
            'outputs_sha256':{str(p.relative_to(ROOT)):sha(p) for p in output_paths},
            'limits':'Integer and sparse-byte checks under unchanged original bytes/normal completion; not native emulation, game execution, complete VM state, recovered gameplay methods or timing proof.'}
    safe_json(result)
    (OUT/'validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('outputs_sha256','independent_helpers','synthetic_negative_fixtures','literal_sign_extension_checks','recipe_case_counts')},ensure_ascii=False))


if __name__=='__main__':
    main()
