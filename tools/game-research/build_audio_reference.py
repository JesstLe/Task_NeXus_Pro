"""Publish audio evidence from audio_probe.py without executing the native library."""
from pathlib import Path
import hashlib
import json
from network_probe import wire_fields, brief

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "artifacts/game-research/audio"
OUT = ROOT / "docs/performance/reference/entries-audio.json"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def raw(value, label):
    return {"language": "json", "label": label, "sourceKind": "raw_excerpt",
            "content": json.dumps(value, ensure_ascii=False, indent=2)}


def short_ascii_hash(value):
    data = value.encode("ascii")
    if len(data) > 258 or b"\0" in data:
        raise ValueError("Outside reviewed short ASCII scope")
    state = 0x811C9DC5
    for byte in data.lower():
        state = ((state * 0x01000193) & 0xffffffff) ^ byte
    return state


def main():
    report = read(ART / "audio-probe.json")
    configs = {Path(c["path"]).stem: c for c in report["configs"]}
    functions = {f["rva"]: f for f in report["functions"]}
    if not all(c["fully_read"] for c in configs.values()):
        raise ValueError("Incomplete audio configuration read")
    # 仅在导入表明确解析为该 API 时才在文档中命名宽字符转换。
    wide_call = next(i for i in functions["0x76ef0"]["instructions"] if i["rva"] == "0x76f70")
    if wide_call.get("import") != {"dll": "KERNEL32.dll", "symbol": "WideCharToMultiByte"}:
        raise ValueError("Wide-character conversion import is not verified; rerun audio_probe.py")
    entries = []
    bundle = read(ROOT / "artifacts/game-research/combat/a89c86ec6df2a5d1/block-audit.json")

    def config_evidence(names):
        return [{"path": bundle["source"], "sha256": bundle["source_sha256"], "detail": "已核验原压缩包；对象偏移属于派生 CAB。"}] + [
            {"path": report["cab"], "sha256": report["cab_sha256"], "offset": configs[n]["byte_offset"],
             "detail": f"{configs[n]['path']}，pathID={configs[n]['path_id']}，{configs[n]['byte_size']}字节；内嵌类型树严格读完。"} for n in names]

    def asm(rvas):
        return [{"language": "asm", "label": f["export"] + "；原始字节和实际指令", "sourceKind": "disassembly",
            "content": "\n".join(f"RVA {i['rva']} | file {i['file_offset']} | {i['bytes']:<30} {i['mnemonic']} {i['operands']}"
                                   + (f" ; IAT {i['indirect_slot_rva']} {i['import']['dll']}!{i['import']['symbol']}" if i.get("import") else "")
                                   for i in f["instructions"])} for f in [functions[r] for r in rvas]]

    def native_evidence(rvas):
        return [{"path": report["source"], "sha256": report["sha256"], "rva": r,
                 "offset": functions[r]["file_offset"], "detail": f"end_exclusive={functions[r]['end_exclusive']}; {functions[r]['boundary_source']}; snippet SHA256={functions[r]['snippet_sha256']}"} for r in rvas]

    states = configs["statesetsoundconfig"]["tree"]["stateSetSounds"]
    ids = {s["StateSet"] for s in states}
    archive = ROOT / "artifacts/game-research/combat/anim_state_set_archive.bytes"
    data = archive.read_bytes()
    joins = []
    for record in wire_fields(data):
        if record["field"] != 1 or "data" not in record:
            continue
        fields = wire_fields(record["data"], record["value_offset"])
        if any(f["field"] == 1 and f.get("unsigned_varint") in ids for f in fields):
            joins.append([brief(f) for f in fields])
    entries.append({"id": "audio-state-sounds", "title": "StateSetSoundConfig：状态集与声音事件配置", "kind": "type", "module": "声音与反馈", "status": "observed",
        "summary": "内嵌类型树确认两条状态集声音配置及事件名。两项 StateSet 值也与 anim_state_set_archive 中字段1的数值精确吻合；这里只证明整数相等，尚未证明外键、对象身份或状态变化触发播放的消费关系。",
        "code": [raw(states, "完整的2条 stateSetSounds；原始字段和值"), raw(joins, "同数值的 archive 记录；wire 字段编号保留，偏移属于提取后的载荷")],
        "evidence": config_evidence(["statesetsoundconfig"]) + [{"path": str(archive.relative_to(ROOT)), "sha256": hashlib.sha256(data).hexdigest(), "detail": "两个 StateSet 数值出现的位置已记录；尚未证明此表的运行时消费者。"}],
        "relations": [{"label": "动作归档", "target": "combat-target-archives", "note": "已证整数相等；语义键对应与控制流仍待核验。"}, {"label": "原生事件提交", "target": "audio-postevent-chain", "note": "候选下游接口；配置到接口调用边仍未知。"}],
        "unknowns": ["PlayType、ConditionType、TriggerWeaponType、BodyPart 的枚举含义与覆盖优先级未恢复。", "FadeOutTime / VoxelSwitchTickInternal 等字段的消费者与运行单位未核实，不能当攻击或振刀窗口。", "音频播放与命中结果、服务器确认、可见动画的先后关系未知。"],
        "sources": [{"title": "声音链研究记录", "url": "../audio-research.md"}]})

    references = configs["reference_sound_config"]["tree"]["infoList"]
    names = {"拼架刀音效", "护甲破碎", "振刀闪红"}
    selected = [r for r in references if r["ReferenceName"] in names]
    settings = configs["audio_config_pc"]["tree"]
    settings_excerpt = {k: v for k, v in settings.items() if k in {"soundBankMaximumSize", "defaultPoolSize", "engineDefaultPoolSize", "streamMemorySize", "maxNumPools", "defaultFadeOutTime", "pcAudioDevice", "volumeChangeEventName", "volumeChangeRTPCName"}}
    entries.append({"id": "audio-references-redirects", "title": "ReferenceSoundConfig / SoundRedirect：命名、条件与反馈边界", "kind": "asset", "module": "声音与反馈", "status": "observed",
        "summary": "真实参考配置把“拼架刀音效”关联到 gman_all_break_hurt，把“振刀闪红”注明为“新手引导振刀闪红”。这是资源内的引用与说明，不能用音效名称或 UI 提示替代实际振刀判定。",
        "code": [raw(selected, "按真实 ReferenceName 选出的3条完整记录"), raw(configs["soundredirect"]["tree"]["SoundRedirectRules"], "SoundRedirectRules 全部规则；条件枚举解释尚缺"), raw(settings_excerpt, "audio_config_pc 静态设置摘录；不据数值直接调整内存或延迟")],
        "evidence": config_evidence(["reference_sound_config", "soundredirect", "audio_config_pc"]),
        "relations": [{"label": "状态声音配置", "target": "audio-state-sounds", "note": "同一玩法配置 CAB。"}, {"label": "事件名到32位值", "target": "audio-string-id", "note": "原生库可读算法；具体配置是否调用仍需消费者证据。"}],
        "unknowns": ["_1p、_enemy 等后缀的实际选择顺序与条件枚举未取得方法级证据。", "声音事件在运行中是否加载、何时提交、何时从设备发声均未测量。", "UI 新手引导事件不是通用振刀有效窗口或成功判定。"]})

    pseudocode = """# 根据局部指令重建，仅适用于无 NUL、长度 <= 258 的 ASCII 名称。
# 不是原作者源码，不涵盖完整 C/C++ ABI、长字符串或异常处理。
def reconstructed_short_ascii_hash(name):
    data = name.encode('ascii')
    assert len(data) <= 258 and b'\\0' not in data
    h = 0x811C9DC5
    for b in data.lower():
        h = ((h * 0x01000193) & 0xFFFFFFFF) ^ b
    return h
"""
    sample_names = ["gman_saw_attack_charge_idle_02", "move_scuff_long", "gman_all_break_hurt", "ui_system_guide_flash_red"]
    entries.append({"id": "audio-string-id", "title": "GetIDFromString：小写处理与32位事件名哈希核心", "kind": "function", "module": "声音与反馈", "status": "observed",
        "summary": "原生导出和实际指令可读：ASCII A-Z 转小写，初值0x811C9DC5，逐字节先乘0x01000193再异或。宽字符串路径在0x76F70经IAT 0x1F20C8调用WideCharToMultiByte（CodePage=65001、flags=0），然后执行相同哈希核心。CSharp 包装器先调用0x77D70并按AL分支，条件含义未知；AL 非零分支尾跳宽字符版本。",
        "signature": "导出原名及地址已确认；完整原作者源码和游戏调用者未恢复。",
        "code": asm(["0xb020", "0x76de0", "0x76ef0"]) + [{"language": "python", "label": "短 ASCII 哈希核心的静态重建", "sourceKind": "pseudocode", "content": pseudocode}, raw([{ "event_name": n, "computed_u32": short_ascii_hash(n)} for n in sample_names], "按重建公式计算的值；不是执行游戏DLL取得的运行值")],
        "evidence": native_evidence(["0xb020", "0x76de0", "0x76ef0"]),
        "relations": [{"label": "事件提交路径", "target": "audio-postevent-chain", "note": "字符串 PostEvent 到 GetIDFromString 的直接 call 指令已记录。"}],
        "unknowns": ["未确认任一具体战斗事件在运行中实际提交该事件名。", "单条 .pdata 记录可能只覆盖函数片段；这里按已审查直接分支连接5/3个相邻片段，不把第一条 unwind 记录当作完整函数。", "伪代码限短 ASCII 名称；长名称、转换失败、Unicode大小写与内部拷贝异常语义未声称等价。"],
        "researchNotes": ["脚本核验 AkSoundEngine.dll 完整 SHA256 后才使用已审查的片段 RVA；不加载 DLL。", "窄字符路径的拷贝计数为min(strlen+1,259)，缓冲区参数260；宽字符输入上限258个UTF-16单元、输出容量259字节。重建公式仅使用两路径都覆盖的无NUL、至多258字节ASCII，不外推长名称或Unicode行为。"],
        "sources": [{"title": "Microsoft WideCharToMultiByte 参数与返回值", "url": "https://learn.microsoft.com/en-us/windows/win32/api/stringapiset/nf-stringapiset-widechartomultibyte"}]})

    entries.append({"id": "audio-postevent-chain", "title": "PostEvent：CSharp包装器、字符串转ID与共享下游", "kind": "function", "module": "声音与反馈", "status": "observed",
        "summary": "普通音频 DLL 内的短静态链已连接：SWIG_3 调用数值版本0x78DD0，SWIG_7调用宽字符版本0x79110；字符串版本调用对应GetIDFromString，再把EAX放入ECX传到0x78EA0。该共享下游的队列/设备处理尚未恢复。",
        "code": [{"language": "text", "label": "由直接call/jmp指令支持的局部调用边；不是游戏战斗完整调用栈", "sourceKind": "raw_excerpt", "content": "CSharp_PostEvent__SWIG_3 @0xB230\n  call @0xB267 -> numeric PostEvent @0x78DD0\n  call @0x78E63 -> shared helper @0x78EA0\n\nCSharp_PostEvent__SWIG_7 @0xB470\n  call @0xB4A9 -> wide PostEvent @0x79110\n  -> wide GetIDFromString @0x76EF0\n  -> shared helper @0x78EA0\n\nASCII PostEvent @0x79030\n  call @0x79099 -> ASCII GetIDFromString @0x76DE0\n  mov ecx,eax @0x790C4\n  call @0x790C6 -> shared helper @0x78EA0"}] + asm(["0xb230", "0xb470", "0x79030", "0x79110", "0x78dd0"]),
        "evidence": native_evidence(["0xb230", "0xb470", "0x79030", "0x79110", "0x78dd0"]),
        "relations": [{"label": "事件名哈希", "target": "audio-string-id", "note": "已连接原生局部调用边。"}, {"label": "状态配置", "target": "audio-state-sounds", "note": "消费者连接尚缺。"}, {"label": "研究总览", "target": "chain-overview", "note": "此段位于声音反馈支路，不证明战斗判定。"}],
        "unknowns": ["0x77D70检查的完整条件、异常/日志回调及0x78EA0的排队和设备行为没有在本条恢复。", "游戏动作状态何时调用这些包装器、事件触发与命中确认间的时序、音频端到端延迟未知。"]})
    OUT.write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (ART / "state-set-joins.json").write_text(json.dumps(joins, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"entries": len(entries), "state_set_exact_matches": len(joins), "output": str(OUT)}))


if __name__ == "__main__":
    main()
