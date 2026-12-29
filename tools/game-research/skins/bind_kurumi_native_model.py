"""Attach checked native nodes to the source-derived Kurumi study model.

No photo calibration. Unresolved branches are listed and disabled, never
silently replaced with reference-authored colors, vertices or decals.
"""
import hashlib,json
from pathlib import Path
import bpy
import numpy as np
from blender_native_makeup_group import build_group,COLOR_ROWS,VECTOR_ROWS
from blender_native_eye_group import build_group as eye_group
from blender_native_eye_nodes import apply as old_eye_binding

ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'artifacts/game-research/kurumi-custom-5s'
OUT=BASE/'native-face/model-integration'
FACE=ROOT/'artifacts/game-research/test-stars-20261103/blender/source/features/face'
C=np.array([[-1,0,0],[0,0,-1],[0,1,0.]])


def apply():
    source=json.loads((FACE/'face-runtime.json').read_text('utf8'))
    cosmetics=json.loads((BASE/'source/cosmetics/assets.json').read_text('utf8'))
    params=json.loads((BASE/'native-face/model-integration/../customer-source-version.json').read_text('utf8'))['parameters']
    texture_settings={v['file']:v for v in json.loads((OUT/'texture-bindings.json').read_text('utf8'))}
    def param(i,side='1'):return params[str(i)][side]
    def srgb(v):return v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4
    def rgb(ids,side='1'):return tuple(srgb(param(i,side)) for i in ids)+(1,)
    def cosmetic(ident,field='3'):
        row=next(r for r in cosmetics['items'] if r['id']==int(ident))
        return cosmetics['images'][row['properties'][field].lower()]['file']
    def original(name):
        part=next(p for p in source['parts'] if p['name']==name)
        return source['materials'][part['materials'][0]]
    before={o.name:hashlib.sha256(np.array([v.co[:] for v in o.data.vertices],dtype='<f4').tobytes()).hexdigest() for o in bpy.data.objects if o.type=='MESH'}
    m=bpy.data.materials['客户妆容 | face_lm1'];ns,ls=m.node_tree.nodes,m.node_tree.links
    shader=next(n for n in ns if n.type=='BSDF_PRINCIPLED')
    group=ns.new('ShaderNodeGroup');group.node_tree=build_group();group.name='游戏原生妆容运算';group.location=(500,200)
    base=original('face_lm1');colors=base['colors'];floats=base['floats']
    for row,name in COLOR_ROWS.items():
        value=colors[name];group.inputs[name].default_value=tuple(srgb(v) for v in value[:3])+(value[3],)
        if row not in (1,6):group.inputs[name+' alpha'].default_value=value[3]
    for row,name in VECTOR_ROWS.items():
        group.inputs[name].default_value=tuple(colors[name])
        if row in (12,29,30):group.inputs[name+' w'].default_value=colors[name][3]
    group.inputs['_GlossMapScale'].default_value=param(200003)
    group.inputs['_SkinMetallic'].default_value=param(200005)
    group.inputs['_SkinColor'].default_value=rgb([200000,200001,200002])
    group.inputs['_LipDecalTargetColor'].default_value=rgb([240003,240004,240005])
    group.inputs['_LipDecalTargetColor alpha'].default_value=param(240001)
    # Source version 2 roughness is retained as source data, not called a
    # verified modern migration. Its shader binding remains explicitly pending.
    lip=list(colors['_LipDecalMetalRough']);lip[2]=param(240002)
    group.inputs['_LipDecalMetalRough'].default_value=lip
    for side,suffix in [('1','L'),('2','R')]:
        group.inputs['_EyebrowTargetColor'+suffix].default_value=rgb([220003,220004,220005],side)
        group.inputs['_EyebrowTargetColor'+suffix+' alpha'].default_value=param(220001,side)
        for ids,name,alpha in [([230002,230003,230004],'_EyeShadowColor',230001),
                               ([230005,230006,230007],'_EyeShadowColor1',230011),
                               ([230008,230009,230010],'_EyeShadowColor2',230012)]:
            group.inputs[name+suffix].default_value=rgb(ids,side)
            group.inputs[name+suffix+' alpha'].default_value=param(alpha,side)
    # Runtime alpha/default inheritance is not present in the imported array.
    # Do not borrow the default archive's other hero to fill these values.
    group.inputs['_LipDecalTargetColor1 alpha'].default_value=0
    for suffix in ['L','R']:group.inputs['_EyebrowTargetColor1'+suffix+' alpha'].default_value=0
    for number in [1,2,3]:group.inputs[f'_BlushDecalColor{number} alpha'].default_value=0
    group.inputs['Blush mask'].default_value=(0,0,0,1)
    uv=ns.new('ShaderNodeTexCoord');separate=ns.new('ShaderNodeSeparateXYZ');ls.new(uv.outputs['UV'],separate.inputs[0])
    ls.new(separate.outputs[0],group.inputs['UV X'])
    def math(op,a,b=0):
        node=ns.new('ShaderNodeMath');node.operation=op
        for v,s in zip([a,b],node.inputs):
            if hasattr(v,'node'):ls.new(v,s)
            else:s.default_value=v
        return node.outputs[0]
    folded=math('MINIMUM',separate.outputs[0],math('SUBTRACT',1,separate.outputs[0]))
    bound=[]
    def texture(file,label,coords,color_space=None):
        n=ns.new('ShaderNodeTexImage');n.name=label
        n.image=bpy.data.images.load(str(file),check_existing=False);n.image.alpha_mode='CHANNEL_PACKED'
        color_space=texture_settings[file]['color_space'] if color_space is None else color_space
        n.image.colorspace_settings.name='sRGB' if color_space==1 else 'Non-Color'
        n.extension='EXTEND';ls.new(coords,n.inputs[0]);bound.append({'role':label,'file':file,'source_color_space':color_space})
        return n
    ls.new(texture(cosmetic(param(200006)),'Main',uv.outputs['UV']).outputs[0],group.inputs['Main'])
    ls.new(texture(cosmetic(param(200006),'5'),'SpecGloss',uv.outputs['UV']).outputs[0],group.inputs['SpecGloss'])
    for ident,label,transform,mirror in [(240000,'Lip mask','_LipDecalTransform',False),
                                        (220000,'Eyebrow mask','_EyeBrowDecalTransform',True),
                                        (230000,'Eyeshadow mask','_EyeShadowDecalTransform',True)]:
        offset=colors[transform];coords=ns.new('ShaderNodeCombineXYZ')
        ls.new(math('DIVIDE',math('SUBTRACT',folded if mirror else separate.outputs[0],offset[0]),offset[2]),coords.inputs[0])
        ls.new(math('DIVIDE',math('SUBTRACT',separate.outputs[1],offset[1]),offset[3]),coords.inputs[1])
        ls.new(texture(cosmetic(param(ident)),label,coords.outputs[0]).outputs[0],group.inputs[label])
    for output,socket in [('Surface color','Base Color'),('Roughness','Roughness'),('Metallic','Metallic')]:
        ls.new(group.outputs[output],shader.inputs[socket])
    m['原生绑定状态']='部分接入；未通过游戏一致性验证'
    # Eye shader: retain the source geometry and feed the checked full UV group
    # with source tangents, packed vertex-color bent normal and side flag.
    eye=json.loads((OUT/'eye-attribute-bindings.json').read_text('utf8'))
    ob=bpy.data.objects['face | eyes_lm1'];em=bpy.data.materials['客户妆容 | eyes_lm1']
    assert len(ob.data.vertices)==len(eye['vertices'])
    old_eye_binding(em,cosmetic(param(230200)),params,original('eyes_lm1')['floats'])
    ns,ls=em.node_tree.nodes,em.node_tree.links
    g=ns.new('ShaderNodeGroup');g.node_tree=eye_group();g.name='游戏原生视角折射'
    normals=np.array(eye['normals']);tangent=np.array(eye['source_tangents']);color=np.array(eye['source_vertex_colors'])
    n=normals@C[:3,:3];t=tangent@C[:3,:3]
    bent=t*(color[:,0:1]*2-1)+np.cross(n,t)*np.array(eye['source_tangent_w'])[:,None]*(color[:,1:2]*2-1)+n*(color[:,2:3]*2-1)
    for label,values in [('NativeNormal',n),('NativeTangent',t),('NativeBent',bent)]:
        attr=ob.data.attributes.get(label) or ob.data.attributes.new(label,'FLOAT_VECTOR','POINT')
        attr.data.foreach_set('vector',values.astype('f').ravel())
    attr=ob.data.attributes.get('NativeSide') or ob.data.attributes.new('NativeSide','FLOAT','POINT');attr.data.foreach_set('value',(color[:,3]>.5).astype('f'))
    for attribute,port in [('NativeNormal','Normal'),('NativeTangent','Tangent'),('NativeBent','Bent normal'),('NativeSide','Side')]:
        node=ns.new('ShaderNodeAttribute');node.attribute_name=attribute
        ls.new(node.outputs['Fac' if port=='Side' else 'Vector'],g.inputs[port])
    geo=ns.new('ShaderNodeNewGeometry');sep=ns.new('ShaderNodeSeparateXYZ');ls.new(geo.outputs['Incoming'],sep.inputs[0]);view=ns.new('ShaderNodeCombineXYZ')
    for target,source_axis,sign in [(0,0,-1),(1,2,1),(2,1,-1)]:
        node=ns.new('ShaderNodeMath');node.operation='MULTIPLY';node.inputs[1].default_value=sign;ls.new(sep.outputs[source_axis],node.inputs[0]);ls.new(node.outputs[0],view.inputs[target])
    ls.new(view.outputs[0],g.inputs['View']);uv=ns.new('ShaderNodeTexCoord');ls.new(uv.outputs['UV'],g.inputs['UV'])
    efloats=original('eyes_lm1')['floats']
    for name,value in [('Diameter L',param(230201)),('Diameter R',param(230201,'2')),('Pupil L',param(230203)),('Pupil R',param(230203,'2')),
                       ('Depth offset',efloats['_IrisDepthOffset']),('Parallax depth',efloats['_ParallaxDepth']),('IOR',efloats['_IrisIOR'])]:g.inputs[name].default_value=value
    ls.new(g.outputs['Iris UV'],ns['原生虹膜径向采样'].inputs[0])
    # Source native double-transparent alpha: no UV-height mask.
    lm=bpy.data.materials['客户妆容 | eyelash_lm1'];ns,ls=lm.node_tree.nodes,lm.node_tree.links
    lshader=next(n for n in ns if n.type=='BSDF_PRINCIPLED');luv=ns.new('ShaderNodeTexCoord').outputs['UV']
    main=texture(cosmetic(param(230100)),'Lash native main',luv)
    specfile=source['textures'][original('eyelash_lm1')['textures']['_SpecGlossMap']]['file']
    spec=texture(specfile,'Lash native SpecGloss',luv,0);ch=ns.new('ShaderNodeSeparateColor');ls.new(spec.outputs[0],ch.inputs[0])
    cutoff=original('eyelash_lm1')['floats']['_Cutoff'];is_lash=math('GREATER_THAN',ch.outputs[0],.5)
    high=math('MULTIPLY',math('SUBTRACT',1,math('LESS_THAN',main.outputs['Alpha'],cutoff)),math('MINIMUM',math('DIVIDE',main.outputs['Alpha'],cutoff),1))
    a=math('ADD',math('MULTIPLY',is_lash,high),math('MULTIPLY',math('SUBTRACT',1,is_lash),main.outputs['Alpha']))
    ls.new(a,lshader.inputs['Alpha']);lm.surface_render_method='DITHERED'
    after={o.name:hashlib.sha256(np.array([v.co[:] for v in o.data.vertices],dtype='<f4').tobytes()).hexdigest() for o in bpy.data.objects if o.type=='MESH'}
    assert before==after and not any(me.shape_keys and '参考图校准' in me.shape_keys.key_blocks for me in bpy.data.meshes)
    report={'attached_to_customer_model':True,'geometry_changed':False,'manual_reference_calibration':False,
            'texture_bindings':bound,'new_source_eye_vertex_attributes':['NativeNormal','NativeTangent','NativeBent','NativeSide'],
            'completed':['native makeup group wired to skin/lip/eyeshadow/eyebrow textures and customer parameters',
                         'source sRGB flags for makeup masks','source vertex attributes feed native view-dependent eye UV',
                         'source double-transparent alpha replaces arbitrary lash UV-height cutoff'],
            'disabled_unresolved':['blush matrix and inherited layer alpha','secondary lip layer default inheritance'],
            'unverified':['native bone evaluation and normals/tangents','version2 roughness migration','host parameter-to-uniform equivalence',
                          'source-coordinate eye frame under animated object transforms','native lighting BRDF; study still uses Blender lighting'],
            'native_face_complete':False}
    (OUT/'model-binding-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
    bpy.context.scene['原生一致性已验证']=False
    return report
