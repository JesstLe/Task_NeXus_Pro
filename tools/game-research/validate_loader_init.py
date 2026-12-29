"""Independent original-byte, formula, flag-width and saved-byte checks for Phase40.

Only the finite named data effects present in this stage are accepted. Synthetic
shape and output-corruption controls are reported separately from natural cases.
No native execution, process memory or instruction interpreter is used.
"""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-loader-init'
PRIOR=ROOT/'artifacts/game-research/core-loader-logic'
sys.path[:0]=[str(TOOLS),str(TOOLS/'python')]
import capstone as cs
from capstone.x86 import X86_OP_IMM
from validate_core_static import manual_pe,independent_offset,safe_json
from validate_flag_flow import number,evaluate,flatten,shadow_read,shadow_store,flag_word
from validate_layout_transports import family_writes
from validate_loader_logic import formula as previous_formula
from validate_loader_stream import check_schema,check_handoff
from validate_loader_callbacks import load_partition_environment,rotate,result
from stack_logic_model import term
import loader_init_model as model
import loader_stream_switch_model as registry
import loader_stream_engine as engine
from word_trace_memory import WordTraceMemory

M32=(1<<32)-1
M64=(1<<64)-1


def formula(kind,key,operand,word,target):
    if kind=='init_rsi_add64_v1':return previous_formula('logic_rsi_add64_v1',key,operand,word,target)
    if kind=='init_rsi_saved_cursor_push_v1':return previous_formula('rsi_saved_cursor_push_v1',key,operand,word,target)
    if kind=='init_r10_nand32_v1':return previous_formula('logic_r10_nand32_v1',key,operand,word,target)
    if kind=='init_r10_saved_read32_v1':
        rotated=rotate((word^(key&M32))+1,32,31)
        n=int.from_bytes(rotated.to_bytes(4,'little'),'big')+0x392c0d61
        return result(key,n,target)
    return previous_formula(kind,key,operand,word,target)


def read(p):return json.loads(p.read_text(encoding='utf-8'))


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def rel(p):return str(p.relative_to(ROOT)).replace('\\','/')


def normalized(v):return json.loads(json.dumps(v))


def graph_check(path,raw,pe,decoder,native,counters):
    h=read(path);g=h['graph'];proof=h['recognition'];mode=h['mode']
    ordinary=model.recognize_following(g,mode);handoff=registry.recognize_switch(g,mode)
    assert not (ordinary['supported'] and handoff['supported'])
    expected=handoff if handoff['supported'] else ordinary
    kind='source_handoff' if handoff['supported'] else 'named_effect' if ordinary['supported'] else 'unsupported'
    assert normalized(expected)==proof and h['event_kind']==kind
    local={}
    for block in g['blocks']:
        rows=block['instructions']
        for i,row in enumerate(rows):
            code=bytes.fromhex(row['bytes']);rva=int(row['rva'],16);at=independent_offset(pe,rva,len(code))
            assert at==int(row['file_offset'],16) and raw[at:at+len(code)]==code
            decoded=list(decoder.disasm(code,rva));assert len(decoded)==1
            ins=decoded[0]
            assert (ins.mnemonic,ins.op_str,ins.size)==(row['mnemonic'],row['operands'],len(code))
            assert int(row['va'],16)==int(pe['image_base'],16)+rva
            if i+1<len(rows):
                assert rva+len(code)==int(rows[i+1]['rva'],16)
                assert not any(ins.group(gr) for gr in (cs.CS_GRP_JUMP,cs.CS_GRP_RET,cs.CS_GRP_CALL))
            assert row['rva'] not in native or native[row['rva']]==row
            native[row['rva']]=row;local[row['rva']]=ins
    for edge in g['edges']:
        ins=local[edge['from']];assert ins.group(cs.CS_GRP_JUMP) and ins.operands[0].type==X86_OP_IMM
        assert int(edge['to'],16)==(ins.address+ins.size if edge['kind']=='conditional_fallthrough' else ins.operands[0].imm)
        counters['relative_edges']+=1
    if not proof['supported']:return h
    blocks={b['rva']:b for b in g['blocks']}
    rows=[r for name in proof['selected_candidate_block_rvas'] for r in blocks[name]['instructions']]
    for point in proof['checkpoints'].values():assert rows[point['index']]==point['instruction']
    for guard in proof['live_register_guards']:
        assert [r['rva'] for r in rows[slice(*guard['span'])] if guard['family'] in family_writes(local[r['rva']])]==guard['writes']
        counters['live_register_spans']+=1
    for span in proof['retained_flags_spans']:
        a,b=[proof['checkpoints'][span[k]]['index'] for k in ('from','to')]
        assert not any(family_writes(local[r['rva']])&{'rflags','eflags'} for r in rows[a+1:b])
        counters['retained_flags_spans']+=1
    for adjustment in proof['register_effect_adjustments']:
        ins=local[adjustment['rva']];assert family_writes(ins)=={'rdx'}
        assert adjustment['capstone_writes']==[ins.reg_name(n) for n in ins.regs_access()[1]]
        counters['metadata_adjustments']+=1
    return h


def check_step(case,row,mode,state,memory,env,proof,raw,pe,counters):
    assert row['input_state']==state and row['input_mode']==row['output_mode']==mode
    kind,op,width,size=row['recipe'],row['named_operation'],row['operand_bytes'],row['value_bytes']
    spec=model.recipe_specs()[kind]
    assert (op,width,size)==(spec['operation'],spec['operand_bytes'],spec.get('value_bytes',8))
    assert bool(row['branch_condition'])==bool(proof['conditional_candidates'])
    cursor=int(state['source_cursor_rva'],16);saved,F=state['saved_cursor_offset_from_S'],state['frame_offset_from_S']
    reverse=mode in ('reverse','rdi_reverse','r10_reverse','rsi_reverse')
    positions=([(cursor-width,width)] if width else [])+[(cursor-width-4,4)] if reverse else ([(cursor,width)] if width else [])+[(cursor+width,4)]
    assert len(positions)==len(row['source_reads'])
    for record,(rva,n) in zip(row['source_reads'],positions):
        at=independent_offset(pe,rva,n)
        assert (record['rva'],record['bytes'],int(record['file_offset'],16),record['raw_hex'])==(hex(rva),n,at,raw[at:at+n].hex())
    operand=int.from_bytes(bytes.fromhex(row['source_reads'][0]['raw_hex']),'little') if width else None
    word=int.from_bytes(bytes.fromhex(row['source_reads'][-1]['raw_hex']),'little')
    answer=formula(kind,int(state['rolling_key_hex'],16),operand,word,int(state['handler_rva'],16))
    assert row['result']==answer
    reads=[]
    if op=='constant':
        field='decoded_value_hex' if size==8 else 'decoded_value_u32' if size==4 else 'decoded_value_u16'
        value=int(answer[field],16) if size==8 else answer[field]
        new=saved-size;outputs=[(new,size,value,'constant_push')]
    elif op=='cursor':
        new=saved-8;outputs=[(new,8,env['S']+saved,'saved_cursor_push')]
        counters['cursor_address_push_checks']+=1
    elif op in ('frame','transport'):
        at=F+answer['frame_offset_bytes'] if op=='frame' else saved
        value=shadow_read(memory,at,size);assert value is not None
        reads=[(at,size,value)];new=saved-size if op=='frame' else saved+size
        outputs=[(new if op=='frame' else F+answer['frame_offset_bytes'],size,value,'frame_value_push' if op=='frame' else 'frame_transport_'+str(size)+'B')]
    elif op in ('add','nor','nand','add32','nand32'):
        bits=64 if op in ('add','nor','nand') else 32;n=bits//8
        a,b=shadow_read(memory,saved,n),shadow_read(memory,saved+n,n)
        assert a is not None and b is not None
        value=(~(a&b) if op in ('nand','nand32') else ~(a|b) if op=='nor' else a+b)&((1<<bits)-1)
        logical=op in ('nor','nand','nand32')
        record=row['effects'][1]['value'];flags=flag_word(record,'logical' if logical else 'add',a,b,value,bits,env)
        assert evaluate(record['result_term'],env)==value
        definition=({'kind':'logical_flags32','record':record,'bits':32} if bits==32 else {'kind':'logical_flags','record':record}) if logical else {
            'kind':'addition_flags32' if bits==32 else 'addition_flags','record':record,
            'operand_terms':[term(r['value']) for r in row['value_reads']],'bits':bits}
        assert case['symbol_definitions'][record['symbol']]==definition
        reads=[(saved,n,a),(saved+n,n,b)];new=saved if bits==64 else saved-4
        name=op+'64' if bits==64 else op
        outputs=[(new+8,n,value,name+'_result'),(new,8,flags,name+'_flags')]
        counters[name+'_flags_checks']+=1
    elif op=='saved_write64':
        pointer,value=shadow_read(memory,saved,8),shadow_read(memory,saved+8,8)
        assert pointer is not None and value is not None
        address=term(row['value_reads'][0]['value'])
        assert address['op']=='address' and address['base']=='saved_stack_base'
        at=address['offset_bytes'];assert pointer==(env['S']+at)&M64
        reads=[(saved,8,pointer),(saved+8,8,value)];new=saved+16
        outputs=[(at,8,value,'saved_qword_indirect_write')]
        counters['proved_saved_QWORD_write_checks']+=1
    elif op in ('saved_read','saved_read32'):
        pointer=shadow_read(memory,saved,8);assert pointer is not None
        address=term(row['value_reads'][0]['value'])
        assert address['op']=='address' and address['base']=='saved_stack_base'
        at=address['offset_bytes'];assert pointer==(env['S']+at)&M64
        n=4 if op=='saved_read32' else 8
        value=shadow_read(memory,at,n);assert value is not None
        reads=[(saved,8,pointer),(at,n,value)];new=saved+4 if op=='saved_read32' else saved
        outputs=[(new,n,value,'saved_indirect_dword' if op=='saved_read32' else 'saved_indirect_qword')]
        counters['proved_S_relative_'+str(n)+'B_read_checks']+=1
    else:raise AssertionError('Uncovered Phase40 ordinary effect '+op)
    assert len(reads)==len(row['value_reads'])
    for record,(at,n,value) in zip(row['value_reads'],reads):
        assert (record['offset_from_S'],record['bytes'],number(record['value'],env))==(at,n,value)
        counters['shadow_value_reads']+=1
    if row['branch_condition']:
        q=row['branch_condition'];diff=new-F-320
        assert (q['difference_bytes'],q['CF'],q['ZF'],q['JA_taken'],q['new_frame_offset_from_S'])==(diff,int(diff<0),int(diff==0),True,F)
        assert diff>0;counters['geometry_JA_checks']+=1
    assert row['frame_repair'] is None and row['memory_copy'] is None and row['post_copy_effects']==[] and row['conditional_external_read'] is None
    ret=proof['dispatch_form'].endswith('_ret')
    tail=(env['runtime_image_base']+int(answer['next_target_rva'],16))&M64 if ret else int(answer['rolling_key_hex'],16)
    outputs.append((F-8,8,tail,'native_dispatch_residual' if ret else 'native_key_residual'))
    assert len(row['effects'])==len(outputs)
    # Check the complete complement of the written bytes, including both DWORD
    # neighbors and stores that overlap an earlier saved flags word.
    touched={at+j for at,n,_value,_purpose in outputs for j in range(n)}
    untouched={k:v for k,v in memory.items() if k not in touched}
    for effect,(at,n,value,purpose) in zip(row['effects'],outputs):
        assert (effect['offset_from_S'],effect['bytes'],effect['purpose'],number(effect['value'],env))==(at,n,purpose,value)
        before=shadow_read(memory,at,n)
        assert (before is None and effect['overwritten'] is None) or effect['overwritten'] is not None and number(effect['overwritten'],env)==before
        shadow_store(memory,at,n,value);counters['shadow_store_checks']+=1
    assert {k:v for k,v in memory.items() if k not in touched}==untouched
    counters['all_unwritten_byte_complement_checks']+=1
    if op in ('add32','nand32'):
        assert size==4 and int(answer['rolling_key_hex'],16)>>32==int(state['rolling_key_hex'],16)>>32
        counters['DWORD_result_QWORD_flags_and_neighbors_checks']+=1
    next_state={'handler_rva':answer['next_target_rva'],'source_cursor_rva':hex(cursor+(-width-4 if reverse else width+4)),
        'rolling_key_hex':answer['rolling_key_hex'],'saved_cursor_offset_from_S':new,'frame_offset_from_S':F}
    assert row['output_state']==next_state;counters['ordinary_sample_step_checks']+=1
    return next_state,mode


def verify_case(meta,case,summary,reports,raw,pe,relocations,global_counts):
    assert sha(ROOT/meta['path'])==meta['sha256'] and meta['id']==case['id']
    initial=case['initial'];parent=read(ROOT/initial['parent_file'])
    expected=next(m for m in read(PRIOR/'summary.json')['cases'] if m['id']==case['id'])
    assert initial['parent_file']==expected['path'] and initial['parent_sha256']==expected['sha256']==sha(ROOT/initial['parent_file'])
    assert initial['state']==parent['frontier']['state'] and initial['mode']==parent['mode']
    assert initial['memory']==parent['final_memory'] and initial['symbol_definitions']==parent['symbol_definitions']
    assert initial['condition']==case['condition']==parent['condition'] and case['constraints']==parent['constraints']
    assert initial['source_switch'] is None and initial['refinement_audit']=={
        'new_predicate_replacements':0,'loader_bindings_inherited':True,'V_read_before_stack_aliases_preserved':True,
        'V_partition_inherited':True,'verified_ancestor_replay_only':False}
    assert case['S_mod16']==0 and case['boolean_value']==int(case['constraints']['reason']!=1)
    assert all(case['symbol_definitions'][k]==v for k,v in parent['symbol_definitions'].items())
    new_definitions={row['effects'][1]['value']['symbol'] for row in case['steps'] if row['named_operation'] in ('add','nor','nand','add32','nand32')}
    assert set(case['symbol_definitions'])==set(parent['symbol_definitions'])|new_definitions
    assert not case['conditional_external_reads']
    schema=check_schema(case,summary['max_events_per_case'])
    counters=Counter();aliases={'alias_known_byte_counts':Counter()};sample_records=[]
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
        h=reports[case['frontier']['handler_file']]
        assert not h['recognition']['supported'] and h['mode']==mode and h['root_rva']==state['handler_rva']
        assert normalized(case['frontier']['recognition'])==h['recognition']
    global_counts.update(counters)
    return {**schema,'parent_file':initial['parent_file'],'parent_sha256':initial['parent_sha256'],
        'sample_counts':dict(counters),'alias_known_byte_counts':dict(aliases['alias_known_byte_counts']),'samples':sample_records,
        'full_definitions_and_read_before_aliases_preserved':True,'new_external_reads':0}


def audit_domain(partition,summary):
    prior_path=ROOT/partition['prior_partition_file']
    assert prior_path==PRIOR/'partition.json' and sha(prior_path)==partition['prior_partition_sha256']
    prior=read(prior_path);outputs=[prior_path]
    for name,n in [('carried_callback_boundaries',2),('carried_native_boundaries',3),('carried_returns',2)]:
        assert partition[name]==prior[name] and len(partition[name])==n
        for row in partition[name]:
            pairs=[('parent_file','parent_sha256'),('return_report_file','return_report_sha256')] if name=='carried_returns' else [('parent_file','parent_sha256'),('handler_file','handler_sha256')]
            for field,digest in pairs:
                path=ROOT/row[field];assert sha(path)==row[digest];outputs.append(path)
            assert row['additional_named_steps']==0
    parents={m['id']:m for m in read(PRIOR/'summary.json')['cases']}
    assert len(parents)==len(partition['groups'])==len(summary['cases'])==3
    assert {m['id'] for m in summary['cases']}==set(parents)
    assert {g['parent_id'] for g in partition['groups']}==set(parents)
    for group in partition['groups']:
        meta=parents[group['parent_id']]
        assert group['parent_file']==meta['path'] and group['parent_sha256']==meta['sha256']==sha(ROOT/meta['path'])
        assert group['kind']=='unchanged_initial_state' and group['partitions']==[group['parent_id']]
    assert partition['parent_active_cases']==partition['active_partitions']==3 and partition['preparation_prefix_instances']==0
    return {'natural_active_contexts':3,'carried_callbacks':2,'carried_native_handoffs':3,'carried_returns':2,
        'conditional_domains':10,'carried_boundaries_resampled':False,'preparation_prefix_instances':0},outputs


def audit_negatives(cases,reports,decoder,pe):
    shapes=[];schemas=[];outputs=[]
    reps={}
    for h in reports.values():
        if h['recognition'].get('recipe','').startswith('init_'):
            reps.setdefault(h['recognition']['recipe'],h)
    for kind,h in reps.items():
        # Each mutation is typed from fresh bytes. These are actual recognizer
        # rejections, not failures manufactured by a separate output checker.
        for label,code in [('internal-jump','eb00'),('extra-memory-write','488918'),('flag-clobber','f8')]:
            q=deepcopy(h)
            target='flags_save' if label=='flag-clobber' and 'flags_save' in h['recognition']['checkpoints'] else 'word_load'
            before=h['recognition']['checkpoints'][target]['instruction']['rva']
            ins=next(decoder.disasm(bytes.fromhex(code),0xf0000000))
            inserted={'rva':hex(ins.address),'va':hex(ins.address+int(pe['image_base'],16)),
                'file_offset':'0x0','bytes':code,'mnemonic':ins.mnemonic,'operands':ins.op_str}
            found=False
            for block in q['graph']['blocks']:
                for j,row in enumerate(block['instructions']):
                    if row['rva']==before:block['instructions'].insert(j,inserted);found=True;break
                if found:break
            assert found
            rejected=model.recognize_following(q['graph'],q['mode'])
            assert not rejected['supported']
            shapes.append({'recipe':kind,'mutation':label,'reason':rejected['reason'],'classification':'producer_recognizer_rejection'})
    for label in ('missing-event','duplicate-index','wrong-final-mode','ordinary-mode-change'):
        q=deepcopy(cases[0])
        if label=='missing-event':q['events'].pop(0)
        elif label=='duplicate-index':q['events'][1]['index']=0
        elif label=='wrong-final-mode':q['mode']='reverse'
        else:q['steps'][0]['output_mode']='reverse'
        try:check_schema(q,512)
        except AssertionError:schemas.append({'mutation':label,'classification':'independent_schema_rejection'})
        else:raise AssertionError('Bad event chain accepted '+label)
    # These deliberately corrupted stage outputs are only oracle checks. They
    # are never counted as producer rejections or additional natural paths.
    for case in cases:
        row=next(r for r in case['steps'] if r['recipe'].startswith('init_'))
        for label in ('wrong-saved-cursor','widen-store','wrong-decoded-offset'):
            q=deepcopy(row)
            if label=='wrong-saved-cursor':q['output_state']['saved_cursor_offset_from_S']+=4
            elif label=='widen-store':q['effects'][0]['bytes']+=4
            else:q['result']['decoded_offset_u32']^=1
            assert q!=row
            outputs.append({'id':case['id'],'step':row['step'],'mutation':label,
                'row':q,'classification':'independent_output_oracle_only'})
    return shapes,schemas,outputs


def audit_corrupted_outputs(fixtures,cases,reports,raw,pe):
    audits=[]
    for fixture in fixtures:
        case=next(c for c in cases if c['id']==fixture['id'])
        parent=read(ROOT/case['initial']['parent_file'])
        aliases={'alias_known_byte_counts':Counter()}
        env,alias=load_partition_environment(parent,case['constraints']['reason'],0,parent['symbol_definitions'],aliases,case['condition'].get('v_split'))
        assert alias['accepted']
        memory=flatten(case['initial']['memory'],env);state=case['initial']['state'];mode=case['initial']['mode']
        assert fixture['step']==0  # Every natural parent starts at a new rule.
        row=fixture['row'];proof=reports[row['handler_file']]['recognition']
        try:check_step(case,row,mode,state,memory,env,proof,raw,pe,Counter())
        except AssertionError:
            audits.append({k:v for k,v in fixture.items() if k!='row'})
        else:raise AssertionError('Corrupted output accepted '+fixture['mutation'])
    return audits


def audit_read_stops(cases,raw,pe):
    """One positive bounded DWORD read and two explicit missing-data stops."""
    c=next(c for c in cases if c['steps'][0]['named_operation']=='saved_read32')
    saved=c['initial']['state']['saved_cursor_offset_from_S']
    pointer=WordTraceMemory.from_dump('saved_stack_base',c['initial']['memory']).get(saved,8)
    assert pointer is not None and term(pointer)['op']=='address'
    target=term(pointer)['offset_bytes'];fixtures=[]
    for label,missing,reason in [('read32-one-event',None,'projection_event_bound'),
        ('read32-missing-pointer',(saved,8),'dword_saved_address_not_proved'),
        ('read32-missing-value',(target,4),'dword_saved_value_bytes_unknown')]:
        memory=deepcopy(c['initial']['memory'])
        if missing:
            start,width=missing
            for pos,cell in list(memory.items()):
                if int(pos)<start+width and int(pos)+cell['bytes']>start:memory.pop(pos)
            assert WordTraceMemory.from_dump('saved_stack_base',memory).get(start,width) is None
        fixtures.append((label,memory,reason))
    def prepare(_prior,_raw,_pe,_out):
        return [{'id':'synthetic-'+label,'parent_file':c['initial']['parent_file'],
            'parent_sha256':c['initial']['parent_sha256'],'mode':c['initial']['mode'],
            'state':deepcopy(c['initial']['state']),'memory':deepcopy(memory),
            'symbol_definitions':deepcopy(c['initial']['symbol_definitions']),
            'source_switch':None,'condition':deepcopy(c['condition']),
            'refinement_audit':{'synthetic_only':True,'expected_stop':reason}}
            for label,memory,reason in fixtures]
    from loader_init_probe import HELPERS
    folder=ROOT/'artifacts/game-research/core-loader-init-read-fixtures'
    engine.run_stage('phase40_read_controls','core-loader-logic',folder.name,
        model.recognize_following,model.recipe_specs(),HELPERS,1,prepare)
    summary=read(folder/'summary.json');outputs=[folder/'summary.json'];audits=[]
    assert len(summary['cases'])==3
    for meta,(label,memory,reason) in zip(summary['cases'],fixtures):
        case=read(ROOT/meta['path']);outputs.append(ROOT/meta['path'])
        assert sha(ROOT/meta['path'])==meta['sha256'] and case['id']=='synthetic-'+label
        initial=case['initial'];assert initial['memory']==memory
        assert initial['state']==c['initial']['state'] and initial['mode']==c['initial']['mode']
        assert initial['parent_file']==c['initial']['parent_file'] and initial['parent_sha256']==c['initial']['parent_sha256']
        assert initial['condition']==c['condition'] and initial['source_switch'] is None
        assert initial['symbol_definitions']==c['initial']['symbol_definitions']
        assert initial['refinement_audit']=={'synthetic_only':True,'expected_stop':reason}
        assert (case['S_mod16']+initial['state']['frame_offset_from_S'])%16==0
        assert case['frontier']['reason']==reason and case['mode']==case['frontier']['mode']==initial['mode']
        assert case['symbol_definitions']==initial['symbol_definitions'] and not case['source_handoffs']
        check_schema(case,1)
        if reason=='projection_event_bound':
            assert len(case['events'])==len(case['steps'])==1
            row=case['steps'][0];path=ROOT/row['handler_file'];h=read(path);outputs.append(path)
            assert sha(path)==row['handler_sha256'] and h['recognition']['supported']
            parent=read(ROOT/initial['parent_file']);aliases={'alias_known_byte_counts':Counter()}
            for sample in range(16):
                env,alias=load_partition_environment(parent,case['constraints']['reason'],sample,parent['symbol_definitions'],aliases,case['condition'].get('v_split'))
                assert alias['accepted'];shadow=flatten(initial['memory'],env)
                state,mode=check_step(case,row,initial['mode'],initial['state'],shadow,env,h['recognition'],raw,pe,Counter())
                assert state==case['frontier']['state'] and mode==case['mode'] and flatten(case['final_memory'],env)==shadow
        else:
            assert not case['steps'] and not case['events']
            assert case['frontier']['state']==initial['state'] and case['final_memory']==initial['memory']
            outputs.append(ROOT/case['frontier']['handler_file'])
        audits.append({'id':case['id'],'synthetic_only':True,'events':len(case['events']),'reason':reason,
            'failed_candidate_did_not_commit':reason!='projection_event_bound'})
    return audits,outputs


def audit_geometry_stops(cases):
    fixtures=[]
    for kind,delta in [('init_rsi_saved_cursor_push_v1',-8),('init_r10_nand32_v1',-4)]:
        c=next(c for c in cases if any(r['recipe']==kind for r in c['steps']))
        memory=WordTraceMemory.from_dump('saved_stack_base',c['initial']['memory'])
        for row in c['steps']:
            if row['recipe']==kind:break
            for effect in row['effects']:memory.store(effect['offset_from_S'],effect['bytes'],deepcopy(effect['value']))
        state=deepcopy(row['input_state']);old=state['saved_cursor_offset_from_S']
        state['saved_cursor_offset_from_S']=state['frame_offset_from_S']+320-delta
        if kind=='init_r10_nand32_v1':
            values=[deepcopy(memory.get(old+j,4)) for j in (0,4)]
            assert all(v is not None for v in values)
            for j,value in zip((0,4),values):memory.store(state['saved_cursor_offset_from_S']+j,4,value)
        fixtures.append((kind,c,row['input_mode'],state,memory.dump()))
    def prepare(_prior,_raw,_pe,_out):
        return [{'id':'synthetic-'+kind+'-equal','parent_file':c['initial']['parent_file'],
            'parent_sha256':c['initial']['parent_sha256'],'mode':mode,'state':deepcopy(state),'memory':deepcopy(memory),
            'symbol_definitions':deepcopy(c['symbol_definitions']),'source_switch':None,
            'condition':deepcopy(c['condition']),'refinement_audit':{'synthetic_only':True,'geometry_equal':True}}
            for kind,c,mode,state,memory in fixtures]
    from loader_init_probe import HELPERS
    folder=ROOT/'artifacts/game-research/core-loader-init-geometry-fixtures'
    engine.run_stage('phase40_geometry_controls','core-loader-logic',folder.name,
        model.recognize_following,model.recipe_specs(),HELPERS,1,prepare)
    summary=read(folder/'summary.json');outputs=[folder/'summary.json'];audits=[]
    assert len(summary['cases'])==2
    for meta,(kind,c,mode,state,memory) in zip(summary['cases'],fixtures):
        case=read(ROOT/meta['path']);outputs.append(ROOT/meta['path'])
        assert sha(ROOT/meta['path'])==meta['sha256'];initial=case['initial']
        assert case['id']=='synthetic-'+kind+'-equal'
        assert initial['state']==state and initial['memory']==memory and initial['mode']==mode
        assert initial['symbol_definitions']==c['symbol_definitions'] and initial['condition']==c['condition']
        assert initial['source_switch'] is None and initial['refinement_audit']=={'synthetic_only':True,'geometry_equal':True}
        assert initial['parent_file']==c['initial']['parent_file'] and initial['parent_sha256']==c['initial']['parent_sha256']
        assert (case['S_mod16']+state['frame_offset_from_S'])%16==0
        assert not case['steps'] and not case['events'] and not case['source_handoffs']
        assert case['frontier']['reason']=='stage_frame_repair_not_reviewed' and case['frontier']['state']==state
        assert case['mode']==case['frontier']['mode']==mode and case['final_memory']==memory
        assert case['symbol_definitions']==initial['symbol_definitions']
        condition=case['frontier']['uncommitted_candidate']['condition']
        assert condition['difference_bytes']==0 and condition['ZF']==1 and condition['JA_taken'] is False
        outputs.append(ROOT/case['frontier']['handler_file'])
        audits.append({'id':case['id'],'synthetic_only':True,'events':0,'aligned_frame':True,
            'geometry_difference':0,'state_mode_memory_definitions_unchanged':True})
    return audits,outputs


def audit_new_shapes(reports):
    shapes={'init_rsi_add64_v1':(42,42,8,0),
        'init_r10_saved_read32_v1':(40,40,4,4),
        'init_rsi_saved_cursor_push_v1':(78,39,8,-8),
        'init_r10_nand32_v1':(88,54,4,-4)}
    audits=[]
    for kind,(graph_n,selected_n,width,adjust) in shapes.items():
        h=next(h for h in reports.values() if h['recognition'].get('recipe')==kind)
        p=h['recognition'];g=h['graph'];blocks={b['rva']:b for b in g['blocks']}
        rows=[r for name in p['selected_candidate_block_rvas'] for r in blocks[name]['instructions']]
        assert sum(len(b['instructions']) for b in g['blocks'])==graph_n and len(rows)==selected_n
        assert (p['operand_bytes'],p['value_bytes'],p['saved_adjust_bytes'])==(0,width,adjust)
        points=p['checkpoints']
        if kind=='init_rsi_add64_v1':
            assert points['scratch_SP_copy']['instruction']['bytes']=='480fbfd4'
            assert points['undefined_shld']['instruction']['bytes']=='66440fa4ea34'
            assert points['word_load']['instruction']['bytes']=='8b16'
            order=[points[n]['index'] for n in ('value_add','result_store','flags_save','scratch_SP_copy','undefined_shld','word_load')]
            assert order==sorted(order)
            assert 0x34&31==20 and 20>16
        elif kind=='init_r10_saved_read32_v1':
            assert points['indirect_load']['instruction']['bytes']=='368b29'
            assert points['result_store']['instruction']['bytes']=='418929'
            assert points['word_load']['instruction']['bytes']=='418b0a'
            order=[points[n]['index'] for n in ('address_load','indirect_load','address_scratch_xadd','result_store','address_scratch_sal','word_load')]
            assert order==sorted(order) and points['indirect_load']['index']+1==points['address_scratch_xadd']['index']
            assert points['address_scratch_sal']['index']+1==points['word_load']['index']
            assert not p['retained_flags_spans'] and not p['conditional_candidates']
        elif kind=='init_r10_nand32_v1':
            assert points['left_load']['instruction']['bytes']=='458b01'
            assert points['right_load']['instruction']['bytes']=='418b7104'
            assert points['result_store']['instruction']['bytes']=='45894108'
        else:
            assert p['requires_taken_branch_proof'] and not p['repair_profile']['supported']
        audits.append({'recipe':kind,'graph_instructions':graph_n,'selected_instructions':selected_n,
            'value_bytes':width,'saved_adjust_bytes':adjust,'typed_checkpoints_verified':True})
    return audits


def audit_pointer_uses(cases,pe):
    """Distinguish a load-delta expression from actual indirect memory use."""
    image_rva=0x0f6de625;preferred=0x18f6de625
    assert preferred-int(pe['image_base'],16)==image_rva
    sections=[s for s in pe['sections'] if s['rva']<=image_rva<s['rva']+s['virtual_size']]
    assert len(sections)==1 and sections[0]['name']=='.vmp0' and sections[0]['raw_size']==0
    assert independent_offset(pe,image_rva,8) is None
    expected={'op':'add','args':[{'op':'const','hex':hex(preferred)},
        {'op':'opaque','symbol':'DIR64_load_delta'}]}
    records=[]
    for c in cases:
        indirect=[r for row in c['steps'] for r in row['value_reads'] if r['purpose']=='indirect_address']
        assert all(term(r['value']).get('op')=='address' and term(r['value']).get('base')=='saved_stack_base' for r in indirect)
        if c['initial']['mode']=='rsi_reverse':
            row=c['steps'][0];assert row['recipe']=='init_rsi_add64_v1'
            assert term(row['value_reads'][0]['value'])=={'op':'opaque','symbol':'DIR64_load_delta'}
            assert term(row['value_reads'][1]['value'])=={'op':'const','hex':hex(preferred)}
            assert term(row['effects'][0]['value'])==expected
            use=c['steps'][2];assert use['named_operation']=='transport' and use['value_bytes']==8
            assert term(use['value_reads'][0]['value'])==term(use['effects'][0]['value'])==expected
            assert use['effects'][0]['offset_from_S']==row['input_state']['frame_offset_from_S']+192
            assert not indirect
            records.append({'id':c['id'],'add_step':0,'preferred_value_hex':hex(preferred),'equivalent_expression':'B+0x0f6de625',
                'B_definition':'0x180000000+DIR64_load_delta','rva_hex':hex(image_rva),'section':sections[0]['name'],
                'target_has_file_bytes':False,'transport_step':2,'transport_destination_from_S':use['effects'][0]['offset_from_S'],
                'indirect_image_use_observed_in_projection':False})
        else:
            assert c['steps'][0]['recipe']=='init_r10_saved_read32_v1'
            assert c['steps'][1]['recipe']=='init_r10_nand32_v1'
            assert term(c['steps'][1]['effects'][0]['value'])=={'op':'const','hex':'0xf7038d0'}
            memory=WordTraceMemory.from_dump('saved_stack_base',c['initial']['memory'])
            for row in c['steps'][:6]:
                for effect in row['effects']:memory.store(effect['offset_from_S'],effect['bytes'],deepcopy(effect['value']))
            frame=c['initial']['state']['frame_offset_from_S']
            assert term(memory.get(frame,8))=={'op':'const','hex':'0xf7038d0'}
            records.append({'id':c['id'],'DWORD_read_step':0,'NAND32_step':1,'restored_u32_hex':'0xf7038d0',
                'zero_extended_frame_value_after_step5_hex':'0xf7038d0','strict_S_indirect_uses':len(indirect),
                'indirect_image_use_observed_in_projection':False})
    return {'records':records,'scope':'Current Phase40 natural records only. B+RVA algebra and S-relative indirect accesses are distinct; virtual target bytes are not acquired or zero-filled.'}


def main():
    summary=read(OUT/'summary.json');prior=read(PRIOR/'validation.json')
    assert prior['passed'] and prior['validator_sha256']==sha(TOOLS/'validate_loader_logic.py')
    for path,digest in prior['outputs_sha256'].items():assert sha(ROOT/path)==digest
    for item in summary['helper_hashes']+summary['dependencies']+prior['independent_helpers']:
        assert sha(ROOT/item['path'])==item['sha256']
    assert summary['schema']==2 and summary['registered_fixed_handoff_profiles']==5 and summary['conditional_external_read_instances']==0
    raw=Path(summary['source']['path']).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==summary['source']['sha256']==registry.ORIGINAL_SHA256
    pe,directories=manual_pe(raw);start,length=directories[5];pos=independent_offset(pe,start,length);end=pos+length;relocations={}
    while pos<end:
        page,size=struct.unpack_from('<II',raw,pos);assert size>=8 and size%2==0 and pos+size<=end
        for at in range(pos+8,pos+size,2):
            value=struct.unpack_from('<H',raw,at)[0];relocations[page+(value&4095)]=value>>12
        pos+=size
    assert pos==end
    cases=[read(ROOT/m['path']) for m in summary['cases']]
    domain,domain_outputs=audit_domain(read(OUT/'partition.json'),summary)
    paths=sorted({r['handler_file'] for c in cases for r in c['steps']+c['source_handoffs']}|{c['frontier']['handler_file'] for c in cases})
    decoder=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64);decoder.detail=True
    native={};graph_counts=Counter()
    reports={path:graph_check(ROOT/path,raw,pe,decoder,native,graph_counts) for path in paths}
    counts=Counter();audits=[]
    assert (sum(len(c['steps']) for c in cases),sum(len(c['source_handoffs']) for c in cases),sum(len(c['events']) for c in cases))==(summary['total_conditional_step_instances'],summary['fixed_source_handoff_instances'],summary['ordered_event_instances'])
    for meta,case in zip(summary['cases'],cases):
        assert (meta['projected_steps'],meta['source_handoffs'],meta['ordered_events'],meta['initial_mode'],meta['mode'],meta['frontier'])==(len(case['steps']),len(case['source_handoffs']),len(case['events']),case['initial_mode'],case['mode'],case['frontier'])
        audits.append(verify_case(meta,case,summary,reports,raw,pe,relocations,counts))
    assert (counts['base_sample_attempts'],counts['accepted_mathematical_samples'],counts['alias_incompatible_samples_rejected'])==(48,47,1)
    shape_audits=audit_new_shapes(reports)
    pointer_audit=audit_pointer_uses(cases,pe)
    shapes,schemas,corrupt=audit_negatives(cases,reports,decoder,pe)
    oracle=audit_corrupted_outputs(corrupt,cases,reports,raw,pe)
    read_controls,control_outputs=audit_read_stops(cases,raw,pe)
    geometry_controls,geometry_outputs=audit_geometry_stops(cases)
    formulas=Counter();keys=[0,1,M32,M32+1,1<<63,M64,0x12345678abcdef01]
    words=[0,1,2,0x7fffffff,0x80000000,M32-1,M32,0x12345678,0xaaaaaaaa]
    encountered={row['recipe'] for c in cases for row in c['steps']}
    for kind,spec in model.recipe_specs().items():
        if kind not in encountered:continue
        width=spec['operand_bytes']
        operands=range(256) if width==1 else [0,1,(1<<(8*width-1))-1,1<<(8*width-1),(1<<(8*width))-1] if width else [None]
        for key in keys:
            for operand in operands:
                for word in words:
                    actual=spec['decode'](key,operand,word,0x19800000) if width else spec['decode'](key,word,0x19800000)
                    assert actual==formula(kind,key,operand,word,0x19800000)
                    formulas[kind]+=1
    from loader_init_origin_audit import audit_origin
    origin,origin_paths=audit_origin(raw,pe)
    helpers=[{'path':rel(TOOLS/name),'sha256':sha(TOOLS/name)} for name in (
        'validate_loader_logic.py','validate_loader_stream.py','validate_loader_callbacks.py','validate_core_static.py',
        'validate_flag_flow.py','validate_layout_transports.py','loader_init_origin_audit.py')]
    origin_path=OUT/'origin-audit.json'
    origin_path.write_text(json.dumps(origin,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    outputs=[OUT/'summary.json',OUT/'partition.json',PRIOR/'validation.json',origin_path]+domain_outputs+control_outputs+geometry_outputs+origin_paths
    outputs += [ROOT/path for path in paths]+[ROOT/m['path'] for m in summary['cases']]
    record={'passed':True,'validator_sha256':sha(Path(__file__)),'schema':2,
        'natural_ordinary_steps':summary['total_conditional_step_instances'],
        'natural_handoffs':summary['fixed_source_handoff_instances'],'natural_ordered_events':summary['ordered_event_instances'],
        'distinct_native_addresses':len(native),**graph_counts,**counts,
        'formula_boundary_cases':sum(formulas.values()),'formula_case_counts':dict(formulas),
        'new_shape_audits':shape_audits,'domain_audit':domain,'case_event_audit':audits,
        'shape_negative_fixtures':shapes,'schema_negative_fixtures':schemas,'output_oracle_negative_fixtures':oracle,
        'synthetic_read_controls':read_controls,'synthetic_geometry_stops':geometry_controls,'origin_audit':origin,
        'pointer_use_audit':pointer_audit,
        'independent_helpers':helpers,'outputs_sha256':{rel(path):sha(path) for path in outputs},
        'limits':'Three unchanged natural conditions and seven hash-carried boundaries. Historical origin proof, synthetic controls and natural data effects are separate; no native execution or recovered combat/timing claim.'}
    safe_json(record)
    (OUT/'validation.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in record.items() if type(v) in (str,int,bool)},ensure_ascii=False))


if __name__=='__main__':main()
