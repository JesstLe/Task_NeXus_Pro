"""Recover Yunqing's source default male face rig and its shipped preset."""
import json,sys,re,struct
from pathlib import Path
import numpy as np
import test_server_stars as t
import render_test_stars as r
from prepare_star_feature_runtime import Graph
from decode_star_face_presets import parse,walk
from compile_star_face_geometry import matrix,quat_mul,qfraction
sys.stdout.reconfigure(encoding='utf8');OUT=t.OUT/'blender/source/extra-skins/face';OUT.mkdir(parents=True,exist_ok=True);r.OUT=OUT;records,context=t.index();assets=r.Assets(context);t.SerializedFile.load_dependencies=t.block;t.Environment.find_file=t.block
def find(suffix):return next((row['bundle'],a['path']) for row in records for a in row['assets'] if a['path'].endswith(suffix))
def get(suffix):
    b,p=find(suffix);f=assets.open(b);ab=next(o for o in f.objects.values() if o.type.name=='AssetBundle').read_typetree(check_read=True);entry=next(v for k,v in ab['m_Container'] if k==p);rb,obj=assets.resolve(b,entry['asset']);return b,p,f,ab,entry,obj
try:
    b,p,f,ab,entry,obj=get('/ch_m_face_ui.prefab');refs=ab['m_PreloadTable'][entry['preloadIndex']:entry['preloadIndex']+entry['preloadSize']];objects={str(q['m_PathID']):{'type':f.objects[q['m_PathID']].type.name,'tree':f.objects[q['m_PathID']].read_typetree(check_read=True)} for q in refs if q['m_FileID']==0 and q['m_PathID'] in f.objects and f.objects[q['m_PathID']].type.name in ['Transform','GameObject','MonoBehaviour','SkinnedMeshRenderer']};graph=Graph({'objects':objects});avatar=get('/ch_m_avatar_data.asset')[-1].read_typetree(check_read=True)
    archive=t.OUT/'blender/source/features/face/avatar_face_custom_data_archive.bytes';blob=next(v for ff,w,v in parse(archive.read_bytes()) if w==2 and any(ww==2 and vv==b'male_asian_preset_taotie' for fff,ww,vv in parse(v)));fields=parse(blob);ids=[v for f,w,v in fields if f==6 and w==0];values=[v for f,w,v in fields if f==7 and w==2];base={str(i):{str(f):struct.unpack('<f',v)[0] for f,w,v in parse(value) if w==5} for i,value in zip(ids,values)}
    bones=avatar['m_AvatarBones'];parents={child:i for i,bone in enumerate(bones) for child in bone['m_Children']};head=matrix(avatar['m_HeadBoneMatrix']);bind=np.array([matrix(m) for m in avatar['m_AvatarBoneBindPoses']]);controls={c['controlID']:c for c in avatar['m_FaceControls']};bindings={}
    config=t.OUT/'blender/source/features/face/avatar_face_custom_config_data_archive.bytes'
    for _,fields in walk(config.read_bytes()):
        ident=next((v for f,w,v in fields if f==3 and w==0),None);blob=next((v for f,w,v in fields if f==100 and w==2),None)
        if ident is None or blob is None:continue
        inner=parse(blob);cid=next((v for f,w,v in inner if f==2 and w==0),None);axis=next((v for f,w,v in inner if f==3 and w==0),None);name=next((v.decode() for f,w,v in inner if f==1 and w==2),'')
        if cid in controls and controls[cid]['name']==name and axis in (0,1,2):bindings[ident]=(cid,axis)
    positions=np.array([list(bone['m_BindLocalPosition'].values()) for bone in bones]);scales=np.array([list(bone['m_BindLocalScale'].values()) for bone in bones]);rotations=np.array([[bone['m_BindLocalRotation']['value'][k] for k in 'xyzw'] for bone in bones])
    for ident,(cid,axis) in sorted(bindings.items()):
        pair=base.get(str(ident));ctl=controls[cid]['xyz'[axis]+'Axis']
        if pair is None or not ctl['enabled']:continue
        for point,label in [(ctl['minPoint'],-1),(ctl['maxPoint'],1)]:
            for pose in point['bonePoses']:
                i=pose['boneIndex'];side='2' if bones[i]['m_BoneSide']==2 else '1';value=max(-1,min(1,pair.get(side,pair['1'])))
                if value*label<=0:continue
                w=abs(value);positions[i]+=np.array(list(pose['localPosition'].values()))*w;scales[i]+=np.array(list(pose['localScale'].values()))*w;rotations[i]=quat_mul(rotations[i],qfraction([pose['localRotation'][k] for k in 'xyzw'],w))
    transforms={}
    def bone(i):
        if i not in transforms:transforms[i]=(bone(parents[i]) if i in parents else head)@r.trs({'m_LocalPosition':dict(zip('xyz',positions[i])),'m_LocalScale':dict(zip('xyz',scales[i])),'m_LocalRotation':dict(zip('xyzw',rotations[i]))})
        return transforms[i]
    palette=np.array([bone(i) for i in range(len(bones))])@bind;C=np.array([[-1,0,0,0],[0,0,-1,0],[0,1,0,0],[0,0,0,1.]])
    parts=[]
    for pid,v in objects.items():
        a=v['tree']
        if v['type']!='MonoBehaviour' or not a.get('avatarMeshAsset',{}).get('m_PathID'):continue
        mb,mo=assets.resolve(b,a['avatarMeshAsset']);mesh=mo.read_typetree(check_read=True);render=f.objects[a['_renderer']['m_PathID']].read_typetree(check_read=True);mats=[]
        for ptr in render['m_Materials']:
            rb,ro=assets.resolve(b,ptr);rt=ro.read_typetree(check_read=True);r.ROLES.update(k for k,v in rt['m_SavedProperties']['m_TexEnvs']);mats.append(assets.material(rb,ro))
        points=np.array([list(v['position'].values()) for v in mesh['m_VertexData']]);homo=np.c_[points,np.ones(len(points))];weights=mesh['m_AvatarBoneWeights'];owners=np.repeat(np.arange(len(points)),mesh['m_AvatarBoneOffsetCount'][1::2]);indices=np.array([w['m_BoneIndex'] for w in weights]);wt=np.array([w['m_Weight'] for w in weights]);result=np.zeros((len(points),4));np.add.at(result,owners,np.einsum('vij,vj->vi',palette[indices],homo[owners])*wt[:,None]);points=(result@(C@graph.matrix(graph.transform_of(render))).T)[:,:3]
        uvs=[[abs(v['x']),v['y']] for v in mesh['m_UVData']] if mesh['m_UVData'] else [[v['uv0']['x'],v['uv0']['y']] for v in mesh['m_HairUVSetData']];faces=[mesh['m_Indices'][i:i+3][::-1] for i in range(0,len(mesh['m_Indices']),3)];parts.append({'name':a['gameObjectName'],'vertices':points.tolist(),'uvs':uvs,'faces':faces,'materials':mats})
    output={'preset':'male_asian_preset_taotie','parameters':base,'parts':parts,'materials':assets.materials,'textures':{k:{**v,'file':str((OUT/v['file']).resolve())} for k,v in assets.textures.items()}}
    (OUT/'face.json').write_text(json.dumps(output,ensure_ascii=False,separators=(',',':')),'utf8');print(json.dumps({'preset':output['preset'],'parts':[(p['name'],len(p['vertices'])) for p in parts],'textures':len(output['textures'])}))
finally:
    for reader,file in assets.files.values():reader.close()
