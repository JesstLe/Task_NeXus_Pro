import json,sys,numpy as np
from pathlib import Path
from PIL import Image
import test_server_stars as t
import render_test_stars as r
import export_star_feature_prefabs as ef
sys.stdout.reconfigure(encoding='utf8');OUT=t.OUT/'blender/source/extra-skins';r.OUT=OUT;ef.OUT=OUT;t.SerializedFile.load_dependencies=t.block;t.Environment.find_file=t.block;records,context=t.index();assets=ef.FeatureAssets(context)
try:
    source=json.loads((OUT/'assets.json').read_text('utf8'));meshkey=next(k for k in source['meshes'] if k.endswith('#-4571312367449093429'));b,pid=meshkey.split('#');assets.mesh(b,assets.open(b).objects[int(pid)]);mesh=assets.meshes[meshkey]['data'];normal=np.array(mesh['normals']);normal[:,0]*=-1;tangent=np.array(mesh['tangents']);normal/=np.linalg.norm(normal,axis=1)[:,None];tangent[:,:3]/=np.linalg.norm(tangent[:,:3],axis=1)[:,None];bitangent=np.cross(normal,tangent[:,:3])*tangent[:,3,None]
    material=next(m for m in source['materials'].values() if m['name']=='wp_chainsword_bingjian_01_ui');params=material['colors']['_BlendShapeParams'];pos=np.load(OUT/'-1689424649451945206-positions.npy').reshape(-1,4)[:len(normal),:3];delta=(pos*2-1)*params[2];local=tangent[:,:3]*delta[:,0,None]+bitangent*delta[:,1,None]+normal*delta[:,2,None]
    tex=source['textures'][material['textures']['_VertexColorTex']]['file'];colors=np.array(Image.open(tex).convert('RGBA'))[::-1].reshape(-1,4)[:len(normal)]/255;local[colors[:,1]>=.5]=0
    result={'mesh':meshkey,'delta_local':local.tolist(),'source':'DXBC vertex variant 16: SV_VertexID load, normalized TS displacement, scale BlendShapeParams.z and VertexColorTex.g mask','params':params,'max_offset_m':float(np.linalg.norm(local,axis=1).max())};(OUT/'chain-morph.json').write_text(json.dumps(result,separators=(',',':')),'utf8');print(json.dumps({'vertices':len(local),'max_offset_m':result['max_offset_m'],'moved_vertices':int(np.sum(np.linalg.norm(local,axis=1)>1e-6))}))
finally:assets.close()
