"""Audit two nonzero-U callback tails and continue the remaining three cases."""
from pathlib import Path
from copy import deepcopy
import argparse
import sys

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
sys.path[:0]=[str(TOOLS),str(TOOLS/'python')]
import pefile
from core_static_probe import candidate_graph
from pe_byte_map import map_rva
from word_trace_memory import WordTraceMemory
from branch_constraints import preferred_from_loaded,narrow_value
from geometry_probe import runtime_target
from loader_callbacks_engine import run_stage,read,sha,save
from loader_callbacks_model import recognize_following,recipe_specs
from loader_resume_switch_model import recognize_switch,switch_dispatch,ORIGINAL_SHA256
from loader_callbacks_return_model import review_return

HELPERS=['loader_callbacks_model.py','loader_callbacks_rsi_model.py',
    'loader_callbacks_dword_model.py','loader_callbacks_return_model.py','loader_callbacks_engine.py','loader_callbacks_probe.py']


def prepare_cases(prior,raw,pe,out):
    if prior['source']['sha256']!=ORIGINAL_SHA256:raise ValueError('Wrong source version')
    (out/'switches').mkdir(exist_ok=True);(out/'boundaries').mkdir(exist_ok=True)
    image=pefile.PE(data=raw,fast_load=True)
    image.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_BASERELOC']])
    relocations={e.rva:e.type for b in image.DIRECTORY_ENTRY_BASERELOC for e in b.entries}
    prior_partition_path=ROOT/'artifacts/game-research/core-loader-exit/partition.json'
    previous=read(prior_partition_path);carried=deepcopy(previous['carried_returns'])
    native_path=ROOT/previous['native_boundary_report_file']
    if sha(native_path)!=previous['native_boundary_report_sha256']:raise ValueError('Changed carried native report')
    native=deepcopy(read(native_path)['reports'])
    for item in carried:
        for file_key,hash_key in (('parent_file','parent_sha256'),('return_report_file','return_report_sha256')):
            if sha(ROOT/item[file_key])!=item[hash_key]:raise ValueError('Carried return changed')
    for item in native:
        for file_key,hash_key in (('parent_file','parent_sha256'),('handler_file','handler_sha256')):
            if sha(ROOT/item[file_key])!=item[hash_key]:raise ValueError('Carried native handoff changed')
    profiles={};seeds=[];groups=[];boundaries=[]
    for meta in prior['cases']:
        path=ROOT/meta['path'];parent=read(path)
        if sha(path)!=meta['sha256']:raise ValueError('Changed parent case')
        state=deepcopy(parent['frontier']['state']);old=deepcopy(state)
        if state['handler_rva']=='0x198be7f7':
            prior_handler=ROOT/parent['frontier']['handler_file'];graph=read(prior_handler)['graph']
            proof=review_return(graph,parent)
            if not proof['supported']:raise ValueError('Unreviewed callback return: '+proof['reason'])
            report_path=out/'boundaries'/f'{parent["id"]}.json'
            save(report_path,{'source':prior['source'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],
                'prior_handler_file':str(prior_handler.relative_to(ROOT)),'prior_handler_sha256':sha(prior_handler),
                'graph':graph,'proof':proof})
            boundaries.append({'id':parent['id'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],
                'handler_file':str(report_path.relative_to(ROOT)),'handler_sha256':sha(report_path),
                'proof':proof,'additional_named_steps':0,'return_target_observed':False})
            groups.append({'parent_id':parent['id'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],
                'kind':'new_nonzero_U_callback_boundary','partitions':[parent['id']]})
            continue
        memory=WordTraceMemory.from_dump('saved_stack_base',parent['final_memory']);mode=parent['mode'];record=None
        if mode=='rdi_reverse':
            root=int(old['handler_rva'],16)
            if root not in profiles:
                graph=candidate_graph(raw,pe,[root],{},48,3072);proof=recognize_switch(graph)
                if not proof['supported']:raise ValueError('Unreviewed source prefix: '+proof['reason'])
                report_path=out/'switches'/f'rva-{root:x}.json'
                save(report_path,{'source':prior['source'],'root_rva':hex(root),'graph':graph,'recognition':proof})
                profiles[root]=report_path,proof
            report_path,proof=profiles[root]
            if proof['input_mode']!=mode:raise ValueError('Wrong source prefix input mode')
            saved,F=old['saved_cursor_offset_from_S'],old['frame_offset_from_S']
            pointer=memory.get(saved,8);preferred=preferred_from_loaded(pointer)
            field=int(proof['delta_field_rva'],16);mapping=map_rva(pe,field,8)
            if not mapping['file_backed'] or relocations.get(field)!=10 or raw[mapping['file_offset']:mapping['file_offset']+8]!=bytes(8):
                raise ValueError('Prefix field is not raw-zero DIR64')
            source_rva=preferred-int(pe['image_base'],16)+proof['source_read_bias'];source_map=map_rva(pe,source_rva,4)
            if not source_map['file_backed']:raise ValueError('Prefix source DWORD unavailable')
            at=source_map['file_offset'];encoded=raw[at:at+4]
            result=switch_dispatch(proof['recipe'],preferred,int.from_bytes(encoded,'little'))
            ret=proof['dispatch_form'].endswith('_ret')
            tail=narrow_value(runtime_target(int(result['next_target_rva'],16)),parent['boolean_value']) if ret else {
                'symbol':result['rolling_key_hex'],'value_u64_hex':result['rolling_key_hex'],'source':'key_save_residual'}
            before=memory.get(F-8,8);memory.store(F-8,8,tail)
            mode=proof['mode'];state={'handler_rva':result['next_target_rva'],
                'source_cursor_rva':hex(source_rva+proof['source_advance_after_read']),
                'rolling_key_hex':result['rolling_key_hex'],'saved_cursor_offset_from_S':saved+proof['saved_advance_bytes'],'frame_offset_from_S':F}
            record={'handler_file':str(report_path.relative_to(ROOT)),'handler_sha256':sha(report_path),
                'parent_mode':parent['mode'],'input_state':old,'pointer_offset_from_S':saved,
                'pointer_value':deepcopy(pointer),'preferred_pointer_hex':hex(preferred),
                'relocation':{'field_rva':hex(field),'type':10,'raw_hex':'00'*8,'file_offset':hex(mapping['file_offset'])},
                'source_read':{'rva':hex(source_rva),'file_offset':hex(at),'bytes':4,'raw_hex':encoded.hex()},'result':result,
                'native_residual':{'offset_from_S':F-8,'bytes':8,'value':tail,'overwritten':before,
                    'purpose':'native_dispatch_residual' if ret else 'native_key_residual'},'output_state':deepcopy(state),
                'next_contract':{k:proof[k] for k in ('mode','source_register','saved_cursor_register','key_register','target_register','dispatch_form')},
                'limits':'Reuse one frozen complete profile with this parent state. Equal entry RVA is not equal full state or an observed loop.'}
        seed={'id':parent['id'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],
            'mode':mode,'state':state,'memory':memory.dump(),'symbol_definitions':deepcopy(parent['symbol_definitions']),
            'source_switch':record,'condition':deepcopy(parent['condition']),
            'refinement_audit':{'new_predicate_replacements':0,'loader_bindings_inherited':True,
                'V_read_before_stack_aliases_preserved':True,'V_partition_inherited':True}}
        groups.append({'parent_id':parent['id'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],
            'kind':'reused_fixed_source_prefix' if record else 'unchanged_layout','partitions':[parent['id']]})
        seeds.append(seed)
    count=sum(seed['source_switch'] is not None for seed in seeds)
    if (len(seeds),len(boundaries),len(carried),len(native),count,len(profiles))!=(3,2,2,3,1,1):
        raise ValueError('Lost preserved loader domains')
    boundary_path=out/'callback-boundaries.json'
    save(boundary_path,{'stage':'phase37','source':prior['source'],'reports':boundaries,
        'limits':'Two nonzero-U callback contexts audited separately; no concrete EAX or caller target, no native execution, no added named steps.'})
    save(out/'partition.json',{'stage':'phase37','parent_active_cases':len(groups),'active_partitions':len(seeds),
        'new_callback_return_boundaries':len(boundaries),'carried_return_partitions':len(carried),
        'carried_native_handoff_boundaries':len(native),'source_switch_instances':count,'source_switch_profiles':len(profiles),
        'prior_partition_file':str(prior_partition_path.relative_to(ROOT)),'prior_partition_sha256':sha(prior_partition_path),
        'prior_native_boundary_report_file':str(native_path.relative_to(ROOT)),'prior_native_boundary_report_sha256':sha(native_path),
        'groups':groups,'carried_returns':carried,'carried_native_boundaries':native,
        'callback_boundary_report_file':str(boundary_path.relative_to(ROOT)),'callback_boundary_report_sha256':sha(boundary_path),
        'limits':'Five parents become three continuations and two new callback audits; three image handoffs and two earlier returns remain separately preserved. No predicate refinement or new V split.'})
    return seeds


def prepare_synthetic_cases(prior,raw,pe,out):
    """Two explicit mathematical geometries; never count them as natural paths."""
    meta=next(m for m in prior['cases'] if m['id']=='dll-1');parent=read(ROOT/meta['path'])
    if sha(ROOT/meta['path'])!=meta['sha256']:raise ValueError('Changed synthetic parent')
    old=parent['frontier']['state']
    if old['handler_rva']!='0x198aec5e' or old['frame_offset_from_S']!=-2112:
        raise ValueError('Wrong synthetic DWORD-frame profile')
    seeds=[]
    for tag,saved in (('synthetic-dword-frame-fourbyte-JA',-1786),('synthetic-dword-frame-equal-false',-1788)):
        state=deepcopy(old);state['saved_cursor_offset_from_S']=saved
        seeds.append({'id':tag,'parent_file':meta['path'],'parent_sha256':meta['sha256'],
            'mode':parent['mode'],'state':state,'memory':deepcopy(parent['final_memory']),
            'symbol_definitions':deepcopy(parent['symbol_definitions']),'source_switch':None,
            'condition':deepcopy(parent['condition']),
            'refinement_audit':{'new_predicate_replacements':0,'loader_bindings_inherited':True,
                'V_read_before_stack_aliases_preserved':True,'synthetic_only':True,
                'geometry_fixture':{'changed_field':'saved_cursor_offset_from_S','new_value':saved,
                    'limit_offset_from_S':-1792,'correct_reserved_bytes':4,
                    'limits':'Artificial boundary geometry only. No natural ancestry or actual stack address is claimed.'}}})
    return seeds


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--max-steps',type=int,default=256);args=parser.parse_args()
    run_stage('phase37','core-loader-exit','core-loader-callbacks',recognize_following,recipe_specs(),HELPERS,args.max_steps,prepare_cases)
    run_stage('phase37_synthetic_geometry','core-loader-exit','core-loader-callbacks-fixtures',recognize_following,recipe_specs(),HELPERS,1,prepare_synthetic_cases)


if __name__=='__main__':main()
