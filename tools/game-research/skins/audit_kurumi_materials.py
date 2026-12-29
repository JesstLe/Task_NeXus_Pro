import bpy,json,hashlib
from pathlib import Path
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/kurumi-custom-5s'
bpy.ops.wm.open_mainfile(filepath=str(OUT/'胡桃-灯海回眸-5秒.blend'),load_ui=False)
src=json.loads((OUT/'compiled.json').read_text('utf8'))
for ob in bpy.context.scene.objects:
    if ob.name!='body | body02':continue
    print('MAT_AUDIT',ob.name,flush=True)
    for slot in ob.material_slots:
        m=slot.material
        for n in m.node_tree.nodes:
            print('NODE',n.name,n.type,[(i.name,i.links[0].from_node.name+':'+i.links[0].from_socket.name if i.is_linked else str(i.default_value)[:110]) for i in n.inputs if hasattr(i,'default_value')],flush=True)
            if n.type=='TEX_IMAGE':
                im=n.image
                expected=[v for v in src['textures'].values() if Path(v['file']).name==Path(im.filepath).name]
                print('IMAGE_HASH',im.name,im.filepath,hashlib.sha256(im.packed_file.data).hexdigest(),[(v['name'],v['sha256']) for v in expected],flush=True)
print('MATERIAL_AUDIT_READY',flush=True)
