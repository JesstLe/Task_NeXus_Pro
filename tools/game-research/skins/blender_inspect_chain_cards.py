import bpy,json,numpy as np
import tn_extra_runtime as ex
scene=bpy.data.scenes[ex.SCENES['chain']];scene.tnextra_mode='WATER';scene.frame_set(46);rows=[]
for ob in scene.objects:
    if ob.hide_render or ob.type!='MESH' or not ob.name.startswith(('ExtraSkin | ','ExtraParticle | ')):continue
    p=np.array([v.co[:] for v in ob.data.vertices]);p=p[np.any(abs(p)>.00001,axis=1)]
    if not len(p):continue
    lo=p.min(0);hi=p.max(0)
    if hi[2]>1.4 and hi[0]-lo[0]>.2:rows.append({'name':ob.name,'bounds':[lo.round(3).tolist(),hi.round(3).tolist()],'material':ob.active_material.name,'source':ob.active_material.get('tnextra_source_material')})
print(json.dumps(rows,ensure_ascii=False))
