import React, { useCallback, useEffect, useRef, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { Cpu, Monitor, MemoryStick, RefreshCw, Play, RotateCcw, Loader2, CircleDot, Check, SlidersHorizontal } from 'lucide-react';
import { PerformanceStatus, SessionPreset, SessionStatus } from '../types/performance';
import GameProfilePanel from './performance/GameProfilePanel';
import CapturePanel from './performance/CapturePanel';
import { errorText, MessageList, Notice, numberText } from './performance/shared';

const presets: { id: SessionPreset; name: string; detail: string }[] = [
    { id: 'baseline', name: '原始状态', detail: '记录基线，不调整游戏调度' },
    { id: 'priority_above_normal', name: '提高游戏优先级', detail: '候选方案 · 高于正常优先级' },
    { id: 'physical_cores', name: '每物理核一个线程', detail: '候选方案 · 按实际 CPU 拓扑选择' },
];

const sessionLabels: Record<SessionStatus['state'], string> = {
    idle: '未开始', active: '会话进行中', recovery_required: '需要恢复', restore_failed: '还原未完成',
};

interface Props { onBusyChange: (busy: boolean) => void }

export default function NarakaWorkspace({ onBusyChange }: Props) {
    const [status, setStatus] = useState<PerformanceStatus | null>(null);
    const [statusError, setStatusError] = useState<string | null>(null);
    const [actionError, setActionError] = useState<string | null>(null);
    const [actionReceipt, setActionReceipt] = useState<string | null>(null);
    const [refreshing, setRefreshing] = useState(false);
    const [pending, setPending] = useState<'start' | 'stop' | null>(null);
    const [selectedPid, setSelectedPid] = useState<number | null>(null);
    const [preset, setPreset] = useState<SessionPreset>('baseline');
    const [captureBusy, setCaptureBusy] = useState(false);
    const [gameConfigPath, setGameConfigPath] = useState('');
    const refreshInFlight = useRef(false);
    const mounted = useRef(true);
    const statusVersion = useRef(0);
    const sessionOperation = useRef(false);

    const refresh = useCallback(async (visible = false) => {
        if (refreshInFlight.current) return;
        refreshInFlight.current = true;
        const version = statusVersion.current;
        if (visible) setRefreshing(true);
        try {
            const next = await invoke<PerformanceStatus>('tn_get_status');
            if (mounted.current && version === statusVersion.current) {
                setStatus(next);
                setStatusError(null);
                setSelectedPid(current => next.games.some(game => game.pid === current) ? current : next.games[0]?.pid ?? null);
                if (next.session.state !== 'idle' && next.session.preset) setPreset(next.session.preset);
            }
        } catch (e) {
            if (mounted.current && version === statusVersion.current) setStatusError(errorText(e));
        } finally {
            refreshInFlight.current = false;
            if (mounted.current) setRefreshing(false);
        }
    }, []);

    useEffect(() => {
        mounted.current = true;
        void refresh(true);
        const timer = window.setInterval(() => { void refresh(); }, 3000);
        return () => { mounted.current = false; window.clearInterval(timer); };
    }, [refresh]);

    const session = status?.session;
    const sessionOpen = !!session && session.state !== 'idle';
    const statusUnknown = status === null;
    useEffect(() => { onBusyChange(sessionOpen || captureBusy || !!pending || !!statusError || statusUnknown); }, [sessionOpen, captureBusy, pending, statusError, statusUnknown, onBusyChange]);

    const startSession = async () => {
        if (!selectedPid || !status || statusError || sessionOpen || captureBusy || sessionOperation.current) return;
        sessionOperation.current = true;
        statusVersion.current += 1;
        setPending('start');
        setActionError(null);
        setActionReceipt(null);
        try {
            const next = await invoke<SessionStatus>('tn_start_session', { request: { pid: selectedPid, preset } });
            statusVersion.current += 1;
            setStatus(current => current ? { ...current, session: next } : current);
            if (next.state !== 'active') setActionError(next.errors.join('；') || '会话未开始，请检查当前状态。');
            await refresh();
        } catch (e) {
            statusVersion.current += 1;
            setActionError(errorText(e));
            setStatusError('会话操作未确认，等待重新读取状态。');
            await refresh();
        }
        finally { sessionOperation.current = false; setPending(null); }
    };

    const stopSession = async () => {
        if (!sessionOpen || statusError || captureBusy || sessionOperation.current) return;
        sessionOperation.current = true;
        statusVersion.current += 1;
        setPending('stop');
        setActionError(null);
        setActionReceipt(null);
        try {
            const next = await invoke<SessionStatus>('tn_stop_session');
            statusVersion.current += 1;
            setStatus(current => current ? { ...current, session: next } : current);
            if (next.state === 'idle') setActionReceipt('会话已结束，调度状态已还原。');
            else setActionError(next.errors.join('；') || '还原尚未完成，请检查错误后重试。');
            await refresh();
        } catch (e) {
            statusVersion.current += 1;
            setActionError(errorText(e));
            setStatusError('会话操作未确认，等待重新读取状态。');
            await refresh();
        }
        finally { sessionOperation.current = false; setPending(null); }
    };

    const activePreset = presets.find(item => item.id === session?.preset);
    const memoryLow = !!status && status.memory_available_mb < 2048;
    const game = status?.games.find(item => item.pid === (sessionOpen ? session?.pid : selectedPid));

    return <main className="tn-workspace">
        <div className="tn-workspace-heading">
            <div><h1>性能工作台</h1><p>{status ? (status.games.length ? `永劫无间运行中 · ${status.games.length} 个进程` : '永劫无间未运行') : '正在读取本机状态'}</p></div>
            <button className="tn-button tn-button-quiet" onClick={() => refresh(true)} disabled={refreshing}><RefreshCw size={15} className={refreshing ? 'tn-spin' : ''} />刷新</button>
        </div>

        {statusError && <Notice tone="error">状态读取失败：{statusError}{status && <span>。以下为上次读取结果，操作已暂停。</span>}</Notice>}
        {!status && !statusError && <div className="tn-loading"><Loader2 size={22} className="tn-spin" />读取游戏与硬件状态</div>}

        {status && <>
            <div className="tn-hardware-strip">
                <div><Cpu size={17} /><span><small>处理器</small><strong title={status.cpu_model}>{status.cpu_model || '未识别'}</strong><em>{status.physical_cores} 核心 / {status.logical_cores} 线程</em></span></div>
                <div><Monitor size={17} /><span><small>显卡</small><strong title={status.gpu_name}>{status.gpu_name || '未识别'}</strong></span></div>
                <div className={memoryLow ? 'tn-memory-low' : ''}><MemoryStick size={17} /><span><small>可用内存</small><strong>{numberText(status.memory_available_mb / 1024)} <small>GB</small></strong><em>总计 {numberText(status.memory_total_mb / 1024)} GB</em></span></div>
            </div>
            {status.warnings.length > 0 && <Notice><MessageList messages={status.warnings} /></Notice>}
            {memoryLow && !status.warnings.some(warning => warning.includes('内存')) && <Notice>可用内存不足 2 GB。关闭不需要的程序后再采集，避免内存压力影响结果。</Notice>}

            <div className="tn-workspace-grid">
                <section className="tn-panel tn-session-panel" aria-labelledby="session-title">
                    <div className="tn-panel-heading"><div className="tn-heading-icon"><SlidersHorizontal size={18} /><h2 id="session-title">测试会话</h2></div><span className={`tn-badge ${session?.state === 'active' ? 'tn-badge-blue' : sessionOpen ? 'tn-badge-amber' : 'tn-badge-neutral'}`}>{session ? sessionLabels[session.state] : '未知'}</span></div>
                    <label className="tn-field"><span>游戏进程</span><select value={selectedPid ?? ''} disabled={sessionOpen || !!pending || captureBusy || !!statusError || !status.games.length} onChange={event => setSelectedPid(Number(event.target.value))}>{!status.games.length && <option value="">请先启动永劫无间</option>}{status.games.map(item => <option key={item.pid} value={item.pid}>{item.name} · PID {item.pid}</option>)}</select></label>
                    {game && <p className="tn-process-path" title={game.path}>{game.path}</p>}

                    <fieldset className="tn-preset-list" disabled={sessionOpen || !!pending || captureBusy || !!statusError}>
                        <legend>调度方案</legend>
                        {presets.map(item => <label key={item.id} className={`tn-preset ${preset === item.id ? 'tn-preset-selected' : ''}`}><input type="radio" name="session-preset" value={item.id} checked={preset === item.id} onChange={() => setPreset(item.id)} /><span className="tn-preset-radio" aria-hidden="true">{preset === item.id && <Check size={12} />}</span><span><strong>{item.name}</strong><small>{item.detail}</small></span></label>)}
                    </fieldset>
                    {preset !== 'baseline' && !sessionOpen && <p className="tn-inline-note">候选方案需与相同场景的基线对比，收益尚未验证。</p>}
                    {sessionOpen && <div className="tn-session-detail"><div><CircleDot size={14} /><strong>{activePreset?.name || session?.preset || '待恢复会话'}</strong></div>{session?.pid && <span>PID {session.pid}</span>}<MessageList messages={session?.changes || []} /></div>}
                    {!!session?.errors.length && <Notice tone="error"><MessageList messages={session.errors} /></Notice>}
                    {actionError && <Notice tone="error">{actionError}</Notice>}
                    {actionReceipt && <Notice tone="success">{actionReceipt}</Notice>}
                    <div className="tn-session-actions">
                        {!sessionOpen ? <button className="tn-button tn-button-primary" onClick={startSession} disabled={!!pending || captureBusy || !selectedPid || !!statusError}>{pending === 'start' ? <Loader2 size={16} className="tn-spin" /> : <Play size={16} />}开始会话</button> : <button className="tn-button tn-button-restore" onClick={stopSession} disabled={!!pending || captureBusy || !!statusError}>{pending === 'stop' ? <Loader2 size={16} className="tn-spin" /> : <RotateCcw size={16} />}{session?.state === 'active' ? '停止并还原' : '重试还原'}</button>}
                    </div>
                </section>
                <CapturePanel pid={session?.state === 'active' ? session.pid : null} sessionPreset={session?.preset ?? null} gameConfigPath={gameConfigPath || status.game_install?.quality_path || null} sessionReady={session?.state === 'active' && !statusError && !pending} onBusyChange={setCaptureBusy} />
            </div>
            <GameProfilePanel detectedPath={status.game_install?.quality_path ?? null} gameRunning={status.games.length > 0} sessionBusy={sessionOpen || captureBusy || !!pending || !!statusError} onMutation={() => { void refresh(); }} onPathChange={setGameConfigPath} />
        </>}
    </main>;
}
