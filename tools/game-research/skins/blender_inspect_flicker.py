import bpy,json
from pathlib import Path
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/test-stars-20261103/blender'
report={'windows':[],'handlers':{},'eevee':{}}
for win in bpy.context.window_manager.windows:
    row={'scene':win.scene.name,'playing':win.screen.is_animation_playing,'engine':win.scene.render.engine,'frame':win.scene.frame_current,'views':[]}
    for a in win.screen.areas:
        if a.type=='VIEW_3D':
            s=a.spaces.active;row['views'].append({'type':s.shading.type,'lights':s.shading.use_scene_lights,'world':s.shading.use_scene_world,'mode':s.region_3d.view_perspective})
    report['windows'].append(row)
    if hasattr(win.scene,'eevee'):
        report['eevee']={p.identifier:getattr(win.scene.eevee,p.identifier) for p in win.scene.eevee.bl_rna.properties if p.identifier in ['taa_samples','taa_render_samples','use_taa_reprojection','use_shadow_jitter_viewport','use_raytracing','volumetric_samples']}
for label in ['frame_change_post','render_pre','render_post','load_post']:report['handlers'][label]=[getattr(f,'__module__','')+'.'+getattr(f,'__name__','') for f in getattr(bpy.app.handlers,label)]
print(json.dumps(report))
(OUT/'flicker-inspection.json').write_text(json.dumps(report,indent=2),'utf8')
