"""Consolidate completed resource coverage and retain unresolved identity limits."""
import collections
import hashlib
import json
import re
from pathlib import Path
import skin_probe as sp
import export_assets as ea

OUT = sp.OUT/'material-scan'


def main():
    audit = json.loads((OUT/'all-indexed-audit.json').read_text('utf-8'))
    targets = json.loads((OUT/'shader-targets.json').read_text('utf-8'))['targets']
    assert not audit['failures']
    assert len(audit['completed']) == len(set(audit['completed'])) == audit['selected_bundles']
    by_shader = collections.defaultdict(list)
    named = []
    count = 0
    skipped = []
    for bundle in audit['completed']:
        p = OUT/'bundles'/(bundle.split('/')[-1]+'.json')
        result = json.loads(p.read_text('utf-8'))
        assert result['bundle'] == bundle and result['target_ids'] == sorted(targets)
        if result.get('large_preload_directory_skipped'):
            skipped.append(bundle)
        count += len(result['materials'])
        for row in result['materials']:
            assert row['offset'] > 0 and 0 < row['bytes'] <= 16*1024*1024
            if re.search(r'taotie|taotei|toatie|zhexingweiba', row['name'], re.I):
                named.append({'bundle': bundle, **row})
        for row in result['matches']:
            by_shader[row['shader_path']].append({'bundle': bundle, **row})
    index_audit = json.loads((sp.COMBAT/'index-audit.json').read_text('utf-8'))
    source = sp.ROOT/'NarakaBladepoint_Data/StreamingAssets/AppRes.info'
    assert hashlib.sha256(source.read_bytes()).hexdigest() == index_audit['sha256']
    shaders = [{'logical_path': t['logical_path'], 'material_count': len(by_shader[t['logical_path']])} for t in targets.values()]
    report = {
        'source_index_sha256': index_audit['sha256'], 'bundles': audit['selected_bundles'],
        'materials': count, 'failures': [], 'target_shaders': len(targets),
        'shader_usage': shaders, 'named_yunqing_materials': named,
        'large_preload_directories_skipped_material_objects_still_scanned': skipped,
        'priority_hits': [r for rows in by_shader.values() for r in rows if 'taotiess0' in r['shader_path'] or 'zhexingweiba' in r['shader_path']],
        'limits': [
            'All current indexed bundle Material objects are covered; this is not proof against runtime-created materials or remote content.',
            'No complete Yunqing god-tier body-to-skin binding was found; hood and ghost effects are partial resources.',
            'An unused compiled Shader is a resource lead, not a confirmed new skin or release-date claim.'
        ]
    }
    ea.save_json(OUT/'global-summary.json', report)
    ea.save_json(OUT/'yunqing-named-materials.json', named)
    print(json.dumps({'bundles': report['bundles'], 'materials': count, 'target_shaders': len(targets),
                      'unused_shaders': [r['logical_path'] for r in shaders if r['material_count'] == 0],
                      'priority_hits': report['priority_hits'], 'large_directory_skips': skipped}))


if __name__ == '__main__':
    main()
