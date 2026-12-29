"""Consolidated real-data, independent-prefix and malformed-registry checks."""
from pathlib import Path
import hashlib
import json
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/"artifacts/game-research"
OUT=ART/"managed-references"
sys.path.insert(0,str(Path(__file__).parent))
from managed_reference_probe import parse_registry, reference_links, read_string, TERMINUS, SUPPORTED
from network_probe import wire_fields


def read(path):return json.loads(path.read_text(encoding="utf-8"))
def sha(data):return hashlib.sha256(data).hexdigest()
def text(value):
    raw=value.encode("utf-8");raw=struct.pack("<i",len(raw))+raw
    return raw+b"\0"*((-len(raw))%4)
def entry(value):return b"".join(text(v) for v in SUPPORTED)+text(value)
def sentinel():return b"".join(text(v) for v in TERMINUS)


def main():
    s=read(OUT/"summary.json");effect=read(OUT/"effect-archive.json");tables=read(OUT/"effect-keys/summary.json")
    assert s["probe_sha256"]==sha(Path(__file__).with_name("managed_reference_probe.py").read_bytes())
    assert effect["probe_sha256"]==sha(Path(__file__).with_name("effect_archive_probe.py").read_bytes())
    assert tables["probe_sha256"]==sha(Path(__file__).with_name("effect_key_probe.py").read_bytes())
    assert tables["registry_summary_sha256"]==sha((OUT/"summary.json").read_bytes())
    assert sha((ROOT/s["cab"]).read_bytes())==s["cab_sha256"]
    assert sha((ROOT/effect["source_cab"]).read_bytes())==effect["source_cab_sha256"]
    real=[]
    for r in s["records"]:
        raw=(OUT/(r["class"]+".raw.bin")).read_bytes();tree=read(ROOT/r["json_path"])
        assert len(raw)==r["bytes"] and sha(raw)==r["object_sha256"]
        registry=parse_registry(raw,r["prefix_bytes"])
        assert registry==tree["references"] and registry["exact_object_end"]
        encoded=struct.pack("<i",1)
        for ref in registry["entries"]:
            encoded+=b"\0"*12 if ref["empty_type"] else entry(ref["data"]["value"])
            assert sha(raw[ref["object_relative_offset"]:ref["end"]])==ref["bytes_sha256"]
        encoded+=sentinel()
        assert encoded==raw[r["prefix_bytes"]:]
        assert reference_links({k:v for k,v in tree.items() if k!="references"},registry)==r["links"]
        real.append({"class":r["class"],"entries":len(registry["entries"]),"bytes":len(raw),"full_roundtrip":True})
    # Independently decode the small ShockEffectConfig prefix without UnityPy.
    shock=(OUT/"ShockEffectConfig.raw.bin").read_bytes();name,pos,_=read_string(shock,28)
    assert name=="ShockEffectConfig"
    count=struct.unpack_from("<i",shock,pos)[0];pos+=4;spots=[]
    for i in range(count):
        id_at=pos;rid=struct.unpack_from("<i",shock,pos)[0];pos+=4
        comment,pos,_=read_string(shock,pos);refid=struct.unpack_from("<i",shock,pos)[0];pos+=4
        assert comment=="" and rid==1000+i and refid==i
        spots.append({"config_id":rid,"id_object_offset":id_at,"ref_index":refid,"ref_object_offset":pos-4})
    assert struct.unpack_from("<i",shock,pos)[0]==0 and pos+4==120
    # Discriminating failures: no silent sentinel truncation or empty-type shift.
    base=struct.pack("<i",1)+entry("甲")+sentinel()
    checks=[]
    def case(name,run,should_fail=False):
        try:run()
        except (ValueError,UnicodeDecodeError):
            assert should_fail,name
        else:assert not should_fail,name
        checks.append(name)
    case("positive one reference",lambda:parse_registry(base,0))
    case("empty registry",lambda:parse_registry(struct.pack("<i",1)+sentinel(),0))
    case("empty type preserves index",lambda:parse_registry(struct.pack("<i",1)+b"\0"*12+entry("x")+sentinel(),0))
    case("missing version",lambda:parse_registry(b"",0),True)
    case("version 2 is unsupported",lambda:parse_registry(struct.pack("<i",2)+base[4:],0),True)
    case("negative string count",lambda:parse_registry(struct.pack("<ii",1,-1),0),True)
    case("oversized string",lambda:parse_registry(struct.pack("<ii",1,65537),0),True)
    case("missing terminus",lambda:parse_registry(base[:-len(sentinel())],0),True)
    case("truncated terminus",lambda:parse_registry(base[:-1],0),True)
    case("trailing data",lambda:parse_registry(base+b"\0",0),True)
    case("record bound",lambda:parse_registry(base,0,max_records=0),True)
    case("unknown reference type",lambda:parse_registry(struct.pack("<i",1)+text("Other")+text("")+text("Assembly-CSharp")+text("x")+sentinel(),0),True)
    malformed=bytearray(base);value=4+sum(len(text(v)) for v in SUPPORTED);malformed[value+4+3]=1
    case("nonzero padding",lambda:parse_registry(bytes(malformed),0),True)
    invalid=bytearray(base);invalid[value+4]=255
    case("invalid utf8",lambda:parse_registry(bytes(invalid),0),True)
    case("misaligned registry",lambda:parse_registry(base,1),True)
    case("out of range reference",lambda:reference_links({"id":1},parse_registry(base,0)),True)
    data=(OUT/"game_effect_table_set_archive.bytes").read_bytes();assert sha(data)==effect["payload_sha256"]
    assert effect["record_count"]==len(wire_fields(data))==2378 and effect["matched_restored_keys"]==20
    assert effect["unmatched_restored_keys"]==["","0"]
    expected={"通用振刀红光3":"battle/_common/fx_battle_male_blade_emptystep_back_03",
              "通用振刀红光3跳跃":"battle/_common/fx_battle_male_blade_emptystep_back_03",
              "双节棍振刀红光3":"battle/_common/fx_battle_male_nunchucks_emptystep_back_03",
              "双节棍振刀红光3跳跃":"battle/_common/fx_battle_male_nunchucks_emptystep_back_03",
              "大佛振刀红光":"battle/_common/fx_male_hero_monk_foxiang_emptystep_back_01"}
    for key,literal in expected.items():
        row=next(r for r in effect["restored_key_matches"] if r["key"]==key)
        begin=row["record_value_offset"];raw=data[begin:begin+row["record_bytes"]]
        assert sha(raw)==row["record_sha256"]
        fs=wire_fields(raw,begin);assert next(f["data"].decode() for f in fs if f["field"]==2)==literal
        assert row["index_path_match"]["path"]=="assets/res/effect/"+literal+".prefab"
    actions=effect["action_logic_3631144_candidates"]
    assert len(actions)==5 and all(c["single_vector0_value_matches_shock_config_id"] for c in actions)
    assert {next(f["value"][0] for f in c["fields"] if f["name"]=="word_vector0") for c in actions}==set(range(1000,1005))
    assert sum(t["total_rows"] for t in tables["targets"])==28705
    assert all(t["exact_file_consumption"] for t in tables["targets"])
    report={"passed":True,"validator_sha256":sha(Path(__file__).read_bytes()),"real_registry_roundtrips":real,
            "independent_shock_id_spots":spots,"synthetic_cases":checks,"effect_key_links_checked":len(expected),
            "limits":"Format/data evidence only; synthetic cases are not game behavior, no runtime parry timing verified."}
    (OUT/"validation.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"passed":True,"real_registries":len(real),"synthetic_cases":len(checks),"shock_spots":len(spots),"effect_links":len(expected)}))


if __name__=="__main__":main()
