// Browser + mockIPC fixture only. This is not a native-window, IPC, game-file or ETW test.
// Loaded only by scripts/verify-ui.mjs through its private Vite HTML transform.
import { mockIPC, mockWindows } from '@tauri-apps/api/mocks';
import { emit } from '@tauri-apps/api/event';

const copy = value => structuredClone(value);
const idleSession = () => ({ state: 'idle', id: null, pid: null, preset: null, started_at: null, changes: [], errors: [] });
const idleCapture = () => ({ state: 'idle', capture_id: null, started_at: null, elapsed_seconds: 0, remaining_seconds: 0, benchmark_id: null, error: null });
const root = 'C:\\TN-UI-Fixture\\Naraka';
const qualityPath = `${root}\\QualitySettingsData.txt`;
const game = { pid: 4242, name: 'NarakaBladepoint.exe', path: `${root}\\NarakaBladepoint.exe`, started_at: 1792700000 };
const state = {
    status: { cpu_model: 'AMD Ryzen 7 7800X3D (UI fixture)', gpu_name: 'NVIDIA RTX (UI fixture)', logical_cores: 16, physical_cores: 8, memory_total_mb: 32768, memory_available_mb: 614, game_install: { root, exe: game.path, quality_path: qualityPath, boot_path: `${root}\\boot.config` }, games: [], session: idleSession(), warnings: [] },
    capture: idleCapture(), records: [], backups: [], calls: [], unexpected: [], dialogs: [], failures: {}, plans: {}, held: {}, fileHash: 'original-ui-fixture', comparable: true,
};

function record(id, options = {}) {
    return {
        id, created_at: `2026-10-23T08:00:${String(state.records.length).padStart(2, '0')}Z`, label: id, scenario: 'UI fixture replay 00:10–01:10', source: 'presentmon_capture', status: 'completed', error: null,
        raw_csv_path: `C:\\TN-UI-Fixture\\captures\\${id}\\raw.csv`, metadata_path: `C:\\TN-UI-Fixture\\captures\\${id}\\metadata.json`, csv_sha256: 'fixture-only',
        context: { session_snapshot: idleSession(), process_path: game.path, pid: game.pid, process_start_time: game.started_at, game_exe_sha256: 'fixture-only', resolution: [1920, 1080], quality_config_sha256: 'fixture-only' },
        analysis: { schema: 'fixture', metric_column: 'MsBetweenPresents', metric_definition: '测试夹具：有效 Present 间隔倒数，不代表显示器实际帧率。', application: game.name, pid: game.pid, swap_chain: '0x1', total_rows: 3600, selected_rows: 3600, valid_frames: 3600, invalid_frames: 0, dropped_frames: 2, generated_frames: 0, unknown_frame_type_frames: 0, other_swap_chain_rows: 0, observed_seconds: 60, frame_type_coverage: 'unavailable', stats: { mean_frame_time_ms: 10, p50_ms: 9, p95_ms: 14, p99_ms: 20, average_fps: 100, one_percent_low_fps: 50, stutter_over_33_3_percent: 0.1, stutter_over_50_percent: 0 }, warnings: ['测试夹具，不能作为性能证据。'] }, warnings: ['Browser mockIPC fixture'], ...options,
    };
}

function dispatch(command, args = {}) {
    switch (command) {
        case 'get_cpu_info':
            if (new URLSearchParams(location.search).has('initFail')) throw 'UI fixture CPU unavailable';
            return { model: state.status.cpu_model, cores: 16, logical_cores: 16, physical_cores: 8 };
        case 'get_settings': return { profiles: [], closeToTray: false };
        case 'get_processes': return [];
        case 'tn_get_status': return state.status;
        case 'tn_start_session':
            state.status.session = { state: 'active', id: 'fixture-session', pid: args.request.pid, preset: args.request.preset, started_at: 1792730000, changes: args.request.preset === 'baseline' ? [] : ['fixture：优先级已更改'], errors: [] };
            return state.status.session;
        case 'tn_stop_session': state.status.session = idleSession(); return state.status.session;
        case 'tn_capture_status': return state.capture;
        case 'tn_start_capture':
            state.capture = { state: 'warming_up', capture_id: 'fixture-capture', started_at: '2026-10-23T08:10:00Z', elapsed_seconds: 0, remaining_seconds: args.request.duration_seconds + args.request.warmup_seconds, benchmark_id: null, error: null };
            return state.capture;
        case 'tn_cancel_capture': state.capture.state = 'cancelling'; return state.capture;
        case 'tn_list_benchmarks': return state.records;
        case 'tn_import_capture': {
            const next = record(`import-${state.records.length + 1}`, { label: args.label, scenario: args.scenario, source: 'import' });
            state.records.push(next);
            return next;
        }
        case 'tn_compare_benchmarks': {
            const allowed = args.baselineIds.length >= 3 && state.comparable;
            const metrics = { average_fps_change_percent: 2, p99_change_percent: -1, one_percent_low_change_percent: 1 };
            return { strictly_comparable: state.comparable, matched_recorded_context: state.comparable, pair_count: args.baselineIds.length, minimum_pairs: 3, conclusion_allowed: allowed, conclusion: allowed ? '夹具后端允许展示结论。' : '夹具后端暂不允许结论。', reasons: !state.comparable ? ['场景证据不一致。'] : args.baselineIds.length < 3 ? ['至少需要 3 对记录。'] : [], pairs: args.baselineIds.map((id, index) => ({ baseline_id: id, candidate_id: args.candidateIds[index], ...metrics })), summary: state.comparable ? metrics : null };
        }
        case 'tn_list_game_backups': return state.backups;
        case 'tn_preview_game_profile': return { path: args.request.path, preset: args.request.preset, original_hash: state.fileHash, changes: [{ field: '/graphics/vSyncCount', before: 1, after: 0 }, { field: '/graphics/frameRateLimit', before: 60, after: args.request.fps_cap ?? -1 }], warnings: ['UI fixture only：预览未写入文件。'] };
        case 'tn_apply_game_profile': {
            if (state.status.games.length) throw '请先关闭游戏';
            if (args.request.expected_hash !== state.fileHash) throw '配置文件已变化，请重新预览';
            const next = { backup_id: `backup-${state.backups.length + 1}`, path: args.request.path, original_hash: state.fileHash, applied_hash: 'applied-ui-fixture', changes: [{ field: '/graphics/vSyncCount', before: 1, after: 0 }], restored: false, created_at: 1792730000, state: 'applied' };
            state.fileHash = next.applied_hash;
            state.backups.push(next);
            return next;
        }
        case 'tn_restore_game_profile': {
            if (state.status.games.length) throw '请先关闭游戏';
            const backup = state.backups.find(item => item.backup_id === args.backupId);
            if (!backup) throw '找不到夹具备份';
            backup.restored = true;
            backup.state = 'restored';
            state.fileHash = backup.original_hash;
            return backup;
        }
        case 'plugin:dialog|open': return state.dialogs.shift() ?? null;
        case 'get_auto_enforce_enabled': return false;
        case 'get_cpu_topology': return [];
        case 'get_autostart_status': return { enabled: false };
        case 'get_backup_path': return 'C:\\TN-UI-Fixture\\backups';
        case 'get_memory_info': return { total: 32768, available: 614, used: 32154, usage_percent: 98 };
        case 'get_timer_resolution': return 15.6;
        case 'list_power_plans': return { success: true, plans: [] };
        case 'get_power_plan': return { success: true, guid: 'fixture', name: 'Fixture' };
        default: state.unexpected.push(command); throw `Unexpected mock command: ${command}`;
    }
}

window.__TAURI__ = {};
mockWindows('main');
mockIPC(async (command, args) => {
    state.calls.push({ command, args: copy(args), at: Date.now() });
    const plan = state.plans[command]?.shift();
    if (plan?.kind === 'reject') throw plan.error;
    if (state.failures[command]) throw state.failures[command];
    const result = copy(plan?.kind === 'result' ? plan.result : dispatch(command, args));
    if (plan?.kind === 'hold') return new Promise((resolve, reject) => { state.held[plan.key] = { result, resolve, reject }; });
    return result;
}, { shouldMockEvents: true });

window.__TN_TEST__ = {
    state, record, game, idleSession, idleCapture, emit,
    plan(command, plan) { (state.plans[command] ||= []).push(plan); },
    release(key, error) { const held = state.held[key]; if (!held) throw new Error(`Missing held command: ${key}`); delete state.held[key]; error ? held.reject(error) : held.resolve(held.result); },
    setGame(running) { state.status.games = running ? [copy(game)] : []; },
};
if (new URLSearchParams(location.search).has('statusFail')) state.failures.tn_get_status = 'UI fixture status unavailable';
await import('/src/main.tsx');
