"""Build/search an evidence-preserving catalog; game installation is read-only."""
import argparse
from collections import Counter
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import struct
import sys
import uuid

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / 'artifacts/game-research/test-stars-20261103'
OUT = ROOT / 'artifacts/game-research/animation-resource-catalog'
DB = OUT / 'resources.sqlite'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def index_string(data, pos, end):
    length = 0
    for shift in range(0, 35, 7):
        assert pos < end
        value = data[pos]
        pos += 1
        length |= (value & 127) << shift
        if not value & 128:
            break
    else:
        raise ValueError('Invalid string length prefix')
    assert length <= 4096 and pos + length <= end
    return data[pos:pos+length].decode('utf8'), pos+length, pos


def row_name(raw):
    length, = struct.unpack_from('<I', raw, 4)
    assert length < 10000 and 8 + length * 2 <= len(raw)
    return raw[8:8+length*2].decode('utf-16-le'), 8+length*2


def classify(path):
    stem = Path(path).stem.lower()
    ext = Path(path).suffix.lower()
    tags = []
    for label, pattern in [('hair', r'hair|hairstyle'), ('face', r'face|cosmetic|makeup|iris|eyebrow|eyelash'),
                           ('animation', r'/animation[s]?/|/anim/|\.anim$|\.controller$|animationclip|animator'),
                           ('effects', r'/fx/|/effect[s]?/|/fx_|particle'), ('rig', r'avatar|skeleton|bindpose'),
                           ('cloth', r'cloth|fabric'), ('scene', r'/scene[s]?/|environment|terrain')]:
        if re.search(pattern, path):
            tags.append(label)
    if ext in ['.fbx', '.obj', '.mesh']:
        tags.append('model')
    if ext == '.mat':
        tags.append('material')
    if ext in ['.png', '.tga', '.dds', '.psd', '.exr', '.jpg', '.tif', '.tiff']:
        tags.append('texture')
    if ext == '.prefab':
        tags.append('prefab')
    if ext in ['.bytes', '.json', '.pb']:
        tags.append('data')
    return stem, ext, tags


def build():
    snapshot = json.loads((BASE / 'snapshot.json').read_text('utf8'))
    audit = json.loads((BASE / 'index/index-audit.json').read_text('utf8'))
    live = Path(audit['source'])
    assert sha(live.read_bytes()) == audit['sha256'], 'Game index changed; refresh source snapshot first'
    data = (BASE / 'index/appres-index.dat').read_bytes()
    assert sha(data) == audit['entry_sha256']
    bundles = json.loads((BASE / 'index/bundles.json').read_text('utf8'))
    rows = json.loads((BASE / 'configs/all-rows.json').read_text('utf8'))
    decoded_audit = json.loads((BASE / 'configs/decode-audit.json').read_text('utf8'))
    files = {f['name']: (BASE / 'configs/decoded' / (f['name'] + '.ddbl')).read_bytes() for f in decoded_audit['decoded']}
    for f in decoded_audit['decoded']:
        assert sha(files[f['name']]) == f['sha256'] and f['exact_file_consumption']
    OUT.mkdir(parents=True, exist_ok=True)
    temporary = OUT / ('resources.' + uuid.uuid4().hex + '.building.sqlite')
    con = sqlite3.connect(temporary)
    con.executescript('''
        PRAGMA foreign_keys=ON;
        CREATE TABLE metadata(key TEXT PRIMARY KEY,value_json TEXT NOT NULL);
        CREATE TABLE bundles(bundle TEXT PRIMARY KEY,declared_bytes INTEGER,md5 TEXT,source_present INTEGER,size_matches INTEGER);
        CREATE TABLE assets(id INTEGER PRIMARY KEY,path TEXT NOT NULL,bundle TEXT REFERENCES bundles(bundle),index_offset INTEGER,stem TEXT,extension TEXT);
        CREATE TABLE asset_tags(asset_id INTEGER REFERENCES assets(id),tag TEXT,PRIMARY KEY(asset_id,tag));
        CREATE TABLE config_records(table_name TEXT,record_id INTEGER,name TEXT,strings TEXT,source_file TEXT,source_offset INTEGER,source_bytes INTEGER,sha256 TEXT,PRIMARY KEY(table_name,record_id));
        CREATE TABLE heroes(id INTEGER PRIMARY KEY,name TEXT,sex_text TEXT,custom_face_status TEXT);
        CREATE TABLE items(kind TEXT,id INTEGER,name TEXT,owner_text TEXT,quality TEXT,source_table TEXT,PRIMARY KEY(kind,id));
        CREATE TABLE item_resource_candidates(kind TEXT,item_id INTEGER,reference TEXT,asset_id INTEGER REFERENCES assets(id),evidence TEXT,PRIMARY KEY(kind,item_id,reference,asset_id));
        CREATE TABLE production_status(kind TEXT,item_id INTEGER,appearance_status TEXT,humanoid_motion_status TEXT,custom_face_status TEXT,evidence TEXT,PRIMARY KEY(kind,item_id));
        CREATE INDEX assets_stem ON assets(stem);
        CREATE INDEX assets_path ON assets(path);
        CREATE INDEX asset_tags_tag ON asset_tags(tag);
    ''')
    asset_id = 0
    tag_counts = Counter()
    asset_rows, tag_rows = [], []
    missing_bundles = mismatch_bundles = 0
    stream = live.parent
    for bundle in bundles:
        source = stream / bundle['bundle']
        present = source.is_file()
        matches = present and source.stat().st_size == bundle['bytes']
        missing_bundles += not present
        mismatch_bundles += present and not matches
        con.execute('INSERT INTO bundles VALUES(?,?,?,?,?)', (bundle['bundle'], bundle['bytes'], bundle['md5'], int(present), int(matches)))
        pos, end = bundle['index_start'] + len(bundle['bundle'].encode('utf8')), bundle['index_end']
        assert data[bundle['index_start']:pos].decode() == bundle['bundle']
        sentinel, flags, count = struct.unpack_from('<iiH', data, pos)
        assert (sentinel, flags) == (-1, bundle['record_flags'])
        pos += 10
        for _ in range(count):
            path, pos, offset = index_string(data, pos, end)
            assert path.startswith(('assets/', 'packages/'))
            asset_id += 1
            stem, ext, tags = classify(path)
            asset_rows.append((asset_id, path, bundle['bundle'], offset, stem, ext))
            tag_rows.extend((asset_id, tag) for tag in tags)
            tag_counts.update(tags)
        assert pos == end
        if len(asset_rows) >= 10000:
            con.executemany('INSERT INTO assets VALUES(?,?,?,?,?,?)', asset_rows)
            con.executemany('INSERT INTO asset_tags VALUES(?,?)', tag_rows)
            asset_rows.clear()
            tag_rows.clear()
    con.executemany('INSERT INTO assets VALUES(?,?,?,?,?,?)', asset_rows)
    con.executemany('INSERT INTO asset_tags VALUES(?,?)', tag_rows)
    assert asset_id == snapshot['paths'] and len(bundles) == snapshot['bundles']
    quality_rows = [r for r in rows if r['table'] == 'ItemQualityResource_QualityRef']
    qualities = {r['id']: row_name(files[r['file']][r['offset']:r['offset']+r['bytes']])[0] for r in quality_rows}
    item_rows = []
    verified_names = {}
    for row in rows:
        raw = files[row['file']][row['offset']:row['offset']+row['bytes']]
        assert len(raw) == row['bytes'] and sha(raw) == row['sha256']
        assert struct.unpack_from('<I', raw)[0] == row['id']
        strings = [s['value'] for s in row['strings']]
        name = ''
        if row['table'] in ['FashionConfig_FashionBody', 'WeaponSkin_WeaponSkin', 'HeroFashion_HeroFashion']:
            name, after = row_name(raw)
            verified_names[row['table'], row['id']] = name
        con.execute('INSERT INTO config_records VALUES(?,?,?,?,?,?,?,?)',
                    (row['table'], row['id'], name, json.dumps(strings, ensure_ascii=False), row['file'], row['offset'], row['bytes'], row['sha256']))
        if row['table'] == 'HeroFashion_HeroFashion':
            sex = next((s for s in strings if s in ['female', 'male']), '')
            con.execute('INSERT INTO heroes VALUES(?,?,?,?)', (row['id'], name, sex, 'not_verified_per_hero'))
        kind = {'FashionConfig_FashionBody': 'outfit', 'WeaponSkin_WeaponSkin': 'weapon'}.get(row['table'])
        if kind:
            q = struct.unpack_from('<H' if kind == 'outfit' else '<I', raw, after)[0]
            owner = ' / '.join(s for s in strings if '专属' in s and len(s) < 100)
            con.execute('INSERT INTO items VALUES(?,?,?,?,?,?)', (kind, row['id'], name, owner, qualities.get(q, f'unknown:{q}'), row['table']))
            con.execute('INSERT INTO production_status VALUES(?,?,?,?,?,?)', (kind, row['id'], 'indexed_not_exported', 'not_verified', 'not_verified', 'configuration record; no production readiness inferred'))
            item_rows.append((kind, row['id'], strings))
    for kind, ident, strings in item_rows:
        for reference in set(strings):
            if reference in {'need_replace', 'male', 'female', 'default'}:
                continue
            if not re.fullmatch(r'[a-z][a-z0-9_./-]{3,200}', reference):
                continue
            stem = Path(reference).stem.lower()
            for (resource_id,) in con.execute('SELECT id FROM assets WHERE stem=?', (stem,)).fetchall():
                con.execute('INSERT OR IGNORE INTO item_resource_candidates VALUES(?,?,?,?,?)',
                            (kind, ident, reference, resource_id, 'exact_basename_candidate; dependency/renderer binding unverified'))
    delivery = BASE / 'blender/交付/永劫皮肤预览合集.blend'
    if delivery.is_file():
        for kind, ident in [('outfit', 3400718), ('weapon', 2310486), ('outfit', 3403513), ('weapon', 2312127)]:
            assert con.execute('SELECT 1 FROM items WHERE kind=? AND id=?', (kind, ident)).fetchone()
            con.execute('UPDATE production_status SET appearance_status=?,evidence=? WHERE kind=? AND item_id=?',
                        ('previous_blender_delivery', 'docs/skins/complete-delivery-20261103.md; packed blend present; new custom motion/face pipeline unverified', kind, ident))
    assert sha(live.read_bytes()) == audit['sha256']
    stats = {
        'built_at': datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
        'source_snapshot': 'test-stars-20261103', 'live_index_matches_snapshot': True,
        'source_index_sha256': audit['sha256'], 'bundle_count': len(bundles), 'resource_path_records': asset_id,
        'unique_logical_paths': con.execute('SELECT COUNT(DISTINCT path) FROM assets').fetchone()[0],
        'missing_bundle_files': missing_bundles, 'bundle_size_mismatches': mismatch_bundles,
        'config_record_count': len(rows), 'config_table_count': len(set(r['table'] for r in rows)),
        'items': dict(con.execute('SELECT kind,COUNT(*) FROM items GROUP BY kind')),
        'hero_configuration_rows': con.execute('SELECT COUNT(*) FROM heroes').fetchone()[0],
        'hero_sex_labels': dict(con.execute('SELECT sex_text,COUNT(*) FROM heroes GROUP BY sex_text')),
        'path_tags_nonexclusive': dict(tag_counts),
        'resource_link_candidates': con.execute('SELECT COUNT(*) FROM item_resource_candidates').fetchone()[0],
        'placeholder_references_excluded': ['need_replace', 'male', 'female', 'default'],
        'previous_blender_deliveries': con.execute("SELECT COUNT(*) FROM production_status WHERE appearance_status='previous_blender_delivery'").fetchone()[0],
        'limits': ['Test-server index snapshot only; no formal-server inventory merged.', 'Configuration rows include placeholders and variants; counts are not released unique cosmetics.',
                   'Path tags and basename links are discovery aids, not confirmed asset dependencies or usable animation counts.',
                   'Hair item IDs/names/compatibility, per-hero editable-face permission, generic skin binding and motion retargeting remain to be resolved.',
                   'Bundle files checked for presence/size; payload integrity not hashed in this catalog pass.',
                   'Previously delivered appearance/effects are not proof of customer face import or humanoid action readiness.'],
    }
    con.execute('INSERT INTO metadata VALUES(?,?)', ('summary', json.dumps(stats, ensure_ascii=False)))
    assert con.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    assert not con.execute('PRAGMA foreign_key_check').fetchall()
    con.commit()
    con.close()
    os.replace(temporary, DB)
    (OUT / 'summary.json').write_text(json.dumps(stats, ensure_ascii=False, indent=2), 'utf8')
    print(json.dumps(stats, ensure_ascii=False, indent=2))


def search(query, kind, limit):
    con = sqlite3.connect(f'file:{DB.as_posix()}?mode=ro', uri=True)
    con.row_factory = sqlite3.Row
    if not query:
        print(con.execute("SELECT value_json FROM metadata WHERE key='summary'").fetchone()[0])
        return
    literal = query.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
    pattern = '%' + literal + '%'
    clauses = "(i.name LIKE ? ESCAPE '\\' OR i.owner_text LIKE ? ESCAPE '\\' OR CAST(i.id AS TEXT)=?)"
    args = [pattern, pattern, query]
    if kind:
        clauses += ' AND i.kind=?'
        args.append(kind)
    items = [dict(r) for r in con.execute('SELECT i.*,p.appearance_status,p.humanoid_motion_status,p.custom_face_status FROM items i JOIN production_status p ON p.kind=i.kind AND p.item_id=i.id WHERE ' + clauses + ' ORDER BY i.kind,i.id LIMIT ?', args+[limit])]
    assets = [dict(r) for r in con.execute("SELECT a.id,a.path,a.bundle FROM assets a WHERE a.path LIKE ? ESCAPE '\\' ORDER BY a.id LIMIT ?", (pattern, limit))]
    print(json.dumps({'query': query, 'limit_per_section': limit, 'items': items, 'resource_path_candidates': assets}, ensure_ascii=False, indent=2))
    con.close()


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', action='store_true')
    parser.add_argument('--query', default='')
    parser.add_argument('--kind', choices=['outfit', 'weapon'])
    parser.add_argument('--limit', type=int, default=15)
    args = parser.parse_args()
    assert 1 <= args.limit <= 1000
    if args.build:
        build()
    else:
        search(args.query, args.kind, args.limit)
