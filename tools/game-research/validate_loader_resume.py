"""Independent original-byte, flags, mixed-width and saved-byte checks for Phase34."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-loader-resume'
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
import loader_resume_model as model
import loader_resume_switch_model as switch_model
import loader_resume_read_model as read_model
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
    if kind=='r10_reverse_context_qword_transport_v1':
        slot=(rotate(rotate(operand^(key&255),8,7)^14,8,1)+239)&255
        intermediate=key^slot;n=~swap32((~(word^(intermediate&M32))&M32)+0x0bcb4cf8)
        return {'frame_offset_bytes':slot,'key_after_operand_hex':hex(intermediate),**result(intermediate,n,target)}
    if kind.startswith('r10_reverse_'):
        answer=classic_formula(kind.removeprefix('r10_reverse_'),key,operand,word,target)
        answer.pop('stored_symbol',None)
        return answer
    if kind=='r10_saved_dword_read_jmp_v1':
        n=swap32(rotate(swap32(~(word^(key&M32)^0x4c4c515b)),32,31)+0x588c464f)
        return result(key,n,target)
    return old_formula(kind,key,operand,word,target)


def source_formula(kind,preferred,word):
    if kind=='resume_reverse_source_v1':
        n=swap32(rotate(word^(preferred&M32),32,2)+0x1fed2e37)^0x545d6720
        anchor=0x197d6033
    elif kind=='resume_rdi_to_r10_reverse_v1':
        n=1-((word^(preferred&M32))+0x2bfd132e);anchor=0x197c5591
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
    audit=c['initial']['refinement_audit'];split=c['condition'].get('v_split')
    assert audit['loader_bindings_inherited'] and audit['V_read_before_stack_aliases_preserved']
    assert {k:v for k,v in c['condition'].items() if k!='v_split'}==parent['condition']
    memory=deepcopy(parent['final_memory'])
    if split is None:
        assert parent['mode']!='reverse' and audit['new_predicate_replacements']==0 and 'predicate_refinement' not in audit
        return memory,None
    assert parent['mode']=='reverse' and c['condition']['predicate_bit']==0
    assert split['operator'] in ('eq','ne') and split['value_u32']==1
    assert split['required_predicate_bit']==int(split['operator']=='ne')
    assert c['id']==parent['id']+('-veq1' if split['operator']=='eq' else '-vne1')
    shifts=[r for r in parent['steps'] if r['recipe']=='reverse_shr64_bytecount_v1']
    pattern=term(only(shifts)['effects'][0]['value'])
    expected={'op':'extract','arg':{'op':'not','arg':opaque(split['flags_symbol'])},'lsb':6,'bits':1}
    assert pattern==expected
    definition=parent['symbol_definitions'][split['flags_symbol']]
    assert definition['kind']=='logical_flags32' and definition['bits']==32
    assert definition['record']['source']=='pushfq_after_nand32'
    v=lambda arg:{'op':'extract','arg':arg,'lsb':0,'bits':32}
    expected_result=v({'op':'not','arg':v({'op':'add','args':[v({'op':'not','arg':v(opaque(split['symbol']))}),constant(1)]})})
    assert definition['record']['result_term']==expected_result
    read_definition=parent['symbol_definitions'][split['symbol']]
    assert read_definition['kind']=='conditional_dword_read'
    assert read_definition['record']['bytes']==4 and read_definition['record']['actual_data_read'] is False
    details=audit['predicate_refinement'];replacement=constant(split['required_predicate_bit'])
    assert (details['pattern'],details['replacement'],details['source_flags_definition'],details['V_symbol'],details['V_condition'])==(pattern,replacement,definition,split['symbol'],split)
    changes={r['offset_from_S']:r for r in details['changes']};assert len(changes)==len(details['changes'])
    count=0;changed=[]
    for at,cell in memory.items():
        rewritten,n=replace_predicate(term(cell['value']),pattern,replacement);count+=n
        if not n:assert int(at) not in changes;continue
        item=changes[int(at)]
        assert (item['bytes'],item['before'])==(cell['bytes'],cell['value'])
        assert term(item['after'])==rewritten,(c['id'],at,rewritten,term(item['after']))
        cell['value']=deepcopy(item['after']);changed.append(int(at))
    assert set(changed)==set(changes) and count==audit['new_predicate_replacements'] and count>0
    return memory,{'pattern':pattern,'replacement':replacement,'changes':deepcopy(details['changes']),'rewritten_nodes':count}


def domain_audit(manifest,cases):
    parent_summary=read(ROOT/'artifacts/game-research/core-loader-masks/summary.json')
    parents={m['id']:m for m in parent_summary['cases']};assert len(parents)==7
    assert (manifest['parent_cases'],manifest['active_partitions'],manifest['carried_return_partitions'],manifest['source_switch_instances'],manifest['source_switch_profiles'])==(7,8,2,7,2)
    assert len(cases)==8 and len({c['id'] for c in cases})==8
    groups=manifest['groups'];assert len(groups)==7 and {g['parent_id'] for g in groups}==set(parents)
    active={c['id']:c for c in cases};carried={r['id']:r for r in manifest['carried_returns']};assert len(carried)==2
    assert not set(active)&set(carried)
    output=[]
    for g in groups:
        meta=parents[g['parent_id']];parent=read(ROOT/meta['path'])
        assert (g['parent_file'],g['parent_sha256'])==(meta['path'],meta['sha256']) and sha(ROOT/meta['path'])==meta['sha256']
        if g['kind']=='carried_return':
            assert g['partitions']==[parent['id']]
            carried_row=carried[parent['id']]
            assert carried_row['parent_file']==meta['path'] and carried_row['parent_sha256']==meta['sha256']
            assert carried_row['state']==parent['frontier']['state'] and carried_row['condition']==parent['condition'] and carried_row['constraints']==parent['constraints']
            assert carried_row['additional_named_steps']==0 and carried_row['return_target_observed'] is False
            path=ROOT/carried_row['return_report_file'];assert sha(path)==carried_row['return_report_sha256']
            report=only([r for r in read(path)['reports'] if r['id']==parent['id']])
            assert report['case_sha256']==meta['sha256'] and report['proof']['supported']
        elif g['kind']=='V_eq1_ne1_partition':
            assert parent['mode']=='reverse' and len(g['partitions'])==2
            split=[active[name]['condition']['v_split'] for name in g['partitions']]
            assert {r['operator'] for r in split}=={'eq','ne'}
            assert len({r['symbol'] for r in split})==1 and all(r['value_u32']==1 for r in split)
        else:
            assert g['kind']=='unchanged_condition' and g['partitions']==[parent['id']] and parent['mode']!='reverse'
        output.append({'parent_id':parent['id'],'kind':g['kind'],'partitions':g['partitions'],'parent_sha256':meta['sha256']})
    assert {name for g in groups for name in g['partitions']}==set(active)|set(carried)
    return {'parent_cases':7,'active_partitions':8,'carried_returns':2,'domain_partitions':10,'disjoint_exhaustive_V_conditions':True,'groups':output,'carried_returns_not_counted_as_steps':True}


def source_contract(kind):
    reverse=kind=='resume_reverse_source_v1'
    assert reverse or kind=='resume_rdi_to_r10_reverse_v1'
    return {'recipe':kind,'input_mode':'reverse' if reverse else 'rdi_reverse','mode':'reverse' if reverse else 'r10_reverse',
            'source_register':'r11' if reverse else 'r10','saved_cursor_register':'r8' if reverse else 'r9',
            'input_saved_cursor_register':'r8','key_register':'rdi','target_register':'rbx' if reverse else 'rsi',
            'dispatch_form':'push_rbx_ret' if reverse else 'jmp_rsi','native_residual_kind':'target_pointer' if reverse else 'updated_key',
            'anchor_rva':'0x197d6033' if reverse else '0x197c5591','delta_field_rva':'0x197d6024' if reverse else '0x197c5582',
            'delta_field_file_offset':'0x73e5424' if reverse else '0x73d4982',
            'source_direction':'reverse','source_read_bias':-4,'source_advance_after_read':0,'saved_advance_bytes':8,
            'dispatch_stack_net_bytes':0,'native_residual_offset_from_F':-8,'relocation_type':10,'relocation_raw_hex':'00'*8}


def source_projection(c,parent,refined,env,reports,pe,raw,relocations):
    record=c['initial']['source_switch'];old=parent['frontier']['state'];memory=flatten(refined,env)
    if record is None:
        assert parent['mode']==c['mode']=='r10_forward' and c['initial']['state']==old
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
    if parent['mode']=='reverse':
        assert preferred==(0x198e58bfe if c['condition']['v_split']['operator']=='eq' else 0x198e58b18)
    else:assert preferred==0x19545c606
    field=int(contract['delta_field_rva'],16);pos=independent_offset(pe,field,8)
    assert relocations[field]==10 and raw[pos:pos+8]==bytes(8)
    assert record['relocation']=={'field_rva':hex(field),'type':10,'raw_hex':'00'*8,'file_offset':hex(pos)}
    rva=preferred-int(pe['image_base'],16)-4;pos=independent_offset(pe,rva,4);encoded=raw[pos:pos+4]
    assert record['source_read']=={'rva':hex(rva),'file_offset':hex(pos),'bytes':4,'raw_hex':encoded.hex()}
    answer={**contract,**source_formula(p['recipe'],preferred,int.from_bytes(encoded,'little')),
            'source_read_preferred_va_hex':hex((preferred-4)&M64),'source_cursor_preferred_va_hex':hex((preferred-4)&M64),'source_cursor_rva':hex(rva)}
    assert record['result']==answer
    assert int(answer['rolling_key_hex'],16)>>32==preferred>>32
    target=(env['runtime_image_base']+int(answer['next_target_rva'],16))&M64
    residual=target if contract['dispatch_form'].endswith('_ret') else int(answer['rolling_key_hex'],16)
    tail=record['native_residual'];before=shadow_read(memory,F-8,8)
    assert (tail['offset_from_S'],tail['bytes'],number(tail['value'],env))==(F-8,8,residual)
    assert (tail['overwritten'] is None and before is None) or tail['overwritten'] is not None and number(tail['overwritten'],env)==before
    assert tail['purpose']==('native_dispatch_residual' if contract['dispatch_form'].endswith('_ret') else 'native_key_residual')
    shadow_store(memory,F-8,8,residual)
    state={'handler_rva':answer['next_target_rva'],'source_cursor_rva':hex(rva),'rolling_key_hex':answer['rolling_key_hex'],
           'saved_cursor_offset_from_S':saved+8,'frame_offset_from_S':F}
    assert record['output_state']==c['initial']['state']==state
    assert record['next_contract']=={k:contract[k] for k in ('mode','source_register','saved_cursor_register','key_register','target_register','dispatch_form')}
    assert flatten(c['initial']['memory'],env)==memory
    return memory,{'recipe':p['recipe'],'selected_preferred_pointer':hex(preferred),'source_read_rva':hex(rva),'source_word_hex':encoded.hex(),
                   'output_mode':c['mode'],'saved_advance_bytes':8,'native_residual_kind':contract['native_residual_kind'],'output_state':state}




def main():
    s=read(OUT/'summary.json')
    for summary in (s,):
        for item in summary['helper_hashes']+summary['dependencies']:assert sha(ROOT/item['path'])==item['sha256'],item['path']
    prior=read(ROOT/'artifacts/game-research/core-loader-masks/validation.json')
    assert prior['passed'] and prior['validator_sha256']==sha(TOOLS/'validate_loader_masks.py')
    for path,digest in prior['outputs_sha256'].items():assert sha(ROOT/path)==digest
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
    for path in paths:
        h=read(ROOT/path);reports[path]=h;g=h['graph'];p=h['recognition']
        assert (switch_model.recognize_switch(g) if path in switch_paths else model.recognize_following(g,h['mode']))==p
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
            expected=(42,'969717f369e41278606d64c8548e13c60c5b4dd43873e61c9e45e723775c2fa1') if p['recipe']=='resume_reverse_source_v1' else (38,'983464d2f435ad3161851132ea439b56113b34c14c93980d99c50297868f520e')
            assert (len(rows),hashlib.sha256(text.encode()).hexdigest())==expected
            contract=source_contract(p['recipe']);assert {k:p[k] for k in contract}==contract
            assert not any(r['mnemonic'] in ('pushfq','popfq') for r in rows)
            for kill in p['scratch_kills']:
                by_rva={r['rva']:i for i,r in enumerate(rows)}
                scratch=kill.get('last_scratch_rva',kill.get('scratch_rva'));full=kill['full_kill_rva']
                assert by_rva[scratch]<by_rva[full]
                ins=local[full];assert ins.mnemonic in ('mov','lea','pop') and ins.operands[0].size in (4,8)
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
                elif op=='cursor':new=saved-8;outputs=[(new,8,env['S']+saved,'saved_cursor_push')]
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
            assert state==c['frontier']['state'] and c['frontier']['reason']==('projection_step_bound' if is_fixture else 'no_reviewed_stage_recipe') and flatten(c['final_memory'],env)==memory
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
    for kind in ('resume_reverse_source_v1','resume_rdi_to_r10_reverse_v1'):
        for key in boundary_keys:
            for word in boundary_words:
                actual=switch_model.switch_dispatch(kind,key,word);expected=source_formula(kind,key,word)
                assert {k:actual[k] for k in expected}==expected
                assert {k:actual[k] for k in source_contract(kind)}==source_contract(kind)
                assert int(actual['rolling_key_hex'],16)>>32==key>>32
                assert actual['source_cursor_preferred_va_hex']==hex((key-4)&M64)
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
    new_regular=['r10_saved_dword_read_jmp_v1']+['r10_reverse_'+name for name in ('context_qword_transport_v1','constant_qword_push_v1','frame_qword_push_v1','stack_add64_flags_v1')]
    for kind in new_regular:
        h=reps[kind]
        for label in ('word_load','dispatch'):
            reject(kind+' internal immediate JMP before '+label,insert(h,label,'eb00'),'internal_block_control_transfer');control_rejects+=1
        reject(kind+' internal RET before word load',insert(h,'word_load','c3'),'internal_block_control_transfer');control_rejects+=1
        guarded='r9' if h['mode']=='r10_reverse' else 'r10'
        code='49ffc1' if guarded=='r9' else '49ffc2'
        reject(kind+' live '+guarded+' write',insert(h,'word_load',code),'live_register_write_mismatch' if kind=='r10_reverse_context_qword_transport_v1' else 'live_write_mismatch')
    h=reps['r10_saved_dword_read_jmp_v1']
    reject('JMP32 wrong QWORD read',replace(h,'indirect_load','488b1a'))
    reject('JMP32 wrong QWORD result store',replace(h,'result_store','498919'))
    reject('JMP32 pointer advances eight',replace(h,'saved_advance','4983c108'))
    reject('JMP32 live EBX overwritten',insert(h,'result_store','ffc3'),'live_write_mismatch')
    reject('JMP32 wrong terminal register',replace(h,'dispatch','ffe6'))
    read_direct=lambda graph:read_model.recognize_read(graph,'r10_forward')
    old_form=insert(replace(h,'dispatch','c3'),'dispatch','57');old_form['graph']['blocks'][-1]['stop']='return_target_unresolved'
    reject('JMP32 old PUSH RET form rejected by new rule',old_form,direct=read_direct)
    for kind in ('resume_reverse_source_v1','resume_rdi_to_r10_reverse_v1'):
        h=reps[kind]
        reject(kind+' internal immediate JMP',insert(h,'word_load','eb00'),'resume_switch_profile_or_location_mismatch',switch_model.recognize_switch)
        reject(kind+' extra RET before dispatch',insert(h,'dispatch','c3'),'resume_switch_profile_or_location_mismatch',switch_model.recognize_switch)
        reject(kind+' live key write',insert(h,'word_load','48ffc7'),'resume_switch_profile_or_location_mismatch',switch_model.recognize_switch)
        q=deepcopy(h);q['graph']['blocks'][0]['instructions'][0]['file_offset']='0x0'
        reject(kind+' changed PE location',q,'resume_switch_profile_or_location_mismatch',switch_model.recognize_switch)
        q=deepcopy(h);q['graph']['edges'].pop()
        reject(kind+' missing direct edge',q,'resume_switch_edge_count_mismatch',switch_model.recognize_switch)
        q=deepcopy(h);q['graph']['blocks'][-1]['stop']='test_unknown_stop'
        reject(kind+' terminal kind changed',q,'resume_switch_terminal_mismatch',switch_model.recognize_switch)
    assert control_rejects==3*len(new_regular) and len(negatives)==4*len(new_regular)+6+12
    assert len(resume_audits)==7 and len(refinement_audits)==6 and len(read32_audits)==1
    assert stats['base_sample_attempts']==128 and stats['accepted_mathematical_samples']+stats['alias_incompatible_samples_rejected']==128
    assert stats['alias_incompatible_samples_rejected']>0
    assert aliases['alias_known_byte_counts'][0]>0 and aliases['alias_known_byte_counts'][4]>0
    for summary in (s,):
        for item in summary['helper_hashes']+summary['dependencies']:assert sha(ROOT/item['path'])==item['sha256'],'Changed during validation: '+item['path']
    extra_output=[OUT/'partition.json']+[ROOT/r['return_report_file'] for r in manifest['carried_returns']]+[ROOT/r['parent_file'] for r in manifest['carried_returns']]
    result_record={'passed':True,'validator_sha256':sha(Path(__file__)),'active_cases':len(cases),'new_conditional_step_instances':sum(len(c['steps']) for c in cases),
      'different_native_instruction_addresses':len(native),'relative_edges':edges,'live_register_spans':spans,'retained_flags_spans':flags_spans,
      'metadata_adjustments':adjustments,'literal_repair_profiles_reviewed':repair_profiles,'fixed_reset_native_instructions':switch_native,
      'undefined_scratch_results_checked':undefined_scratch,'ss_qword_address_encoding_checks':ss_address_checks,'sib_qword_address_encoding_checks':sib_address_checks,
      'conditional_undefined_scratch_results_checked':conditional_undefined,'base_mathematical_samples_per_case':16,**stats,
      'known_stack_alias_byte_counts':dict(aliases['alias_known_byte_counts']),
      'formula_boundary_cases':formulas,'formula_case_counts':dict(formula_counts),'synthetic_negative_fixtures':negatives,'internal_control_rejection_checks':control_rejects,'recipe_case_counts':dict(recipe_counts),'frontiers':data_rows,
      'domain_partition_audit':partition_audit,'alias_environment_audit':alias_samples,'predicate_refinement_audit':refinement_audits,
      'source_switch_audit':resume_audits,'jmp_read32_audit':read32_audits,
      'independent_helpers':[{'path':rel(TOOLS/n),'sha256':sha(TOOLS/n)} for n in ('validate_loader_masks.py','validate_loader_bits.py','validate_loader_consumers.py','validate_loader_follow.py','validate_entry_role.py','validate_add32.py','validate_dword_read.py','validate_layout_chain.py','validate_source_forks.py','validate_mixed_width.py','validate_layout_transports.py','validate_core_static.py','validate_flag_flow.py','validate_branch_streams.py','validate_stack_values.py')],
      'outputs_sha256':{rel(p):sha(p) for p in [OUT/'summary.json']+[ROOT/m['path'] for m in s['cases']]+[ROOT/p for p in paths]+extra_output},
      'limits':'Conditional loader-state partitions and named-effect byte checks only. No live U/V reads, DLL execution, gameplay methods or performance claim.'}
    safe_json(result_record);(OUT/'validation.json').write_text(json.dumps(result_record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result_record.items() if k not in ('independent_helpers','outputs_sha256','synthetic_negative_fixtures','recipe_case_counts','frontiers','domain_partition_audit','alias_environment_audit','predicate_refinement_audit','source_switch_audit','jmp_read32_audit')},ensure_ascii=False))


if __name__=='__main__':main()
