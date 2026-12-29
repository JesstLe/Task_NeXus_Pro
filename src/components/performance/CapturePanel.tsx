import React, { useCallback, useEffect, useRef, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { open } from '@tauri-apps/plugin-dialog';
import { BarChart3, ChevronDown, FileInput, FolderOpen, GitCompare, Loader2, Play, RefreshCw, Square } from 'lucide-react';
import { BenchmarkRecord, CaptureCollectionMode, CaptureStatus, ComparisonReport, SessionPreset } from '../../types/performance';
import { errorText, MessageList, Notice, numberText } from './shared';

interface Props {
    pid: number | null;
    sessionPreset: SessionPreset | null;
    gameConfigPath: string | null;
    sessionReady: boolean;
    onBusyChange: (busy: boolean) => void;
}

const activeStates = new Set(['preparing', 'warming_up', 'capturing', 'analyzing', 'cancelling']);
const phaseNames: Record<CaptureStatus['state'], string> = {
    idle: '未采集', preparing: '准备采集', warming_up: '预热中', capturing: '采集中',
    analyzing: '分析中', cancelling: '正在取消', cancelled: '已取消', completed: '采集完成', failed: '采集失败',
};

function percentChange(value: number | null | undefined) {
    if (typeof value !== 'number' || !Number.isFinite(value)) return '未记录';
    return `${value > 0 ? '+' : ''}${numberText(value)}%`;
}

export default function CapturePanel({ pid, sessionPreset, gameConfigPath, sessionReady, onBusyChange }: Props) {
    const [capture, setCapture] = useState<CaptureStatus | null>(null);
    const [records, setRecords] = useState<BenchmarkRecord[]>([]);
    const [selectedId, setSelectedId] = useState<string | null>(null);
    const [label, setLabel] = useState('基线 1');
    const [scenario, setScenario] = useState('');
    const [duration, setDuration] = useState(60);
    const [warmup, setWarmup] = useState(10);
    const [collectionMode, setCollectionMode] = useState<CaptureCollectionMode>('application');
    const [toolPath, setToolPath] = useState('');
    const [evidencePath, setEvidencePath] = useState('');
    const [busy, setBusy] = useState<'start' | 'cancel' | 'import' | 'compare' | null>(null);
    const [error, setError] = useState<string | null>(null);
    const [statusError, setStatusError] = useState<string | null>(null);
    const [recordsError, setRecordsError] = useState<string | null>(null);
    const [baselineIds, setBaselineIds] = useState<string[]>([]);
    const [candidateIds, setCandidateIds] = useState<string[]>([]);
    const [report, setReport] = useState<ComparisonReport | null>(null);
    const mounted = useRef(true);
    const polling = useRef(false);
    const previousBenchmark = useRef<string | null>(null);
    const captureVersion = useRef(0);
    const recordsVersion = useRef(0);
    const operationInFlight = useRef(false);
    const capturing = !!capture && activeStates.has(capture.state);
    const captureUnknown = capture === null;

    const refreshRecords = useCallback(async () => {
        const version = ++recordsVersion.current;
        try {
            const next = await invoke<BenchmarkRecord[]>('tn_list_benchmarks');
            if (!mounted.current || version !== recordsVersion.current) return;
            next.sort((a, b) => b.created_at.localeCompare(a.created_at));
            setRecords(next);
            setRecordsError(null);
            setSelectedId(current => next.some(record => record.id === current) ? current : next[0]?.id ?? null);
        } catch (e) { if (mounted.current && version === recordsVersion.current) setRecordsError(errorText(e)); }
    }, []);

    const refreshCapture = useCallback(async () => {
        if (polling.current) return;
        polling.current = true;
        const version = captureVersion.current;
        try {
            const next = await invoke<CaptureStatus>('tn_capture_status');
            if (!mounted.current || version !== captureVersion.current) return;
            setCapture(next);
            setStatusError(null);
            if (next.benchmark_id && previousBenchmark.current !== next.benchmark_id) {
                previousBenchmark.current = next.benchmark_id;
                await refreshRecords();
                if (mounted.current) setSelectedId(next.benchmark_id);
            }
        } catch (e) { if (mounted.current && version === captureVersion.current) setStatusError(errorText(e)); }
        finally { polling.current = false; }
    }, [refreshRecords]);

    useEffect(() => {
        mounted.current = true;
        void refreshRecords();
        void refreshCapture();
        const timer = window.setInterval(() => { void refreshCapture(); }, 1000);
        return () => { mounted.current = false; window.clearInterval(timer); };
    }, [refreshCapture, refreshRecords]);
    useEffect(() => { onBusyChange(capturing || !!busy || !!statusError || captureUnknown); }, [capturing, busy, statusError, captureUnknown, onBusyChange]);
    useEffect(() => {
        if (sessionPreset) setLabel(sessionPreset === 'baseline' ? '基线 1' : '候选 1');
    }, [sessionPreset]);

    const chooseTool = async () => {
        try {
            const path = await open({ title: '选择 PresentMon', multiple: false, filters: [{ name: 'PresentMon', extensions: ['exe'] }] });
            if (typeof path === 'string') setToolPath(path);
        } catch (e) { setError(errorText(e)); }
    };

    const chooseEvidence = async () => {
        try {
            const path = await open({ title: '选择场景证明文件', multiple: false });
            if (typeof path === 'string') setEvidencePath(path);
        } catch (e) { setError(errorText(e)); }
    };

    const validateCaptureFields = () => {
        if (!label.trim()) { setError('填写采集名称。'); return false; }
        if (!scenario.trim()) { setError('填写可重复的测试场景，例如同一段回放和起止位置。'); return false; }
        return true;
    };

    const startCapture = async () => {
        if (!pid || !sessionReady || capturing || statusError || !capture || operationInFlight.current) return;
        setError(null);
        if (!validateCaptureFields()) return;
        if (!Number.isInteger(duration) || duration < 30 || duration > 180 || !Number.isInteger(warmup) || warmup < 0 || warmup > 30) {
            setError('采集时长为 30–180 秒，预热为 0–30 秒。');
            return;
        }
        operationInFlight.current = true;
        captureVersion.current += 1;
        setBusy('start');
        try {
            const next = await invoke<CaptureStatus>('tn_start_capture', { request: {
                pid, duration_seconds: duration, warmup_seconds: warmup, collection_mode: collectionMode,
                label: label.trim(), scenario: scenario.trim(),
                ...(toolPath.trim() ? { tool_path: toolPath.trim() } : {}),
                ...(gameConfigPath ? { game_config_path: gameConfigPath } : {}),
                ...(evidencePath.trim() ? { scenario_evidence_path: evidencePath.trim() } : {}),
            } });
            captureVersion.current += 1;
            setCapture(next);
            setStatusError(null);
        } catch (e) {
            captureVersion.current += 1;
            setError(errorText(e));
            setStatusError('采集操作未确认，等待重新读取状态。');
            await refreshCapture();
        }
        finally { operationInFlight.current = false; setBusy(null); }
    };

    const cancelCapture = async () => {
        if (!capturing || capture?.state === 'cancelling' || operationInFlight.current) return;
        operationInFlight.current = true;
        captureVersion.current += 1;
        setBusy('cancel');
        setError(null);
        try {
            const next = await invoke<CaptureStatus>('tn_cancel_capture');
            captureVersion.current += 1;
            setCapture(next);
            setStatusError(null);
        } catch (e) {
            captureVersion.current += 1;
            setError(errorText(e));
            setStatusError('采集操作未确认，等待重新读取状态。');
            await refreshCapture();
        }
        finally { operationInFlight.current = false; setBusy(null); }
    };

    const importCsv = async () => {
        if (capturing || operationInFlight.current) return;
        setError(null);
        if (!validateCaptureFields()) return;
        operationInFlight.current = true;
        setBusy('import');
        try {
            const path = await open({ title: '导入 PresentMon CSV', multiple: false, filters: [{ name: 'PresentMon CSV', extensions: ['csv'] }] });
            if (typeof path !== 'string') return;
            const record = await invoke<BenchmarkRecord>('tn_import_capture', { path, label: label.trim(), scenario: scenario.trim() });
            await refreshRecords();
            setSelectedId(record.id);
            if (record.status === 'failed') setError(record.error || 'CSV 无法用于分析，失败记录已保留。');
        } catch (e) { setError(errorText(e)); }
        finally { operationInFlight.current = false; setBusy(null); }
    };

    const selectRole = (id: string, role: string) => {
        setBaselineIds(current => role === 'baseline' ? current.includes(id) ? current : [...current, id] : current.filter(value => value !== id));
        setCandidateIds(current => role === 'candidate' ? current.includes(id) ? current : [...current, id] : current.filter(value => value !== id));
        setReport(null);
    };

    const compare = async () => {
        if (!baselineIds.length || baselineIds.length !== candidateIds.length || capturing || operationInFlight.current) return;
        operationInFlight.current = true;
        setBusy('compare');
        setError(null);
        setReport(null);
        try { setReport(await invoke<ComparisonReport>('tn_compare_benchmarks', { baselineIds, candidateIds })); }
        catch (e) { setError(errorText(e)); }
        finally { operationInFlight.current = false; setBusy(null); }
    };

    const selected = records.find(record => record.id === selectedId);
    const analysis = selected?.analysis;
    const stats = analysis?.stats;
    const roleName = (id: string) => baselineIds.includes(id) ? `基线 ${baselineIds.indexOf(id) + 1}` : candidateIds.includes(id) ? `候选 ${candidateIds.indexOf(id) + 1}` : '不参与';

    return <section className="tn-panel tn-capture-panel" aria-labelledby="capture-title">
        <div className="tn-panel-heading"><div className="tn-heading-icon"><BarChart3 size={18} /><h2 id="capture-title">采集与对比</h2></div><span className={`tn-badge ${capturing ? 'tn-badge-blue' : capture?.state === 'failed' ? 'tn-badge-amber' : 'tn-badge-neutral'}`}>{capture ? phaseNames[capture.state] : '读取状态中'}</span></div>
        <div className="tn-capture-form">
            <label className="tn-field"><span>采集名称</span><input value={label} disabled={capturing || !!busy} onChange={event => setLabel(event.target.value)} placeholder="基线 1" maxLength={100} /></label>
            <label className="tn-field"><span>时长 / 秒</span><input type="number" min={30} max={180} value={duration} disabled={capturing || !!busy} onChange={event => setDuration(Number(event.target.value))} /></label>
            <label className="tn-field"><span>预热 / 秒</span><input type="number" min={0} max={30} value={warmup} disabled={capturing || !!busy} onChange={event => setWarmup(Number(event.target.value))} /></label>
            <label className="tn-field tn-scenario-field"><span>测试场景</span><input value={scenario} disabled={capturing || !!busy} onChange={event => setScenario(event.target.value)} placeholder="同一段回放、相同起止位置与视角" maxLength={500} /></label>
        </div>
        <div className="tn-collection-mode">
            <label className="tn-field"><span>采集模式</span><select value={collectionMode} disabled={capturing || !!busy} onChange={event => setCollectionMode(event.target.value as CaptureCollectionMode)}><option value="full">完整呈现跟踪</option><option value="application">仅应用帧（兼容模式）</option></select></label>
            {collectionMode === 'application' && <p className="tn-inline-note">不含显示和 GPU 数据</p>}
        </div>
        <div className="tn-actions">
            <button className="tn-button tn-button-primary" disabled={!sessionReady || !pid || capturing || !!busy || !capture || !!statusError} onClick={startCapture}>{busy === 'start' || capturing ? <Loader2 size={15} className="tn-spin" /> : <Play size={15} />}{capturing ? phaseNames[capture!.state] : '开始采集'}</button>
            {capturing ? <button className="tn-button tn-button-restore" disabled={!!busy || capture?.state === 'cancelling'} onClick={cancelCapture}>{busy === 'cancel' || capture?.state === 'cancelling' ? <Loader2 size={15} className="tn-spin" /> : <Square size={14} />}{capture?.state === 'cancelling' ? '等待采集退出' : '取消采集'}</button> : <button className="tn-button tn-button-quiet" disabled={!!busy} onClick={importCsv}>{busy === 'import' ? <Loader2 size={15} className="tn-spin" /> : <FileInput size={15} />}导入 CSV</button>}
            {capturing && capture?.state !== 'cancelling' && <span className="tn-capture-time">剩余 {Math.max(0, Math.ceil(capture?.remaining_seconds || 0))} 秒</span>}
        </div>
        {!sessionReady && !capturing && <p className="tn-inline-note">先开始测试会话，再采集；已有 CSV 可直接导入。</p>}
        {statusError && <Notice tone="error">采集状态读取失败：{statusError}</Notice>}
        {error && <Notice tone="error">{error}</Notice>}
        {capture?.error && <Notice tone={capture.state === 'cancelled' ? 'warning' : 'error'}>{capture.error}</Notice>}
        <details className="tn-details tn-capture-options"><summary><span>采集工具与场景证明</span><ChevronDown size={14} /></summary><div className="tn-path-row"><label className="tn-field tn-grow"><span>PresentMon 路径</span><input value={toolPath} disabled={capturing || !!busy} onChange={event => setToolPath(event.target.value)} placeholder="自动查找，或选择已安装的 PresentMon.exe" /></label><button className="tn-button tn-button-quiet" disabled={capturing || !!busy} onClick={chooseTool} aria-label="选择 PresentMon"><FolderOpen size={16} /></button></div><div className="tn-path-row"><label className="tn-field tn-grow"><span>场景证明文件（可选）</span><input value={evidencePath} disabled={capturing || !!busy} onChange={event => setEvidencePath(event.target.value)} placeholder="同一段回放或测试场景证明文件" /></label><button className="tn-button tn-button-quiet" disabled={capturing || !!busy} onClick={chooseEvidence} aria-label="选择场景证明文件"><FolderOpen size={16} /></button></div></details>

        <div className="tn-section-label tn-records-label"><h3>采集记录</h3><button className="tn-icon-button" onClick={refreshRecords} title="刷新采集记录" aria-label="刷新采集记录"><RefreshCw size={14} /></button></div>
        {recordsError && <Notice tone="error">记录读取失败：{recordsError}</Notice>}
        {!recordsError && records.length === 0 && <div className="tn-records-empty"><BarChart3 size={26} /><strong>尚无采集记录</strong><span>基线与候选方案各采集至少 3 次后比较。</span></div>}
        {records.length > 0 && <>
            <div className="tn-table-scroll tn-records-table"><table className="tn-table"><thead><tr><th>记录</th><th>平均 FPS</th><th>1% Low</th><th>p99 / ms</th><th>对比组</th></tr></thead><tbody>{records.map(record => <tr key={record.id} className={selectedId === record.id ? 'tn-row-selected' : ''}><td><button className="tn-record-name" onClick={() => setSelectedId(record.id)}>{record.label}<small>{record.status === 'cancelled' ? '已取消' : record.status === 'failed' ? '分析失败' : record.source === 'import' ? '导入' : '采集'} · {new Date(record.created_at).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })}</small>{record.analysis && <small className={record.analysis.frame_type_coverage === 'reported_application' ? 'tn-frame-verified' : 'tn-frame-unverified'}>{record.analysis.frame_type_coverage === 'reported_application' ? '应用帧口径' : '帧类型未核验'}</small>}</button></td><td>{numberText(record.analysis?.stats.average_fps, 0)}</td><td>{numberText(record.analysis?.stats.one_percent_low_fps, 0)}</td><td>{numberText(record.analysis?.stats.p99_ms)}</td><td><select className="tn-role-select" aria-label={`${record.label} 的对比组`} disabled={!!busy || record.status !== 'completed'} value={baselineIds.includes(record.id) ? 'baseline' : candidateIds.includes(record.id) ? 'candidate' : ''} onChange={event => selectRole(record.id, event.target.value)}><option value="">不参与</option><option value="baseline">{baselineIds.includes(record.id) ? roleName(record.id) : '基线'}</option><option value="candidate">{candidateIds.includes(record.id) ? roleName(record.id) : '候选'}</option></select></td></tr>)}</tbody></table></div>
            <div className="tn-comparison-actions"><span>基线 {baselineIds.length} / 候选 {candidateIds.length}</span><button className="tn-button" disabled={!!busy || capturing || !baselineIds.length || baselineIds.length !== candidateIds.length} onClick={compare}>{busy === 'compare' ? <Loader2 size={15} className="tn-spin" /> : <GitCompare size={15} />}配对比较</button></div>
            {(baselineIds.length > 0 || candidateIds.length > 0) && <p className="tn-inline-note">同序号组成一对；至少 3 对，并需满足相同测试条件。</p>}
        </>}

        {report && <div className="tn-comparison-report"><div className="tn-section-label"><h3>对比结果</h3><span className={`tn-badge ${report.conclusion_allowed ? 'tn-badge-blue' : 'tn-badge-amber'}`}>{report.conclusion_allowed ? '满足结论条件' : '暂不能下结论'}</span></div><p className="tn-report-conclusion">{report.conclusion}</p>{report.summary && <div className="tn-comparison-metrics"><div><span>平均 FPS 变化</span><strong>{percentChange(report.summary.average_fps_change_percent)}</strong></div><div><span>1% Low 变化</span><strong>{percentChange(report.summary.one_percent_low_change_percent)}</strong></div><div><span>p99 帧时间变化</span><strong>{percentChange(report.summary.p99_change_percent)}</strong></div></div>}<MessageList messages={report.reasons} /><details className="tn-details"><summary><span>逐对结果（{report.pair_count} 对）</span><ChevronDown size={14} /></summary><div className="tn-table-scroll"><table className="tn-table"><thead><tr><th>配对</th><th>平均 FPS</th><th>1% Low</th><th>p99 帧时间</th></tr></thead><tbody>{report.pairs.map((pair, index) => <tr key={`${pair.baseline_id}-${pair.candidate_id}`}><td>{index + 1}</td><td>{percentChange(pair.average_fps_change_percent)}</td><td>{percentChange(pair.one_percent_low_change_percent)}</td><td>{percentChange(pair.p99_change_percent)}</td></tr>)}</tbody></table></div></details></div>}

        {selected && <details className="tn-details tn-record-detail" key={selected.id}><summary><span>{selected.label} · 记录详情</span><ChevronDown size={14} /></summary>{selected.error && <Notice tone="error">{selected.error}</Notice>}{analysis && <><div className="tn-detail-metrics"><div><span>平均帧时间</span><strong>{numberText(stats?.mean_frame_time_ms)} ms</strong></div><div><span>p50 / p95</span><strong>{numberText(stats?.p50_ms)} / {numberText(stats?.p95_ms)} ms</strong></div><div><span>&gt;33.3 / &gt;50 ms</span><strong>{numberText(stats?.stutter_over_33_3_percent)}% / {numberText(stats?.stutter_over_50_percent)}%</strong></div><div><span>有效帧 / 丢帧</span><strong>{numberText(analysis.valid_frames, 0)} / {numberText(analysis.dropped_frames, 0)}</strong></div></div><p className="tn-inline-note">{analysis.metric_definition}</p><p className="tn-inline-note">帧类型：{analysis.frame_type_coverage === 'reported_application' ? `已报告应用帧口径，生成帧 ${analysis.generated_frames}，未知 ${analysis.unknown_frame_type_frames}` : '帧类型未核验，无法确认应用帧口径'}。平均 FPS 不代表显示器实际呈现帧率。</p><MessageList messages={analysis.warnings} /></>}<MessageList messages={selected.warnings} /><dl className="tn-record-paths"><dt>测试场景</dt><dd>{selected.scenario}</dd><dt>原始 CSV</dt><dd>{selected.raw_csv_path}</dd><dt>元数据</dt><dd>{selected.metadata_path}</dd></dl><details className="tn-details"><summary><span>采集上下文</span><ChevronDown size={14} /></summary><pre className="tn-json">{JSON.stringify(selected.context, null, 2)}</pre></details></details>}
    </section>;
}
