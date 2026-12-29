"""Continue48 Phase27 states with retained alias definitions and ADD32."""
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
from branch_constraints import preferred_from_loaded,narrow_value
from geometry_probe import runtime_target
from add32_engine import run_stage
from add32_model import recognize_switch,switch_dispatch,recognize_following,recipe_specs


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def prepare_cases(prior,raw,pe,out):
    (out/'switches').mkdir(exist_ok=True)
    image=pefile.PE(data=raw,fast_load=True);image.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_BASERELOC']])
    relocations={e.rva:e.type for b in image.DIRECTORY_ENTRY_BASERELOC for e in b.entries};reports={};seeds=[]
    for meta in prior['cases']:
        parent=read(ROOT/meta['path']);bv=parent['boolean_value'];old=deepcopy(parent['frontier']['state']);state=deepcopy(old)
        memory=WordTraceMemory.from_dump('saved_stack_base',parent['final_memory']);record=None
        if bv==0:
            root=int(old['handler_rva'],16)
            if root not in reports:
                g=candidate_graph(raw,pe,[root],{},48,3072);p=recognize_switch(g)
                if not p['supported']:raise ValueError('Unreviewed source reset: '+p['reason'])
                path=out/'switches'/f'rva-{root:x}.json';save(path,{'source':prior['source'],'root_rva':hex(root),'graph':g,'recognition':p});reports[root]=path,p
            path,p=reports[root];saved,F=old['saved_cursor_offset_from_S'],old['frame_offset_from_S'];pointer=memory.get(saved);preferred=preferred_from_loaded(pointer)
            field=int(p['delta_field_rva'],16);mapped=map_rva(pe,field,8)
            if relocations.get(field)!=10 or not mapped['file_backed'] or raw[mapped['file_offset']:mapped['file_offset']+8]!=bytes(8):raise ValueError('Not raw-zero DIR64')
            rva=preferred-int(pe['image_base'],16);source_map=map_rva(pe,rva,4)
            if not source_map['file_backed']:raise ValueError('No original source DWORD')
            at=source_map['file_offset'];encoded=raw[at:at+4];result=switch_dispatch(preferred,int.from_bytes(encoded,'little'))
            tail=narrow_value(runtime_target(int(result['next_target_rva'],16)),bv);before=memory.get(F-8);memory.store(F-8,8,tail)
            state={'handler_rva':result['next_target_rva'],'source_cursor_rva':hex(rva+4),'rolling_key_hex':result['rolling_key_hex'],'saved_cursor_offset_from_S':saved+8,'frame_offset_from_S':F}
            record={'handler_file':str(path.relative_to(ROOT)),'handler_sha256':sha(path),'input_state':old,'pointer_offset_from_S':saved,'pointer_value':pointer,
                'relocation':{'field_rva':hex(field),'type':10,'raw_hex':'00'*8,'file_offset':hex(mapped['file_offset'])},
                'source_read':{'rva':hex(rva),'bytes':4,'file_offset':hex(at),'raw_hex':encoded.hex()},'result':result,
                'native_residual':{'offset_from_S':F-8,'bytes':8,'value':tail,'overwritten':before},'output_state':state,
                'next_contract':{k:p[k] for k in ('mode','source_register','saved_cursor_register','key_register','target_register','dispatch_form')},
                'limits':'Source reset kills temporary low-byte source writes before dereference; new full prefix and DIR64 validated separately.'}
        seeds.append({'id':parent['id'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],'mode':parent['mode'],'state':state,'memory':memory.dump(),
            'symbol_definitions':deepcopy(parent['symbol_definitions']),'source_switch':record,'condition':deepcopy(parent['condition']),
            'refinement_audit':{'new_predicate_replacements':0,'inherited_alias_and_width_definitions_preserved':True}})
    if len(seeds)!=48 or len({s['id'] for s in seeds})!=48:raise ValueError('Lost a condition')
    return seeds


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--max-steps',type=int,default=256);args=ap.parse_args()
    run_stage('phase28','core-dword-read','core-add32',recognize_following,recipe_specs(),['add32_model.py','add32_engine.py','add32_probe.py'],args.max_steps,prepare_cases)
    p=ROOT/'artifacts/game-research/core-add32/summary.json';s=read(p);s.update(source_switch_instances=16,source_switch_profiles=1);save(p,s)


if __name__=='__main__':main()
