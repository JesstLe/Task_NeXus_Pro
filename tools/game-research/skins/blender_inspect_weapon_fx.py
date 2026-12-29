import bpy,json,numpy as np
from pathlib import Path
import tn_star_viewer as ui
s=bpy.data.scenes[ui.SCENES['weapon']];p=ui.features.data();old=(s.tnstar_fx,s.frame_current);s.tnstar_fx=True;s.frame_set(46);ui.features.update_frame(s,True);result=[]
for row in p['emitters']:
    if row['kind']!='weapon':continue
    ob=bpy.data.objects.get(row.get('object',''))
    if not ob:continue
    co=np.array([v.co[:] for v in ob.data.vertices]);nz=co[np.any(abs(co)>.0001,axis=1)];a=ob.data.color_attributes.get('FXColor');color=np.array([v.color[:] for v in a.data]) if a else np.empty((0,4));m=ob.active_material
    result.append({'name':ob.name,'hidden':ob.hide_render,'active':ob.get('active_particles'),'bounds':[nz.min(0).tolist(),nz.max(0).tolist()] if len(nz) else [],'rgba_max':color.max(0).tolist() if len(color) else [],'material':m.name,'emission':[(x.name,x.inputs['Strength'].default_value,x.inputs['Strength'].is_linked) for x in m.node_tree.nodes if x.type=='EMISSION']})
s.tnstar_fx=old[0];s.frame_set(old[1]);path=Path(__file__).resolve().parents[3]/'artifacts/game-research/test-stars-20261103/blender/weapon-fx-inspection.json';path.write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8');print(json.dumps(result[:7],ensure_ascii=False))
