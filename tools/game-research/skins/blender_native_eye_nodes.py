"""Eye UV rules translated from the exported game DXBC.

This diagnostic implements the zero-parallax case. It does not replace Blender's
BRDF with the game's lighting or claim full native face equivalence.
"""
import hashlib
from pathlib import Path

import bpy


def apply(material, iris_file, parameters, source_floats):
    nodes, links = material.node_tree.nodes, material.node_tree.links
    shader = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
    original = next(n for n in nodes if n.type == 'TEX_IMAGE')
    uv = nodes.new('ShaderNodeTexCoord').outputs['UV']
    sep = nodes.new('ShaderNodeSeparateXYZ')
    links.new(uv, sep.inputs[0])

    def value(ident):
        if parameters[str(ident)]['1'] != parameters[str(ident)]['2']:
            raise ValueError('this diagnostic currently requires symmetric eye parameters')
        return float(parameters[str(ident)]['1'])

    def math(operation, a, b=0):
        n = nodes.new('ShaderNodeMath')
        n.operation = operation
        for socket, v in zip(n.inputs, (a, b)):
            if hasattr(v, 'node'):
                links.new(v, socket)
            else:
                socket.default_value = v
        return n.outputs[0]

    def polynomial(t):
        # t^3 (t (6t - 15) + 10), same quintic used in the DXBC.
        return math('MULTIPLY', math('POWER', t, 3), math('ADD',
            math('MULTIPLY', t, math('SUBTRACT', math('MULTIPLY', t, 6), 15)), 10))

    diameter = value(230201)
    pupil = value(230203)
    if not 0 < diameter <= 1 or not 0 <= pupil <= 1:
        raise ValueError('invalid diagnostic iris/pupil value')
    x = math('SUBTRACT', sep.outputs[0], .5)
    y = math('SUBTRACT', sep.outputs[1], .5)
    radius = math('SQRT', math('ADD', math('MULTIPLY', x, x), math('MULTIPLY', y, y)))
    # Native _IrisDail is a diameter. Pupil changes the radial sampling power.
    scaled_radius = math('DIVIDE', math('MULTIPLY', radius, 2), diameter)
    warp = math('MULTIPLY', math('POWER', scaled_radius, .2 + 4.8 * pupil), .5)
    reciprocal = math('DIVIDE', warp, math('MAXIMUM', radius, 1e-9))
    coordinate = nodes.new('ShaderNodeCombineXYZ')
    links.new(math('ADD', math('MULTIPLY', x, reciprocal), .5), coordinate.inputs[0])
    links.new(math('ADD', math('MULTIPLY', y, reciprocal), .5), coordinate.inputs[1])
    image = bpy.data.images.load(str(iris_file), check_existing=False)
    image.name = 'native-eye-' + hashlib.sha256(Path(iris_file).read_bytes()).hexdigest()[:12]
    image.alpha_mode = 'CHANNEL_PACKED'
    image.colorspace_settings.name = 'sRGB'
    iris = nodes.new('ShaderNodeTexImage')
    iris.name = '原生虹膜径向采样'
    iris.image = image
    iris.extension = 'EXTEND'
    links.new(coordinate.outputs[0], iris.inputs[0])
    def linear(v):
        return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
    tint = nodes.new('ShaderNodeMixRGB')
    tint.blend_type = 'MULTIPLY'
    tint.inputs[0].default_value = 1
    links.new(iris.outputs[0], tint.inputs[1])
    tint.inputs[2].default_value = tuple(linear(value(i)) for i in (230204, 230205, 230206)) + (1,)
    edge_diameter = max(.001, .95 * diameter)
    edge_width = edge_diameter * source_floats['_ScleraCoff'] ** 5
    sclera = math('DIVIDE', math('SUBTRACT', math('MULTIPLY', radius, 2), edge_diameter), edge_width)
    sclera = math('MINIMUM', math('MAXIMUM', sclera, 0), 1)
    sclera = polynomial(sclera)
    dark = math('MULTIPLY', math('ADD', math('SUBTRACT', math('MULTIPLY', radius, 2), edge_diameter),
                    edge_diameter * source_floats['_IrisDarkenRange'] * 10), source_floats['_IrisDarkenSteepness'])
    dark = math('MINIMUM', math('MAXIMUM', dark, 0), 1)
    dark = math('ADD', source_floats['_IrisDarkenVal'], math('MULTIPLY',
                math('SUBTRACT', 1, polynomial(dark)), 1 - source_floats['_IrisDarkenVal']))
    dark_tint = nodes.new('ShaderNodeMixRGB')
    dark_tint.blend_type = 'MULTIPLY'
    dark_tint.inputs[0].default_value = 1
    links.new(tint.outputs[0], dark_tint.inputs[1])
    links.new(dark, dark_tint.inputs[2])
    combined = nodes.new('ShaderNodeMixRGB')
    combined.name = '原生虹膜与巩膜边界'
    links.new(sclera, combined.inputs[0])
    links.new(dark_tint.outputs[0], combined.inputs[1])
    links.new(original.outputs[0], combined.inputs[2])
    links.new(combined.outputs[0], shader.inputs['Base Color'])
    material['原生采样依据'] = 'lx22standardcharactereye pixel program 8, zero-parallax diagnostic'
    material['原生虹膜直径'] = diameter
    material['原生瞳孔采样指数'] = .2 + 4.8 * pupil
    material['尚未包含'] = 'view-dependent refraction, native BRDF and iris specular map'
    return {'diameter': diameter, 'pupil': pupil, 'radial_exponent': .2 + 4.8 * pupil,
            'manual_reference_calibration_used': False, 'native_lighting_verified': False}
