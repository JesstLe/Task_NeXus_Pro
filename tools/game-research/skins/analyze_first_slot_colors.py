"""Enumerate all first-slot outputs and retain source-backed palette intervals."""
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from blender_star_parameters import evaluate

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / 'artifacts/game-research/test-stars-20261103'
OUT = BASE / 'blender/top-star-analysis/first-slot-colors'
RULE_FILES = {'hero': 'ch_f_japan_yaodaoji_lv_ss2_rule.json', 'hair': 'ch_f_japan_yaodaoji_hair_lv_s16_rule.json'}
# Human descriptions of source palette colors, not official cosmetic names.
NAMES = {
    0: ('银白·蓝红纹', '银白系', '银白装甲，蓝色、红橙色图案'),
    83: ('银白·绿红纹', '银白系', '银白装甲，深绿、暗红图案'),
    167: ('银白·灰红纹', '银白系', '银白装甲，灰黑、暗红图案'),
    250: ('金黄·黑灰纹', '金黄系', '金黄色装甲，黑灰辅色与浅色图案'),
    333: ('香槟金·灰绿纹', '金黄系', '浅香槟金装甲，灰色、橄榄绿图案'),
    417: ('银灰·蓝紫纹', '银白系', '银灰装甲，黑色辅件、蓝紫图案'),
    500: ('黑色·荧光绿纹', '黑灰系', '黑色装甲，黄绿图案、金棕辅色'),
    550: ('黑色·红纹', '黑灰系', '黑色装甲，暗红、砖红图案'),
    600: ('黑色·蓝紫纹', '黑灰系', '黑色装甲，紫、蓝、青色图案'),
    650: ('青绿·黄绿纹', '青绿系', '青绿色装甲，黄绿图案、深色辅件'),
    700: ('蓝色·橙红纹', '蓝色系', '浅蓝与蓝色装甲，橙红图案、银色辅件'),
    750: ('紫色·黄绿辅色', '紫色系', '浅紫与深紫装甲，黄绿辅件、紫色图案'),
    800: ('鲜红·黑灰辅色', '红色系', '鲜红装甲，深灰连接件、灰白图案'),
    838: ('金黄·银白辅色', '金黄系', '金黄色装甲，银白连接件、金橙图案'),
    875: ('鲜红·银白辅色', '红色系', '鲜红装甲，银白连接件、暗红橙红图案'),
    913: ('银白·金色辅色', '银白系', '银白装甲，金色内构、金棕辅件'),
    950: ('深红·银灰辅色', '红色系', '深红装甲，银灰辅件、铜金内构'),
    963: ('黑色·粉色辅色', '黑灰系', '黑色装甲，粉色辅件、粉红图案'),
    975: ('粉白', '银白系', '白色与浅粉装甲，粉色图案及少量浅青细节'),
    988: ('深灰·金色辅色', '黑灰系', '深灰装甲，金色辅件、灰色和彩色细节'),
}


def quality(number):
    if number == 0:
        return '凡品'
    if number < 500:
        return '良品'
    if number < 800:
        return '优品'
    return '极品' if number < 950 else '神品'


def main():
    sys.stdout.reconfigure(encoding='utf8')
    OUT.mkdir(exist_ok=True)
    rules = {kind: json.loads((BASE / 'assets' / filename).read_text('utf8')) for kind, filename in RULE_FILES.items()}
    entries = [(kind, gi, ri, group['groupName'], rule, data['dimensionIdConfigs'])
               for kind, data in rules.items()
               for gi, group in enumerate(data['ruleGroups']) for ri, rule in enumerate(group['ruleDatas'])]
    assert len(entries) == 447
    segments = []
    for number in range(1000):
        evaluated = [evaluate(rule, [number, 975, 975, 0], dims) for _, _, _, _, rule, dims in entries]
        assert all(row['status'] == 'evaluated' for row in evaluated)
        values = [row['value'] for row in evaluated]
        digest = hashlib.sha256(json.dumps(values, separators=(',', ':')).encode()).hexdigest()
        if segments and segments[-1]['signature'] == digest:
            segments[-1]['end'] = number
        else:
            segments.append({'start': number, 'end': number, 'signature': digest, 'values': values})
    assert set(row['start'] for row in segments) == set(NAMES)
    assert len({row['signature'] for row in segments}) == len(segments) == 20
    flat_values = []
    family_counts = Counter()
    family_segments = Counter()
    quality_counts = Counter()
    for index, row in enumerate(segments, 1):
        start, end = row['start'], row['end']
        name, family, description = NAMES[start]
        row.update(index=index, count=end-start+1, example=start, name=name, family=family, description=description,
                   quality_counts=dict(Counter(quality(v) for v in range(start, end+1))))
        flat_values.extend(range(start, end+1))
        family_counts[family] += row['count']
        family_segments[family] += 1
        quality_counts.update(row['quality_counts'])
        swatches = []
        source_outputs = []
        for entry, value in zip(entries, row.pop('values')):
            kind, gi, ri, group, rule, _ = entry
            source_outputs.append({'kind': kind, 'group_index': gi, 'rule_index': ri, 'group': group, 'rule': rule['ruleName'], 'value': value})
            if kind == 'hero' and gi == 3 and ri in [0, 12, 25, 33, 45, 55, 65, 75]:
                sub = next(s for s in rule['subRules'] if s['subRuleStartNumber'] <= start <= s['subRuleEndNumber'])
                assert sub['interpolation'] == 0
                rgba = sub['color32StartValue']['rgba']
                swatches.append({'rule_index': ri, 'name': rule['ruleName'], 'srgb': '#' + ''.join(f'{rgba >> (8*i) & 255:02X}' for i in range(3))})
        row['swatches'] = swatches
        row['source_outputs'] = source_outputs
        row['preview_file'] = f'previews/{index:02d}-{start:03d}.png'
    assert flat_values == list(range(1000))
    assert dict(quality_counts) == {'凡品': 1, '良品': 499, '优品': 300, '极品': 150, '神品': 50}
    identity = json.loads((BASE / 'identity-evidence.json').read_text('utf8'))
    def find_hint(value):
        if isinstance(value, dict):
            if value.get('id') == 1111 and value.get('table') == 'RareSkin_Variation':
                return next(s['value'] for s in value['strings'] if '凡品' in s['value'])
            for child in value.values():
                found = find_hint(child)
                if found:
                    return found
        elif isinstance(value, list):
            for child in value:
                found = find_hint(child)
                if found:
                    return found
    hint = find_hint(identity)
    assert hint and '凡品——000——0.12%' in hint and '良品——001~499——59.88%' in hint
    report = {
        'skin': '谪星·零号脉冲', 'slot': 1, 'source_snapshot': 'test-stars-20261103', 'analysis_date': '2026-11-05',
        'fixed_other_slots': [975, 975, 0], 'compared_rule_count': len(entries), 'input_count': 1000, 'palette_count': len(segments),
        'sources': [{'file': 'assets/' + filename, 'sha256': hashlib.sha256((BASE / 'assets' / filename).read_bytes()).hexdigest()} for filename in RULE_FILES.values()],
        'quality_source': {'table': 'RareSkin_Variation', 'id': 1111, 'text': hint},
        'quality_zero_note': 'Rule dimensionIdConfigs groups 000 with quality 2, while the client display text separately calls 000 凡品. Display quality here follows the explicit client text.',
        'quality_counts': dict(quality_counts),
        'family_summary': [{'family': family, 'palette_count': family_segments[family], 'value_count': count} for family, count in family_counts.items()],
        'intervals': segments,
        'limits': ['Colors and family names are descriptive, not official color names.', 'Value counts are not rolling probabilities.', 'Changing other slots can change glow and some associated details.', 'Blender previews approximate the original shaders.'],
        'checks': {'all_1000_numbers_covered_once': True, 'unresolved_rules': 0, 'distinct_output_groups': 20, 'fixed_camera_comparison': True},
    }
    (OUT / 'catalog.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), 'utf8')
    table = ['| 一孔数值（含端点） | 配色描述 | 数值数量 |', '|---|---|---:|']
    table += [f"| {r['start']:03d}–{r['end']:03d} | {r['name']} | {r['count']} |" for r in segments]
    (OUT / 'table.txt').write_text('\n'.join(table) + '\n', 'utf8')
    print(json.dumps({'palettes': len(segments), 'input_count': len(flat_values), 'families': report['family_summary'], 'quality_counts': report['quality_counts']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
