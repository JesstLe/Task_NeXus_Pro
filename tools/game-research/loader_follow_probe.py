"""Continue the seven prepared conditional DLL-loader states, read-only."""
from copy import deepcopy
from pathlib import Path
import argparse
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).parent))
from loader_follow_engine import run_stage,read,sha
from loader_follow_model import recognize_following,recipe_specs


def prepare_cases(prior,raw,pe,out):
    result=[]
    for meta in prior['contexts']:
        parent=read(ROOT/meta['path'])
        if sha(ROOT/meta['path'])!=meta['sha256']:raise ValueError('Changed prepared context')
        if parent['continuation_projected'] or parent['S_mod16']!=0:raise ValueError('Not reviewed prepared state')
        result.append({'id':parent['id'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],
          'mode':parent['mode'],'state':deepcopy(parent['state']),'memory':deepcopy(parent['memory']),
          'symbol_definitions':deepcopy(parent['symbol_definitions']),'source_switch':None,'condition':deepcopy(parent['condition']),
          'refinement_audit':{'loader_bindings_inherited':True,'reason':parent['reason'],'new_predicate_replacements':0,'V_read_before_stack_aliases_preserved':True}})
    if len(result)!=7:raise ValueError('Lost conditional loader coverage')
    return result


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--max-steps',type=int,default=256);args=ap.parse_args()
    run_stage('phase30','core-entry-role','core-loader-follow',recognize_following,recipe_specs(),
              ['loader_follow_model.py','loader_follow_engine.py','loader_follow_probe.py'],args.max_steps,prepare_cases)


if __name__=='__main__':main()
