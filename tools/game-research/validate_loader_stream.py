"""Independent schema2 event, mode, source, formula and saved-byte checks."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-loader-streams'
REPLAY=ROOT/'artifacts/game-research/core-loader-streams-replay'
BOUND=ROOT/'artifacts/game-research/core-loader-streams-bound-fixtures'
sys.path[:0]=[str(TOOLS),str(TOOLS/'python')]
import capstone as cs
from capstone.x86 import X86_OP_IMM,X86_OP_MEM
from validate_core_static import manual_pe,independent_offset,safe_json
from validate_flag_flow import number,evaluate,flatten,shadow_read,shadow_store,flag_word
from validate_layout_transports import family_writes
from validate_loader_callbacks import formula as previous_formula,load_partition_environment
from validate_loader_resume import source_contract as resume_contract,source_formula as resume_formula
from validate_loader_handoff import source_contract as handoff_contract,source_formula as handoff_formula
from validate_loader_exit import source_contract as exit_contract,source_formula as exit_formula
from stack_logic_model import term
from word_trace_memory import WordTraceMemory
import loader_stream_model as model
import loader_stream_switch_model as registry
import loader_stream_engine as engine
import loader_stream_dword_model as dword_model
import loader_stream_rsi_model as add_model

M32=(1<<32)-1
M64=(1<<64)-1


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def rel(p):return str(p.relative_to(ROOT)).replace('\\','/')
def normalized(value):return json.loads(json.dumps(value))


def formula(kind,key,operand,word,target):
    if kind=='stream_r10_frame_dword_v1':kind='callbacks_r10_frame_dword_v1'
    if kind=='stream_rsi_add64_v1':kind='rsi_add64_flags_reverse_v1'
    return previous_formula(kind,key,operand,word,target)


def source_contract(kind):
    if kind.startswith('resume_'):return resume_contract(kind)
    if kind.startswith('handoff_'):return handoff_contract(kind)
    return exit_contract(kind)


def source_formula(kind,preferred,word):
    if kind.startswith('resume_'):return resume_formula(kind,preferred,word)
    if kind.startswith('handoff_'):return handoff_formula(kind,preferred,word)
    return exit_formula(kind,preferred,word)


def graph_check(path,raw,pe,decoder,native,counters):
    h=read(path);g=h['graph'];p=h['recognition'];mode=h['mode']
    ordinary=model.recognize_following(g,mode);handoff=registry.recognize_switch(g,mode)
    assert not (ordinary['supported'] and handoff['supported'])
    expected=handoff if handoff['supported'] else ordinary
    kind='source_handoff' if handoff['supported'] else 'named_effect' if ordinary['supported'] else 'unsupported'
    assert normalized(expected)==p and h['event_kind']==kind
    local={}
    for block in g['blocks']:
        for i,row in enumerate(block['instructions']):
            code=bytes.fromhex(row['bytes']);rva=int(row['rva'],16);at=independent_offset(pe,rva,len(code))
            assert at==int(row['file_offset'],16) and raw[at:at+len(code)]==code
            decoded=list(decoder.disasm(code,rva));assert len(decoded)==1
            ins=decoded[0];assert (ins.mnemonic,ins.op_str,ins.size)==(row['mnemonic'],row['operands'],len(code))
            assert int(row['va'],16)==int(pe['image_base'],16)+rva
            if i+1<len(block['instructions']):assert not any(ins.group(gr) for gr in (cs.CS_GRP_JUMP,cs.CS_GRP_RET,cs.CS_GRP_CALL))
            assert row['rva'] not in native or native[row['rva']]==row
            native[row['rva']]=row;local[row['rva']]=ins
    for edge in g['edges']:
        ins=local[edge['from']];assert ins.group(cs.CS_GRP_JUMP) and ins.operands[0].type==X86_OP_IMM
        assert int(edge['to'],16)==(ins.address+ins.size if edge['kind']=='conditional_fallthrough' else ins.operands[0].imm)
        counters['relative_edges']+=1
    if not p['supported']:return h
    blocks={b['rva']:b for b in g['blocks']};rows=[r for name in p['selected_candidate_block_rvas'] for r in blocks[name]['instructions']]
    for point in p['checkpoints'].values():assert rows[point['index']]==point['instruction']
    for guard in p['live_register_guards']:
        assert [r['rva'] for r in rows[slice(*guard['span'])] if guard['family'] in family_writes(local[r['rva']])]==guard['writes']
        counters['live_register_spans']+=1
    for span in p['retained_flags_spans']:
        a,b=[p['checkpoints'][span[k]]['index'] for k in ('from','to')]
        assert not any(family_writes(local[r['rva']])&{'rflags','eflags'} for r in rows[a+1:b]);counters['retained_flags_spans']+=1
    for adjustment in p['register_effect_adjustments']:
        ins=local[adjustment['rva']];assert family_writes(ins)=={'rdx'}
        assert adjustment['capstone_writes']==[ins.reg_name(n) for n in ins.regs_access()[1]]
        counters['metadata_adjustments']+=1
    if kind=='source_handoff':
        contract=source_contract(p['recipe']);assert {k:p[k] for k in contract}==contract
        assert h['mode']==contract['input_mode'] and p['mode']==contract['mode']
        at=independent_offset(pe,int(contract['delta_field_rva'],16),8)
        assert at==int(contract['delta_field_file_offset'],16) and raw[at:at+8]==bytes(8)
        counters['fixed_handoff_native_instruction_records']+=len(rows)
    if p['recipe']=='stream_r10_frame_dword_v1':
        assert len(rows)==68 and sum(len(bytes.fromhex(r['bytes'])) for r in rows)==245
        assert sum(len(b['instructions']) for b in g['blocks'])==102
        assert (p['value_bytes'],p['operand_bytes'],p['saved_adjust_bytes'])==(4,1,-4)
        assert p['checkpoints']['frame_load']['instruction']['bytes']=='428b0404' and p['checkpoints']['value_store']['instruction']['bytes']=='418901'
        for label,code in p['reused_decoder_encoding_checks'].items():assert p['checkpoints'][label]['instruction']['bytes']==code
        for dep in p['reused_decoder_dependencies']:assert sha(ROOT/dep['path'])==dep['sha256']
    if p['recipe']=='stream_rsi_add64_v1':
        assert len(rows)==39 and sum(len(bytes.fromhex(r['bytes'])) for r in rows)==122
        a,b=[p['checkpoints'][name]['index'] for name in ('value_add','flags_save')]
        assert [(r['mnemonic'],r['operands']) for r in rows[a:b+1]]==[('add','rax, rbp'),('movsx','rdx, cx'),('mov','qword ptr [rdi + 8], rax'),('pushfq','')]
        kill=p['checkpoints']['word_load']['instruction'];assert kill['bytes']=='8b16'
        for row in rows[p['checkpoints']['scratch_copy']['index']:p['checkpoints']['word_load']['index']]:
            if row['rva'] in [p['checkpoints'][k]['instruction']['rva'] for k in ('result_store','flags_save','flags_store')]:continue
            ins=local[row['rva']]
            assert not any(op.type==X86_OP_MEM for op in ins.operands) and family_writes(ins)<={'rdx','rsi','rflags','eflags'}
    for record in p.get('conditional_undefined_scratch_results',[]):
        i=rows.index(record['instruction']);kill=rows.index(record['full_overwrite']);assert i<kill
        assert record['destination_result']=='not evaluated';counters['conditional_scratch_records']+=1
        if p['recipe']=='rsi_frame_qword_reverse_v1':
            assert rows[i]['bytes']=='66450fbdc0' and rows[i+1]['bytes']=='310c24' and rows[i+2]['bytes']=='4158' and kill==i+2
        elif p['recipe']=='rsi_add64_flags_reverse_v1':
            assert rows[i]['bytes']=='660fbdd5' and rows[i+1]['bytes']=='4803c5' and rows[i+2]['bytes']=='4963d3' and kill==i+2
        elif p['recipe']=='rsi_saved_cursor_push_v1':
            assert rows[i]['bytes']=='66450fbcc3' and rows[i+1]['bytes']=='4158' and kill==i+1
            assert rows[i+2]['bytes']=='4863d2' and rows[i+3]['bytes']=='4c03da'
        else:raise AssertionError('Unreviewed scratch record '+p['recipe'])
    return h


def check_schema(case,max_events):
    assert case['schema']==2 and case['initial_mode']==case['initial']['mode']
    assert len(case['events'])==len(case['steps'])+len(case['source_handoffs'])<=max_events
    mode=case['initial']['mode'];state=case['initial']['state'];indices={'named_effect':0,'source_handoff':0}
    for k,event in enumerate(case['events']):
        assert event['event_index']==k and event['kind'] in indices
        kind=event['kind'];assert event['index']==indices[kind];indices[kind]+=1
        row=case['steps'][event['index']] if kind=='named_effect' else case['source_handoffs'][event['index']]
        assert row['input_state']==state and row['input_mode']==event['input_mode']==mode
        assert row['output_mode']==event['output_mode']
        if kind=='named_effect':assert row['step']==event['index'] and row['output_mode']==mode
        else:assert row['handoff_index']==event['index']
        state=row['output_state'];mode=row['output_mode']
    assert indices=={'named_effect':len(case['steps']),'source_handoff':len(case['source_handoffs'])}
    assert case['mode']==case['frontier']['mode']==mode and case['frontier']['state']==state
    if case['frontier']['reason']=='projection_event_bound':assert len(case['events'])==max_events
    else:assert len(case['events'])<max_events
    return {'id':case['id'],'initial_mode':case['initial_mode'],'final_mode':mode,'ordinary_steps':len(case['steps']),
        'handoffs':len(case['source_handoffs']),'events':len(case['events']),'max_events':max_events}


def check_handoff(row,mode,state,memory,env,proof,raw,pe,relocations,counters):
    contract=source_contract(row['recipe']);assert mode==contract['input_mode'] and {k:proof[k] for k in contract}==contract
    assert row['input_state']==state and row['input_mode']==mode and row['output_mode']==contract['mode']
    saved,F=state['saved_cursor_offset_from_S'],state['frame_offset_from_S'];pointer=shadow_read(memory,saved,8)
    assert pointer is not None and row['pointer_offset_from_S']==saved and number(row['pointer_value'],env)==pointer
    preferred=(pointer-env['DIR64_load_delta'])&M64;assert row['preferred_pointer_hex']==hex(preferred)
    field=int(contract['delta_field_rva'],16);at=independent_offset(pe,field,8)
    assert at==int(contract['delta_field_file_offset'],16) and relocations[field]==10 and raw[at:at+8]==bytes(8)
    assert row['relocation']=={'field_rva':hex(field),'type':10,'file_offset':hex(at),'raw_hex':'00'*8}
    rva=preferred-int(pe['image_base'],16)+contract['source_read_bias'];at=independent_offset(pe,rva,4);word=int.from_bytes(raw[at:at+4],'little')
    assert row['source_read']=={'rva':hex(rva),'file_offset':hex(at),'bytes':4,'raw_hex':raw[at:at+4].hex()}
    answer=source_formula(row['recipe'],preferred,word)
    expected_result={**contract,**answer,'source_read_preferred_va_hex':hex((preferred+contract['source_read_bias'])&M64),
        'source_cursor_preferred_va_hex':hex((preferred+contract['source_read_bias']+contract['source_advance_after_read'])&M64),
        'source_cursor_rva':hex(rva+contract['source_advance_after_read'])}
    assert row['result']==expected_result
    assert int(answer['rolling_key_hex'],16)>>32==preferred>>32
    next_state={'handler_rva':answer['next_target_rva'],'source_cursor_rva':hex(rva+contract['source_advance_after_read']),
        'rolling_key_hex':answer['rolling_key_hex'],'saved_cursor_offset_from_S':saved+8,'frame_offset_from_S':F}
    assert row['output_state']==next_state and row['next_contract']=={k:contract[k] for k in ('mode','source_register','saved_cursor_register','key_register','target_register','dispatch_form')}
    target=(env['runtime_image_base']+int(answer['next_target_rva'],16))&M64;ret=contract['dispatch_form'].endswith('_ret')
    tail=target if ret else int(answer['rolling_key_hex'],16);assert len(row['effects'])==1
    effect=row['effects'][0];assert (effect['offset_from_S'],effect['bytes'],effect['purpose'],number(effect['value'],env))==(F-8,8,'native_dispatch_residual' if ret else 'native_key_residual',tail)
    before=shadow_read(memory,F-8,8);assert (before is None and effect['overwritten'] is None) or effect['overwritten'] is not None and number(effect['overwritten'],env)==before
    shadow_store(memory,F-8,8,tail);counters['handoff_sample_checks']+=1
    return next_state,contract['mode']


def check_step(case,row,mode,state,memory,env,proof,raw,pe,counters):
    assert row['input_state']==state and row['input_mode']==row['output_mode']==mode
    kind,op,width,size=row['recipe'],row['named_operation'],row['operand_bytes'],row['value_bytes']
    spec=model.recipe_specs()[kind]
    assert (op,width,size)==(spec['operation'],spec['operand_bytes'],spec.get('value_bytes',8))
    guarded=bool(proof['conditional_candidates']);assert bool(row['branch_condition'])==guarded
    if 'requires_taken_branch_proof' in proof:assert proof['requires_taken_branch_proof']==guarded
    cursor=int(state['source_cursor_rva'],16);saved,F=state['saved_cursor_offset_from_S'],state['frame_offset_from_S']
    reverse=mode in ('reverse','rdi_reverse','r10_reverse','rsi_reverse')
    positions=([(cursor-width,width)] if width else [])+[(cursor-width-4,4)] if reverse else ([(cursor,width)] if width else [])+[(cursor+width,4)]
    assert len(positions)==len(row['source_reads'])
    for record,(rva,n) in zip(row['source_reads'],positions):
        at=independent_offset(pe,rva,n);assert (record['rva'],record['bytes'],int(record['file_offset'],16),record['raw_hex'])==(hex(rva),n,at,raw[at:at+n].hex())
    operand=int.from_bytes(bytes.fromhex(row['source_reads'][0]['raw_hex']),'little') if width else None
    word=int.from_bytes(bytes.fromhex(row['source_reads'][-1]['raw_hex']),'little')
    answer=formula(kind,int(state['rolling_key_hex'],16),operand,word,int(state['handler_rva'],16));assert row['result']==answer
    reads=[]
    if op=='constant':
        assert size==8;new=saved-8;outputs=[(new,8,int(answer['decoded_value_hex'],16),'constant_push')]
    elif op=='cursor':new=saved-8;outputs=[(new,8,env['S']+saved,'saved_cursor_push')];counters['cursor_address_push_checks']+=1
    elif op in ('frame','transport'):
        at=F+answer['frame_offset_bytes'] if op=='frame' else saved;value=shadow_read(memory,at,size);assert value is not None
        reads=[(at,size,value)];new=saved-size if op=='frame' else saved+size
        outputs=[(new if op=='frame' else F+answer['frame_offset_bytes'],size,value,'frame_value_push' if op=='frame' else 'frame_transport_'+str(size)+'B')]
    elif op=='add':
        a,b=shadow_read(memory,saved,8),shadow_read(memory,saved+8,8);assert a is not None and b is not None
        value=(a+b)&M64;record=row['effects'][1]['value'];flags=flag_word(record,'add',a,b,value,64,env)
        assert case['symbol_definitions'][record['symbol']]=={'kind':'addition_flags','record':record,'operand_terms':[term(r['value']) for r in row['value_reads']],'bits':64}
        reads=[(saved,8,a),(saved+8,8,b)];new=saved;outputs=[(saved+8,8,value,'add64_result'),(saved,8,flags,'add64_flags')];counters['ADD64_flags_checks']+=1
    else:raise AssertionError('Uncovered ordinary stream operation '+op)
    assert len(reads)==len(row['value_reads'])
    for record,(at,n,value) in zip(row['value_reads'],reads):
        assert (record['offset_from_S'],record['bytes'],number(record['value'],env))==(at,n,value);counters['shadow_value_reads']+=1
    if row['branch_condition']:
        q=row['branch_condition'];diff=new-F-320;assert (q['difference_bytes'],q['CF'],q['ZF'],q['JA_taken'],q['new_frame_offset_from_S'])==(diff,int(diff<0),int(diff==0),True,F)
        assert diff>0;counters['geometry_JA_checks']+=1
    assert row['frame_repair'] is None and row['memory_copy'] is None and row['post_copy_effects']==[] and row['conditional_external_read'] is None
    ret=proof['dispatch_form'].endswith('_ret');tail=(env['runtime_image_base']+int(answer['next_target_rva'],16))&M64 if ret else int(answer['rolling_key_hex'],16)
    outputs.append((F-8,8,tail,'native_dispatch_residual' if ret else 'native_key_residual'))
    assert len(row['effects'])==len(outputs)
    neighbors={k:memory.get(k) for k in list(range(new-4,new))+list(range(new+4,new+8))} if op=='frame' and size==4 else None
    for effect,(at,n,value,purpose) in zip(row['effects'],outputs):
        assert (effect['offset_from_S'],effect['bytes'],effect['purpose'],number(effect['value'],env))==(at,n,purpose,value)
        before=shadow_read(memory,at,n);assert (before is None and effect['overwritten'] is None) or effect['overwritten'] is not None and number(effect['overwritten'],env)==before
        shadow_store(memory,at,n,value);counters['shadow_store_checks']+=1
    if neighbors is not None:
        assert {k:memory.get(k) for k in neighbors}==neighbors
        assert int(answer['key_after_operand_hex'],16)>>8==int(state['rolling_key_hex'],16)>>8
        assert int(answer['rolling_key_hex'],16)>>32==int(state['rolling_key_hex'],16)>>32
        counters['DWORD_frame_two_sided_neighbors_and_key_checks']+=1
    next_state={'handler_rva':answer['next_target_rva'],'source_cursor_rva':hex(cursor+(-width-4 if reverse else width+4)),
        'rolling_key_hex':answer['rolling_key_hex'],'saved_cursor_offset_from_S':new,'frame_offset_from_S':F}
    assert row['output_state']==next_state;counters['ordinary_sample_step_checks']+=1
    return next_state,mode


def verify_case(meta,case,summary,category,reports,raw,pe,relocations,global_counts):
    assert sha(ROOT/meta['path'])==meta['sha256'] and meta['id']==case['id']
    initial=case['initial'];parent=read(ROOT/initial['parent_file']);assert sha(ROOT/initial['parent_file'])==initial['parent_sha256']
    if category=='natural':
        expected=next(m for m in read(ROOT/'artifacts/game-research/core-loader-callbacks/summary.json')['cases'] if m['id']==case['id'])
        assert initial['parent_file']==expected['path'] and initial['parent_sha256']==expected['sha256']
    else:
        ancestor='artifacts/game-research/core-loader-exit/cases/dll-0-unonzero-vne1.json'
        ancestor_validation=read(ROOT/'artifacts/game-research/core-loader-exit/validation.json')
        assert ancestor_validation['passed'] and ancestor_validation['validator_sha256']==sha(TOOLS/'validate_loader_exit.py')
        assert ROOT/initial['parent_file']==ROOT/ancestor and initial['parent_sha256']==ancestor_validation['outputs_sha256'][ancestor]
        assert case['id']=='replay-verified-ancestor-two-handoffs'
    assert initial['state']==parent['frontier']['state'] and initial['mode']==parent['mode']
    assert initial['memory']==parent['final_memory'] and initial['symbol_definitions']==parent['symbol_definitions']
    assert initial['condition']==case['condition']==parent['condition'] and case['constraints']==parent['constraints']
    assert initial['source_switch'] is None and initial['refinement_audit']=={
        'new_predicate_replacements':0,'loader_bindings_inherited':True,'V_read_before_stack_aliases_preserved':True,
        'V_partition_inherited':True,'verified_ancestor_replay_only':category=='verified_replay'}
    assert case['S_mod16']==0 and case['boolean_value']==int(case['constraints']['reason']!=1)
    assert all(case['symbol_definitions'][k]==v for k,v in parent['symbol_definitions'].items())
    new_definitions={row['effects'][1]['value']['symbol'] for row in case['steps'] if row['named_operation']=='add'}
    assert set(case['symbol_definitions'])==set(parent['symbol_definitions'])|new_definitions
    assert not case['conditional_external_reads']
    schema=check_schema(case,summary['max_events_per_case']);counters=Counter();aliases={'alias_known_byte_counts':Counter()};sample_records=[]
    for sample in range(16):
        env,alias=load_partition_environment(parent,case['constraints']['reason'],sample,parent['symbol_definitions'],aliases,case['condition'].get('v_split'))
        sample_records.append(alias);counters['base_sample_attempts']+=1
        if not alias['accepted']:counters['alias_incompatible_samples_rejected']+=1;continue
        counters['accepted_mathematical_samples']+=1
        state=deepcopy(initial['state']);mode=initial['mode'];memory=flatten(initial['memory'],env)
        for event in case['events']:
            row=case['steps'][event['index']] if event['kind']=='named_effect' else case['source_handoffs'][event['index']]
            h=reports[row['handler_file']];proof=h['recognition']
            assert sha(ROOT/row['handler_file'])==row['handler_sha256'] and h['mode']==mode and h['root_rva']==state['handler_rva']
            assert h['event_kind']==event['kind'] and proof['recipe']==row['recipe']
            if event['kind']=='source_handoff':state,mode=check_handoff(row,mode,state,memory,env,proof,raw,pe,relocations,counters)
            else:state,mode=check_step(case,row,mode,state,memory,env,proof,raw,pe,counters)
            counters['ordered_event_sample_checks']+=1
        assert state==case['frontier']['state'] and mode==case['frontier']['mode']==case['mode']
        assert flatten(case['final_memory'],env)==memory
        assert case['frontier']['reason']=='no_reviewed_stream_event'
        h=reports[case['frontier']['handler_file']];assert not h['recognition']['supported'] and h['mode']==mode and h['root_rva']==state['handler_rva']
    for key,value in counters.items():global_counts[category+'_'+key]+=value
    return {**schema,'category':category,'parent_file':initial['parent_file'],'parent_sha256':initial['parent_sha256'],
        'sample_counts':dict(counters),'alias_known_byte_counts':dict(aliases['alias_known_byte_counts']),'samples':sample_records,
        'full_definitions_and_read_before_aliases_preserved':True,'new_external_reads':0}


def audit_domain(partition,summary):
    prior_path=ROOT/partition['prior_partition_file'];assert sha(prior_path)==partition['prior_partition_sha256'];prior=read(prior_path)
    callback_path=ROOT/partition['prior_callback_report_file'];assert sha(callback_path)==partition['prior_callback_report_sha256']==prior['callback_boundary_report_sha256']
    assert partition['carried_callback_boundaries']==read(callback_path)['reports']
    assert partition['carried_native_boundaries']==prior['carried_native_boundaries'] and partition['carried_returns']==prior['carried_returns']
    assert (len(partition['carried_callback_boundaries']),len(partition['carried_native_boundaries']),len(partition['carried_returns']))==(2,3,2)
    parents={m['id']:m for m in read(ROOT/'artifacts/game-research/core-loader-callbacks/summary.json')['cases']}
    assert {m['id'] for m in summary['cases']}==set(parents) and len(parents)==3
    assert len(partition['groups'])==3 and {g['parent_id'] for g in partition['groups']}==set(parents)
    outputs=[prior_path,callback_path]
    for group in partition['groups']:
        meta=parents[group['parent_id']];assert group['parent_file']==meta['path'] and group['parent_sha256']==meta['sha256']==sha(ROOT/meta['path'])
        assert group['kind']=='unchanged_initial_state' and group['partitions']==[group['parent_id']]
    for field in ('carried_callback_boundaries','carried_native_boundaries','carried_returns'):
        for row in partition[field]:
            for name,digest in [('parent_file','parent_sha256'),('return_report_file','return_report_sha256')] if field=='carried_returns' else [('parent_file','parent_sha256'),('handler_file','handler_sha256')]:
                path=ROOT/row[name];assert sha(path)==row[digest];outputs.append(path)
            assert row['additional_named_steps']==0
    return {'natural_active_contexts':3,'carried_callbacks':2,'carried_native_handoffs':3,'carried_returns':2,
        'conditional_domains':10,'carried_boundaries_resampled':False,'preparation_prefix_instances':partition['preparation_prefix_instances']},outputs


def run_bound_controls(raw,pe,relocations,reports):
    prior=read(ROOT/'artifacts/game-research/core-loader-callbacks/summary.json')
    meta=next(m for m in prior['cases'] if m['id']=='dll-0-unonzero-vne1');parent=read(ROOT/meta['path'])
    def prepare(_prior,_raw,_pe,_out):
        seeds=[]
        for label,failed in [('one-source-event-bound',False),('failed-source-no-commit',True)]:
            memory=deepcopy(parent['final_memory'])
            if failed:
                saved=parent['frontier']['state']['saved_cursor_offset_from_S'];memory.pop(str(saved))
                assert WordTraceMemory.from_dump('saved_stack_base',memory).get(saved,8) is None
            seeds.append({'id':'synthetic-'+label,'parent_file':meta['path'],'parent_sha256':meta['sha256'],
                'mode':parent['mode'],'state':deepcopy(parent['frontier']['state']),'memory':memory,
                'symbol_definitions':deepcopy(parent['symbol_definitions']),'source_switch':None,'condition':deepcopy(parent['condition']),
                'refinement_audit':{'synthetic_only':True,'event_bound':1,'deliberately_missing_saved_pointer':failed,
                    'limits':'Bound/failure integration control, not a new natural continuation.'}})
        return seeds
    names=['loader_stream_model.py','loader_stream_switch_model.py','loader_stream_rsi_model.py','loader_stream_dword_model.py','loader_stream_engine.py','loader_stream_probe.py']
    engine.run_stage('phase38_event_bound_controls','core-loader-callbacks',BOUND.name,model.recognize_following,model.recipe_specs(),names,1,prepare)
    s=read(BOUND/'summary.json');assert len(s['cases'])==2 and s['max_events_per_case']==1
    outputs=[BOUND/'summary.json'];audits=[]
    for m in s['cases']:
        path=ROOT/m['path'];assert sha(path)==m['sha256'];outputs.append(path);c=read(path)
        check_schema(c,1);initial=c['initial'];assert c['initial']['refinement_audit']['synthetic_only'] is True
        assert initial['state']==parent['frontier']['state'] and initial['mode']==parent['mode']
        assert c['symbol_definitions']==initial['symbol_definitions']==parent['symbol_definitions']
        failed=initial['refinement_audit']['deliberately_missing_saved_pointer']
        if failed:
            assert not c['events'] and not c['steps'] and not c['source_handoffs']
            assert c['frontier']['reason']=='handoff_source_pointer_not_proved' and c['frontier']['state']==initial['state']
            assert c['frontier']['mode']==c['mode']==initial['mode'] and c['final_memory']==initial['memory']
        else:
            assert len(c['events'])==len(c['source_handoffs'])==1 and not c['steps'] and c['frontier']['reason']=='projection_event_bound'
            assert c['initial']['mode']=='r10_reverse' and c['mode']==c['frontier']['mode']=='rsi_reverse'
            row=c['source_handoffs'][0];h=read(ROOT/row['handler_file']);assert h['event_kind']=='source_handoff'
            counters=Counter();aliases={'alias_known_byte_counts':Counter()}
            for sample in range(16):
                env,alias=load_partition_environment(parent,parent['constraints']['reason'],sample,parent['symbol_definitions'],aliases,parent['condition']['v_split'])
                if not alias['accepted']:continue
                memory=flatten(initial['memory'],env);state,mode=check_handoff(row,initial['mode'],initial['state'],memory,env,h['recognition'],raw,pe,relocations,counters)
                assert state==c['frontier']['state'] and mode==c['mode'] and flatten(c['final_memory'],env)==memory
            assert counters['handoff_sample_checks']==15
        for file in {r['handler_file'] for r in c['source_handoffs']}|{c['frontier']['handler_file'] for _ in [0] if 'handler_file' in c['frontier']}:outputs.append(ROOT/file)
        audits.append({'id':c['id'],'synthetic_only':True,'max_events':1,'ordinary_steps':len(c['steps']),
            'source_handoffs':len(c['source_handoffs']),'events':len(c['events']),'frontier_reason':c['frontier']['reason'],'failure_did_not_commit':failed})
    rejected=[]
    for limit in (0,2049):
        try:engine.run_stage('invalid_event_bound','core-loader-callbacks',BOUND.name,model.recognize_following,model.recipe_specs(),names,limit,prepare)
        except ValueError:rejected.append(limit)
        else:raise AssertionError('Invalid event bound accepted')
    return {'synthetic_only':True,'cases':audits,'invalid_event_bounds_rejected':rejected},outputs


def main():
    summary=read(OUT/'summary.json');replay=read(REPLAY/'summary.json')
    prior=read(ROOT/'artifacts/game-research/core-loader-callbacks/validation.json')
    assert prior['passed'] and prior['validator_sha256']==sha(TOOLS/'validate_loader_callbacks.py')
    for path,digest in prior['outputs_sha256'].items():assert sha(ROOT/path)==digest
    for s in (summary,replay):
        assert s['schema']==2 and s['registered_fixed_handoff_profiles']==5 and s['conditional_external_read_instances']==0
        for item in s['helper_hashes']+s['dependencies']+prior['independent_helpers']:assert sha(ROOT/item['path'])==item['sha256']
    assert summary['source']==replay['source'] and (summary['total_conditional_step_instances'],summary['fixed_source_handoff_instances'],summary['ordered_event_instances'])==(34,1,35)
    assert (replay['total_conditional_step_instances'],replay['fixed_source_handoff_instances'],replay['ordered_event_instances'])==(93,2,95)
    raw=Path(summary['source']['path']).read_bytes();assert hashlib.sha256(raw).hexdigest()==summary['source']['sha256']==registry.ORIGINAL_SHA256
    pe,directories=manual_pe(raw);start,length=directories[5];pos=independent_offset(pe,start,length);end=pos+length;relocations={}
    while pos<end:
        page,size=struct.unpack_from('<II',raw,pos);assert size>=8 and size%2==0 and pos+size<=end
        for at in range(pos+8,pos+size,2):
            value=struct.unpack_from('<H',raw,at)[0];relocations[page+(value&4095)]=value>>12
        pos+=size
    assert pos==end
    natural_cases=[read(ROOT/m['path']) for m in summary['cases']];replay_cases=[read(ROOT/m['path']) for m in replay['cases']]
    assert len(natural_cases)==3 and len(replay_cases)==1
    partition=read(OUT/'partition.json');domain,domain_outputs=audit_domain(partition,summary)
    paths=sorted({r['handler_file'] for c in natural_cases+replay_cases for r in c['steps']+c['source_handoffs']}|{c['frontier']['handler_file'] for c in natural_cases+replay_cases})
    decoder=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64);decoder.detail=True
    native={};graph_counts=Counter();reports={path:graph_check(ROOT/path,raw,pe,decoder,native,graph_counts) for path in paths}
    case_counts=Counter();audits=[]
    for s,cases,category in [(summary,natural_cases,'natural'),(replay,replay_cases,'verified_replay')]:
        assert (sum(len(c['steps']) for c in cases),sum(len(c['source_handoffs']) for c in cases),sum(len(c['events']) for c in cases))==(s['total_conditional_step_instances'],s['fixed_source_handoff_instances'],s['ordered_event_instances'])
        for meta,c in zip(s['cases'],cases):
            assert (meta['projected_steps'],meta['source_handoffs'],meta['ordered_events'],meta['initial_mode'],meta['mode'],meta['frontier'])==(len(c['steps']),len(c['source_handoffs']),len(c['events']),c['initial_mode'],c['mode'],c['frontier'])
            audits.append(verify_case(meta,c,s,category,reports,raw,pe,relocations,case_counts))
    assert case_counts['natural_base_sample_attempts']==48 and case_counts['natural_accepted_mathematical_samples']==47 and case_counts['natural_alias_incompatible_samples_rejected']==1
    assert case_counts['verified_replay_base_sample_attempts']==16 and case_counts['verified_replay_accepted_mathematical_samples']==15 and case_counts['verified_replay_alias_incompatible_samples_rejected']==1
    replay_case=replay_cases[0]
    assert [e['event_index'] for e in replay_case['events'] if e['kind']=='source_handoff']==[0,64]
    assert [r['input_mode'] for r in replay_case['source_handoffs']]==['rdi_reverse','r10_reverse'] and [r['output_mode'] for r in replay_case['source_handoffs']]==['r10_reverse','rsi_reverse']
    schema_negatives=[]
    def reject_schema(label,c):
        try:check_schema(c,512)
        except AssertionError:schema_negatives.append({'label':label,'reason':'independent_schema_chain_rejection'})
        else:raise AssertionError('Invalid event schema accepted: '+label)
    c=deepcopy(replay_case);c['events'].pop(0);reject_schema('missing first handoff event',c)
    c=deepcopy(replay_case);c['events'][2]['index']=0;reject_schema('duplicate named step index',c)
    c=deepcopy(replay_case);c['mode']=c['initial']['mode'];reject_schema('top-level final mode cannot remain initial',c)
    c=deepcopy(replay_case);c['steps'][0]['output_mode']='rdi_reverse';reject_schema('ordinary event cannot change mode',c)
    c=deepcopy(replay_case);c['source_handoffs'][1]['input_mode']='rdi_reverse';reject_schema('wrong second handoff mode',c)
    c=deepcopy(replay_case);c['events'][64],c['events'][65]=c['events'][65],c['events'][64];reject_schema('reordered handoff and step',c)
    # Two new fixed shapes: raw/typed-width/flag liveness and internal control.
    shape_negatives=[]
    reps={}
    for h in reports.values():
        if h['recognition']['supported']:reps.setdefault(h['recognition']['recipe'],h)
    def mutate(h,label,code,insert=False):
        q=deepcopy(h);rva=h['recognition']['checkpoints'][label]['instruction']['rva'];ins=next(decoder.disasm(bytes.fromhex(code),int(rva,16)))
        for b in q['graph']['blocks']:
            for index,r in enumerate(b['instructions']):
                if r['rva']==rva:
                    if insert:b['instructions'].insert(index,{'rva':rva,'va':r['va'],'file_offset':r['file_offset'],'bytes':code,'mnemonic':ins.mnemonic,'operands':ins.op_str})
                    else:r.update(bytes=code,mnemonic=ins.mnemonic,operands=ins.op_str)
                    return q
        raise AssertionError('Missing mutation point')
    def reject_shape(label,h):
        p=model.recognize_following(h['graph'],h['mode']);assert not p['supported'],label
        shape_negatives.append({'label':label,'reason':p['reason']})
    for kind in ('stream_r10_frame_dword_v1','stream_rsi_add64_v1'):
        h=reps[kind]
        reject_shape(kind+' internal JMP',mutate(h,'word_load','eb00',True))
        reject_shape(kind+' internal RET',mutate(h,'word_load','c3',True))
        reject_shape(kind+' key-source live overwrite',mutate(h,'word_load','48ffce' if h['mode']=='rsi_reverse' else '49ffca',True))
    h=reps['stream_r10_frame_dword_v1']
    for label,code in [('frame_load','4a8b0404'),('value_store','498901'),('saved_reserve','4981e908000000')]:reject_shape('DWORD may not widen '+label,mutate(h,label,code))
    h=reps['stream_rsi_add64_v1'];reject_shape('ADD flags clobber before PUSHFQ',mutate(h,'flags_save','f8',True))
    formula_counts=Counter();keys=[0,1,M32,M32+1,1<<63,M64,0x12345678abcdef01];words=[0,1,2,0x7fffffff,0x80000000,M32-1,M32,0x12345678,0xaaaaaaaa]
    encountered={row['recipe'] for c in natural_cases+replay_cases for row in c['steps']}
    for kind,spec in model.recipe_specs().items():
        if kind not in encountered:continue
        width=spec['operand_bytes'];operands=range(256) if width==1 else [0,1,(1<<(8*width-1))-1,1<<(8*width-1),(1<<(8*width))-1] if width else [None]
        for key in keys:
            for operand in operands:
                for word in words:
                    actual=spec['decode'](key,operand,word,0x19800000) if width else spec['decode'](key,word,0x19800000)
                    assert actual==formula(kind,key,operand,word,0x19800000);formula_counts[kind]+=1
    for kind in registry.switch_specs():
        for key in keys:
            for word in words:
                actual=registry.switch_dispatch(kind,key,word);answer=source_formula(kind,key,word)
                assert {k:actual[k] for k in answer}==answer and {k:actual[k] for k in source_contract(kind)}==source_contract(kind)
                assert int(actual['rolling_key_hex'],16)>>32==key>>32;formula_counts[kind]+=1
    # Registry controls are synthetic fixed-profile checks, never natural steps.
    from loader_stream_control_audit import audit_registry_controls
    registry_controls=audit_registry_controls(raw,pe,relocations)
    assert registry_controls['passed'] and registry_controls['positive_preparations']==5
    for item in registry_controls.get('evidence_files',[]):assert sha(ROOT/item['path'])==item['sha256']
    bound_audit,bound_outputs=run_bound_controls(raw,pe,relocations,reports)
    ordinary_reset_controls=[]
    for path,mode,recipe in [
        ('artifacts/game-research/core-loader-exit/handlers/rdi_reverse-1986184e.json','rdi_reverse','rdi_mask_source_reset_v1'),
        ('artifacts/game-research/core-loader-exit/handlers/r10_forward-1979fea6.json','r10_forward','r10_source_reset_v1')]:
        h=read(ROOT/path);proof=model.recognize_following(h['graph'],mode)
        assert proof['supported'] and proof['recipe']==recipe and model.recipe_specs()[recipe]['operation']=='source_reset'
        assert not registry.recognize_switch(h['graph'],mode)['supported'] and recipe not in registry.switch_specs()
        ordinary_reset_controls.append({'path':path,'sha256':sha(ROOT/path),'recipe':recipe,'classification':'ordinary_named_source_reset','handoff_registry_entry':False})
    helper_names=['validate_loader_callbacks.py','validate_loader_resume.py','validate_loader_handoff.py','validate_loader_exit.py',
        'validate_core_static.py','validate_flag_flow.py','validate_layout_transports.py','loader_stream_control_audit.py']
    helpers=[{'path':rel(TOOLS/name),'sha256':sha(TOOLS/name)} for name in helper_names]
    helpers+=registry_controls.get('independent_helpers',[])
    outputs=[OUT/'summary.json',REPLAY/'summary.json',OUT/'partition.json']+domain_outputs+bound_outputs+[ROOT/path for path in paths]
    outputs+=[ROOT/m['path'] for s in (summary,replay) for m in s['cases']]
    outputs+=[ROOT/r['path'] for r in registry_controls.get('evidence_files',[])]+[ROOT/r['path'] for r in ordinary_reset_controls]
    for item in helpers:assert sha(ROOT/item['path'])==item['sha256']
    for s in (summary,replay):
        for item in s['helper_hashes']+s['dependencies']:assert sha(ROOT/item['path'])==item['sha256']
    record={'passed':True,'validator_sha256':sha(Path(__file__)),'schema':2,
        'natural_ordinary_steps':34,'natural_handoffs':1,'natural_ordered_events':35,
        'verified_replay_ordinary_steps':93,'verified_replay_handoffs':2,'verified_replay_ordered_events':95,
        'natural_distinct_native_addresses':summary['different_native_instruction_addresses'],
        'natural_and_replay_distinct_native_addresses':len(native),**graph_counts,**case_counts,
        'formula_boundary_cases':sum(formula_counts.values()),'formula_case_counts':dict(formula_counts),
        'domain_audit':domain,'case_event_audit':audits,'schema_negative_fixtures':schema_negatives,'shape_negative_fixtures':shape_negatives,
        'registry_controls':registry_controls,'event_bound_controls':bound_audit,'ordinary_source_reset_controls':ordinary_reset_controls,
        'independent_helpers':helpers,'outputs_sha256':{rel(path):sha(path) for path in outputs},
        'limits':'Natural progress, historical replay, synthetic registry controls and event-bound fixtures are separate. No native execution, live U/V/SP acquisition or gameplay/window/performance claim.'}
    safe_json(record);(OUT/'validation.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in record.items() if type(v) in (str,int,bool)},ensure_ascii=False))


if __name__=='__main__':main()
