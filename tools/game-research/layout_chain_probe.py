"""Continue48 frozen Phase25 cases through R10 frames and reverse layouts."""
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
from layout_chain_engine import run_stage
from layout_chain_model import recognize_switch,switch_dispatch,recognize_following,recipe_specs,r10_frame_dispatch


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def parent_definitions(parent):
    result=inherited_definitions(parent)
    for row in parent['steps']:
        if row['named_operation']=='add':
            record=row['effects'][1]['value']
            if record['source']!='pushfq_after_add64' or len(row['value_reads'])!=2:raise ValueError('Different parent ADD shape')
            definition={'kind':'addition_flags','record':deepcopy(record),'operand_terms':[deepcopy(term(x['value'])) for x in row['value_reads']],'bits':64}
            if record['symbol'] in result and result[record['symbol']]!=definition:raise ValueError('Conflicting ADD definition')
            result[record['symbol']]=definition
    return result


def prepare_cases(prior,raw,pe,out):
    (out/'switches').mkdir(exist_ok=True)
    image=pefile.PE(data=raw,fast_load=True);image.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_BASERELOC']])
    relocations={e.rva:e.type for b in image.DIRECTORY_ENTRY_BASERELOC for e in b.entries}
    reports={};seeds=[]
    for meta in prior['cases']:
        parent=read(ROOT/meta['path']);bv=parent['boolean_value'];old=deepcopy(parent['frontier']['state'])
        memory=WordTraceMemory.from_dump('saved_stack_base',parent['final_memory']);definitions=parent_definitions(parent)
        record=None;mode=parent['mode'];state=deepcopy(old)
        if bv==1:
            root=int(old['handler_rva'],16)
            if root not in reports:
                graph=candidate_graph(raw,pe,[root],{},48,3072);proof=recognize_switch(graph)
                if not proof['supported']:raise ValueError('Unreviewed new reverse switch: '+proof['reason'])
                path=out/'switches'/f'rva-{root:x}.json';save(path,{'source':prior['source'],'root_rva':hex(root),'graph':graph,'recognition':proof});reports[root]=path,proof
            path,proof=reports[root];saved,F=old['saved_cursor_offset_from_S'],old['frame_offset_from_S']
            pointer=memory.get(saved);preferred=preferred_from_loaded(pointer)
            field=int(proof['delta_field_rva'],16);mapping=map_rva(pe,field,8)
            if relocations.get(field)!=10 or not mapping['file_backed'] or raw[mapping['file_offset']:mapping['file_offset']+8]!=bytes(8):raise ValueError('Not raw-zero DIR64')
            read_rva=preferred-int(pe['image_base'],16)-4;source_map=map_rva(pe,read_rva,4)
            if not source_map['file_backed']:raise ValueError('New source lacks original DWORD')
            at=source_map['file_offset'];encoded=raw[at:at+4];result=switch_dispatch(proof['recipe'],preferred,int.from_bytes(encoded,'little'))
            tail=narrow_value(runtime_target(int(result['next_target_rva'],16)),bv) if proof['dispatch_form'].endswith('_ret') else {'symbol':result['rolling_key_hex'],'value_u64_hex':result['rolling_key_hex'],'source':'key_save_residual'}
            before=memory.get(F-8);memory.store(F-8,8,tail)
            state={'handler_rva':result['next_target_rva'],'source_cursor_rva':hex(read_rva),'rolling_key_hex':result['rolling_key_hex'],
                'saved_cursor_offset_from_S':saved+8,'frame_offset_from_S':F};mode=proof['mode']
            record={'handler_file':str(path.relative_to(ROOT)),'handler_sha256':sha(path),'input_state':old,'pointer_offset_from_S':saved,'pointer_value':pointer,
                'relocation':{'field_rva':hex(field),'type':10,'raw_hex':'00'*8,'file_offset':hex(mapping['file_offset'])},
                'source_read':{'rva':hex(read_rva),'bytes':4,'file_offset':hex(at),'raw_hex':encoded.hex()},'result':result,
                'native_residual':{'offset_from_S':F-8,'bytes':8,'value':tail,'overwritten':before},'output_state':state,
                'next_contract':{k:proof[k] for k in ('mode','source_register','saved_cursor_register','key_register','target_register','dispatch_form')},
                'limits':'New whole-profile prefix and reverse source bias separately reviewed; scratch/whole flags are not reconstructed.'}
        seeds.append({'id':parent['id'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],'mode':mode,'state':state,'memory':memory.dump(),
            'symbol_definitions':definitions,'source_switch':record,'condition':deepcopy(parent['condition']),
            'refinement_audit':{'new_predicate_replacements':0,'carried_condition':True,'parent_addition_definitions_retained':sum(d['kind']=='addition_flags' for d in definitions.values())}})
    if len(seeds)!=48 or len({s['id'] for s in seeds})!=48:raise ValueError('Lost a source condition')
    return seeds


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--max-steps',type=int,default=256);args=ap.parse_args()
    run_stage('phase26','core-source-forks','core-layout-chain',recognize_following,recipe_specs(),
        ['layout_chain_model.py','layout_chain_engine.py','layout_chain_probe.py'],args.max_steps,prepare_cases)
    path=ROOT/'artifacts/game-research/core-layout-chain/summary.json';s=read(path)
    s.update(source_switch_instances=32,source_switch_profiles=2,carried_without_switch=16)
    s['limits'].append('Inherited U conditions persist without fresh predicate replacement; R10 repair saves the target and records post-copy RET separately.')
    save(path,s)
    # Separate synthetic geometry fixtures exercise an otherwise unvisited
    # repair branch. They are never merged into the48 natural continuations.
    run_stage('phase26_repair_fixture','core-source-forks','core-layout-chain-fixtures',recognize_following,recipe_specs(),
        ['layout_chain_model.py','layout_chain_engine.py','layout_chain_probe.py'],1,prepare_repair_fixtures)
    print(json.dumps({'cases':len(s['cases']),'step_counts':dict(Counter(c['mode']+':'+str(c['projected_steps']) for c in s['cases'])),
        'frontiers':dict(Counter(c['frontier']['reason'] for c in s['cases'])),'roots':s['different_reached_layout_roots'],'new_external_instances':s['conditional_external_read_instances']},ensure_ascii=False))


def prepare_repair_fixtures(prior,raw,pe,out):
    seeds=[]
    for meta in prior['cases']:
        parent=read(ROOT/meta['path'])
        if parent['boolean_value']!=0:continue
        residue=parent['S_mod16'];state=deepcopy(parent['frontier']['state']);original_F=state['frame_offset_from_S']
        state['frame_offset_from_S']=-1920-residue
        cursor=int(state['source_cursor_rva'],16);key=int(state['rolling_key_hex'],16)
        at=map_rva(pe,cursor,1)['file_offset'];operand=raw[at]
        at=map_rva(pe,cursor+1,4)['file_offset'];word=int.from_bytes(raw[at:at+4],'little')
        slot=r10_frame_dispatch(key,operand,word,int(state['handler_rva'],16))['frame_offset_bytes'];F=state['frame_offset_from_S']
        newF=((residue+state['saved_cursor_offset_from_S']-8-128)//16)*16-residue-256
        memory=WordTraceMemory('saved_stack_base')
        for offset,value in ((F,0x13579bdf),(F+64,0x2468ace0),(F+128,0x12345678),(newF+24,0xdeadbeef)):
            memory.store(offset,8,{'symbol':hex(value),'value_u64_hex':hex(value),'source':'synthetic_repair_fixture_literal'})
        memory.store(F+slot,8,{'symbol':'0x1122334455667788','value_u64_hex':'0x1122334455667788','source':'synthetic_repair_fixture_frame_value'})
        seeds.append({'id':f'repair-fixture-a{residue:02d}','parent_file':meta['path'],'parent_sha256':meta['sha256'],'mode':'r10_forward','state':state,
            'memory':memory.dump(),'symbol_definitions':{},'source_switch':None,'condition':deepcopy(parent['condition']),
            'refinement_audit':{'synthetic_only':True,'original_parent_F':original_F,'synthetic_F':F,'synthetic_frame_slot':slot,
                'limits':'One fixed-rule boundary fixture with invented dictionary bytes and frame geometry; not an observed or natural game path.'}})
    return seeds


if __name__=='__main__':main()
