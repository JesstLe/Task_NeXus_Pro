"""Save a portable delivery copy without local render output paths."""
import bpy,json
from pathlib import Path
OUT=Path(__file__).resolve().parents[3]/'artifacts/game-research/kurumi-custom-5s'
DEST=OUT/'交付'
DEST.mkdir(exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(OUT/'胡桃-灯海回眸-5秒.blend'),load_ui=False)
s=bpy.context.scene
s.render.filepath='//frames/frame_'
s.frame_set(1)
for im in bpy.data.images:
    if im.source=='FILE':
        assert im.packed_file
        assert im.alpha_mode=='CHANNEL_PACKED'
        assert im.filepath.replace('\\','/').startswith('//textures/')
for t in bpy.data.texts:
    assert 'https://' not in t.as_string() and 'shareId=' not in t.as_string()
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=str(DEST/'胡桃-灯海回眸-5秒.blend'),compress=True,relative_remap=False)
bpy.ops.wm.open_mainfile(filepath=str(DEST/'胡桃-灯海回眸-5秒.blend'),load_ui=False)
assert bpy.context.scene.render.filepath.replace('\\','/')=='//frames/frame_'
assert all(im.packed_file for im in bpy.data.images if im.source=='FILE')
(DEST/'交付说明.txt').write_text((OUT/'交付说明.txt').read_text('utf8'),'utf8')
print('KURUMI_PORTABLE_COPY_PASS',flush=True)
