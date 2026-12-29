"""Consolidated integer/row provenance, comment-role, and CLI acceptance."""
from pathlib import Path
import hashlib
import json
import struct
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/"artifacts/game-research"
OUT=ART/"global-events"
sys.path.insert(0,str(Path(__file__).parent))
from network_probe import wire_fields,varint
from global_event_probe import comment_relation,locate


def read(path):return json.loads(path.read_text(encoding="utf-8"))
def sha(data):return hashlib.sha256(data).hexdigest()
def enc(n):
    out=bytearray()
    while n>=128:out.append((n&127)|128);n>>=7
    out.append(n);return bytes(out)


def main():
    s=read(OUT/"summary.json");events=read(OUT/"events.json");edges=read(OUT/"edges.json");actions=read(OUT/"referenced-actions.json")
    assert s["probe_sha256"]==sha(Path(__file__).with_name("global_event_probe.py").read_bytes())
    data=(ROOT/s["source"]).read_bytes();ddbl=(ROOT/s["action_source"]).read_bytes()
    assert sha(data)==s["payload_sha256"] and sha(ddbl)==s["action_source_sha256"]
    cab_manifest=read(ART/"network/summary.json");cab=Path(cab_manifest["cab"])
    assert sha(cab.read_bytes())==cab_manifest["cab_sha256"]
    with cab.open("rb") as stream:
        stream.seek(int(s["source_manifest"]["payload_cab_offset"],16))
        assert stream.read(s["source_manifest"]["bytes"])==data
    roots=wire_fields(data);assert len(events)==len(roots)==2041
    by_id={a["id"]:a for a in actions}
    for event,root in zip(events,roots):
        assert event["tag_offset"]==root["offset"] and event["value_offset"]==root["value_offset"]
        assert event["record_sha256"]==sha(root["data"]) and event["bytes"]==len(root["data"])
        fs=wire_fields(root["data"],root["value_offset"])
        f2=next((f for f in fs if f["field"]==2 and f["wire"]==2),None)
        assert event["comment"]==(f2["data"].decode("utf-8") if f2 else "")
        assert all(edges[i]["event_ordinal"]==event["ordinal"] for i in event["edge_indices"])
    for edge in edges:
        tag,pos=varint(data,edge["tag_offset"]);value,end=varint(data,pos)
        assert tag&7==0 and value==edge["unsigned_value"] and pos==edge["value_offset"] and end==edge["value_end"]
        assert data[pos:end].hex()==edge["raw_varint_hex"]
        assert edge["row_kind"]=="BattleAction_Action" and value in by_id
        assert edge["comment_relation"]==comment_relation(by_id[value]["label"],events[edge["event_ordinal"]]["comment"])
    # Independent row header/name reads do not call the row grammar parser.
    for action in actions:
        at=action["decoded_offset"];raw=ddbl[at:at+action["bytes"]]
        rid,units=struct.unpack_from("<II",raw)
        assert rid==action["id"] and raw[8:8+units*2].decode("utf-16-le")==action["label"]
        assert struct.unpack_from("<I",raw,8+units*2)[0]==action["logic_id_candidate"]
        assert sha(raw)==action["row_sha256"] and raw.hex()==action["raw_hex"]
    assert len(edges)==s["matched_integer_occurrences"]==6120 and len(by_id)==s["unique_action_ids"]==3474
    assert s["records_with_edges"]==2028 and s["combat_comment_records"]==154
    assert s["category_wire_fields"]==74 and s["extension_wire_fields"]==54
    assert s["comment_relation_counts"]=={"before_only":3050,"after_only":2519,"label_not_present":167,"both_sides":20,"no_do_separator":364}
    assert s["native_type_crc_hits"]==[] and s["distinct_field3_low32_values"]==73
    bare=s["records_without_extensions"]
    assert len(bare)==1 and bare[0]["ordinal"]==47 and bare[0]["record_field1_value"]==3601703
    assert bare[0]["raw_record_hex"]=="08a7eadb01" and not bare[0]["edge_indices"]
    old=read(ART/"action-links/summary.json")
    old_ids={r["row_id"] for r in old["source_rows"]}|{r["post_text_u32"] for r in old["source_rows"]}
    assert not any(e["unsigned_value"] in old_ids for e in edges)
    cases=[]
    def case(name,run):run();cases.append(name)
    def equal(actual,expected):assert actual==expected
    case("before do",lambda:equal(comment_relation("a","a do: b"),"before_only"))
    case("after do",lambda:equal(comment_relation("b","a do: b"),"after_only"))
    case("ambiguous both sides",lambda:equal(comment_relation("a","a do: a"),"both_sides"))
    case("empty label is not evidence",lambda:equal(comment_relation("","do: x"),"empty_action_label"))
    value=3605940;inner=enc(8)+enc(value);payload=b"\0"*9+inner
    found,_,_=locate({"field":100,"data":inner,"value_offset":9},payload,{value},set())
    assert len(found)==1 and found[0]["value_offset"]==10 and found[0]["wire_path"]=="f100[0].f1[0]";cases.append("nested nonzero source offset")
    try:wire_fields(b"\x0a\x05a")
    except ValueError:cases.append("truncated record rejected")
    else:raise AssertionError("Expected truncation rejection")
    cli=[]
    for args,minimum,exact in [(["--action-id","3605940"],3,3),(["--action-id","3601464"],0,0),(["--text","闪避","--limit","3"],67,67)]:
        run=subprocess.run([sys.executable,"-X","utf8",str(Path(__file__).with_name("global_event_probe.py")),*args],cwd=ROOT,capture_output=True,text=True,encoding="utf-8",check=True)
        result=json.loads(run.stdout)
        assert result["matches"]>=minimum and (exact is None or result["matches"]==exact)
        limit=int(args[args.index("--limit")+1]) if "--limit" in args else 10
        assert len(result["shown"])<=limit
        cli.append({"args":args,"matches":result["matches"],"shown":len(result["shown"]),"passed":True})
    report={"passed":True,"validator_sha256":sha(Path(__file__).read_bytes()),"event_record_hashes":len(events),"direct_integer_byte_checks":len(edges),
            "original_payload_slice_verified":{"cab":str(cab.relative_to(ROOT)),"cab_sha256":cab_manifest["cab_sha256"],"payload_cab_offset":s["source_manifest"]["payload_cab_offset"]},
            "independent_action_row_header_checks":len(actions),"bare_record_kept_separate":True,"previous_12_target_negative_preserved":True,
            "synthetic_cases":cases,"cli_cases":cli,"limits":"Static data provenance/candidate roles; no runtime invocation, condition semantics or timing acceptance."}
    (OUT/"validation.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"passed":True,"records":len(events),"integer_checks":len(edges),"action_headers":len(actions),"synthetic_cases":len(cases),"cli_cases":len(cli)}))


if __name__=="__main__":main()
