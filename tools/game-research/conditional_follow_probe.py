"""Continue32 states with explicit RDI roles and conditional unknown reads."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import argparse
import hashlib
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-follow'
PRIOR=ROOT/'artifacts/game-research/core-layouts'
sys.path.insert(0,str(TOOLS))
from core_static_probe import candidate_graph
from pe_byte_map import map_rva
from word_trace_memory import WordTraceMemory
from branch_constraints import preferred_from_loaded,narrow_value
from geometry_probe import runtime_target
from geometry_memory import frame_condition
from flag_flow_model import scoped_binary
from stack_logic_model import term
from layout_transport_model import decode_transport,decode_constant,decode_frame,decode_add,decode_cursor
from conditional_follow_model import recognize_follow,rdi_dispatch,indirect_forward_dispatch,external_snapshot,rdi_constant_dispatch,forward_nor_dispatch,rdi_frame_dispatch,forward_cursor_dispatch,rdi_add_dispatch,forward_stack_read_dispatch,rdi_cursor_dispatch


def read(p):
    return json.loads(p.read_text(encoding='utf-8'))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def save(p,v):
    p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--max-steps',type=int,default=128)
    args=ap.parse_args()
    if not 1<=args.max_steps<=1024:raise ValueError('Per-case bound must be1..1024')
    (OUT/'cases').mkdir(parents=True,exist_ok=True)
    (OUT/'handlers').mkdir(exist_ok=True)
    prior,validation=read(PRIOR/'summary.json'),read(PRIOR/'validation.json')
    for path,expected in validation['outputs_sha256'].items():
        if sha(ROOT/path)!=expected:raise ValueError('Frozen Phase22 evidence changed')
    for item in prior['helper_hashes']+prior['dependencies']+validation['independent_helpers']:
        if sha(ROOT/item['path'])!=item['sha256']:raise ValueError('Frozen helper changed')
    if sha(TOOLS/'validate_layout_transports.py')!=validation['validator_sha256']:raise ValueError('Frozen validator changed')
    source=Path(prior['source']['path'])
    if sha(source)!=prior['source']['sha256']:raise ValueError('Original DLL changed')
    raw=source.read_bytes()
    pe=read(ROOT/'artifacts/game-research/core-static/GameAssembly.dll.json')['layout']
    cases,handlers=[],{}
    for meta in prior['cases']:
        parent=read(ROOT/meta['path'])
        bv,residue=parent['boolean_value'],parent['S_mod16']
        mode='rdi_reverse' if bv==0 else 'forward'
        if bv==0:
            contract=parent['frontier']['next_contract']
            assert (contract['source_cursor_register'],contract['saved_cursor_register'],contract['rolling_key_register'],contract['dispatch_target_register'])==('rdi','r8','r11','r9')
            state={'handler_rva':contract['target_rva'],'source_cursor_rva':contract['source_cursor_rva'],'rolling_key_hex':contract['rolling_key_hex'],
                   'saved_cursor_offset_from_S':contract['saved_cursor_offset_from_S'],'frame_offset_from_S':contract['frame_offset_from_S']}
            snapshot=parent['frontier']['post_memory']
        else:
            state=deepcopy(parent['frontier']['state'])
            snapshot=parent['final_memory']
        memory=WordTraceMemory.from_dump('saved_stack_base',snapshot)
        initial={'parent_file':meta['path'],'parent_sha256':meta['sha256'],'mode':mode,'state':deepcopy(state),'memory':deepcopy(snapshot)}
        steps,seen,external=[] ,set(),[]
        for j in range(args.max_steps):
            identity=json.dumps([state,memory.dump()],sort_keys=True)
            if identity in seen:
                frontier={'reason':'repeated_projected_state','state':state};break
            seen.add(identity)
            target=int(state['handler_rva'],16)
            identity_root=(mode,target)
            if identity_root not in handlers:
                graph=candidate_graph(raw,pe,[target],{},48,3072)
                proof=recognize_follow(graph,mode)
                path=OUT/'handlers'/f'{mode}-{target:x}.json'
                report={'source':prior['source'],'mode':mode,'root_rva':hex(target),'graph':graph,'recognition':proof}
                save(path,report);handlers[identity_root]=(path,report)
            path,report=handlers[identity_root]
            proof=report['recognition']
            if not proof['supported']:
                frontier={'reason':'no_reviewed_follow_recipe','state':state,'handler_file':str(path.relative_to(ROOT)),'recognition':proof};break
            kind=proof['recipe']
            is_rdi=kind=='rdi_context_qword_v1'
            indirect=kind.startswith('layout_indirect_')
            stack_read=kind=='forward_saved_qword_load_v1'
            constant=kind.startswith('layout_constant_') or kind=='rdi_constant_qword_v1'
            frame_push=kind.startswith('layout_frame_') or kind=='rdi_frame_qword_v1'
            add=kind.startswith('layout_add64_') or kind=='rdi_add64_flags_v1'
            nor=kind=='forward_nor64_flags_v1'
            cursor_push=kind.startswith('layout_cursor_') or kind in ('forward_cursor_push_v1','rdi_cursor_push_v1')
            width=8 if constant else 0 if indirect or stack_read or add or nor or cursor_push else 1
            cursor,saved,F=int(state['source_cursor_rva'],16),state['saved_cursor_offset_from_S'],state['frame_offset_from_S']
            positions=(([(cursor-width,width)] if width else [])+[(cursor-width-4,4)]) if mode=='rdi_reverse' else (([(cursor,width)] if width else [])+[(cursor+width,4)])
            reads=[]
            for rva,size in positions:
                mapping=map_rva(pe,rva,size)
                if not mapping['file_backed']:raise ValueError('Encoded source has no original bytes')
                at=mapping['file_offset']
                reads.append({'rva':hex(rva),'file_offset':hex(at),'bytes':size,'raw_hex':raw[at:at+size].hex()})
            operand=int.from_bytes(bytes.fromhex(reads[0]['raw_hex']),'little') if width else None
            word=int.from_bytes(bytes.fromhex(reads[-1]['raw_hex']),'little')
            key=int(state['rolling_key_hex'],16)
            if is_rdi:result=rdi_dispatch(key,operand,word,target)
            elif kind=='rdi_constant_qword_v1':result=rdi_constant_dispatch(key,operand,word,target)
            elif kind=='rdi_frame_qword_v1':result=rdi_frame_dispatch(key,operand,word,target)
            elif indirect:result=indirect_forward_dispatch(key,word,target)
            elif nor:result=forward_nor_dispatch(key,word,target)
            elif kind=='forward_cursor_push_v1':result=forward_cursor_dispatch(key,word,target)
            elif kind=='rdi_cursor_push_v1':result=rdi_cursor_dispatch(key,word,target)
            elif kind=='rdi_add64_flags_v1':result=rdi_add_dispatch(key,word,target)
            elif stack_read:result=forward_stack_read_dispatch(key,word,target)
            elif add or cursor_push:result=(decode_add if add else decode_cursor)('forward',key,word,target)
            else:result=(decode_constant if constant else decode_frame if frame_push else decode_transport)('forward',key,operand,word,target)
            condition=frame_condition(saved-8,F,residue) if constant or frame_push or cursor_push else None
            if condition and not condition['JA_taken']:
                frontier={'reason':'follow_frame_repair_not_reviewed','state':state,'handler_file':str(path.relative_to(ROOT)),
                          'uncommitted_candidate':{'source_reads':reads,'result':result,'condition':condition}};break
            value_reads=[]
            opaque=None
            if indirect:
                pointer=memory.get(saved)
                try:
                    preferred=preferred_from_loaded(pointer)
                    data_rva=preferred-int(pe['image_base'],16)
                    mapping=map_rva(pe,data_rva,8)
                except (ValueError,TypeError):
                    frontier={'reason':'indirect_address_provenance_unknown','state':state,'handler_file':str(path.relative_to(ROOT)),'address_value':pointer};break
                if mapping['file_backed'] or mapping.get('reason')!='virtual_only_no_raw_bytes':
                    frontier={'reason':'indirect_domain_not_reviewed','state':state,'handler_file':str(path.relative_to(ROOT)),'address_value':pointer,'mapping':mapping};break
                label=f'phase23_b{bv}_a{residue}_step{j}'
                value=external_snapshot(label,pointer,proof['checkpoints']['indirect_load']['instruction']['rva'])
                opaque={'id':label,'value':value,'address_source_offset_from_S':saved,'preferred_va':hex(preferred),'rva':hex(data_rva),
                        'bytes':8,'mapping':mapping,'actual_data_read':False,'assumption':'Only the normal-completion branch; arbitrary fresh value for each read, image/stack storage domains separate.'}
                value_reads=[{'offset_from_S':saved,'bytes':8,'value':deepcopy(pointer),'purpose':'indirect_address'}]
                new=saved;stores=[(saved,value,'conditional_indirect_qword')]
            elif stack_read:
                pointer=memory.get(saved)
                address=term(pointer) if pointer else None
                if not address or address.get('op')!='address' or address.get('base')!='saved_stack_base':
                    frontier={'reason':'saved_indirect_address_not_proved','state':state,'handler_file':str(path.relative_to(ROOT)),'address_value':pointer};break
                at=address['offset_bytes'];value=memory.get(at)
                if value is None:
                    frontier={'reason':'saved_indirect_bytes_unknown','state':state,'handler_file':str(path.relative_to(ROOT)),'address_value':pointer,'source_offset_from_S':at};break
                value_reads=[{'offset_from_S':saved,'bytes':8,'value':deepcopy(pointer),'purpose':'indirect_address'},
                             {'offset_from_S':at,'bytes':8,'value':deepcopy(value),'purpose':'saved_indirect_value'}]
                new=saved;stores=[(saved,value,'saved_indirect_qword')]
            elif constant:
                value={'symbol':result['decoded_value_hex'],'value_u64_hex':result['decoded_value_hex'],'source':'decoded_file_literal'}
                new=saved-8;stores=[(new,value,'constant_qword_push')]
            elif cursor_push:
                value={'symbol':f'S{saved:+#x}','source':'symbolic_stack_address','base':'saved_stack_base','offset_bytes':saved}
                new=saved-8;stores=[(new,value,'saved_cursor_push')]
            elif add or nor:
                left,right=memory.get(saved),memory.get(saved+8)
                if left is None or right is None:raise ValueError('Unknown saved ADD bytes')
                label=f'phase23_b{bv}_a{residue}_step{j}'
                value,flags=scoped_binary('stack_nor64_flags_v1' if nor else 'stack_add64_flags_v1',left,right,label)
                for v in (value,flags):v['symbol']=v['symbol'].replace(f'phase19_step{label}',label)
                value_reads=[{'offset_from_S':saved,'bytes':8,'value':deepcopy(left),'purpose':'add_left'},
                             {'offset_from_S':saved+8,'bytes':8,'value':deepcopy(right),'purpose':'add_right'}]
                new=saved;stores=[(saved+8,value,'nor64_result' if nor else 'add64_result'),(saved,flags,'nor64_flags' if nor else 'add64_flags')]
            else:
                at=F+result['frame_offset_bytes'] if frame_push else saved
                value=memory.get(at)
                if value is None:
                    frontier={'reason':'unknown_saved_or_frame_bytes','state':state,'handler_file':str(path.relative_to(ROOT)),'source_offset_from_S':at};break
                value_reads=[{'offset_from_S':at,'bytes':8,'value':deepcopy(value),'purpose':'frame_value' if frame_push else 'saved_value'}]
                new=saved-8 if frame_push else saved+8
                stores=[(new if frame_push else F+result['frame_offset_bytes'],value,'frame_qword_push' if frame_push else 'qword_frame_transport')]
            is_ret=proof['dispatch_form'].endswith('_ret')
            residual=narrow_value(runtime_target(int(result['next_target_rva'],16)),bv) if is_ret else {'symbol':result['rolling_key_hex'],'value_u64_hex':result['rolling_key_hex'],'source':'key_save_residual'}
            stores.append((F-8,residual,'native_dispatch_residual' if is_ret else 'native_key_residual'))
            effects=[]
            for at,value,purpose in stores:
                before=memory.get(at)
                memory.store(at,8,value)
                effects.append({'offset_from_S':at,'bytes':8,'value':deepcopy(value),'overwritten':deepcopy(before),'purpose':purpose})
            next_state={'handler_rva':result['next_target_rva'],'source_cursor_rva':hex(cursor+(-width-4 if mode=='rdi_reverse' else width+4)),
                        'rolling_key_hex':result['rolling_key_hex'],'saved_cursor_offset_from_S':new,'frame_offset_from_S':F}
            steps.append({'step':j,'recipe':kind,'input_state':state,'handler_file':str(path.relative_to(ROOT)),'handler_sha256':sha(path),
                          'source_reads':reads,'value_reads':value_reads,'conditional_external_read':opaque,'branch_condition':condition,
                          'result':result,'effects':effects,'output_state':next_state})
            if opaque:external.append(opaque['id'])
            state=next_state
        else:frontier={'reason':'projection_step_bound','state':state}
        case={'boolean_value':bv,'S_mod16':residue,'mode':mode,'constraints':parent['constraints'],'initial':initial,'steps':steps,
              'conditional_external_reads':external,'final_memory':memory.dump(),'frontier':frontier}
        path=OUT/'cases'/f'b{bv}-residue-{residue:02d}.json';save(path,case)
        cases.append({'boolean_value':bv,'S_mod16':residue,'mode':mode,'path':str(path.relative_to(ROOT)),'sha256':sha(path),
                      'projected_steps':len(steps),'conditional_external_reads':len(external),'frontier':frontier})
    helpers=['conditional_follow_model.py','conditional_follow_probe.py','layout_transport_model.py','word_trace_memory.py','trace_memory.py',
             'geometry_memory.py','geometry_probe.py','branch_constraints.py','flag_flow_model.py','stack_logic_model.py','stack_value_model.py',
             'context_transport_model.py','core_static_probe.py','pe_byte_map.py']
    summary={'source':prior['source'],'cases':cases,'max_steps_per_case':args.max_steps,'total_conditional_step_instances':sum(c['projected_steps'] for c in cases),
             'different_reached_layout_roots':len(handlers),'different_native_instruction_addresses':len({r['rva'] for _,h in handlers.values() for b in h['graph']['blocks'] for r in b['instructions']}),
             'conditional_external_read_instances':sum(c['conditional_external_reads'] for c in cases),
             'helper_hashes':[{'path':str((TOOLS/n).relative_to(ROOT)),'sha256':sha(TOOLS/n)} for n in helpers],
             'dependencies':[{'path':str(p.relative_to(ROOT)),'sha256':sha(p)} for p in (PRIOR/'summary.json',PRIOR/'validation.json')],
             'limits':['Fixed reviewed integer/data effects only; no native instruction interpreter, DLL loading/execution or process memory access.',
                       'External snapshots are unconstrained single-read variables under normal completion and separate image/stack domains, not acquired game data.',
                       'No game methods, timing windows or runtime performance acceptance implied.']}
    save(OUT/'summary.json',summary)
    print(json.dumps({'cases':len(cases),'step_counts':dict(Counter(c['mode']+':'+str(c['projected_steps']) for c in cases)),
                      'frontiers':dict(Counter(c['frontier']['reason'] for c in cases)),'roots':len(handlers),'external_instances':summary['conditional_external_read_instances']},ensure_ascii=False))


if __name__=='__main__':main()
