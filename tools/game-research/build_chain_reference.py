"""Build reference entries from saved, read-only structured evidence and TN source.
Does not load game modules or alter the installed game. Run after structured_probe.py.
"""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/performance/reference"
PROBE = ROOT / "artifacts/game-research/combat-structured/structured-probe.json"

def write(name, entries):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def main():
    probe = json.loads(PROBE.read_text(encoding="utf-8"))
    source = next(f for f in probe["files"] if f["path"].endswith("globalgamemanagers.assets"))
    groups = [
        ("network-rpc-types", "Lhyh RPC 客户端类型定位", ["LhyhRpcHandler", "LhyhRPCClient", "LhyhRPCUtility", "LhyhRPCProtocols", "LhyhAllRpcProtocols.Release", "LhyhAllRpcProtocols.Development", "LhyhRPCServer"]),
        ("network-server-hit-types", "DynamicServerHit 类型定位", ["DynamicServerHitAgent", "DynamicServerHitManager", "DynamicServerHitConfigAll", "ReaderDynamicServerHitConfigArchive", "GenBindingDynamicServerHitConfigArchive", "Gen_DynamicServerHitAgentPropDefine"]),
        ("network-frame-sync-collider", "FrameSyncPhysicsColliderProperty 类型定位", ["FrameSyncPhysicsColliderProperty"]),
    ]
    entries = []
    for entry_id, title, names in groups:
        objects = [o for o in source["objects"] if o["type"] == "MonoScript" and o.get("m_Name") in names]
        records = [{"pathID": o["path_id"], "byteOffset": hex(o["byte_start"]), "byteSize": o["byte_size"],
                    "m_ClassName": o["script"]["m_ClassName"], "m_Namespace": o["script"]["m_Namespace"],
                    "m_AssemblyName": o["script"]["m_AssemblyName"]} for o in objects]
        entries.append({"id":entry_id,"title":title,"kind":"type_locator","module":"网络与命中","status":"observed",
            "summary":"直接证据仅为客户端 Unity MonoScript 元数据中的类型身份和定位。字段记录不包含方法体，也不证明服务器部署、RPC 调用顺序或命中权威。",
            "code":[{"language":"json","label":"结构化元数据摘录；不是方法源码","sourceKind":"raw_excerpt","content":json.dumps(records,ensure_ascii=False,indent=2)}],
            "relations":[{"label":"所属研究链路","target":"chain-overview","note":"在研究路线中属于网络/碰撞定位；实际调用边未恢复。"}],
            "evidence":[{"path":source["path"],"sha256":source["sha256"],"detail":"对象 classID=115，完整解析 MonoScript 标准字段；上列 offset 是序列化文件字节偏移，不是 PE RVA 或函数地址。"},
                        {"path":"artifacts/game-research/combat-structured/structured-probe.json","sha256":hashlib.sha256(PROBE.read_bytes()).hexdigest(),"detail":"本次已保存索引快照；重跑提取会产生新快照 hash，原游戏指纹另列。"}],
            "unknowns":["函数签名、方法体、调用者与被调者尚未恢复。","Server 命名可能用于客户端代理/模拟或开发构建；不能单凭名字认定服务端规则。","命中结果的最终权威、补偿/回滚算法、判定 tick 与网络时序未知。"],
            "researchNotes":["优先沿同名配置 Archive、序列化 m_Script/PPtr 和具体消费者定位；同名 Reader 可能有多个 pathID，保留全部，不自行去重成一个函数。","恢复代码后才确认客户端预判、命中上报及服务器确认关系；本阶段未抓取网络流量或发起游戏请求。"],
            "sources":[{"title":"全链路目标与进度","url":"../research-goal.md"}]})
    write("entries-network.json", entries)

    write("entries-chain.json", [{
        "id":"chain-overview","title":"全链路研究地图与证据边界","kind":"research_map","module":"研究总览","status":"inferred",
        "summary":"以下是组织研究的链路框架，不是已恢复的完整函数调用栈。已确认的数据引用与尚未连接的执行边分别记录。",
        "code":[{"language":"text","label":"研究路线；箭头表示待验证的链路目标","sourceKind":"example","content":"输入设备 / 采样\n  → InputConfig / DeviceInputConfig（已有序列化字段与绑定）\n  → CrossStateInputCacheConfig（已有缓存配置，消费者与单位待核）\n  → ActionBreakQueueConfig / ComboGraph（动作切换与输入门槛研究）\n  → 攻击 / 闪避 / 振刀（状态、取消、前摇/有效段/后摇待连接）\n  → 碰撞 / 命中 / DynamicServerHit（类型已定位，规则未恢复）\n  → RPC / 同步 / 确认（客户端类型已定位，网络与服务器链未证实）\n  → 动画 / 音效 / 渲染反馈（样本与配置分别取证）"}],
        "relations":[{"label":"输入配置","target":"combat-input-config","note":"直接结构化证据。"},{"label":"原生输入调查","target":"input-native-scope","note":"Unity 导入与 SDL 局部函数；尚未连接实际游戏采样者。"},{"label":"动作打断队列","target":"combat-action-break-queue","note":"配置值已确认；执行分支另核。"},{"label":"跨状态缓存","target":"combat-cross-state-input-cache","note":"配置值与运行单位区分。"},{"label":"DDBL 动作记录","target":"xls-action-records","note":"已解出的真实行 ID、文本与原字节；不是执行函数。"},{"label":"字段定义调查","target":"schema-search-scope","note":"wire 结构与 schema 定义区分。"},{"label":"网络/命中类型","target":"network-server-hit-types","note":"类型定位，不是方法调用证明。"},{"label":"RPC 类型","target":"network-rpc-types","note":"无运行流量证据。"},{"label":"动画样本","target":"combat-animation-samples","note":"动画时长不等于战斗窗口。"},{"label":"状态音效数据关联","target":"audio-state-sounds","note":"配置 StateSet 与归档编号等值；运行时消费者待恢复。"},{"label":"音效 PostEvent 局部链","target":"audio-postevent-chain","note":"实际反汇编；尚未贯通玩法调用者和最终音频设备。"},{"label":"Reflex 原生接口","target":"reflex-set-sleep-mode","note":"实际反汇编证据，属于渲染/延迟接口。"}],
        "unknowns":["主保护 DLL 的游戏方法体及非标准 IL2CPP metadata 映射尚未完整恢复。","序列化字段的实际消费者、运行时覆盖与武器/姿态/环境分支需要继续连接。","任何单个数值都不足以证明有效振刀窗口、无敌窗口或服务器最终判定。"],
        "researchNotes":["优先用同一版本 hash 固定输入，按 AppRes → 容器 → CAB → 对象 → 字段 → 引用 → 消费者推进。","来源标记 disassembly=实际指令，pseudocode=根据证据重建，raw_excerpt=原始数据摘录，project_source=我们的可复现分析代码。"],
        "sources":[{"title":"当前研究目标与进度","url":"../research-goal.md"},{"title":"扩展表、命中与碰撞数据链","url":"../battle-catalog.md"},{"title":"动作 ID 跨归档定位结果","url":"../action-links.md"},{"title":"初始离线反汇编报告","url":"../reverse-engineering-report.html"}]
    },{
        "id":"chain-timing-contract","title":"判定窗口：时间单位与运行条件核验约定","kind":"methodology","module":"研究总览","status":"unknown",
        "summary":"实际窗口必须同时确定时间来源、单位、开始/结束条件、状态、倍率与覆盖优先级。配置里出现 60、0.2 或 0.6 不能直接换算为游戏判定窗口。",
        "code":[{"language":"text","label":"后续每个窗口条目的必要证据字段","sourceKind":"example","content":"window_kind: 攻击有效段 / 无敌 / 振刀 / 缓存 / 取消 / ...\nclock_source: 实际更新器 / delta / tick / normalizedTime\nunit: 由消费者或序列化定义证明的单位\nstart_condition: 进入状态 / 输入边沿 / 动画事件 / 其他条件\nend_condition: 比较符与边界是否包含\ncontext: 武器、姿态、蓄力等级、空地、客户端或服务器\noverrides: 技能 / 状态 / 网络校正 / 运行时倍率\nevidence: 代码位置 + 数据引用 + 版本 hash\nverification: 静态证实 / 动态验证 / 未核验"}],
        "relations":[{"label":"当前窗口证据缺口","target":"combat-window-evidence-gap","note":"汇总已确认字段与尚未恢复的消费者。"}],
        "unknowns":["当前尚未完整恢复任一通用攻击/闪避/振刀有效窗口的代码链；不把动画播放范围、输入缓存寿命和命中有效段混为同一概念。"],
        "researchNotes":["即便 Unity TimeManager 给出项目 fixedDeltaTime，也需证明目标战斗代码使用该更新循环；渲染帧率不能自动替代逻辑 tick。","后续若获得函数体，保留原始比较符、浮点类型、边界、异常路径和调用上下文。"]
    }])
    print(json.dumps({"network_entries":len(entries),"chain_entries":2,"output":str(OUT)}, ensure_ascii=False))

if __name__ == "__main__":
    main()
