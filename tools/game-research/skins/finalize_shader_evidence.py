"""Verify derived exact-object evidence and summarize bounded channel analysis.

Reads existing outputs; only the explicit shader CAB metadata is read from the
installation to resolve its declared external dependency. No shader execution.
"""
from pathlib import Path
import hashlib
import json
import sys

BASE = Path(__file__).resolve().parents[3]
ROOT = BASE / 'artifacts/game-research/chain-sword-star'
OUT = ROOT / 'render-research'


def read(path):
    return json.loads(path.read_text('utf-8'))


def write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def finalize_stars():
    folder = ROOT / 'new-stars'
    audit = read(folder / 'shader-reference-audit.json')
    candidates = read(folder / 'candidate-paths.json')
    expected = {r['path'] for r in candidates if 'lanmeng' in r['path'] and r['path'].endswith('.mat')}
    actual = set()
    for bundle in audit['bundles']:
        directory = read(folder / 'directories' / bundle['bundle'].split('/')[-1] / 'directory-audit.json')
        assert directory['source_sha256'] == bundle['source_sha256']
        cab = next(n for n in directory['nodes'] if n['name'] == bundle['cab'])
        for mat in bundle['materials']:
            assert 0 <= mat['object_offset'] < mat['object_offset'] + mat['object_bytes'] <= cab['bytes']
            assert mat['path'] not in actual
            actual.add(mat['path'])
    assert not audit['failures'] and not audit['matches']
    assert actual == expected and len(actual) == 453 and len(audit['bundles']) == 72
    manifest = read(folder / 'exact-objects/manifest.json')[0]
    raw = Path(manifest['raw_export']).read_bytes()
    tree = read(Path(manifest['tree_export']))
    assert len(raw) == manifest['object_bytes'] and digest(raw) == manifest['raw_sha256']
    assert tree['m_ParsedForm']['m_Name'] == manifest['parsed_shader_name']
    result = {
        'result': 'passed_for_defined_scope', 'shader_raw_length_and_sha256_verified': True,
        'shader_internal_name_matches_path': True, 'candidate_material_paths': len(expected),
        'checked_materials': len(actual), 'unparsed_materials': 0, 'checked_bundles': len(audit['bundles']),
        'unparsed_bundles': 0, 'matches': 0, 'all_object_ranges_within_cab': True,
        'candidate_path_set_exactly_covered': True,
        'decoded_work_bytes': sum(b['decoded_work_bytes'] for b in audit['bundles']),
        'limitation': 'Only the 453 indexed lanmeng .mat paths were checked; no global absence or complete skin identity claim.',
        'historical_incomplete_audit': 'shader-reference-audit-before-header-variation.json',
    }
    write(folder / 'verification.json', result)
    summary = read(folder / 'shader-summary.json')
    summary['material_reference_results'] = result
    write(folder / 'shader-summary.json', summary)
    return result


def resolve_declared_dependency(summary):
    sys.path[:0] = [str(BASE / 'tools/game-research/python'), str(Path(__file__).parent)]
    import UnityPy
    from UnityPy.files.SerializedFile import SerializedFile
    from UnityPy.environment import Environment
    from star_assets import LazyCab
    audit = read(OUT / 'shader-source/directory-audit.json')
    stat = Path(audit['source']).stat()
    assert stat.st_size == audit['source_bytes'] and stat.st_mtime_ns == audit['source_mtime_ns']
    node = next(n for n in audit['nodes'] if n['name'] == summary['cab'])
    reader = LazyCab(audit, node)
    old_load, old_find = SerializedFile.load_dependencies, Environment.find_file
    def disabled(*args, **kwargs):
        raise ValueError('Automatic dependency loading disabled')
    SerializedFile.load_dependencies = disabled
    Environment.find_file = disabled
    try:
        env = UnityPy.load(reader)
        externals = [x.path for x in env.file.externals]
        result = {'declared_dependencies': [
            {**p, 'external_path': externals[p['m_FileID'] - 1] if p['m_FileID'] else summary['cab'],
             'object_loaded': False} for p in summary['dependencies']],
             'metadata_decoded_work_bytes': reader.total_decoded,
             'metadata_blocks': list(reader.used.values()), 'autoload_disabled': True}
        write(OUT / 'declared-dependency-evidence.json', result)
    finally:
        reader.close()
        SerializedFile.load_dependencies, Environment.find_file = old_load, old_find
    return result


def finalize_render():
    summary = read(OUT / 'shader-summary.json')
    raw = (OUT / 'bingjian-main-shader.bin').read_bytes()
    assert len(raw) == summary['object_bytes'] and digest(raw) == summary['raw_sha256']
    manifest = read(OUT / 'platform-4-program-manifest.json')
    segments = [(OUT / f'platform-4-segment-{i}.bin').read_bytes() for i in range(2)]
    for recorded, data in zip(summary['compiled_programs'][0]['segments'], segments):
        assert len(data) == recorded['decoded_bytes'] and digest(data) == recorded['decoded_sha256']
    ends = [4 + 12 * len(manifest), 0]
    for row in manifest:
        i, start, size = row['segment'], row['segment_offset'], row['entry_bytes']
        assert start == ends[i] and start + size <= len(segments[i])
        assert digest(segments[i][start:start + size]) == row['entry_sha256']
        ends[i] += size
    assert ends == [len(s) for s in segments]
    disassembly = read(OUT / 'disassembly-audit.json')
    for row in disassembly['programs']:
        program = manifest[row['index']]
        assert program['exact_material_local_keywords']
        assert digest(Path(program['dxbc']['export']).read_bytes()) == row['dxbc_sha256']
        # write_text uses Windows newlines; its recorded digest covers normalized text.
        assert digest(Path(row['disassembly']).read_text('utf-8').encode()) == row['disassembly_sha256']
    ps = OUT / 'programs/p4-578-kShaderGpuProgramDX11PixelSM50.asm.txt'
    vs = OUT / 'programs/p4-2-kShaderGpuProgramDX11VertexSM50.asm.txt'
    specs = [
        ('normal_rg', 'NormalSpecMap.RG', 'xy=(RG*2-1)*BumpScale; z=sqrt(1-min(dot(xy,xy),1))', ps, 93, 111),
        ('roughness_a', 'NormalSpecMap.A', 'roughness=1-(1-A)*GlossMapScale; used as cube LOD*7 and squared BRDF roughness', ps, 102, 107),
        ('f0_blend_b', 'NormalSpecMap.B', 'albedo=MainTex.rgb*Color.rgb; diffuse=(1-B)*albedo; F0=lerp(globalF0Scalar,albedo,B)', ps, 119, 122),
        ('absorption_r', 'GemParamMap.R', 'absorption=exp(-R*ScatterAbsorbtion); R also enters refracted sample displacement*16*depthScale', ps, 123, 125),
        ('matcap_b', 'GemParamMap.B', 'matcap=sample(SpecMatcap,vertexMatcapUV).rgb*SpecMatcapStr*B', ps, 138, 140),
        ('volume_a', 'GemParamMap.A', 'a0=sample(VolumeTexture,volumeUV).a; uv=volumeUV-normalize(viewTangent).xy*VolumeStrength*a0; v=sample(VolumeTexture,uv); volume=v.rgb*VolumeColor.rgb*v.a*saturate(NdotV-VolumeShrinkStrength)*Gem.A', ps, 126, 136),
        ('volume_matcap_combine', 'GemParamMap.AB', 'volume*Gem.A+matcap; this is one contribution, not the entire final lighting equation', ps, 165, 167),
        ('scatter_g', 'GemParamMap.G', 'scatterMask=lerp(1,G,ScatterUseMask); current material ScatterUseMask=0', ps, 358, 360),
        ('main_alpha_refraction', 'MainTex.A', 'refractionContribution=lerp(refractedScene.rgb,rawMainTex.rgb,MainTex.A)*RefractionStrength; final output alpha=Color.a', ps, 165, 166),
        ('specular_modulate', 'SpecularModulate.xy', 'k=max(pow(max(dot(environmentSpecular,vec3(.3,.5,.2)),0),x)-y,0); environmentSpecular*=k; z unused in this variant', ps, 210, 218),
        ('volume_uv', 'VolumeTextureParam.xyzw', 'volumeUV=baseUV*xy+Time.y*zw', vs, 78, 80),
        ('output_alpha', 'Color.a', 'output.a=Color.a; material=1', ps, 589, 589),
    ]
    evidence = {'shader_path_id': summary['path_id'], 'pixel_blob_index': 578, 'vertex_blob_index': 2,
        'material_keywords': summary['material_keywords'], 'scope': 'Exact material local keywords; no global keyword variant',
        'evidence_kind': 'Static D3D11 bytecode disassembly plus serialized register bindings; not recovered HLSL source',
        'bindings': {'MainTex': 't9', 'NormalSpecMap': 't10', 'GemParamMap': 't11', 'SpecMatcap': 't12', 'VolumeTexture': 't13'},
        'channels': [], 'limits': ['Full game lighting, scene-refraction camera inputs, exposure/tone mapping and animation/FX are not reproduced here.',
                                  'Pseudo formulas describe local dataflow only; environment/global constants remain supplied by the game.',
                                  'Shader state/property export includes unsupported-DXBC comments and is not compilable source.']}
    for key, channel, formula, path, first, last in specs:
        lines = path.read_text('utf-8').splitlines()
        evidence['channels'].append({'id': key, 'channel': channel, 'formula': formula,
           'disassembly': str(path), 'first_line': first, 'last_line': last,
           'instructions': lines[first - 1:last]})
    write(OUT / 'channel-evidence.json', evidence)
    dependency = resolve_declared_dependency(summary)
    result = {'result': 'passed_for_static_evidence_scope', 'shader_raw_length_sha256': True,
       'compiled_segment_length_sha256': True, 'all_1376_program_boundaries_hashes_exact': len(manifest) == 1376,
       'segment_coverage_without_gap_or_overlap': True, 'exact_material_variants_disassembled': len(disassembly['programs']),
       'dxbc_and_normalized_disassembly_sha256_verified': True, 'game_shader_executed': False,
       'game_dll_loaded': False, 'game_files_modified': False, 'original_hlsl_recovered': False,
       'full_game_rendering_equivalence_verified': False, 'dependency': dependency['declared_dependencies']}
    write(OUT / 'verification.json', result)
    return result


if __name__ == '__main__':
    print(json.dumps({'new_stars': finalize_stars(), 'render_research': finalize_render()}, ensure_ascii=True))
