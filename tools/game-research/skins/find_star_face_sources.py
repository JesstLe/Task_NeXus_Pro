import test_server_stars as t
import json,sys
sys.stdout.reconfigure(encoding='utf-8');records,context=t.index()
rows=[{'path':p['path'],'bundle':r['bundle']} for r in records for p in r['assets'] if ('yaodaoji' in p['path'] and any(w in p['path'] for w in ['face','head','facial'])) or 'female_asian_yaodaoji' in p['path']]
generic=[{'path':p['path'],'bundle':r['bundle']} for r in records for p in r['assets'] if (any(w in p['path'] for w in ['/head','/face','/facial','/ch_f_asian']) and p['path'].endswith(('.prefab','.bytes','.asset'))) and not any(w in p['path'] for w in ['/gui/','/effect/','/anim','/audio/'])]
cosmetic=[{'path':p['path'],'bundle':r['bundle']} for r in records for p in r['assets'] if any(w in p['path'] for w in ['face','avatar','cosmetic']) and p['path'].endswith(('.bytes','.txt','.json','.xml','.asset')) and not any(w in p['path'] for w in ['/gui/','/effect/','/anim','/audio/','/material/'])]
(t.OUT/'blender/source/features/cosmetic-paths.json').write_text(json.dumps(cosmetic,ensure_ascii=False,indent=2),'utf-8')
(t.OUT/'blender/source/features/generic-face-paths.json').write_text(json.dumps(generic,ensure_ascii=False,indent=2),'utf-8')
(t.OUT/'blender/source/features/face-paths.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),'utf-8')
print(json.dumps({'count':len(rows),'cosmetic_count':len(cosmetic),'cosmetic':cosmetic[:110]},ensure_ascii=False))
