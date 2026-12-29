"""Continue eight frozen conditional states through fixed layout handoffs."""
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
from loader_resume_engine import run_stage,read,sha,save
from loader_handoff_model import recognize_following,recipe_specs
from loader_handoff_switch_model import recognize_switch,switch_dispatch,ORIGINAL_SHA256

HELPERS=['loader_handoff_model.py','loader_handoff_classic_model.py',
    'loader_handoff_access_model.py','loader_handoff_switch_model.py','loader_handoff_probe.py']


def prepare_cases(prior,raw,pe,out):
    if prior['source']['sha256']!=ORIGINAL_SHA256:raise ValueError('Wrong fixed source version')
    (out/'switches').mkdir(exist_ok=True)
    image=pefile.PE(data=raw,fast_load=True)
    image.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_BASERELOC']])
    relocations={e.rva:e.type for b in image.DIRECTORY_ENTRY_BASERELOC for e in b.entries}
    prior_partition_path=ROOT/'artifacts/game-research/core-loader-resume/partition.json'
    previous_partition=read(prior_partition_path)
    carried=deepcopy(previous_partition['carried_returns'])
    for item in carried:
        for file_key,hash_key in (('parent_file','parent_sha256'),('return_report_file','return_report_sha256')):
            if sha(ROOT/item[file_key])!=item[hash_key]:raise ValueError('Carried return changed')
    profiles={};seeds=[];groups=[]
    for meta in prior['cases']:
        path=ROOT/meta['path'];parent=read(path)
        if sha(path)!=meta['sha256']:raise ValueError('Changed parent case')
        state=deepcopy(parent['frontier']['state']);old=deepcopy(state)
        memory=WordTraceMemory.from_dump('saved_stack_base',parent['final_memory'])
        mode=parent['mode'];record=None
        if mode=='reverse':
            root=int(old['handler_rva'],16)
            if root not in profiles:
                graph=candidate_graph(raw,pe,[root],{},48,3072);proof=recognize_switch(graph,mode)
                if not proof['supported']:raise ValueError('Unreviewed handoff: '+proof['reason'])
                report_path=out/'switches'/f'rva-{root:x}.json'
                save(report_path,{'source':prior['source'],'root_rva':hex(root),'graph':graph,'recognition':proof})
                profiles[root]=report_path,proof
            report_path,proof=profiles[root]
            if proof['input_mode']!=mode:raise ValueError('Wrong input register contract')
            saved,F=old['saved_cursor_offset_from_S'],old['frame_offset_from_S']
            pointer=memory.get(saved,8);preferred=preferred_from_loaded(pointer)
            field=int(proof['delta_field_rva'],16);mapping=map_rva(pe,field,8)
            if not mapping['file_backed'] or relocations.get(field)!=10 or raw[mapping['file_offset']:mapping['file_offset']+8]!=bytes(8):
                raise ValueError('Handoff field is not raw-zero DIR64')
            source_rva=preferred-int(pe['image_base'],16)+proof['source_read_bias']
            source_map=map_rva(pe,source_rva,4)
            if not source_map['file_backed']:raise ValueError('Handoff source DWORD unavailable')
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
                'limits':'One fixed source/layout prefix. V partitions and all read-before aliases are inherited without new refinements.'}
        groups.append({'parent_id':parent['id'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],
            'kind':'fixed_layout_handoff' if record else 'unchanged_layout','partitions':[parent['id']]})
        seeds.append({'id':parent['id'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],
            'mode':mode,'state':state,'memory':memory.dump(),'symbol_definitions':deepcopy(parent['symbol_definitions']),
            'source_switch':record,'condition':deepcopy(parent['condition']),
            'refinement_audit':{'new_predicate_replacements':0,'loader_bindings_inherited':True,
                'V_read_before_stack_aliases_preserved':True,'V_partition_inherited':True}})
    switch_count=sum(seed['source_switch'] is not None for seed in seeds)
    if len(seeds)!=8 or len(carried)!=2 or switch_count!=6 or len(profiles)!=2:raise ValueError('Lost frozen conditional coverage')
    save(out/'partition.json',{'stage':'phase35','parent_active_cases':len(groups),'active_partitions':len(seeds),
        'carried_return_partitions':len(carried),'source_switch_instances':switch_count,'source_switch_profiles':len(profiles),
        'prior_partition_file':str(prior_partition_path.relative_to(ROOT)),'prior_partition_sha256':sha(prior_partition_path),
        'groups':groups,'carried_returns':carried,
        'limits':'No new predicate refinement. Frozen V==1/V!=1 conditions, U/V definitions and known read-before byte aliases remain. Two return reports are carried without new RET projections.'})
    return seeds


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--max-steps',type=int,default=256);args=parser.parse_args()
    run_stage('phase35','core-loader-resume','core-loader-handoff',recognize_following,recipe_specs(),HELPERS,args.max_steps,prepare_cases)


if __name__=='__main__':main()
