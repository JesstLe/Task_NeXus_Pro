import React, { useState, useEffect } from 'react';
import Header from './components/Header';
import ProcessScanner from './components/ProcessScanner';
import CoreGrid from './components/CoreGrid';
import ControlBar from './components/ControlBar';
import SettingsPanel from './components/settings/SettingsPanel';
import Toast, { ToastContainer } from './components/Toast';
import NarakaWorkspace from './components/NarakaWorkspace';
import { Activity, Settings, Gauge, X } from 'lucide-react';
import { getCpuArchitecture } from './data/cpuDatabase';
import { invoke } from '@tauri-apps/api/core';
import { listen, UnlistenFn } from '@tauri-apps/api/event';
import { errorText, Notice } from './components/performance/shared';
import {
    CpuInfo,
    CpuArch,
    ProcessInfo,
    AppSettings,
    ToastInfo,
    ProcessProfile
} from './types';

function App() {
    const [cpuInfo, setCpuInfo] = useState<CpuInfo | null>(null);
    const [cpuArch, setCpuArch] = useState<CpuArch | null>(null);
    const [processes, setProcesses] = useState<ProcessInfo[]>([]);
    const [scanning, setScanning] = useState(false);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState<string | null>(null);
    const [selectedPid, setSelectedPid] = useState<number | null>(null);
    const [selectedCores, setSelectedCores] = useState<number[]>([]);
    const [mode, setMode] = useState('dynamic');
    const [status, setStatus] = useState('standby');
    const [primaryCore, setPrimaryCore] = useState('auto');
    const [settings, setSettings] = useState<AppSettings>({});
    const [priority, setPriority] = useState('Normal');
    const [cpuLimitPercent, setCpuLimitPercent] = useState<number | null>(null);
    const [toasts, setToasts] = useState<ToastInfo[]>([]);
    const [selectedPids, setSelectedPids] = useState<Set<number>>(new Set());
    const hasTauri = typeof window !== 'undefined' && (window as any).__TAURI__;
    const [workspaceBusy, setWorkspaceBusy] = useState(false);
    const [activeTab, setActiveTab] = useState('naraka');
    const [restoreError, setRestoreError] = useState<string | null>(null);
    const [autoEnforcementError, setAutoEnforcementError] = useState<string | null>(null);

    useEffect(() => {
        if (workspaceBusy) setActiveTab('naraka');
    }, [workspaceBusy]);

    useEffect(() => {
        if (!hasTauri) return;
        let disposed = false;
        const listeners: UnlistenFn[] = [];
        const register = async () => {
            const subscriptions = await Promise.allSettled([
                listen<string>('tn-restore-error', event => {
                    setRestoreError(errorText(event.payload));
                    setActiveTab('naraka');
                }),
                listen<{ enabled: boolean; ok: boolean; error: string | null }>('auto-enforcement-status', event => {
                    setAutoEnforcementError(event.payload.ok ? null : event.payload.error || '自动调度还原未完成。');
                }),
            ]);
            for (const subscription of subscriptions) {
                if (subscription.status === 'fulfilled') {
                    if (disposed) subscription.value();
                    else listeners.push(subscription.value);
                } else if (!disposed) {
                    setAutoEnforcementError(`无法接收调度状态：${errorText(subscription.reason)}`);
                }
            }
        };
        void register();
        return () => { disposed = true; listeners.forEach(unlisten => unlisten()); };
    }, [hasTauri]);

    const showToast = (message: string, type: ToastInfo['type'] = 'success', duration = 3000) => {
        const id = Date.now() + Math.random();
        setToasts(prev => [...prev, { id, message, type, duration }]);
    };

    const removeToast = (id: number) => {
        setToasts(prev => prev.filter(toast => toast.id !== id));
    };

    const refreshSettings = async () => {
        try {
            const savedSettings = await invoke<AppSettings>('get_settings');
            setSettings(savedSettings || {});
            if (savedSettings?.mode) {
                setMode(savedSettings.mode);
            }
        } catch (err) {
            console.error('刷新设置失败:', err);
        }
    };

    useEffect(() => {
        async function init() {
            setLoading(true);
            setError(null);
            if (!hasTauri) {
                setError('请在桌面端运行该应用');
                setLoading(false);
                return;
            }
            try {
                const info = await invoke<CpuInfo>('get_cpu_info');
                if (!info || !info.cores || info.cores <= 0) {
                    throw new Error('获取 CPU 信息失败');
                }
                setCpuInfo(info);

                const savedSettings = await invoke<AppSettings>('get_settings');
                setSettings(savedSettings || {});
                if (savedSettings?.mode) {
                    setMode(savedSettings.mode);
                }

                const arch = getCpuArchitecture(info.model);
                setCpuArch(arch);

                setSelectedCores([]);
            } catch (err) {
                console.error('初始化失败:', err);
                setError(errorText(err));
            } finally {
                setLoading(false);
                if (hasTauri) {
                    handleScan();
                }
            }
        }
        init();
    }, []);

    useEffect(() => {
        if (primaryCore !== 'auto' && selectedCores.length > 0) {
            const primaryIdx = parseInt(primaryCore, 10);
            if (!isNaN(primaryIdx) && !selectedCores.includes(primaryIdx)) {
                setPrimaryCore('auto');
            }
        }
    }, [selectedCores, primaryCore]);

    const handleScan = async () => {
        if (scanning) return;
        if (!hasTauri) return;
        setScanning(true);

        const timeoutId = setTimeout(() => {
            setScanning(false);
        }, 20000);

        try {
            const list = await invoke<ProcessInfo[]>('get_processes');
            const sorted = Array.isArray(list) ? list.sort((a, b) => (b.cpu_usage || 0) - (a.cpu_usage || 0)) : [];
            setProcesses(sorted);
        } catch (e) {
            console.error('扫描失败:', e);
            setProcesses([]);
        } finally {
            clearTimeout(timeoutId);
            setScanning(false);
        }
    };

    const toggleCore = (index: number) => {
        const maxCore = (cpuInfo?.cores || 16) - 1;
        if (index < 0 || index > maxCore) return;
        setSelectedCores(prev =>
            prev.includes(index)
                ? prev.filter(i => i !== index)
                : [...prev, index].sort((a, b) => a - b)
        );
    };

    const createCoreSelector = (filterFn: (i: number) => boolean) => () => {
        const count = cpuInfo?.cores || 16;
        if (count <= 0) return;
        setSelectedCores(Array.from({ length: count }, (_, i) => i).filter(filterFn));
    };

    const selectPhysical = createCoreSelector(i => i % 2 === 0);
    const selectSMT = createCoreSelector(i => i % 2 !== 0);
    const selectAll = createCoreSelector(() => true);
    const selectNone = () => setSelectedCores([]);

    const selectPartition0 = () => {
        const count = cpuInfo?.cores || 16;
        if (cpuArch?.type === 'INTEL_HYBRID' && cpuArch.isHybrid && cpuArch.pCores) {
            const pThreads = cpuArch.pCores * 2;
            setSelectedCores(Array.from({ length: pThreads }, (_, i) => i));
        } else {
            const halfCores = Math.floor(count / 2);
            setSelectedCores(Array.from({ length: halfCores }, (_, i) => i));
        }
    };

    const selectPartition1 = () => {
        const count = cpuInfo?.cores || 16;
        if (cpuArch?.type === 'INTEL_HYBRID' && cpuArch.isHybrid && cpuArch.pCores && cpuArch.eCores) {
            const pThreads = cpuArch.pCores * 2;
            setSelectedCores(Array.from({ length: cpuArch.eCores }, (_, i) => i + pThreads));
        } else {
            const halfCores = Math.floor(count / 2);
            setSelectedCores(Array.from({ length: halfCores }, (_, i) => i + halfCores));
        }
    };

    const handleSettingChange = async (key: string, value: any) => {
        setSettings(prev => ({ ...prev, [key]: value }));
        try {
            if (key === 'launchOnStartup') {
                try {
                    await invoke('set_admin_autostart', { enable: value });
                } catch (err) {
                    console.error('Failed to set autostart:', err);
                    setSettings(prev => ({ ...prev, launchOnStartup: !value }));
                    showToast(`自启动设置失败: ${err}`, 'error');
                    return;
                }
            }

            const result = await invoke<{ success: boolean }>('set_setting', { key, value });
            if (result.success) {
                const settingNames: Record<string, string> = {
                    launchOnStartup: '开机自启动',
                    closeToTray: '关闭时最小化',
                    defaultRules: '默认规则',
                    graphicsSettings: '游戏画面设置'
                };
                const settingName = settingNames[key] || key;

                if (key === 'graphicsSettings') {
                    showToast(`${settingName}已保存`, 'success');
                    return;
                }

                const isEnabled = typeof value === 'object' && value !== null ? !!value.enabled : !!value;
                showToast(`${settingName}已${isEnabled ? '启用' : '禁用'}`, 'success');
            }
        } catch (e) {
            console.error(e);
            showToast('设置失败', 'error');
        }
    };

    const handleApply = async () => {
        setError(null);
        if (!selectedPid) {
            showToast('请先选择目标程序', 'warning');
            return;
        }
        if (selectedCores.length === 0) {
            showToast('请至少选择一个核心', 'warning');
            return;
        }

        let primaryCoreValue: number | null = null;
        if (primaryCore !== 'auto') {
            const primaryIdx = parseInt(primaryCore, 10);
            if (selectedCores.includes(primaryIdx)) {
                primaryCoreValue = primaryIdx;
            } else {
                showToast('优先核心必须在已选择的核心中', 'warning');
                return;
            }
        }

        let mask = 0n;
        selectedCores.forEach(core => {
            mask |= (1n << BigInt(core));
        });
        const maskDecString = mask.toString();

        try {
            const result = await invoke<{ success: boolean, error?: string }>('set_affinity', {
                pid: selectedPid,
                coreMask: maskDecString,
                mode,
                primaryCore: primaryCoreValue
            });

            let prioritySuccess = true;
            try {
                await invoke('set_process_priority', { pid: selectedPid, priority });
            } catch (e) {
                console.error(`Priority set failed`, e);
                prioritySuccess = false;
            }

            if (result.success) {
                let cpuLimitSuccess = true;
                try {
                    if (cpuLimitPercent != null) {
                        await invoke('set_process_cpu_limit', { pid: selectedPid, percent: cpuLimitPercent });
                    } else {
                        await invoke('clear_process_cpu_limit', { pid: selectedPid });
                    }
                } catch (e) {
                    console.error(`CPU limit set failed`, e);
                    cpuLimitSuccess = false;
                }

                setStatus('active');
                const statusMsg = [
                    prioritySuccess ? `优先级: ${priority}` : '优先级设置失败',
                    cpuLimitSuccess
                        ? (cpuLimitPercent != null ? `CPU上限: ${cpuLimitPercent}%` : 'CPU上限: 不限')
                        : 'CPU上限设置失败',
                ].join(' | ');
                showToast(`已应用到进程 ${selectedPid} | ${statusMsg}`, prioritySuccess && cpuLimitSuccess ? 'success' : 'warning', 5000);
            } else {
                showToast(result.error || '设置失败', 'error');
            }
        } catch (err) {
            showToast((err as any).message || '应用失败', 'error');
        }
    };

    const handleSaveProfile = async () => {
        if (!selectedPid) {
            showToast('请选择目标程序', 'warning');
            return;
        }
        const process = processes.find(p => p.pid === selectedPid);
        if (!process) return;

        let primaryCoreValue: number | null = null;
        if (primaryCore !== 'auto') {
            const primaryIdx = parseInt(primaryCore, 10);
            if (selectedCores.includes(primaryIdx)) primaryCoreValue = primaryIdx;
        }

        let mask = 0n;
        selectedCores.forEach(core => {
            mask |= (1n << BigInt(core));
        });

        const profile: ProcessProfile = {
            name: process.name,
            affinity: mask.toString(16),
            mode: mode,
            priority: priority,
            primaryCore: primaryCoreValue,
            cpuLimitPercent: cpuLimitPercent,
            timestamp: Date.now()
        };

        try {
            const result = await invoke<any>('add_profile', { profile });
            if (result && result.profiles) {
                setSettings(prev => ({ ...prev, profiles: result.profiles }));
            }
            showToast(`策略已保存: ${process.name} `, 'success');
        } catch (err) {
            console.error(err);
            showToast('保存策略失败', 'error');
        }
    };

    const handleRemoveProfile = async (name: string) => {
        try {
            const result = await invoke<any>('remove_profile', { name });
            if (result && result.profiles) {
                setSettings(prev => ({ ...prev, profiles: result.profiles }));
            }
            showToast(`已删除策略: ${name} `, 'success');
        } catch (err) {
            console.error(err);
            showToast('删除策略失败', 'error');
        }
    };

    const coreCount = cpuInfo?.cores || 16;
    const cores = Array.from({ length: coreCount }, (_, i) => i);

    if (loading) {
        return (
            <div className="flex flex-col h-screen items-center justify-center bg-gradient-to-br from-slate-50 via-white to-violet-50">
                <div className="w-12 h-12 border-4 border-violet-500 border-t-transparent rounded-full animate-spin"></div>
                <p className="text-slate-400 mt-4 font-medium">正在初始化...</p>
            </div>
        );
    }

    if (error && !cpuInfo) {
        return (
            <div className="flex flex-col h-screen items-center justify-center bg-gradient-to-br from-slate-50 via-white to-violet-50">
                <div className="bg-white rounded-2xl p-8 shadow-soft text-center max-w-sm">
                    <div className="text-red-500 text-4xl mb-4">⚠️</div>
                    <h2 className="text-lg font-bold text-slate-700 mb-2">初始化失败</h2>
                    <p className="text-slate-500 text-sm mb-6">{error}</p>
                    <button onClick={() => window.location.reload()} className="px-6 py-2.5 bg-violet-500 text-white rounded-xl font-medium">重试</button>
                </div>
            </div>
        );
    }

    return (
        <div className="tn-app flex flex-col h-screen overflow-hidden">
            <Header cpuModel={cpuInfo?.model} />
            <nav className="tn-nav" aria-label="主导航">
                <button aria-current={activeTab === 'naraka' ? 'page' : undefined} onClick={() => setActiveTab('naraka')}><Gauge size={16} />性能工作台</button>
                <button disabled={workspaceBusy} title={workspaceBusy ? '请先完成采集并停止还原会话' : undefined} aria-current={activeTab === 'dashboard' ? 'page' : undefined} onClick={() => setActiveTab('dashboard')}><Activity size={16} />通用调度</button>
                <button disabled={workspaceBusy} title={workspaceBusy ? '请先完成采集并停止还原会话' : undefined} aria-current={activeTab === 'settings' ? 'page' : undefined} onClick={() => setActiveTab('settings')}><Settings size={16} />设置</button>
            </nav>

            <ToastContainer toasts={toasts} removeToast={removeToast} />
            {(restoreError || autoEnforcementError) && <div className="tn-global-errors">
                {restoreError && <Notice tone="error"><div className="tn-global-error-content"><span>退出已阻止，还原未完成：{restoreError}</span><button onClick={() => setRestoreError(null)} aria-label="关闭退出错误提示"><X size={15} /></button></div></Notice>}
                {autoEnforcementError && <Notice tone="error"><div className="tn-global-error-content"><span>自动调度：{autoEnforcementError}</span><button onClick={() => setAutoEnforcementError(null)} aria-label="关闭自动调度错误提示"><X size={15} /></button></div></Notice>}
            </div>}

            <div className="flex-1 min-h-0 p-4 md:p-6 overflow-y-auto">
                <div className="max-w-6xl mx-auto flex flex-col space-y-6">
                    <div hidden={activeTab !== 'naraka'}><NarakaWorkspace onBusyChange={setWorkspaceBusy} /></div>
                    {activeTab === 'dashboard' && (
                        <>
                            <ProcessScanner
                                processes={processes}
                                selectedPid={selectedPid}
                                onSelect={setSelectedPid}
                                onScan={handleScan}
                                scanning={scanning}
                                selectedPids={selectedPids}
                                setSelectedPids={setSelectedPids}
                                showToast={showToast}
                                mode={mode}
                                setMode={setMode}
                                settings={settings}
                                onRefreshSettings={refreshSettings}
                            />
                            <CoreGrid
                                cores={cores}
                                selectedCores={selectedCores}
                                onToggleCore={toggleCore}
                                onSelectAll={selectAll}
                                onSelectNone={selectNone}
                                onSelectPhysical={selectPhysical}
                                onSelectSMT={selectSMT}
                                cpuArch={cpuArch}
                                onSelectPartition0={selectPartition0}
                                onSelectPartition1={selectPartition1}
                            />
                        </>
                    )}

                    {activeTab === 'settings' && (
                        <SettingsPanel
                            mode={mode}
                            onModeChange={setMode}
                            cpuArch={cpuArch}
                            settings={settings}
                            onSettingChange={handleSettingChange}
                            onRemoveProfile={handleRemoveProfile}
                            processes={processes}
                        />
                    )}

                </div>
            </div>

            {activeTab === 'dashboard' && (
                <div className="glass border-t border-slate-200/50 px-6 py-4 flex-shrink-0">
                    <div className="max-w-6xl mx-auto">
                        <ControlBar
                            status={status}
                            onApplyConfig={handleApply}
                            onSaveProfile={handleSaveProfile}
                            cpuInfo={cpuInfo}
                            priority={priority}
                            onPriorityChange={setPriority}
                            cpuLimitPercent={cpuLimitPercent}
                            onCpuLimitPercentChange={setCpuLimitPercent}
                            showToast={showToast}
                        />
                    </div>
                </div>
            )}
        </div>
    );
}

export default App;
