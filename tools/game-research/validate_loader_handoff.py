"""Independent original-byte, flags, mixed-width and saved-byte checks for Phase35."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-loader-handoff'
sys.path[:0]=[str(TOOLS),str(TOOLS/'python')]
import capstone as cs
from capstone.x86 import X86_OP_IMM,X86_OP_MEM
from validate_core_static import manual_pe,independent_offset,safe_json
from validate_flag_flow import number,evaluate,flatten,shadow_read,shadow_store,flag_word,random_word
from validate_layout_transports import family_writes
from validate_branch_streams import environment
from validate_mixed_width import sub_flags,opaque_symbols
from validate_loader_masks import formula as old_formula,rdi_reset_formula
from validate_stack_values import independent_fold as classic_formula
from validate_add32 import switch_formula
from stack_logic_model import term
import loader_handoff_model as model
import loader_handoff_switch_model as switch_model
import loader_handoff_access_model as access_model
from validate_loader_resume import formula as prior_formula
from context_transport_model import recognize_transport
from stack_value_model import recognize_value
import entry_role_model as entry_model

M32=(1<<32)-1
M64=(1<<64)-1


def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def rel(p):return str(p.relative_to(ROOT)).replace('\\','/')


def rotate(n,bits,count):
    text=f'{n % (1<<bits):0{bits}b}';count%=bits
    return int(text[count:]+text[:count],2)


def result(key,n,target):
    n%=1<<32;signed=struct.unpack('<i',struct.pack('<I',n))[0]
    return {'decoded_offset_u32':n,'signed_offset':signed,'next_target_rva':hex(target+signed),'rolling_key_hex':hex(key^n)}


def swap32(n):
    return struct.unpack('<I',struct.pack('>I',n&M32))[0]


def formula(kind,key,operand,word,target):
    if kind=='handoff_r10_saved_qword_ss_v1':
        return prior_formula('r10_saved_qword_ss_v1',key,operand,word,target)
    if kind=='r10_reverse_saved_cursor_push_v1':
        return classic_formula('saved_cursor_push_v1',key,operand,word,target)
    return prior_formula(kind,key,operand,word,target)


def source_formula(kind,preferred,word):
    n=word^(preferred&M32)
    if kind=='handoff_reverse_to_r10_forward_v1':
        n=rotate(((0x7b12712e-swap32(n))&M32)^0x4ff36434,32,29);anchor=0x198af5a0
    elif kind=='handoff_reverse_to_rdi_reverse_v1':
        n=(swap32(n)-0x64d001b3)&M32;n=rotate(n,32,31);n=(~n-1)&M32;anchor=0x198dbc10
    else:raise AssertionError(kind)
    return {'normalized_key_hex':hex(preferred),**result(preferred,n,anchor)}


def load_partition_environment(parent,reason,sample,definitions,counters,partition=None):
    """Sixteen frozen base environments, with conditional unknown-byte choices.

    Known saved bytes always win. An alias incompatible with the requested V
    condition rejects the sample; it never causes a byte or U to be rewritten.
    """
    env=environment(int(reason!=1),0,sample)
    env[entry_model.RDX]=(random_word(entry_model.RDX_FREE,env)&0xffffffff00000000)|reason
    env[entry_model.RCX]=env['runtime_image_base']
    reserved=[0,1,M64,1<<63][sample%4];env[entry_model.RESERVED]=reserved;env[entry_model.R8]=reserved
    target=partition['symbol'] if partition else None;done=set();active=set();alias=None
    def resolve(symbol):
        nonlocal alias
        if symbol in done or symbol not in definitions:return
        assert symbol not in active;active.add(symbol)
        definition=definitions[symbol];record=definition['record'];kind=definition['kind']
        if kind=='external_snapshot':
            values=[1,2,M64,M64-1,1<<63,M32,1<<32,1<<16];offsets=[-600,-500,-88,-80,68,72,79,88]
            env[symbol]=0 if parent['condition']['predicate_bit']==1 else values[sample] if sample<8 else env['S']+offsets[sample-8]-0x118
        elif kind in ('logical_flags','logical_flags32'):
            for dep in opaque_symbols(record['result_term']):resolve(dep)
            flag_word(record,'logical',0,0,evaluate(record['result_term'],env),32 if kind.endswith('32') else 64,env)
        elif kind=='shift_flags':
            projection=definition['projection']
            for dep in opaque_symbols(projection['normalized_source']):resolve(dep)
            a=evaluate(projection['normalized_source'],env);b=projection['effective_count']
            flag_word(record,'shr',a,b,a>>b,64,env)
        elif kind=='arithmetic_flags':
            d=record['arithmetic_definition']
            for dep in opaque_symbols(d):resolve(dep)
            sub_flags(record,evaluate(d['left_term'],env),evaluate(d['right_term'],env),env)
        elif kind in ('addition_flags','addition_flags32'):
            for dep in opaque_symbols(definition['operand_terms']):resolve(dep)
            a,b=[evaluate(t,env) for t in definition['operand_terms']];bits=definition['bits']
            flag_word(record,'add',a,b,(a+b)%(1<<bits),bits,env)
        elif kind=='conditional_dword_read':
            for dep in opaque_symbols(term(record['address_value'])):resolve(dep)
            for cell in record['known_stack_before_read'].values():
                for dep in opaque_symbols(term(cell['value'])):resolve(dep)
            snapshot=flatten(record['known_stack_before_read'],env);pointer=number(record['address_value'],env)-env['S']
            fallback=[0,1,M32,M32-1,1<<31,0x55555555,0xaaaaaaaa,0x12345678][sample] if sample<8 else random_word(symbol,env)&M32
            if symbol==target:
                if partition['operator']=='eq':fallback=1
                else:
                    assert partition['operator']=='ne'
                    fallback=[0,2,M32,M32-1,1<<31,0x55555555,0xaaaaaaaa,0x12345678][sample%8]
            known=[pointer+j in snapshot for j in range(4)]
            parts=[snapshot[pointer+j] if known[j] else (fallback>>(8*j))&255 for j in range(4)]
            env[symbol]=int.from_bytes(bytes(parts),'little')
            assert number(record['value'],env)==env[symbol]
            counters['alias_known_byte_counts'][sum(known)]+=1
            if symbol==target:
                alias={'base_sample':sample,'known_bytes':sum(known),'known_byte_mask':known,'read_offset_from_S_hex':hex(pointer),
                       'mathematical_V_hex':hex(env[symbol]),'unknown_byte_fallback_hex':hex(fallback)}
        else:raise AssertionError('Unreviewed definition '+kind)
        active.remove(symbol);done.add(symbol)
    for symbol in definitions:resolve(symbol)
    if partition:
        assert alias is not None and partition['value_u32']==1
        accepted=((env[target]==1)==(partition['operator']=='eq'))
        alias['accepted']=accepted;alias['operator']=partition['operator']
        if not accepted:assert alias['known_bytes']>0
        return env,alias
    return env,{'base_sample':sample,'accepted':True,'partition':'unforked'}


def only(items):
    assert len(items)==1,len(items)
    return items[0]


def constant(value):return {'op':'const','hex':hex(value)}
def opaque(symbol):return {'op':'opaque','symbol':symbol}


def masked_flags(value):
    """Extract two disjoint literal masks without using the engine normalizer."""
    if value.get('op')!='or':return None
    parts={}
    for arg in value['args']:
        if arg.get('op')!='and' or len(arg['args'])!=2:return None
        literals=[v for v in arg['args'] if v.get('op')=='const']
        symbols=[v for v in arg['args'] if v.get('op')=='opaque']
        if len(literals)!=1 or len(symbols)!=1:return None
        parts[int(literals[0]['hex'],16)]=symbols[0]['symbol']
    return parts if set(parts)=={0x815,M64^0x815} else None


def replace_predicate(node,pattern,replacement):
    """Substitute one exact bit node and independently fold literal arithmetic."""
    if node==pattern:return deepcopy(replacement),1
    if isinstance(node,list):
        parts=[replace_predicate(x,pattern,replacement) for x in node]
        return [x[0] for x in parts],sum(x[1] for x in parts)
    if not isinstance(node,dict):return node,0
    changed={};count=0
    for key,value in node.items():
        changed[key],n=replace_predicate(value,pattern,replacement);count+=n
    if not count or 'op' not in changed:return changed,count
    op=changed['op'];arg=changed.get('arg');args=changed.get('args',[])
    if op=='not' and arg.get('op')=='const':return constant(~int(arg['hex'],16)&M64),count
    if op=='extract' and arg.get('op')=='const':return constant((int(arg['hex'],16)>>changed['lsb'])&((1<<changed['bits'])-1)),count
    if op in ('add','and','or'):
        assert len(args)==2
        a,b=args
        if a.get('op')==b.get('op')=='const':
            x,y=int(a['hex'],16),int(b['hex'],16)
            return constant(((x+y) if op=='add' else (x&y) if op=='and' else (x|y))&M64),count
        for fixed,other in ((a,b),(b,a)):
            if fixed.get('op')!='const':continue
            x=int(fixed['hex'],16)
            if (op in ('add','or') and x==0) or (op=='and' and x==M64):return other,count
            if (op=='and' and x==0) or (op=='or' and x==M64):return fixed,count
    return changed,count


def check_refinement(parent,c):
    assert c['id']==parent['id'] and c['condition']==parent['condition']
    assert c['initial']['refinement_audit']=={'new_predicate_replacements':0,'loader_bindings_inherited':True,
        'V_read_before_stack_aliases_preserved':True,'V_partition_inherited':True}
    return deepcopy(parent['final_memory']),None


def domain_audit(manifest,cases):
    parent_summary=read(ROOT/'artifacts/game-research/core-loader-resume/summary.json')
    parents={m['id']:m for m in parent_summary['cases']};assert len(parents)==8
    previous_path=ROOT/manifest['prior_partition_file']
    assert sha(previous_path)==manifest['prior_partition_sha256']
    previous=read(previous_path)
    assert (manifest['parent_active_cases'],manifest['active_partitions'],manifest['carried_return_partitions'],manifest['source_switch_instances'],manifest['source_switch_profiles'])==(8,8,2,6,2)
    assert manifest['carried_returns']==previous['carried_returns']
    assert len(cases)==8 and len({c['id'] for c in cases})==8
    groups=manifest['groups'];assert len(groups)==8 and {g['parent_id'] for g in groups}==set(parents)
    active={c['id']:c for c in cases};assert set(active)==set(parents)
    output=[]
    for g in groups:
        meta=parents[g['parent_id']];parent=read(ROOT/meta['path']);c=active[parent['id']]
        assert (g['parent_file'],g['parent_sha256'])==(meta['path'],meta['sha256']) and sha(ROOT/meta['path'])==meta['sha256']
        assert g['partitions']==[parent['id']]
        assert g['kind']==('fixed_layout_handoff' if parent['mode']=='reverse' else 'unchanged_layout')
        assert c['condition']==parent['condition'] and c['constraints']==parent['constraints']
        output.append({'parent_id':parent['id'],'kind':g['kind'],'partitions':g['partitions'],'parent_sha256':meta['sha256']})
    for row in manifest['carried_returns']:
        assert row['id'] not in active and row['additional_named_steps']==0 and row['return_target_observed'] is False
        assert sha(ROOT/row['parent_file'])==row['parent_sha256'] and sha(ROOT/row['return_report_file'])==row['return_report_sha256']
        report=only([r for r in read(ROOT/row['return_report_file'])['reports'] if r['id']==row['id']])
        parent=read(ROOT/row['parent_file'])
        assert report['case_sha256']==row['parent_sha256'] and report['proof']['supported']
        assert row['state']==parent['frontier']['state'] and row['condition']==parent['condition'] and row['constraints']==parent['constraints']
    return {'parent_active_cases':8,'active_partitions':8,'carried_returns':2,'domain_partitions':10,
        'new_predicate_refinements':0,'frozen_V_conditions_and_definitions_inherited':True,'groups':output,
        'carried_returns_not_counted_as_steps':True}


def source_contract(kind):
    forward=kind=='handoff_reverse_to_r10_forward_v1'
    assert forward or kind=='handoff_reverse_to_rdi_reverse_v1'
    return {'recipe':kind,'input_mode':'reverse','mode':'r10_forward' if forward else 'rdi_reverse',
            'source_register':'r10' if forward else 'rdi','saved_cursor_register':'r9' if forward else 'r8',
            'input_saved_cursor_register':'r8','key_register':'r11','target_register':'rdi' if forward else 'r9',
            'dispatch_form':'push_rdi_ret' if forward else 'jmp_r9','native_residual_kind':'target_pointer' if forward else 'updated_key',
            'anchor_rva':'0x198af5a0' if forward else '0x198dbc10','delta_field_rva':'0x198af591' if forward else '0x198dbbf3',
            'delta_field_file_offset':'0x74be991' if forward else '0x74eaff3',
            'source_direction':'forward' if forward else 'reverse','source_read_bias':0 if forward else -4,
            'source_advance_after_read':4 if forward else 0,'saved_advance_bytes':8,
            'dispatch_stack_net_bytes':0,'native_residual_offset_from_F':-8,'relocation_type':10,'relocation_raw_hex':'00'*8}


def source_projection(c,parent,refined,env,reports,pe,raw,relocations):
    record=c['initial']['source_switch'];old=parent['frontier']['state'];memory=flatten(refined,env)
    if record is None:
        assert parent['mode']==c['mode'] and parent['mode'] in ('r10_forward','r10_reverse') and c['initial']['state']==old
        assert c['initial']['memory']==parent['final_memory']
        return memory,None
    assert record['input_state']==old and record['parent_mode']==parent['mode']
    h=reports[record['handler_file']];p=h['recognition'];contract=source_contract(p['recipe'])
    assert sha(ROOT/record['handler_file'])==record['handler_sha256'] and h['root_rva']==old['handler_rva']
    assert {k:p[k] for k in contract}==contract
    assert parent['mode']==contract['input_mode'] and c['mode']==contract['mode']
    saved,F=old['saved_cursor_offset_from_S'],old['frame_offset_from_S']
    pointer=shadow_read(memory,saved,8);preferred=(pointer-random_word('DIR64_load_delta',env))&M64
    assert record['pointer_offset_from_S']==saved and number(record['pointer_value'],env)==pointer
    assert preferred==int(record['preferred_pointer_hex'],16)
    assert parent['mode']=='reverse'
    assert preferred==(0x198e7df26 if c['condition']['v_split']['operator']=='eq' else 0x198e7c4de)
    field=int(contract['delta_field_rva'],16);pos=independent_offset(pe,field,8)
    assert relocations[field]==10 and raw[pos:pos+8]==bytes(8)
    assert record['relocation']=={'field_rva':hex(field),'type':10,'raw_hex':'00'*8,'file_offset':hex(pos)}
    rva=preferred-int(pe['image_base'],16)+contract['source_read_bias'];pos=independent_offset(pe,rva,4);encoded=raw[pos:pos+4]
    assert record['source_read']=={'rva':hex(rva),'file_offset':hex(pos),'bytes':4,'raw_hex':encoded.hex()}
    answer={**contract,**source_formula(p['recipe'],preferred,int.from_bytes(encoded,'little')),
            'source_read_preferred_va_hex':hex((preferred+contract['source_read_bias'])&M64),
            'source_cursor_preferred_va_hex':hex((preferred+contract['source_read_bias']+contract['source_advance_after_read'])&M64),
            'source_cursor_rva':hex(rva+contract['source_advance_after_read'])}
    assert record['result']==answer
    assert int(answer['rolling_key_hex'],16)>>32==preferred>>32
    target=(env['runtime_image_base']+int(answer['next_target_rva'],16))&M64
    residual=target if contract['dispatch_form'].endswith('_ret') else int(answer['rolling_key_hex'],16)
    tail=record['native_residual'];before=shadow_read(memory,F-8,8)
    assert (tail['offset_from_S'],tail['bytes'],number(tail['value'],env))==(F-8,8,residual)
    assert (tail['overwritten'] is None and before is None) or tail['overwritten'] is not None and number(tail['overwritten'],env)==before
    assert tail['purpose']==('native_dispatch_residual' if contract['dispatch_form'].endswith('_ret') else 'native_key_residual')
    shadow_store(memory,F-8,8,residual)
    state={'handler_rva':answer['next_target_rva'],'source_cursor_rva':hex(rva+contract['source_advance_after_read']),'rolling_key_hex':answer['rolling_key_hex'],
           'saved_cursor_offset_from_S':saved+8,'frame_offset_from_S':F}
    assert record['output_state']==c['initial']['state']==state
    assert record['next_contract']=={k:contract[k] for k in ('mode','source_register','saved_cursor_register','key_register','target_register','dispatch_form')}
    assert flatten(c['initial']['memory'],env)==memory
    return memory,{'recipe':p['recipe'],'selected_preferred_pointer':hex(preferred),'source_read_rva':hex(rva),'source_word_hex':encoded.hex(),
                   'output_mode':c['mode'],'saved_advance_bytes':8,'native_residual_kind':contract['native_residual_kind'],'output_state':state}




def audit_dead_access(h,local):
    """Independently bound the one undefined data/flags interval to no sink."""
    g,p=h['graph'],h['recognition'];rows=[r for b in g['blocks'] for r in b['instructions']]
    assert len(rows)==39 and sum(len(bytes.fromhex(r['bytes'])) for r in rows)==126
    text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
    assert hashlib.sha256(text.encode()).hexdigest()=='15fefa58788db5f1cc2cbc7b192766f3e2833caa9a3ed0e6fc14d1c9e7449fe9'
    points=p['checkpoints'];i=points['indirect_store']['index']
    expected=[('0x197a9888','498911','mov','qword ptr [r9], rdx'),
              ('0x197a988b','660fca','bswap','dx'),('0x197a988e','0fc0d6','xadd','dh, dl'),
              ('0x197a9891','418b12','mov','edx, dword ptr [r10]'),
              ('0x197a9894','4981c204000000','add','r10, 4')]
    assert [(r['rva'],r['bytes'],r['mnemonic'],r['operands']) for r in rows[i:i+5]]==expected
    assert [points[k]['index'] for k in ('undefined_bswap','undefined_xadd','word_load','word_pointer')]==list(range(i+1,i+5))
    bswap,xadd,load,add=[local[r['rva']] for r in rows[i+1:i+5]]
    assert [xadd.reg_name(o.reg) for o in xadd.operands]==['dh','dl']
    assert not any(o.type==X86_OP_MEM for o in xadd.operands)
    assert not any(xadd.group(group) for group in (cs.CS_GRP_JUMP,cs.CS_GRP_CALL,cs.CS_GRP_RET))
    assert [xadd.reg_name(r) for r in xadd.regs_access()[0]]==['dh','dl']
    assert [xadd.reg_name(r) for r in xadd.regs_access()[1]]==['dh','dl']
    # Pinned Capstone reports BSWAP16 without access metadata and omits XADD
    # flags from regs_access. Raw operands define DX; eflags defines six bits.
    assert bswap.regs_access()==([],[]) and xadd.eflags==0x3f
    assert load.operands[0].size==4 and load.reg_name(load.operands[0].reg)=='edx'
    assert load.reg_name(load.operands[1].mem.base)=='r10' and load.operands[1].mem.index==0
    assert [load.reg_name(r) for r in load.regs_access()[0]]==['r10']
    assert [add.reg_name(r) for r in add.regs_access()[0]]==['r10'] and add.eflags==0x3f
    assert load.eflags==0
    # The stored QWORD predates BSWAP16. Only register XADD lies between it
    # and full EDX load; only that load lies before all arithmetic flag bits
    # are overwritten. No flags save/restore/conditional can consume them.
    record=only(p['undefined_scratch_results'])
    assert record['instruction']==rows[i+1] and record['partial_scratch_use']==rows[i+2]
    assert record['full_rdx_kill']==rows[i+3] and record['stored_qword_precedes_undefined_result']==rows[i]
    assert record['arithmetic_flags_first_full_overwrite']==rows[i+4]
    assert record['decoder_flags_independent_write']==points['word_xor']['instruction']
    assert record['partial_scratch_read_families']==['rdx'] and record['partial_scratch_write_families']==['rdx','rflags']
    assert record['capstone_partial_scratch_regs_access_writes']==['rdx'] and record['capstone_partial_scratch_eflags_mask']=='0x3f'
    assert record['destination_result']=='undefined; never evaluated'
    assert record['no_memory_or_control_sink_before_full_data_kill'] and record['no_flags_read_before_arithmetic_flags_kill']
    instruction=points['indirect_load']['instruction'];ins=local[instruction['rva']];operand=ins.operands[1]
    assert instruction['bytes']=='36498b10' and ins.addr_size==8 and operand.size==8
    assert ins.reg_name(operand.mem.segment)=='ss' and ins.reg_name(operand.mem.base)=='r8' and operand.mem.index==0 and operand.mem.disp==0
    assert p['segment_review']['instruction']==instruction and p['segment_review']['literal_segment_prefix_hex']=='36'
    return {'recipe':p['recipe'],'root_rva':h['root_rva'],'native_instruction_count':39,
        'bswap_rva':rows[i+1]['rva'],'partial_register_use_rva':rows[i+2]['rva'],
        'full_data_kill_rva':rows[i+3]['rva'],'arithmetic_flags_kill_rva':rows[i+4]['rva'],
        'undefined_value_evaluated':False,'data_or_flags_sink_before_kill':False,
        'metadata_boundary':'BSWAP16 empty regs_access; XADD omits flags there but eflags=0x3f.',
        'scope':'One complete fixed raw profile; not a general undefined-value evaluator.'}


def main():
    s=read(OUT/'summary.json')
    for summary in (s,):
        for item in summary['helper_hashes']+summary['dependencies']:assert sha(ROOT/item['path'])==item['sha256'],item['path']
    prior=read(ROOT/'artifacts/game-research/core-loader-resume/validation.json')
    assert prior['passed'] and prior['validator_sha256']==sha(TOOLS/'validate_loader_resume.py')
    for path,digest in prior['outputs_sha256'].items():assert sha(ROOT/path)==digest
    for item in prior['independent_helpers']:assert sha(ROOT/item['path'])==item['sha256']
    raw=Path(s['source']['path']).read_bytes();assert hashlib.sha256(raw).hexdigest()==s['source']['sha256']
    pe,directories=manual_pe(raw);start,length=directories[5];at=independent_offset(pe,start,length);end=at+length;relocations={}
    while at<end:
        page,size=struct.unpack_from('<II',raw,at);assert size>=8 and size%2==0 and at+size<=end
        for offset in range(at+8,at+size,2):
            entry=struct.unpack_from('<H',raw,offset)[0];relocations[page+(entry&4095)]=entry>>12
        at+=size
    assert at==end
    decoder=cs.Cs(cs.CS_ARCH_X86,cs.CS_MODE_64);decoder.detail=True
    cases=[read(ROOT/m['path']) for m in s['cases']]
    # The eight active V partitions and two carried returns will be checked
    # against the published prepare/domain manifest rather than guessed IDs.
    manifest=read(OUT/'partition.json');partition_audit=domain_audit(manifest,cases)
    switch_paths={c['initial']['source_switch']['handler_file'] for c in cases if c['initial']['source_switch']}
    paths=sorted({r['handler_file'] for c in cases for r in c['steps']}|{c['frontier']['handler_file'] for c in cases if 'handler_file' in c['frontier']}|switch_paths)
    reports={};native={};edges=spans=flags_spans=adjustments=repair_profiles=switch_native=undefined_scratch=ss_address_checks=sib_address_checks=conditional_undefined=0
    dead_audits=[]
    for path in paths:
        h=read(ROOT/path);reports[path]=h;g=h['graph'];p=h['recognition']
        recognized=switch_model.recognize_switch(g,'reverse') if path in switch_paths else model.recognize_following(g,h['mode'])
        # JSON artifact representation turns the fixed profile's edge tuples
        # into lists; compare every field after that lossless normalization.
        assert json.loads(json.dumps(recognized))==p,path
        local={}
        for b in g['blocks']:
            for index,r in enumerate(b['instructions']):
                code=bytes.fromhex(r['bytes']);rva=int(r['rva'],16);pos=independent_offset(pe,rva,len(code))
                assert pos is not None and (int(r['file_offset'],16),raw[pos:pos+len(code)])==(pos,code)
                ins=list(decoder.disasm(code,rva));assert len(ins)==1 and (ins[0].mnemonic,ins[0].op_str,ins[0].size)==(r['mnemonic'],r['operands'],len(code))
                if index+1<len(b['instructions']):
                    assert not ins[0].group(cs.CS_GRP_JUMP) and not ins[0].group(cs.CS_GRP_RET)
                    assert not ins[0].mnemonic.startswith('loop') and ins[0].mnemonic not in ('iret','iretd','iretq')
                assert int(r['va'],16)==int(pe['image_base'],16)+rva
                assert r['rva'] not in native or native[r['rva']]==r
                native[r['rva']]=r;local[r['rva']]=ins[0]
        for e in g['edges']:
            ins=local[e['from']];assert ins.group(cs.CS_GRP_JUMP) and ins.operands[0].type==X86_OP_IMM
            assert int(e['to'],16)==(ins.address+ins.size if e['kind']=='conditional_fallthrough' else ins.operands[0].imm);edges+=1
        if not p['supported']:continue
        if p['recipe'].startswith('r10_reverse_'):
            legacy=p['recipe'].removeprefix('r10_reverse_')
            expected_proof=recognize_transport(g) if legacy=='context_qword_transport_v1' else recognize_value(g,legacy)
            assert expected_proof==p['legacy_proof'] and expected_proof['supported']
            assert p['legacy_recipe']==legacy and p['mode']=='r10_reverse'
            assert {k:p[k] for k in ('source_register','saved_cursor_register','key_register','target_register')}=={'source_register':'r10','saved_cursor_register':'r9','key_register':'rdi','target_register':'rsi'}
            for preserved in ('checkpoints','live_register_guards','memory_operands','dispatch_form'):
                assert p[preserved]==expected_proof[preserved]
        if path in switch_paths:
            rows=[r for b in g['blocks'] for r in b['instructions']]
            text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
            expected=(48,'b2c27609b51fe9eadb91e90b74e85946c26ba8a75d9c45a69835ad6af92e43a9') if p['recipe']=='handoff_reverse_to_r10_forward_v1' else (47,'c38b6a629d662b1825676a09e24e8d2410095fa913d6ee5baf4cb362381660ce')
            assert (len(rows),hashlib.sha256(text.encode()).hexdigest())==expected
            contract=source_contract(p['recipe']);assert {k:p[k] for k in contract}==contract
            assert not any(r['mnemonic'] in ('pushfq','popfq') for r in rows)
            for kill in p['scratch_kills']:
                by_rva={r['rva']:i for i,r in enumerate(rows)}
                scratch=kill.get('last_scratch_rva',kill.get('scratch_rva'));full=kill['full_kill_rva']
                assert by_rva[scratch]<by_rva[full]
                ins=local[full];assert ins.mnemonic in ('mov','movabs','lea','pop') and ins.operands[0].size in (4,8)
                assert kill['family'] in family_writes(ins)
            switch_native+=len(rows)
        if p['recipe'] in ('r10_source_reset_v1','rdi_mask_source_reset_v1'):
            rows=[r for b in g['blocks'] for r in b['instructions']]
            text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
            expected=(48,'461c9ad86b00f1e847ab7fcc6d174feb931f4e04f4ada780a7aa5d6f95850694') if p['recipe']=='r10_source_reset_v1' else (47,'bece5b5896b0e4bc48cd446236b45d98254294a049ed714445de52be47e52253')
            assert (len(rows),hashlib.sha256(text.encode()).hexdigest())==expected
            if p['recipe']=='rdi_mask_source_reset_v1':
                assert (p['delta_field_rva'],p['anchor_rva'],p['source_read_bias'],p['source_advance_after_read'],p['saved_advance_bytes'],p['dispatch_form'])==('0x198dbbf3','0x198dbc10',-4,0,8,'jmp_r9')
                assert {k:p[k] for k in ('mode','source_register','saved_cursor_register','key_register','target_register')}=={'mode':'rdi_reverse','source_register':'rdi','saved_cursor_register':'r8','key_register':'r11','target_register':'r9'}
                by_rva={r['rva']:r for r in rows}
                for address,code,mnemonic,operands in [('0x1986184e','498b00','mov','rax, qword ptr [r8]'),('0x19861858','4981c008000000','add','r8, 8'),('0x19861867','488bf8','mov','rdi, rax'),('0x198dbbe8','4c8bdf','mov','r11, rdi'),('0x198dbbef','6699','cwd',''),('0x198dbbf1','48ba0000000000000000','movabs','rdx, 0'),('0x198dbc02','4c2bda','sub','r11, rdx'),('0x198dbc10','4c8d0df9ffffff','lea','r9, [rip - 7]'),('0x198dbc1e','4881ef04000000','sub','rdi, 4'),('0x198dbc28','8b0f','mov','ecx, dword ptr [rdi]')]:
                    instruction=by_rva[address];assert (instruction['bytes'],instruction['mnemonic'],instruction['operands'])==(code,mnemonic,operands)
            pos=independent_offset(pe,int(p['delta_field_rva'],16),8);assert raw[pos:pos+8]==bytes(8) and relocations[int(p['delta_field_rva'],16)]==10
            switch_native+=len(rows);continue
        blocks={b['rva']:b for b in g['blocks']};rows=[r for name in p['selected_candidate_block_rvas'] for r in blocks[name]['instructions']]
        if p['recipe']=='handoff_r10_saved_qword_ss_v1':
            dead_audits.append(audit_dead_access(h,local));undefined_scratch+=1;ss_address_checks+=1
        for point in p['checkpoints'].values():assert rows[point['index']]==point['instruction']
        for guard in p['live_register_guards']:
            assert [r['rva'] for r in rows[slice(*guard['span'])] if guard['family'] in family_writes(local[r['rva']])]==guard['writes'];spans+=1
        for span in p['retained_flags_spans']:
            a,b=[p['checkpoints'][span[k]]['index'] for k in ('from','to')]
            assert not any(family_writes(local[r['rva']])&{'rflags','eflags'} for r in rows[a+1:b]);flags_spans+=1
        for change in p['register_effect_adjustments']:
            ins=local[change['rva']]
            assert family_writes(ins)=={'rdx'} and change['capstone_writes']==[ins.reg_name(n) for n in ins.regs_access()[1]]
            adjustments+=1
        if p.get('repair_profile',{}).get('supported'):
            q=p['repair_profile'];repair_rows=[r for name in q['block_rvas'] for r in blocks[name]['instructions']]
            text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in repair_rows)
            expected=(36,'39538feca651dd2582ac51faa39ed5b86f479933239c2874b582e0c4d55a9234') if q['kind']=='literal_r10_target_frame_repair_v1' else (34,'bbe94bbd25cc6e97cde628a5df61c68f7cc1e61a9dec5ccc11214ed8cbebef28') if q['kind']=='literal_reverse_key_frame_repair_v1' else (29,'1907b29a27f7bfb9ed908efd0c5bd8a7c395f557a2fbaac7c699e0a599dc6937')
            assert (len(repair_rows),hashlib.sha256(text.encode()).hexdigest())==expected;repair_profiles+=1
        for dependency in p.get('reused_decoder_dependencies',[]):
            assert sha(ROOT/dependency['path'])==dependency['sha256']
        if p['recipe']=='r10_mask_nand64_flags_v1':
            by_rva={r['rva']:index for index,r in enumerate(rows)}
            expected=[r for r in rows if r['mnemonic'] in ('bsf','bsr')]
            records=p['conditional_undefined_scratch_results']
            assert [r['instruction'] for r in records]==expected
            for record in records:
                ins=record['instruction'];index=by_rva[ins['rva']]
                assert (ins['bytes'],ins['mnemonic'],ins['operands'])==('4d0fbcdd','bsf','r11, r13')
                assert p['checkpoints']['key_save']['index']<index<p['checkpoints']['key_restore']['index']
                assert record['full_overwrite']==p['checkpoints']['key_restore']['instruction']
                assert record['full_overwrite']['bytes']=='415b'
                assert record['undefined_when']=='r13 == 0' and record['destination_result']=='not evaluated'
                conditional_undefined+=1
        if p['recipe']=='rdi_saved_qword_pushret_v1':
            instruction=p['checkpoints']['indirect_load']['instruction'];ins=local[instruction['rva']]
            assert instruction['bytes']=='488b5c2500' and ins.addr_size==8
            operand=ins.operands[1];assert operand.type==X86_OP_MEM and operand.size==8
            assert ins.reg_name(operand.mem.base)=='rbp' and ins.reg_name(operand.mem.index)=='riz' and operand.mem.disp==0
            encoding=p['literal_address_encoding'];assert encoding['instruction']==instruction
            assert {k:encoding[k] for k in ('REX_W','REX_X','mod','sib_scale','sib_index','sib_base','disp8','address_bits','operand_bits')}=={'REX_W':1,'REX_X':0,'mod':1,'sib_scale':0,'sib_index':4,'sib_base':5,'disp8':0,'address_bits':64,'operand_bits':64}
            sib_address_checks+=1
        if p['recipe']=='r10_saved_qword_write_ss_v1':
            instruction=p['checkpoints']['indirect_store']['instruction'];ins=local[instruction['rva']]
            assert instruction['bytes']=='3648892e' and ins.addr_size==8
            operand=ins.operands[0];assert operand.type==X86_OP_MEM and operand.size==8
            assert ins.reg_name(operand.mem.segment)=='ss' and ins.reg_name(operand.mem.base)=='rsi' and operand.mem.index==0 and operand.mem.disp==0
            assert ins.reg_name(ins.operands[1].reg)=='rbp'
            assert p['segment_review']['instruction']==instruction and p['saved_adjust_bytes']==16
            ss_address_checks+=1
        if p['recipe']=='reverse_shr64_bytecount_v1':
            records=p['undefined_scratch_results'];assert len(records)==1
            record=records[0];index=only([i for i,r in enumerate(rows) if r==record['instruction']])
            expected=[('66410fca','bswap','r10w'),('41d2ea','shr','r10b, cl'),('4981e806000000','sub','r8, 6'),('48d3ee','shr','rsi, cl'),('4c63d6','movsxd','r10, esi')]
            assert [(r['bytes'],r['mnemonic'],r['operands']) for r in rows[index:index+5]]==expected
            assert record['partial_scratch_use']==rows[index+1] and record['full_r10_kill']==rows[index+4]
            assert record['final_decoder_r10d_load']==p['checkpoints']['word_load']['instruction']
            assert p['checkpoints']['count_load']['index']<index and p['checkpoints']['value_shift']['index']==index+3
            assert index+4<p['checkpoints']['word_load']['index']
            assert not family_writes(local[record['instruction']['rva']])&{'rflags','eflags'}
            undefined_scratch+=1
        if p['recipe']=='r10_nor64_flags_v1':
            by_rva={r['rva']:index for index,r in enumerate(rows)}
            expected=[r for r in rows if local[r['rva']].mnemonic=='bswap' and local[r['rva']].operands[0].size==2]
            assert [record['instruction'] for record in p['undefined_scratch_results']]==expected
            for record in p['undefined_scratch_results']:
                instruction=record['instruction'];index=by_rva[instruction['rva']]
                assert (instruction['bytes'],instruction['mnemonic'],instruction['operands'])==('660fcd','bswap','bp')
                assert rows[index+1]==record['immediate_full_rbp_kill']
                assert (rows[index+1]['bytes'],rows[index+1]['mnemonic'],rows[index+1]['operands'])==('4863eb','movsxd','rbp, ebx')
                assert record['final_decoder_ebp_load']==p['checkpoints']['word_load']['instruction']
                assert p['checkpoints']['value_logic']['index']<index<p['checkpoints']['flags_save']['index']
                assert not family_writes(local[instruction['rva']])&{'rflags','eflags'}
                undefined_scratch+=1
        if p['recipe'] in ('r10_saved_qword_ss_v1','reverse_saved_qword_ss_v1'):
            instruction=p['checkpoints']['indirect_load']['instruction'];ins=local[instruction['rva']]
            code,base=('36498b10','r8') if p['recipe']=='r10_saved_qword_ss_v1' else ('36488b2e','rsi')
            assert instruction['bytes']==code and ins.addr_size==8
            operand=ins.operands[1];assert operand.type==X86_OP_MEM and operand.size==8
            assert ins.reg_name(operand.mem.segment)=='ss' and ins.reg_name(operand.mem.base)==base
            assert operand.mem.index==0 and operand.mem.disp==0
            assert p['segment_review']['instruction']==instruction and p['segment_review']['literal_segment_prefix_hex']=='36'
            assert (p['segment_review']['address_bits'],p['segment_review']['operand_bits'])==(64,64)
            ss_address_checks+=1
            if p['recipe']=='r10_saved_qword_ss_v1':
                by_rva={r['rva']:index for index,r in enumerate(rows)}
                expected=[r for r in rows if local[r['rva']].mnemonic=='bswap' and local[r['rva']].operands[0].size==2]
                assert [record['instruction'] for record in p['undefined_scratch_results']]==expected
                for record in p['undefined_scratch_results']:
                    index=by_rva[record['instruction']['rva']]
                    assert record['instruction']['bytes']=='660fca'
                    assert rows[index+1]==record['immediate_full_rdx_kill']==p['checkpoints']['word_load']['instruction']
                    assert rows[index+1]['bytes']=='418b12'
                    assert p['checkpoints']['indirect_store']['index']<index
                    undefined_scratch+=1
    stats=Counter();aliases={'alias_known_byte_counts':Counter()};recipe_counts=Counter();data_rows=[];resume_audits=[];alias_samples=[];refinement_audits=[];read32_audits=[]
    inherited_audits=[];cursor_audits=[];stopped_source_audits=[];access_instances=[]
    entries=[(m,c,False) for m,c in zip(s['cases'],cases)]
    for meta,c,is_fixture in entries:
        assert sha(ROOT/meta['path'])==meta['sha256']
        parent=read(ROOT/c['initial']['parent_file']);assert sha(ROOT/c['initial']['parent_file'])==c['initial']['parent_sha256']
        reason=c['constraints']['reason'];mode=c['mode'];bit=c['condition']['predicate_bit']
        assert c['S_mod16']==0 and c['boolean_value']==int(reason!=1)
        assert c['initial']['symbol_definitions']==parent['symbol_definitions']
        assert c['constraints']==parent['constraints'] and c['initial']['condition']==c['condition']
        assert len(c['steps'])==meta['projected_steps']
        assert c['mode']==c['initial']['mode']
        refined,refinement=check_refinement(parent,c)
        inherited_audits.append({'id':c['id'],'condition':deepcopy(c['condition']),
            'parent_sha256':c['initial']['parent_sha256'],'new_predicate_replacements':0,
            'all_parent_definitions_equal':c['initial']['symbol_definitions']==parent['symbol_definitions'],
            'read_before_aliases_preserved':True})
        assert all(c['symbol_definitions'][name]==definition for name,definition in parent['symbol_definitions'].items())
        assert not c['conditional_external_reads'] and not any(r['conditional_external_read'] for r in c['steps'])
        accepted=0;source_audit=None;sample_rows=[]
        for sample in range(16):
            env,alias_record=load_partition_environment(parent,reason,sample,parent['symbol_definitions'],aliases,c['condition'].get('v_split'))
            sample_rows.append(alias_record);stats['base_sample_attempts']+=1
            if not alias_record['accepted']:
                stats['alias_incompatible_samples_rejected']+=1;continue
            accepted+=1;stats['accepted_mathematical_samples']+=1
            if refinement:
                bit=evaluate(refinement['pattern'],env)
                assert bit==c['condition']['v_split']['required_predicate_bit']==int(env[c['condition']['v_split']['symbol']]!=1)
                assert flatten(refined,env)==flatten(parent['final_memory'],env)
                for change in refinement['changes']:
                    assert number(change['before'],env)==number(change['after'],env)
                    stats['refinement_cell_equivalence_checks']+=1
            memory,source_audit=source_projection(c,parent,refined,env,reports,pe,raw,relocations)
            if source_audit:stats['source_switch_sample_checks']+=1
            state=c['initial']['state'];stats['initial_shadow_bytes']+=len(memory)
            for j,row in enumerate(c['steps']):
                assert row['step']==j and row['input_state']==state
                h=reports[row['handler_file']];p=h['recognition'];kind=row['recipe'];op=row['named_operation'];width=row['operand_bytes'];size=row['value_bytes']
                assert sha(ROOT/row['handler_file'])==row['handler_sha256'] and p['recipe']==kind and h['root_rva']==state['handler_rva']
                cursor=int(state['source_cursor_rva'],16);saved,F=state['saved_cursor_offset_from_S'],state['frame_offset_from_S'];reverse=mode in ('reverse','rdi_reverse','r10_reverse')
                if op=='source_reset':
                    pointer=shadow_read(memory,saved,8);preferred=(pointer-random_word('DIR64_load_delta',env))&M64
                    assert preferred==int(row['source_reset']['preferred_pointer_hex'],16)
                    source_rva=preferred-int(pe['image_base'],16)+(-4 if kind=='rdi_mask_source_reset_v1' else 0);positions=[(source_rva,4)]
                else:positions=([(cursor-width,width)] if width else [])+[(cursor-width-4,4)] if reverse else ([(cursor,width)] if width else [])+[(cursor+width,4)]
                assert len(positions)==len(row['source_reads'])
                for r,(rva,n) in zip(row['source_reads'],positions):
                    pos=independent_offset(pe,rva,n);assert (r['rva'],r['bytes'],int(r['file_offset'],16),r['raw_hex'])==(hex(rva),n,pos,raw[pos:pos+n].hex())
                operand=int.from_bytes(bytes.fromhex(row['source_reads'][0]['raw_hex']),'little') if width else None
                word=int.from_bytes(bytes.fromhex(row['source_reads'][-1]['raw_hex']),'little')
                expected=(rdi_reset_formula(preferred,word) if kind=='rdi_mask_source_reset_v1' else switch_formula(preferred,word)) if op=='source_reset' else formula(kind,int(state['rolling_key_hex'],16),operand,word,int(state['handler_rva'],16))
                assert row['result']==expected,(c['id'],j,kind)
                expected_reads=[]
                if op=='constant':
                    value=int(expected['decoded_value_hex'],16) if size==8 else expected['decoded_value_u16'] if size==2 else expected['decoded_value_u32'];new=saved-size
                    outputs=[(new,size,value,'constant_push')]
                    if size==2:
                        assert width==2 and new==saved-2 and 0<=value<65536
                        assert int(expected['key_after_operand_hex'],16)>>16==int(state['rolling_key_hex'],16)>>16
                        assert int(expected['rolling_key_hex'],16)>>32==int(state['rolling_key_hex'],16)>>32
                        stats['word_constant_width_and_key_checks']+=1
                elif op=='cursor':
                    new=saved-8;outputs=[(new,8,env['S']+saved,'saved_cursor_push')]
                    if kind=='r10_reverse_saved_cursor_push_v1':
                        assert c['id']=='dll-0-uzero' and j==0 and saved==64 and new==56 and F==-448
                        assert p['source_register']=='r10' and p['key_register']=='rdi' and p['target_register']=='rsi'
                        stats['new_classic_cursor_push_checks']+=1
                        if accepted==1:cursor_audits.append({'id':c['id'],'step':j,'saved_before':saved,'saved_after':new,
                            'value_kind':'address_of_old_saved_cursor','value_offset_from_S':64,'value_read_count':0,
                            'geometry_difference_bytes':new-F-320,'JA_taken':True,'false_arm_repair_submitted':False})
                elif op=='cursor_reset':
                    address=term(row['value_reads'][0]['value']);assert address.get('op')=='address' and address.get('base')=='saved_stack_base'
                    pointer=shadow_read(memory,saved,8);assert pointer==env['S']+address['offset_bytes']
                    new=address['offset_bytes'];outputs=[];expected_reads=[(saved,8,pointer)];stats['saved_cursor_reset_checks']+=1
                elif op=='shr64_bytecount':
                    assert kind in ('rdi_shr64_bytecount_v1','reverse_shr64_bytecount_v1')
                    a=shadow_read(memory,saved,8);count=shadow_read(memory,saved+8,1)
                    assert a is not None and count is not None and 1<=count&63<=63
                    effective=count&63;value=a>>effective;r=row['effects'][1]['value']
                    flag=flag_word(r,'shr',a,effective,value,64,env)
                    projection=row['data_projection']
                    assert projection['raw_count_byte']==count and projection['effective_count']==effective
                    assert projection['count_mask']==63 and projection['known_nonzero'] is True
                    assert evaluate(projection['normalized_source'],env)==a
                    assert evaluate(projection['result_term'],env)==value
                    assert c['symbol_definitions'][r['symbol']]=={'kind':'shift_flags','record':r,'projection':projection}
                    new=saved-6;outputs=[(new+8,8,value,'shr64_result'),(new,8,flag,'shr64_flags')]
                    expected_reads=[(saved,8,a),(saved+8,1,count)];stats['nonzero_count_shr64_checks']+=1
                elif op=='saved_read':
                    pointer_record=row['value_reads'][0]['value'];address=term(pointer_record)
                    assert address.get('op')=='address' and address.get('base')=='saved_stack_base'
                    at=address['offset_bytes'];pointer=shadow_read(memory,saved,8)
                    assert pointer==env['S']+at
                    value=shadow_read(memory,at,8);assert value is not None
                    expected_reads=[(saved,8,pointer),(at,8,value)];new=saved
                    outputs=[(new,8,value,'saved_indirect_qword')];stats['saved_qword_read_checks']+=1
                    if kind=='handoff_r10_saved_qword_ss_v1':
                        assert p['dispatch_form']=='push_rdi_ret' and p['saved_adjust_bytes']==0
                        assert len(row['effects'])==2 and size==8 and width==0
                        stats['new_dead_span_qword_read_checks']+=1
                        if accepted==1:access_instances.append({'id':c['id'],'step':j,'saved_offset_from_S':saved,
                            'pointed_offset_from_S':at,'source_value':deepcopy(row['value_reads'][1]['value']),
                            'same_saved_cursor':True,'undefined_scratch_evaluated':False,
                            'source_read':deepcopy(row['source_reads']),'result':deepcopy(row['result'])})
                elif op=='saved_write64':
                    assert kind=='r10_saved_qword_write_ss_v1'
                    address=term(row['value_reads'][0]['value']);assert address.get('op')=='address' and address.get('base')=='saved_stack_base'
                    at=address['offset_bytes'];pointer=shadow_read(memory,saved,8)
                    assert pointer==env['S']+at
                    value=shadow_read(memory,saved+8,8);assert value is not None
                    expected_reads=[(saved,8,pointer),(saved+8,8,value)];new=saved+16
                    outputs=[(at,8,value,'saved_qword_indirect_write')];stats['saved_qword_write_checks']+=1
                elif op in ('saved_read32','saved_write32'):
                    pointer_record=row['value_reads'][0]['value'];address=term(pointer_record)
                    assert address.get('op')=='address' and address.get('base')=='saved_stack_base'
                    at=address['offset_bytes'];pointer=shadow_read(memory,saved,8)
                    assert pointer==env['S']+at
                    source=at if op=='saved_read32' else saved+8
                    value=shadow_read(memory,source,4);assert value is not None
                    expected_reads=[(saved,8,pointer),(source,4,value)]
                    new=saved+4 if op=='saved_read32' else saved+12
                    outputs=[(new if op=='saved_read32' else at,4,value,'saved_indirect_dword' if op=='saved_read32' else 'saved_dword_indirect_write')]
                    stats['saved_dword_read_checks' if op=='saved_read32' else 'saved_dword_write_checks']+=1
                    if kind=='r10_saved_dword_read_jmp_v1':
                        assert j==0 and c['id']=='dll-1' and at==88 and value==0 and saved==-1616 and new==-1612
                        assert p['dispatch_form']=='jmp_rdi' and p['value_bytes']==4
                        source_high_before={offset:memory.get(offset) for offset in range(92,96)}
                elif op in ('nor32','nand32','add32','nor','nand','add'):
                    bits=32 if op.endswith('32') else 64;n=bits//8;mask=(1<<bits)-1
                    a,b=shadow_read(memory,saved,n),shadow_read(memory,saved+n,n)
                    assert a is not None and b is not None
                    arithmetic=op.removesuffix('32')
                    value=((a+b) if arithmetic=='add' else ~(a|b) if arithmetic=='nor' else ~(a&b))&mask
                    r=row['effects'][1]['value'];flag=flag_word(r,'add' if arithmetic=='add' else 'logical',a,b,value,bits,env)
                    definition={'kind':('addition_flags' if arithmetic=='add' else 'logical_flags')+('32' if bits==32 else ''),'record':r}
                    if arithmetic=='add':definition.update(operand_terms=[term(x['value']) for x in row['value_reads']],bits=bits)
                    elif bits==32:definition['bits']=32
                    assert c['symbol_definitions'][r['symbol']]==definition
                    new=saved-4 if bits==32 else saved
                    outputs=[(new+8,n,value,arithmetic+str(bits)+'_result'),(new,8,flag,arithmetic+str(bits)+'_flags')]
                    expected_reads=[(saved,n,a),(saved+n,n,b)]
                    stats['binary_'+str(bits)+'bit_checks']+=1
                elif op in ('transport','frame'):
                    at=F+expected['frame_offset_bytes'] if op=='frame' else saved;value=shadow_read(memory,at,size);assert value is not None
                    expected_reads=[(at,size,value)];new=saved-size if op=='frame' else saved+size
                    outputs=[(new if op=='frame' else F+expected['frame_offset_bytes'],size,value,'frame_value_push' if op=='frame' else 'frame_transport_'+str(size)+'B')]
                    if size==4:
                        stats['dword_transport_checks']+=1
                elif op=='source_reset':
                    field=int(p['delta_field_rva'],16)
                    assert row['source_reset']['relocation']=={'field_rva':hex(field),'type':10,'raw_hex':'00'*8,'file_offset':hex(independent_offset(pe,field,8))}
                    assert row['source_reset']['next_contract']=={k:p[k] for k in ('mode','source_register','saved_cursor_register','key_register','target_register','dispatch_form')}
                    new=saved+8;outputs=[];expected_reads=[(saved,8,pointer)];stats['source_reset_checks']+=1
                elif op=='decode_only':
                    assert kind=='rdi_anchor_decoder_v1' and width==0 and not row['value_reads']
                    new=saved;outputs=[];stats['anchor_decode_only_checks']+=1
                else:raise AssertionError('Missing independently reviewed operation '+op)
                assert len(expected_reads)==len(row['value_reads'])
                for r,(at,n,value) in zip(row['value_reads'],expected_reads):
                    assert (r['offset_from_S'],r['bytes'],number(r['value'],env))==(at,n,value);stats['shadow_value_reads']+=1
                newF=F
                if row['branch_condition']:
                    condition=row['branch_condition'];diff=new-F-320
                    taken=diff>0
                    if not taken:newF=((env['S']+new-128)&~15)-256-env['S']
                    assert (condition['difference_bytes'],condition['CF'],condition['ZF'],condition['JA_taken'],condition['new_frame_offset_from_S'])==(diff,int(diff<0),int(diff==0),taken,newF)
                    stats['geometry_ja_checks']+=1
                repair=row['frame_repair'];ret=p['dispatch_form'].endswith('_ret');target=(env['runtime_image_base']+int(expected['next_target_rva'],16))&M64
                key=int(expected['rolling_key_hex'],16)
                tail=target if ret and not repair else key
                outputs.append((F-8,8,tail,'native_dispatch_residual' if ret and not repair else 'native_key_residual'))
                assert repair is None and newF==F and row['memory_copy'] is None and row['post_copy_effects']==[]
                assert len(outputs)==len(row['effects'])
                preserved_low_pointer=shadow_read(memory,saved,4) if op=='saved_read32' else None
                preserved_word_neighbors={at:memory.get(at) for at in range(new+2,new+8)} if op=='constant' and size==2 else None
                for r,(at,n,value,purpose) in zip(row['effects'],outputs):
                    assert (r['offset_from_S'],r['bytes'],r['purpose'],number(r['value'],env))==(at,n,purpose,value)
                    before=shadow_read(memory,at,n)
                    assert (before is None and r['overwritten'] is None) or r['overwritten'] is not None and number(r['overwritten'],env)==before
                    shadow_store(memory,at,n,value);stats['shadow_store_checks']+=1
                if op=='saved_read32':
                    assert shadow_read(memory,saved,4)==preserved_low_pointer
                    stats['read32_preserved_pointer_low_dword_checks']+=1
                    if kind=='r10_saved_dword_read_jmp_v1':
                        assert {offset:memory.get(offset) for offset in range(92,96)}==source_high_before
                        assert shadow_read(memory,F-8,8)==key
                        stats['jmp_read32_source_high_bytes_preserved_checks']+=1
                        if accepted==1:read32_audits.append({'id':c['id'],'step':j,'pointer_offset_from_S':88,'bytes_read':4,
                            'result_u32':0,'saved_pointer_before':saved,'saved_result_after':new,'overwritten_bytes':4,
                            'source_high_dword':'Inherited byte expressions remain unchanged; no zero assumption.',
                            'frame_minus_8':'Updated key, because the terminal instruction is JMP RDI.'})
                if preserved_word_neighbors is not None:
                    assert {at:memory.get(at) for at in preserved_word_neighbors}==preserved_word_neighbors
                    stats['word_constant_six_neighbor_bytes_retained_checks']+=1
                advance=0 if kind=='rdi_mask_source_reset_v1' else 4
                state={'handler_rva':expected['next_target_rva'],'source_cursor_rva':hex(source_rva+advance if op=='source_reset' else cursor+(-width-4 if reverse else width+4)),
                       'rolling_key_hex':expected['rolling_key_hex'],'saved_cursor_offset_from_S':new,'frame_offset_from_S':newF}
                assert row['output_state']==state;stats['synthetic_step_checks' if is_fixture else 'conditional_step_checks']+=1
                if accepted==1 and not is_fixture:recipe_counts[kind]+=1
            assert state==c['frontier']['state'] and flatten(c['final_memory'],env)==memory
            frontier=c['frontier'];reason_frontier=frontier['reason']
            if reason_frontier=='reset_source_pointer_not_proved':
                assert c['mode']=='rdi_reverse' and c['condition']['v_split']['operator']=='ne'
                proof=reports[frontier['handler_file']]['recognition']
                assert proof['supported'] and proof['recipe']=='rdi_mask_source_reset_v1'
                assert number(frontier['pointer_value'],env)==shadow_read(memory,state['saved_cursor_offset_from_S'],8)
                assert set(opaque_symbols(term(frontier['pointer_value'])))-{'DIR64_load_delta'}
                expected_preferred=0x198e7c184 if reason==0 else 0x198e32d54
                assert reason in (0,2,3)
                assert (number(frontier['pointer_value'],env)-random_word('DIR64_load_delta',env))&M64==expected_preferred
                stats['stopped_source_candidate_value_checks']+=1
                stats['stopped_source_pointer_checks']+=1
                if accepted==1:stopped_source_audits.append({'id':c['id'],'handler_rva':state['handler_rva'],
                    'reason':reason_frontier,'pointer_value':deepcopy(frontier['pointer_value']),
                    'dll_notification':reason,'mathematically_selected_preferred_pointer':hex(expected_preferred),
                    'source_dword_read_submitted':False,'mode_or_saved_cursor_changed':False,
                    'limits':'Sampled pointer value matches reason0 B/reason2,3 A, while the serialized term retains non-delta flag expressions. No extra refinement or source reset is submitted.'})
            else:assert reason_frontier=='no_reviewed_stage_recipe'
        assert accepted>0
        alias_samples.append({'id':c['id'],'base_samples':16,'accepted':accepted,'rejected':16-accepted,'samples':sample_rows})
        if refinement:refinement_audits.append({'id':c['id'],'accepted_samples':accepted,**refinement})
        if source_audit:resume_audits.append({'id':c['id'],'accepted_samples':accepted,**source_audit})
        if not is_fixture:data_rows.append({'id':c['id'],'reason':reason,'steps':len(c['steps']),'accepted_samples':accepted,'next':c['frontier']['state']})
    formulas=0;formula_counts=Counter();specs=model.recipe_specs()
    boundary_keys=[0,1,M32,M32+1,1<<63,M64,0x12345678abcdef01]
    boundary_words=[0,1,2,0x7fffffff,0x80000000,M32-1,M32,0x12345678,0xaaaaaaaa]
    for kind,spec in specs.items():
        if kind not in recipe_counts:continue
        width=spec['operand_bytes']
        operands=range(256) if width==1 else [0,1,(1<<(width*8-1))-1,1<<(width*8-1),(1<<(width*8))-1] if width else [None]
        for key in boundary_keys:
            for operand in operands:
                for word in boundary_words:
                    if kind in ('r10_source_reset_v1','rdi_mask_source_reset_v1'):continue
                    actual=spec['decode'](key,operand,word,0x19800000) if width else spec['decode'](key,word,0x19800000)
                    assert actual==formula(kind,key,operand,word,0x19800000),(kind,key,operand,word)
                    formulas+=1;formula_counts[kind]+=1
    for kind in ('handoff_reverse_to_r10_forward_v1','handoff_reverse_to_rdi_reverse_v1'):
        for key in boundary_keys:
            for word in boundary_words:
                actual=switch_model.switch_dispatch(kind,key,word);expected=source_formula(kind,key,word)
                assert {k:actual[k] for k in expected}==expected
                assert {k:actual[k] for k in source_contract(kind)}==source_contract(kind)
                assert int(actual['rolling_key_hex'],16)>>32==key>>32
                contract=source_contract(kind)
                assert actual['source_read_preferred_va_hex']==hex((key+contract['source_read_bias'])&M64)
                assert actual['source_cursor_preferred_va_hex']==hex((key+contract['source_read_bias']+contract['source_advance_after_read'])&M64)
                formulas+=1;formula_counts[kind]+=1
    reps={}
    for h in reports.values():
        if h['recognition']['supported']:reps.setdefault(h['recognition']['recipe'],h)
    negatives=[]
    def reject(label,h,expected_reason=None,direct=None):
        proof=direct(h['graph']) if direct else model.recognize_following(h['graph'],h['mode']);assert not proof['supported'],label
        def reasons(x):
            if isinstance(x,dict):return ([x['reason']] if 'reason' in x else [])+sum([reasons(v) for v in x.values()],[])
            if isinstance(x,list):return sum([reasons(v) for v in x],[])
            return []
        if expected_reason is not None:assert expected_reason in reasons(proof),(label,proof)
        elif not direct:assert proof['reason']!='internal_block_control_transfer',(label,proof)
        negatives.append({'label':label,'reason':proof['reason']})
        return proof
    def insert(h,label,code):
        q=deepcopy(h);before=h['recognition']['checkpoints'][label]['instruction']['rva'];ins=next(decoder.disasm(bytes.fromhex(code),0xf0000000))
        row={'rva':hex(ins.address),'va':hex(ins.address+int(pe['image_base'],16)),'file_offset':'0x0','bytes':code,'mnemonic':ins.mnemonic,'operands':ins.op_str}
        for b in q['graph']['blocks']:
            for i,r in enumerate(b['instructions']):
                if r['rva']==before:b['instructions'].insert(i,row);return q
        raise AssertionError('No fixture point')
    def replace(h,label,code):
        q=deepcopy(h);before=h['recognition']['checkpoints'][label]['instruction']['rva'];ins=next(decoder.disasm(bytes.fromhex(code),int(before,16)))
        for b in q['graph']['blocks']:
            for r in b['instructions']:
                if r['rva']==before:r.update(bytes=code,mnemonic=ins.mnemonic,operands=ins.op_str);return q
        raise AssertionError('No replacement point')
    control_rejects=0
    new_regular=['r10_reverse_saved_cursor_push_v1','handoff_r10_saved_qword_ss_v1']
    for kind in new_regular:
        h=reps[kind]
        for label in ('word_load','dispatch'):
            reject(kind+' internal immediate JMP before '+label,insert(h,label,'eb00'),'internal_block_control_transfer');control_rejects+=1
        reject(kind+' internal RET before word load',insert(h,'word_load','c3'),'internal_block_control_transfer');control_rejects+=1
        code='49ffc1' if h['mode']=='r10_reverse' else '49ffc2'
        reject(kind+' live cursor/source write',insert(h,'word_load',code),
            'live_write_mismatch' if kind=='r10_reverse_saved_cursor_push_v1' else 'handoff_access_profile_or_location_mismatch')
    h=reps['r10_reverse_saved_cursor_push_v1']
    reject('classic cursor pushes loaded contents instead of old cursor',replace(h,'cursor_copy','4d8b19'))
    reject('classic cursor advances instead of subtracts',replace(h,'stack_allocate','4983c108'))
    reject('classic cursor wrong full value store',replace(h,'stack_store','458919'))
    h=reps['handoff_r10_saved_qword_ss_v1'];access_direct=lambda graph:access_model.recognize_access(graph,'r10_forward')
    reject('dead span XADD has a memory operand',replace(h,'undefined_xadd','0fc016'),'handoff_access_profile_or_location_mismatch',access_direct)
    reject('dead span undefined DX stored before kill',insert(h,'word_load','668910'),'handoff_access_profile_or_location_mismatch',access_direct)
    reject('dead span flags consumed by ADC before kill',insert(h,'word_load','83d200'),'handoff_access_profile_or_location_mismatch',access_direct)
    reject('dead span partial DX load does not fully kill',replace(h,'word_load','66418b12'),'handoff_access_profile_or_location_mismatch',access_direct)
    reject('dead span ADD replaced by flags-dependent ADC',replace(h,'word_pointer','4981d204000000'),'handoff_access_profile_or_location_mismatch',access_direct)
    reject('new access DWORD rather than QWORD',replace(h,'indirect_load','36418b10'),'handoff_access_profile_or_location_mismatch',access_direct)
    reject('new access source segment override removed',replace(h,'indirect_load','498b10'),'handoff_access_profile_or_location_mismatch',access_direct)
    reject('new access target register changed',replace(h,'dispatch_push','56'),'handoff_access_profile_or_location_mismatch',access_direct)
    q=deepcopy(h);q['graph']['blocks'][0]['instructions'][0]['file_offset']='0x0'
    reject('new access file location changed',q,'handoff_access_profile_or_location_mismatch',access_direct)
    q=deepcopy(h);q['graph']['edges'].pop()
    reject('new access direct edge removed',q,'handoff_access_edges_mismatch',access_direct)
    q=deepcopy(h);q['graph']['blocks'][-1]['stop']='test_unknown_stop'
    reject('new access terminal kind changed',q,'handoff_access_terminal_mismatch',access_direct)
    for kind in ('handoff_reverse_to_r10_forward_v1','handoff_reverse_to_rdi_reverse_v1'):
        h=reps[kind];switch_direct=lambda graph:switch_model.recognize_switch(graph,'reverse')
        reject(kind+' internal immediate JMP',insert(h,'word_load','eb00'),'handoff_switch_profile_or_location_mismatch',switch_direct)
        reject(kind+' extra RET before dispatch',insert(h,'dispatch','c3'),'handoff_switch_profile_or_location_mismatch',switch_direct)
        reject(kind+' live key write',insert(h,'word_load','49ffc3'),'handoff_switch_profile_or_location_mismatch',switch_direct)
        q=deepcopy(h);q['graph']['blocks'][0]['instructions'][0]['file_offset']='0x0'
        reject(kind+' changed PE location',q,'handoff_switch_profile_or_location_mismatch',switch_direct)
        q=deepcopy(h);q['graph']['edges'].pop()
        reject(kind+' missing direct edge',q,'handoff_switch_edge_count_mismatch',switch_direct)
        q=deepcopy(h);q['graph']['blocks'][-1]['stop']='test_unknown_stop'
        reject(kind+' terminal kind changed',q,'handoff_switch_terminal_mismatch',switch_direct)
        reject(kind+' wrong input register layout',h,'handoff_switch_input_mode_mismatch',lambda graph:switch_model.recognize_switch(graph,'rdi_reverse'))
    assert control_rejects==6 and len(negatives)==36
    assert len(resume_audits)==6 and not refinement_audits and not read32_audits
    assert len(inherited_audits)==8 and len(cursor_audits)==1 and len(stopped_source_audits)==3 and len(dead_audits)==1 and len(access_instances)==4
    assert stats['base_sample_attempts']==128 and stats['accepted_mathematical_samples']==113 and stats['alias_incompatible_samples_rejected']==15
    assert aliases['alias_known_byte_counts'][0]>0 and aliases['alias_known_byte_counts'][4]>0
    for summary in (s,):
        for item in summary['helper_hashes']+summary['dependencies']:assert sha(ROOT/item['path'])==item['sha256'],'Changed during validation: '+item['path']
    extra_output=[OUT/'partition.json',ROOT/manifest['prior_partition_file']]+[ROOT/r['return_report_file'] for r in manifest['carried_returns']]+[ROOT/r['parent_file'] for r in manifest['carried_returns']]
    result_record={'passed':True,'validator_sha256':sha(Path(__file__)),'active_cases':len(cases),'new_conditional_step_instances':sum(len(c['steps']) for c in cases),
      'different_native_instruction_addresses':len(native),'relative_edges':edges,'live_register_spans':spans,'retained_flags_spans':flags_spans,
      'metadata_adjustments':adjustments,'literal_repair_profiles_reviewed':repair_profiles,'fixed_reset_native_instructions':switch_native,
      'undefined_scratch_results_checked':undefined_scratch,'ss_qword_address_encoding_checks':ss_address_checks,'sib_qword_address_encoding_checks':sib_address_checks,
      'conditional_undefined_scratch_results_checked':conditional_undefined,'base_mathematical_samples_per_case':16,**stats,
      'known_stack_alias_byte_counts':dict(aliases['alias_known_byte_counts']),
      'formula_boundary_cases':formulas,'formula_case_counts':dict(formula_counts),'synthetic_negative_fixtures':negatives,'internal_control_rejection_checks':control_rejects,'recipe_case_counts':dict(recipe_counts),'frontiers':data_rows,
      'domain_partition_audit':partition_audit,'alias_environment_audit':alias_samples,
      'inherited_condition_audit':inherited_audits,'dead_scratch_audit':dead_audits,'dead_access_instances':access_instances,
      'cursor_push_audit':cursor_audits,'stopped_source_pointer_audit':stopped_source_audits,'source_switch_audit':resume_audits,
      'independent_helpers':[{'path':rel(TOOLS/n),'sha256':sha(TOOLS/n)} for n in ('validate_loader_resume.py','validate_loader_masks.py','validate_loader_bits.py','validate_loader_consumers.py','validate_loader_follow.py','validate_entry_role.py','validate_add32.py','validate_dword_read.py','validate_layout_chain.py','validate_source_forks.py','validate_mixed_width.py','validate_layout_transports.py','validate_core_static.py','validate_flag_flow.py','validate_branch_streams.py','validate_stack_values.py')],
      'outputs_sha256':{rel(p):sha(p) for p in [OUT/'summary.json']+[ROOT/m['path'] for m in s['cases']]+[ROOT/p for p in paths]+extra_output},
      'limits':'Conditional loader-state partitions and named-effect byte checks only. No live U/V reads, DLL execution, gameplay methods or performance claim.'}
    safe_json(result_record);(OUT/'validation.json').write_text(json.dumps(result_record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result_record.items() if k not in ('independent_helpers','outputs_sha256','synthetic_negative_fixtures','recipe_case_counts','frontiers','domain_partition_audit','alias_environment_audit','inherited_condition_audit','dead_scratch_audit','dead_access_instances','cursor_push_audit','stopped_source_pointer_audit','source_switch_audit')},ensure_ascii=False))


if __name__=='__main__':main()
