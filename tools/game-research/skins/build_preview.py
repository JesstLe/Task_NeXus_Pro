"""Build offline previews from exported Unity meshes, never executing game code.

The software PNG is a geometry preview with triangle-average diffuse samples.
The WebGL viewer uses the verified _MainTex binding and the exported UVs.
Neither view reproduces the game's proprietary shader, rigging, or effects.
"""
from __future__ import annotations
import argparse
import base64
import hashlib
import html
import json
import math
import io
import os
import re
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(BASE / "tools/game-research/python"))
from PIL import Image, ImageDraw, ImageFont

ROOT = BASE / "artifacts/game-research/chain-sword-star"
EXPORT = ROOT / "export"
OUT = ROOT / "preview"
PRIMARY = "-4571312367449093429"
SECONDARY = "-7515988328550622986"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def font(size):
    for name in ["C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/arial.ttf"]:
        if Path(name).exists():
            return ImageFont.truetype(name, size)
    return ImageFont.load_default(size=size)


def read_obj(path):
    vertices, uvs, normals, faces = [], [], [], []
    for line in path.read_text("utf-8").splitlines():
        bits = line.split()
        if not bits:
            continue
        if bits[0] == "v": vertices.append([float(x) for x in bits[1:4]])
        elif bits[0] == "vt": uvs.append([float(x) for x in bits[1:3]])
        elif bits[0] == "vn": normals.append([float(x) for x in bits[1:4]])
        elif bits[0] == "f":
            corners = []
            for item in bits[1:]:
                nums = item.split("/")
                corner = []
                for n, values in zip(nums + [""] * (3-len(nums)), [vertices, uvs, normals]):
                    corner.append((int(n)-1 if int(n)>0 else len(values)+int(n)) if n else -1)
                corners.append(corner)
            for i in range(1, len(corners)-1): faces.append([corners[0], corners[i], corners[i+1]])
    return {"vertices": vertices, "uvs": uvs, "normals": normals, "faces": faces}


def rotate(v, yaw, pitch=0):
    x,y,z = v
    x,z = x*math.cos(yaw)+z*math.sin(yaw), -x*math.sin(yaw)+z*math.cos(yaw)
    return x, y*math.cos(pitch)-z*math.sin(pitch), y*math.sin(pitch)+z*math.cos(pitch)


def draw_mesh(image, mesh, box, yaw, texture=None):
    x0,y0,x1,y1 = box
    verts = [rotate(v, yaw, .03) for v in mesh["vertices"]]
    low = [min(v[i] for v in verts) for i in range(3)]
    high = [max(v[i] for v in verts) for i in range(3)]
    center = [(a+b)/2 for a,b in zip(low,high)]
    scale = min((x1-x0)/(high[0]-low[0] or 1), (y1-y0)/(high[1]-low[1] or 1))*.92
    points = [((x-center[0])*scale+(x0+x1)/2, -(y-center[1])*scale+(y0+y1)/2,z) for x,y,z in verts]
    ordered = sorted(mesh["faces"], key=lambda f: sum(points[c[0]][2] for c in f))
    draw = ImageDraw.Draw(image)
    for face in ordered:
        xyz = [verts[c[0]] for c in face]
        a = [xyz[1][i]-xyz[0][i] for i in range(3)]
        b = [xyz[2][i]-xyz[0][i] for i in range(3)]
        normal = [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
        length = math.sqrt(sum(n*n for n in normal)) or 1
        light = .47+.53*abs(sum(n*l for n,l in zip(normal, [.24,.42,.875]))/length)
        color = [124,151,178]
        if texture and all(c[1]>=0 for c in face):
            uv = [sum(mesh["uvs"][c[1]][i] for c in face)/3 for i in range(2)]
            tx = round((uv[0]%1)*(texture.width-1))
            ty = round((1-uv[1]%1)*(texture.height-1))
            color = texture.getpixel((tx,ty))[:3]
        # Modest ambient lift keeps very dark diffuse data readable.
        color = tuple(min(255, round(c*light+18)) for c in color)
        draw.polygon([points[c[0]][:2] for c in face], fill=color)


def static_preview(mesh, texture, output):
    image = Image.new("RGB", (1600,1120), "#e9eef2")
    d = ImageDraw.Draw(image)
    d.text((54,32), "链剑神品 · 2312127 · bingjian", fill="#243a50", font=font(38))
    d.text((56,89), "配置名：【占坑】｜解包网格预览，未还原完整游戏材质与特效", fill="#53697d", font=font(22))
    for i,(angle,label) in enumerate([(0,"视角 A"),(math.pi/2,"视角 B"),(.70,"斜视")]):
        x0 = 36+i*520
        d.rounded_rectangle((x0,147,x0+503,1014), radius=10, fill="#f8fafb")
        d.text((x0+20,164), label, fill="#63788a", font=font(21))
        draw_mesh(image,mesh,(x0+30,208,x0+474,991),angle,texture)
    d.text((55,1041), "主网格 11,998 顶点 / 6,376 三角面 · 原始 UV 主色近似 · 尚未装配或播放动画", fill="#53697d",font=font(20))
    image.save(output)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--static-only", action="store_true")
    p.add_argument("--compose-only", action="store_true", help="Compose previously captured browser views without rebuilding assets")
    p.add_argument("--portable-only", action="store_true", help="Make a standalone copy from the current verified HTML")
    args = p.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.portable_only:
        build_portable((OUT/"index.html").read_text("utf-8"))
        return
    if args.compose_only:
        compose_browser_summary()
        return
    records = json.loads((EXPORT/"manifest.json").read_text("utf-8"))
    main = next(r for r in records if str(r.get("path_id")) == PRIMARY)
    main_obj = EXPORT/main["exports"]["obj"]
    mesh = read_obj(main_obj)
    texture_path = ROOT/"shared-textures/wp_chainsword_bingjian_d.png"
    texture = Image.open(texture_path).convert("RGB") if texture_path.exists() else None
    static_preview(mesh,texture,OUT/"bingjian-main-preview.png")
    print(str(OUT/"bingjian-main-preview.png"),flush=True)
    if args.static_only: return
    build_html(records, main, mesh, texture_path)


def compose_browser_summary():
    """Place browser-rendered evidence into a labeled shareable image."""
    result=Image.new("RGB",(1600,1120),"#e9eef2")
    d=ImageDraw.Draw(result)
    d.text((50,28),"链剑神品 · 2312127 · bingjian",font=font(36),fill="#243a50")
    d.text((51,81),"配置名：【占坑】｜主刃与配件按原始坐标装配",font=font(22),fill="#53697d")
    for i,(filename,label) in enumerate([("webgl-material.png","材质近似 · 关闭冰水叠层"),("webgl-fx.png","加入真实贴图冰水叠层（组合近似）")]):
        source=Image.open(OUT/filename).convert("RGB")
        # Crop only empty browser canvas margins; preserve the rendered mesh pixels.
        x=source.width//2
        source=source.crop((max(0,x-230),0,min(source.width,x+230),source.height-2))
        factor=min(725/source.width,834/source.height)
        source=source.resize((round(source.width*factor),round(source.height*factor)),Image.Resampling.LANCZOS)
        bx=35+i*780
        d.rounded_rectangle((bx,137,bx+755,1013),radius=9,fill="#1b2834")
        result.paste(source,(bx+(755-source.width)//2,157+(834-source.height)//2))
        d.text((bx+20,1027),label,font=font(21),fill="#243a50")
    d.text((55,1080),"来自实际离线 WebGL 截图。未还原完整 Shader、骨骼动画、粒子行为或运行时变换。",font=font(18),fill="#53697d")
    result.save(OUT/"bingjian-rendered-preview.png")
    print(str(OUT/"bingjian-rendered-preview.png"))


def build_html(records, main, mesh, texture_path):
    loaded = []
    for r in records:
        if "obj" not in r.get("exports", {}): continue
        name = r.get("name", "")
        if r["bundle"] == "d/7/d76238beb9fde3c5" or name in (
            "wp_chainsword_zhulong", "wp_chainsword_zhulong_01", "wp_chainsword_zhulong_02"
        ):
            loaded.append(r)
    loaded.sort(key=lambda r: (str(r["path_id"]) != PRIMARY, str(r["path_id"]) != SECONDARY, r["name"]))
    meshes = {}
    provenance = []
    for r in loaded:
        path = EXPORT/r["exports"]["obj"]
        parsed = mesh if str(r["path_id"]) == PRIMARY else read_obj(path)
        if not parsed["vertices"] or not parsed["faces"]: continue
        key = str(r["path_id"])
        meshes[key] = {**parsed, "name": r["name"], "path_id": key,
                       "source_paths": r.get("source_paths", []),
                       "obj": "../export/"+r["exports"]["obj"],
                       "texture": key in (PRIMARY, SECONDARY)}
        provenance.append({"path_id": key, "source_bundle": r["bundle"],
            "source_sha256": r.get("source_sha256"), "source_object_offset": r.get("object_offset"),
            "obj": str(path.relative_to(BASE)), "obj_sha256": sha256(path),
            "vertices": len(parsed["vertices"]), "triangles": len(parsed["faces"]),
            "diffuse_binding_applied": key in (PRIMARY, SECONDARY)})

    # Assemble only meshes with verified identical _MainTex bindings; retain coordinates.
    combined = {"vertices":[],"uvs":[],"normals":[],"faces":[]}
    for key in (PRIMARY, SECONDARY):
        source = meshes[key]
        offsets = [len(combined[k]) for k in ("vertices","uvs","normals")]
        for key2 in ("vertices","uvs","normals"): combined[key2].extend(source[key2])
        combined["faces"].extend([[[c[i]+offsets[i] if c[i]>=0 else -1 for i in range(3)] for c in face] for face in source["faces"]])
    combined.update({"name":"bingjian · 主刃与配件（原始坐标）","path_id":"assembly",
        "source_path_ids":[PRIMARY,SECONDARY],"source_paths":[],"obj":meshes[PRIMARY]["obj"],"texture":True})
    meshes = {"assembly":combined,**meshes}

    all_bindings, fx_images = build_fx_materials(records,meshes)
    body_bindings = {k:v for k,v in all_bindings.items() if k in (PRIMARY,SECONDARY)}
    fx = {k:v for k,v in all_bindings.items() if k not in (PRIMARY,SECONDARY)}

    textures = []
    for suffix, label in [("d", "主色 _MainTex"), ("mask", "参数图 _GemParamMap"), ("nx", "法线高光 _NormalSpecMap")]:
        path = ROOT/f"shared-textures/wp_chainsword_bingjian_{suffix}.png"
        if path.exists(): textures.append({"path": path, "label": label, "name": path.stem})
    for r in records:
        if "png" in r.get("exports", {}):
            textures.append({"path": EXPORT/r["exports"]["png"], "name":r.get("name", "Texture2D"), "label":str(r["path_id"])})
    fx_manifest = ROOT/"preview-textures/textures.json"
    if fx_manifest.exists():
        for r in json.loads(fx_manifest.read_text("utf-8")):
            textures.append({"path": ROOT/"preview-textures"/r["png"],"name":r["name"],"label":str(r["path_id"])})
    matcap=ROOT/"render-research/matcap/crystal_common_04_d.png"
    if matcap.exists(): textures.append({"path":matcap,"name":matcap.stem,"label":"_SpecMatcap · 1045274947501177865"})
    gallery = []
    cols, cellw, cellh = 4, 380, 330
    sheet = Image.new("RGB", (cols*cellw, 85+math.ceil(len(textures)/cols)*cellh), "#e9eef2")
    sd = ImageDraw.Draw(sheet)
    sd.text((25,22), "链剑神品 2312127 与对照素材 · 贴图联系表", font=font(28), fill="#243a50")
    for i,t in enumerate(textures):
        with Image.open(t["path"]) as original:
            t["dimensions"] = original.size
            thumb = original.convert("RGBA")
            thumb.thumbnail((350,245))
            x,y = (i%cols)*cellw,85+(i//cols)*cellh
            sd.rectangle((x+14,y+8,x+cellw-14,y+258), fill="#485665")
            sheet.paste(thumb,(x+(cellw-thumb.width)//2,y+12+(240-thumb.height)//2),thumb)
            sd.text((x+18,y+269),t["name"][:32],font=font(14),fill="#243a50")
            sd.text((x+18,y+292),f'{t["dimensions"][0]} × {t["dimensions"][1]}  {t["label"][:30]}',font=font(13),fill="#53697d")
            small = Image.new("RGB",thumb.size,"#485665")
            small.paste(thumb,(0,0),thumb)
            data = io.BytesIO(); small.save(data,format="JPEG",quality=85)
            uri = "data:image/jpeg;base64,"+base64.b64encode(data.getvalue()).decode()
            target = Path(os.path.relpath(t["path"],OUT)).as_posix()
            gallery.append(f'<a class="texture" href="{html.escape(target)}"><img loading="lazy" src="{uri}" alt="{html.escape(t["name"])}"><strong>{html.escape(t["name"])}</strong><span>{html.escape(t["label"])} · {t["dimensions"][0]} × {t["dimensions"][1]}</span></a>')
    sheet.save(OUT/"textures-contact-sheet.jpg",quality=92)
    compact = [{k:r.get(k) for k in ("name","type","path_id","bundle","source_paths","exports")} for r in records]
    texture_uri = "data:image/png;base64,"+base64.b64encode(texture_path.read_bytes()).decode() if texture_path.exists() else ""
    safe_json = lambda x: json.dumps(x,ensure_ascii=False,separators=(",", ":")).replace("<", "\\u003c")
    # The viewer is plain authored JavaScript, with no external runtime dependency.
    template = HTML_TEMPLATE.split("const $=id")[0]+Path(__file__).with_name("preview_viewer.js").read_text("utf-8")+"\n</script></html>"
    template = template.replace("const meshes=__MESHES__, records=__RECORDS__, textureURI=__TEXTURE__;", "const meshes=__MESHES__, records=__RECORDS__, textureURI=__TEXTURE__, fxBindings=__FX__, fxImages=__FX_IMAGES__, bodyBindings=__BODY__;")
    template = template.replace('<div class="controls">','<div><label for="fxMode">冰、水特效网格</label><select id="fxMode"><option value="off">关闭</option><option value="geometry">原始几何线框</option><option value="simple">真实贴图与参数近似</option></select><label class="small" style="margin-top:10px"><input type="checkbox" id="animate"> 播放纹理滚动</label></div><div class="controls">',1)
    template = template.replace("未还原游戏材质、骨骼动画或粒子特效；网格按导出坐标单独显示。", "未还原完整游戏 Shader、骨骼动画或粒子行为。装配保留原始坐标；冰水显示为贴图与参数近似。")
    template = template.replace("链剑新神品候选", "链剑神品 · 2312127").replace("身份待确认", "配置名：【占坑】").replace("候选分支", "素材分支")
    template = template.replace('<option value="texture">','<option value="material" selected>材质近似（晶体 / HDR）</option><option value="texture">',1)
    template = template.replace('<option value="simple">','<option value="simple" selected>',1)
    motion_path=ROOT/'continuation/skin-motion.json'
    motion=json.loads(motion_path.read_text('utf-8')) if motion_path.exists() else {'meshes':{},'clips':[]}
    template=template.replace('const meshes=','const skinData='+safe_json(motion)+';\nconst meshes=',1)
    template=template.replace('<div class="controls">','<div><label for="pose">链剑原始展示动作</label><select id="pose"><option value="-1">绑定姿态</option></select><input id="poseTime" type="range" min="0" max="1" step="0.0333333" value="0" aria-label="动作时间"><label><input id="posePlay" type="checkbox"> 播放动作</label><span id="poseReadout" class="small"></span></div><div class="controls">',1)
    page = template.replace("__MESHES__",safe_json(meshes)).replace("__RECORDS__",safe_json(compact)).replace("__TEXTURE__",safe_json(texture_uri)).replace("__FX__",safe_json(fx)).replace("__FX_IMAGES__",safe_json(fx_images)).replace("__BODY__",safe_json(body_bindings)).replace("__GALLERY__", "\n".join(gallery))
    (OUT/"index.html").write_text(page,"utf-8")
    build_portable(page)
    audit = {"status":"chain_sword_mythic_config_id_confirmed_formal_name_and_release_unknown", "config_id":2312127,"config_name":"【占坑】", "title":"链剑神品 · 2312127", "primary_mesh_path_id":PRIMARY,
        "renderer":"offline WebGL, original UVs, reconstructed shader channel formulas with studio lighting, half-float HDR accumulation, no game code",
        "static_renderer":"software painter, per-triangle mean diffuse samples; no shader/FX recreation",
        "manifest_sha256":sha256(EXPORT/"manifest.json"), "preview_meshes":provenance,
        "texture_binding":{"mesh_path_ids":[PRIMARY,SECONDARY],"shader_property":"_MainTex","texture_path_id":"-2610321893294531355","path":str(texture_path.relative_to(BASE)),"sha256":sha256(texture_path)},
        "textures":len(textures),"manifest_records":len(records),"fx_material_bindings":fx,"body_material_bindings":body_bindings,
        "shader_evidence":{"path":"render-research/programs/p4-578-kShaderGpuProgramDX11PixelSM50.asm.txt","sha256":sha256(ROOT/"render-research/programs/p4-578-kShaderGpuProgramDX11PixelSM50.asm.txt")},
        "verified_body_channel_semantics":{"NormalSpecMap.RG":"tangent normal XY=(RG*2-1)*BumpScale, Z=sqrt(1-min(dot(XY,XY),1))","NormalSpecMap.B":"diffuse=(1-B)*albedo; F0=lerp(globalF0,albedo,B)","NormalSpecMap.A":"roughnessLike=1-(1-A)*GlossMapScale","GemParamMap.R":"exp(-R*ScatterAbsorbtion), also original refraction/thickness","GemParamMap.G":"scatter mask only when ScatterUseMask=1; this material has 0","GemParamMap.B":"Matcap weight","GemParamMap.A":"Volume weight","Volume":"uv1=uv0-normalize(viewTS).xy*VolumeStrength*sample(uv0).a; sample(uv1).rgb*VolumeColor*sample(uv1).a*saturate(NdotV-VolumeShrinkStrength)*Gem.A","MainTex.A":"original scene-refraction color blend; never main material opacity","SpecularModulate":"x=environment-specular exponent, y=subtractive threshold; not RGB tint"},
        "implemented_material_corrections":["Main blade and accessory use their separate source materials", "water_01 _MainTex and _MainTexColor.a=0.070588 are distinguished from generic _MainTexture", "Source RGB and alpha blend enums are applied separately", "Half-float HDR target accumulates layers before one display tone map", "NormalSpecMap/GemParamMap, original volume alpha/parallax and Matcap weighting use shader-confirmed channel mapping"],
        "limitations":["Formal product name and release state unknown; identity follows the separately documented game configuration evidence", "No complete proprietary shader, rigging, particle playback or animation restoration", "Studio illumination, global dielectric F0=0.04, direct-light BRDF, scattering angular term, normal-to-Matcap projection and final tone mapping remain approximations", "The game's scene-color refraction buffer and reflection probes are unavailable and omitted", "FX material layer combination, some normal packing and mask falloff remain approximate; source texture bindings, scalar/vector values and blend factors are retained", "Recovered water appear/idle clips belong to different mesh instances and disabled players; they are extracted but not applied to the displayed five FX meshes", "Comparison zhulong geometry has no texture binding applied", "Original OBJ coordinates used for the main blade and accessory assembly; runtime prefab transforms are not evaluated"],
        "reproduce":"python tools/game-research/skins/build_preview.py",
        "outputs":{"html_sha256":sha256(OUT/"index.html"),"png_sha256":sha256(OUT/"bingjian-main-preview.png")}}
    (OUT/"preview-audit.json").write_text(json.dumps(audit,ensure_ascii=False,indent=2),"utf-8")
    print(json.dumps({"html":str(OUT/"index.html"),"interactive_meshes":len(meshes),"textures":len(textures)},ensure_ascii=False),flush=True)


def build_portable(page):
    """Keep the validated viewer while removing all filesystem-dependent links."""
    prefix=page.split('<div class="links">',1)[0]
    prefix=prefix.replace('<a id="objLink" href="#">', '<a id="objLink" hidden href="#">')
    script=page[page.index('<script>'):]
    # Exact generated JSON boundaries; preserve geometry and inlined texture bytes.
    script=re.sub(r', records=\[.*?\], textureURI=', ', records=[], textureURI=', script, count=1, flags=re.S)
    script=re.sub(r'"obj":"[^"]*"', '"obj":"#"', script)
    script=script.replace("a.href='../export/'+path", "a.href='#'")
    hidden='<div hidden><input id="search"><select id="kind"><option value=""></option></select><select id="branch"><option value=""></option></select><div id="count"></div><table><tbody id="rows"></tbody></table><button id="more"></button></div>'
    portable=prefix+'<p class="footer">独立离线预览，模型与所用贴图已内嵌。原始 OBJ、MTL 和纹理文件见下载包。仅保留简化材质与参数解释。</p>'+hidden+'</main>'+script
    destination=OUT/'portable.html'
    destination.write_text(portable,'utf-8')
    refs=re.findall(r'\b(?:src|href)=["\']([^"\']*)["\']',portable)
    external=[x for x in refs if x and x!='#' and not x.startswith('data:')]
    if external: raise ValueError(f'Portable page still has external dependencies: {external}')
    if 'records=[]' not in portable: raise ValueError('Portable inventory stripping failed')
    audit={"file":str(destination.relative_to(BASE)),"sha256":sha256(destination),"external_markup_references":external,"export_inventory_removed":True,"models_and_rendering_textures_embedded":True,"verification":"static dependency check; same viewer code as browser-verified index.html"}
    (OUT/'portable-audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),'utf-8')
    print(json.dumps(audit,ensure_ascii=False))


def build_fx_materials(records, meshes):
    local = [r for r in records if r.get("bundle")=="d/7/d76238beb9fde3c5"]
    materials = {str(r["path_id"]):r for r in local if r["type"]=="Material"}
    textures = {str(r["path_id"]):EXPORT/r["exports"]["png"] for r in records if "png" in r.get("exports",{})}
    source=ROOT/"shared-textures/texture-audit.json"
    if source.exists():
        textures.update({str(r["path_id"]):Path(r["png_export"]) for r in json.loads(source.read_text("utf-8"))["textures"]})
    matcap=ROOT/"render-research/matcap/crystal_common_04_d.png"
    if matcap.exists(): textures["1045274947501177865"]=matcap
    source = ROOT/"preview-textures/textures.json"
    if source.exists():
        textures.update({str(r["path_id"]):ROOT/"preview-textures"/r["png"] for r in json.loads(source.read_text("utf-8"))})
    bindings,images = {},{}
    for r in local:
        if r["type"]!="SkinnedMeshRenderer" or "json" not in r.get("exports",{}): continue
        tree = json.loads((EXPORT/r["exports"]["json"]).read_text("utf-8"))["tree"]
        key = str(tree.get("m_Mesh",{}).get("m_PathID"))
        if key not in meshes: continue
        mats = tree.get("m_Materials",[])
        if len(mats)!=1 or str(mats[0]["m_PathID"]) not in materials: continue
        material = materials[str(mats[0]["m_PathID"])]
        m = json.loads((EXPORT/material["exports"]["json"]).read_text("utf-8"))["tree"]
        props=m["m_SavedProperties"]
        envs = dict(props.get("m_TexEnvs",[]))
        bound={}
        for role in envs:
            env=envs.get(role,{})
            target=str(env.get("m_Texture",{}).get("m_PathID",0))
            if target in textures:
                path=textures[target]
                if target not in images: images[target]="data:image/png;base64,"+base64.b64encode(path.read_bytes()).decode()
                bound[role]={"path_id":target,"file_id":env["m_Texture"].get("m_FileID"),"path":str(path.relative_to(ROOT)),"sha256":sha256(path),"scale":env.get("m_Scale"),"offset":env.get("m_Offset")}
        bindings[key]={"renderer_path_id":r["path_id"],"material_path_id":material["path_id"],"material_name":material["name"],"textures":bound,"floats":dict(props.get("m_Floats",[])),"colors":{k:[v.get(c,0) for c in "rgba"] for k,v in props.get("m_Colors",[])},"shader_path_id":str(m.get("m_Shader",{}).get("m_PathID")),"shader_keywords":m.get("m_ShaderKeywords","")}
    return bindings,images


HTML_TEMPLATE = r'''<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>链剑新神品候选 · 离线素材预览</title>
<style>
:root{color-scheme:light;font-family:"Segoe UI","Microsoft YaHei",sans-serif;color:#243a50;background:#e9eef2;font-size:15px}*{box-sizing:border-box}body{margin:0}main{max-width:1440px;margin:auto;padding:30px 32px 60px}h1{font-size:32px;font-weight:650;margin:0 0 8px}h2{font-size:23px;font-weight:600;margin:32px 0 14px}p{color:#53697d;margin:0;line-height:1.65}a{color:#235e8d}button,select,input{font:inherit;color:inherit;border:1px solid #acbbc8;background:#fff;border-radius:5px;padding:9px 12px}button{cursor:pointer}button:hover{background:#eaf2f8}button:focus-visible,select:focus-visible,input:focus-visible,a:focus-visible,canvas:focus-visible{outline:3px solid #427aa6;outline-offset:3px}.viewer{display:grid;grid-template-columns:minmax(0,1fr) 310px;margin-top:22px;background:#f8fafb;border:1px solid #cbd6df;border-radius:12px;overflow:hidden}.stage{min-width:0;position:relative}canvas{display:block;width:100%;height:690px;touch-action:none;cursor:grab;background:#f5f8fa}canvas:active{cursor:grabbing}.hint{position:absolute;bottom:18px;left:20px;color:#60778a;font-size:13px;pointer-events:none}.side{padding:24px;border-left:1px solid #dce4eb;display:flex;flex-direction:column;gap:16px}.side label{font-weight:600;display:block;margin-bottom:7px}.side select{width:100%;max-width:100%;font-size:13px}#modelName{font-weight:600;overflow-wrap:anywhere;line-height:1.6}#modelInfo{font-size:13px;overflow-wrap:anywhere;white-space:pre-line;line-height:1.8;color:#53697d}.controls{display:flex;gap:8px;flex-wrap:wrap}.small{font-size:13px}.side .note{margin-top:auto;border-top:1px solid #dce4eb;padding-top:16px}.badge{display:inline-block;color:#6d5425;background:#f1e9d8;padding:4px 9px;border-radius:4px;font-size:13px;margin-right:10px}.gallery{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:20px}.texture{display:block;min-width:0;text-decoration:none}.texture img{width:100%;height:220px;object-fit:contain;background:#485665;border-radius:7px}.texture strong{display:block;font-size:13px;overflow-wrap:anywhere;font-weight:500;margin-top:8px}.texture span{display:block;font-size:12px;color:#60778a;margin-top:5px}.filters{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:14px}.filters input{flex:1;min-width:200px}.tablewrap{overflow:auto;background:#f8fafb;border-radius:8px}table{border-collapse:collapse;width:100%;font-size:13px}th{text-align:left;white-space:nowrap;background:#dfe7ee}th,td{padding:11px 14px;border-bottom:1px solid #dce4eb;vertical-align:top}td:nth-child(2){max-width:430px;overflow-wrap:anywhere}td:last-child{white-space:nowrap}td a{margin-right:10px}.links{display:flex;gap:18px;flex-wrap:wrap;margin:14px 0}.counts{font-size:13px;color:#60778a;margin:10px 0}.error{color:#912b37;padding:20px;display:none}.footer{margin-top:25px;font-size:12px;color:#60778a} @media(max-width:850px){main{padding:22px 16px}h1{font-size:26px}.viewer{grid-template-columns:1fr}canvas{height:540px}.side{border-left:0;border-top:1px solid #dce4eb;gap:13px}.side .note{margin-top:0}.gallery{grid-template-columns:repeat(2,minmax(0,1fr))}.texture img{height:180px}}@media(max-width:420px){.gallery{gap:12px}.texture img{height:145px}canvas{height:490px}}
</style>
<main><h1>链剑新神品候选</h1><p><span class="badge">身份待确认</span>bingjian 优先查看；zhulong 为对照素材。</p>
<section class="viewer" aria-label="离线模型预览"><div class="stage"><canvas id="canvas" tabindex="0" aria-label="可旋转模型；方向键旋转，加减键缩放"></canvas><div class="hint">拖动旋转 · 滚轮缩放 · 方向键旋转</div><div id="error" class="error"></div></div><aside class="side"><div><label for="model">模型</label><select id="model"></select></div><div id="modelName"></div><div id="modelInfo"></div><div><label for="displayMode">显示</label><select id="displayMode"><option value="texture">主色贴图（已确认绑定的网格）</option><option value="clay">纯色网格</option></select></div><div class="controls"><button id="reset">重置视角</button><button id="save">保存当前视图</button></div><a id="objLink" href="#">下载当前 OBJ</a><p id="bindingNote" class="small"></p><p class="small note">原始 UV 与简化光照。未还原游戏材质、骨骼动画或粒子特效；网格按导出坐标单独显示。</p></aside></section>
<div class="links"><a href="bingjian-main-preview.png">主网格三视角图片</a><a href="textures-contact-sheet.jpg">贴图联系表</a><a href="preview-audit.json">预览来源与校验值</a></div>
<h2>贴图</h2><p class="small">主色、参数图和法线高光图在前。其余贴图保持导出名称，包含两个分支及关联特效。</p><div class="gallery" style="margin-top:16px">__GALLERY__</div>
<h2>完整导出清单</h2><div class="filters"><input id="search" placeholder="搜索名称、pathID 或资源路径" aria-label="搜索素材"><select id="kind" aria-label="素材类型"><option value="">全部类型</option></select><select id="branch" aria-label="候选分支"><option value="">全部分支</option><option value="bingjian">bingjian</option><option value="zhulong">zhulong</option></select></div><div id="count" class="counts"></div><div class="tablewrap"><table><thead><tr><th>类型</th><th>名称 / 来源</th><th>pathID</th><th>导出文件</th></tr></thead><tbody id="rows"></tbody></table></div><button id="more" style="margin-top:12px">显示更多</button><p class="footer">此页面的模型与主色贴图已内嵌，可离线旋转；完整文件链接需保留相邻的 export 和 shared-textures 目录。文件内容仅作数据展示，不加载游戏 DLL。</p></main>
<script>
const meshes=__MESHES__, records=__RECORDS__, textureURI=__TEXTURE__;
const $=id=>document.getElementById(id), canvas=$('canvas');
let yaw=.70,pitch=.03,zoom=.88,active=Object.keys(meshes)[0],gl,program,count=0,ready=false,uniforms={},buffer;
const options=Object.entries(meshes).map(([id,m])=>{let o=document.createElement('option');o.value=id;o.textContent=m.name.replace('m_-1361945933@','');return o});$('model').append(...options);
const vs=`attribute vec3 position;attribute vec3 normal;attribute vec2 uv;uniform vec3 center;uniform float radius,yaw,pitch,zoom,aspect;varying vec3 vNormal;varying vec2 vUV;vec3 rot(vec3 p){float cy=cos(yaw),sy=sin(yaw),cx=cos(pitch),sx=sin(pitch);vec3 q=vec3(p.x*cy+p.z*sy,p.y,-p.x*sy+p.z*cy);return vec3(q.x,q.y*cx-q.z*sx,q.y*sx+q.z*cx);}void main(){vec3 p=rot((position-center)/radius);gl_Position=vec4(p.x*zoom/aspect,p.y*zoom,-p.z*.2,1.);vNormal=rot(normal);vUV=uv;}`;
const fs=`precision mediump float;varying vec3 vNormal;varying vec2 vUV;uniform sampler2D diffuse;uniform bool textured;void main(){vec3 n=normalize(vNormal);float l=.48+.52*abs(dot(n,normalize(vec3(.24,.42,.875))));vec3 base=textured?texture2D(diffuse,vUV).rgb:vec3(.48,.62,.73);gl_FragColor=vec4(base*l+vec3(.045),1.);}`;
function shader(type,source){let s=gl.createShader(type);gl.shaderSource(s,source);gl.compileShader(s);if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));return s;}
function resize(){const r=canvas.getBoundingClientRect(),ratio=Math.min(window.devicePixelRatio||1,2);canvas.width=Math.max(1,Math.round(r.width*ratio));canvas.height=Math.max(1,Math.round(r.height*ratio));render();}
function render(){if(!ready)return;gl.viewport(0,0,canvas.width,canvas.height);gl.clearColor(.961,.973,.980,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.uniform1f(uniforms.yaw,yaw);gl.uniform1f(uniforms.pitch,pitch);gl.uniform1f(uniforms.zoom,zoom);gl.uniform1f(uniforms.aspect,canvas.width/canvas.height);gl.uniform1i(uniforms.textured,meshes[active].texture&&$('displayMode').value==='texture'&&!!textureURI);gl.drawArrays(gl.TRIANGLES,0,count);}
function selectMesh(id){active=id;const m=meshes[id],data=[];let low=[Infinity,Infinity,Infinity],high=[-Infinity,-Infinity,-Infinity];for(const v of m.vertices){v.forEach((x,i)=>{low[i]=Math.min(low[i],x);high[i]=Math.max(high[i],x)})}for(const f of m.faces){const p=f.map(c=>m.vertices[c[0]]),a=p[1].map((x,i)=>x-p[0][i]),b=p[2].map((x,i)=>x-p[0][i]),n=[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];for(const c of f){data.push(...m.vertices[c[0]],...(m.normals[c[2]]||n),...(m.uvs[c[1]]||[0,0]));}}count=data.length/8;gl.bindBuffer(gl.ARRAY_BUFFER,buffer);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(data),gl.STATIC_DRAW);gl.uniform3fv(uniforms.center,new Float32Array(low.map((v,i)=>(v+high[i])/2)));gl.uniform1f(uniforms.radius,Math.max(...low.map((v,i)=>high[i]-v))/2||1);$('modelName').textContent=m.name;$('modelInfo').textContent=`${m.vertices.length.toLocaleString()} 顶点\n${m.faces.length.toLocaleString()} 三角面\npathID ${id}`;$('objLink').href=m.obj;$('bindingNote').textContent=m.texture?'主色已绑定：wp_chainsword_bingjian_d。参数图与法线高光图未用于此简化着色器。':'此网格展示纯色几何，未推定纹理绑定。';yaw=.70;pitch=.03;zoom=.88;render();window.previewState={pathID:id,vertices:m.vertices.length,triangles:m.faces.length,textured:!!m.texture};}
try{gl=canvas.getContext('webgl',{antialias:true,preserveDrawingBuffer:true});if(!gl)throw Error('此浏览器未提供 WebGL；可查看下方三视角图片。');program=gl.createProgram();gl.attachShader(program,shader(gl.VERTEX_SHADER,vs));gl.attachShader(program,shader(gl.FRAGMENT_SHADER,fs));gl.linkProgram(program);if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));gl.useProgram(program);for(const n of ['center','radius','yaw','pitch','zoom','aspect','textured','diffuse'])uniforms[n]=gl.getUniformLocation(program,n);buffer=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,buffer);for(const [n,size,offset] of [['position',3,0],['normal',3,12],['uv',2,24]]){let loc=gl.getAttribLocation(program,n);gl.enableVertexAttribArray(loc);gl.vertexAttribPointer(loc,size,gl.FLOAT,false,32,offset)}gl.enable(gl.DEPTH_TEST);gl.disable(gl.CULL_FACE);let tx=gl.createTexture();gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,tx);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,1,1,0,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array([130,160,190,255]));gl.uniform1i(uniforms.diffuse,0);ready=true;selectMesh(active);resize();if(textureURI){let image=new Image();image.onload=()=>{gl.bindTexture(gl.TEXTURE_2D,tx);gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL,true);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,image);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);gl.generateMipmap(gl.TEXTURE_2D);window.previewTextureLoaded=true;render()};image.src=textureURI;}}catch(e){$('error').textContent=e.message;$('error').style.display='block';}
$('model').addEventListener('change',e=>{if(ready)selectMesh(e.target.value)});$('displayMode').addEventListener('change',render);$('reset').onclick=()=>{yaw=.70;pitch=.03;zoom=.88;render()};$('save').onclick=()=>{render();let a=document.createElement('a');a.download='chain-sword-candidate-'+active+'.png';a.href=canvas.toDataURL('image/png');a.click()};window.addEventListener('resize',resize);let drag=null;canvas.addEventListener('pointerdown',e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId);canvas.focus()});canvas.addEventListener('pointermove',e=>{if(!drag)return;yaw+=(e.clientX-drag[0])*.009;pitch+=(e.clientY-drag[1])*.009;drag=[e.clientX,e.clientY];render()});canvas.addEventListener('pointerup',()=>drag=null);canvas.addEventListener('pointercancel',()=>drag=null);canvas.addEventListener('wheel',e=>{e.preventDefault();zoom=Math.max(.2,Math.min(5,zoom*Math.exp(-e.deltaY*.001)));render()},{passive:false});canvas.addEventListener('keydown',e=>{if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','+','-','=','Home'].includes(e.key)){e.preventDefault();if(e.key==='ArrowLeft')yaw-=.12;if(e.key==='ArrowRight')yaw+=.12;if(e.key==='ArrowUp')pitch-=.12;if(e.key==='ArrowDown')pitch+=.12;if(e.key==='+'||e.key==='=')zoom=Math.min(5,zoom*1.12);if(e.key==='-')zoom=Math.max(.2,zoom/1.12);if(e.key==='Home'){yaw=.7;pitch=.03;zoom=.88}render()}});
const types=[...new Set(records.map(r=>r.type))].sort();for(const kind of types){const o=document.createElement('option');o.value=kind;o.textContent=kind;$('kind').append(o)}let limit=60;function inventory(){const query=$('search').value.toLowerCase(),kind=$('kind').value,branch=$('branch').value;const selected=records.filter(r=>(!kind||r.type===kind)&&(!query||[r.name,r.path_id,...(r.source_paths||[])].join(' ').toLowerCase().includes(query))&&(!branch||[r.name,...(r.source_paths||[])].join(' ').includes(branch)));$('rows').replaceChildren();for(const r of selected.slice(0,limit)){let row=document.createElement('tr');for(const text of [r.type,r.name||'(未命名)',r.path_id]){let cell=document.createElement('td');cell.textContent=text;row.append(cell)}let source=document.createElement('div');source.className='small';source.style.color='#60778a';source.textContent=(r.source_paths||[])[0]||r.bundle;row.children[1].append(source);let links=document.createElement('td');for(const [label,path] of Object.entries(r.exports||{})){let a=document.createElement('a');a.textContent=label.toUpperCase();a.href='../export/'+path;links.append(a)}row.append(links);$('rows').append(row)}$('count').textContent=`${selected.length.toLocaleString()} 条匹配，当前显示 ${Math.min(limit,selected.length).toLocaleString()} 条；完整导出 ${records.length.toLocaleString()} 条。`;$('more').hidden=selected.length<=limit;}
for(const id of ['search','kind','branch'])$(id).addEventListener(id==='search'?'input':'change',()=>{limit=60;inventory()});$('more').onclick=()=>{limit+=100;inventory()};inventory();
</script></html>'''


if __name__ == "__main__": main()
