"""Continue48 frozen Phase26 states with DWORD and alias-aware read rules."""
from copy import deepcopy
from pathlib import Path
import argparse
import sys

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
sys.path[:0]=[str(TOOLS),str(TOOLS/'python')]
from dword_read_engine import run_stage
from dword_read_model import recognize_following,recipe_specs
from layout_chain_probe import read


def prepare_cases(prior,raw,pe,out):
    seeds=[]
    for meta in prior['cases']:
        parent=read(ROOT/meta['path'])
        seeds.append({'id':parent['id'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],'mode':parent['mode'],
            'state':deepcopy(parent['frontier']['state']),'memory':deepcopy(parent['final_memory']),'symbol_definitions':deepcopy(parent['symbol_definitions']),
            'source_switch':None,'condition':deepcopy(parent['condition']),
            'refinement_audit':{'unchanged_parent_state_and_memory':True,'new_predicate_replacements':0,'conditional_reads_are_not_acquired_data':True}})
    if len(seeds)!=48 or len({s['id'] for s in seeds})!=48:raise ValueError('Lost a condition')
    return seeds


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--max-steps',type=int,default=256);args=ap.parse_args()
    run_stage('phase27','core-layout-chain','core-dword-read',recognize_following,recipe_specs(),
        ['dword_read_model.py','dword_read_engine.py','dword_read_probe.py'],args.max_steps,prepare_cases)


if __name__=='__main__':main()
