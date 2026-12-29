"""Render base-color and clay isolation passes for character surface QA."""
import bpy,sys,json,random
from pathlib import Path
OUT = Path(__file__).resolve().parents[3] / 'artifacts/game-research/kurumi-custom-5s'
bpy.ops.wm.open_mainfile(filepath=str(OUT/'胡桃-灯海回眸-5秒.blend'), load_ui=False)
s=bpy.context.scene
s.frame_set(150)
s.render.resolution_percentage=50
s.cycles.samples=8
s.render.use_compositing=False
for ob in s.objects:
    if ob.type=='MESH' and not ob.parent:
        ob.hide_render=True
if '--id' in sys.argv:
    random.seed(83)
    ids={}
    for ob in s.objects:
        if ob.type!='MESH' or ob.hide_render:continue
        c=tuple(random.uniform(.1,.9) for _ in range(3))+(1,)
        mat=bpy.data.materials.new('DIAG | '+ob.name);mat.use_nodes=True
        n=mat.node_tree.nodes;n.clear();e=n.new('ShaderNodeEmission');e.inputs[0].default_value=c
        o=n.new('ShaderNodeOutputMaterial');mat.node_tree.links.new(e.outputs[0],o.inputs[0])
        ob.data.materials.clear();ob.data.materials.append(mat);ids[ob.name]=c
    (OUT/'draft/object-colors.json').write_text(json.dumps(ids,ensure_ascii=False),'utf8')
for mat in bpy.data.materials:
    if not mat.use_nodes: continue
    n=mat.node_tree.nodes; l=mat.node_tree.links
    p=next((v for v in n if v.type=='BSDF_PRINCIPLED'),None)
    out=next((v for v in n if v.type=='OUTPUT_MATERIAL'),None)
    if p is None or out is None:continue
    emit=n.new('ShaderNodeEmission')
    if '--uv' in sys.argv and mat.name.startswith('胡桃 | ch_f_japan_onmyoji_body02'):
        coord=n.new('ShaderNodeTexCoord');l.new(coord.outputs['UV'],emit.inputs[0])
    elif '--marker' in sys.argv and mat.name.startswith('胡桃 | ch_f_japan_onmyoji_body02'):
        emit.inputs[0].default_value=(1,0,0,1)
    elif '--main' in sys.argv and mat.name.startswith('胡桃 | ch_f_japan_onmyoji_body02'):
        first=next(v for v in n if v.type=='TEX_IMAGE')
        l.new(first.outputs['Color'],emit.inputs[0])
    elif p.inputs['Base Color'].is_linked:l.new(p.inputs['Base Color'].links[0].from_socket,emit.inputs[0])
    else:emit.inputs[0].default_value=p.inputs['Base Color'].default_value
    tr=n.new('ShaderNodeBsdfTransparent'); mix=n.new('ShaderNodeMixShader')
    if p.inputs['Alpha'].is_linked:l.new(p.inputs['Alpha'].links[0].from_socket,mix.inputs[0])
    else:mix.inputs[0].default_value=p.inputs['Alpha'].default_value
    l.new(tr.outputs[0],mix.inputs[1]);l.new(emit.outputs[0],mix.inputs[2]);l.new(mix.outputs[0],out.inputs['Surface'])
if '--uv' in sys.argv:
    s.view_settings.view_transform='Raw';s.view_settings.exposure=0
s.render.filepath=str(OUT/('draft/uv.png' if '--uv' in sys.argv else 'draft/marker.png' if '--marker' in sys.argv else 'draft/object-id.png' if '--id' in sys.argv else 'draft/main-only.png' if '--main' in sys.argv else 'draft/albedo.png'))
bpy.ops.render.render(write_still=True)
if '--uv' in sys.argv:
    s.render.image_settings.file_format='OPEN_EXR'
    dest=str(OUT/'draft/uv-linear.exr')
    bpy.data.images['Render Result'].save_render(dest,scene=s)
    im=bpy.data.images.load(dest,check_existing=False)
    for x,y in [(480,320),(480,328),(482,326)]:
        at=((im.size[1]-1-y)*im.size[0]+x)*4
        print('LINEAR_UV',x,y,list(im.pixels[at:at+4]),flush=True)
print('SURFACE_DIAG_READY',flush=True)
