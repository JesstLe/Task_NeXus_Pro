"""One S-relative sparse byte dictionary for saved values and moving frames."""
from copy import deepcopy
from word_trace_memory import WordTraceMemory
from trace_memory import extract
from stack_logic_model import term, from_term


def interval_piece(start, cell, low, high, destination):
    left, right = max(start, low), min(start + cell["bytes"], high)
    if left >= right:
        return None
    value = deepcopy(cell["value"]) if (left, right) == (start, start+cell["bytes"]) else from_term(
        extract(term(cell["value"]), (left-start)*8, (right-left)*8),
        f"slice(S{left:+#x},{right-left}B)", "sparse_byte_slice")
    return destination+left-low, {"bytes": right-left, "value": value}


def initial_memory(snapshot, frame_offset):
    result = WordTraceMemory("saved_stack_base")
    for name, displacement in (("scratch", frame_offset), ("saved_stack", 0)):
        for pos, cell in snapshot[name].items():
            absolute = int(pos)+displacement
            if any(not (absolute+cell["bytes"] <= k or k+c["bytes"] <= absolute) for k, c in result.cells.items()):
                raise ValueError("Initial frame and saved ranges overlap")
            result.cells[absolute] = deepcopy(cell)
    result.audit()
    return result


def copy_forward_256(memory, source, destination):
    """Audited lower-address 256B copy; unknown source clears destination data.

    This is a sparse dictionary transformation, not a native instruction loop.
    All offsets refer to the same symbolic S, so physical overlap is retained.
    """
    if destination >= source or (source-destination) % 16:
        raise ValueError("Requires reviewed lower aligned destination")
    old = deepcopy(memory.cells)
    cells = {}
    end = destination+256
    for pos, cell in old.items():
        if pos+cell["bytes"] <= destination or pos >= end:
            cells[pos] = cell
            continue
        for low, high in ((pos, destination), (end, pos+cell["bytes"])):
            piece = interval_piece(pos, cell, low, high, low)
            if piece:
                cells[piece[0]] = piece[1]
    known = 0
    for pos, cell in old.items():
        piece = interval_piece(pos, cell, source, source+256, destination)
        if piece:
            cells[piece[0]] = piece[1]
            known += piece[1]["bytes"]
    memory.cells = cells
    memory.audit()
    return {"kind": "copy_256", "source_offset_from_S": source, "destination_offset_from_S": destination,
            "bytes": 256, "known_source_bytes": known, "unknown_source_bytes": 256-known,
            "direction": "forward", "snapshot_equivalence": "destination below source; no unread source clobbered"}


def frame_condition(saved_offset, frame_offset, residue):
    if not 0 <= residue < 16 or (residue+frame_offset) % 16:
        raise ValueError("Frame is not aligned for this S residue")
    difference = saved_offset-frame_offset-320
    taken = difference > 0
    new_frame = frame_offset if taken else ((residue+saved_offset-128)//16)*16-residue-256
    if not taken and new_frame >= frame_offset:
        raise ValueError("Repair would not lower frame")
    return {"S_mod16": residue, "saved_offset_from_S": saved_offset,
            "old_frame_offset_from_S": frame_offset, "difference_bytes": difference,
            "CF": int(difference < 0), "ZF": int(difference == 0), "JA_taken": taken,
            "new_frame_offset_from_S": new_frame,
            "assumptions": "Normal flat64bit addresses, no address wrap, no asynchronous mutation; no ABI residue chosen"}
