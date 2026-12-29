"""Independent raw-byte and byte-shadow checks of loader value consumers."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
TOOLS=Path(__file__).parent
OUT=ROOT/'artifacts/game-research/core-loader-consumers'
sys.path[:0]=[str(TOOLS),str(TOOLS/'python')]
import capstone as cs
from capstone.x86 import X86_OP_IMM
from validate_core_static import manual_pe,independent_offset,safe_json
from validate_flag_flow import number,flatten,shadow_read,shadow_store,flag_word,random_word
from validate_layout_transports import family_writes
from validate_entry_role import load_environment
from validate_loader_follow import formula as old_formula
from validate_add32 import switch_formula
from stack_logic_model import term
import loader_consumers_model as model
import loader_boundary_model as boundary_model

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
    if kind=='r10_saved_dword_read_v2':
        n=swap32(~(word^(key&M32)^0x4c4c515b))
        n=swap32(rotate(n,32,31)+0x588c464f)
        return result(key,n,target)
    if kind=='reverse_nor64_flags_v1':
        n=rotate(rotate(-((word^(key&M32))+1),32,3)-1,32,31)
        return result(key,n,target)
    if kind=='rdi_dword_transport_v1':
        slot=rotate(operand^(key&255),8,7)^0x55
        slot=((((slot+0x80)%256)^0x6c)-1)%256
        slot=255-slot;intermediate=key^slot
        n=(-rotate(((word^(intermediate&M32))+0x340e226c)^0x20fe62fd,32,31))&M32
        n^=0x4a66503f
        return {**result(intermediate,n,target),'frame_offset_bytes':slot,'key_after_operand_hex':hex(intermediate)}
    if kind=='r10_dword_transport_v1':
        slot=(-rotate((operand^(key&255))-1,8,1))%256
        slot^=0xf9;intermediate=key^slot
        n=(-swap32(rotate(rotate(word^(intermediate&M32),32,31)-1,32,1)))&M32
        return {**result(intermediate,n,target),'frame_offset_bytes':slot,'key_after_operand_hex':hex(intermediate)}
    if kind=='rdi_nor64_pushret_v1':
        return old_formula('rdi_nor64_flags_v1',key,operand,word,target)
    return old_formula(kind,key,operand,word,target)


def read_origin_audit(attach):
    """Follow the pinned parent chain and prove the saved DWORD's last writer.

    This checks recorded named stores/copies and symbolic address transport;
    it does not treat a pointer-shaped integer as a new host-memory read.
    """
    chain=[]
    def pinned(path,digest,stage):
        p=ROOT/path;assert sha(p)==digest
        value=read(p);chain.append({'stage':stage,'path':rel(p),'sha256':digest})
        return value
    p30=pinned(attach['initial']['parent_file'],attach['initial']['parent_sha256'],'phase30')
    p29=pinned(p30['initial']['parent_file'],p30['initial']['parent_sha256'],'phase29')
    p28=pinned(p29['parent_file'],p29['parent_sha256'],'phase28')
    p27=pinned(p28['initial']['parent_file'],p28['initial']['parent_sha256'],'phase27')
    assert p30['id']==p29['id']=='dll-1' and p28['id']==p27['id']=='b0-a00'
    assert p30['initial']['memory']==p29['memory']
    # Phase28 prepares a source switch before its initial memory snapshot.
    # Its native residual is outside this DWORD and the retained high DWORD.
    switch=p28['initial']['source_switch'];assert switch is not None
    assert switch['native_residual']['offset_from_S']+switch['native_residual']['bytes']<=88
    source=p27['steps'][2]
    assert source['recipe']=='r10_saved_dword_write_v1' and source['input_state']['handler_rva']=='0x198363ec'
    address={'op':'address','base':'saved_stack_base','offset_bytes':88}
    zero={'op':'const','hex':'0x0'}
    assert term(source['value_reads'][0]['value'])==address
    assert source['value_reads'][1]['bytes']==4 and term(source['value_reads'][1]['value'])==zero
    write=source['effects'][0]
    assert (write['offset_from_S'],write['bytes'],write['purpose'],term(write['value']))==(88,4,'saved_dword_indirect_write',zero)
    assert sha(ROOT/source['handler_file'])==source['handler_sha256']
    no_write_checks=[]
    def untouched(stage,rows,start,size):
        count=0
        for row in rows:
            # These pinned segments contain no copy event; reject rather than
            # silently ignoring an unreviewed destination/unknown-byte clear.
            assert row.get('memory_copy') is None
            for effect in row['effects']+row.get('post_copy_effects',[]):
                at,n=effect['offset_from_S'],effect['bytes']
                assert at+n<=start or start+size<=at,(stage,row['step'],start,size,effect)
                count+=1
        no_write_checks.append({'stage':stage,'steps':[r['step'] for r in rows],
            'offset_from_S':start,'bytes':size,'nonoverlapping_effects':count,'copy_events':0})
    untouched('phase27-after-DWORD-write',p27['steps'][3:],88,8)
    untouched('phase28',p28['steps'],88,8)
    untouched('phase30',p30['steps'],88,8)
    high={'op':'extract','arg':{'op':'opaque','symbol':'snapshot(pushfq@0x197c549f)'},'lsb':32,'bits':32}
    for snapshot in (p27['final_memory'],p28['initial']['memory'],p28['final_memory'],p29['memory'],p30['initial']['memory'],p30['final_memory'],attach['initial']['memory']):
        assert snapshot['88']['bytes']==snapshot['92']['bytes']==4
        assert term(snapshot['88']['value'])==zero and term(snapshot['92']['value'])==high
    # Address construction and each later transport use exact S-relative terms.
    base={'op':'address','base':'saved_stack_base','offset_bytes':-1520}
    base_store=p28['steps'][15]['effects'][0]
    assert (base_store['offset_from_S'],base_store['bytes'],term(base_store['value']))==(-2032,8,base)
    untouched('phase28-base-address-retained',p28['steps'][16:],-2032,8)
    untouched('phase30-before-base-read',p30['steps'][:10],-2032,8)
    assert term(p29['memory']['-2032']['value'])==base
    ten,eleven,twelve=[p30['steps'][i] for i in (10,11,12)]
    assert (ten['value_reads'][0]['offset_from_S'],term(ten['value_reads'][0]['value']))==(-2032,base)
    assert (ten['effects'][0]['offset_from_S'],term(ten['effects'][0]['value']))==(-1608,base)
    assert (eleven['effects'][0]['offset_from_S'],term(eleven['effects'][0]['value']))==(-1616,{'op':'const','hex':'0x648'})
    untouched('phase30-base-to-add',p30['steps'][11:12],-1608,8)
    assert [term(r['value']) for r in twelve['value_reads']]==[{'op':'const','hex':'0x648'},base]
    assert -1520+0x648==88 and (twelve['effects'][0]['offset_from_S'],term(twelve['effects'][0]['value']))==(-1608,address)
    pointer_hops=[]
    for previous,step,source_offset,destination in [(12,14,-1608,-2104),(14,49,-2104,-1736),(49,58,-1736,-2048),(58,79,-2048,-1616)]:
        untouched('phase30-pointer-retained',p30['steps'][previous+1:step],source_offset,8)
        row=p30['steps'][step];read_value=row['value_reads'][0];effect=row['effects'][0]
        assert (read_value['offset_from_S'],read_value['bytes'],term(read_value['value']))==(source_offset,8,address)
        assert (effect['offset_from_S'],effect['bytes'],term(effect['value']))==(destination,8,address)
        assert sha(ROOT/row['handler_file'])==row['handler_sha256']
        pointer_hops.append({'step':step,'handler_rva':row['input_state']['handler_rva'],'read_offset_from_S':source_offset,
            'write_offset_from_S':destination,'bytes':8,'value_term':address,'handler_file':row['handler_file'],'handler_sha256':row['handler_sha256']})
    untouched('phase30-pointer-to-new-read',p30['steps'][80:],-1616,8)
    assert term(attach['initial']['memory']['-1616']['value'])==address
    first=attach['steps'][0]
    assert first['recipe']=='r10_saved_dword_read_v2'
    assert [(r['offset_from_S'],r['bytes'],term(r['value'])) for r in first['value_reads']]==[(-1616,8,address),(88,4,zero)]
    assert [(e['offset_from_S'],e['bytes']) for e in first['effects']]==[(-1612,4),(-2120,8)]
    assert first['effects'][1]['purpose']=='native_dispatch_residual'
    low,constant,upper,joined=[attach['steps'][i] for i in (1,2,3,4)]
    assert low['recipe']==upper['recipe']=='r10_dword_transport_v1'
    assert (low['effects'][0]['offset_from_S'],low['effects'][0]['bytes'],term(low['effects'][0]['value']))==(-2064,4,zero)
    assert constant['recipe']=='r10_constant_dword_v1' and constant['result']['decoded_value_u32']==0
    assert (upper['effects'][0]['offset_from_S'],upper['effects'][0]['bytes'],term(upper['effects'][0]['value']))==(-2060,4,zero)
    assert joined['recipe']=='r10_frame_qword_v1'
    assert (joined['value_reads'][0]['offset_from_S'],joined['value_reads'][0]['bytes'],term(joined['value_reads'][0]['value']))==(-2064,8,zero)
    return {'parent_chain':chain,'read_handler_rva':first['input_state']['handler_rva'],'read_width_bytes':4,
        'source_address_term':address,'source_last_write':{'stage':'phase27','step':2,'handler_rva':'0x198363ec',
            'handler_file':source['handler_file'],'handler_sha256':source['handler_sha256'],'effect':write},
        'pointer_base_store':{'stage':'phase28','step':15,'effect':base_store},
        'pointer_construction':{'stage':'phase30','steps':[10,11,12],'base_offset_from_S':-1520,'added_literal_hex':'0x648','result_offset_from_S':88},
        'pointer_hops':pointer_hops,'retention_checks':no_write_checks,'preserved_high_dword_term':high,
        'result_zero_width_bytes':4,'claim_full_qword_zero':False,'actual_host_or_game_read':False,
        'separate_later_zero_qword_assembly':{'stage':'phase31','read_zero_transport_step':1,'decoded_zero_step':2,
            'decoded_zero_transport_step':3,'qword_read_step':4,'frame_offset_bytes':48,
            'low_dword_offset_from_S':-2064,'high_dword_offset_from_S':-2060,'result_bytes':8,'value_hex':'0x0'}}


def main():
    s=read(OUT/'summary.json')
    for item in s['helper_hashes']+s['dependencies']:assert sha(ROOT/item['path'])==item['sha256'],item['path']
    prior=read(ROOT/'artifacts/game-research/core-loader-follow/validation.json')
    assert prior['passed'] and prior['validator_sha256']==sha(TOOLS/'validate_loader_follow.py')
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
    assert len(cases)==7 and {(c['constraints']['reason'],c['condition']['predicate_bit']) for c in cases}=={(1,None)}|{(r,b) for r in (0,2,3) for b in (0,1)}
    paths=sorted({r['handler_file'] for c in cases for r in c['steps']}|{c['frontier']['handler_file'] for c in cases})
    reports={};native={};edges=spans=flags_spans=adjustments=repair_profiles=switch_native=0
    for path in paths:
        h=read(ROOT/path);reports[path]=h;g=h['graph'];p=h['recognition']
        assert model.recognize_following(g,h['mode'])==p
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
        if p['recipe']=='r10_source_reset_v1':
            rows=[r for b in g['blocks'] for r in b['instructions']]
            text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
            assert len(rows)==48 and hashlib.sha256(text.encode()).hexdigest()=='461c9ad86b00f1e847ab7fcc6d174feb931f4e04f4ada780a7aa5d6f95850694'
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
            q=p['repair_profile'];rows=[r for name in q['block_rvas'] for r in blocks[name]['instructions']]
            text='\n'.join('|'.join((r['rva'],r['bytes'],r['mnemonic'],r['operands'])) for r in rows)
            expected=(36,'39538feca651dd2582ac51faa39ed5b86f479933239c2874b582e0c4d55a9234') if q['kind']=='literal_r10_target_frame_repair_v1' else (29,'1907b29a27f7bfb9ed908efd0c5bd8a7c395f557a2fbaac7c699e0a599dc6937')
            assert (len(rows),hashlib.sha256(text.encode()).hexdigest())==expected;repair_profiles+=1
        for dependency in p.get('reused_decoder_dependencies',[]):
            assert sha(ROOT/dependency['path'])==dependency['sha256']
    stats=Counter();aliases={'alias_known_byte_counts':Counter()};recipe_counts=Counter();data_rows=[];mask_rows={};merge_rows={}
    for meta,c in zip(s['cases'],cases):
        assert sha(ROOT/meta['path'])==meta['sha256']
        parent=read(ROOT/c['initial']['parent_file']);assert sha(ROOT/c['initial']['parent_file'])==c['initial']['parent_sha256']
        reason=c['constraints']['reason'];mode=c['mode'];bit=c['condition']['predicate_bit']
        assert c['S_mod16']==0 and c['boolean_value']==int(reason!=1)
        assert c['initial']['symbol_definitions']==parent['symbol_definitions'] and c['initial']['memory']==parent['final_memory']
        assert c['condition']==parent['condition'] and c['constraints']==parent['constraints']
        assert len(c['steps'])==meta['projected_steps']
        assert c['initial']['state']==parent['frontier']['state'] and c['mode']==parent['mode']
        assert all(c['symbol_definitions'][name]==definition for name,definition in parent['symbol_definitions'].items())
        assert not c['conditional_external_reads'] and not any(r['conditional_external_read'] for r in c['steps'])
        for sample in range(16):
            env=load_environment(parent,reason,sample,parent['symbol_definitions'],aliases)
            memory=flatten(parent['final_memory'],env);state=parent['frontier']['state'];stats['initial_shadow_bytes']+=len(memory)
            for j,row in enumerate(c['steps']):
                assert row['step']==j and row['input_state']==state
                h=reports[row['handler_file']];p=h['recognition'];kind=row['recipe'];op=row['named_operation'];width=row['operand_bytes'];size=row['value_bytes']
                assert sha(ROOT/row['handler_file'])==row['handler_sha256'] and p['recipe']==kind and h['root_rva']==state['handler_rva']
                cursor=int(state['source_cursor_rva'],16);saved,F=state['saved_cursor_offset_from_S'],state['frame_offset_from_S'];reverse=mode in ('reverse','rdi_reverse')
                if op=='source_reset':
                    pointer=shadow_read(memory,saved,8);preferred=(pointer-random_word('DIR64_load_delta',env))&M64
                    assert preferred==int(row['source_reset']['preferred_pointer_hex'],16)
                    source_rva=preferred-int(pe['image_base'],16);positions=[(source_rva,4)]
                else:positions=([(cursor-width,width)] if width else [])+[(cursor-width-4,4)] if reverse else ([(cursor,width)] if width else [])+[(cursor+width,4)]
                assert len(positions)==len(row['source_reads'])
                for r,(rva,n) in zip(row['source_reads'],positions):
                    pos=independent_offset(pe,rva,n);assert (r['rva'],r['bytes'],int(r['file_offset'],16),r['raw_hex'])==(hex(rva),n,pos,raw[pos:pos+n].hex())
                operand=int.from_bytes(bytes.fromhex(row['source_reads'][0]['raw_hex']),'little') if width else None
                word=int.from_bytes(bytes.fromhex(row['source_reads'][-1]['raw_hex']),'little')
                expected=switch_formula(preferred,word) if op=='source_reset' else formula(kind,int(state['rolling_key_hex'],16),operand,word,int(state['handler_rva'],16))
                assert row['result']==expected,(c['id'],j,kind)
                expected_reads=[]
                if op=='constant':
                    value=int(expected['decoded_value_hex'],16) if size==8 else expected['decoded_value_u32'];new=saved-size
                    outputs=[(new,size,value,'constant_push')]
                elif op=='cursor':new=saved-8;outputs=[(new,8,env['S']+saved,'saved_cursor_push')]
                elif op=='saved_read':
                    pointer_record=row['value_reads'][0]['value'];address=term(pointer_record)
                    assert address.get('op')=='address' and address.get('base')=='saved_stack_base'
                    at=address['offset_bytes'];pointer=shadow_read(memory,saved,8)
                    assert pointer==env['S']+at
                    value=shadow_read(memory,at,8);assert value is not None
                    expected_reads=[(saved,8,pointer),(at,8,value)];new=saved
                    outputs=[(new,8,value,'saved_indirect_qword')];stats['saved_qword_read_checks']+=1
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
                    if kind=='r10_saved_dword_read_v2' and j==0:
                        assert reason==1 and (saved,F,at,value,new)==(-1616,-2112,88,0,-1612)
                        assert row['source_reads'][0]['raw_hex']=='a4ce963c'
                        assert expected['next_target_rva']=='0x19801e93'
                        stats['initial_S88_zero_read_checks']+=1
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
                    if op=='nor' and ((mode=='reverse' and j==0) or (mode=='rdi_reverse' and j==3)):
                        assert bit==(0 if mode=='reverse' else 1) and a==b and value==a^M64
                        inputs=[term(x['value']) for x in row['value_reads']]
                        assert inputs[0]==inputs[1] and inputs[0]['op']=='opaque'
                        old_definition=parent['symbol_definitions'][inputs[0]['symbol']]
                        assert old_definition['kind']=='addition_flags32'
                        assert old_definition['record']['source']=='pushfq_after_add32'
                        assert ((value>>6)&1)==(1-((a>>6)&1))
                        stats['old_ADD32_flags_nor64_checks']+=1
                    result_term=term(row['effects'][0]['value'])
                    if op=='nor' and ((mode=='reverse' and j==3) or (mode=='rdi_reverse' and j==6)):
                        inputs=[term(x['value']) for x in row['value_reads']]
                        assert inputs[0]=={'op':'const','hex':'0xfffffffffffff7ea'}
                        assert inputs[1]['op']=='not' and inputs[1]['arg']['op']=='opaque'
                        symbol=inputs[1]['arg']['symbol'];definition=parent['symbol_definitions'][symbol]
                        assert definition['kind']=='addition_flags32' and definition['record']['source']=='pushfq_after_add32'
                        assert result_term=={'op':'and','args':[{'op':'const','hex':'0x815'},{'op':'opaque','symbol':symbol}]}
                        assert value==env[symbol]&0x815
                        assert [i for i in range(64) if (0x815>>i)&1]==[0,2,4,11]
                        stats['old_ADD32_flags_mask_checks']+=1
                        mask_rows.setdefault(c['id'],{'case':c['id'],'step':j,'sourceFlagsSymbol':symbol,
                            'sourceDefinitionKind':definition['kind'],'mask':'0x815','selected_bits':[0,2,4,11],
                            'selected_bit_names':['CF','PF','AF','OF'],'actualresultterm':result_term,'samples':0})['samples']+=1
                    if op=='add' and mode=='rdi_reverse' and j==16:
                        lhs,rhs=[term(x['value']) for x in row['value_reads']]
                        assert lhs['op']==rhs['op']=='and'
                        assert lhs['args'][0]=={'op':'const','hex':'0xfffffffffffff7ea'} and rhs['args'][0]=={'op':'const','hex':'0x815'}
                        new_symbol=lhs['args'][1]['symbol'];old_symbol=rhs['args'][1]['symbol']
                        assert lhs['args'][1]['op']==rhs['args'][1]['op']=='opaque'
                        assert parent['symbol_definitions'][new_symbol]['kind']=='logical_flags32'
                        assert parent['symbol_definitions'][new_symbol]['record']['source']=='pushfq_after_nor32'
                        assert old_symbol==mask_rows[c['id']]['sourceFlagsSymbol']
                        assert a&b==0 and value==(a|b)==((env[old_symbol]&0x815)|(env[new_symbol]&(M64^0x815)))
                        assert result_term=={'op':'or','args':[rhs,lhs]}
                        stats['disjoint_flags_merge_checks']+=1
                        merge_rows.setdefault(c['id'],{'case':c['id'],'step':j,'transport_step':18,
                            'masked_source_symbol':old_symbol,'complement_source_symbol':new_symbol,'mask':'0x815',
                            'actualresultterm':result_term,'disjoint':True,'samples':0})['samples']+=1
                elif op in ('transport','frame'):
                    at=F+expected['frame_offset_bytes'] if op=='frame' else saved;value=shadow_read(memory,at,size);assert value is not None
                    expected_reads=[(at,size,value)];new=saved-size if op=='frame' else saved+size
                    outputs=[(new if op=='frame' else F+expected['frame_offset_bytes'],size,value,'frame_value_push' if op=='frame' else 'frame_transport_'+str(size)+'B')]
                    if size==4:
                        stats['dword_transport_checks']+=1
                        if kind=='rdi_dword_transport_v1' and j==0:
                            assert bit==1 and value==reason and (saved,F,expected['frame_offset_bytes'])==(76,-448,40)
                            assert term(row['value_reads'][0]['value'])=={'op':'const','hex':hex(reason)}
                            stats['notification_dword_transport_checks']+=1
                    if mode=='rdi_reverse' and j==18:
                        merge=merge_rows[c['id']]
                        assert op=='transport' and size==8 and term(row['value_reads'][0]['value'])==merge['actualresultterm']
                        assert (at,F+expected['frame_offset_bytes'])==(72,-360)
                        stats['merged_flags_transport_checks']+=1
                elif op=='source_reset':
                    field=int(p['delta_field_rva'],16)
                    assert row['source_reset']['relocation']=={'field_rva':hex(field),'type':10,'raw_hex':'00'*8,'file_offset':hex(independent_offset(pe,field,8))}
                    assert row['source_reset']['next_contract']=={k:p[k] for k in ('mode','source_register','saved_cursor_register','key_register','target_register','dispatch_form')}
                    new=saved+8;outputs=[];expected_reads=[(saved,8,pointer)];stats['source_reset_checks']+=1
                else:raise AssertionError('Missing independently reviewed operation '+op)
                assert len(expected_reads)==len(row['value_reads'])
                for r,(at,n,value) in zip(row['value_reads'],expected_reads):
                    assert (r['offset_from_S'],r['bytes'],number(r['value'],env))==(at,n,value);stats['shadow_value_reads']+=1
                if row['branch_condition']:
                    condition=row['branch_condition'];diff=new-F-320
                    assert diff>0 and (condition['difference_bytes'],condition['CF'],condition['ZF'],condition['JA_taken'],condition['new_frame_offset_from_S'])==(diff,0,0,True,F)
                    stats['geometry_ja_checks']+=1
                assert row['frame_repair'] is None and row['memory_copy'] is None and row['post_copy_effects']==[]
                ret=p['dispatch_form'].endswith('_ret');tail=(env['runtime_image_base']+int(expected['next_target_rva'],16))&M64 if ret else int(expected['rolling_key_hex'],16)
                outputs.append((F-8,8,tail,'native_dispatch_residual' if ret else 'native_key_residual'))
                assert len(outputs)==len(row['effects'])
                preserved_low_pointer=shadow_read(memory,saved,4) if kind=='r10_saved_dword_read_v2' else None
                for r,(at,n,value,purpose) in zip(row['effects'],outputs):
                    assert (r['offset_from_S'],r['bytes'],r['purpose'],number(r['value'],env))==(at,n,purpose,value)
                    before=shadow_read(memory,at,n)
                    assert (before is None and r['overwritten'] is None) or r['overwritten'] is not None and number(r['overwritten'],env)==before
                    shadow_store(memory,at,n,value);stats['shadow_store_checks']+=1
                if kind=='r10_saved_dword_read_v2':
                    assert shadow_read(memory,saved,4)==preserved_low_pointer
                    stats['read32_preserved_pointer_low_dword_checks']+=1
                state={'handler_rva':expected['next_target_rva'],'source_cursor_rva':hex(source_rva+4 if op=='source_reset' else cursor+(-width-4 if reverse else width+4)),
                       'rolling_key_hex':expected['rolling_key_hex'],'saved_cursor_offset_from_S':new,'frame_offset_from_S':F}
                assert row['output_state']==state;stats['conditional_step_checks']+=1
                if sample==0:recipe_counts[kind]+=1
            assert state==c['frontier']['state'] and c['frontier']['reason']=='no_reviewed_stage_recipe' and flatten(c['final_memory'],env)==memory
        data_rows.append({'id':c['id'],'reason':reason,'steps':len(c['steps']),'next':c['frontier']['state']})
    formulas=0
    for kind,fn in (('r10_saved_dword_read_v2',model.r10_read32_dispatch),('reverse_nor64_flags_v1',boundary_model.reverse_nor64_dispatch),('rdi_nor64_pushret_v1',boundary_model.rdi_nor_dispatch)):
        for key in (0,1,255,256,1<<63,M64):
            for word in (0,1,0x7fffffff,0x80000000,M32):
                assert fn(key,word,0x197c0000)==formula(kind,key,None,word,0x197c0000)
                formulas+=1
    for kind,fn in (('rdi_dword_transport_v1',boundary_model.rdi_transport32_dispatch),('r10_dword_transport_v1',boundary_model.r10_transport32_dispatch)):
        for key in (0,1,255,256,0x100000001,M64):
            for operand in range(256):
                for word in (0,M32):
                    value=fn(key,operand,word,0x197c0000)
                    assert value==formula(kind,key,operand,word,0x197c0000)
                    assert int(value['rolling_key_hex'],16)>>32==key>>32
                    formulas+=1
    # Each new recipe must reject changed widths and active value/flags clobbers.
    reps={}
    for h in reports.values():
        if h['recognition']['supported']:reps.setdefault(h['recognition']['recipe'],h)
    negatives=[]
    def reject(label,h,expected_reason=None):
        proof=model.recognize_following(h['graph'],h['mode']);assert not proof['supported'],label
        if expected_reason is not None:assert proof['reason']==expected_reason,(label,proof)
        else:assert proof['reason']!='internal_block_control_transfer',(label,proof)
        negatives.append({'label':label,'reason':proof['reason']})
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
    h=reps['r10_saved_dword_read_v2']
    q=deepcopy(h);q['graph']['truncated']=True;reject('r10-read32:bound',q)
    reject('r10-read32:extra-store',insert(h,'word_xor','488918'))
    reject('r10-read32:extra-push',insert(h,'word_xor','56'))
    reject('r10-read32:pointer-clobber',insert(h,'indirect_load','33d2'))
    reject('r10-read32:value-clobber',insert(h,'result_store','33db'))
    reject('r10-read32:wrong-width',replace(h,'indirect_load','488b1a'))
    reject('r10-read32:wrong-advance',replace(h,'saved_advance','4981c108000000'))
    for kind in ('reverse_nor64_flags_v1','rdi_dword_transport_v1','rdi_nor64_pushret_v1','r10_dword_transport_v1'):
        h=reps[kind];q=deepcopy(h);q['graph']['truncated']=True;reject(kind+':bound',q)
        reject(kind+':extra-store',insert(h,'word_xor','488918'))
        reject(kind+':extra-push',insert(h,'word_xor','56'))
    h=reps['reverse_nor64_flags_v1']
    reject('reverse-nor64:saved-flags-clobber',insert(h,'flags_save','f9'))
    reject('reverse-nor64:left-clobber',insert(h,'value_logic','33d2'))
    reject('reverse-nor64:wrong-width',replace(h,'left_load','418b10'))
    h=reps['rdi_dword_transport_v1']
    reject('rdi-transport32:offset-clobber',insert(h,'frame_store','33c0'))
    reject('rdi-transport32:value-clobber',insert(h,'frame_store','33db'))
    reject('rdi-transport32:wrong-width',replace(h,'source_load','498b18'))
    reject('rdi-transport32:wrong-advance',replace(h,'saved_advance','4981c008000000'))
    h=reps['rdi_nor64_pushret_v1']
    reject('rdi-nor64:saved-flags-clobber',insert(h,'flags_save','f9'))
    reject('rdi-nor64:left-clobber',insert(h,'value_logic','33f6'))
    h=reps['r10_dword_transport_v1']
    reject('r10-transport32:offset-clobber',insert(h,'frame_store','33d2'))
    reject('r10-transport32:value-clobber',insert(h,'frame_store','33db'))
    reject('r10-transport32:wrong-width',replace(h,'source_load','498b19'))
    reject('r10-transport32:wrong-advance',replace(h,'saved_advance','4981c108000000'))
    # Both actually reached NOR tails and R10 transport roots must reject a
    # different target register, not just a representative recipe instance.
    checked_tail_forms=set()
    for h in reports.values():
        p=h['recognition']
        if not p.get('supported') or p['recipe'] not in ('reverse_nor64_flags_v1','rdi_nor64_pushret_v1','r10_dword_transport_v1'):continue
        signature=(p['recipe'],p['dispatch_form'])
        if signature in checked_tail_forms:continue
        checked_tail_forms.add(signature)
        reject(p['recipe']+':'+p['dispatch_form']+':wrong-target',replace(h,'dispatch','41ffe3'))
    # Properly decoded transfer bytes inside a claimed basic block must be
    # rejected before role matching. This specifically prevents a skipped
    # native checkpoint from being counted as an executed effect.
    control_rejects=0
    for kind in ('r10_saved_dword_read_v2','reverse_nor64_flags_v1','rdi_dword_transport_v1','rdi_nor64_pushret_v1','r10_dword_transport_v1'):
        h=reps[kind]
        reject(kind+':internal-immediate-jmp',insert(h,'word_xor','e900000000'),'internal_block_control_transfer');control_rejects+=1
        if 'dispatch_push' in h['recognition']['checkpoints']:
            reject(kind+':jmp-before-dispatch-push',insert(h,'dispatch_push','e900000000'),'internal_block_control_transfer');control_rejects+=1
            reject(kind+':jmp-between-dispatch-push-ret',insert(h,'dispatch','e900000000'),'internal_block_control_transfer');control_rejects+=1
    h=reps['r10_saved_dword_read_v2']
    for label,code in [('conditional-jump','7500'),('loop','e200'),('early-ret','c3')]:
        reject('r10-read32:internal-'+label,insert(h,'word_xor',code),'internal_block_control_transfer');control_rejects+=1
    origin=read_origin_audit(next(c for c in cases if c['constraints']['reason']==1))
    assert len(mask_rows)==6 and len(merge_rows)==3
    result_record={'passed':True,'validator_sha256':sha(Path(__file__)),'cases':7,'new_conditional_step_instances':sum(len(c['steps']) for c in cases),
      'different_native_instruction_addresses':len(native),'relative_edges':edges,'live_register_spans':spans,'retained_flags_spans':flags_spans,
      'metadata_adjustments':adjustments,'literal_repair_profiles_reviewed':repair_profiles,'fixed_reset_native_instructions':switch_native,
      'mathematical_samples_per_case':16,**stats,'known_stack_alias_byte_counts':dict(aliases['alias_known_byte_counts']),
      'formula_boundary_cases':formulas,'synthetic_negative_fixtures':negatives,'internal_control_rejection_checks':control_rejects,'recipe_case_counts':dict(recipe_counts),'frontiers':data_rows,
      'read_origin_audit':origin,'flags_mask_audit':{'mask_rows':list(mask_rows.values()),'merge_rows':list(merge_rows.values()),
          'limits':'These are saved integer flags words. The merged word is transported to a saved frame slot; no POPFQ or higher-level gameplay meaning is asserted.'},
      'independent_helpers':[{'path':rel(TOOLS/n),'sha256':sha(TOOLS/n)} for n in ('validate_loader_follow.py','validate_entry_role.py','validate_add32.py','validate_dword_read.py','validate_layout_chain.py','validate_source_forks.py','validate_mixed_width.py','validate_layout_transports.py','validate_core_static.py','validate_flag_flow.py','validate_branch_streams.py')],
      'outputs_sha256':{rel(p):sha(p) for p in [OUT/'summary.json']+[ROOT/m['path'] for m in s['cases']]+[ROOT/p for p in paths]},
      'limits':'Seven conditional standard-loader continuations; counts refer to named-effect instances. No actual U/V read, DLL execution, arbitrary native interpretation, restored combat method/window or performance proof.'}
    safe_json(result_record);(OUT/'validation.json').write_text(json.dumps(result_record,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result_record.items() if k not in ('independent_helpers','outputs_sha256','synthetic_negative_fixtures','recipe_case_counts','frontiers','read_origin_audit','flags_mask_audit')},ensure_ascii=False))


if __name__=='__main__':main()
