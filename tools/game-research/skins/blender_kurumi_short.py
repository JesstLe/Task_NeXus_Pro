"""Build an editable, customer-face Kurumi five-second animation in Blender."""
import bpy
import bmesh
import json
import math
from pathlib import Path
import random
import sys
import hashlib

import numpy as np
from mathutils import Matrix, Vector, Quaternion
sys.path.insert(0, str(Path(__file__).resolve().parent))
from blender_star_parameters import evaluate, color32, srgb_linear

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'artifacts/game-research/kurumi-custom-5s'
SRC = json.loads((OUT / 'compiled.json').read_text('utf8'))
RULE = json.loads((OUT / 'source/star-rule.json').read_text('utf8'))
COS = json.loads((OUT / 'source/cosmetics/assets.json').read_text('utf8'))
AVATAR = next(iter(json.loads((ROOT / 'artifacts/game-research/test-stars-20261103/blender/source/features/face/ch_f_avatar_data.json').read_text('utf8')).values()))['tree']
PARAMS = SRC['customer']['parameters']

bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
scene = bpy.context.scene
scene.name = '胡桃_灯海回眸_5秒'
scene.frame_start, scene.frame_end = 1, 150
scene.render.fps = 30
scene.render.engine = 'BLENDER_EEVEE_NEXT'
scene.eevee.taa_render_samples = 64
scene.eevee.use_raytracing = True
scene.render.engine = 'CYCLES'
scene.cycles.samples = 32
scene.cycles.use_denoising = True
scene.cycles.transparent_max_bounces = 64
prefs = bpy.context.preferences.addons['cycles'].preferences
prefs.compute_device_type = 'OPTIX'
prefs.get_devices()
for device in prefs.devices:
    device.use = device.type == 'OPTIX'
scene.cycles.device = 'GPU'
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGB'
scene.render.use_stamp = False
scene.render.use_stamp_filename = False
scene.render.film_transparent = False
scene.render.use_compositing = True
scene.view_settings.view_transform = 'AgX'
scene.view_settings.look = 'AgX - Medium High Contrast'
scene.view_settings.exposure = -.15
scene.world.use_nodes = True
scene.world.node_tree.nodes['Background'].inputs[0].default_value = (.09, .13, .24, 1)
scene.world.node_tree.nodes['Background'].inputs[1].default_value = .32
wn = scene.world.node_tree.nodes
wl = scene.world.node_tree.links
wd = wn.new('ShaderNodeTexCoord')
wz = wn.new('ShaderNodeSeparateXYZ')
wl.new(wd.outputs['Normal'], wz.inputs[0])
wf = wn.new('ShaderNodeMapRange')
wf.inputs['From Min'].default_value = 0
wf.inputs['From Max'].default_value = -.4
wl.new(wz.outputs['Z'], wf.inputs[0])
wm = wn.new('ShaderNodeMixRGB')
wm.inputs[1].default_value = (.012, .022, .043, 1)
wm.inputs[2].default_value = (.09, .13, .24, 1)
wl.new(wf.outputs[0], wm.inputs[0])
wl.new(wm.outputs[0], wn['Background'].inputs['Color'])
scene.use_nodes = True
nodes = scene.node_tree.nodes
nodes.clear()
layer = nodes.new('CompositorNodeRLayers')
layer.scene = scene
glow = nodes.new('CompositorNodeGlare')
glow.glare_type = 'FOG_GLOW'
glow.quality = 'MEDIUM'
glow.threshold = 2.5
glow.mix = -.93
composite = nodes.new('CompositorNodeComposite')
scene.node_tree.links.new(layer.outputs['Image'], glow.inputs['Image'])
scene.node_tree.links.new(glow.outputs['Image'], composite.inputs['Image'])

images = {}
materials = {}


def image(path, color=True):
    cache = str(path) + str(color)
    if cache not in images:
        im = bpy.data.images.load(str(path), check_existing=False)
        im.name = hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16] + ('_color' if color else '_data')
        im.alpha_mode = 'CHANNEL_PACKED'
        im.colorspace_settings.name = 'sRGB' if color else 'Non-Color'
        images[cache] = im
    return images[cache]


def material_start(name, base=(.6, .6, .6, 1), rough=.45, metal=0):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    n = material.node_tree.nodes
    n.clear()
    shader = n.new('ShaderNodeBsdfPrincipled')
    shader.inputs['Base Color'].default_value = base
    shader.inputs['Roughness'].default_value = rough
    shader.inputs['Metallic'].default_value = metal
    output = n.new('ShaderNodeOutputMaterial')
    material.node_tree.links.new(shader.outputs[0], output.inputs[0])
    return material, shader


def linked(m, socket, value):
    if hasattr(value, 'node'):
        m.node_tree.links.new(value, socket)
    else:
        socket.default_value = value


def mathn(m, op, a, b=0):
    n = m.node_tree.nodes.new('ShaderNodeMath')
    n.operation = op
    linked(m, n.inputs[0], a)
    linked(m, n.inputs[1], b)
    return n.outputs[0]


def mix(m, weight, a, b, mode='MIX'):
    n = m.node_tree.nodes.new('ShaderNodeMixRGB')
    n.blend_type = mode
    for socket, v in zip(n.inputs, [weight, a, b]):
        linked(m, socket, v)
    return n.outputs[0]


def texture(m, path, color=True, uv=None):
    n = m.node_tree.nodes.new('ShaderNodeTexImage')
    n.image = image(path, color)
    n.extension = 'CLIP'
    if uv is not None:
        m.node_tree.links.new(uv, n.inputs[0])
    return n


def source_texture(m, key, color=True, uv=None):
    return texture(m, SRC['textures'][key]['file'], color, uv)


def param(ident, side='1', default=0):
    return PARAMS.get(str(ident), {}).get(side, default)


def color(ids, default=0):
    return tuple(srgb_linear(param(i, default=default)) for i in ids)+(1,)


def cosmetic(ident, field='3'):
    item = next(r for r in COS['items'] if r['id'] == int(ident))
    path = item['properties'].get(field)
    if not isinstance(path, str):
        return None
    return COS['images'].get(path.lower(), {}).get('file')


def packed_normal(m, shader, tx, strength=.35):
    n, links = m.node_tree.nodes, m.node_tree.links
    separate = n.new('ShaderNodeSeparateColor')
    links.new(tx.outputs[0], separate.inputs[0])
    x = mathn(m, 'SUBTRACT', mathn(m, 'MULTIPLY', separate.outputs[0], 2), 1)
    y = mathn(m, 'SUBTRACT', mathn(m, 'MULTIPLY', separate.outputs[1], 2), 1)
    zz = mathn(m, 'MAXIMUM', mathn(m, 'SUBTRACT', 1, mathn(m, 'ADD', mathn(m, 'MULTIPLY', x, x), mathn(m, 'MULTIPLY', y, y))), 0)
    z = mathn(m, 'MULTIPLY', mathn(m, 'ADD', mathn(m, 'SQRT', zz), 1), .5)
    rebuilt = n.new('ShaderNodeCombineColor')
    links.new(separate.outputs[0], rebuilt.inputs[0])
    links.new(separate.outputs[1], rebuilt.inputs[1])
    linked(m, rebuilt.inputs[2], z)
    normal = n.new('ShaderNodeNormalMap')
    normal.inputs['Strength'].default_value = strength
    links.new(rebuilt.outputs[0], normal.inputs[1])
    links.new(normal.outputs[0], shader.inputs['Normal'])


def face_material(part):
    name = part['name']
    m, shader = material_start('客户妆容 | ' + name)
    n, links = m.node_tree.nodes, m.node_tree.links
    uv = n.new('ShaderNodeTexCoord').outputs['UV']
    original = SRC['materials'][part['material']]
    main = source_texture(m, original['textures']['_MainTex'], True, uv)
    base = main.outputs['Color']
    if name.startswith('face'):
        skin = texture(m, cosmetic(param(200006)), True, uv)
        base = mix(m, 1, skin.outputs[0], color([200000, 200001, 200002], 1), 'MULTIPLY')
        if '--face-calibrated' in sys.argv:
            base=mix(m,1,base,(1.8,1.8,1.8,1),'MULTIPLY')
        shader.inputs['Roughness'].default_value = .48
        shader.inputs['Subsurface Weight'].default_value = .07
        shader.inputs['Subsurface Radius'].default_value = (.06, .025, .015)
        packed_normal(m, shader, texture(m, cosmetic(param(200006), '4'), False, uv), .45)
        separate = n.new('ShaderNodeSeparateXYZ')
        links.new(uv, separate.inputs[0])
        u = mathn(m, 'MINIMUM', separate.outputs[0], mathn(m, 'SUBTRACT', 1, separate.outputs[0]))
        # Blush is a pair of cheek stamps, below eyebrows/eyeshadow/lip layers.
        # Sampling the radial mask as full-face UV and compositing it last
        # erased the customer's lip and most of the complexion detail.
        bv=n.new('ShaderNodeCombineXYZ')
        for axis, source, center in [(0,u,.325+param(210001)),(1,separate.outputs[1],.635+param(210002))]:
            component=mathn(m,'ADD',mathn(m,'MULTIPLY',mathn(m,'SUBTRACT',source,center),5*param(210003,default=1)),.5)
            linked(m,bv.inputs[axis],component)
        blush=texture(m,cosmetic(param(210000)),False,bv.outputs[0])
        ch=n.new('ShaderNodeSeparateColor');links.new(blush.outputs[0],ch.inputs[0])
        base=mix(m,mathn(m,'MULTIPLY',ch.outputs[0],.6),base,color([210004,210005,210006]))
        def decal_uv(region, mirror=True):
            r = dict(AVATAR[region])
            if region=='m_LipDecalRegion' and '--face-calibrated' in sys.argv:
                r['y']-=30
                r['x']+=38.5
                r['z']-=77
            vec = n.new('ShaderNodeCombineXYZ')
            linked(m, vec.inputs[0], mathn(m, 'DIVIDE', mathn(m, 'SUBTRACT', u if mirror else separate.outputs[0], r['x']/2048), r['z']/2048))
            linked(m, vec.inputs[1], mathn(m, 'DIVIDE', mathn(m, 'SUBTRACT', separate.outputs[1], 1-(r['y']+r['w'])/2048), r['w']/2048))
            return vec.outputs[0]
        for ident, region, colors, density, mirror in [
            (param(220000), 'm_EyebrowDecalRegion', [[220003, 220004, 220005]], param(220001), True),
            (param(230000), 'm_EyeshadowDecalRegion', [[230002, 230003, 230004], [230005, 230006, 230007], [230008, 230009, 230010]], param(230001), True),
            (param(240000), 'm_LipDecalRegion', [[240003, 240004, 240005]], param(240001), False),
        ]:
            tx = texture(m, cosmetic(ident), False, decal_uv(region, mirror))
            ch = n.new('ShaderNodeSeparateColor')
            links.new(tx.outputs[0], ch.inputs[0])
            for i, ids in enumerate(colors):
                base = mix(m, mathn(m, 'MULTIPLY', ch.outputs[i], density), base, color(ids))
    elif name.startswith('eyelash'):
        lash = texture(m, cosmetic(param(230100)), True, uv)
        base = color([230102, 230103, 230104])
        lash_uv = n.new('ShaderNodeSeparateXYZ')
        links.new(uv, lash_uv.inputs[0])
        # The bottom atlas island is the tear/eye-occlusion shell. It must
        # never be rendered as an opaque eyelash-colored patch over the eye.
        lash_region = mathn(m, 'GREATER_THAN', lash_uv.outputs[1], .32)
        linked(m, shader.inputs['Alpha'], mathn(m, 'MULTIPLY', mathn(m, 'GREATER_THAN', lash.outputs['Alpha'], .2), lash_region))
        shader.inputs['Roughness'].default_value = .4
    else:
        if '--face-calibrated' in sys.argv:
            # The original diffuse already contains a brown iris. Do not leave
            # that baked iris as an amber ring outside the customer's iris.
            base=(.72,.69,.68,1)
        sep = n.new('ShaderNodeSeparateXYZ')
        links.new(uv, sep.inputs[0])
        dx, dy = mathn(m, 'SUBTRACT', sep.outputs[0], .5), mathn(m, 'SUBTRACT', sep.outputs[1], .5)
        radius = max(.14, min(.38, param(230201, default=original['floats']['_IrisDail'])))
        if '--face-calibrated' in sys.argv:
            radius=.39
        mask = mathn(m, 'LESS_THAN', mathn(m, 'ADD', mathn(m, 'MULTIPLY', dx, dx), mathn(m, 'MULTIPLY', dy, dy)), radius**2)
        vec = n.new('ShaderNodeCombineXYZ')
        linked(m, vec.inputs[0], mathn(m, 'ADD', mathn(m, 'DIVIDE', dx, 2*radius), .5))
        linked(m, vec.inputs[1], mathn(m, 'ADD', mathn(m, 'DIVIDE', dy, 2*radius), .5))
        iris = texture(m, cosmetic(param(230200)), True, vec.outputs[0])
        # Decode the color consistently with the other cosmetic colors. The
        # previous opaque tear shell, rather than iris tint, caused black holes.
        iris_tint = color([230204, 230205, 230206])
        iriscolor = mix(m, 1, iris.outputs[0], iris_tint, 'MULTIPLY')
        base = mix(m, mask, base, iriscolor)
        shader.inputs['Roughness'].default_value = .23
        shader.inputs['Specular IOR Level'].default_value = .5
        shader.inputs['Coat Weight'].default_value = 1
        shader.inputs['Coat IOR'].default_value = 1.376
        shader.inputs['Coat Roughness'].default_value = .025
    linked(m, shader.inputs['Base Color'], base)
    m.surface_render_method = 'DITHERED'
    return m


def body_material(part):
    key = (part['material'], part.get('shader_apply_group'), part['family'])
    if key in materials:
        return materials[key]
    original = SRC['materials'][part['material']]
    tex = original['textures']
    m, shader = material_start('胡桃 | ' + original['name'], rough=.48)
    n, links = m.node_tree.nodes, m.node_tree.links
    uv = n.new('ShaderNodeTexCoord').outputs['UV']
    main = source_texture(m, tex['_MainTex'], True, uv) if '_MainTex' in tex else None
    base = main.outputs['Color'] if main else (.88, .87, .85, 1)
    is_hair = 'hair' in original['name'] or 'scalp' in original['name']
    if is_hair and '_HighLightingColorA' in original['colors']:
        base = (.83, .72, .49, 1)
        shader.inputs['Roughness'].default_value = .35
        if shader.inputs.get('Anisotropic'):
            shader.inputs['Anisotropic'].default_value = .55
        if main:
            linked(m, shader.inputs['Alpha'], mathn(m, 'GREATER_THAN', main.outputs['Alpha'], .27))
    elif is_hair:
        shader.inputs['Roughness'].default_value = .4
        if main:
            linked(m, shader.inputs['Alpha'], mathn(m, 'GREATER_THAN', main.outputs['Alpha'], .1))
    apply = part.get('shader_apply_group')
    values = {}
    if apply is not None and '_MutateMaskTexture' in tex:
        props = RULE['shaderApplyGroups'][apply]
        group_index = next(p['logicRuleIndex']['x'] for p in props['propertyConfigs'] if RULE['ruleGroups'][p['logicRuleIndex']['x']]['groupName'] != '通用')
        rules = RULE['ruleGroups'][group_index]['ruleDatas']
        for rule in rules:
            if rule['paramType'] != 5:
                continue
            result = evaluate(rule, SRC['star_values'], RULE['dimensionIdConfigs'])
            if result['status'] == 'evaluated':
                values[rule['ruleName']] = result['value']
            else:
                sub = next(s for s in rule['subRules'] if s['subRuleStartNumber'] <= result['input'] <= s['subRuleEndNumber'])
                # This sample deliberately uses a source palette endpoint.
                # Interior mode-2 color interpolation is not claimed as ported.
                assert result['input'] == sub['subRuleStartNumber'] or sub['color32StartValue'] == sub['color32EndValue']
                values[rule['ruleName']] = color32(sub['color32StartValue']['rgba'], sub['gamma'])
        mask = source_texture(m, tex['_MutateMaskTexture'], False, uv)
        channels = n.new('ShaderNodeSeparateColor')
        links.new(mask.outputs[0], channels.inputs[0])
        palette = (1, 1, 1, 1)
        for i, region in enumerate('RGBA'):
            color = values.get('区域'+region+'_颜色'+region)
            if color is None:
                continue
            weight = mask.outputs['Alpha'] if i == 3 else channels.outputs[i]
            palette = mix(m, weight, palette, tuple(color[:3])+(1,))
        base = mix(m, 1, base, palette, 'MULTIPLY')
        if original['name'].startswith('ch_f_japan_onmyoji_cloth01'):
            # Use the source's plaid atlas, RGB as the actual dye masks.
            uv_parts = n.new('ShaderNodeSeparateXYZ')
            links.new(uv, uv_parts.inputs[0])
            vec = n.new('ShaderNodeCombineXYZ')
            for axis in [0, 1]:
                v = mathn(m, 'FRACT', mathn(m, 'MULTIPLY', uv_parts.outputs[axis], 10))
                v = mathn(m, 'MULTIPLY', v, .5)
                linked(m, vec.inputs[axis], mathn(m, 'ADD', v, .5 if axis == 1 else 0))
            plaid = source_texture(m, tex['_MutatePatternTexture'], False, vec.outputs[0])
            ch = n.new('ShaderNodeSeparateColor')
            links.new(plaid.outputs[0], ch.inputs[0])
            dyed = tuple(values['区域A_颜色A'][:3])+(1,)
            for i, region in enumerate('RGB'):
                dyed = mix(m, mathn(m, 'MULTIPLY', ch.outputs[i], .65), dyed, tuple(values['区域'+region+'_颜色'+region][:3])+(1,))
            base = mix(m, .88, base, dyed)
            geo = n.new('ShaderNodeNewGeometry')
            xyz = n.new('ShaderNodeSeparateXYZ')
            links.new(geo.outputs['Position'], xyz.inputs[0])
            linked(m, shader.inputs['Alpha'], mathn(m, 'GREATER_THAN', xyz.outputs[2], .88))
    if original['name'] == 'female_Body':
        base = mix(m, .4, base, (.7, .65, .63, 1))
        if '--face-calibrated' in sys.argv:
            base=mix(m,1,base,(1.6,1.6,1.6,1),'MULTIPLY')
        shader.inputs['Subsurface Weight'].default_value = .12
        shader.inputs['Subsurface Radius'].default_value = (.05, .02, .01)
    if '_BodyTexture' in tex:
        # Stocking geometry uses a dedicated layered atlas shader; retain a
        # white knit base and source lace atlas for this first offline port.
        base = (.86, .84, .82, 1)
        shader.inputs['Roughness'].default_value = .68
        geo = n.new('ShaderNodeNewGeometry')
        sep = n.new('ShaderNodeSeparateXYZ')
        links.new(geo.outputs['Position'], sep.inputs[0])
        band = mathn(m, 'GREATER_THAN', sep.outputs[2], .815)
        base = mix(m, band, base, (.62, .24, .31, 1))
        uv_parts = n.new('ShaderNodeSeparateXYZ')
        links.new(uv, uv_parts.inputs[0])
        vec = n.new('ShaderNodeCombineXYZ')
        # The source top atlas stores lace coverage in B, normal XY in RG.
        u = mathn(m, 'FRACT', mathn(m, 'MULTIPLY', uv_parts.outputs[0], 3.08))
        linked(m, vec.inputs[0], mathn(m, 'MULTIPLY', u, .5))
        h = mathn(m, 'DIVIDE', mathn(m, 'SUBTRACT', sep.outputs[2], .80), .07)
        h = mathn(m, 'MINIMUM', mathn(m, 'MAXIMUM', h, 0), 1)
        linked(m, vec.inputs[1], mathn(m, 'ADD', mathn(m, 'MULTIPLY', h, .5), .5))
        lace = source_texture(m, tex['_TopTexture'], False, vec.outputs[0])
        channels = n.new('ShaderNodeSeparateColor')
        links.new(lace.outputs[0], channels.inputs[0])
        alpha = mathn(m, 'ADD', mathn(m, 'LESS_THAN', sep.outputs[2], .80), mathn(m, 'MULTIPLY', mathn(m, 'GREATER_THAN', sep.outputs[2], .80), channels.outputs[2]))
        linked(m, shader.inputs['Alpha'], mathn(m, 'MULTIPLY', alpha, mathn(m, 'LESS_THAN', sep.outputs[2], .87)))
    linked(m, shader.inputs['Base Color'], base)
    normal_key = tex.get('_BumpMap') or tex.get('_NormalBentMap')
    if normal_key and not is_hair:
        tx = source_texture(m, normal_key, False, uv)
        separate = n.new('ShaderNodeSeparateColor')
        links.new(tx.outputs[0], separate.inputs[0])
        x = mathn(m, 'SUBTRACT', mathn(m, 'MULTIPLY', separate.outputs[0], 2), 1)
        y = mathn(m, 'SUBTRACT', mathn(m, 'MULTIPLY', separate.outputs[1], 2), 1)
        zz = mathn(m, 'MAXIMUM', mathn(m, 'SUBTRACT', 1, mathn(m, 'ADD', mathn(m, 'MULTIPLY', x, x), mathn(m, 'MULTIPLY', y, y))), 0)
        z = mathn(m, 'MULTIPLY', mathn(m, 'ADD', mathn(m, 'SQRT', zz), 1), .5)
        rebuilt = n.new('ShaderNodeCombineColor')
        links.new(separate.outputs[0], rebuilt.inputs[0])
        links.new(separate.outputs[1], rebuilt.inputs[1])
        linked(m, rebuilt.inputs[2], z)
        normal = n.new('ShaderNodeNormalMap')
        normal.inputs['Strength'].default_value = .35
        links.new(rebuilt.outputs[0], normal.inputs[1])
        links.new(normal.outputs[0], shader.inputs['Normal'])
    shader.inputs['Coat Weight'].default_value = .08
    m.surface_render_method = 'DITHERED'
    if is_hair:
        lightpath = n.new('ShaderNodeLightPath')
        transparent = n.new('ShaderNodeBsdfTransparent')
        shadow_mix = n.new('ShaderNodeMixShader')
        links.new(lightpath.outputs['Is Shadow Ray'], shadow_mix.inputs[0])
        links.new(shader.outputs[0], shadow_mix.inputs[1])
        links.new(transparent.outputs[0], shadow_mix.inputs[2])
        output = next(v for v in n if v.type == 'OUTPUT_MATERIAL')
        links.new(shadow_mix.outputs[0], output.inputs['Surface'])
    materials[key] = m
    return m


# Restore a native armature from the exact source bind poses and CRC paths.
data = bpy.data.armatures.new('胡桃源骨架')
rig = bpy.data.objects.new('胡桃 | 人物动作骨架', data)
scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
rig.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
path_to_name = {}
for row in SRC['bones']:
    bone = data.edit_bones.new(row['name'])
    bone.matrix = Matrix(row['matrix'])
    bone.length = .045
    path_to_name[row['path']] = bone.name
for row in SRC['bones']:
    if row['parent_path'] in path_to_name:
        data.edit_bones[path_to_name[row['path']]].parent = data.edit_bones[path_to_name[row['parent_path']]]
bpy.ops.object.mode_set(mode='OBJECT')
rig.select_set(False)
if '--face-calibrated' in sys.argv:
    rig['几何校准']=1.0
    rig.id_properties_ui('几何校准').update(min=0,max=1,description='0=原始参数几何，1=参考图几何校准；材质始终使用修复版')
objects = []
for part in SRC['parts']:
    if part['family'] == 'body' and part['name'] == 'body010':
        continue  # Long sleeve option; the supplied reference uses short sleeves.
    mesh = bpy.data.meshes.new(part['family'] + ' | ' + part['name'])
    faces = part['faces']
    mesh.from_pydata(part['vertices'], [], faces)
    mesh.update()
    material = face_material(part) if part['family'] == 'face' else body_material(part)
    mesh.materials.append(material)
    uvs = mesh.uv_layers.new(name='SourceUV')
    uvs.data.foreach_set('uv', np.array([part['uvs'][v] for face in faces for v in face]).ravel())
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    if part.get('normals'):
        mesh.normals_split_custom_set_from_vertices(part['normals'])
    obj = bpy.data.objects.new(part['family'] + ' | ' + part['name'], mesh)
    scene.collection.objects.link(obj)
    obj.parent = rig
    if part.get('join_vertices'):
        obj.vertex_groups.new(name='脸颈接缝').add(part['join_vertices'], 1, 'REPLACE')
    if part.get('rigid_bone'):
        group = obj.vertex_groups.new(name=part['rigid_bone'])
        group.add(list(range(len(mesh.vertices))), 1, 'REPLACE')
    else:
        groups = [obj.vertex_groups.new(name=path_to_name[p]) for p in part['bone_paths']]
        assignments = {}
        if part['bone_weights'] is None:
            assert len(groups) == 1
            groups[0].add(list(range(len(mesh.vertices))), 1, 'REPLACE')
        else:
            for vi, (ids, weights) in enumerate(zip(part['bone_indices'], part['bone_weights'])):
                for bi, weight in zip(ids, weights):
                    if weight > .00001:
                        assignments.setdefault((int(bi), round(float(weight), 6)), []).append(vi)
        for (bi, weight), indices in assignments.items():
            groups[bi].add(indices, weight, 'REPLACE')
    modifier = obj.modifiers.new('原始权重骨架', 'ARMATURE')
    modifier.object = rig
    obj.hide_render = obj.hide_viewport = part['family'] == 'hair_ss0'
    if part['family'] == 'hair_ss1' and part['name'] == 'hair':
        obj.shape_key_add(name='Basis')
        key = obj.shape_key_add(name='发梢随动')
        verts = np.array(part['vertices'])
        tip = np.clip((1.62 - verts[:, 2])/.6, 0, 1)**1.5
        verts[:, 0] += .018 * tip
        verts[:, 1] += .014 * tip
        key.data.foreach_set('co', verts.ravel())
        for frame, value in [(1, .25), (30, .65), (70, .1), (105, .85), (150, .35)]:
            key.value = value
            key.keyframe_insert('value', frame=frame)
    objects.append(obj)

# Join the matched source boundaries into one continuous skin surface.
bpy.ops.object.select_all(action='DESELECT')
body_obj = next(o for o in objects if o.name == 'body | body')
face_obj = next(o for o in objects if o.name == 'face | face_lm1')
body_obj.select_set(True)
face_obj.select_set(True)
bpy.context.view_layer.objects.active = body_obj
bpy.ops.object.join()
body_obj.name = '胡桃 | 连续头颈与躯体'
group_index = body_obj.vertex_groups['脸颈接缝'].index
bm = bmesh.new()
bm.from_mesh(body_obj.data)
deform = bm.verts.layers.deform.active
seam = [v for v in bm.verts if v[deform].get(group_index, 0) > .5]
before = len(bm.verts)
bmesh.ops.remove_doubles(bm, verts=seam, dist=.0002)
bm.to_mesh(body_obj.data)
bm.free()
body_obj.data.update()
for polygon in body_obj.data.polygons:
    polygon.use_smooth = True
seam_welded = before - len(body_obj.data.vertices)
assert seam_welded > 30, seam_welded

if '--face-calibrated' in sys.argv:
    from kurumi_reference_calibration import calibrate
    face_part=next(p for p in SRC['parts'] if p['name']=='face_lm1')
    face_runtime=json.loads((ROOT/'artifacts/game-research/test-stars-20261103/blender/source/features/face/face-runtime.json').read_text('utf8'))
    face_mesh=next(p['mesh'] for p in face_runtime['parts'] if p['name']=='face_lm1')
    lower_ids={i for i,b in enumerate(AVATAR['m_AvatarBones']) if b['m_Name'] in ['Face_M_Xiazuichun','Face_L_Xiazuice','Face_R_Xiazuice']}
    lower_weights=[]
    for vi in range(len(face_part['vertices'])):
        offset,count=face_mesh['m_AvatarBoneOffsetCount'][2*vi:2*vi+2]
        lower_weights.append(sum(w['m_Weight'] for w in face_mesh['m_AvatarBoneWeights'][offset:offset+count] if w['m_BoneIndex'] in lower_ids))
    lip_lookup={}
    for v,w in zip(face_part['vertices'],lower_weights):
        key=tuple(np.round(v,5));lip_lookup[key]=max(lip_lookup.get(key,0),w)
    for ob, kind in [(body_obj, 'skin'), (bpy.data.objects['face | eyelash_lm1'], 'lashes')]:
        raw=np.array([v.co for v in ob.data.vertices])
        ob.shape_key_add(name='Basis')
        corrected=ob.shape_key_add(name='参考图校准')
        sculpted=calibrate(raw,kind)
        if kind=='skin':
            lw=np.array([lip_lookup.get(tuple(np.round(v,5)),0) for v in raw])
            sculpted[:,2]+=.0062*lw
            assert sum(lw>.01)>100
        corrected.data.foreach_set('co',sculpted.ravel())
        corrected.value=1
        driver=corrected.driver_add('value').driver
        variable=driver.variables.new();variable.name='calibration';variable.type='SINGLE_PROP'
        variable.targets[0].id=rig;variable.targets[0].data_path='["几何校准"]'
        driver.expression='calibration'
        ob['校准说明']='独立参考图形态键；Basis 保留原始捏脸参数生成的几何'
        ob.data.normals_split_custom_set([(0,0,0)]*len(ob.data.loops))
    scene['脸型校准']='原始捏脸数据 + 可关闭的参考图校准；非游戏导入一致性声明'
    # Independently labelled, reference-authored cheek ornament. The supplied
    # photo contains this mark; it is not presented as extracted QR geometry.
    from mathutils.bvhtree import BVHTree
    bpy.context.view_layer.update()
    bvh=BVHTree.FromObject(body_obj,bpy.context.evaluated_depsgraph_get())
    points=[(.047,1.666,.0022),(.049,1.660,.002),(.046,1.652,.0019),(.049,1.644,.0017),(.048,1.631,.001),(.0475,1.619,.0002)]
    controls=np.array(points)
    points=[]
    for i in range(len(controls)-1):
        p0=controls[max(0,i-1)];p1=controls[i];p2=controls[i+1];p3=controls[min(len(controls)-1,i+2)]
        for j in range(8):
            t=j/8
            points.append(.5*((2*p1)+(-p0+p2)*t+(2*p0-5*p1+4*p2-p3)*t*t+(-p0+3*p1-3*p2+p3)*t*t*t))
    points.append(controls[-1])
    decal_vertices=[]
    for x,z,width in points:
        for side in [-1,1]:
            sample_x=x+side*width/2
            hit=bvh.ray_cast(Vector((sample_x,-.3,z)),Vector((0,1,0)))
            for retry in range(12):
                if hit[0] is not None:break
                sample_x*=.97
                hit=bvh.ray_cast(Vector((sample_x,-.3,z)),Vector((0,1,0)))
            assert hit[0] is not None
            decal_vertices.append(hit[0]+hit[1]*.00018)
    decal_faces=[(2*i,2*i+1,2*i+3,2*i+2) for i in range(len(points)-1)]
    me=bpy.data.meshes.new('参考右颊纹饰');me.from_pydata(decal_vertices,[],decal_faces);me.update()
    ob=bpy.data.objects.new('参考妆纹 | 右颊',me);scene.collection.objects.link(ob);ob.parent=rig
    uv_layer=me.uv_layers.new(name='SourceUV')
    for polygon in me.polygons:
        polygon.use_smooth=True
        for li in polygon.loop_indices:
            vi=me.loops[li].vertex_index;uv_layer.data[li].uv=(vi%2,(vi//2)/(len(points)-1))
    dm,ds=material_start('参考妆纹 | 墨紫',(.04,.018,.055,1),rough=.65)
    uv_node=dm.node_tree.nodes.new('ShaderNodeTexCoord');sep=dm.node_tree.nodes.new('ShaderNodeSeparateXYZ')
    dm.node_tree.links.new(uv_node.outputs['UV'],sep.inputs[0])
    edge=mathn(dm,'MINIMUM',mathn(dm,'DIVIDE',sep.outputs[0],.25),mathn(dm,'DIVIDE',mathn(dm,'SUBTRACT',1,sep.outputs[0]),.25))
    edge=mathn(dm,'MINIMUM',edge,1)
    linked(dm,ds.inputs['Alpha'],mathn(dm,'MULTIPLY',edge,.48));me.materials.append(dm)
    group=ob.vertex_groups.new(name='gMan Head');group.add(list(range(len(me.vertices))),1,'REPLACE')
    mod=ob.modifiers.new('随头骨','ARMATURE');mod.object=rig
    ob['来源']='按用户参考图复建，可独立隐藏；非捏脸码提取纹饰'
    for prop in ['hide_render','hide_viewport']:
        driver=ob.driver_add(prop).driver
        var=driver.variables.new();var.name='calibration';var.type='SINGLE_PROP';var.targets[0].id=rig;var.targets[0].data_path='["几何校准"]'
        driver.expression='calibration < 0.5'

ground_offset = .012 - min(v[2] for p in SRC['parts'] if p['family'] == 'body' for v in p['vertices'])
rig.location.z = ground_offset


def rotate_bone(name, axis, angle, frame):
    bone = rig.pose.bones[name]
    rest = data.bones[name].matrix_local.to_quaternion()
    bone.rotation_mode = 'QUATERNION'
    delta = Quaternion(Vector(axis), math.radians(angle))
    if name == 'gMan L Hand' and frame >= 100:
        delta = Quaternion(Vector((0, 1, 0)), math.radians(-35)) @ delta
    bone.rotation_quaternion = rest.inverted() @ delta @ rest
    bone.keyframe_insert('rotation_quaternion', frame=frame, group=name)


for frame, head, spine, upper, forearm, hand in [
    (1, -24, -5, 23, -5, -4), (38, -23, -4, 23, -5, -4),
    (72, 7, 2, 18, -15, 0), (100, 5, 3, -17, -95, -12),
    (112, 5, 3, -17, -95, 15), (126, 4, 3, -17, -95, -12),
    (139, 4, 3, -17, -95, 13), (150, 4, 3, -15, -90, 2),
]:
    rotate_bone('gMan Head', (0, 0, 1), head, frame)
    rotate_bone('gMan Spine2', (0, 0, 1), spine, frame)
    rotate_bone('gMan L UpperArm', (0, 1, 0), upper, frame)
    rotate_bone('gMan L Forearm', (0, 1, 0), forearm, frame)
    rotate_bone('gMan L Hand', (0, 0, 1), hand, frame)
    rotate_bone('gMan R UpperArm', (0, 1, 0), -22, frame)
    rotate_bone('gMan R Forearm', (0, 0, 1), 5, frame)

# Reflective night-water stage with paper lanterns and clear ground contact.
floor, shader = material_start('深蓝水面', (.012, .025, .05, 1), .23, .25)
n, links = floor.node_tree.nodes, floor.node_tree.links
coord = n.new('ShaderNodeTexCoord')
noise = n.new('ShaderNodeTexNoise')
noise.inputs['Scale'].default_value = 8
noise.inputs['Detail'].default_value = 2
links.new(coord.outputs['Generated'], noise.inputs['Vector'])
bump = n.new('ShaderNodeBump')
bump.inputs['Strength'].default_value = .2
bump.inputs['Distance'].default_value = .025
links.new(noise.outputs['Fac'], bump.inputs['Height'])
links.new(bump.outputs[0], shader.inputs['Normal'])
bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, -.003))
bpy.context.object.name = '连续水面地面'
bpy.context.object.data.materials.append(floor)
wood, _ = material_start('灯笼 | 胡桃木', (.045, .018, .012, 1), .3)
paper, shader = material_start('灯笼 | 暖色纸面', (.64, .31, .12, 1), .72)
shader.inputs['Emission Color'].default_value = (1, .43, .15, 1)
shader.inputs['Emission Strength'].default_value = 2.8


def cube(name, location, scale, material, bevel=.008):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(material)
    if bevel:
        mod = obj.modifiers.new('圆润边缘', 'BEVEL')
        mod.width, mod.segments = bevel, 2
        obj.modifiers.new('加权法线', 'WEIGHTED_NORMAL')
    return obj


random.seed(32)
for i in range(20):
    y = 1.2 + (i//4)*2.4 + random.uniform(-.25, .25)
    x = [-3.2, -1.5, 1.5, 3.2][i % 4] + random.uniform(-.3, .3)
    size = random.uniform(.18, .26)
    z = .16
    cube('纸灯', (x, y, z), (size, size, .22), paper)
    for a in [-1, 1]:
        for b in [-1, 1]:
            cube('纸灯木框', (x+a*size/2, y+b*size/2, z), (.014, .014, .29), wood, .003)
    for zz in [.035, .285]:
        cube('灯座', (x, y, zz), (size+.055, size+.055, .025), wood, .004)
    light = bpy.data.lights.new('灯笼光', 'POINT')
    light.energy, light.color, light.shadow_soft_size = 6, (1, .44, .16), .13
    obj = bpy.data.objects.new('灯笼光', light)
    scene.collection.objects.link(obj)
    obj.location = (x, y, z+.05)


def area(name, position, target, energy, size, color):
    light = bpy.data.lights.new(name, 'AREA')
    light.energy, light.shape, light.size, light.color = energy, 'DISK', size, color
    obj = bpy.data.objects.new(name, light)
    scene.collection.objects.link(obj)
    obj.location = position
    obj.rotation_euler = (Vector(target)-obj.location).to_track_quat('-Z', 'Y').to_euler()


area('暖色主光', (-2, -3, 3.3), (0, 0, 1.2), 320, 3.5, (1, .79, .68))
area('柔和补光', (2, -2, 2.2), (0, 0, 1.25), 130, 3, (.66, .78, 1))
area('月光轮廓', (1.5, 2.3, 3.6), (0, 0, 1.3), 480, 2.5, (.65, .79, 1))
area('面部眼神补光', (-.3, -1.7, 1.9), (0, 0, 1.68), 20, .3, (1, .9, .84))

fog = bpy.data.materials.new('远景水雾')
fog.use_nodes = True
fn = fog.node_tree.nodes
fn.clear()
volume = fn.new('ShaderNodeVolumePrincipled')
volume.inputs['Density'].default_value = .008
volume.inputs['Color'].default_value = (.22, .32, .48, 1)
volume.inputs['Anisotropy'].default_value = .2
fo = fn.new('ShaderNodeOutputMaterial')
fog.node_tree.links.new(volume.outputs['Volume'], fo.inputs['Volume'])
cube('远景水雾', (0, 50, 3), (180, 180, 8), fog, 0)

camera_data = bpy.data.cameras.new('灯海回眸镜头')
camera = bpy.data.objects.new('灯海回眸镜头', camera_data)
scene.collection.objects.link(camera)
scene.camera = camera
focus = bpy.data.objects.new('人物焦点', None)
scene.collection.objects.link(focus)
focus.location = (0, -.03, 1.63)
camera.data.dof.use_dof = True
camera.data.dof.focus_object = focus
camera.data.dof.aperture_fstop = 5.6
for frame, position, target, lens in [
    (1, (1.0, -5.65, 1.42), (0, 0, 1.04), 52),
    (40, (.75, -5.15, 1.48), (0, 0, 1.13), 54),
    (85, (.25, -3.85, 1.55), (0, 0, 1.38), 59),
    (150, (.12, -2.95, 1.65), (0, 0, 1.57), 64),
]:
    camera.location = position
    camera.rotation_euler = (Vector(target)-camera.location).to_track_quat('-Z', 'Y').to_euler()
    camera.data.lens = lens
    camera.keyframe_insert('location', frame=frame)
    camera.keyframe_insert('rotation_euler', frame=frame)
    camera.data.keyframe_insert('lens', frame=frame)

scene['定制脸型'] = '用户分享数据 · 胡桃 · 已按版本迁移'
scene['星格数值'] = SRC['star_values']
scene['发型'] = '初樱绮梦 · 浅金近似染发'
scene['动画说明'] = '原创转头及挥手关键帧；源骨架权重；发梢使用二次形变'
text = bpy.data.texts.new('客户捏脸参数.json')
text.write(json.dumps(SRC['customer'], ensure_ascii=False))
scene.render.filepath = str(OUT / 'frames/frame_')
(OUT / 'frames').mkdir(exist_ok=True)
scene.frame_set(1)
bpy.ops.file.pack_all()
for im in bpy.data.images:
    if im.packed_file:
        im.filepath = '//textures/' + im.name + '.png'
for window in bpy.context.window_manager.windows:
    for area_ in window.screen.areas:
        if area_.type == 'VIEW_3D':
            area_.spaces.active.region_3d.view_perspective = 'CAMERA'
            area_.spaces.active.shading.type = 'MATERIAL'
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / ('胡桃-面部校准.blend' if '--face-calibrated' in sys.argv else '胡桃-灯海回眸-5秒.blend')), compress=True)
report = {'frames': 150, 'fps': 30, 'duration_seconds': 5, 'resolution': [1920, 1080], 'native_armature_bones': len(rig.data.bones),
          'face_body_welded_vertices': seam_welded,
          'source_face_parameters': 328, 'source_face_controls': SRC['source_face_controls'], 'mesh_objects': len(objects), 'packed_images': len(images),
          'star_values': SRC['star_values'], 'ground_offset': ground_offset}
if '--draft' in sys.argv:
    scene.render.resolution_percentage = 50
    scene.eevee.taa_render_samples = 32
    scene.cycles.samples = 16
    scene.render.use_compositing = False
    draft_dir=OUT/('draft-calibrated' if '--face-calibrated' in sys.argv else 'draft')
    draft_dir.mkdir(exist_ok=True)
    report['draft_frames'] = []
    for frame in [1, 72, 112, 150]:
        scene.frame_set(frame)
        scene.render.filepath = str(draft_dir / f'{frame:03d}.png')
        bpy.ops.render.render(write_still=True)
        report['draft_frames'].append(frame)
(OUT / 'scene-audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), 'utf8')
print('KURUMI_SCENE_READY', json.dumps(report, ensure_ascii=False), flush=True)
