"""Recover three prior underreads using a bounded, explicit v1 registry parser.

Only the actual StringPrimaryKey reference schema is supported. No generic
schema guessing, mutation of UnityPy, executable loading, or game execution.
"""
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/game-research"
OUT = ART / "managed-references"
CAB = ART / "combat/a89c86ec6df2a5d1/CAB-51bb9f485c2ef7121c1548b6fc4e670b"
CAB_SHA = "f6e06ef65ff07cf78b1e87c14a6661edfa18227047bb4a6f12fdfbcc66c0a17d"
TARGETS = [-8293824839055171313, -8175068356255194242, 6017831186914895226]
TERMINUS = ("Terminus", "UnityEngine.DMAT", "FAKE_ASM")
SUPPORTED = ("StringPrimaryKey", "", "Assembly-CSharp")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_string(raw, pos, max_string_bytes=65536):
    if pos < 0 or pos + 4 > len(raw):
        raise ValueError("Truncated string length")
    count = struct.unpack_from("<i", raw, pos)[0]
    if count < 0 or count > max_string_bytes or pos + 4 + count > len(raw):
        raise ValueError("String length outside bounds")
    start, end = pos + 4, pos + 4 + count
    aligned = (end + 3) & ~3
    if aligned > len(raw) or any(raw[end:aligned]):
        raise ValueError("Truncated/nonzero string padding")
    return raw[start:end].decode("utf-8", "strict"), aligned, start


def parse_registry(raw, offset, allowed_type=SUPPORTED, max_records=10000):
    if max_records < 0 or offset < 0 or offset % 4 or offset + 4 > len(raw):
        raise ValueError("Invalid registry start")
    version = struct.unpack_from("<i", raw, offset)[0]
    if version != 1:
        raise ValueError("Only v1 supported")
    pos, rows = offset + 4, []
    for _ in range(max_records + 1):
        begin = pos
        cls, pos, _ = read_string(raw, pos)
        ns, pos, _ = read_string(raw, pos)
        asm, pos, _ = read_string(raw, pos)
        identity = (cls, ns, asm)
        if identity == TERMINUS:
            if pos != len(raw):
                raise ValueError("Trailing bytes after terminus")
            return {"version": version, "object_relative_offset": offset, "end": pos,
                    "entries": rows, "terminus_offset": begin, "exact_object_end": True}
        if identity not in (allowed_type, ("", "", "")):
            raise ValueError(f"Reference type missing or unsupported at {begin}: {identity!r}")
        if len(rows) >= max_records:
            raise ValueError("Registry record bound reached")
        empty_type = identity == ("", "", "")
        value, value_offset = None, None
        if not empty_type:
            value, pos, value_offset = read_string(raw, pos)
        rows.append({"index": len(rows), "object_relative_offset": begin, "end": pos,
                     "type": {"class": cls, "ns": ns, "asm": asm},
                     "data": None if empty_type else {"value": value}, "empty_type": empty_type, "value_offset": value_offset,
                     "bytes_sha256": sha(raw[begin:pos])})
    raise ValueError("Terminus missing")


def reference_links(value, registry, path=""):
    result = []
    if isinstance(value, dict):
        if set(value) == {"id"}:
            index = value["id"]
            if not isinstance(index, int) or not 0 <= index < len(registry["entries"]):
                raise ValueError("Reference ID outside registry")
            ref = registry["entries"][index]
            return [{"field_path": path, "index": index, "value": ref["data"]["value"] if ref["data"] else None,
                     "empty_type": ref["empty_type"], "registry_value_offset": ref["value_offset"]}]
        for key, child in value.items():
            result += reference_links(child, registry, path + "." + key if path else key)
    elif isinstance(value, list):
        for i, child in enumerate(value):
            result += reference_links(child, registry, f"{path}[{i}]")
    return result


def main():
    sys.path.insert(0, str(Path(__file__).parent / "python"))
    import UnityPy
    from UnityPy.helpers import TypeTreeHelper as tt
    from UnityPy.streams import EndianBinaryReader
    if sha(CAB.read_bytes()) != CAB_SHA:
        raise ValueError("Fixed source changed")
    OUT.mkdir(parents=True, exist_ok=True)
    env = UnityPy.load(str(CAB))
    objects = {o.path_id: o for o in env.objects}
    scripts = {i:o.read_typetree(check_read=True) for i,o in objects.items() if o.type.name == "MonoScript"}
    records = []
    for path_id in TARGETS:
        obj = objects[path_id]
        raw = obj.get_raw_data()
        node = obj.serialized_type.node
        if node.m_Children[-1].m_Type != "ManagedReferencesRegistry":
            raise ValueError("Registry is not the final root field")
        rtypes = obj.assets_file.ref_types
        if len(rtypes) != 1 or (rtypes[0].m_ClassName, rtypes[0].m_NameSpace, rtypes[0].m_AssemblyName) != SUPPORTED:
            raise ValueError("Explicit referenced type changed")
        fields = rtypes[0].node.m_Children
        if len(fields) != 1 or fields[0].m_Type != "string" or fields[0].m_Name != "value":
            raise ValueError("StringPrimaryKey schema changed")
        reader = EndianBinaryReader(raw, endian="<")
        config = tt.TypeTreeConfig(True, obj.assets_file, False)
        prefix, spans = {}, []
        for child in node.m_Children[:-1]:
            start = reader.Position
            prefix[child.m_Name] = tt.read_value(child, reader, config)
            spans.append({"name": child.m_Name, "type": child.m_Type, "object_relative_start": start, "end": reader.Position})
        registry = parse_registry(raw, reader.Position)
        links = reference_links(prefix, registry)
        prefix["references"] = registry
        label = scripts[prefix["m_Script"]["m_PathID"]]["m_ClassName"]
        (OUT / (label + ".raw.bin")).write_bytes(raw)
        (OUT / (label + ".json")).write_text(json.dumps(prefix, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
        schema_path = OUT / (label + ".typetree.txt")
        schema_path.write_text(obj.dump_typetree_structure(), encoding="utf-8")
        records.append({"class": label, "name": prefix["m_Name"], "path_id": str(path_id), "cab": str(CAB.relative_to(ROOT)),
                        "cab_offset": obj.byte_start, "bytes": obj.byte_size, "object_sha256": sha(raw),
                        "prefix_bytes": reader.Position, "prefix_field_spans": spans, "reference_count": len(registry["entries"]),
                        "links": links, "json_path": str((OUT / (label + ".json")).relative_to(ROOT)),
                        "schema_path": str(schema_path.relative_to(ROOT)), "schema_sha256": sha(schema_path.read_bytes()),
                        "script": scripts[prefix["m_Script"]["m_PathID"]], "exact_object_end": registry["exact_object_end"]})
    (OUT / "StringPrimaryKey.typetree.txt").write_text(rtypes[0].node.dump_structure(), encoding="utf-8")
    # The in-bundle effect dictionary is a direct named target for restored keys.
    effects = []
    for obj in objects.values():
        if obj.type.name != "MonoBehaviour":continue
        raw = obj.get_raw_data()
        script_id = struct.unpack_from("<q", raw, 20)[0]
        if scripts.get(script_id, {}).get("m_ClassName") not in ("GameEffectConfig", "CharacterEffectConfigAsset"):
            continue
        t = obj.read_typetree(check_read=True)
        effects.append({"class": scripts[script_id]["m_ClassName"], "path_id": str(obj.path_id), "cab_offset": obj.byte_start,
                        "object_sha256": sha(raw), "tree": t})
    (OUT / "effect-catalog.json").write_text(json.dumps(effects, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    report = {"probe_sha256": sha(Path(__file__).read_bytes()), "cab": str(CAB.relative_to(ROOT)), "cab_sha256": CAB_SHA,
              "prefix_helper_sha256":sha(Path(tt.__file__).read_bytes()), "python":sys.version,
              "unitypy_version": UnityPy.__version__, "records": records, "restored_objects": len(records),
              "full_registry_entries": sum(r["reference_count"] for r in records), "reference_fields": sum(len(r["links"]) for r in records),
              "limits": ["Registry data and named fields, not compiled methods or activation windows.",
                         "Existing structured-probe failure snapshot is preserved; this is a separate explicit recovery.",
                         "Only the observed StringPrimaryKey v1 layout is supported, not arbitrary managed classes."]}
    (OUT / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({"restored_objects": len(records), "registries": [(r["class"], r["reference_count"], len(r["links"])) for r in records],
                      "effect_catalog_types": [(r["class"], list(r["tree"])) for r in effects]}, ensure_ascii=False))


if __name__ == "__main__":main()
