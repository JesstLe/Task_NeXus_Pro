"""Continue conditional source partitions and carry the two audited returns."""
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
from loader_resume_model import recognize_following,recipe_specs
from loader_resume_refinement import fork_v
from loader_resume_switch_model import recognize_switch,switch_dispatch

HELPERS=['loader_resume_model.py','loader_resume_read_model.py','loader_resume_classic_model.py',
    'loader_resume_switch_model.py','loader_resume_refinement.py','loader_resume_engine.py','loader_resume_probe.py']


def prepare_cases(prior,raw,pe,out):
    (out/'switches').mkdir(exist_ok=True)
    image=pefile.PE(data=raw,fast_load=True)
    image.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_BASERELOC']])
    relocations={e.rva:e.type for b in image.DIRECTORY_ENTRY_BASERELOC for e in b.entries}
    old_returns=ROOT/'artifacts/game-research/core-loader-masks/return-boundaries.json'
    returns=read(old_returns);return_by_id={r['id']:r for r in returns['reports']}
    profiles={};seeds=[];carried=[];groups=[]
    for meta in prior['cases']:
        path=ROOT/meta['path'];parent=read(path)
        if sha(path)!=meta['sha256']:raise ValueError('Changed parent case')
        old=deepcopy(parent['frontier']['state'])
        if parent['id'] in return_by_id:
            item=return_by_id[parent['id']]
            if old['handler_rva']!='0x198be7f7' or item['case_sha256']!=meta['sha256'] or not item['proof']['supported']:
                raise ValueError('Changed carried return boundary')
            carried.append({'id':parent['id'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],
                'return_report_file':str(old_returns.relative_to(ROOT)),'return_report_sha256':sha(old_returns),
                'state':old,'condition':deepcopy(parent['condition']),'constraints':deepcopy(parent['constraints']),
                'additional_named_steps':0,'return_target_observed':False})
            groups.append({'parent_id':parent['id'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],'kind':'carried_return','partitions':[parent['id']]})
            continue
        alternatives=fork_v(parent) if parent['mode']=='reverse' else [{
            'id':parent['id'],'condition':deepcopy(parent['condition']),'memory':deepcopy(parent['final_memory']),
            'refinement_audit':{'new_predicate_replacements':0,'loader_bindings_inherited':True,'V_read_before_stack_aliases_preserved':True}}]
        groups.append({'parent_id':parent['id'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],
            'kind':'V_eq1_ne1_partition' if parent['mode']=='reverse' else 'unchanged_condition','partitions':[a['id'] for a in alternatives]})
        for alternative in alternatives:
            memory=WordTraceMemory.from_dump('saved_stack_base',alternative['memory'])
            state=deepcopy(old);mode=parent['mode'];record=None
            if mode in ('reverse','rdi_reverse'):
                root=int(old['handler_rva'],16)
                if root not in profiles:
                    graph=candidate_graph(raw,pe,[root],{},48,3072);proof=recognize_switch(graph)
                    if not proof['supported']:raise ValueError('Unreviewed source prefix: '+proof['reason'])
                    report_path=out/'switches'/f'rva-{root:x}.json'
                    save(report_path,{'source':prior['source'],'root_rva':hex(root),'graph':graph,'recognition':proof})
                    profiles[root]=report_path,proof
                report_path,proof=profiles[root]
                if proof['input_mode']!=parent['mode']:raise ValueError('Source prefix register contract mismatch')
                saved,F=old['saved_cursor_offset_from_S'],old['frame_offset_from_S']
                pointer=memory.get(saved,8);preferred=preferred_from_loaded(pointer)
                field=int(proof['delta_field_rva'],16);mapping=map_rva(pe,field,8)
                if not mapping['file_backed'] or relocations.get(field)!=10 or raw[mapping['file_offset']:mapping['file_offset']+8]!=bytes(8):
                    raise ValueError('Switch field is not raw-zero DIR64')
                source_rva=preferred-int(pe['image_base'],16)+proof['source_read_bias']
                source_map=map_rva(pe,source_rva,4)
                if not source_map['file_backed']:raise ValueError('Switch source DWORD unavailable')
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
                    'parent_mode':parent['mode'],'input_state':deepcopy(old),'pointer_offset_from_S':saved,
                    'pointer_value':deepcopy(pointer),'preferred_pointer_hex':hex(preferred),
                    'relocation':{'field_rva':hex(field),'type':10,'raw_hex':'00'*8,'file_offset':hex(mapping['file_offset'])},
                    'source_read':{'rva':hex(source_rva),'file_offset':hex(at),'bytes':4,'raw_hex':encoded.hex()},'result':result,
                    'native_residual':{'offset_from_S':F-8,'bytes':8,'value':tail,'overwritten':before,
                        'purpose':'native_dispatch_residual' if ret else 'native_key_residual'},'output_state':deepcopy(state),
                    'next_contract':{k:proof[k] for k in ('mode','source_register','saved_cursor_register','key_register','target_register','dispatch_form')},
                    'limits':'One original fixed prefix and source DWORD; no arbitrary native interpretation. V branches retain the exact read-before alias definition.'}
            seeds.append({'id':alternative['id'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],
                'mode':mode,'state':state,'memory':memory.dump(),'symbol_definitions':deepcopy(parent['symbol_definitions']),
                'source_switch':record,'condition':alternative['condition'],'refinement_audit':alternative['refinement_audit']})
    if len(seeds)!=8 or len(carried)!=2 or len(groups)!=7:raise ValueError('Lost loader domain coverage')
    switch_count=sum(seed['source_switch'] is not None for seed in seeds)
    if switch_count!=7:raise ValueError('Lost source prefix coverage')
    save(out/'partition.json',{'stage':'phase34','parent_cases':len(groups),'active_partitions':len(seeds),'carried_return_partitions':len(carried),
        'source_switch_instances':switch_count,'source_switch_profiles':len(profiles),'groups':groups,'carried_returns':carried,
        'limits':'V==1 and V!=1 are disjoint/exhaustive conditional partitions, not observed values. Original alias constraints can exclude individual mathematical sample environments. Two already audited returns are carried without fabricated target addresses.'})
    return seeds


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--max-steps',type=int,default=256);args=parser.parse_args()
    run_stage('phase34','core-loader-masks','core-loader-resume',recognize_following,recipe_specs(),HELPERS,args.max_steps,prepare_cases)


if __name__=='__main__':main()
