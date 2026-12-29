"""Conditional bit refinement; never replaces an entire flags word by ZF."""
from copy import deepcopy
from flag_flow_model import normalize
from stack_logic_model import term, from_term, constant, and64, or64, add64
from trace_memory import concatenate
from word_trace_memory import WordTraceMemory

FLAG = "pushfq_after_nand32(phase18_step25)"
RDX = "snapshot(rdx@0x197c549a)"
FLAG_FREE = "remaining_bits(" + FLAG + ")"
RDX_FREE = "upper32(" + RDX + ")"
M64 = (1 << 64)-1


def constraints(boolean):
    if boolean not in (0, 1):
        raise ValueError("Only the two proved Boolean source classes")
    return {"boolean_value": boolean, "X_condition": "X==1" if boolean == 0 else "X!=1",
            "flags_symbol": FLAG, "flags_known_mask_hex": "0x841", "flags_known_value_hex": hex((1-boolean) << 6),
            "flags_bits": {"CF": 0, "ZF": 1-boolean, "OF": 0},
            "remaining_flags_symbol": FLAG_FREE, "RDX_low32_literal": "0x1" if boolean == 0 else None,
            "limits": "Only proved CF/OF/ZF constrained; AF and all other flags remain arbitrary. X!=1 is retained as a condition, not filled with a guessed number."}


def rewrite(t, boolean):
    if t["op"] == "opaque":
        if t["symbol"] == FLAG:
            return or64(and64({"op": "opaque", "symbol": FLAG_FREE}, constant(M64 ^ 0x841)), constant((1-boolean) << 6))
        if boolean == 0 and t["symbol"] == RDX:
            return or64(and64({"op": "opaque", "symbol": RDX_FREE}, constant(0xffffffff00000000)), constant(1))
        if t["symbol"] == "runtime_image_base":
            return add64({"op": "opaque", "symbol": "DIR64_load_delta"}, constant(0x180000000))
        return deepcopy(t)
    result = deepcopy(t)
    if "arg" in t:
        result["arg"] = rewrite(t["arg"], boolean)
    if "args" in t:
        result["args"] = [rewrite(a, boolean) for a in t["args"]]
    if "parts" in t:
        result["parts"] = [{**p, "term": rewrite(p["term"], boolean)} for p in t["parts"]]
    result = normalize(result)
    if result["op"] == "concat_le":
        result = concatenate([(p["term"], p["bits"]) for p in result["parts"]])
    return result


def narrow_value(value, boolean):
    original = term(value)
    refined = rewrite(original, boolean)
    if original == refined:
        return deepcopy(value)
    result = {**deepcopy(value), **from_term(refined, value["symbol"], value.get("source", "conditional_value"))}
    if value["symbol"] == FLAG:
        result["known_arithmetic_bits"] = {**value.get("known_arithmetic_bits", {}), "CF": 0, "ZF": 1-boolean, "OF": 0}
    return result


def narrow_memory(snapshot, boolean):
    constraints(boolean)
    result = WordTraceMemory.from_dump("saved_stack_base", snapshot)
    for cell in result.cells.values():
        cell["value"] = narrow_value(cell["value"], boolean)
    result.audit()
    return result


def preferred_from_loaded(value):
    """Recognize only a sum with exactly one proved relocation-delta term."""
    def parts(t):
        if t["op"] == "const":
            return int(t["hex"], 16), 0
        if t == {"op": "opaque", "symbol": "DIR64_load_delta"}:
            return 0, 1
        if t == {"op": "opaque", "symbol": "runtime_image_base"}:
            return 0x180000000, 1
        if t["op"] == "add":
            a, b = [parts(p) for p in t["args"]]
            return (a[0]+b[0]) & M64, a[1]+b[1]
        raise ValueError("Pointer is not a proved preferred VA plus relocation delta")
    preferred, coefficients = parts(term(value))
    if coefficients != 1:
        raise ValueError("Pointer needs exactly one relocation-delta contribution")
    return preferred
