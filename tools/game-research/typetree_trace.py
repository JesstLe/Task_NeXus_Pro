"""Trace four ordinary config shapes using their actual embedded type tree.

Struct/array traversal and address notation are project tools. Primitive reads
delegate to the installed parser. No generated schema or game method invented.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent / "python"))
from UnityPy.helpers import TypeTreeHelper as tt
from UnityPy.streams import EndianBinaryReader


def read_with_trace(obj, max_array=10000):
    raw = obj.get_raw_data()
    reader = EndianBinaryReader(raw, endian="<")
    config = tt.TypeTreeConfig(True, obj.assets_file, False)
    trace, arrays, schema = [], [], []

    def walk(node, path):
        start = reader.Position
        schema.append({"path": path, "type": node.m_Type, "name": node.m_Name, "meta_flag": node.m_MetaFlag})
        if node.m_Type in tt.FUNCTION_READ_MAP:
            value = tt.read_value(node, reader, config)
            trace.append({"path": path, "type": node.m_Type, "object_relative_offset": start, "end": reader.Position,
                          "raw_hex": raw[start:reader.Position].hex(), "value": str(value) if node.m_Type in ("SInt64", "UInt64", "long long", "unsigned long long") else value})
            return value
        if node.m_Children and node.m_Children[0].m_Type == "Array":
            array = node.m_Children[0]
            if len(array.m_Children) != 2:
                raise ValueError("Unreviewed array tree")
            count = reader.read_int()
            if not 0 <= count <= max_array:
                raise ValueError("Array count outside trace bound")
            arrays.append({"path": path, "object_relative_offset": start, "count": count})
            value = [walk(array.m_Children[1], f"{path}[{i}]") for i in range(count)]
            aligned = tt.metaflag_is_aligned(node.m_MetaFlag) or tt.metaflag_is_aligned(array.m_MetaFlag)
        else:
            if node.m_Type in ("ManagedReferencesRegistry", "ReferencedObject", "pair") or not node.m_Children:
                raise ValueError("Unsupported nonordinary trace node")
            value = {child.m_Name: walk(child, f"{path}.{child.m_Name}" if path else child.m_Name) for child in node.m_Children}
            aligned = tt.metaflag_is_aligned(node.m_MetaFlag)
        if aligned:
            reader.align_stream()
        if reader.Position > len(raw):
            raise ValueError("Trace exceeded object")
        return value

    tree = walk(obj.serialized_type.node, "")
    if reader.Position != len(raw):
        raise ValueError("Trace did not consume full object")
    if tree != obj.read_typetree(check_read=True):
        raise ValueError("Trace differs from strict library object read")
    return tree, trace, arrays, schema
