"""Add only the reviewed 2-byte store width to immutable byte-span memory."""
from trace_memory import SymbolicMemory, extract
from stack_logic_model import term, from_term


class WordTraceMemory(SymbolicMemory):
    def get(self, offset, size=8):
        value = super().get(offset, size)
        if value is None or size == 8:
            return value
        # Even an exactly matching cell is a width-limited byte view. A caller
        # may have stored a wider source term; its high bits are not memory.
        t = extract(term(value), 0, size * 8)
        if t == term(value):
            return value
        return from_term(t, f"range_load({self.base}{offset:+#x},{size}B)", "symbolic_range_load")

    def store(self, offset, size, value):
        if size in (4, 8):
            return super().store(offset, size, value)
        if size != 2:
            raise ValueError("Only reviewed WORD/DWORD/QWORD stores are allowed")
        before, end = self.get(offset, 2), offset + 2
        for start, cell in list(self.cells.items()):
            old_end = start + cell["bytes"]
            if old_end <= offset or start >= end:
                continue
            del self.cells[start]
            t = term(cell["value"])
            if start < offset:
                size_left = offset - start
                self.cells[start] = {"bytes": size_left, "value": from_term(extract(t, 0, size_left * 8), f"preserved_low({self.base}{start:+#x})", "preserved_symbolic_bytes")}
            if old_end > end:
                size_right = old_end - end
                self.cells[end] = {"bytes": size_right, "value": from_term(extract(t, (end - start) * 8, size_right * 8), f"preserved_high({self.base}{end:+#x})", "preserved_symbolic_bytes")}
        self.cells[offset] = {"bytes": 2, "value": value}
        self.audit()
        return before
