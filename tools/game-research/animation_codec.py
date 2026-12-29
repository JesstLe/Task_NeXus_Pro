"""Bounded Unity streamed scalar data inspection; no game-runtime equivalence claim.

Storage layout and transform binding widths are cross-checked with AssetStudio's
AnimationClip/ModelConverter source. Returned coefficients and times are raw
evidence; polynomial evaluation is a reconstruction tested against stored data.
"""
import math
import struct

TRANSFORM_BINDINGS = {1: ("localPosition", 3), 2: ("localRotationQuaternion", 4),
                      3: ("localScale", 3), 4: ("localEulerAngles", 3)}


def finite_json(value):
    return value if math.isfinite(value) else str(value)


def parse_stream(words, curve_count):
    if not 0 <= curve_count <= 10000 or len(words) > 1_000_000:
        raise ValueError("Stream exceeds declared inspection bounds")
    raw = struct.pack("<" + "I" * len(words), *words)
    pos, frames, channels = 0, [], [[] for _ in range(curve_count)]
    previous = -math.inf
    while pos < len(raw):
        start = pos
        if pos + 8 > len(raw):
            raise ValueError("Truncated stream frame")
        time, count = struct.unpack_from("<fI", raw, pos)
        time_bits = raw[pos:pos+4].hex()
        pos += 8
        if math.isnan(time) or time < previous or count > curve_count or pos + count * 20 > len(raw):
            raise ValueError("Invalid stream time/count/boundary")
        previous = time
        seen, keys = set(), []
        for _ in range(count):
            index, a, b, c, d = struct.unpack_from("<I4f", raw, pos)
            if index >= curve_count or index in seen:
                raise ValueError("Repeated/out-of-range scalar index")
            seen.add(index)
            key = {"time": finite_json(time), "time_float32_hex": time_bits, "index": index,
                   "coefficients": [finite_json(v) for v in (a, b, c, d)],
                   "coefficient_bytes_hex": raw[pos+4:pos+20].hex(), "stream_byte_offset": pos}
            channels[index].append(key)
            keys.append(key)
            pos += 20
        frames.append({"time": finite_json(time), "time_float32_hex": time_bits, "stream_byte_offset": start, "keys": keys})
    return {"bytes": len(raw), "exact_stream_consumption": pos == len(raw), "frames": frames, "channels": channels}


def evaluate_stream(channel, time):
    candidates = [key for key in channel if isinstance(key["time"], (int, float)) and key["time"] <= time]
    if not candidates:
        raise ValueError("No scalar key before requested time")
    key = candidates[-1]
    if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in key["coefficients"]):
        raise ValueError("Nonfinite coefficient cannot be evaluated by this reconstruction")
    dt = 0.0 if key["time_float32_hex"] == "ffff7fff" else time - key["time"]
    a, b, c, d = key["coefficients"]
    return ((a * dt + b) * dt + c) * dt + d


def decode_clip(tree):
    muscle = tree["m_MuscleClip"]
    data = muscle["m_Clip"]["data"]
    streamed, dense, constant = data["m_StreamedClip"], data["m_DenseClip"], data["m_ConstantClip"]["data"]
    stream = parse_stream(streamed["data"], streamed["curveCount"])
    ns, nd = streamed["curveCount"], dense["m_CurveCount"]
    if len(dense["m_SampleArray"]) != dense["m_FrameCount"] * nd:
        raise ValueError("Dense sample count differs from dimensions")
    total = ns + nd + len(constant)
    if total != len(muscle["m_ValueArrayDelta"]):
        raise ValueError("Scalar storage differs from ValueArrayDelta size")
    bindings, offset = [], 0
    for binding in tree["m_ClipBindingConstant"]["genericBindings"]:
        if binding["isPPtrCurve"]:
            raise ValueError("PPtr animation curve needs separate object-reference decoder")
        kind, width = TRANSFORM_BINDINGS.get(binding["attribute"], ("unresolved_transform_attribute", None)) if binding["typeID"] == 4 else ("unresolved_nontransform_scalar", 1)
        if width is None:
            raise ValueError("Unknown transform binding width")
        bindings.append({"binding": binding, "scalar_offset": offset, "scalar_width": width,
                         "property_candidate": kind, "mapping_basis": "AssetStudio transform binding convention; verify path against local hierarchy"})
        offset += width
    if offset != total:
        raise ValueError("Binding widths do not consume all scalar channels")

    def scalar(index, time):
        if index < ns:
            return evaluate_stream(stream["channels"][index], time)
        if index >= ns + nd:
            return constant[index - ns - nd]
        if dense["m_SampleRate"] <= 0 or not dense["m_FrameCount"]:
            raise ValueError("Dense channel lacks valid sample grid")
        position = (time - dense["m_BeginTime"]) * dense["m_SampleRate"]
        frame = round(position)
        if abs(position - frame) > 1e-4 or frame < 0 or frame >= dense["m_FrameCount"]:
            raise ValueError("Requested endpoint is not an exact dense sample; interpolation not assumed")
        return dense["m_SampleArray"][frame * nd + index - ns]

    checks = []
    for i, declared in enumerate(muscle["m_ValueArrayDelta"]):
        for label, time, expected in [("start", muscle["m_StartTime"], declared["m_Start"]), ("stop", muscle["m_StopTime"], declared["m_Stop"])]:
            try:
                actual = scalar(i, time)
                error = abs(actual - expected)
                checks.append({"index": i, "endpoint": label, "time": time, "actual": actual, "declared": expected,
                               "absolute_error": error, "within_tolerance": error <= 1e-4 + 1e-5 * abs(expected)})
            except ValueError as error:
                checks.append({"index": i, "endpoint": label, "time": time, "not_evaluated": str(error)})
    continuity = []
    for index, channel in enumerate(stream["channels"]):
        finite = [k for k in channel if isinstance(k["time"], (int, float)) and k["time"] >= muscle["m_StartTime"] and k["time"] <= muscle["m_StopTime"]]
        for previous, nxt in zip(finite, finite[1:]):
            coeff = previous["coefficients"]
            if not all(isinstance(v, (int,float)) and math.isfinite(v) for v in coeff):
                continuity.append({"index": index, "not_evaluated": "nonfinite coefficient"})
                continue
            dt = nxt["time"] - previous["time"]
            actual = ((coeff[0]*dt+coeff[1])*dt+coeff[2])*dt+coeff[3]
            expected = nxt["coefficients"][3]
            if not isinstance(expected, (int,float)):
                continue
            error = abs(actual - expected)
            stepped = all(v == 0 for v in coeff[:3])
            continuity.append({"index": index, "from_time": previous["time"], "to_time": nxt["time"], "stepped_candidate": stepped,
                               "absolute_error": error, "within_tolerance": error <= 1e-4 + 1e-5 * abs(expected)})
    return {"name": tree["m_Name"], "start": muscle["m_StartTime"], "stop": muscle["m_StopTime"],
            "sample_rate": tree["m_SampleRate"], "legacy": tree["m_Legacy"], "loop": muscle["m_LoopTime"],
            "bindings": bindings, "stream": stream, "dense": dense, "constant": constant,
            "scalar_count": total, "endpoint_checks": checks, "continuity_checks": continuity,
            "explicit_float_curves": tree["m_FloatCurves"], "events": tree["m_Events"]}
