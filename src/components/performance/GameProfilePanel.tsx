import React, { useEffect, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { open } from '@tauri-apps/plugin-dialog';
import { FileSearch, FolderOpen, RotateCcw, Save, ChevronDown, Loader2 } from 'lucide-react';
import { GameProfilePreview, GameProfilePreset, GameProfileReceipt, GameProfileRequest } from '../../types/performance';
import { errorText, MessageList, Notice } from './shared';

interface Props {
    detectedPath: string | null;
    gameRunning: boolean;
    sessionBusy: boolean;
    onMutation: () => void;
    onPathChange: (path: string) => void;
}

function fieldName(field: string): string {
    const key = field.split('/').pop() || field;
    return ({
        reflexMode: 'NVIDIA Reflex', vSyncCount: '垂直同步', motionBlurEnabled: '动态模糊',
        enableDlssG: 'DLSS 帧生成', raytracingEnabled: '光线追踪', frameRateLimit: '帧率上限',
        enbaleFSR3FrameInterpolation: 'FSR 帧生成', enableFSR3FrameInterpolation: 'FSR 帧生成',
        enableFsr3FrameInterpolation: 'FSR 帧生成', xefgMode: 'XeSS 帧生成',
        m_visualEffectsQualityLevel: '特效质量', m_shadowQualityLevel: '阴影质量',
        m_LightingQualityLevel: '光照质量', m_volumetricLightLevel: '体积光',
        m_cloudQualityLevel: '云质量', m_aoLevel: '环境光遮蔽', m_SSRLevel: '屏幕空间反射',
    } as Record<string, string>)[key] || key;
}

function formatValue(value: unknown, field: string): string {
    if (value === null || value === undefined) return '未设置';
    if (field.endsWith('/frameRateLimit')) return Number(value) < 0 ? '不限' : `${value} FPS`;
    if (typeof value === 'boolean') return value ? '开启' : '关闭';
    return typeof value === 'object' ? JSON.stringify(value) : String(value);
}

export default function GameProfilePanel({ detectedPath, gameRunning, sessionBusy, onMutation, onPathChange }: Props) {
    const [path, setPath] = useState('');
    const [preset, setPreset] = useState<GameProfilePreset>('latency');
    const [fpsCap, setFpsCap] = useState('');
    const [preview, setPreview] = useState<GameProfilePreview | null>(null);
    const [previewRequest, setPreviewRequest] = useState<GameProfileRequest | null>(null);
    const [backups, setBackups] = useState<GameProfileReceipt[]>([]);
    const [busy, setBusy] = useState<string | null>(null);
    const [error, setError] = useState<string | null>(null);
    const [receipt, setReceipt] = useState<string | null>(null);
    const [backupError, setBackupError] = useState<string | null>(null);

    const refreshBackups = async () => {
        try {
            setBackups(await invoke<GameProfileReceipt[]>('tn_list_game_backups'));
            setBackupError(null);
        } catch (e) {
            setBackupError(errorText(e));
        }
    };

    useEffect(() => { if (detectedPath) setPath(current => current || detectedPath); }, [detectedPath]);
    useEffect(() => { onPathChange(path); }, [path, onPathChange]);
    useEffect(() => { void refreshBackups(); }, []);
    useEffect(() => { setPreview(null); setPreviewRequest(null); }, [path, preset, fpsCap]);

    const chooseFile = async () => {
        try {
            const selected = await open({ title: '选择永劫无间 QualitySettingsData.txt', multiple: false, filters: [{ name: '画质配置', extensions: ['txt'] }] });
            if (typeof selected === 'string') setPath(selected);
        } catch (e) { setError(errorText(e)); }
    };

    const createPreview = async () => {
        setError(null);
        setReceipt(null);
        const cap = fpsCap.trim() === '' ? null : Number(fpsCap);
        if (cap !== null && (!Number.isInteger(cap) || cap < 30 || cap > 1000)) {
            setError('帧率上限需为 30–1000 的整数，留空表示不限。');
            return;
        }
        const request: GameProfileRequest = { path: path.trim(), preset, fps_cap: cap };
        setBusy('preview');
        setPreview(null);
        try {
            const result = await invoke<GameProfilePreview>('tn_preview_game_profile', { request });
            setPreview(result);
            setPreviewRequest(request);
        } catch (e) { setError(errorText(e)); }
        finally { setBusy(null); }
    };

    const applyPreview = async () => {
        if (!preview || !previewRequest || gameRunning || sessionBusy) return;
        setBusy('apply');
        setError(null);
        setReceipt(null);
        try {
            const result = await invoke<GameProfileReceipt>('tn_apply_game_profile', {
                request: { ...previewRequest, expected_hash: preview.original_hash },
            });
            setReceipt(`已应用 ${result.changes.length} 项变更，原始配置已备份。`);
            setPreview(null);
            setPreviewRequest(null);
            onMutation();
        } catch (e) { setError(errorText(e)); }
        finally { await refreshBackups(); setBusy(null); }
    };

    const restore = async (backupId: string) => {
        if (gameRunning || sessionBusy) return;
        setBusy(backupId);
        setError(null);
        setReceipt(null);
        try {
            const result = await invoke<GameProfileReceipt>('tn_restore_game_profile', { backupId });
            if (!result.restored) throw new Error('后端尚未确认游戏配置已还原。');
            setReceipt('游戏配置已从原始备份还原。');
            setPreview(null);
            setPreviewRequest(null);
            await refreshBackups();
            onMutation();
        } catch (e) { setError(errorText(e)); }
        finally { setBusy(null); }
    };

    return <section className="tn-panel tn-profile-panel" aria-labelledby="game-config-title">
        <div className="tn-panel-heading">
            <div className="tn-heading-icon"><FileSearch size={18} /><h2 id="game-config-title">游戏配置</h2></div>
            <span className="tn-subtle">QualitySettingsData.txt</span>
        </div>
        <div className="tn-path-row">
            <label className="tn-field tn-grow"><span>配置文件</span><input value={path} onChange={event => setPath(event.target.value)} disabled={!!busy} placeholder="选择 QualitySettingsData.txt" title={path} /></label>
            <button className="tn-button tn-button-quiet" onClick={chooseFile} disabled={!!busy} title="选择配置文件"><FolderOpen size={16} /><span>选择文件</span></button>
        </div>
        <div className="tn-profile-controls">
            <label className="tn-field"><span>候选配置</span><select value={preset} disabled={!!busy} onChange={event => setPreset(event.target.value as GameProfilePreset)}><option value="latency">延迟设置</option><option value="competitive">竞技画质</option></select></label>
            <label className="tn-field"><span>帧率上限</span><input type="number" min={30} max={1000} step={1} value={fpsCap} disabled={!!busy} onChange={event => setFpsCap(event.target.value)} placeholder="不限（留空）" /></label>
            <button className="tn-button" onClick={createPreview} disabled={!!busy || !path.trim()}>{busy === 'preview' ? <Loader2 size={16} className="tn-spin" /> : <FileSearch size={16} />}预览变更</button>
        </div>
        {gameRunning && <p className="tn-inline-note">游戏运行中，可预览；关闭游戏后才能应用或还原。</p>}
        {error && <Notice tone="error">{error}</Notice>}
        {receipt && <Notice tone="success">{receipt}</Notice>}
        {preview && <div className="tn-preview">
            <div className="tn-section-label"><h3>变更预览</h3><span>{preview.changes.length} 项</span></div>
            {preview.warnings.length > 0 && <Notice><MessageList messages={preview.warnings} /></Notice>}
            {preview.changes.length > 0 ? <div className="tn-table-scroll"><table className="tn-table"><thead><tr><th>设置</th><th>当前值</th><th>候选值</th></tr></thead><tbody>{preview.changes.map(change => <tr key={change.field}><td title={change.field}>{fieldName(change.field)}</td><td>{formatValue(change.before, change.field)}</td><td>{formatValue(change.after, change.field)}</td></tr>)}</tbody></table></div> : <p className="tn-empty">当前文件无需修改。</p>}
            <div className="tn-actions tn-actions-end"><button className="tn-button tn-button-primary" disabled={!!busy || gameRunning || sessionBusy || preview.changes.length === 0} onClick={applyPreview}>{busy === 'apply' ? <Loader2 size={16} className="tn-spin" /> : <Save size={16} />}备份并应用</button></div>
        </div>}
        <details className="tn-details">
            <summary><span>配置备份</span><span>{backups.length} 份 <ChevronDown size={14} /></span></summary>
            {backupError && <Notice tone="error">备份列表读取失败：{backupError}<button className="tn-text-button" onClick={refreshBackups}>重试</button></Notice>}
            {!backupError && backups.length === 0 && <p className="tn-empty">应用配置后，备份会保存在这里。</p>}
            <div className="tn-backup-list">{backups.map(backup => <div className="tn-backup-row" key={backup.backup_id}><div><strong>{new Date(backup.created_at < 1e12 ? backup.created_at * 1000 : backup.created_at).toLocaleString('zh-CN')}</strong><span title={backup.path}>{backup.path}</span></div>{backup.restored ? <span className="tn-badge tn-badge-neutral">已还原</span> : <button className="tn-button tn-button-quiet" disabled={!!busy || gameRunning || sessionBusy} onClick={() => restore(backup.backup_id)}>{busy === backup.backup_id ? <Loader2 size={14} className="tn-spin" /> : <RotateCcw size={14} />}还原</button>}</div>)}</div>
        </details>
    </section>;
}
