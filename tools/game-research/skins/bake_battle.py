"""Bake conditional single-cycle battle particles; preserves unsupported modules."""
import json,math,random,base64
from pathlib import Path
import numpy as np
from animation_research_emission import mm
from skin_motion import mat
from build_preview import read_obj
import skin_probe as sp

B=sp.OUT/'battle'; EX=B/'export'
def read(p):return json.loads(p.read_text('utf-8'))
def rotation(v):
 x,y,z=v;cx,sx=math.cos(x),math.sin(x);cy,sy=math.cos(y),math.sin(y);cz,sz=math.cos(z),math.sin(z)
 return np.array([[cy,0,sy],[0,1,0],[-sy,0,cy]])@np.array([[1,0,0],[0,cx,-sx],[0,sx,cx]])@np.array([[cz,-sz,0],[sz,cz,0],[0,0,1]])
def gradient(g,t):
 out=[]
 for channel in 'rgba':
  pref,count=('atime',g['m_NumAlphaKeys']) if channel=='a' else ('ctime',g['m_NumColorKeys'])
  keys=[(g[pref+str(i)]/65535,g['key'+str(i)][channel]) for i in range(count)]
  if not keys:out.append(1.);continue
  value=keys[-1][1]
  if t<=keys[0][0]:value=keys[0][1]
  else:
   for (a,v),(b,w) in zip(keys,keys[1:]):
    if a<=t<=b:value=v if g.get('m_Mode')==1 else v+(w-v)*(t-a)/max(1e-9,b-a);break
  out.append(value)
 return np.array(out)
def color(g,t,f):
 mode=g['minMaxState'];a=np.array([g['minColor'][k] for k in 'rgba']);b=np.array([g['maxColor'][k] for k in 'rgba'])
 if mode==0:return b
 if mode==2:return a+(b-a)*f
 if mode==1:return gradient(g['maxGradient'],t)
 if mode==3:return gradient(g['minGradient'],t)*(1-f)+gradient(g['maxGradient'],t)*f
 if mode==4:return gradient(g['maxGradient'],f)
 raise ValueError('Unknown gradient mode')
def main():
 rows=read(EX/'manifest.json');trees={r['path_id']:read(EX/r['exports']['json'])['tree'] for r in rows if 'json' in r['exports']};rm={r['path_id']:r for r in rows}
 gos={k:t for k,t in trees.items() if rm[k]['type']=='GameObject'};trans={k:t for k,t in trees.items() if rm[k]['type']=='Transform'};gt={str(t['m_GameObject']['m_PathID']):k for k,t in trans.items()}
 worlds={}
 def world(k):
  if k in worlds:return worlds[k]
  t=trans[k];local=mat({'local_position':t['m_LocalPosition'],'local_rotation':t['m_LocalRotation'],'local_scale':t['m_LocalScale']});parent=str(t['m_Father']['m_PathID'])
  worlds[k]=(world(parent) if parent in trans else np.eye(4))@local;return worlds[k]
 meshes={k:{**read_obj(EX/r['exports']['obj']),'path_id':k,'name':r['name'],'texture':False} for k,r in rm.items() if 'obj' in r['exports']}
 meshes['quad']={'path_id':'quad','name':'billboard','texture':False,'vertices':[[-.5,-.5,0],[.5,-.5,0],[.5,.5,0],[-.5,.5,0]],'normals':[[0,0,1]]*4,'uvs':[[0,0],[1,0],[1,1],[0,1]],'faces':[[[0,0,0],[1,1,1],[2,2,2]],[[0,0,0],[2,2,2],[3,3,3]]]}
 textures={x['path_id']:'data:image/png;base64,'+base64.b64encode((B/x['png']).read_bytes()).decode() for x in read(B/'shared-textures.json')}
 for r in rows:
  if 'png' in r['exports']:textures[r['path_id']]='data:image/png;base64,'+base64.b64encode((EX/r['exports']['png']).read_bytes()).decode()
 materials={}
 for k,t in trees.items():
  if rm[k]['type']!='Material':continue
  props=t['m_SavedProperties'];materials[k]={'floats':dict(props['m_Floats']),'colors':{n:[v[c] for c in 'rgba'] for n,v in props['m_Colors']},'textures':{n:{'path_id':str(v['m_Texture']['m_PathID'])} for n,v in props['m_TexEnvs'] if v['m_Texture']['m_PathID']},'shader_keywords':t.get('m_ShaderKeywords','')}
 paths=sorted({p for r in rows for p in r['source_paths'] if p.endswith('.prefab') and 'bingjian' in p});clips=[];mirror=np.diag([-1.,1,1,1])
 for path in paths:
  systems=[];missing=[];events=[];end=0
  for r in rows:
   if r['type']!='ParticleSystem' or path not in r['source_paths']:continue
   t=trees[r['path_id']];go=str(t['m_GameObject']['m_PathID']);tid=gt[go];renderer=next(trees[str(c['component']['m_PathID'])] for c in gos[go]['m_Component'] if str(c['component']['m_PathID']) in rm and rm[str(c['component']['m_PathID'])]['type']=='ParticleSystemRenderer')
   sid=len(systems);mesh=str(renderer['m_Mesh']['m_PathID']) if renderer['m_RenderMode']==4 else 'quad';material=str(renderer['m_Materials'][0]['m_PathID']);sys={'id':r['path_id'],'mesh':mesh,'material':material,'renderer_mode':renderer['m_RenderMode'],'name':gos[go]['m_Name'],'uv':t['UVModule']};systems.append(sys)
   for name in ['NoiseModule','TrailModule','SubModule','CustomDataModule']:
    if t[name]['enabled']:missing.append({'system':r['path_id'],'module':name})
   initial=t['InitialModule'];rng=random.Random(2312127^int(r['path_id']));duration=t['lengthInSec'];delay=mm(t['startDelay'],0,.5);speed=t['simulationSpeed'];em=t['EmissionModule'];births=[]
   if not em['enabled']:continue
   rate=mm(em['rateOverTime'],0,.5)
   if rate:births += [i/rate for i in range(1,int(duration*rate)+1)]
   for burst in em['m_Bursts']:
    for cycle in range(burst['cycleCount']):
     tm=burst['time']+cycle*burst['repeatInterval']
     if tm<=duration and rng.random()<=burst['probability']:births += [tm]*round(mm(burst['countCurve'],tm/duration,rng.random()))
   for birth in sorted(births):
    f=rng.random();life=mm(initial['startLifetime'],birth/duration,f)
    if life<=0:continue
    position=np.zeros(3);direction=np.array([0.,0,1.]);shape=t['ShapeModule']
    if shape['enabled']:
     typ=shape['type'];radius=shape['radius']['value'];angle=math.radians(shape['angle']);phi=rng.random()*2*math.pi
     if typ in [4,8,10]:
      radius*=math.sqrt(rng.random());z=rng.random()*shape['length'] if typ==8 else 0.;position=np.array([radius*math.cos(phi),radius*math.sin(phi),z]);direction=np.array([math.sin(angle)*math.cos(phi),math.sin(angle)*math.sin(phi),math.cos(angle)]) if typ!=10 else np.array([math.cos(phi),math.sin(phi),0.])
     elif typ==0:
      direction=np.array([rng.gauss(0,1) for _ in range(3)]);direction/=np.linalg.norm(direction);position=direction*radius*rng.random()**(1/3)
     elif typ==6:
      source=meshes.get(str(shape['m_Mesh']['m_PathID']))
      if source:
       vv=source['vertices'][rng.randrange(len(source['vertices']))];position=np.array([-vv[0],vv[1],vv[2]])
      else:missing.append({'system':r['path_id'],'module':'shape mesh unavailable'})
     else:missing.append({'system':r['path_id'],'module':'shape '+str(typ)})
     sr=rotation([math.radians(shape['m_Rotation'][k]) for k in 'xyz']);position=sr@(position*np.array([shape['m_Scale'][k] for k in 'xyz']))+np.array([shape['m_Position'][k] for k in 'xyz']);direction=sr@direction
    velocity=direction*mm(initial['startSpeed'],birth/duration,f);size=np.array([mm(initial['startSize'],0,f)]*3)
    if initial['size3D']:size=np.array([size[0],mm(initial['startSizeY'],0,f),mm(initial['startSizeZ'],0,f)])
    rot=np.array([mm(initial['startRotationX'],0,f),mm(initial['startRotationY'],0,f),mm(initial['startRotation'],0,f)])
    event={'system':sid,'birth':delay+birth/speed,'life':life/speed,'samples':[]};startc=color(initial['startColor'],birth/duration,f);velpos=np.zeros(3);rotlife=np.zeros(3)
    for frame in range(math.ceil(event['life']*30)+1):
     age=min(life,frame/30*speed);u=age/life;sm=t['SizeModule'];scale=size.copy()
     if sm['enabled']:scale*=np.array([mm(sm['curve'],u,f),mm(sm['y'],u,f),mm(sm['z'],u,f)]) if sm['separateAxes'] else mm(sm['curve'],u,f)
     vm=t['VelocityModule'];dt=speed/30
     if vm['enabled']:velpos+=np.array([mm(vm[k],u,f) for k in ['x','y','z']])*dt
     rmot=t['RotationModule']
     if rmot['enabled']:rotlife+=np.array([mm(rmot['x'],u,f) if rmot['separateAxes'] else 0,mm(rmot['y'],u,f) if rmot['separateAxes'] else 0,mm(rmot['curve'],u,f)])*dt
     local=np.eye(4);local[:3,:3]=rotation(rot+rotlife)@np.diag(scale);local[:3,3]=position+velocity*age+velpos+np.array([0,-4.905*mm(initial['gravityModifier'],u,f)*age*age,0])
     matrix=mirror@world(tid)@local@mirror
     c=startc*(color(t['ColorModule']['gradient'],u,f) if t['ColorModule']['enabled'] else 1)
     uv=t['UVModule'];uvmap=[1,1,0,0]
     if uv['enabled']:
      frameuv=int((mm(uv['frameOverTime'],u,f)*uv['cycles']+mm(uv['startFrame'],0,f))*uv['tilesX']*uv['tilesY'])%(uv['tilesX']*uv['tilesY']);uvmap=[1/uv['tilesX'],1/uv['tilesY'],frameuv%uv['tilesX']/uv['tilesX'],1-(frameuv//uv['tilesX']+1)/uv['tilesY']]
     event['samples'].append([*[round(float(v),6) for v in matrix.T.flatten()],*[round(float(v),6) for v in c],*uvmap])
    events.append(event);end=max(end,event['birth']+event['life'])
  assert end<60 and len(events)<10000
  low=np.full(3,np.inf);high=np.full(3,-np.inf)
  for event in events:
   mesh=meshes[systems[event['system']]['mesh']];v=np.array(mesh['vertices']);a=v.min(axis=0);b=v.max(axis=0);corners=np.array([[x,y,z,1] for x in [a[0],b[0]] for y in [a[1],b[1]] for z in [a[2],b[2]]])
   for sample in event['samples']:
    m=np.array(sample[:16]).reshape(4,4).T;p=(corners@m.T)[:,:3];low=np.minimum(low,p.min(axis=0));high=np.maximum(high,p.max(axis=0))
  clips.append({'name':path.split('/')[-1].removesuffix('.prefab'),'systems':systems,'events':events,'duration':end,'bounds':[low.tolist(),high.tolist()],'unsupported':missing})
 data={'meshes':meshes,'materials':materials,'textures':textures,'clips':clips,'limitations':['Conditional single cycle at t=0, seeded preview random; not Unity RNG or game triggers','Noise/trails/subemitters/custom vertex streams not yet reproduced','Velocity-space, drag/clamp, exact shader layer composition and stretched billboard remain incomplete']}
 (B/'battle-data.json').write_text(json.dumps(data,separators=(',',':')),encoding='utf-8')
 print(json.dumps({'clips':[(c['name'],len(c['systems']),len(c['events']),c['duration']) for c in clips],'textures':len(textures),'meshes':len(meshes)}))
if __name__=='__main__':main()
