"""Phase38 bounded named-effect events and five fixed source handoffs.
Adds no native interpreter or runtime memory access. Parent snapshots now
include the loader constraints already verified in Phase29/30.
"""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json

from core_static_probe import candidate_graph
import pefile
from pe_byte_map import map_rva
from word_trace_memory import WordTraceMemory
from stack_logic_model import term
from flag_flow_model import scoped_binary,symbolic_shr64
from geometry_probe import runtime_target
from geometry_memory import frame_condition,copy_forward_256
from branch_constraints import preferred_from_loaded,narrow_value
from conditional_follow_model import external_snapshot
from dword_read_model import conditional_dword_snapshot
from loader_follow_model import nor32_value
from loader_stream_switch_model import recognize_switch,switch_dispatch,switch_specs

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def inherited_definitions(parent):
    """Carry conditional sources and logical flags even after byte splitting."""
    result=deepcopy(parent.get('symbol_definitions',parent['initial'].get('symbol_definitions',{})))
    def add(symbol,definition):
        if symbol in result and result[symbol]!=definition:raise ValueError('Conflicting symbolic definition')
        result[symbol]=deepcopy(definition)
    for row in parent['steps']:
        if row.get('conditional_external_read'):
            record=row['conditional_external_read']
            add(record['value']['symbol'],{'kind':'external_snapshot','record':record})
        for e in row['effects']:
            value=e['value']
            if value.get('source') in ('pushfq_after_nor64','pushfq_after_nand64','pushfq_after_nand32') and 'result_term' in value:
                add(value['symbol'],{'kind':'logical_flags','record':value})
            elif value.get('source')=='pushfq_after_shr64' and row.get('data_projection'):
                add(value['symbol'],{'kind':'shift_flags','record':value,'projection':row['data_projection']})
            elif value.get('source')=='repair_pushfq_snapshot' and value.get('arithmetic_definition'):
                add(value['symbol'],{'kind':'arithmetic_flags','record':value})
    return result


def zero_flag_predicate(value,definitions):
    """Attach a proved meaning to a retained ZF extraction; keep the term."""
    t=term(value)
    if t.get('op')!='extract' or (t.get('lsb'),t.get('bits'))!=(6,1) or t['arg'].get('op')!='opaque':return None
    definition=definitions.get(t['arg']['symbol'])
    if not definition or definition.get('kind') not in ('logical_flags','logical_flags32','addition_flags','addition_flags32'):return None
    result=definition['record'].get('result_term')
    if result is None:return None
    bits=32 if definition['kind'] in ('logical_flags32','addition_flags32') else 64
    return {'kind':'zero_test_u'+str(bits),'input_term':deepcopy(result),'value_domain':[0,1],
            'flags_symbol':t['arg']['symbol'],'bit':6,'projection_term':deepcopy(t),
            'basis':f'ZF of the retained value operation equals one iff its full{bits}bit result is zero; source definition retained.'}


def project_source_handoff(raw,pe,relocations,proof,mode,state,memory,bv,source_sha256):
    """Prepare one finite source effect without mutating any caller state."""
    def reject(reason,**details):return {'supported':False,'reason':reason,**details}
    registered=switch_specs();recipe=proof.get('recipe');spec=registered.get(recipe)
    if (not proof.get('supported') or spec is None or mode!=spec['input_mode'] or
        state.get('handler_rva')!=spec['root_rva']):
        return reject('handoff_input_contract_not_proved')
    contract=spec['profile_contract']
    if any(proof.get(k)!=v for k,v in contract.items()):return reject('handoff_profile_contract_changed')
    if source_sha256!=spec['original_sha256'] or source_sha256!=proof.get('original_sha256'):
        return reject('handoff_original_version_not_proved')
    if int(pe['image_base'],16)!=0x180000000:return reject('handoff_preferred_base_changed')
    saved,F=state['saved_cursor_offset_from_S'],state['frame_offset_from_S']
    pointer=memory.get(saved,8)
    if pointer is None:return reject('handoff_source_pointer_not_proved',pointer_value=None)
    try:preferred=preferred_from_loaded(pointer)
    except (ValueError,TypeError,KeyError):
        return reject('handoff_source_pointer_not_proved',pointer_value=deepcopy(pointer))
    field=int(proof['delta_field_rva'],16);mapping=map_rva(pe,field,8)
    if not mapping['file_backed'] or relocations.get(field)!=10:
        return reject('handoff_DIR64_not_proved',field_rva=hex(field),mapping=mapping)
    field_at=mapping['file_offset']
    if field_at!=int(proof['delta_field_file_offset'],16):
        return reject('handoff_DIR64_location_not_proved',field_rva=hex(field))
    if not 0<=field_at<=len(raw)-8 or raw[field_at:field_at+8]!=bytes(8):
        return reject('handoff_raw_zero_field_not_proved',field_rva=hex(field))
    source_rva=preferred-int(pe['image_base'],16)+proof['source_read_bias']
    source_map=map_rva(pe,source_rva,4)
    if not source_map['file_backed']:
        return reject('handoff_encoded_source_unavailable',unavailable_read={'rva':hex(source_rva),'bytes':4,'mapping':source_map})
    at=source_map['file_offset']
    if not 0<=at<=len(raw)-4:return reject('handoff_encoded_source_truncated')
    encoded=raw[at:at+4];result=switch_dispatch(recipe,preferred,int.from_bytes(encoded,'little'))
    if any(result.get(k)!=v for k,v in contract.items()):return reject('handoff_decoder_contract_changed')
    new_key=int(result['rolling_key_hex'],16)
    cursor=source_rva+proof['source_advance_after_read']
    if (result['normalized_key_hex']!=hex(preferred) or new_key>>32!=preferred>>32 or
        not 0<=new_key<1<<64 or result.get('source_cursor_rva',hex(cursor))!=hex(cursor)):
        return reject('handoff_key_or_cursor_not_proved')
    next_state={'handler_rva':result['next_target_rva'],'source_cursor_rva':hex(cursor),
        'rolling_key_hex':result['rolling_key_hex'],'saved_cursor_offset_from_S':saved+proof['saved_advance_bytes'],
        'frame_offset_from_S':F}
    ret=proof['dispatch_form'].endswith('_ret')
    tail=narrow_value(runtime_target(int(result['next_target_rva'],16)),bv) if ret else {
        'symbol':result['rolling_key_hex'],'value_u64_hex':result['rolling_key_hex'],'source':'key_save_residual'}
    effect={'offset_from_S':F-8,'bytes':8,'value':deepcopy(tail),'overwritten':deepcopy(memory.get(F-8,8)),
        'purpose':'native_dispatch_residual' if ret else 'native_key_residual'}
    return {'supported':True,'record':{'recipe':recipe,'input_mode':mode,'output_mode':proof['mode'],
        'input_state':deepcopy(state),'output_state':next_state,'pointer_offset_from_S':saved,
        'pointer_value':deepcopy(pointer),'preferred_pointer_hex':hex(preferred),
        'relocation':{'field_rva':hex(field),'type':10,'raw_hex':'00'*8,'file_offset':hex(field_at)},
        'source_read':{'rva':hex(source_rva),'file_offset':hex(at),'bytes':4,'raw_hex':encoded.hex()},
        'result':result,'effects':[effect],
        'next_contract':{k:proof[k] for k in ('mode','source_register','saved_cursor_register','key_register','target_register','dispatch_form')},
        'limits':'One of five fixed original source effects. Preparation is pure; only caller success commits saved/mode/F-8. No CPU interpretation or process access.'}}


def run_stage(stage,prior_name,out_name,recognize,specs,helper_names,max_events,prepare_cases):
    if not 1<=max_events<=2048:raise ValueError('Per-case bound must be1..2048')
    prior_dir=ROOT/'artifacts/game-research'/prior_name
    out=ROOT/'artifacts/game-research'/out_name
    (out/'cases').mkdir(parents=True,exist_ok=True);(out/'handlers').mkdir(exist_ok=True)
    prior,validation=read(prior_dir/'summary.json'),read(prior_dir/'validation.json')
    if not validation['passed']:raise ValueError('Prior validation not successful')
    for path,expected in validation['outputs_sha256'].items():
        if sha(ROOT/path)!=expected:raise ValueError('Frozen prior evidence changed: '+path)
    for item in prior['helper_hashes']+prior['dependencies']+validation['independent_helpers']:
        if sha(ROOT/item['path'])!=item['sha256']:raise ValueError('Frozen helper changed: '+item['path'])
    baseline_dir=ROOT/'artifacts/game-research/core-add32'
    baseline=read(baseline_dir/'summary.json')
    baseline_validation=read(baseline_dir/'validation.json')
    for item in baseline['helper_hashes']+baseline['dependencies']+baseline_validation['independent_helpers']:
        if sha(ROOT/item['path'])!=item['sha256']:raise ValueError('Inherited recipe helper changed: '+item['path'])
    source=Path(prior['source']['path'])
    if sha(source)!=prior['source']['sha256']:raise ValueError('Original DLL changed')
    raw=source.read_bytes()
    image=pefile.PE(data=raw,fast_load=True)
    image.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_BASERELOC']])
    relocations={e.rva:e.type for b in image.DIRECTORY_ENTRY_BASERELOC for e in b.entries}
    pe_path=ROOT/'artifacts/game-research/core-static/GameAssembly.dll.json'
    pe=read(pe_path)['layout']
    cases,handlers=[],{}
    for seed in prepare_cases(prior,raw,pe,out):
        meta={'path':seed['parent_file'],'sha256':seed['parent_sha256']}
        parent=read(ROOT/meta['path'])
        bv,residue,mode=parent['boolean_value'],parent['S_mod16'],seed['mode']
        if mode not in ('rdi_reverse','reverse','forward','r10_forward','r10_reverse','rsi_reverse'):raise ValueError('Unreviewed register layout')
        state=deepcopy(seed['state'])
        memory=WordTraceMemory.from_dump('saved_stack_base',seed['memory'])
        definitions=deepcopy(seed['symbol_definitions'])
        initial={'parent_file':meta['path'],'parent_sha256':meta['sha256'],'mode':mode,'state':deepcopy(state),
                 'memory':deepcopy(memory.dump()),'symbol_definitions':deepcopy(definitions),
                 'source_switch':deepcopy(seed['source_switch']),'condition':deepcopy(seed['condition']),'refinement_audit':deepcopy(seed['refinement_audit'])}
        steps,handoffs,events,external,seen=[],[],[],[],set()
        def commit_named_step(row):
            row.update(input_mode=mode,output_mode=mode)
            steps.append(row)
            events.append({'event_index':len(events),'kind':'named_effect','index':row['step'],
                           'input_mode':mode,'output_mode':mode})
        for event_index in range(max_events):
            j=len(steps)
            identity=hashlib.sha256(json.dumps([mode,state,memory.dump(),definitions],sort_keys=True).encode()).hexdigest()
            if identity in seen:frontier={'reason':'repeated_projected_state','state':state};break
            seen.add(identity)
            target=int(state['handler_rva'],16);root_key=mode,target
            if root_key not in handlers:
                graph=candidate_graph(raw,pe,[target],{},48,3072)
                ordinary=recognize(graph,mode);handoff=recognize_switch(graph,mode)
                if ordinary['supported'] and handoff['supported']:
                    proof={'supported':False,'reason':'ambiguous_named_effect_and_handoff'};event_kind='ambiguous'
                elif handoff['supported']:proof=handoff;event_kind='source_handoff'
                else:proof=ordinary;event_kind='named_effect' if ordinary['supported'] else 'unsupported'
                path=out/'handlers'/f'{mode}-{target:x}.json'
                report={'source':prior['source'],'mode':mode,'root_rva':hex(target),'graph':graph,'recognition':proof,'event_kind':event_kind}
                save(path,report);handlers[root_key]=path,report
            path,report=handlers[root_key];proof=report['recognition']
            if not proof['supported']:
                frontier={'reason':'no_reviewed_stream_event','state':state,'handler_file':str(path.relative_to(ROOT)),'recognition':proof};break
            kind=proof['recipe']
            if report['event_kind']=='source_handoff':
                projected=project_source_handoff(raw,pe,relocations,proof,mode,state,memory,bv,prior['source']['sha256'])
                if not projected['supported']:
                    frontier={'reason':projected['reason'],'state':state,'mode':mode,'handler_file':str(path.relative_to(ROOT)),
                              'uncommitted_candidate':projected};break
                row=projected['record'];row.update(handoff_index=len(handoffs),handler_file=str(path.relative_to(ROOT)),handler_sha256=sha(path))
                # No mutable state changes before complete fixed projection succeeds.
                effect=row['effects'][0];memory.store(effect['offset_from_S'],effect['bytes'],deepcopy(effect['value']))
                handoffs.append(row)
                events.append({'event_index':len(events),'kind':'source_handoff','index':row['handoff_index'],
                               'input_mode':row['input_mode'],'output_mode':row['output_mode']})
                state=deepcopy(row['output_state']);mode=row['output_mode'];continue
            if kind not in specs:raise ValueError('Reviewed recipe lacks a named effect contract')
            if kind in ('r10_source_reset_v1','rdi_mask_source_reset_v1'):
                saved,F=state['saved_cursor_offset_from_S'],state['frame_offset_from_S']
                pointer=memory.get(saved,8)
                try:preferred=preferred_from_loaded(pointer)
                except (ValueError,TypeError,KeyError):
                    frontier={'reason':'reset_source_pointer_not_proved','state':state,'handler_file':str(path.relative_to(ROOT)),'pointer_value':pointer};break
                field=int(proof['delta_field_rva'],16);mapping=map_rva(pe,field,8)
                if relocations.get(field)!=10 or not mapping['file_backed'] or raw[mapping['file_offset']:mapping['file_offset']+8]!=bytes(8):raise ValueError('Reset field not raw-zero DIR64')
                source_rva=preferred-int(pe['image_base'],16)+proof['source_read_bias'];source_map=map_rva(pe,source_rva,4)
                if not source_map['file_backed']:
                    frontier={'reason':'reset_encoded_source_unavailable','state':state,'handler_file':str(path.relative_to(ROOT)),'unavailable_read':{'rva':hex(source_rva),'mapping':source_map}};break
                at=source_map['file_offset'];encoded=raw[at:at+4]
                result=specs[kind]['decode'](preferred,int.from_bytes(encoded,'little'))
                ret=proof['dispatch_form'].endswith('_ret')
                tail=narrow_value(runtime_target(int(result['next_target_rva'],16)),bv) if ret else {'symbol':result['rolling_key_hex'],'value_u64_hex':result['rolling_key_hex'],'source':'key_save_residual'}
                before=memory.get(F-8,8);memory.store(F-8,8,tail)
                next_state={'handler_rva':result['next_target_rva'],'source_cursor_rva':hex(source_rva+proof['source_advance_after_read']),'rolling_key_hex':result['rolling_key_hex'],'saved_cursor_offset_from_S':saved+8,'frame_offset_from_S':F}
                commit_named_step({'step':j,'recipe':kind,'named_operation':'source_reset','operand_bytes':0,'value_bytes':8,'input_state':state,
                    'handler_file':str(path.relative_to(ROOT)),'handler_sha256':sha(path),'source_reads':[{'rva':hex(source_rva),'file_offset':hex(at),'bytes':4,'raw_hex':encoded.hex()}],
                    'value_reads':[{'offset_from_S':saved,'bytes':8,'value':deepcopy(pointer),'purpose':'new_encoded_source_pointer'}],
                    'conditional_external_read':None,'branch_condition':None,'result':result,
                    'effects':[{'offset_from_S':F-8,'bytes':8,'value':deepcopy(tail),'overwritten':deepcopy(before),'purpose':'native_dispatch_residual' if ret else 'native_key_residual'}],
                    'output_state':next_state,'data_projection':None,'derived_predicate':None,'frame_repair':None,'memory_copy':None,'post_copy_effects':[],
                    'source_reset':{'preferred_pointer_hex':hex(preferred),'relocation':{'field_rva':hex(field),'type':10,'raw_hex':'00'*8,'file_offset':hex(mapping['file_offset'])},
                                    'next_contract':{k:proof[k] for k in ('mode','source_register','saved_cursor_register','key_register','target_register','dispatch_form')}}})
                state=next_state;continue
            spec=specs[kind];op=spec['operation'];width=spec['operand_bytes'];value_size=spec.get('value_bytes',8)
            cursor,saved,F=int(state['source_cursor_rva'],16),state['saved_cursor_offset_from_S'],state['frame_offset_from_S']
            positions=(([(cursor-width,width)] if width else [])+[(cursor-width-4,4)]) if mode in ('rdi_reverse','reverse','r10_reverse','rsi_reverse') else (([(cursor,width)] if width else [])+[(cursor+width,4)])
            reads=[];unavailable=None
            for rva,size in positions:
                mapping=map_rva(pe,rva,size)
                if not mapping['file_backed']:
                    unavailable={'rva':hex(rva),'bytes':size,'mapping':mapping};break
                at=mapping['file_offset']
                reads.append({'rva':hex(rva),'file_offset':hex(at),'bytes':size,'raw_hex':raw[at:at+size].hex()})
            if unavailable:
                frontier={'reason':'encoded_source_unavailable','state':state,'handler_file':str(path.relative_to(ROOT)),'unavailable_read':unavailable};break
            key=int(state['rolling_key_hex'],16);word=int.from_bytes(bytes.fromhex(reads[-1]['raw_hex']),'little')
            operand=int.from_bytes(bytes.fromhex(reads[0]['raw_hex']),'little') if width else None
            result=spec['decode'](key,operand,word,target) if width else spec['decode'](key,word,target)
            push_size=value_size if op in ('constant','frame') else 8
            if op=='cursor_reset':
                reset_pointer=memory.get(saved)
                reset_address=term(reset_pointer) if reset_pointer else None
                if not reset_address or reset_address.get('op')!='address' or reset_address.get('base')!='saved_stack_base':
                    frontier={'reason':'reset_address_not_proved','state':state,'handler_file':str(path.relative_to(ROOT)),'pointer_value':reset_pointer};break
                proposed_saved=reset_address['offset_bytes']
            else:proposed_saved=saved+spec['saved_adjust_bytes'] if op in ('shr64_bytecount','nand32','add32','nor32') else saved-push_size
            condition=frame_condition(proposed_saved,F,residue) if proof['conditional_candidates'] else None
            can_repair=spec.get('allows_literal_repair') and proof.get('repair_profile',{}).get('supported')
            if condition and not condition['JA_taken'] and not can_repair:
                frontier={'reason':'stage_frame_repair_not_reviewed','state':state,'handler_file':str(path.relative_to(ROOT)),
                          'uncommitted_candidate':{'source_reads':reads,'result':result,'condition':condition}};break
            value_reads=[];opaque=None;projection=None;predicate=None;repair=None;copy_event=None;new_frame=F
            if op=='constant':
                n=int(result['decoded_value_hex'],16) if value_size==8 else result['decoded_value_u16'] if value_size==2 else result['decoded_value_u32']
                value={'symbol':hex(n),'value_u64_hex':hex(n),'source':'decoded_file_literal','stored_width_bits':value_size*8}
                new=saved-value_size;stores=[(new,value_size,value,'constant_push')]
            elif op=='cursor_reset':
                value_reads=[{'offset_from_S':saved,'bytes':8,'value':deepcopy(reset_pointer),'purpose':'cursor_reset_pointer'}]
                new=proposed_saved;stores=[]
            elif op=='decode_only':
                new=saved;stores=[]
            elif op=='cursor':
                value={'symbol':f'S{saved:+#x}','source':'symbolic_stack_address','base':'saved_stack_base','offset_bytes':saved}
                new=saved-8;stores=[(new,8,value,'saved_cursor_push')]
            elif op=='add32':
                left,right=memory.get(saved,4),memory.get(saved+4,4)
                if left is None or right is None:
                    frontier={'reason':'add32_saved_bytes_unknown','state':state,'handler_file':str(path.relative_to(ROOT))};break
                label=f'{stage}_{seed["id"]}_step{j}';value,flags=scoped_binary('stack_add32_flags_v1',left,right,label)
                for v in (value,flags):v['symbol']=v['symbol'].replace(f'phase19_step{label}',label)
                flags['result_term']=deepcopy(term(value));flags['arithmetic_width_bits']=32
                value_reads=[{'offset_from_S':saved,'bytes':4,'value':deepcopy(left),'purpose':'binary_left32'},
                             {'offset_from_S':saved+4,'bytes':4,'value':deepcopy(right),'purpose':'binary_right32'}]
                new=saved-4;stores=[(new+8,4,value,'add32_result'),(new,8,flags,'add32_flags')]
                definitions[flags['symbol']]={'kind':'addition_flags32','record':deepcopy(flags),'operand_terms':[deepcopy(term(left)),deepcopy(term(right))],'bits':32}
            elif op=='nor32':
                left,right=memory.get(saved,4),memory.get(saved+4,4)
                if left is None or right is None:
                    frontier={'reason':'nor32_saved_bytes_unknown','state':state,'handler_file':str(path.relative_to(ROOT))};break
                label=f'{stage}_{seed["id"]}_step{j}';value,flags=nor32_value(left,right,label)
                value_reads=[{'offset_from_S':saved,'bytes':4,'value':deepcopy(left),'purpose':'binary_left32'},
                             {'offset_from_S':saved+4,'bytes':4,'value':deepcopy(right),'purpose':'binary_right32'}]
                new=saved-4;stores=[(new+8,4,value,'nor32_result'),(new,8,flags,'nor32_flags')]
                definitions[flags['symbol']]={'kind':'logical_flags32','record':deepcopy(flags),'bits':32}
            elif op=='nand32':
                left,right=memory.get(saved,4),memory.get(saved+4,4)
                if left is None or right is None:
                    frontier={'reason':'nand32_saved_bytes_unknown','state':state,'handler_file':str(path.relative_to(ROOT))};break
                label=f'{stage}_{seed["id"]}_step{j}';value,flags=scoped_binary('stack_nand32_flags_v1',left,right,label)
                for v in (value,flags):v['symbol']=v['symbol'].replace(f'phase19_step{label}',label)
                value_reads=[{'offset_from_S':saved,'bytes':4,'value':deepcopy(left),'purpose':'binary_left32'},
                             {'offset_from_S':saved+4,'bytes':4,'value':deepcopy(right),'purpose':'binary_right32'}]
                new=saved-4;stores=[(new+8,4,value,'nand32_result'),(new,8,flags,'nand32_flags')]
                definitions[flags['symbol']]={'kind':'logical_flags32','record':deepcopy(flags),'bits':32}
            elif op in ('add','nor','nand'):
                left,right=memory.get(saved),memory.get(saved+8)
                if left is None or right is None:
                    frontier={'reason':'binary_saved_bytes_unknown','state':state,'handler_file':str(path.relative_to(ROOT))};break
                label=f'{stage}_{seed["id"]}_step{j}'
                operation={'add':'stack_add64_flags_v1','nor':'stack_nor64_flags_v1','nand':'stack_nand64_flags_v1'}[op]
                value,flags=scoped_binary(operation,left,right,label)
                for v in (value,flags):v['symbol']=v['symbol'].replace(f'phase19_step{label}',label)
                if op=='add':flags['result_term']=deepcopy(term(value));flags['arithmetic_width_bits']=64
                value_reads=[{'offset_from_S':saved,'bytes':8,'value':deepcopy(left),'purpose':'binary_left'},
                             {'offset_from_S':saved+8,'bytes':8,'value':deepcopy(right),'purpose':'binary_right'}]
                new=saved;stores=[(saved+8,8,value,op+'64_result'),(saved,8,flags,op+'64_flags')]
                if op in ('nor','nand') and 'result_term' in flags:definitions[flags['symbol']]={'kind':'logical_flags','record':deepcopy(flags)}
                if op=='add':definitions[flags['symbol']]={'kind':'addition_flags','record':deepcopy(flags),'operand_terms':[deepcopy(term(left)),deepcopy(term(right))],'bits':64}
            elif op=='shr64_bytecount':
                value,count_value=memory.get(saved),memory.get(saved+8,1)
                if value is None or count_value is None or term(count_value).get('op')!='const':
                    frontier={'reason':'shift_source_or_count_not_known','state':state,'handler_file':str(path.relative_to(ROOT)),'count_value':count_value};break
                count=int(term(count_value)['hex'],16)
                if count&63==0:
                    frontier={'reason':'zero_shift_flags_not_reviewed','state':state,'handler_file':str(path.relative_to(ROOT)),'raw_count_byte':count};break
                label=f'{stage}_{seed["id"]}_step{j}'
                shifted,flags,projection=symbolic_shr64(value,count,label)
                for v in (shifted,flags):v['symbol']=v['symbol'].replace(f'phase19_step{label}',label)
                predicate=zero_flag_predicate(shifted,definitions)
                definitions[flags['symbol']]={'kind':'shift_flags','record':deepcopy(flags),'projection':deepcopy(projection)}
                value_reads=[{'offset_from_S':saved,'bytes':8,'value':deepcopy(value),'purpose':'shift_value'},
                             {'offset_from_S':saved+8,'bytes':1,'value':deepcopy(count_value),'purpose':'shift_count_byte'}]
                new=proposed_saved;stores=[(new+8,8,shifted,'shr64_result'),(new,8,flags,'shr64_flags')]
            elif op=='saved_write64':
                pointer=memory.get(saved,8);address=term(pointer) if pointer else None
                if not address or address.get('op')!='address' or address.get('base')!='saved_stack_base':
                    frontier={'reason':'qword_saved_write_address_not_proved','state':state,'handler_file':str(path.relative_to(ROOT)),'address_value':pointer};break
                at=address['offset_bytes'];value=memory.get(saved+8,8)
                if value is None:
                    frontier={'reason':'qword_saved_write_value_bytes_unknown','state':state,'handler_file':str(path.relative_to(ROOT)),'source_offset_from_S':saved+8};break
                value_reads=[{'offset_from_S':saved,'bytes':8,'value':deepcopy(pointer),'purpose':'indirect_address'},
                             {'offset_from_S':saved+8,'bytes':8,'value':deepcopy(value),'purpose':'saved_qword_value'}]
                new=saved+16;stores=[(at,8,value,'saved_qword_indirect_write')]
            elif op in ('saved_read32','saved_write32'):
                pointer=memory.get(saved,8)
                address=term(pointer) if pointer else None
                if not address or address.get('op')!='address' or address.get('base')!='saved_stack_base':
                    frontier={'reason':'dword_saved_address_not_proved','state':state,'handler_file':str(path.relative_to(ROOT)),'address_value':pointer};break
                at=address['offset_bytes']
                value=memory.get(at,4) if op=='saved_read32' else memory.get(saved+8,4)
                if value is None:
                    frontier={'reason':'dword_saved_value_bytes_unknown','state':state,'handler_file':str(path.relative_to(ROOT)),'source_offset_from_S':at if op=='saved_read32' else saved+8};break
                value_reads=[{'offset_from_S':saved,'bytes':8,'value':deepcopy(pointer),'purpose':'indirect_address'},
                             {'offset_from_S':at if op=='saved_read32' else saved+8,'bytes':4,'value':deepcopy(value),'purpose':'saved_dword_value'}]
                new=saved+4 if op=='saved_read32' else saved+12
                stores=[(new if op=='saved_read32' else at,4,value,'saved_indirect_dword' if op=='saved_read32' else 'saved_dword_indirect_write')]
            elif op=='indirect_read32':
                pointer=memory.get(saved,8)
                if pointer is None:
                    frontier={'reason':'dword_indirect_pointer_bytes_unknown','state':state,'handler_file':str(path.relative_to(ROOT))};break
                label=f'{stage}_{seed["id"]}_step{j}'
                value,definition=conditional_dword_snapshot(label,pointer,proof['checkpoints']['indirect_load']['instruction']['rva'],memory)
                definitions[value['symbol']]=definition
                opaque={'id':label,'kind':'conditional_arbitrary_dword','value':deepcopy(value),'bytes':4,'address_value':deepcopy(pointer),
                        'instruction_rva':proof['checkpoints']['indirect_load']['instruction']['rva'],'actual_data_read':False,
                        'alias_definition_symbol':value['symbol'],'assumption':'Normal completion; known S aliases constrain each byte before the store; no object/address domain assumed.'}
                value_reads=[{'offset_from_S':saved,'bytes':8,'value':deepcopy(pointer),'purpose':'indirect_address'}]
                new=saved+4;stores=[(new,4,value,'conditional_indirect_dword')]
            elif op in ('external_read','saved_read'):
                pointer=memory.get(saved)
                if pointer is None:
                    frontier={'reason':'indirect_pointer_bytes_unknown','state':state,'handler_file':str(path.relative_to(ROOT))};break
                if op=='saved_read':
                    address=term(pointer)
                    if address.get('op')!='address' or address.get('base')!='saved_stack_base':
                        frontier={'reason':'saved_indirect_address_not_proved','state':state,'handler_file':str(path.relative_to(ROOT)),'address_value':pointer};break
                    at=address['offset_bytes'];value=memory.get(at)
                    if value is None:
                        frontier={'reason':'saved_indirect_bytes_unknown','state':state,'handler_file':str(path.relative_to(ROOT)),'source_offset_from_S':at};break
                    value_reads=[{'offset_from_S':saved,'bytes':8,'value':deepcopy(pointer),'purpose':'indirect_address'},
                                 {'offset_from_S':at,'bytes':8,'value':deepcopy(value),'purpose':'saved_indirect_value'}]
                else:
                    try:
                        preferred=preferred_from_loaded(pointer);data_rva=preferred-int(pe['image_base'],16)
                        mapping=map_rva(pe,data_rva,8)
                    except (ValueError,TypeError):
                        frontier={'reason':'indirect_address_provenance_unknown','state':state,'handler_file':str(path.relative_to(ROOT)),'address_value':pointer};break
                    if mapping['file_backed'] or mapping.get('reason')!='virtual_only_no_raw_bytes':
                        frontier={'reason':'indirect_domain_not_reviewed','state':state,'handler_file':str(path.relative_to(ROOT)),'mapping':mapping};break
                    label=f'{stage}_{seed["id"]}_step{j}'
                    value=external_snapshot(label,pointer,proof['checkpoints']['indirect_load']['instruction']['rva'])
                    opaque={'id':label,'value':value,'address_source_offset_from_S':saved,'preferred_va':hex(preferred),'rva':hex(data_rva),
                            'bytes':8,'mapping':mapping,'actual_data_read':False,'assumption':'Normal completion; arbitrary fresh value per read; image and stack storage separate.'}
                    value_reads=[{'offset_from_S':saved,'bytes':8,'value':deepcopy(pointer),'purpose':'indirect_address'}]
                    definitions[value['symbol']]={'kind':'external_snapshot','record':deepcopy(opaque)}
                new=saved;stores=[(saved,8,value,'conditional_indirect_qword' if opaque else 'saved_indirect_qword')]
            elif op in ('transport','frame'):
                at=F+result['frame_offset_bytes'] if op=='frame' else saved;value=memory.get(at,value_size)
                if value is None:
                    frontier={'reason':'saved_or_frame_bytes_unknown','state':state,'handler_file':str(path.relative_to(ROOT)),'source_offset_from_S':at};break
                value_reads=[{'offset_from_S':at,'bytes':value_size,'value':deepcopy(value),'purpose':'frame_value' if op=='frame' else 'saved_value'}]
                new=saved-value_size if op=='frame' else saved+value_size
                stores=[(new if op=='frame' else F+result['frame_offset_bytes'],value_size,value,'frame_value_push' if op=='frame' else 'frame_transport_'+str(value_size)+'B')]
            else:raise ValueError('Unreviewed named operation '+op)
            is_ret=proof['dispatch_form'].endswith('_ret')
            r10_repair=bool(condition and not condition['JA_taken'] and proof['repair_profile']['kind']=='literal_r10_target_frame_repair_v1')
            key_repair=bool(condition and not condition['JA_taken'] and proof['repair_profile']['kind']=='literal_reverse_key_frame_repair_v1')
            residual_target=is_ret and not (r10_repair or key_repair)
            residual=narrow_value(runtime_target(int(result['next_target_rva'],16)),bv) if residual_target else {'symbol':result['rolling_key_hex'],'value_u64_hex':result['rolling_key_hex'],'source':'key_save_residual'}
            residual_store=(F-8,8,residual,'native_dispatch_residual' if residual_target else 'native_key_residual')
            stores.append(residual_store)
            if condition and not condition['JA_taken']:
                new_frame=condition['new_frame_offset_from_S']
                label=f'{stage}_{seed["id"]}_step{j}'
                flags_name=f'repair_flags_snapshot({label})'
                flags={'symbol':flags_name,'term':{'op':'opaque','symbol':flags_name},'source':'repair_pushfq_snapshot',
                       'arithmetic_definition':{'operation':'sub64','left_term':{'op':'address','base':'saved_stack_base','offset_bytes':new_frame+256},
                           'right_term':{'op':'const','hex':'0x100'},'result_term':{'op':'address','base':'saved_stack_base','offset_bytes':new_frame},
                           'instruction_rva':proof['repair_profile']['flags_arithmetic_instruction_rva']},
                       'known_arithmetic_bits':{},'limits':'Saved arithmetic flags constrained by the original SUB; other RFLAGS bits remain unknown.'}
                source_cursor=cursor-width-4
                saved_rva=int(result['next_target_rva'],16) if r10_repair else source_cursor
                source_value=narrow_value(runtime_target(saved_rva),bv)
                source_value['source']='repair_saved_dispatch_target' if r10_repair else 'repair_saved_source_cursor'
                if key_repair:
                    source_value={'symbol':result['rolling_key_hex'],'value_u64_hex':result['rolling_key_hex'],'source':'repair_saved_rolling_key'}
                stores.extend([(new_frame-8,8,source_value,'repair_key_save' if key_repair else 'repair_target_save' if r10_repair else 'repair_source_save'),(new_frame-16,8,flags,'repair_flags_save')])
                definitions[flags_name]={'kind':'arithmetic_flags','record':deepcopy(flags)}
                repair={'profile':proof['repair_profile'],'old_frame_offset_from_S':F,'new_frame_offset_from_S':new_frame,
                        'saved_role':'dispatch_target' if r10_repair else 'source_cursor','saved_value_rva':hex(saved_rva),'copy_bytes':256,
                        'limits':'Only byte-copy effects and saved slots/role contract are projected, not a complete CPU snapshot.'}
                if key_repair:
                    repair.pop('saved_value_rva');repair.update(saved_role='rolling_key',saved_value_hex=result['rolling_key_hex'])
            effects=[]
            for at,size,value,purpose in stores:
                before=memory.get(at,size);memory.store(at,size,value)
                effects.append({'offset_from_S':at,'bytes':size,'value':deepcopy(value),'overwritten':deepcopy(before),'purpose':purpose})
            if repair:copy_event=copy_forward_256(memory,F,new_frame)
            post_copy_effects=[]
            if r10_repair or key_repair:
                tail=narrow_value(runtime_target(int(result['next_target_rva'],16)),bv)
                before=memory.get(new_frame-8,8);memory.store(new_frame-8,8,tail)
                post_copy_effects.append({'offset_from_S':new_frame-8,'bytes':8,'value':deepcopy(tail),'overwritten':deepcopy(before),'purpose':'native_dispatch_residual_after_copy'})
            next_state={'handler_rva':result['next_target_rva'],'source_cursor_rva':hex(cursor+(-width-4 if mode in ('rdi_reverse','reverse','r10_reverse','rsi_reverse') else width+4)),
                        'rolling_key_hex':result['rolling_key_hex'],'saved_cursor_offset_from_S':new,'frame_offset_from_S':new_frame}
            commit_named_step({'step':j,'recipe':kind,'named_operation':op,'operand_bytes':width,'value_bytes':value_size,'input_state':state,
                          'handler_file':str(path.relative_to(ROOT)),'handler_sha256':sha(path),'source_reads':reads,'value_reads':value_reads,
                          'conditional_external_read':opaque,'branch_condition':condition,'result':result,'effects':effects,'output_state':next_state})
            steps[-1].update(data_projection=projection,derived_predicate=predicate,frame_repair=repair,memory_copy=copy_event,post_copy_effects=post_copy_effects)
            if opaque:external.append(opaque['id'])
            state=next_state
        else:frontier={'reason':'projection_event_bound','state':state}
        frontier['mode']=mode
        case={'schema':2,'id':seed['id'],'condition':seed['condition'],'boolean_value':bv,'S_mod16':residue,'mode':mode,
              'initial_mode':initial['mode'],'constraints':deepcopy(parent['constraints']),'initial':initial,'steps':steps,
              'source_handoffs':handoffs,'events':events,'conditional_external_reads':external,
              'symbol_definitions':definitions,'final_memory':memory.dump(),'frontier':frontier}
        path=out/'cases'/f"{seed['id']}.json";save(path,case)
        cases.append({'id':seed['id'],'condition':seed['condition'],'boolean_value':bv,'S_mod16':residue,'mode':mode,'path':str(path.relative_to(ROOT)),'sha256':sha(path),
                      'initial_mode':initial['mode'],'projected_steps':len(steps),'source_handoffs':len(handoffs),'ordered_events':len(events),
                      'conditional_external_reads':len(external),'frontier':frontier})
    helpers={item['path']:item for item in baseline['helper_hashes']+prior['helper_hashes']}
    for name in helper_names:
        p=TOOLS/name;path=str(p.relative_to(ROOT));helpers[path]={'path':path,'sha256':sha(p)}
    summary={'source':prior['source'],'stage':stage,'cases':cases,'max_events_per_case':max_events,
             'schema':2,'total_conditional_step_instances':sum(c['projected_steps'] for c in cases),
             'fixed_source_handoff_instances':sum(c['source_handoffs'] for c in cases),
             'ordered_event_instances':sum(c['ordered_events'] for c in cases),
             'registered_fixed_handoff_profiles':len(switch_specs()),'different_reached_layout_roots':len(handlers),
             'different_native_instruction_addresses':len({r['rva'] for _,h in handlers.values() for b in h['graph']['blocks'] for r in b['instructions']}),
             'conditional_external_read_instances':sum(c['conditional_external_reads'] for c in cases),'helper_hashes':list(helpers.values()),
             'dependencies':[{'path':str(p.relative_to(ROOT)),'sha256':sha(p)} for p in (prior_dir/'summary.json',prior_dir/'validation.json',pe_path)],
             'limits':['Named fixed-rule/data-effect projections only, not a general native interpreter. No DLL execution or process/host memory access.',
                       'Inherited unknown reads/logical flag definitions persist across mixed-width stores; synthetic values are not acquired game data.',
                       'Normal completion, unchanged source bytes, flat64/no address wrap and separate image/stack domains remain conditions.']}
    save(out/'summary.json',summary)
    print(json.dumps({'cases':len(cases),'step_counts':dict(Counter(c['mode']+':'+str(c['projected_steps']) for c in cases)),
                      'frontiers':dict(Counter(c['frontier']['reason'] for c in cases)),'roots':len(handlers),
                      'handoffs':summary['fixed_source_handoff_instances'],'events':summary['ordered_event_instances'],
                      'new_external_instances':summary['conditional_external_read_instances']},ensure_ascii=False))
