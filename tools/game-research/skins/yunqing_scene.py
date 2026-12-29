"""Decode source presentation clips and their actual node/property bindings."""
import collections
import json
import zlib
from pathlib import Path
import skin_probe as sp
import export_assets as ea
from animation_research import clip_decode

BASE=sp.OUT/'yunqing'


def source_trees():
    rows=json.loads((BASE/'export/manifest.json').read_text('utf-8'))
    rm={r['path_id']:r for r in rows}
    trees={r['path_id']:json.loads((BASE/r['exports']['json']).read_text('utf-8')) for r in rows if 'json' in r['exports']}
    return rows,rm,trees


def hierarchy(rm,trees):
    transforms={k:t for k,t in trees.items() if rm[k]['type']=='Transform'}
    gos={k:t for k,t in trees.items() if rm[k]['type']=='GameObject'}
    gt={str(t['m_GameObject']['m_PathID']):k for k,t in transforms.items()}
    def path(k):
        t=transforms[k];own=gos[str(t['m_GameObject']['m_PathID'])]['m_Name'];parent=str(t['m_Father']['m_PathID'])
        return path(parent)+'/'+own if parent in transforms else own
    return transforms,gos,gt,{k:path(k) for k in transforms}


def main():
    rows,rm,trees=source_trees();transforms,gos,gt,paths=hierarchy(rm,trees)
    hashes=collections.defaultdict(list)
    for k,t in transforms.items():
        go=gos[str(t['m_GameObject']['m_PathID'])]
        node={'cab':rm[k]['cab'],'transform_id':k,'gameobject_id':str(t['m_GameObject']['m_PathID']),
              'full_path':paths[k],'source_paths':rm[k]['source_paths'],'active':go['m_IsActive']}
        parts=paths[k].split('/')
        for i in range(len(parts)):
            rel='/'.join(parts[i:]);hashes[zlib.crc32(rel.encode())].append({**node,'relative_path':rel})
    properties={'m_IsActive','m_Enabled'}
    for r in rows:
        if r['type']=='Material':
            for entries in trees[r['path_id']]['m_SavedProperties'].values():properties.update(p[0] for p in entries)
    clips=[clip_decode(r,trees[r['path_id']],hashes,properties) for r in rows if r['type']=='AnimationClip']
    ea.save_json(BASE/'preview-assets/clips.json',clips)
    print(json.dumps({'clips':[{'name':c['identity']['name'],'duration':c['stop']-c['start'],
          'bindings':len(c['tracks']),'types':dict(collections.Counter(t['binding']['typeID'] for t in c['tracks'])),
          'properties':dict(collections.Counter(str(t['resolved_property']) for t in c['tracks'])),
          'unresolved':[(t['binding'],len(t['targets'])) for t in c['tracks'] if not t['targets']],
          'max_endpoint_error':max(x['start_error'] for x in c['endpoint_checks'])} for c in clips]}))
    syncs=[{'name':gos.get(str(t['m_GameObject']['m_PathID']),{}).get('m_Name'),'node':paths[gt[str(t['m_GameObject']['m_PathID'])]],
            'skeletonPath':t['skeletonPath'],'boneRelativePath':t['boneRelativePath']} for k,t in trees.items() if 'skeletonPath' in t]
    ea.save_json(BASE/'preview-assets/bone-syncs.json',syncs)
    print(json.dumps({'syncs':syncs[:12],'roots':[(k,paths[k],transforms[k]['m_LocalRotation']) for k in transforms if str(transforms[k]['m_Father']['m_PathID']) not in transforms]}))


if __name__=='__main__':main()
