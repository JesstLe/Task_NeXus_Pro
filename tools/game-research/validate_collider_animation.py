"""One grouped validation of reference closure, stream bounds and reconstruction."""
from pathlib import Path
from collections import Counter
import hashlib
import json
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts/game-research/collider-animation"
sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent / "python")]
from animation_codec import parse_stream, evaluate_stream, decode_clip
from action_probe import header_total_relation
import UnityPy


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def words(raw):
    return list(struct.unpack("<" + "I" * (len(raw)//4), raw))


def main():
    summary, clips, players = read(OUT / "summary.json"), read(OUT / "clips.json"), read(OUT / "players.json")
    assert summary["probe_sha256"] == sha(Path(__file__).with_name("collider_animation_probe.py").read_bytes())
    assert summary["codec_sha256"] == sha(Path(__file__).with_name("animation_codec.py").read_bytes())
    assert not summary["unresolved_references"] and not summary["clip_decode_errors"]
    assert summary["agent_anim_null"] + len(players) == 8260
    cases = []
    for clip in clips:
        raw = ROOT / clip["tree_json"]
        assert sha(raw.read_bytes()) == clip["tree_json_sha256"]
        decoded = decode_clip(read(raw))
        assert decoded["scalar_count"] == clip["scalar_count"] and decoded["stream"]["exact_stream_consumption"]
        assert all(x.get("within_tolerance", False) for x in decoded["endpoint_checks"])
        cases.append({"case": "real_clip_" + clip["name"], "passed": True, "scalar_count": clip["scalar_count"]})

    def reject(label, operation):
        try:
            operation()
        except (ValueError, struct.error) as error:
            cases.append({"case": label, "passed": True, "expected": "reject", "reason": str(error)})
        else:
            raise AssertionError("Invalid input accepted: " + label)

    reject("partial_frame_header", lambda: parse_stream([0], 0))
    reject("truncated_scalar_key", lambda: parse_stream(words(struct.pack("<fII", 0., 1, 0)), 1))
    reject("out_of_range_scalar", lambda: parse_stream(words(struct.pack("<fII4f", 0., 1, 1, 0.,0.,0.,1.)), 1))
    reject("repeated_scalar", lambda: parse_stream(words(struct.pack("<fII4fI4f", 0.,2,0,0.,0.,0.,1.,0,0.,0.,0.,2.)), 2))
    reject("descending_frame_time", lambda: parse_stream(words(struct.pack("<fIfI", 0.,0,-1.,0)), 0))
    reject("nan_frame_time", lambda: parse_stream([0x7fc00000,0], 0))
    reject("excessive_curve_count", lambda: parse_stream([],10001))
    sample = parse_stream(words(struct.pack("<fII4f", 2.,1,0,1.,2.,3.,4.)),1)
    assert evaluate_stream(sample["channels"][0],2.5) == 6.125
    cases.append({"case":"known_cubic_and_relative_time", "passed":True, "synthetic":True})
    initial = parse_stream([0xff7fffff,1,0,0,0,0,struct.unpack("<I",struct.pack("<f",7.))[0],0x7f800000,0],1)
    assert evaluate_stream(initial["channels"][0],0.) == 7.
    cases.append({"case":"preserve_initial_negative_sentinel_and_infinite_tail", "passed":True, "synthetic":True})
    nonfinite = parse_stream([0,1,0,0x7fc00000,0,0,0],1)
    assert nonfinite["channels"][0][0]["coefficients"][0] == "nan"
    reject("nonfinite_polynomial_evaluation", lambda:evaluate_stream(nonfinite["channels"][0],0.))
    fixture = {"m_Name":"synthetic_dense_grid", "m_SampleRate":1., "m_Legacy":False, "m_FloatCurves":[], "m_Events":[],
               "m_ClipBindingConstant":{"genericBindings":[{"typeID":136,"attribute":3094524615,"isPPtrCurve":0}]},
               "m_MuscleClip":{"m_StartTime":0.,"m_StopTime":0.5,"m_LoopTime":False,"m_ValueArrayDelta":[{"m_Start":0.,"m_Stop":0.5}],
                                "m_Clip":{"data":{"m_StreamedClip":{"data":[],"curveCount":0},
                                                   "m_DenseClip":{"m_FrameCount":2,"m_CurveCount":1,"m_SampleRate":1.,"m_BeginTime":0.,"m_SampleArray":[0.,1.]},
                                                   "m_ConstantClip":{"data":[]}}}}}
    decoded = decode_clip(fixture)
    assert decoded["endpoint_checks"][0]["within_tolerance"] and "not_evaluated" in decoded["endpoint_checks"][1]
    cases.append({"case":"off_grid_dense_endpoint_is_not_rounded_to_success", "passed":True,"synthetic":True})
    fixture["m_ClipBindingConstant"]["genericBindings"][0].update(typeID=4,attribute=1)
    reject("binding_width_mismatch",lambda:decode_clip(fixture))

    relations = Counter()
    for path in (ROOT/"artifacts/game-research/combat").glob("*/block-audit.json"):
        audit = read(path)
        total = audit["declared_header"]["total_bytes"]
        comp = audit["validated_info"]["compressed_bytes"]
        relation, padding = header_total_relation(total,audit["source_bytes"],comp)
        relations[relation] += 1
        if "declared_total_relation" in audit["validated_info"]:
            assert audit["validated_info"]["declared_total_relation"] == relation
        cases.append({"case":"real_header_"+audit["index_record"]["bundle"],"passed":True,"relation":relation,"directory_padding":padding})
    for label, value in [("plus_one",16415),("minus_one",16413),("alternate_plus_one",12579),("alternate_minus_one",12577)]:
        reject("header_"+label,lambda v=value:header_total_relation(v,16384,260))
    reject("header_zero_directory",lambda:header_total_relation(16414,16384,0))
    reject("header_excessive_directory",lambda:header_total_relation(16414,16384,65537))

    # Independent PPtr/type verification for the saber example, including the
    # fileID-1 external-table lookup and actual clip object identity.
    player = next(p for p in players if p["name"] == "fxattack_male_saber_shock_02")
    env = UnityPy.load(player["animation"]["cab"])
    obj = next(o for o in env.objects if str(o.path_id)==player["animation"]["path_id"])
    at = obj.read_typetree(check_read=True)
    sid = at["m_Script"]["m_PathID"]
    script = next(o for o in env.objects if o.path_id==sid).read_typetree(check_read=True)
    assert script["m_ClassName"] == "SimpleAnimation"
    ptr = at["m_Clip"]
    external = obj.assets_file.externals[ptr["m_FileID"]-1].path.rsplit("/",1)[-1].casefold()
    target = next(c for c in player["clips"] if c["role"]=="m_Clip")
    assert Path(target["clip"]["cab"]).name.casefold()==external and str(ptr["m_PathID"])==target["clip"]["path_id"]
    clipenv = UnityPy.load(target["clip"]["cab"])
    clipobj = next(o for o in clipenv.objects if o.path_id==ptr["m_PathID"])
    assert sha(clipobj.get_raw_data())==target["clip"]["sha256"]
    assert clipobj.read_typetree(check_read=True)["m_Name"]==target["clip_name"]
    cases.append({"case":"real_simple_animation_external_clip_pointer", "passed":True,"class":script["m_ClassName"],"clip_name":target["clip_name"]})
    result = {"passed":True,"case_count":len(cases),"cases":cases,"header_relations":dict(relations),
              "script_sha256":sha(Path(__file__).read_bytes()),"codec_sha256":summary["codec_sha256"],
              "probe_sha256":summary["probe_sha256"],"limits":"Synthetic checks validate parser/reconstruction only; actual data checks do not prove game activation or judgment windows"}
    (OUT/"validation.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({"passed":True,"cases":len(cases),"real_clips":len(clips),"header_relations":dict(relations)},ensure_ascii=False))


if __name__ == "__main__":
    main()
