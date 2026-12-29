"""有界离线恢复 DDBL XLS 容器；只读既有派生 CAB，不执行游戏/DLL。"""
from collections import Counter
from pathlib import Path
import argparse
import datetime
import hashlib
import json
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
COMBAT = ROOT / "artifacts/game-research/combat"
OUTPUT = ROOT / "artifacts/game-research/xls-format"
CAB = COMBAT / "fab72152d7112058/CAB-1bb1a21f2a4fdd434d44819c092abedd"
CAB_SHA = "90b644e9296010f71dbd17534bbd05ec6e776a5e97dd74701a30cbc48824d9f6"
SALT_BYTES = 575
HOLDOUTS = {"battleconditiondefines", "hitdamage"}
MAX_PAYLOAD = 8 * 1024 * 1024


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def recover_candidate(data, name):
    """频率仅提出候选；候选必须跨三表一致，且通过独立结构验证。"""
    period = len(name.encode("ascii")) + SALT_BYTES + len(str(len(data)))
    key = bytes(Counter(data[i::period]).most_common(1)[0][0] for i in range(period))
    prefix, suffix = name.encode("ascii"), str(len(data)).encode("ascii")
    if not key.startswith(prefix) or not key.endswith(suffix):
        raise ValueError(f"{name}: 周期候选不符合独立已知的表名/长度")
    salt = key[len(prefix):-len(suffix)]
    if len(salt) != SALT_BYTES or any(c not in b"0123456789abcdef" for c in salt):
        raise ValueError(f"{name}: 共享常量不符合当前样本")
    return salt, period


def decode(data, name, salt):
    key = name.encode("ascii") + salt + str(len(data)).encode("ascii")
    return bytes(value ^ key[i % len(key)] for i, value in enumerate(data)), key


class Reader:
    def __init__(self, data, start=0, end=None):
        self.data, self.pos = data, start
        self.end = len(data) if end is None else end

    def take(self, length):
        if length < 0 or self.pos + length > self.end:
            raise ValueError("读取越过已验证的对象边界")
        result = self.data[self.pos:self.pos + length]
        self.pos += length
        return result

    def u32(self):
        return struct.unpack("<I", self.take(4))[0]

    def u8(self):
        return self.take(1)[0]

    def text(self):
        length = self.u32()
        if length > 4096:
            raise ValueError("字符串长度超出本轮有界结构假设")
        return self.take(length * 2).decode("utf-16le", errors="strict")

    def sequence(self, kind="word"):
        flag = self.u8()
        if flag not in (0, 1):
            raise ValueError("可空序列标记不是0/1")
        if flag == 0:
            return None
        count = self.u32()
        if count > 10000:
            raise ValueError("序列长度超出当前有界范围")
        if kind == "word":
            return [self.u32() for _ in range(count)]
        if kind == "text":
            return [self.text() for _ in range(count)]
        if kind == "nested":
            return [self.sequence("word") for _ in range(count)]
        raise ValueError("未知序列类型")


def parse_record(data, table_name):
    """只使用已全表验证的字节语法；字段名为研究别名，word仅表示32位原始位模式。"""
    reader = Reader(data)
    fields = []

    def field(name, method, *args):
        offset = reader.pos
        value = method(*args)
        fields.append({"name": name, "offset_in_row": offset, "bytes": reader.pos - offset, "value": value})
        return value

    field("row_id", reader.u32)
    if table_name == "BattleAction_Action":
        field("text0", reader.text)
        field("logic_id_candidate", reader.u32)
        field("word0", reader.u32)
        field("word_vector0", reader.sequence)
        field("word_matrix0", reader.sequence, "nested")
        field("word1", reader.u32)
        field("word_vector1", reader.sequence)
        field("word_matrix1", reader.sequence, "nested")
        field("text1", reader.text)
        field("text_vector0", reader.sequence, "text")
        field("word_vector2", reader.sequence)
    elif table_name == "BattleAction_ActionGroup":
        field("text0", reader.text)
    elif table_name in {"BattleAction_ActionLogic", "BattleConditionDefines_SoulCondition"}:
        pass
    elif table_name == "ComboConfig_Condition":
        field("logic_id_candidate", reader.u32)
        field("word0", reader.u32)
        field("word_vector0", reader.sequence)
        field("word_matrix0", reader.sequence, "nested")
        field("word_vector1", reader.sequence)
        field("text_vector0", reader.sequence, "text")
        if field("trailing_byte", reader.u8) != 0:
            raise ValueError("ComboConfig尾字节超出已验证样本")
    elif table_name == "ComboConfig_ConditionLogic":
        field("word0", reader.u32)
    elif table_name == "HitAction_Action":
        field("logic_id_candidate", reader.u32)
        field("word_vector0", reader.sequence)
        field("word_matrix0", reader.sequence, "nested")
        field("word_vector1", reader.sequence)
        field("text_vector0", reader.sequence, "text")
        field("text0", reader.text)
    elif table_name == "HitAction_ActionLogic":
        field("text0", reader.text)
        field("word0", reader.u32)
    else:
        raise ValueError("未恢复此子表的行语法")
    if reader.pos != len(data):
        raise ValueError("行语法未完整消费载荷，不能作为已恢复结构输出")
    return {"fields": fields, "exact_record_consumption": True}


def analyze_records(name, decoded, index):
    """固化完整行语法及数值对应，保留与真实字段/调用者之间的缺口。"""
    output = {"name": name, "decoded_sha256": sha(decoded), "scope": "字段名称是工具别名；word按u32显示原始bit，不代表已确定游戏字段类型", "tables": []}
    links = []
    for table in index["tables"]:
        records = []
        for row in table["rows"]:
            parsed = parse_record(decoded[row["offset"]:row["offset"] + row["bytes"]], table["name"])
            records.append({"id": row["id"], "offset": row["offset"], "bytes": row["bytes"], "sha256": row["sha256"], **parsed})
        output["tables"].append({"name": table["name"], "row_count": table["row_count"], "records": records})
    if name in {"BattleAction", "HitAction", "ComboConfig"}:
        action_table = output["tables"][0]
        logic_table = output["tables"][-1]
        logic_ids = {row["id"] for row in logic_table["records"]}
        values = []
        for row in action_table["records"]:
            field = next(f for f in row["fields"] if f["name"] == "logic_id_candidate")
            if field["value"] not in logic_ids:
                raise ValueError("候选Logic数值未命中对应表ID，不能声称全表对应")
            values.append({"id": row["id"], "row_offset": row["offset"], "field_offset": row["offset"] + field["offset_in_row"], "value": field["value"]})
        links.append({"source_table": action_table["name"], "target_table": logic_table["name"], "matched_rows": len(values), "total_rows": len(values), "distinct_target_ids": len({v["value"] for v in values}), "target_row_count": len(logic_ids), "rows": values, "meaning": "原始u32数值与同文件Logic表ID完全对应，未恢复消费者/原字段名"})
    write_json(OUTPUT / (name + "-records.json"), output)
    return links


def parse_ddbl(data, expected_name):
    reader = Reader(data)
    if reader.take(4) != b"DDBL" or reader.u32() != 1:
        raise ValueError("未匹配已验证的 DDBL v1")
    name = reader.text()
    if name != expected_name:
        raise ValueError("容器名称与外层 TextAsset 名称不一致")
    count = reader.u32()
    if not 1 <= count <= 128:
        raise ValueError("子表数量超出有界范围")
    directory = [{"offset": reader.u32(), "name": reader.text()} for _ in range(count)]
    nonzero = [item for item in directory if item["offset"] != 0]
    if not nonzero or nonzero[0]["offset"] != reader.pos:
        raise ValueError("目录尾未与第一子表精确衔接")
    if len({item["name"] for item in directory}) != count:
        raise ValueError("子表名称重复")
    result = {"name": name, "magic": "DDBL", "version": 1, "header_bytes": reader.pos, "bytes": len(data), "sha256": sha(data), "tables": []}
    for item in directory:
        if item["offset"] == 0:
            # 对照 HitDamage 出现零偏移项；只记录无指向，不虚构空行块内容。
            result["tables"].append({"name": item["name"], "offset": 0, "status": "zero_offset_no_payload", "row_count": None, "rows": []})
            continue
        index = nonzero.index(item)
        end = nonzero[index + 1]["offset"] if index + 1 < len(nonzero) else len(data)
        start = item["offset"]
        if not start < end <= len(data):
            raise ValueError("子表顺序或边界不成立")
        section = Reader(data, start, end)
        row_count, index_bytes = section.u32(), section.u32()
        if row_count > 200000 or index_bytes != row_count * 8:
            raise ValueError("行索引数量与字节数不一致")
        rows = [{"id": section.u32(), "bytes": section.u32()} for _ in range(row_count)]
        if len({row["id"] for row in rows}) != row_count:
            raise ValueError("当前子表存在重复行 ID")
        payload_start = section.pos
        if payload_start + sum(row["bytes"] for row in rows) != end:
            raise ValueError("行长度总和未精确抵达下一子表/文件尾")
        for row in rows:
            row["offset"] = section.pos
            value = section.take(row["bytes"])
            if len(value) < 4 or struct.unpack_from("<I", value)[0] != row["id"]:
                raise ValueError("行载荷重复 ID 与索引 ID 不符")
            row["sha256"] = sha(value)
            row["head32"] = value[:32].hex()
            # 此字段仅在全部行都通过 UTF-16/边界验证的具体子表启用；不赋业务字段名。
            if item["name"] in {"BattleAction_Action", "BattleAction_ActionGroup"}:
                named = Reader(value, 4)
                row["utf16_after_id"] = named.text()
                row["after_text_offset_in_row"] = named.pos
        if section.pos != end:
            raise ValueError("子表未完整消费")
        result["tables"].append({
            "name": item["name"], "offset": start, "end_exclusive": end,
            "row_count": row_count, "index_bytes": index_bytes, "payload_offset": payload_start,
            "row_length_sum": end - payload_start, "all_row_ids_match": True, "exact_end": True,
            "row_length_histogram": dict(sorted(Counter(row["bytes"] for row in rows).items())), "rows": rows,
        })
    result["exact_file_consumption"] = True
    result["total_rows"] = sum(t["row_count"] or 0 for t in result["tables"])
    return result


def extract_holdouts(directory_only):
    """使用先前已验证的同一 CAB；仅点名两份对照，禁止整包导出。"""
    if sha(CAB.read_bytes()) != CAB_SHA:
        raise ValueError("源 CAB 指纹变化")
    sys.path.insert(0, str(ROOT / "tools/game-research/python"))
    import UnityPy
    env = UnityPy.load(str(CAB))
    selected = []
    for logical, pointer in env.container.items():
        if Path(logical).stem not in HOLDOUTS:
            continue
        obj = pointer.deref()
        if obj.type.name != "TextAsset" or obj.byte_size > MAX_PAYLOAD:
            raise ValueError("对照不是有界 TextAsset")
        entry = {"logical_path": logical, "path_id": str(obj.path_id), "cab_offset": obj.byte_start, "object_bytes": obj.byte_size, "cab_sha256": CAB_SHA}
        if not directory_only:
            raw = obj.get_raw_data()
            name_size = struct.unpack_from("<I", raw)[0]
            name = raw[4:4 + name_size].decode("utf-8")
            if name.lower() != Path(logical).stem or not name.isascii() or not name.isalnum():
                raise ValueError("对照资源名称与目录不一致")
            size_position = (4 + name_size + 3) // 4 * 4
            size = struct.unpack_from("<I", raw, size_position)[0]
            start, end = size_position + 4, size_position + 4 + size
            if end > len(raw) or (end + 3) // 4 * 4 != len(raw) or any(raw[end:]):
                raise ValueError("对照 TextAsset 边界/填充错误")
            payload = raw[start:end]
            output = OUTPUT / "raw" / (name + ".bytes")
            output.write_bytes(payload)
            entry.update({"name": name, "bytes": size, "sha256": sha(payload), "export": str(output.relative_to(ROOT)), "payload_cab_offset": hex(obj.byte_start + start)})
        selected.append(entry)
    if len(selected) != len(HOLDOUTS):
        raise ValueError("未唯一匹配两份对照")
    return selected


def validate_existing():
    """只验证既有解码副本及内存反例；不重解包、不写入任何游戏文件。"""
    summary = json.loads((OUTPUT / "format-summary.json").read_text(encoding="utf-8"))
    result = {
        "created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "python_executable": sys.executable, "python_version": sys.version,
        "parser_sha256": sha(Path(__file__).read_bytes()),
        "scope": "既有decoded副本的基线/内存损坏反例；没有解包或执行游戏代码",
        "cases": [], "field_spot_checks": [],
    }
    decoded, parsed = {}, {}
    for target in summary["targets"]:
        name = target["name"]
        data = (OUTPUT / "decoded" / (name + ".ddbl")).read_bytes()
        if sha(data) != target["decoded_sha256"]:
            raise ValueError("验证输入指纹与已固定结果不一致")
        decoded[name], parsed[name] = data, parse_ddbl(data, name)
        result["cases"].append({"case": "baseline_" + name, "expected": "accept", "passed": True, "sha256": sha(data), "rows": parsed[name]["total_rows"]})

    def reject(label, operation, mutation):
        try:
            operation()
        except (ValueError, UnicodeDecodeError) as error:
            result["cases"].append({"case": label, "expected": "reject", "passed": True, "mutation": mutation, "error_type": type(error).__name__, "reason": str(error)})
        else:
            raise AssertionError(f"损坏样本被接受：{label}")

    def replaced(data, offset, value):
        changed = bytearray(data)
        changed[offset:offset + 4] = struct.pack("<I", value)
        return bytes(changed)

    battle = decoded["BattleAction"]
    first_table = parsed["BattleAction"]["tables"][0]
    first_row = first_table["rows"][0]
    reject("container_truncated", lambda: parse_ddbl(battle[:-1], "BattleAction"), "删除完整文件最后1字节")
    reject("container_trailing_byte", lambda: parse_ddbl(battle + b"\0", "BattleAction"), "文件末尾追加1个零字节")
    reject("name_length_over_bound", lambda: parse_ddbl(replaced(battle, 8, 0xFFFFFFFF), "BattleAction"), "名称长度字段设置为0xFFFFFFFF")
    reject("row_count_over_bound", lambda: parse_ddbl(replaced(battle, first_table["offset"], 200001), "BattleAction"), "行数设置为200001")
    reject("index_size_mismatch", lambda: parse_ddbl(replaced(battle, first_table["offset"] + 4, first_table["index_bytes"] + 1), "BattleAction"), "index_bytes比row_count*8多1")
    reject("duplicate_index_id", lambda: parse_ddbl(replaced(battle, first_table["offset"] + 16, first_row["id"]), "BattleAction"), "第二个索引ID替换为第一个ID")
    reject("payload_id_mismatch", lambda: parse_ddbl(replaced(battle, first_row["offset"], first_row["id"] + 1), "BattleAction"), "首行载荷ID加1，索引不变")

    sample = next(r for r in first_table["rows"] if r["id"] == 3603790)
    row = battle[sample["offset"]:sample["offset"] + sample["bytes"]]
    fields = parse_record(row, "BattleAction_Action")["fields"]
    vector = next(f for f in fields if f["name"] == "word_vector0")
    reject("record_truncated", lambda: parse_record(row[:-1], "BattleAction_Action"), "3603790行删除最后1字节")
    reject("record_trailing_byte", lambda: parse_record(row + b"\0", "BattleAction_Action"), "3603790行尾追加零字节")
    reject("vector_length_over_bound", lambda: parse_record(replaced(row, vector["offset_in_row"] + 1, 0xFFFFFFFF), "BattleAction_Action"), "可空数组count改为0xFFFFFFFF")
    invalid_flag = bytearray(row)
    invalid_flag[vector["offset_in_row"]] = 2
    reject("nullable_flag_invalid", lambda: parse_record(bytes(invalid_flag), "BattleAction_Action"), "可空数组flag由1改成2")

    # 零偏移是当前样本的真实目录变体；有效变体应通过，破坏覆盖关系则必须失败。
    hit_damage = decoded["HitDamage"]
    zeros = [t["name"] for t in parsed["HitDamage"]["tables"] if t["offset"] == 0]
    if zeros != ["HitDamage_DamageTempProp", "HitDamage_EndureLevelDefence"]:
        raise AssertionError("零偏移变体与已固定样本不符")
    result["cases"].append({"case": "zero_offset_existing_variant", "expected": "accept", "passed": True, "tables": zeros})
    header = Reader(hit_damage, 8)
    header.text()
    header.u32()
    first_offset_position = header.pos
    reject("zero_offset_removes_real_payload", lambda: parse_ddbl(replaced(hit_damage, first_offset_position, 0), "HitDamage"), "有载荷的第一目录offset改成0，制造未覆盖字节")

    # 结构验证不具备语义校验能力：合法宽度数值变更应保持可解析，避免夸大检测边界。
    scalar = next(f for f in fields if f["name"] == "word0")
    changed = replaced(row, scalar["offset_in_row"], 2)
    parse_record(changed, "BattleAction_Action")
    result["cases"].append({"case": "valid_scalar_change_control", "expected": "accept", "passed": True, "mutation": "word0由1改为2；结构不变但行hash变化", "sha256_changed": sha(changed) != sha(row), "limit": "不证明业务值合法；固定文件hash负责发现内容变更，语法本身不拒绝全部改值"})

    for row_id, expected_vector in [(3603790, 14), (3603800, 1)]:
        item = next(r for r in first_table["rows"] if r["id"] == row_id)
        raw = battle[item["offset"]:item["offset"] + item["bytes"]]
        parsed_fields = parse_record(raw, "BattleAction_Action")["fields"]
        checks = []
        for name, expected in [("logic_id_candidate", 3631368), ("word0", 1)]:
            value = next(f for f in parsed_fields if f["name"] == name)
            offset = item["offset"] + value["offset_in_row"]
            actual = struct.unpack_from("<I", battle, offset)[0]
            if value["bytes"] != 4 or actual != expected or value["value"] != actual:
                raise AssertionError("字段偏移抽查与原字节不一致")
            checks.append({"field": name, "decoded_offset": hex(offset), "raw_bytes": battle[offset:offset + 4].hex(" "), "u32_value": actual})
        value = next(f for f in parsed_fields if f["name"] == "word_vector0")
        offset = item["offset"] + value["offset_in_row"]
        actual = battle[offset:offset + value["bytes"]]
        expected = b"\1" + struct.pack("<II", 1, expected_vector)
        if actual != expected or value["value"] != [expected_vector]:
            raise AssertionError("数组字段抽查与原字节不一致")
        checks.append({"field": "word_vector0", "decoded_offset": hex(offset), "raw_bytes": actual.hex(" "), "flag": 1, "count": 1, "word_values": [expected_vector]})
        result["field_spot_checks"].append({"row_id": row_id, "row_offset": hex(item["offset"]), "row_sha256": sha(raw), "fields": checks, "passed": True})
    result["passed"] = True
    result["case_count"] = len(result["cases"])
    result["rejection_cases"] = sum(c["expected"] == "reject" for c in result["cases"])
    write_json(OUTPUT / "validation.json", result)
    print(json.dumps({"passed": True, "cases": result["case_count"], "rejection_cases": result["rejection_cases"], "field_spot_checks": len(result["field_spot_checks"]), "python": sys.version.split()[0], "output": str(OUTPUT / "validation.json")}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--holdout-directory", action="store_true", help="仅列出两个点名对照的对象大小/位置")
    parser.add_argument("--include-holdouts", action="store_true", help="用三表固定的常量解两份独立对照；不从对照重新拟合")
    parser.add_argument("--validate-existing", action="store_true", help="只对既有decoded副本集中做损坏反例与偏移抽查")
    args = parser.parse_args()
    for folder in [OUTPUT, OUTPUT / "raw", OUTPUT / "decoded"]:
        folder.mkdir(parents=True, exist_ok=True)
    if args.validate_existing:
        validate_existing()
        return
    if args.holdout_directory:
        entries = extract_holdouts(True)
        write_json(OUTPUT / "holdout-directory.json", entries)
        print(json.dumps(entries, ensure_ascii=False))
        return
    targets = json.loads((COMBAT / "target-xls.json").read_text(encoding="utf-8"))
    candidates, raw = [], {}
    row_links = []
    for target in targets:
        source = (ROOT / target["export"]).resolve()
        if not source.is_relative_to(COMBAT.resolve()):
            raise ValueError("原始载荷不在已授权派生目录")
        data = source.read_bytes()
        if len(data) != target["bytes"] or len(data) > MAX_PAYLOAD or sha(data) != target["sha256"]:
            raise ValueError("原始载荷指纹或大小不符")
        salt, period = recover_candidate(data, target["name"])
        candidates.append({"name": target["name"], "period": period, "salt": salt, "salt_sha256": sha(salt)})
        raw[target["name"]] = data
        (OUTPUT / "raw" / (target["name"] + ".bytes")).write_bytes(data)
    if len({item["salt"] for item in candidates}) != 1:
        raise ValueError("三份独立候选的共享常量不一致，不能继续")
    salt = candidates[0]["salt"]
    (OUTPUT / "shared-mask-constant.bin").write_bytes(salt)
    if args.include_holdouts:
        holdouts = extract_holdouts(False)
        for target in holdouts:
            raw[target["name"]] = (ROOT / target["export"]).read_bytes()
        targets += holdouts
    summary = {"format_scope": "仅当前固定版本的有界样本，未恢复原始reader方法", "shared_constant_bytes": len(salt), "shared_constant_sha256": sha(salt), "candidate_method": "按期望周期每列众数提出零字节候选；三份独立候选一致后冻结；对照不参与拟合", "source_cab": str(CAB.relative_to(ROOT)), "source_cab_sha256": CAB_SHA, "targets": []}
    for target in targets:
        name, data = target["name"], raw[target["name"]]
        decoded, key = decode(data, name, salt)
        result = parse_ddbl(decoded, name)
        output = OUTPUT / "decoded" / (name + ".ddbl")
        output.write_bytes(decoded)
        write_json(OUTPUT / (name + "-index.json"), result)
        if name in {"BattleAction", "ComboConfig", "HitAction", "BattleConditionDefines"}:
            row_links += analyze_records(name, decoded, result)
        summary["targets"].append({"name": name, "source": target, "original_bytes": len(data), "original_sha256": sha(data), "decoded_sha256": sha(decoded), "mask_period": len(key), "holdout": name not in {c["name"] for c in candidates}, "exact_file_consumption": result["exact_file_consumption"], "total_rows": result["total_rows"], "tables": [{k: v for k, v in table.items() if k != "rows"} for table in result["tables"]]})
    summary["total_rows"] = sum(t["total_rows"] for t in summary["targets"])
    summary["row_grammar_exact_count"] = sum(t["total_rows"] for t in summary["targets"] if t["name"] != "HitDamage")
    summary["row_links"] = [{k: v for k, v in item.items() if k != "rows"} for item in row_links]
    write_json(OUTPUT / "row-links.json", row_links)
    selected_ids = {3601464, 3601719, 3602451, 3603790, 3603800, 3605426, 3605427}
    battle_index = json.loads((OUTPUT / "BattleAction-index.json").read_text(encoding="utf-8"))
    battle_data = (OUTPUT / "decoded/BattleAction.ddbl").read_bytes()
    selected_records = []
    for table in battle_index["tables"]:
        for row in table["rows"]:
            if row["id"] not in selected_ids:
                continue
            selected_records.append({**row, "table": table["name"], "decoded_source_sha256": sha(battle_data), "raw_record_hex": battle_data[row["offset"]:row["offset"] + row["bytes"]].hex(" "), "semantic_scope": "真实记录中的UTF-16文本；未恢复该记录消费者或余下字段业务语义"})
    write_json(OUTPUT / "selected-records.json", selected_records)
    write_json(OUTPUT / "format-summary.json", summary)
    print(json.dumps({"output": str(OUTPUT), "constant_sha256": sha(salt), "total_rows": summary["total_rows"], "targets": [{"name": t["name"], "holdout": t["holdout"], "tables": len(t["tables"]), "rows": t["total_rows"], "exact_end": t["exact_file_consumption"]} for t in summary["targets"]]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
