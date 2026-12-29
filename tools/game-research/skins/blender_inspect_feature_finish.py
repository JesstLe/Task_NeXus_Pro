import bpy,json,numpy as np
from pathlib import Path
import tn_star_runtime as fx
import tn_star_viewer as ui
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/test-stars-20261103/blender'
scene=bpy.data.scenes['妖刀姬_星格预览'];environment=next(n for n in scene.world.node_tree.nodes if n.type=='TEX_ENVIRONMENT');im=environment.image
p=np.empty(len(im.pixels),dtype=np.float32);im.pixels.foreach_get(p);p=p.reshape((im.size[1],im.size[0],4))[::4,::4].copy();rgb=np.maximum(p[:,:,:3],0);p[:,:,:3]=(rgb/(1+rgb))**(1/2.2);p[:,:,3]=1
preview=bpy.data.images.new('HDR inspection',width=p.shape[1],height=p.shape[0],alpha=False);preview.pixels.foreach_set(p.ravel());preview.filepath_raw=str(OUT/'garden-assets/hdr-inspection.png');preview.file_format='PNG';preview.save();bpy.data.images.remove(preview)
report={'world_image':{'name':im.name,'size':list(im.size),'colorspace':im.colorspace_settings.name},'lights':[(o.name,o.data.energy,list(o.location)) for o in scene.objects if o.type=='LIGHT'],'emitters':[]}
weapon=bpy.data.scenes['阔刀_星格预览'];control=bpy.data.objects['星格数值 | weapon'];snapshot=[int(control[l]) for l in ui.LABELS['weapon']]
for l,v in zip(ui.LABELS['weapon'],[9999,999,1]):control[l]=v
ui.apply_values(weapon);weapon.frame_set(61)
for row in fx.data()['emitters']:
 o=bpy.data.objects[row['object']]
 if row['kind']=='weapon' and not o.hide_render:
  coords=np.array([v.co[:] for v in o.data.vertices]);colors=np.array([v.color[:] for v in o.data.color_attributes['FXColor'].data]);report['emitters'].append({'name':o.name,'active':o.get('active_particles'),'pos_min':coords.min(0).tolist(),'pos_max':coords.max(0).tolist(),'max_color':colors.max(0).tolist(),'material':o.active_material.name})
for l,v in zip(ui.LABELS['weapon'],snapshot):control[l]=v
ui.apply_values(weapon)
(OUT/'feature-finish-inspection.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf8')
print(json.dumps(report,ensure_ascii=False)[:10000])
