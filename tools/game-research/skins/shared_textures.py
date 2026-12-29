"""Targeted shared texture extraction from a read-only installed resource.

Reads the complete source only for its streaming fingerprints. Decompresses
only CAB metadata and the blocks intersecting three explicit texture ranges.
No game DLLs, no game execution, no output beside the isolated research folder.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

BASE = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(BASE/'tools/game-research/python'), str(Path(__file__).parent)]
import lz4.block
import skin_probe

OUT = BASE/'artifacts/game-research/chain-sword-star/shared-textures'
BUNDLE = 'c/o/common_item3_res'
SOURCE = skin_probe.ROOT/'NarakaBladepoint_Data/StreamingAssets'/BUNDLE
PREFIX = 'assets/res/item/weapon_total/chainsword/wp_chainsword_bingjian/materials/'
TARGETS = [PREFIX+'wp_chainsword_bingjian'+suffix+'.png' for suffix in ('_d','_mask','_nx')]
MIB = 1024*1024


def sha(data): return hashlib.sha256(data).hexdigest()


def write(name, data):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT/name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def directory(index_context=None):
    # Verify reused evidence without writing skin_probe's parent output files.
    appres = skin_probe.ROOT/'NarakaBladepoint_Data/StreamingAssets/AppRes.info'
    if index_context is None:
        index = (skin_probe.COMBAT/'appres-index.dat').read_bytes()
        index_audit = json.loads((skin_probe.COMBAT/'index-audit.json').read_text('utf-8'))
        if sha(index) != index_audit['entry_sha256']:
            raise ValueError('Reused derived index fingerprint changed')
        index_hash = hashlib.sha256()
        with appres.open('rb') as f:
            for chunk in iter(lambda:f.read(MIB), b''): index_hash.update(chunk)
        if index_hash.hexdigest() != index_audit['sha256']:
            raise ValueError('Installed AppRes differs from the reused index')
    else:
        # Internal batch callers verify immutable bytes and installed fingerprints
        # once, then retain the same source-stat guard for every resource.
        index, index_audit, verified_stat = index_context
        current_stat = appres.stat()
        if (current_stat.st_size, current_stat.st_mtime_ns) != verified_stat:
            raise ValueError('Installed AppRes changed during the batch')
    write('index-audit.json', index_audit)
    record = skin_probe.bundle_record(index, BUNDLE)
    found = [x for x in record['assets'] if x['path'] in TARGETS]
    if len(found) != len(TARGETS): raise ValueError('Explicit paths missing from selected index record')
    stat = SOURCE.stat()
    if stat.st_size != record['declared_size'] or stat.st_size > 2*1024*MIB:
        raise ValueError('Source outside selected bounded sample')
    h, m = hashlib.sha256(), hashlib.md5()
    with SOURCE.open('rb') as f:
        for chunk in iter(lambda:f.read(MIB), b''): h.update(chunk); m.update(chunk)
        f.seek(0); header = f.read(4096)
    if m.hexdigest() != record['index_hash_second_md5']: raise ValueError('Source MD5 mismatch')
    if header[:12] != bytes.fromhex('151e1c0d0d23210000000007'): raise ValueError('Unknown header')
    cursor = header.index(0,12)+1
    end = header.index(0,cursor)
    engine = header[cursor:end].decode('ascii')
    total, comp, dec, flags = struct.unpack_from('>QIII',header,end+1)
    comp -= 150; dec -= 130
    if not 0 < comp <= 4*MIB or not 0 < dec <= 4*MIB or dec%4096:
        raise ValueError('Directory bounds exceeded')
    start = (4096+comp+4095)//4096*4096
    directory_padding=start-4096-comp
    if flags!=0x246:raise ValueError('Header flags changed')
    if total==stat.st_size+30:
        total_relation='source_size_plus_30'
    elif 0<comp<=4096 and total==stat.st_size+30-directory_padding:
        total_relation='source_size_plus_30_minus_directory_zero_padding'
    else:raise ValueError('Header total outside two verified relations')
    with SOURCE.open('rb') as f:
        f.seek(4096); packed=f.read(comp); padding=f.read(start-4096-comp)
    info = lz4.block.decompress(packed,uncompressed_size=dec)
    if len(info)!=dec or any(padding): raise ValueError('Directory size/padding mismatch')
    count, = struct.unpack_from('>I',info,16)
    if count > 200000 or 24+count*10>len(info): raise ValueError('Block count out of bounds')
    blocks=[]; disk=start; decoded=0
    for i in range(count):
        us,cs,fl=struct.unpack_from('>IIH',info,20+i*10)
        if max(us,cs)>16*MIB or min(us,cs)<=0 or fl not in (0,6):
            raise ValueError('Unsupported or oversized block')
        aligned=(cs+4095)//4096*4096
        blocks.append({'block':i,'file_offset':disk,'compressed_bytes':cs,
                       'aligned_bytes':aligned,'decoded_offset':decoded,'decoded_bytes':us,'flags':fl})
        disk+=aligned; decoded+=us
    if disk!=stat.st_size or decoded>8*1024*MIB: raise ValueError('Block ends outside bounds')
    cursor=20+count*10; count,=struct.unpack_from('>I',info,cursor);cursor+=4
    if count>256: raise ValueError('Node count out of bounds')
    nodes=[];covered=0
    for _ in range(count):
        offset,size,fl=struct.unpack_from('>QQI',info,cursor);cursor+=20
        end=info.index(0,cursor);name=info[cursor:end].decode('ascii');cursor=end+1
        if not re.fullmatch(r'CAB-[0-9a-f]{32}(?:\.resS|\.resource)?',name): raise ValueError('Unknown node name')
        if offset!=covered: raise ValueError('Node gap or overlap')
        covered+=size
        nodes.append({'offset':offset,'bytes':size,'flags':fl,'name':name})
    if covered!=decoded or any(info[cursor:]): raise ValueError('Node coverage/tail mismatch')
    result={'source':str(SOURCE),'source_bytes':stat.st_size,'source_sha256':h.hexdigest(),
            'source_md5':m.hexdigest(),'source_mtime_ns':stat.st_mtime_ns,'bundle':BUNDLE,
            'index_data_bundle_offset':record['index_data_bundle_offset'],'target_index_paths':found,
            'engine_in_header':engine,'directory_sha256':sha(info),'directory_compressed_bytes':comp,
            'declared_total':total,'declared_total_relation':total_relation,'directory_zero_padding_bytes':directory_padding,
            'directory_decoded_bytes':dec,'blocks':blocks,'nodes':nodes,'total_decoded':decoded,
            'file_end_exact':True,'directory_only':True}
    write('directory-audit.json',result)
    return result


def ranges_to_bytes(audit, ranges, label):
    """Small explicit ranges, each max 128 MiB; decompression max 16 MiB/block."""
    if any(size<=0 or size>128*MIB or start<0 or start+size>audit['total_decoded']
           for start,size in ranges): raise ValueError('Requested range out of bounds')
    if sum(size for _,size in ranges)>256*MIB: raise ValueError('Range total exceeds memory limit')
    results=[bytearray() for _ in ranges]; used=[]
    with SOURCE.open('rb') as f:
        for b in audit['blocks']:
            a=b['decoded_offset']; z=a+b['decoded_bytes']
            if not any(max(a,s)<min(z,s+n) for s,n in ranges): continue
            f.seek(b['file_offset']); packed=f.read(b['compressed_bytes'])
            padding=f.read(b['aligned_bytes']-b['compressed_bytes'])
            if len(packed)!=b['compressed_bytes'] or any(padding): raise ValueError('Block read/padding failed')
            decoded=packed if b['flags']==0 else lz4.block.decompress(packed,uncompressed_size=b['decoded_bytes'])
            if len(decoded)!=b['decoded_bytes']: raise ValueError('Decoded length mismatch')
            used.append({**b,'decoded_sha256':sha(decoded)})
            for result,(s,n) in zip(results,ranges):
                left=max(a,s);right=min(z,s+n)
                if left<right: result.extend(decoded[left-a:right-a])
    if any(len(result)!=n for result,(_,n) in zip(results,ranges)): raise ValueError('Range coverage failed')
    if SOURCE.stat().st_mtime_ns!=audit['source_mtime_ns']: raise ValueError('Source changed during extraction')
    write(label+'-block-audit.json',{'source_sha256':audit['source_sha256'],'ranges':ranges,'blocks':used})
    return results


def export(audit):
    import UnityPy
    from UnityPy.export.Texture2DConverter import parse_image_data
    from PIL import Image,ImageDraw
    metadata=[n for n in audit['nodes'] if not n['name'].endswith('.resS')]
    if len(metadata)!=1: raise ValueError('Expected one metadata CAB')
    cab=metadata[0]
    data=ranges_to_bytes(audit,[(cab['offset'],cab['bytes'])],'metadata')[0]
    (OUT/cab['name']).write_bytes(data)
    cabhash=sha(data)
    env=UnityPy.load(bytes(data))
    objects=[];ranges=[]
    for path in TARGETS:
        if path not in env.container: raise ValueError('Exact container path not present: '+path)
        obj=env.container[path].deref()
        if obj.type.name!='Texture2D': raise ValueError('Target is not Texture2D')
        tex=obj.read()
        stream=tex.m_StreamData
        if not stream or not stream.path or tex.image_data: raise ValueError('Unexpected texture storage')
        res_name=Path(stream.path).name
        nodes=[n for n in audit['nodes'] if n['name']==res_name]
        if len(nodes)!=1: raise ValueError('Texture resource node not found')
        node=nodes[0]
        if stream.offset<0 or stream.offset+stream.size>node['bytes']: raise ValueError('Texture stream outside resource')
        ranges.append((node['offset']+stream.offset,stream.size))
        objects.append((path,obj,tex,node))
    pixels=ranges_to_bytes(audit,ranges,'textures')
    result=[];thumbs=[]
    for (path,obj,tex,node),payload,(start,size) in zip(objects,pixels,ranges):
        name=Path(path).stem
        raw_path=OUT/(name+'.texture-data.bin');raw_path.write_bytes(payload)
        image=parse_image_data(payload,tex.m_Width,tex.m_Height,tex.m_TextureFormat,
                               obj.assets_file.version,obj.assets_file.target_platform,
                               getattr(tex,'m_PlatformBlob',None))
        dest=OUT/(name+'.png');image.save(dest)
        entry={'path':path,'name':tex.m_Name,'cab':cab['name'],'cab_sha256':cabhash,
               'path_id':str(obj.path_id),'object_offset':obj.byte_start,'object_bytes':obj.byte_size,
               'object_sha256':sha(obj.get_raw_data()),'width':tex.m_Width,'height':tex.m_Height,
               'texture_format':int(tex.m_TextureFormat),'mip_count':tex.m_MipCount,
               'stream_path':tex.m_StreamData.path,'stream_offset':tex.m_StreamData.offset,
               'stream_bytes':size,'bundle_decoded_offset':start,'raw_sha256':sha(payload),
               'raw_export':str(raw_path),'png_export':str(dest),'png_sha256':sha(dest.read_bytes())}
        result.append(entry)
        thumb=image.convert('RGB');thumb.thumbnail((512,512))
        thumbs.append((name,thumb))
    preview=Image.new('RGB',(1536,552),(32,34,39));draw=ImageDraw.Draw(preview)
    for i,(name,thumb) in enumerate(thumbs):
        preview.paste(thumb,(i*512,40));draw.text((i*512+12,12),name,fill='white')
    preview.save(OUT/'texture-preview.jpg',quality=92)
    write('texture-audit.json',{'source':audit['source'],'source_sha256':audit['source_sha256'],
          'cab':cab,'cab_sha256':cabhash,'parser':'UnityPy '+UnityPy.__version__,
          'scope':'Exact logical paths and Texture2D streamed ranges; no rarity inference',
          'textures':result,'preview':str(OUT/'texture-preview.jpg')})
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--export',action='store_true');a=p.parse_args()
    audit=directory()
    print(json.dumps({k:audit[k] for k in ('source_bytes','source_sha256','nodes','total_decoded')},indent=2),flush=True)
    if a.export: print(json.dumps(export(audit),ensure_ascii=True,indent=2),flush=True)


if __name__=='__main__':main()
