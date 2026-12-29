"""Link actual global-event wire integers to BattleAction rows.

Exports source coordinates and authoring-comment corroboration. These are
static data links, never recovered runtime calls or timing predicates.
"""
from pathlib import Path
from collections import Counter, defaultdict
import argparse
import hashlib
import json
import re
import sys

ROOT=Path(__file__).resolve().parents[2]
ART=ROOT/"artifacts/game-research"
OUT=ART/"global-events"
sys.path.insert(0,str(Path(__file__).parent))
from network_probe import wire_fields,varint
from xls_probe import parse_record
PARSER_SHA="4a280e27951d9a2894fbe227fccd34ab939c0a05ad18c910f5c094b0141add6d"
COMBAT=re.compile("振刀|闪避|无敌")


def sha(data):return hashlib.sha256(data).hexdigest()
def read(path):return json.loads(path.read_text(encoding="utf-8"))
def save(name,value):(OUT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


def comment_relation(label,comment):
    if not label:return "empty_action_label"
    divider=comment.find("do:")
    if divider<0:return "no_do_separator"
    before=label in comment[:divider];after=label in comment[divider+3:]
    return "both_sides" if before and after else "before_only" if before else "after_only" if after else "label_not_present"


def locate(extension,data,action_ids,logic_ids,max_depth=8,max_nodes=50000):
    """Strict wire candidates within the actual extension, with a bounded walk."""
    matches=[];counters=Counter();failures=Counter()
    def walk(raw,base,path,depth):
        if depth>max_depth:raise ValueError("Extension depth bound reached")
        try:fields=wire_fields(raw,base)
        except ValueError as error:
            failures[str(error)]+=1;return
        counters["fully_consumed_candidate_nodes"]+=1
        if counters["fully_consumed_candidate_nodes"]>max_nodes:raise ValueError("Extension node bound reached")
        occurrence=Counter()
        for f in fields:
            ordinal=occurrence[f["field"]];occurrence[f["field"]]+=1
            here=path+f".f{f['field']}[{ordinal}]"
            if f["wire"]==0:
                value=f["unsigned_varint"]
                if value in action_ids or value in logic_ids:
                    _,at=varint(data,f["offset"]);decoded,end=varint(data,at)
                    if decoded!=value:raise ValueError("Global/local integer coordinate mismatch")
                    matches.append({"wire_path":here,"normalized_wire_path":re.sub(r"\[\d+\]","",here),"tag_offset":f["offset"],
                                    "value_offset":at,"value_end":end,"raw_varint_hex":data[at:end].hex(),"unsigned_value":value,
                                    "row_kind":"BattleAction_Action" if value in action_ids else "BattleAction_ActionLogic"})
            elif f["wire"]==2 and f["data"]:
                # Text/packed ambiguity remains explicit: only structurally
                # complete nodes contribute candidates, not field semantics.
                walk(f["data"],f["value_offset"],here,depth+1)
    walk(extension["data"],extension["value_offset"],f"f{extension['field']}[0]",0)
    return matches,dict(counters),dict(failures)


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("--action-id",type=int);ap.add_argument("--text");ap.add_argument("--limit",type=int,default=10);args=ap.parse_args()
    if not 1<=args.limit<=100:raise ValueError("limit must be 1..100")
    if args.action_id is not None or args.text is not None:
        events=read(OUT/"events.json");edges=read(OUT/"edges.json")
        grouped_edges=defaultdict(list)
        for edge in edges:grouped_edges[edge["event_ordinal"]].append(edge)
        selected={e["event_ordinal"] for e in edges if args.action_id is not None and e["unsigned_value"]==args.action_id}
        if args.text is not None:selected.update(e["ordinal"] for e in events if args.text in e["comment"])
        found=[{"ordinal":e["ordinal"],"category_wire_field":e["category_wire_field"],"record_field1_value":e["record_field1_value"],
                "comment":e["comment"],"source_value_offset":e["value_offset"],"edges":grouped_edges[e["ordinal"]]} for e in events if e["ordinal"] in selected]
        print(json.dumps({"scope":"Saved static event/row data only","matches":len(found),"shown":found[:args.limit]},ensure_ascii=False,indent=2));return
    OUT.mkdir(parents=True,exist_ok=True)
    if sha(Path(__file__).with_name("xls_probe.py").read_bytes())!=PARSER_SHA:raise ValueError("Frozen row parser changed")
    source=ART/"combat/global_battle_action_event_archive.bytes";data=source.read_bytes()
    targets=read(ART/"combat/target-archives.json")
    if isinstance(targets,dict):
        targets=targets.get("records",targets.get("archives",targets))
    if not isinstance(targets,list):raise ValueError("Target manifest format changed")
    manifest=next(r for r in targets if r["name"]=="global_battle_action_event_archive")
    if sha(data)!=manifest["sha256"]:raise ValueError("Global event payload differs")
    action_path=ART/"xls-format/decoded/BattleAction.ddbl";action_data=action_path.read_bytes();index=read(ART/"xls-format/BattleAction-index.json")
    if sha(action_data)!=index["sha256"]:raise ValueError("Action source differs")
    action_table=next(t for t in index["tables"] if t["name"]=="BattleAction_Action")
    logic_table=next(t for t in index["tables"] if t["name"]=="BattleAction_ActionLogic")
    actions={};logic_ids={r["id"] for r in logic_table["rows"]}
    for row in action_table["rows"]:
        raw=action_data[row["offset"]:row["offset"]+row["bytes"]]
        if sha(raw)!=row["sha256"]:raise ValueError("Action row differs")
        parsed=parse_record(raw,action_table["name"]);values={f["name"]:f["value"] for f in parsed["fields"]}
        actions[row["id"]]={"id":row["id"],"decoded_offset":row["offset"],"bytes":row["bytes"],"row_sha256":row["sha256"],
                            "label":values["text0"],"logic_id_candidate":values["logic_id_candidate"],"fields":parsed["fields"],"raw_hex":raw.hex()}
    action_ids=set(actions);events=[];edges=[];stats=Counter();category_stats=defaultdict(Counter);role_stats=defaultdict(Counter)
    for ordinal,root in enumerate(wire_fields(data)):
        if root["wire"]!=2:raise ValueError("Event root is not a length-delimited record")
        fs=wire_fields(root["data"],root["value_offset"])
        def one(n,w):
            matches=[f for f in fs if f["field"]==n and f["wire"]==w]
            if len(matches)>1:raise ValueError("Duplicate selected record field")
            return matches[0] if matches else None
        comment_field=one(2,2);comment=comment_field["data"].decode("utf-8") if comment_field else ""
        f1,f3=one(1,0),one(3,0)
        extensions=[f for f in fs if f["field"]>=100 and f["wire"]==2]
        if len(extensions)>1:raise ValueError("More than one unreviewed extension")
        event={"ordinal":ordinal,"category_wire_field":root["field"],"tag_offset":root["offset"],"value_offset":root["value_offset"],
               "bytes":len(root["data"]),"record_sha256":sha(root["data"]),"record_field1_value":f1["unsigned_varint"] if f1 else None,
               "comment":comment,"comment_value_offset":comment_field["value_offset"] if comment_field else None,
               "record_field3_raw_unsigned":f3["unsigned_varint"] if f3 else None,"field3_low32":f3["unsigned_varint"]&0xffffffff if f3 else None,
               "extension_field":extensions[0]["field"] if extensions else None,"combat_text_match":bool(COMBAT.search(comment)),"edge_indices":[]}
        if not extensions:
            event["raw_record_hex"]=root["data"].hex()
            candidate=actions.get(f1["unsigned_varint"]) if f1 else None
            event["outer_field1_action_id_candidate"]={k:candidate[k] for k in ["id","label","decoded_offset","row_sha256"]} if candidate else None
        category_stats[root["field"]]["records"]+=1
        for ext in extensions:
            found,walked,failed=locate(ext,data,action_ids,logic_ids)
            stats.update(walked)
            event["strict_candidate_walk_failures"]=failed
            for edge in found:
                edge.update(event_ordinal=ordinal,category_wire_field=root["field"],extension_field=ext["field"])
                action=actions.get(edge["unsigned_value"])
                edge["action_label"]=action["label"] if action else None
                edge["comment_relation"]=comment_relation(action["label"],comment) if action else "logic_id_no_action_label"
                if action:
                    edge["logic_id_candidate"]=action["logic_id_candidate"];edge["decoded_action_offset"]=action["decoded_offset"];edge["action_row_sha256"]=action["row_sha256"]
                event["edge_indices"].append(len(edges));edges.append(edge)
                stats["matched_"+edge["row_kind"]]+=1
                role_stats[edge["normalized_wire_path"]][edge["comment_relation"]]+=1
        events.append(event)
    # The native class-name CRC32 idea is a separate tested negative candidate,
    # not a claimed event-type mapping.
    structured=read(ART/"combat-structured/structured-probe.json");hashes={e["field3_low32"] for e in events if e["field3_low32"] is not None}
    import zlib
    native_name_candidates=[];crc_hits=[]
    for f in structured["files"]:
        for obj in f["objects"]:
            script=obj.get("script") or {};cls=script.get("m_ClassName");ns=script.get("m_Namespace")
            if not cls:continue
            for form,text in [("class",cls),("namespace.class",ns+"."+cls if ns else cls)]:
                native_name_candidates.append((form,text))
                value=zlib.crc32(text.encode("utf-8"))
                if value in hashes:crc_hits.append({"form":form,"text":text,"crc32":value,"source":f["path"],"path_id":str(obj["path_id"])})
    used={e["unsigned_value"] for e in edges if e["row_kind"]=="BattleAction_Action"}
    save("events.json",events);save("edges.json",edges);save("referenced-actions.json",[actions[k] for k in sorted(used)])
    save("role-corroboration.json",{k:dict(v) for k,v in role_stats.items()})
    report={"probe_sha256":sha(Path(__file__).read_bytes()),"source":str(source.relative_to(ROOT)),"payload_sha256":sha(data),"source_manifest":manifest,
            "action_source":str(action_path.relative_to(ROOT)),"action_source_sha256":sha(action_data),"action_rows_checked":len(actions),"logic_ids_checked":len(logic_ids),
            "event_records":len(events),"category_wire_fields":len({e["category_wire_field"] for e in events}),
            "extension_wire_fields":len({e["extension_field"] for e in events if e["extension_field"] is not None}),
            "matched_integer_occurrences":len(edges),"unique_action_ids":len(used),"stats":dict(stats),
            "records_with_edges":sum(bool(e["edge_indices"]) for e in events),"combat_comment_records":sum(e["combat_text_match"] for e in events),
            "comment_relation_counts":dict(Counter(e["comment_relation"] for e in edges)),
            "records_without_extensions":[e for e in events if e["extension_field"] is None],
            "native_type_crc_candidate_forms_checked":len(native_name_candidates),"distinct_field3_low32_values":len(hashes),"native_type_crc_hits":crc_hits,
            "categories":[{"category_wire_field":k,"records":v["records"],"extension_fields":sorted({e["extension_field"] for e in events if e["category_wire_field"]==k and e["extension_field"] is not None}),
                           "field3_low32_values":sorted({e["field3_low32"] for e in events if e["category_wire_field"]==k and e["field3_low32"] is not None})} for k,v in sorted(category_stats.items())],
            "limits":["Only this fixed global-event payload; no assertion about all other archives or all actions.",
                      "Direct unsigned wire integers within explicit extension records; packed, ZigZag, and fixed-width alternatives are not claimed covered.",
                      "Complete candidate submessage parse does not prove the original protobuf field type.",
                      "Action labels and do: comments corroborate data roles, not recovered consumer code or evaluation order.",
                      "Event/extension wire numbers and field3 hashes have no confirmed source enum/class mapping."]}
    save("summary.json",report)
    print(json.dumps({k:report[k] for k in ["event_records","category_wire_fields","extension_wire_fields","matched_integer_occurrences","unique_action_ids","records_with_edges","combat_comment_records","stats","comment_relation_counts","distinct_field3_low32_values","native_type_crc_hits"]},ensure_ascii=False))


if __name__=="__main__":main()
