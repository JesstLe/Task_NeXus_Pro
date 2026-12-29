"""Continue all48 source alternatives from frozen Phase24 evidence."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import argparse
import hashlib
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
sys.path[:0]=[str(TOOLS),str(TOOLS/'python')]
import pefile
from core_static_probe import candidate_graph
from pe_byte_map import map_rva
from word_trace_memory import WordTraceMemory
from stack_logic_model import term
from branch_constraints import preferred_from_loaded,narrow_value
from geometry_probe import runtime_target
from named_recipe_engine import inherited_definitions
from fork_recipe_engine import run_stage
from source_fork_model import recognize_switch,switch_dispatch,refine_memory,recognize_following,recipe_specs


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def prepare_cases(prior,raw,pe,out):
    (out/'switches').mkdir(exist_ok=True)
    image=pefile.PE(data=raw,fast_load=True)
    image.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_BASERELOC']])
    relocations={e.rva:e.type for b in image.DIRECTORY_ENTRY_BASERELOC for e in b.entries}
    seeds=[];reports={}
    for meta in prior['cases']:
        parent=read(ROOT/meta['path']);bv,residue=parent['boolean_value'],parent['S_mod16'];old=parent['frontier']['state']
        root=int(old['handler_rva'],16)
        if root not in reports:
            g=candidate_graph(raw,pe,[root],{},48,3072);p=recognize_switch(g)
            if not p['supported']:raise ValueError('Unreviewed source switch: '+p['reason'])
            path=out/'switches'/f'rva-{root:x}.json';save(path,{'source':prior['source'],'root_rva':hex(root),'graph':g,'recognition':p})
            reports[root]=(path,p)
        path,p=reports[root]
        original=WordTraceMemory.from_dump('saved_stack_base',parent['final_memory'])
        definitions=inherited_definitions(parent)
        predicate=parent['steps'][8]['derived_predicate'] if bv else None
        if bv and (not predicate or predicate['kind']!='zero_test_u64'):raise ValueError('Missing proved U predicate')
        for bit in ([None] if bv==0 else [0,1]):
            tag=f'b{bv}-a{residue:02d}'+('' if bit is None else f'-uz{bit}')
            condition={'parent_X_condition':parent['constraints']['X_condition'],'U_condition':None if bit is None else 'U==0' if bit else 'U!=0',
                'predicate_bit':bit,'predicate':deepcopy(predicate),'limits':'Conditional split only. U is not read or assigned an arbitrary representative; all other flags bits remain unknown.'}
            memory=deepcopy(original) if bit is None else refine_memory(original,predicate['projection_term'],bit)
            before_switch=memory.dump();saved,F=old['saved_cursor_offset_from_S'],old['frame_offset_from_S']
            pointer=memory.get(saved);preferred=preferred_from_loaded(pointer)
            field=int(p['delta_field_rva'],16);mapping=map_rva(pe,field,8)
            if relocations.get(field)!=10 or not mapping['file_backed'] or raw[mapping['file_offset']:mapping['file_offset']+8]!=bytes(8):
                raise ValueError('Not a proved raw-zero DIR64 field')
            source_rva=preferred-int(pe['image_base'],16);source_map=map_rva(pe,source_rva,4)
            if not source_map['file_backed']:raise ValueError('No original source word for reviewed switch')
            at=source_map['file_offset'];encoded=raw[at:at+4];result=switch_dispatch(p['recipe'],preferred,int.from_bytes(encoded,'little'))
            tail=narrow_value(runtime_target(int(result['next_target_rva'],16)),bv) if p['dispatch_form'].endswith('_ret') else {'symbol':result['rolling_key_hex'],'value_u64_hex':result['rolling_key_hex'],'source':'key_save_residual'}
            overwritten=memory.get(F-8);memory.store(F-8,8,tail)
            next_state={'handler_rva':result['next_target_rva'],'source_cursor_rva':hex(source_rva+4),'rolling_key_hex':result['rolling_key_hex'],
                        'saved_cursor_offset_from_S':saved+8,'frame_offset_from_S':F}
            record={'handler_file':str(path.relative_to(ROOT)),'handler_sha256':sha(path),'input_state':deepcopy(old),
                'pointer_offset_from_S':saved,'pointer_value':pointer,'relocation':{'field_rva':hex(field),'type':10,'raw_hex':'00'*8,'file_offset':hex(mapping['file_offset'])},
                'source_read':{'rva':hex(source_rva),'bytes':4,'file_offset':hex(at),'raw_hex':encoded.hex()},'result':result,
                'native_residual':{'offset_from_S':F-8,'bytes':8,'value':tail,'overwritten':overwritten},'output_state':next_state,
                'next_contract':{k:p[k] for k in ('mode','source_register','saved_cursor_register','key_register','target_register','dispatch_form')},
                'limits':'Only role/source/decoded-target and final saved-slot effects, not complete CPU flags/scratch state.'}
            changed=[k for k in before_switch if before_switch[k]!=parent['final_memory'].get(k)]
            seeds.append({'id':tag,'parent_file':meta['path'],'parent_sha256':meta['sha256'],'mode':p['mode'],'state':next_state,
                'memory':memory.dump(),'symbol_definitions':definitions,'source_switch':record,'condition':condition,
                'refinement_audit':{'changed_cell_offsets':changed,'changed_cells':len(changed),'predicate_only':True}})
    if len(seeds)!=48 or len({x['id'] for x in seeds})!=48:raise ValueError('Lost or duplicate source alternative')
    return seeds


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--max-steps',type=int,default=256);args=ap.parse_args()
    run_stage('phase25','core-mixed','core-source-forks',recognize_following,recipe_specs(),
              ['source_fork_model.py','fork_recipe_engine.py','source_fork_probe.py'],args.max_steps,prepare_cases)
    path=ROOT/'artifacts/game-research/core-source-forks/summary.json';s=read(path)
    s['source_switch_instances']=48;s['source_switch_profiles']=2;s['conditional_source_alternatives']=3
    s['limits'].append('Forward U==0/U!=0 alternatives retain separate identities, normal-completion conditions and full unknown U/flags provenance.')
    save(path,s)
    print(json.dumps({'cases':len(s['cases']),'step_counts':dict(Counter(c['mode']+':'+str(c['projected_steps']) for c in s['cases'])),
        'frontiers':dict(Counter(c['frontier']['reason'] for c in s['cases'])),'roots':s['different_reached_layout_roots'],'new_external_instances':s['conditional_external_read_instances']},ensure_ascii=False))


if __name__=='__main__':main()
