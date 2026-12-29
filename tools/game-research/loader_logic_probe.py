"""Continue three validated ordered loader states and retain seven boundaries."""
from pathlib import Path
from copy import deepcopy
import argparse
import sys

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
sys.path[:0]=[str(TOOLS),str(TOOLS/'python')]
from loader_stream_engine import run_stage,read,sha,save
from loader_stream_probe import seed_from
from loader_logic_model import recognize_following,recipe_specs
from loader_stream_switch_model import ORIGINAL_SHA256

HELPERS=['loader_logic_model.py','loader_logic_rsi_model.py','loader_logic_nand_model.py',
    'loader_logic_store_model.py','loader_logic_add32_model.py','loader_logic_probe.py']


def prepare_cases(prior,raw,pe,out):
    if prior['source']['sha256']!=ORIGINAL_SHA256:raise ValueError('Wrong fixed source version')
    partition_path=ROOT/'artifacts/game-research/core-loader-streams/partition.json'
    previous=read(partition_path)
    categories=(('carried_callback_boundaries',2,(('parent_file','parent_sha256'),('handler_file','handler_sha256'))),
        ('carried_native_boundaries',3,(('parent_file','parent_sha256'),('handler_file','handler_sha256'))),
        ('carried_returns',2,(('parent_file','parent_sha256'),('return_report_file','return_report_sha256'))))
    carried={}
    for key,count,pairs in categories:
        rows=deepcopy(previous[key])
        if len(rows)!=count:raise ValueError('Lost carried boundary category')
        for row in rows:
            for name,digest in pairs:
                if sha(ROOT/row[name])!=row[digest]:raise ValueError('Changed carried boundary')
        carried[key]=rows
    seeds=[];groups=[]
    for meta in prior['cases']:
        parent=read(ROOT/meta['path'])
        if sha(ROOT/meta['path'])!=meta['sha256']:raise ValueError('Changed parent case')
        if parent['schema']!=2 or parent['mode']!=parent['frontier']['mode']:
            raise ValueError('Parent final mode not explicit')
        seeds.append(seed_from(meta,parent))
        groups.append({'parent_id':parent['id'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],
            'kind':'unchanged_initial_state','partitions':[parent['id']]})
    if len(seeds)!=3:raise ValueError('Lost active domain')
    save(out/'partition.json',{'stage':'phase39','schema':2,'parent_active_cases':3,'active_partitions':3,
        **carried,'prior_partition_file':str(partition_path.relative_to(ROOT)),
        'prior_partition_sha256':sha(partition_path),'groups':groups,'preparation_prefix_instances':0,
        'limits':'Three continuations and seven older boundaries retained without new predicates, partitions, native audit or source acquisition. Only named effects and already registered source handoffs may commit.'})
    return seeds


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--max-events','--max-steps',dest='max_events',type=int,default=512)
    args=parser.parse_args()
    run_stage('phase39','core-loader-streams','core-loader-logic',recognize_following,recipe_specs(),HELPERS,args.max_events,prepare_cases)


if __name__=='__main__':main()
