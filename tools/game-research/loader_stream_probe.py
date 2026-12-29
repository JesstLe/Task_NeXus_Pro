"""Continue three loader states with a finite ordered source-handoff stream."""
from pathlib import Path
from copy import deepcopy
import argparse
import sys

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
sys.path[:0]=[str(TOOLS),str(TOOLS/'python')]
from loader_stream_engine import run_stage,read,sha,save
from loader_stream_model import recognize_following,recipe_specs
from loader_stream_switch_model import ORIGINAL_SHA256

HELPERS=['loader_stream_model.py','loader_stream_switch_model.py','loader_stream_rsi_model.py',
    'loader_stream_dword_model.py','loader_stream_engine.py','loader_stream_probe.py']


def seed_from(meta,parent,tag=None,replay=False):
    return {'id':tag or parent['id'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],
        'mode':parent['mode'],'state':deepcopy(parent['frontier']['state']),
        'memory':deepcopy(parent['final_memory']),'symbol_definitions':deepcopy(parent['symbol_definitions']),
        'source_switch':None,'condition':deepcopy(parent['condition']),
        'refinement_audit':{'new_predicate_replacements':0,'loader_bindings_inherited':True,
            'V_read_before_stack_aliases_preserved':True,'V_partition_inherited':True,
            'verified_ancestor_replay_only':replay}}


def prepare_cases(prior,raw,pe,out):
    if prior['source']['sha256']!=ORIGINAL_SHA256:raise ValueError('Wrong fixed image version')
    partition_path=ROOT/'artifacts/game-research/core-loader-callbacks/partition.json'
    previous=read(partition_path)
    callback_path=ROOT/previous['callback_boundary_report_file']
    if sha(callback_path)!=previous['callback_boundary_report_sha256']:raise ValueError('Changed callback report')
    callbacks=deepcopy(read(callback_path)['reports'])
    native=deepcopy(previous['carried_native_boundaries']);returns=deepcopy(previous['carried_returns'])
    for rows,pairs in ((callbacks,(('parent_file','parent_sha256'),('handler_file','handler_sha256'))),
                       (native,(('parent_file','parent_sha256'),('handler_file','handler_sha256'))),
                       (returns,(('parent_file','parent_sha256'),('return_report_file','return_report_sha256')))):
        for row in rows:
            for name,digest in pairs:
                if sha(ROOT/row[name])!=row[digest]:raise ValueError('Changed carried boundary')
    seeds=[];groups=[]
    for meta in prior['cases']:
        parent=read(ROOT/meta['path'])
        if sha(ROOT/meta['path'])!=meta['sha256']:raise ValueError('Changed frozen parent')
        seeds.append(seed_from(meta,parent))
        groups.append({'parent_id':parent['id'],'parent_file':meta['path'],'parent_sha256':meta['sha256'],
            'kind':'unchanged_initial_state','partitions':[parent['id']]})
    if (len(seeds),len(callbacks),len(native),len(returns))!=(3,2,3,2):raise ValueError('Lost conditional domains')
    save(out/'partition.json',{'stage':'phase38','parent_active_cases':3,'active_partitions':3,
        'carried_callback_boundaries':callbacks,'carried_native_boundaries':native,'carried_returns':returns,
        'prior_partition_file':str(partition_path.relative_to(ROOT)),'prior_partition_sha256':sha(partition_path),
        'prior_callback_report_file':str(callback_path.relative_to(ROOT)),'prior_callback_report_sha256':sha(callback_path),
        'groups':groups,'preparation_prefix_instances':0,
        'limits':'Three continuations and seven carried boundaries retain the ten conditional domains. Fixed source handoffs are committed only as ordered loop events; no new V partition/refinement.'})
    return seeds


def prepare_replay(prior,raw,pe,out):
    # This is a re-projection of an unchanged, validated ancestor, not new
    # natural progress and not an invented stack geometry.
    path=ROOT/'artifacts/game-research/core-loader-exit/cases/dll-0-unonzero-vne1.json'
    parent=read(path);meta={'path':str(path.relative_to(ROOT)),'sha256':sha(path)}
    validation=read(ROOT/'artifacts/game-research/core-loader-exit/validation.json')
    if not validation['passed']:raise ValueError('Replay ancestor validation did not pass')
    recorded={str(Path(k)):v for k,v in validation['outputs_sha256'].items()}
    if recorded.get(meta['path'])!=meta['sha256']:raise ValueError('Replay ancestor is not frozen evidence')
    if parent['frontier']['state']['handler_rva']!='0x197f732b':raise ValueError('Wrong two-handoff replay start')
    return [seed_from(meta,parent,'replay-verified-ancestor-two-handoffs',True)]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--max-events','--max-steps',dest='max_events',type=int,default=512)
    args=parser.parse_args()
    run_stage('phase38','core-loader-callbacks','core-loader-streams',recognize_following,recipe_specs(),HELPERS,args.max_events,prepare_cases)
    run_stage('phase38_verified_replay','core-loader-callbacks','core-loader-streams-replay',recognize_following,recipe_specs(),HELPERS,args.max_events,prepare_replay)


if __name__=='__main__':main()
