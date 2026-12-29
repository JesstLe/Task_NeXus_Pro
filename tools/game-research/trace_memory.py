"""Disjoint symbolic byte ranges; never reads/writes native or host memory."""
from copy import deepcopy
from stack_logic_model import term, constant, from_term


def extract(t, lsb, bits):
    if not 0 <= lsb < 64 or not 1 <= bits <= 64 - lsb:
        raise ValueError("Invalid 64-bit slice")
    if lsb == 0 and bits == 64:
        return t
    if t["op"] == "const":
        return constant((int(t["hex"], 16) >> lsb) & ((1 << bits) - 1))
    if t["op"] == "extract" and lsb + bits <= t["bits"]:
        return extract(t["arg"], t["lsb"] + lsb, bits)
    return {"op": "extract", "arg": t, "lsb": lsb, "bits": bits}


def concatenate(parts):
    """Parts are low byte first and zero-extended 64-bit expressions."""
    if not parts or sum(bits for _, bits in parts) > 64:
        raise ValueError("Invalid slice concatenation")
    if len(parts) == 1:
        return extract(parts[0][0], 0, parts[0][1])
    if all(t["op"] == "const" for t, _ in parts):
        result, at = 0, 0
        for t, bits in parts:
            result |= (int(t["hex"], 16) & ((1 << bits) - 1)) << at
            at += bits
        return constant(result)
    if sum(bits for _, bits in parts) == 64 and all(t["op"] == "extract" and t["bits"] == bits for t, bits in parts):
        base, at = parts[0][0]["arg"], 0
        if all(t["arg"] == base for t, _ in parts):
            for t, bits in parts:
                if t["lsb"] != at:
                    break
                at += bits
            else:
                return base
    return {"op": "concat_le", "parts": [{"term": t, "bits": bits} for t, bits in parts]}


class SymbolicMemory:
    def __init__(self, base, qwords=None):
        self.base = base
        self.cells = {int(k): {"bytes": 8, "value": v} for k, v in (qwords or {}).items()}
        self.audit()

    @classmethod
    def from_dump(cls, base, snapshot):
        result = cls(base)
        result.cells = {int(k): deepcopy(v) for k, v in snapshot.items()}
        result.audit()
        return result

    def audit(self):
        previous_end = None
        for offset, cell in sorted(self.cells.items()):
            if not 1 <= cell["bytes"] <= 8 or (previous_end is not None and offset < previous_end):
                raise ValueError("Overlapping or invalid symbolic ranges")
            previous_end = offset + cell["bytes"]

    def get(self, offset, size=8):
        if not 1 <= size <= 8:
            raise ValueError("Symbolic read width must be1..8bytes")
        exact = self.cells.get(offset)
        if exact and exact["bytes"] == size:
            return exact["value"]
        pieces, cursor = [], offset
        for start, cell in sorted(self.cells.items()):
            end = start + cell["bytes"]
            if end <= cursor:
                continue
            if start > cursor:
                return None
            take = min(end, offset + size) - cursor
            pieces.append((extract(term(cell["value"]), (cursor - start) * 8, take * 8), take * 8))
            cursor += take
            if cursor == offset + size:
                t = concatenate(pieces)
                return from_term(t, f"range_load({self.base}{offset:+#x},{size}B)", "symbolic_range_load")
        return None

    def store(self, offset, size, value):
        if size not in (4, 8):
            raise ValueError("Only reviewed DWORD/QWORD stores are allowed")
        before = self.get(offset, size)
        end = offset + size
        for start, cell in list(self.cells.items()):
            old_end = start + cell["bytes"]
            if old_end <= offset or start >= end:
                continue
            del self.cells[start]
            t = term(cell["value"])
            if start < offset:
                length = offset - start
                self.cells[start] = {"bytes": length, "value": from_term(extract(t, 0, length * 8), f"preserved_low({self.base}{start:+#x})", "preserved_symbolic_bytes")}
            if old_end > end:
                length = old_end - end
                self.cells[end] = {"bytes": length, "value": from_term(extract(t, (end - start) * 8, length * 8), f"preserved_high({self.base}{end:+#x})", "preserved_symbolic_bytes")}
        self.cells[offset] = {"bytes": size, "value": value}
        self.audit()
        return before

    def __setitem__(self, offset, value):
        self.store(offset, 8, value)

    def dump(self):
        return {str(k): v for k, v in sorted(self.cells.items())}
