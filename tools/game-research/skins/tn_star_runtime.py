"""Source-derived hair regions, carrier variants and particle playback for Blender."""
import base64,json,zlib,math
import bpy
import numpy as np
from bpy.app.handlers import persistent
from mathutils import Vector,Matrix,Euler

_CACHE={}
_RENDERING=False
_BUSY=False

def data():
    block=bpy.data.texts.get('StarFeatures.json.zlib.b64')
    if block is None:return None
    key=(bpy.data.filepath,block.as_pointer())
    if _CACHE.get('key')!=key:
        payload=json.loads(zlib.decompress(base64.b64decode(block.as_string())))
        _CACHE.clear();_CACHE.update(key=key,data=payload,particles={},last_view=None)
    return _CACHE['data']

def curve(curve,t,default=1.):
    keys=curve.get('m_Curve',[]) if isinstance(curve,dict) else []
    if not keys:return default
    if t<=keys[0]['time']:return keys[0]['value']
    if t>=keys[-1]['time']:return keys[-1]['value']
    for a,b in zip(keys,keys[1:]):
        if a['time']<=t<=b['time']:
            dt=b['time']-a['time'];u=(t-a['time'])/dt
            if not math.isfinite(a.get('outSlope',0)):return a['value']
            v=(2*u**3-3*u*u+1)*a['value']+(u**3-2*u*u+u)*dt*a.get('outSlope',0)+(-2*u**3+3*u*u)*b['value']+(u**3-u*u)*dt*b.get('inSlope',0)
            return v
    return default

def mm(config,t=0,r=.5,default=1.):
    if not config:return default
    mode=config.get('minMaxState',0);high=config.get('scalar',default);low=config.get('minScalar',high)
    if mode==0:return high
    if mode==3:return low+(high-low)*r
    upper=curve(config.get('maxCurve',{}),t)*high
    if mode==1:return upper
    lower=curve(config.get('minCurve',{}),t)*high
    return lower+(upper-lower)*r

def rgba(value,default=(1,1,1,1)):
    return np.array([value.get(k,default[i]) for i,k in enumerate('rgba')],dtype=float) if isinstance(value,dict) else np.array(default,dtype=float)

def gradient(g,t):
    n=int(g.get('m_NumColorKeys',0));a=int(g.get('m_NumAlphaKeys',0))
    result=np.ones(4)
    if n:
        times=[g['ctime'+str(i)]/65535 for i in range(n)];colors=[rgba(g['key'+str(i)]) for i in range(n)]
        for c in range(3):result[c]=np.interp(t,times,[x[c] for x in colors])
    if a:
        times=[g['atime'+str(i)]/65535 for i in range(a)];result[3]=np.interp(t,times,[g['key'+str(i)]['a'] for i in range(a)])
    return result

def color(config,t=0,r=.5):
    if not config:return np.ones(4)
    mode=config.get('minMaxState',0)
    if mode==0:return rgba(config.get('maxColor',{}))
    if mode==2:return rgba(config.get('minColor',{}))*(1-r)+rgba(config.get('maxColor',{}))*r
    high=gradient(config.get('maxGradient',{}),r if mode==4 else t)
    if mode in (1,4):return high
    return gradient(config.get('minGradient',{}),t)*(1-r)+high*r

def lookup_rule(kind,gi,ri,values):
    import tn_star_viewer as ui
    rules=ui.parameters()['rules'][kind]
    return ui.evaluate(rules['ruleGroups'][gi]['ruleDatas'][ri],values,rules['dimensionIdConfigs'])

def hair_colors(mesh_name,config):
    mesh=bpy.data.meshes.get(mesh_name)
    if mesh is None:return
    source=mesh.color_attributes.get('SourceHairRegion')
    target=mesh.color_attributes.get('StarHairColor')
    if source is None or target is None:return
    packed=np.empty(len(source.data)*4,dtype=np.float32);source.data.foreach_get('color',packed);packed=packed.reshape((-1,4))
    ids=np.rint(packed[:,1]*255).astype(int);strand=np.clip(packed[:,2],0,1)
    out=np.ones((len(packed),4),dtype=np.float32)
    groups=[config['BaseHighLightingData']]+config.get('unpackedPartData',[])
    for group in groups:
        flag=int(group['HairIDs']);selection=(ids==0) if flag==1 else (ids&flag)!=0
        if flag==1:selection|=ids==1
        if not np.any(selection):continue
        a,b,c=[group['HighLightingData'+x] for x in 'ABC']
        ca,cb,cc=[rgba(x['HighLightingColorData']['HighLightingColor']) for x in [a,b,c]]
        wa=max(.001,min(1,a['HighLightingWeight']));wc=max(.001,min(1,c['HighLightingWeight']))
        v=strand[selection];ar=np.clip((wa-v)/wa,0,1);cr=np.clip((v-(1-wc))/wc,0,1)
        blur=max(.001,group.get('HighLightingBlur',.5));ar=ar*ar*(3-2*ar);cr=cr*cr*(3-2*cr)
        middle=cb[None,:]*(1-ar[:,None])+ca[None,:]*ar[:,None]
        out[selection]=middle*(1-cr[:,None])+cc[None,:]*cr[:,None]
    out[:,3]=1
    target.data.foreach_set('color',out.ravel());mesh.update()

def apply_hair(scene,values,payload):
    index=int(round(lookup_rule('hair',1,0,values)))
    configurations=payload['hair_configs'][index]
    changed=scene.get('tnstar_hair_config')!=index
    if changed:
        if payload.get('makeup_presets'):
            face_values=payload['face_parameters_base']|payload['makeup_presets'][index]['selected_parameters']
            for material in bpy.data.materials:
                if not material.name.startswith('StarFace | ') or not material.use_nodes:continue
                for node in material.node_tree.nodes:
                    ids=node.get('tnstar_face_ids')
                    if not ids:continue
                    selected=[face_values.get(str(i),{}).get('1',0) for i in ids]
                    reference=node.get('tnstar_face_reference')
                    if reference:selected=[v/max(.001,r) for v,r in zip(selected,reference)]
                    node.outputs[0].default_value=tuple(selected[:3]+[1.]) if len(selected)>1 else float(selected[0])
            for name in payload.get('face_objects',[]):
                obj=bpy.data.objects.get(name)
                if obj and obj.data.shape_keys:
                    for i in range(16):obj.data.shape_keys.key_blocks['Makeup%02d'%i].value=float(i==index)
        for target in payload.get('hair_targets',[]):
            config=next((c for c in configurations['serializedCustomHairData'] if c['materialName']==target['material']),None)
            if config:hair_colors(target['mesh'],config)
        for entry in payload.get('hair_accessories',[]):
            c=next((c for c in configurations['serializedCustomData'] if c['materialName']==entry['source_material']),None)
            mat=bpy.data.materials.get(entry['material'])
            if not c or not mat:continue
            for region,part in enumerate(c.get('unpackedPartData',[])):
                for key,label in [('baseColor','Color'),('roughness','Roughness'),('metallic','Metallic'),('emissionColor','Emission')]:
                    node=mat.node_tree.nodes.get('HairConfig::'+str(region)+'::'+label)
                    if node and key in part:
                        val=part[key];node.outputs[0].default_value=tuple(rgba(val)) if isinstance(val,dict) else float(val)
        scene['tnstar_hair_config']=index
    return int(changed)

def apply_features(scene,kind,values):
    payload=data()
    if not payload:return 0
    changed=0
    if kind=='hero':
        changed+=apply_hair(scene,values,payload)
        variant=int(round(lookup_rule('hero',1,2,values)))
        hair_on=bool(lookup_rule('hair',1,1,values))
        state={'carrier':variant,'hair_high':hair_on,'hair_low':True}
        pose=getattr(scene,'tnstar_carrier_pose','DEFAULT')
    else:
        state={'weapon_high':bool(lookup_rule('weapon',3,0,values)),'weapon_low':bool(lookup_rule('weapon',3,1,values))}
        pose='DEFAULT'
    for obj in scene.objects:
        family=obj.get('tnstar_family')
        if not family:continue
        visible=(int(obj.get('tnstar_variant',-1))==state['carrier']) if family=='carrier' and kind=='hero' else bool(state.get(family,True))
        if family=='carrier' and obj.get('tnstar_particle'):
            source_name=obj.get('tnstar_source_name','').lower()
            if source_name.startswith('thrust'):visible&=pose=='THRUST'
            elif source_name.startswith('inair'):visible&=pose=='INAIR'
        hidden=not visible
        if obj.hide_render!=hidden or obj.hide_viewport!=hidden:
            obj.hide_render=hidden;obj.hide_viewport=hidden;changed+=1
        if visible and obj.type=='MESH' and obj.data.shape_keys:
            for key in obj.data.shape_keys.key_blocks:
                if key.name in ['THRUST','INAIR']:
                    target=1. if key.name==pose else 0.
                    if key.value!=target:key.value=target;changed+=1
    scene['tnstar_feature_state']=json.dumps(state,ensure_ascii=False)
    scene['tnstar_feature_values']=list(values)
    update_frame(scene,force=True)
    return changed

def _camera_axes(scene):
    if not _RENDERING:
        for win in bpy.context.window_manager.windows:
            if win.scene!=scene:continue
            for area in win.screen.areas:
                if area.type=='VIEW_3D' and area.spaces.active.region_3d.view_perspective!='CAMERA':
                    mat=area.spaces.active.region_3d.view_rotation.to_matrix();return np.array(mat.col[0]),np.array(mat.col[1])
    mat=scene.camera.matrix_world.to_3x3();return np.array(mat.col[0]).copy(),np.array(mat.col[1]).copy()

def emitter_cache(row):
    if row['object'] in _CACHE['particles']:return _CACHE['particles'][row['object']]
    n=row['capacity'];rng=np.random.default_rng(int(row['seed'])&0xffffffff)
    cache={'random':rng.random((n,12)),'base':np.array(row['base_vertices'],dtype=float),'uv':np.array(row['base_uvs'],dtype=float),'loops':int(row['base_loop_count'])}
    _CACHE['particles'][row['object']]=cache;return cache

def _shape(shape,r):
    if not shape.get('enabled'):return np.zeros(3),np.array([0,0,1.])
    typ=shape.get('type',4);radius=shape.get('radius',{}).get('value',.1);angle=math.tau*r[0];rad=radius*math.sqrt(r[1]);point=np.array([rad*math.cos(angle),rad*math.sin(angle),0.]);direction=np.array([0.,0.,1.])
    if typ in (0,1,2,3):
        z=2*r[2]-1
        if typ in (2,3):z=abs(z)
        direction=np.array([math.sqrt(max(0,1-z*z))*math.cos(angle),math.sqrt(max(0,1-z*z))*math.sin(angle),z]);point=direction*radius*(r[1]**(1/3) if typ in (0,2) else 1)
    elif typ in (4,7,8,9):
        theta=math.radians(shape.get('angle',0));direction=np.array([math.sin(theta)*math.cos(angle),math.sin(theta)*math.sin(angle),math.cos(theta)])
        if typ in (8,9):point+=direction*shape.get('length',0)*r[3]
    elif typ in (5,15,16,18):point=np.array([r[0]-.5,r[1]-.5,0 if typ==18 else r[2]-.5])
    elif typ==12:point=np.array([(r[0]-.5)*radius*2,0,0])
    elif typ in (10,11):direction=np.array([math.cos(angle),math.sin(angle),0.])
    scale=np.array([shape.get('m_Scale',{}).get(k,1) for k in 'xyz']);pos=np.array([shape.get('m_Position',{}).get(k,0) for k in 'xyz'])
    rot=np.array(Euler(tuple(math.radians(shape.get('m_Rotation',{}).get(k,0)) for k in 'xyz'),'ZXY').to_matrix())
    return rot@(point*scale)+pos,rot@direction

def update_emitter(scene,row,time,axes,values):
    obj=bpy.data.objects.get(row['object'])
    if obj is None or obj.hide_viewport or obj.hide_render:return
    c=emitter_cache(row);ps=row['particle'];initial=ps['InitialModule'];duration=max(.01,ps['lengthInSec']);time=time*ps.get('simulationSpeed',1)-mm(ps.get('startDelay'),default=0)
    pose=getattr(scene,'tnstar_carrier_pose','DEFAULT');matrix=np.array(row['matrices'].get(pose,row['matrices']['DEFAULT']),dtype=float);basis=matrix[:3,:3];origin=matrix[:3,3]
    maxlife=row['max_lifetime'];rate=row['rate'];n=row['capacity'];count=len(c['base']);positions=np.zeros((n,count,3),dtype=np.float32);colors=np.zeros((n,4),dtype=np.float32);uvs=np.tile(c['uv'],(n,1));active=0
    # Enumerate only live births, including the previous loop when lifetime overlaps it.
    births=[]
    first=max(0,int((time-maxlife)/duration)-1);last=max(0,int(time/duration))
    for cycle in range(first,last+1):
        if cycle and not ps.get('looping',True):continue
        for birth in row['birth_times']:
            age=time-(cycle*duration+birth)
            if 0<=age<=maxlife:births.append((age,birth/duration))
    births=births[-n:]
    star=np.ones(4)
    if row.get('color_rule'):
        k,gi,ri=row['color_rule'];star=np.array(lookup_rule(k,gi,ri,values),dtype=float)
    for i,(age,birthphase) in enumerate(births):
        random=c['random'][i];life=max(.001,mm(initial['startLifetime'],birthphase,random[0]));fraction=age/life
        if fraction>1:continue
        p,direction=_shape(ps.get('ShapeModule',{}),random[2:]);speed=mm(initial.get('startSpeed'),birthphase,random[1],0);p+=direction*speed*age
        vel=ps.get('VelocityModule',{})
        if vel.get('enabled'):
            velocity=np.array([mm(vel.get(k),fraction,random[3],0) for k in ['x','y','z']]);p+=velocity*age
        gravity=mm(initial.get('gravityModifier'),birthphase,random[4],0);p[1]-=.5*9.81*gravity*age*age
        force=ps.get('ForceModule',{})
        if force.get('enabled'):p+=np.array([mm(force.get(k),fraction,random[4],0) for k in ['x','y','z']])*.5*age*age
        noise=ps.get('NoiseModule',{})
        if noise.get('enabled'):
            strength=mm(noise.get('strength'),fraction,random[2],0);freq=noise.get('frequency',.5);p+=np.sin(np.array([1.7,2.1,2.6])*age*freq+random[3:6]*math.tau)*strength*.25
        size=np.array([mm(initial.get('startSize'+suffix),birthphase,random[5],1) for suffix in ['', 'Y','Z']])
        if not initial.get('size3D'):size[:]=size[0]
        size_module=ps.get('SizeModule',{})
        if size_module.get('enabled'):
            if size_module.get('separateAxes'):size*=np.array([mm(size_module.get(k),fraction,random[6],1) for k in ['curve','y','z']])
            else:size*=mm(size_module.get('curve'),fraction,random[6],1)
        rotation=np.array([mm(initial.get(k),birthphase,random[7],0) for k in ['startRotationX','startRotationY','startRotation']])
        rot=ps.get('RotationModule',{})
        if rot.get('enabled'):rotation+=np.array([mm(rot.get(k),fraction,random[8],0) for k in ['x','y','curve']])*age
        center=origin+basis@p
        if row['render_mode']==4:
            local=np.array(Euler(tuple(rotation),'ZXY').to_matrix());positions[i]=((c['base']*size)@local.T)@basis.T+center
        else:
            right,up=axes
            if row['render_mode']==2:right,up=basis[:,0],basis[:,2]
            elif row.get('alignment')==2:right,up=basis[:,0],basis[:,1]
            ca,sa=math.cos(rotation[2]),math.sin(rotation[2]);x=right*ca+up*sa;y=-right*sa+up*ca
            stretch=max(1,row.get('length_scale',1)) if row['render_mode']==1 else 1
            positions[i]=center+c['base'][:,0,None]*x*size[0]+c['base'][:,1,None]*y*size[1]*stretch
        tint=color(initial.get('startColor'),birthphase,random[9]);over=ps.get('ColorModule',{})
        if over.get('enabled'):tint*=color(over.get('gradient'),fraction,random[10])
        # All recovered particle groups use RGB-only applyFlags=1. Their packed
        # Color32 alpha byte is zero and is not an opacity override. Preserve
        # the emitter's alpha envelope while replacing the requested RGB.
        if row.get('color_rule'):tint[:3]=star[:3]
        colors[i]=tint;active+=1
        uv=ps.get('UVModule',{})
        if uv.get('enabled'):
            nx=max(1,int(uv.get('tilesX',1)));ny=max(1,int(uv.get('tilesY',1)));frame=int(mm(uv.get('frameOverTime'),fraction,random[11],0)*nx*ny*uv.get('cycles',1))%(nx*ny);offset=np.array([frame%nx,ny-1-frame//nx]);start=i*c['loops'];uvs[start:start+c['loops']]=(c['uv']+offset)/np.array([nx,ny])
    obj.data.vertices.foreach_set('co',positions.ravel())
    if obj.data.color_attributes.get('FXColor'):
        obj.data.color_attributes['FXColor'].data.foreach_set('color',np.repeat(colors,count,axis=0).ravel())
    if obj.data.uv_layers:obj.data.uv_layers.active.data.foreach_set('uv',uvs.ravel())
    obj.data.update();obj['active_particles']=active

def update_frame(scene,force=False):
    global _BUSY
    if _BUSY:return
    if scene.get('tnextra_kind'):
        if __package__:from . import extra as ext
        else:import tn_extra_runtime as ext
        _BUSY=True
        try:ext.update(scene)
        finally:_BUSY=False
        return
    payload=data()
    if not payload or scene.name not in ['妖刀姬_星格预览','阔刀_星格预览']:return
    _BUSY=True
    try:
        kind='weapon' if scene.name.startswith('阔刀') else 'hero'
        import tn_star_viewer as ui
        values=[int(bpy.data.objects['星格数值 | '+kind][l]) for l in ui.LABELS[kind]]
        time=(scene.frame_current-1)/scene.render.fps;axes=_camera_axes(scene)
        for row in payload.get('emitters',[]):
            if row['kind']==kind:update_emitter(scene,row,time,axes,values)
        for mat in bpy.data.materials:
            if not mat.use_nodes:continue
            for node in mat.node_tree.nodes:
                if node.get('tnstar_uv_scroll'):
                    u,v,baseu,basev=node['tnstar_uv_scroll'];node.inputs[1].default_value=(baseu+u*time,basev+v*time,0)
    finally:_BUSY=False

@persistent
def frame_handler(scene,*_):update_frame(scene)
@persistent
def render_pre(scene,*_):
    global _RENDERING
    _RENDERING=True;update_frame(scene,True)
@persistent
def render_post(scene,*_):
    global _RENDERING
    _RENDERING=False

def register_handlers():
    # Update original fixed-topology meshes before dependency graph evaluation.
    # Mutating them from frame_change_post caused stale geometry/material graph
    # references during native timeline playback in Blender 4.5.
    for collection,fn in [(bpy.app.handlers.frame_change_pre,frame_handler),(bpy.app.handlers.render_pre,render_pre),(bpy.app.handlers.render_post,render_post),(bpy.app.handlers.render_cancel,render_post)]:
        if fn not in collection:collection.append(fn)

def unregister_handlers():
    for collection,fn in [(bpy.app.handlers.frame_change_pre,frame_handler),(bpy.app.handlers.frame_change_post,frame_handler),(bpy.app.handlers.render_pre,render_pre),(bpy.app.handlers.render_post,render_post),(bpy.app.handlers.render_cancel,render_post)]:
        if fn in collection:collection.remove(fn)
    _CACHE.clear()
