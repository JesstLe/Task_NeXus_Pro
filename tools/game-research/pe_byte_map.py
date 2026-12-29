"""Strict on-disk RVA mapping. Virtual-only memory has no file bytes here."""


def map_rva(layout, rva, size=1):
    if not isinstance(rva, int) or not isinstance(size, int) or rva < 0 or size < 1:
        return {"file_backed": False, "reason": "invalid_range"}
    if rva + size > layout["image_size"]:
        return {"file_backed": False, "reason": "outside_image"}
    if rva < layout["header_size"]:
        if rva + size <= min(layout["header_size"], layout["file_size"]):
            return {"file_backed": True, "file_offset": rva, "section": "<headers>", "raw_remaining": min(layout["header_size"], layout["file_size"]) - rva, "executable": False}
        return {"file_backed": False, "reason": "header_range_exceeded"}
    sections = [s for s in layout["sections"] if s["rva"] <= rva < s["rva"] + max(s["virtual_size"], s["raw_size"])]
    if not sections:
        return {"file_backed": False, "reason": "no_section"}
    if len(sections) != 1:
        return {"file_backed": False, "reason": "overlapping_sections"}
    section = sections[0]
    delta = rva - section["rva"]
    base = {"section": section["name"]}
    if section["raw_size"] == 0:
        return {**base, "file_backed": False, "reason": "virtual_only_no_raw_bytes"}
    if delta + size > section["raw_size"]:
        return {**base, "file_backed": False, "reason": "range_exceeds_section_raw_data"}
    offset = section["raw_offset"] + delta
    if offset + size > layout["file_size"]:
        return {**base, "file_backed": False, "reason": "range_exceeds_file"}
    return {**base, "file_backed": True, "file_offset": offset,
            "raw_remaining": min(section["raw_size"] - delta, layout["file_size"] - offset),
            "executable": bool(section["characteristics"] & 0x20000000),
            "past_declared_virtual_size": section["virtual_size"] != 0 and delta + size > section["virtual_size"]}
