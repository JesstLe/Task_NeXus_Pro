"""Continue the frozen seven loader states using fixed reviewed effects."""
from pathlib import Path
from copy import deepcopy
import argparse
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).parent))
from loader_masks_engine import run_stage,read,sha
from loader_consumers_probe import prepare_cases as previous_prepare
from loader_masks_model import recognize_following,recipe_specs
from loader_masks_refinement import refine_seed
from loader_masks_return_model import review_return
from word_trace_memory import WordTraceMemory


HELPERS=['loader_masks_model.py','loader_mask_boundary_model.py','loader_mask_word_model.py','loader_masks_source_model.py','loader_masks_refinement.py','loader_masks_return_model.py','loader_masks_engine.py','loader_masks_probe.py']


def prepare_cases(prior,raw,pe,out):
    return [refine_seed(seed,read(ROOT/seed['parent_file'])) for seed in previous_prepare(prior,raw,pe,out)]


def prepare_repair_fixtures(prior,raw,pe,out):
    """Three invented frame positions, separate from natural loader states."""
    meta=next(c for c in prior['cases'] if c['id']=='dll-0-unonzero')
    parent=read(ROOT/meta['path']);seeds=[]
    if sha(ROOT/meta['path'])!=meta['sha256']:raise ValueError('Changed fixture parent')
    for F in (-240,-224,-208):
        state=deepcopy(parent['frontier']['state']);state['frame_offset_from_S']=F
        assert state['saved_cursor_offset_from_S']==80 and parent['S_mod16']==0
        newF=((78-128)//16)*16-256
        memory=WordTraceMemory('saved_stack_base')
        for at,n,value in ((F,8,0x123456789abcdef0),(F+64,4,0x13572468),(F+120,2,0xa55a),(F+248,8,0xfedcba9876543210),(newF+24,8,0xdeadbeef)):
            memory.store(at,n,{'symbol':hex(value),'value_u64_hex':hex(value),'source':'synthetic_reverse_key_repair_literal'})
        seeds.append({'id':f'synthetic-key-repair-F{F}','parent_file':meta['path'],'parent_sha256':meta['sha256'],
            'mode':'reverse','state':state,'memory':memory.dump(),'symbol_definitions':deepcopy(parent['symbol_definitions']),
            'source_switch':None,'condition':deepcopy(parent['condition']),
            'refinement_audit':{'synthetic_only':True,'original_parent_F':parent['frontier']['state']['frame_offset_from_S'],
                'synthetic_F':F,'expected_new_F':newF,
                'limits':'Invented frame and sparse dictionary bytes; one-step repair boundary only, not a natural or observed game path.'}})
    return seeds


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--max-steps',type=int,default=256);args=ap.parse_args()
    run_stage('phase33','core-loader-bits','core-loader-masks',recognize_following,recipe_specs(),
              HELPERS,args.max_steps,prepare_cases)
    run_stage('phase33_repair_fixture','core-loader-bits','core-loader-masks-fixtures',recognize_following,recipe_specs(),
              HELPERS,1,prepare_repair_fixtures)
    out=ROOT/'artifacts/game-research/core-loader-masks';summary=read(out/'summary.json');reports=[]
    for meta in summary['cases']:
        case=read(ROOT/meta['path'])
        if case['frontier']['state']['handler_rva']!='0x198be7f7':continue
        graph=read(ROOT/case['frontier']['handler_file'])['graph'];proof=review_return(graph,case)
        if not proof['supported']:raise ValueError('Unreviewed native return: '+proof['reason'])
        reports.append({'id':case['id'],'case_file':meta['path'],'case_sha256':meta['sha256'],
            'handler_file':case['frontier']['handler_file'],'handler_sha256':sha(ROOT/case['frontier']['handler_file']),'proof':proof})
    from loader_masks_engine import save
    save(out/'return-boundaries.json',{'stage':'phase33','named_step_count_unchanged':True,'reports':reports,
        'limits':'Additional fixed native return-boundary proof; separate from the560 named-effect steps and from actual game execution.'})


if __name__=='__main__':main()
