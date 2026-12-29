"""Label fixed-camera palette previews and verify batch completeness."""
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'artifacts/game-research/test-stars-20261103/blender/top-star-analysis/first-slot-colors'


def main():
    catalog = json.loads((OUT / 'catalog.json').read_text('utf8'))
    audit = json.loads((OUT / 'previews/audit.json').read_text('utf8'))
    assert len(audit['presets']) == len(catalog['intervals']) == 20
    tile_w, tile_h, top = 300, 530, 100
    canvas = Image.new('RGB', (tile_w * 5, top + tile_h * 4), '#f2f4f6')
    draw = ImageDraw.Draw(canvas)
    font_path = 'C:/Windows/Fonts/msyh.ttc'
    title = ImageFont.truetype(font_path, 32)
    regular = ImageFont.truetype(font_path, 22)
    small = ImageFont.truetype(font_path, 19)
    draw.text((22, 13), '妖刀姬 · 一孔 20 套配色', font=title, fill='#182536')
    draw.text((23, 59), '二孔 975 / 三孔 975 / 炽光关闭 · 固定光照 · Blender 近似预览', font=regular, fill='#52616c')
    hashes = []
    for index, (row, rendered) in enumerate(zip(catalog['intervals'], audit['presets'])):
        assert rendered['values'] == [row['example'], 975, 975, 0]
        assert rendered['file'] == Path(row['preview_file']).name
        image = Image.open(OUT / row['preview_file']).convert('RGB')
        assert image.size == (600, 900)
        hashes.append(hashlib.sha256(image.tobytes()).hexdigest())
        left, y = (index % 5) * tile_w, top + (index // 5) * tile_h
        draw.text((left + 12, y + 3), f"{row['start']:03d}–{row['end']:03d}  ·  {row['count']} 个值", font=regular, fill='#182536')
        draw.text((left + 12, y + 33), row['name'], font=small, fill='#52616c')
        canvas.paste(image.resize((300, 450), Image.Resampling.LANCZOS), (left, y + 63))
        # Source sRGB chips are separate from the render; no recoloring of images.
        for chip, color in enumerate(row['swatches'][:4]):
            draw.rectangle((left + chip * 75, y + 513, left + (chip + 1) * 75 - 1, y + 523), fill=color['srgb'])
    canvas.save(OUT / '一孔20套配色总览.png')
    catalog['checks'].update(rendered_preview_count=20, unique_preview_pixel_hashes=len(set(hashes)),
                             all_preview_parameters_match=True, image_size=[1500, 2220])
    (OUT / 'catalog.json').write_text(json.dumps(catalog, ensure_ascii=False, indent=2), 'utf8')
    print(json.dumps(catalog['checks'], ensure_ascii=False))


if __name__ == '__main__':
    main()
