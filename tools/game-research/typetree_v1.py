"""Read a root v1 registry with its actual in-file referenced type trees.

Process-local helper: leaves UnityPy and earlier recovery scripts unchanged.
Objects without a root registry retain the library's strict normal reader.
"""
import sys
from pathlib import Path
sys.path[:0]=[str(Path(__file__).parent),str(Path(__file__).parent/"python")]
from managed_reference_probe import read_string, TERMINUS
from UnityPy.helpers import TypeTreeHelper as tt
from UnityPy.streams import EndianBinaryReader


def read_object_tree(obj,max_references=10000):
    node=getattr(obj.serialized_type,"node",None)
    registries=[n for n in node.m_Children if n.m_Type=="ManagedReferencesRegistry"] if node else []
    if not registries:return obj.read_typetree(check_read=True)
    if len(registries)!=1 or node.m_Children[-1] is not registries[0]:
        raise ValueError("Only one final root registry is supported")
    raw=obj.get_raw_data();reader=EndianBinaryReader(raw,endian="<");config=tt.TypeTreeConfig(True,obj.assets_file,False)
    result={}
    for child in node.m_Children[:-1]:result[child.m_Name]=tt.read_value(child,reader,config)
    registry_start=reader.Position
    if registry_start%4 or reader.read_int()!=1:raise ValueError("Only aligned v1 registry supported")
    candidates={}
    for t in obj.assets_file.ref_types or []:
        key=(t.m_ClassName,t.m_NameSpace,t.m_AssemblyName)
        if key in candidates:raise ValueError("Duplicate referenced type identity")
        candidates[key]=t.node
    rows=[]
    for _ in range(max_references+1):
        start=reader.Position;pos=start;identity=[]
        for _ in range(3):
            value,pos,_=read_string(raw,pos);identity.append(value)
        identity=tuple(identity);reader.Position=pos
        if identity==TERMINUS:
            if pos!=len(raw):raise ValueError("Unconsumed bytes after terminus")
            result[registries[0].m_Name]={"version":1,"entries":rows,"object_relative_offset":registry_start,
                                          "terminus_offset":start,"end":pos,"exact_object_end":True}
            return result
        if len(rows)>=max_references:raise ValueError("Reference count bound reached")
        empty=identity==("","","")
        if empty:data=None
        else:
            target=candidates.get(identity)
            if target is None:raise ValueError("Referenced identity lacks an actual in-file type tree")
            data=tt.read_value(target,reader,tt.TypeTreeConfig(True,obj.assets_file,True))
        if not start<reader.Position<=len(raw):raise ValueError("Reference data outside object boundary")
        rows.append({"index":len(rows),"type":{"class":identity[0],"ns":identity[1],"asm":identity[2]},
                     "object_relative_offset":start,"end":reader.Position,"empty_type":empty,"data":data})
    raise ValueError("Registry terminus missing")
