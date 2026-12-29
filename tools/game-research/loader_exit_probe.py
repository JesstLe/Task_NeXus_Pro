"""Audit three fixed native handoffs and continue the five remaining states."""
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
from loader_exit_engine import run_stage,read,sha,save
from loader_exit_model import recognize_following,recipe_specs
from loader_exit_switch_model import recognize_switch,switch_dispatch,ORIGINAL_SHA256
from loader_exit_refinement import refine_seed
from loader_exit_return_model import review_return

HELPERS=['loader_exit_model.py','loader_exit_bitlogic_model.py','loader_exit_rsi_model.py',
    'loader_exit_switch_model.py','loader_exit_refinement.py','loader_exit_return_model.py',
    'loader_exit_engine.py','loader_exit_probe.py']


def prepare_cases(prior,raw,pe,out):
    if prior['source']['sha256']!=ORIGINAL_SHA256:raise ValueError('Wrong fixed source version')
    (out/'switches').mkdir(exist_ok=True);(out/'boundaries').mkdir(exist_ok=True)
    image=pefile.PE(data=raw,fast_load=True)
    image.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_BASERELOC']])
    relocations={e.rva:e.type for b in image.DIRECTORY_ENTRY_BASERELOC for e in b.entries}
    prior_partition_path=ROOT/'artifacts/game-research/core-loader-handoff/partition.json'
    previous_partition=read(prior_partition_path);carried=deepcopy(previous_partition['carried_returns'])
    for item in carried:
        for file_key,hash_key in (('parent_file','parent_sha256'),('return_report_file','return_report_sha256')):
            if sha(ROOT/item[file_key])!=item[hash_key]:raise ValueError('Carried return changed')
    profiles={};seeds=[];groups=[];boundaries=[]
    for meta in prior['cases']:
        path=ROOT/meta['path'];parent=read(path)
        if sha(path)!=meta['sha256']:raise ValueError('Changed parent case')
        state=deepcopy(parent['frontier']['state']);old=deepcopy(state)
        if state['handler_rva']=='0x197c679a':
            prior_handler=ROOT/parent['frontier']['handler_file'];graph=read(prior_handler)['graph']
            proof=review_return(graph,parent)
            if not proof['supported']:raise ValueError('Unreviewed native boundary: '+proof['reason'])
            target=map_rva(pe,0x96a854,16)
            if target['file_backed'] or target['reason']!='virtual_only_no_raw_bytes':
                raise ValueError('Native boundary target mapping changed')
            report_path=out/'boundaries'/f'{parent["id"]}.json'
            save(report_path,{'source':prior['source'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],
                'prior_handler_file':str(prior_handler.relative_to(ROOT)),'prior_handler_sha256':sha(prior_handler),
                'graph':graph,'proof':proof,'target_mapping':target})
            boundaries.append({'id':parent['id'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],
                'handler_file':str(report_path.relative_to(ROOT)),'handler_sha256':sha(report_path),
                'proof':proof,'target_mapping':target,'additional_named_steps':0,'target_execution_observed':False})
            groups.append({'parent_id':parent['id'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],
                'kind':'new_native_handoff_boundary','partitions':[parent['id']]})
            continue
        seed={'id':parent['id'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],
            'mode':parent['mode'],'state':old,'memory':deepcopy(parent['final_memory']),
            'symbol_definitions':deepcopy(parent['symbol_definitions']),'source_switch':None,
            'condition':deepcopy(parent['condition']),
            'refinement_audit':{'new_predicate_replacements':0,'loader_bindings_inherited':True,
                'V_read_before_stack_aliases_preserved':True,'V_partition_inherited':True}}
        seed=refine_seed(seed,parent)
        memory=WordTraceMemory.from_dump('saved_stack_base',seed['memory']);mode=seed['mode'];record=None
        if mode=='r10_reverse':
            root=int(old['handler_rva'],16)
            if root not in profiles:
                graph=candidate_graph(raw,pe,[root],{},48,3072);proof=recognize_switch(graph,mode)
                if not proof['supported']:raise ValueError('Unreviewed RSI handoff: '+proof['reason'])
                report_path=out/'switches'/f'rva-{root:x}.json'
                save(report_path,{'source':prior['source'],'root_rva':hex(root),'graph':graph,'recognition':proof})
                profiles[root]=report_path,proof
            report_path,proof=profiles[root]
            if proof['input_mode']!=mode:raise ValueError('Wrong input register contract')
            saved,F=old['saved_cursor_offset_from_S'],old['frame_offset_from_S']
            pointer=memory.get(saved,8);preferred=preferred_from_loaded(pointer)
            field=int(proof['delta_field_rva'],16);mapping=map_rva(pe,field,8)
            if not mapping['file_backed'] or relocations.get(field)!=10 or raw[mapping['file_offset']:mapping['file_offset']+8]!=bytes(8):
                raise ValueError('RSI handoff field is not raw-zero DIR64')
            source_rva=preferred-int(pe['image_base'],16)+proof['source_read_bias'];source_map=map_rva(pe,source_rva,4)
            if not source_map['file_backed']:raise ValueError('RSI source DWORD unavailable')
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
                'limits':'One fixed R10-reverse to RSI-reverse source/layout prefix. No host or game memory access.'}
        seed.update(mode=mode,state=state,memory=memory.dump(),source_switch=record)
        groups.append({'parent_id':parent['id'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],
            'kind':'fixed_RSI_handoff' if record else 'notification_bit_refinement' if seed['refinement_audit']['new_predicate_replacements'] else 'unchanged_layout',
            'partitions':[parent['id']]})
        seeds.append(seed)
    switch_count=sum(seed['source_switch'] is not None for seed in seeds)
    if len(seeds)!=5 or len(carried)!=2 or len(boundaries)!=3 or switch_count!=1 or len(profiles)!=1:
        raise ValueError('Lost frozen conditional coverage')
    save(out/'native-boundaries.json',{'stage':'phase36','source':prior['source'],'reports':boundaries,
        'limits':'Three fixed native handoff boundaries, not new named-effect steps or observed RETs. Their target is proved symbolically but has no original file bytes.'})
    save(out/'partition.json',{'stage':'phase36','parent_active_cases':len(groups),'active_partitions':len(seeds),
        'carried_return_partitions':len(carried),'new_native_handoff_boundaries':len(boundaries),
        'source_switch_instances':switch_count,'source_switch_profiles':len(profiles),
        'prior_partition_file':str(prior_partition_path.relative_to(ROOT)),'prior_partition_sha256':sha(prior_partition_path),
        'groups':groups,'carried_returns':carried,'native_boundary_report_file':str((out/'native-boundaries.json').relative_to(ROOT)),
        'native_boundary_report_sha256':sha(out/'native-boundaries.json'),
        'limits':'Eight parent active states become five continuations and three separate native boundaries; two earlier returns are carried. No V repartition; only case-specific proved inverse-ZF nodes are narrowed.'})
    return seeds


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--max-steps',type=int,default=256);args=parser.parse_args()
    run_stage('phase36','core-loader-handoff','core-loader-exit',recognize_following,recipe_specs(),HELPERS,args.max_steps,prepare_cases)


if __name__=='__main__':main()
