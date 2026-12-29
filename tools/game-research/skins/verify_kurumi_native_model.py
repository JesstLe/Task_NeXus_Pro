"""Cold-open structural checks; never substitutes for native face acceptance."""
import bpy,json,hashlib
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[3]
BASE=ROOT/'artifacts/game-research/kurumi-custom-5s'
OUT=BASE/'native-face/model-integration'
def vertices():
    return {o.name:hashlib.sha256(np.array([v.co[:] for v in o.data.vertices],dtype='<f4').tobytes()).hexdigest()
            for o in bpy.data.objects if o.type=='MESH'}
bpy.ops.wm.open_mainfile(filepath=str(BASE/'胡桃-灯海回眸-5秒.blend'),load_ui=False);before=vertices()
bpy.ops.wm.open_mainfile(filepath=str(OUT/'胡桃-原生材质接线检查.blend'),load_ui=False);after=vertices()
assert before==after
assert not any(m.shape_keys and '参考图校准' in m.shape_keys.key_blocks for m in bpy.data.meshes)
m=bpy.data.materials['客户妆容 | face_lm1'];s=next(n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
assert all(s.inputs[n].links[0].from_node.name=='游戏原生妆容运算' for n in ['Base Color','Roughness','Metallic'])
em=bpy.data.materials['客户妆容 | eyes_lm1'];assert em.node_tree.nodes['原生虹膜径向采样'].inputs[0].links[0].from_node.name=='游戏原生视角折射'
eye=bpy.data.objects['face | eyes_lm1'];assert all(eye.data.attributes.get(n) for n in ['NativeNormal','NativeTangent','NativeBent','NativeSide'])
files=[i for i in bpy.data.images if i.source=='FILE'];assert all(i.packed_file for i in files)
settings=json.loads((OUT/'texture-bindings.json').read_text('utf8'))
known={str(Path(v['file']).resolve()):v['color_space'] for v in settings}
checks=[]
for material in [m,bpy.data.materials['客户妆容 | eyelash_lm1']]:
    for node in material.node_tree.nodes:
        if node.type!='TEX_IMAGE' or node.name not in ['Lip mask','Eyeshadow mask','Eyebrow mask','Main','SpecGloss','Lash native main']:continue
        expected=known[str(Path(bpy.path.abspath(node.image.filepath)).resolve())]
        assert node.image.colorspace_settings.name==('sRGB' if expected else 'Non-Color')
        checks.append(node.name)
assert len(checks)==6
assert bpy.context.scene['原生一致性已验证']==False
report={'cold_reopen':True,'mesh_count':len(after),'geometry_unchanged':True,'native_nodes_actually_connected':True,
        'packed_images':len(files),'texture_color_space_checks':checks,'manual_calibration':False,
        'full_native_appearance_passed':False,'claim':'structural integration only'}
(OUT/'cold-integration-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
print('KURUMI_NATIVE_INTEGRATION_COLD_PASS',report,flush=True)
