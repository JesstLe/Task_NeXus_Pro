"""Render selected client presets in the live MCP-owned Blender scene."""
import bpy
import json
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender'
job=json.loads((OUT/'render-job.json').read_text('utf-8'))
apply=bpy.app.driver_namespace['star_apply_preset'];scenes=bpy.app.driver_namespace['star_scenes']
parameters=apply.__globals__['parameters'];objects=apply.__globals__['objects']
results=[]
for ident in job['ids']:
    preset=next(p for p in parameters['presets'] if p['preview_id']==ident);kind=preset['kind'];scene=scenes[kind]
    bpy.context.window.scene=scene
    apply(kind,ident)
    if kind=='hero':
        values=parameters['evaluated'][f'hero_{ident}']['groups'];g=next(g for g in values if g['name']=='外观异变');show=next(r['value'] for r in g['rules'] if r['name']=='腰部皮肤显示')
        if 'hero | body_01' in objects:objects['hero | body_01'].hide_render=not show
    scene.cycles.samples=48
    folder=OUT/'renders';folder.mkdir(exist_ok=True);dest=folder/(kind+'_'+str(ident)+'.png');scene.render.filepath=str(dest)
    (OUT/'render-progress.json').write_text(json.dumps({'preset':ident,'kind':kind,'status':'rendering','time':time.time()}),'utf-8')
    start=time.time();bpy.ops.render.render(write_still=True,scene=scene.name)
    row={'preset':ident,'kind':kind,'values':preset['values'],'file':str(dest),'seconds':time.time()-start,'engine':scene.render.engine,'samples':scene.cycles.samples};results.append(row)
    (folder/(kind+'_'+str(ident)+'.json')).write_text(json.dumps(row,ensure_ascii=False,indent=2),'utf-8')
    (OUT/'render-progress.json').write_text(json.dumps({'preset':ident,'kind':kind,'status':'completed','seconds':row['seconds']}),'utf-8')
print(json.dumps(results,ensure_ascii=False))
