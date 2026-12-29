/**
 * Browser + mockIPC interaction regression. NOT native-window / IPC / ETW acceptance.
 * Uses the real React source with an isolated fixture, a private 127.0.0.1:1431 Vite
 * server and a fresh headless browser. Never connects to an existing browser/CDP.
 * Run: node scripts/verify-ui.mjs
 * Optional: PLAYWRIGHT_MODULE_PATH (module directory), TN_UI_BROWSER_PATH (exe).
 * No game/system files are read or changed; all IPC and file-picker results are mock.
 */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createServer } from 'vite';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const playwrightPath = process.env.PLAYWRIGHT_MODULE_PATH || 'C:\\Users\\Administrator\\.agents\\skills\\browser-debugging\\scripts\\node_modules\\playwright';
const { chromium } = await import(pathToFileURL(path.join(playwrightPath, 'index.mjs')).href);
const { expect } = await import(pathToFileURL(path.join(playwrightPath, 'test.mjs')).href);
expect.setTimeout?.(6000);
const output = path.join(root, 'artifacts', 'ui-verification', new Date().toISOString().replace(/[:.]/g, '-'));
await fs.mkdir(output, { recursive: true });
const results = [];
let browser;
const server = await createServer({ root, configFile: path.join(root, 'vite.config.js'), server: { host: '127.0.0.1', port: 1431, strictPort: true, hmr: false }, plugins: [{ name: 'tn-isolated-ui-fixture', transformIndexHtml: { order: 'pre', handler: html => html.replace('src="/src/main.tsx"', 'src="/scripts/verify-ui.fixture.mjs"') } }] });
const ui = page => ({ session: page.getByRole('region', { name: '测试会话' }), capture: page.getByRole('region', { name: '采集与对比' }), profile: page.getByRole('region', { name: '游戏配置' }), nav: page.getByRole('navigation', { name: '主导航' }) });
const control = (page, fn, arg) => page.evaluate(fn, arg);
const callCount = (page, command) => control(page, command => window.__TN_TEST__.state.calls.filter(call => call.command === command).length, command);
const failCommand = (page, command, error) => control(page, ({ command, error }) => { if (error) window.__TN_TEST__.state.failures[command] = error; else delete window.__TN_TEST__.state.failures[command]; }, { command, error });
const plan = (page, command, value) => control(page, ({ command, value }) => window.__TN_TEST__.plan(command, value), { command, value });
const held = (page, key) => expect.poll(() => control(page, key => !!window.__TN_TEST__.state.held[key], key)).toBe(true);
const release = (page, key, error) => control(page, ({ key, error }) => window.__TN_TEST__.release(key, error), { key, error });
async function ready(page) {
    await expect(ui(page).nav.getByRole('button', { name: '设置', exact: true })).toBeEnabled();
    await expect(ui(page).profile.getByLabel('配置文件', { exact: true })).not.toHaveValue('');
}
async function refresh(page) {
    const before = await callCount(page, 'tn_get_status');
    await page.getByRole('button', { name: '刷新', exact: true }).click();
    await expect.poll(() => callCount(page, 'tn_get_status')).toBeGreaterThan(before);
    await expect(page.getByRole('button', { name: '刷新', exact: true })).toBeEnabled();
}
async function gameRunning(page, running = true) {
    await control(page, running => window.__TN_TEST__.setGame(running), running);
    await refresh(page);
    await expect(page.getByText(running ? '永劫无间运行中 · 1 个进程' : '永劫无间未运行', { exact: true })).toBeVisible();
}
async function startSession(page) {
    await gameRunning(page);
    await ui(page).session.getByRole('button', { name: '开始会话' }).click();
    await expect(ui(page).session.getByRole('button', { name: '停止并还原' })).toBeEnabled();
}
async function snapshot(page, name) {
    const file = `${name}.png`;
    await page.screenshot({ path: path.join(output, file), animations: 'disabled' });
    return file;
}
async function check(name, run, options = {}) {
    const context = await browser.newContext({ viewport: options.viewport || { width: 900, height: 600 }, locale: 'zh-CN', reducedMotion: 'reduce' });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    const started = Date.now();
    try {
        await page.goto(`http://127.0.0.1:1431/${options.query || ''}`);
        if (!options.skipReady) await ready(page);
        const evidence = await run(page);
        assert.deepEqual(errors, [], 'Unhandled browser runtime errors');
        assert.deepEqual(await control(page, () => window.__TN_TEST__.state.unexpected), [], 'Unexpected IPC calls require an explicit fixture');
        const statusCalls = await callCount(page, 'tn_get_status');
        assert.ok(statusCalls < 50, `Unexpected status loop: ${statusCalls} calls`);
        results.push({ name, passed: true, elapsed_ms: Date.now() - started, evidence: evidence || [], status_calls: statusCalls });
        console.log(`PASS ${name}`);
    } catch (error) {
        const image = await snapshot(page, `failed-${results.length + 1}`).catch(() => null);
        results.push({ name, passed: false, elapsed_ms: Date.now() - started, error: String(error.stack || error), runtime_errors: errors, screenshot: image });
        console.error(`FAIL ${name}: ${error.message}`);
    } finally { await context.close(); }
}

try {
    await server.listen();
    browser = await chromium.launch({ headless: true, executablePath: process.env.TN_UI_BROWSER_PATH || 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe' });

    await check('初始化失败不会被后台进程扫描清除', async page => {
        await expect(page.getByRole('heading', { name: '初始化失败' })).toBeVisible();
        await expect.poll(() => callCount(page, 'get_processes')).toBeGreaterThan(0);
        await expect(page.getByText('UI fixture CPU unavailable', { exact: true })).toBeVisible();
        await expect(page.getByRole('button', { name: '重试', exact: true })).toBeEnabled();
    }, { query: '?initFail=1', skipReady: true });

    await check('首次状态读取失败和恢复', async page => {
        await expect(page.getByText(/状态读取失败：UI fixture status unavailable/)).toBeVisible();
        await expect(ui(page).nav.getByRole('button', { name: '设置', exact: true })).toBeDisabled();
        await failCommand(page, 'tn_get_status', null);
        await refresh(page);
        await ready(page);
    }, { query: '?statusFail=1', skipReady: true });

    await check('空状态、默认基线、键盘导航及900×600布局', async page => {
        await expect(ui(page).session.getByRole('button', { name: '开始会话' })).toBeDisabled();
        await expect(ui(page).session.getByRole('radio', { name: /原始状态/ })).toBeChecked();
        await expect(ui(page).capture.getByRole('button', { name: '开始采集' })).toBeDisabled();
        await expect(page.getByText('可用内存不足 2 GB。关闭不需要的程序后再采集，避免内存压力影响结果。')).toBeVisible();
        const layout = await page.locator('.tn-workspace-grid').evaluate(element => ({ cols: getComputedStyle(element).gridTemplateColumns.split(' ').length, width: document.documentElement.scrollWidth, viewport: innerWidth }));
        assert.equal(layout.cols, 2); assert.ok(layout.width <= layout.viewport);
        await ui(page).nav.getByRole('button', { name: '性能工作台' }).focus();
        await page.keyboard.press('Tab');
        await expect(ui(page).nav.getByRole('button', { name: '通用调度' })).toBeFocused();
        return [await snapshot(page, '900x600-empty')];
    });

    await check('会话候选开始、重复点击锁和恢复失败重试', async page => {
        await gameRunning(page);
        await ui(page).session.getByRole('radio', { name: /提高游戏优先级/ }).check();
        await plan(page, 'tn_start_session', { kind: 'hold', key: 'session-start' });
        await ui(page).session.getByRole('button', { name: '开始会话' }).click();
        await held(page, 'session-start');
        await expect(ui(page).session.getByRole('button', { name: '开始会话' })).toBeDisabled();
        await expect(ui(page).nav.getByRole('button', { name: '设置', exact: true })).toBeDisabled();
        assert.equal(await callCount(page, 'tn_start_session'), 1);
        assert.equal(await control(page, () => window.__TN_TEST__.state.calls.find(item => item.command === 'tn_start_session').args.request.preset), 'priority_above_normal');
        await release(page, 'session-start');
        await expect(ui(page).session.getByRole('button', { name: '停止并还原' })).toBeEnabled();
        await control(page, () => { window.__TN_TEST__.state.status.session = { ...window.__TN_TEST__.state.status.session, state: 'restore_failed', errors: ['fixture：进程权限不足，还原待重试'] }; });
        await refresh(page);
        await expect(ui(page).session.getByRole('button', { name: '重试还原' })).toBeEnabled();
        await ui(page).session.getByRole('button', { name: '重试还原' }).click();
        await expect(ui(page).session.getByText('会话已结束，调度状态已还原。')).toBeVisible();
        await expect(ui(page).session.getByRole('button', { name: '开始会话' })).toBeEnabled();
    });

    await check('会话拒绝遇到旧轮询仍暂停新操作', async page => {
        await gameRunning(page);
        await plan(page, 'tn_get_status', { kind: 'hold', key: 'old-status' });
        await page.getByRole('button', { name: '刷新', exact: true }).click();
        await held(page, 'old-status');
        await plan(page, 'tn_start_session', { kind: 'reject', error: 'fixture：开始命令响应丢失' });
        await ui(page).session.getByRole('button', { name: '开始会话' }).click();
        await expect(page.getByText(/会话操作未确认/)).toBeVisible();
        await expect(ui(page).session.getByRole('button', { name: '开始会话' })).toBeDisabled();
        await release(page, 'old-status');
        await expect(page.getByRole('button', { name: '刷新', exact: true })).toBeEnabled();
        await expect(ui(page).session.getByRole('button', { name: '开始会话' })).toBeDisabled();
        await refresh(page);
        await expect(ui(page).session.getByRole('button', { name: '开始会话' })).toBeEnabled();
    });

    await check('预览只读、输入变化失效、游戏运行禁止写入', async page => {
        const { profile } = ui(page);
        await control(page, () => window.__TN_TEST__.state.dialogs.push('C:\\TN-UI-Fixture\\selected\\QualitySettingsData.txt'));
        await profile.getByRole('button', { name: '选择文件' }).click();
        await expect(profile.getByLabel('配置文件', { exact: true })).toHaveValue('C:\\TN-UI-Fixture\\selected\\QualitySettingsData.txt');
        await profile.getByLabel('帧率上限', { exact: true }).fill('29');
        await profile.getByRole('button', { name: '预览变更' }).click();
        await expect(profile.getByText('帧率上限需为 30–1000 的整数，留空表示不限。')).toBeVisible();
        assert.equal(await callCount(page, 'tn_preview_game_profile'), 0);
        await profile.getByLabel('帧率上限', { exact: true }).fill('120');
        await profile.getByRole('button', { name: '预览变更' }).click();
        await expect(profile.getByRole('heading', { name: '变更预览' })).toBeVisible();
        assert.equal(await callCount(page, 'tn_apply_game_profile'), 0);
        await profile.getByLabel('帧率上限', { exact: true }).fill('144');
        await expect(profile.getByRole('button', { name: '备份并应用' })).toHaveCount(0);
        await profile.getByRole('button', { name: '预览变更' }).click();
        await profile.getByRole('combobox', { name: '候选配置', exact: true }).selectOption('competitive');
        await expect(profile.getByRole('button', { name: '备份并应用' })).toHaveCount(0);
        await profile.getByRole('button', { name: '预览变更' }).click();
        await profile.getByLabel('配置文件', { exact: true }).fill('C:\\TN-UI-Fixture\\other\\QualitySettingsData.txt');
        await expect(profile.getByRole('button', { name: '备份并应用' })).toHaveCount(0);
        await gameRunning(page);
        await profile.getByRole('button', { name: '预览变更' }).click();
        await expect(profile.getByRole('button', { name: '备份并应用' })).toBeDisabled();
        await gameRunning(page, false);
        await expect(profile.getByRole('button', { name: '备份并应用' })).toBeEnabled();
        return [await snapshot(page, '900x600-config-preview')];
    });

    await check('配置哈希冲突、应用回执和备份还原', async page => {
        const { profile } = ui(page);
        await profile.getByRole('button', { name: '预览变更' }).click();
        await control(page, () => { window.__TN_TEST__.state.fileHash = 'changed-after-preview'; });
        await profile.getByRole('button', { name: '备份并应用' }).click();
        await expect(profile.getByText('配置文件已变化，请重新预览', { exact: true })).toBeVisible();
        assert.equal(await control(page, () => window.__TN_TEST__.state.backups.length), 0);
        await profile.getByRole('button', { name: '预览变更' }).click();
        await profile.getByRole('button', { name: '备份并应用' }).click();
        await expect(profile.getByText('已应用 1 项变更，原始配置已备份。')).toBeVisible();
        await profile.locator('summary').filter({ hasText: '配置备份' }).click();
        await expect(profile.getByRole('button', { name: '还原', exact: true })).toBeEnabled();
        await gameRunning(page);
        await expect(profile.getByRole('button', { name: '还原', exact: true })).toBeDisabled();
        await gameRunning(page, false);
        await plan(page, 'tn_restore_game_profile', { kind: 'reject', error: 'fixture：备份还原冲突' });
        await profile.getByRole('button', { name: '还原', exact: true }).click();
        await expect(profile.getByText('fixture：备份还原冲突', { exact: true })).toBeVisible();
        await expect(profile.getByRole('button', { name: '还原', exact: true })).toBeEnabled();
        await profile.getByRole('button', { name: '还原', exact: true }).click();
        await expect(profile.getByText('游戏配置已从原始备份还原。')).toBeVisible();
        await expect(profile.getByText('已还原', { exact: true })).toBeVisible();
    });

    await check('采集校验、工具失败、开始与取消全流程', async page => {
        await startSession(page);
        const { capture, session } = ui(page);
        await capture.getByRole('button', { name: '开始采集' }).click();
        await expect(capture.getByText('填写可重复的测试场景，例如同一段回放和起止位置。')).toBeVisible();
        await capture.getByLabel('测试场景', { exact: true }).fill('同一回放 10–70 秒');
        await capture.getByLabel('时长 / 秒', { exact: true }).fill('29');
        await capture.getByRole('button', { name: '开始采集' }).click();
        await expect(capture.getByText('采集时长为 30–180 秒，预热为 0–30 秒。')).toBeVisible();
        assert.equal(await callCount(page, 'tn_start_capture'), 0);
        await capture.getByLabel('时长 / 秒', { exact: true }).fill('60');
        await expect(capture.getByRole('combobox', { name: '采集模式', exact: true })).toHaveValue('application');
        await expect(capture.getByText('不含显示和 GPU 数据', { exact: true })).toBeVisible();
        await capture.getByRole('combobox', { name: '采集模式', exact: true }).selectOption('full');
        await expect(capture.getByText('不含显示和 GPU 数据', { exact: true })).toHaveCount(0);
        await plan(page, 'tn_start_capture', { kind: 'reject', error: 'fixture：PresentMon 不存在' });
        await capture.getByRole('button', { name: '开始采集' }).click();
        await expect(capture.getByText('fixture：PresentMon 不存在', { exact: true })).toBeVisible();
        await expect(capture.getByRole('button', { name: '开始采集' })).toBeEnabled();
        assert.equal(await control(page, () => window.__TN_TEST__.state.calls.find(item => item.command === 'tn_start_capture').args.request.collection_mode), 'full');
        await capture.getByRole('combobox', { name: '采集模式', exact: true }).selectOption('application');
        await expect(capture.getByText('不含显示和 GPU 数据', { exact: true })).toBeVisible();
        await capture.getByRole('button', { name: '开始采集' }).click();
        assert.equal(await control(page, () => window.__TN_TEST__.state.calls.filter(item => item.command === 'tn_start_capture').at(-1).args.request.collection_mode), 'application');
        await expect(capture.getByRole('button', { name: '预热中', exact: true })).toBeDisabled();
        await expect(capture.getByRole('combobox', { name: '采集模式', exact: true })).toBeDisabled();
        await expect(session.getByRole('button', { name: '停止并还原' })).toBeDisabled();
        await expect(capture.getByLabel('测试场景', { exact: true })).toBeDisabled();
        await control(page, () => { window.__TN_TEST__.state.capture.state = 'capturing'; });
        await expect(capture.getByRole('button', { name: '采集中', exact: true })).toBeDisabled();
        await capture.getByRole('button', { name: '取消采集' }).click();
        await expect(capture.getByRole('button', { name: '等待采集退出' })).toBeDisabled();
        await expect(session.getByRole('button', { name: '停止并还原' })).toBeDisabled();
        await control(page, () => { const t = window.__TN_TEST__; t.state.records.push(t.record('cancelled-record', { status: 'cancelled', analysis: null, error: 'fixture：已取消，未生成指标' })); t.state.capture = { ...t.state.capture, state: 'cancelled', benchmark_id: 'cancelled-record', error: 'fixture：已取消，未生成指标' }; });
        await expect(capture.getByRole('button', { name: '开始采集' })).toBeEnabled();
        await expect(session.getByRole('button', { name: '停止并还原' })).toBeEnabled();
        await expect(capture.getByLabel('cancelled-record 的对比组')).toBeDisabled();
        await expect(capture.getByRole('row').filter({ hasText: 'cancelled-record' })).toContainText('未记录');
        assert.equal(await callCount(page, 'tn_cancel_capture'), 1);
    });

    await check('采集拒绝与旧状态轮询竞态', async page => {
        await startSession(page);
        const { capture, session } = ui(page);
        await capture.getByLabel('测试场景', { exact: true }).fill('UI fixture replay');
        await plan(page, 'tn_capture_status', { kind: 'hold', key: 'old-capture' });
        await held(page, 'old-capture');
        await plan(page, 'tn_start_capture', { kind: 'reject', error: 'fixture：采集命令响应丢失' });
        await capture.getByRole('button', { name: '开始采集' }).click();
        await expect(capture.getByText(/采集操作未确认/)).toBeVisible();
        await expect(capture.getByRole('button', { name: '开始采集' })).toBeDisabled();
        await expect(session.getByRole('button', { name: '停止并还原' })).toBeDisabled();
        await failCommand(page, 'tn_capture_status', 'fixture：状态服务不可用');
        await release(page, 'old-capture');
        await expect(capture.getByRole('button', { name: '开始采集' })).toBeDisabled();
        await failCommand(page, 'tn_capture_status', null);
        await expect(capture.getByRole('button', { name: '开始采集' })).toBeEnabled();
    });

    await check('CSV取消选择、待处理锁、失败和成功导入', async page => {
        const { capture, nav } = ui(page);
        await capture.getByLabel('测试场景', { exact: true }).fill('fixture 导入场景');
        await plan(page, 'plugin:dialog|open', { kind: 'hold', key: 'import-dialog' });
        await capture.getByRole('button', { name: '导入 CSV' }).click();
        await held(page, 'import-dialog');
        await expect(nav.getByRole('button', { name: '设置', exact: true })).toBeDisabled();
        await expect(capture.getByRole('button', { name: '导入 CSV' })).toBeDisabled();
        await release(page, 'import-dialog');
        await expect(capture.getByRole('button', { name: '导入 CSV' })).toBeEnabled();
        assert.equal(await callCount(page, 'tn_import_capture'), 0);
        await control(page, () => window.__TN_TEST__.state.dialogs.push('C:\\TN-UI-Fixture\\bad.csv'));
        await plan(page, 'tn_import_capture', { kind: 'reject', error: 'fixture：CSV 缺少帧时间列' });
        await capture.getByRole('button', { name: '导入 CSV' }).click();
        await expect(capture.getByText('fixture：CSV 缺少帧时间列', { exact: true })).toBeVisible();
        await capture.getByLabel('采集名称', { exact: true }).fill('导入记录 1');
        await control(page, () => window.__TN_TEST__.state.dialogs.push('C:\\TN-UI-Fixture\\good.csv'));
        await capture.getByRole('button', { name: '导入 CSV' }).click();
        await expect(capture.getByLabel('导入记录 1 的对比组')).toBeEnabled();
        await expect(capture.getByText('帧类型未核验', { exact: true })).toBeVisible();
        await expect(nav.getByRole('button', { name: '设置', exact: true })).toBeEnabled();
    });

    await check('按序配对、重分组、后端结论门槛与证据不一致', async page => {
        await control(page, () => { const t = window.__TN_TEST__; t.state.records = ['B1', 'C1', 'B2', 'C2', 'B3', 'C3'].map(id => t.record(id)); t.state.records[0].analysis.frame_type_coverage = 'reported_application'; t.state.records.push(t.record('failed-record', { status: 'failed', analysis: null })); });
        const { capture } = ui(page);
        await capture.getByRole('button', { name: '刷新采集记录' }).click();
        await expect(capture.getByLabel('failed-record 的对比组')).toBeDisabled();
        await expect(capture.getByText('应用帧口径', { exact: true })).toBeVisible();
        await capture.getByLabel('B1 的对比组').selectOption('baseline');
        await expect(capture.getByRole('button', { name: '配对比较' })).toBeDisabled();
        await capture.getByLabel('C1 的对比组').selectOption('candidate');
        await capture.getByRole('button', { name: '配对比较' }).click();
        await expect(capture.getByText('暂不能下结论', { exact: true })).toBeVisible();
        await expect(capture.getByText('至少需要 3 对记录。', { exact: true })).toBeVisible();
        await capture.getByLabel('B1 的对比组').selectOption('candidate');
        await expect(capture.getByText('对比结果', { exact: true })).toHaveCount(0);
        await expect(capture.getByText('基线 0 / 候选 2', { exact: true })).toBeVisible();
        await capture.getByLabel('B1 的对比组').selectOption('baseline');
        for (const i of [2, 3]) { await capture.getByLabel(`B${i} 的对比组`).selectOption('baseline'); await capture.getByLabel(`C${i} 的对比组`).selectOption('candidate'); }
        await capture.getByRole('button', { name: '配对比较' }).click();
        await expect(capture.getByText('满足结论条件', { exact: true })).toBeVisible();
        assert.deepEqual(await control(page, () => window.__TN_TEST__.state.calls.filter(item => item.command === 'tn_compare_benchmarks').at(-1).args), { baselineIds: ['B1', 'B2', 'B3'], candidateIds: ['C1', 'C2', 'C3'] });
        await control(page, () => { window.__TN_TEST__.state.comparable = false; });
        await capture.getByRole('button', { name: '配对比较' }).click();
        await expect(capture.getByText('暂不能下结论', { exact: true })).toBeVisible();
        await expect(capture.getByText('场景证据不一致。', { exact: true })).toBeVisible();
        await expect(capture.getByText('平均 FPS 变化', { exact: true })).toHaveCount(0);
        return [await snapshot(page, '900x600-comparison')];
    });

    await check('设置页后台状态失败返回工作台并禁用写入', async page => {
        await ui(page).nav.getByRole('button', { name: '设置', exact: true }).click();
        await expect(ui(page).nav.getByRole('button', { name: '设置', exact: true })).toHaveAttribute('aria-current', 'page');
        await failCommand(page, 'tn_get_status', 'fixture：后台状态读取失败');
        await expect(ui(page).nav.getByRole('button', { name: '性能工作台' })).toHaveAttribute('aria-current', 'page');
        await expect(page.getByText(/状态读取失败：fixture：后台状态读取失败/)).toBeVisible();
        await expect(ui(page).nav.getByRole('button', { name: '设置', exact: true })).toBeDisabled();
        await ui(page).profile.getByRole('button', { name: '预览变更' }).click();
        await expect(ui(page).profile.getByRole('button', { name: '备份并应用' })).toBeDisabled();
        await failCommand(page, 'tn_get_status', null);
        await refresh(page);
        await expect(ui(page).profile.getByRole('button', { name: '备份并应用' })).toBeEnabled();
    });

    await check('800×500单列、长路径、表格和键盘滚动可达', async page => {
        const { profile, capture } = ui(page);
        const layout = await page.locator('.tn-workspace-grid').evaluate(element => ({ cols: getComputedStyle(element).gridTemplateColumns.split(' ').length, width: document.documentElement.scrollWidth, viewport: innerWidth }));
        assert.equal(layout.cols, 1); assert.ok(layout.width <= layout.viewport);
        const shots = [await snapshot(page, '800x500-empty')];
        await profile.getByLabel('配置文件', { exact: true }).fill(`C:\\TN-UI-Fixture\\${'非常长的测试路径'.repeat(25)}\\QualitySettingsData.txt`);
        await profile.getByRole('button', { name: '预览变更' }).click();
        await profile.getByRole('button', { name: '备份并应用' }).focus();
        await expect(profile.getByRole('button', { name: '备份并应用' })).toBeFocused();
        assert.ok(await profile.getByRole('button', { name: '备份并应用' }).evaluate(element => { const box = element.getBoundingClientRect(); return box.top >= 0 && box.bottom <= innerHeight; }));
        shots.push(await snapshot(page, '800x500-config-preview'));
        await control(page, () => { const t = window.__TN_TEST__; t.state.records = Array.from({ length: 12 }, (_, index) => t.record(`record-${index}`, { label: `记录${index}-${'较长测试名称'.repeat(10)}`, raw_csv_path: `C:\\TN-UI-Fixture\\${'long-path-'.repeat(40)}\\raw.csv` })); });
        await capture.getByRole('button', { name: '刷新采集记录' }).click();
        await expect(capture.locator('.tn-records-table tbody tr')).toHaveCount(12);
        await capture.locator('.tn-record-name').first().click();
        await capture.locator('.tn-record-detail > summary').click();
        await capture.locator('.tn-record-paths').scrollIntoViewIfNeeded();
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
        assert.ok(await capture.locator('.tn-records-table').evaluate(element => element.scrollHeight > element.clientHeight));
        shots.push(await snapshot(page, '800x500-record-details'));
        return shots;
    }, { viewport: { width: 800, height: 500 } });

    await check('退出恢复错误和自动调度错误可见且不挤掉主区域', async page => {
        await ui(page).nav.getByRole('button', { name: '设置', exact: true }).click();
        await control(page, async () => { const t = window.__TN_TEST__; await t.emit('tn-restore-error', Array.from({ length: 40 }, (_, index) => `PID ${index + 1000} fixture 恢复失败`).join('\n')); await t.emit('auto-enforcement-status', { enabled: false, ok: false, error: 'fixture：自动调度还原失败' }); });
        await expect(ui(page).nav.getByRole('button', { name: '性能工作台' })).toHaveAttribute('aria-current', 'page');
        await expect(page.getByText(/退出已阻止，还原未完成/)).toBeVisible();
        const dimensions = await page.locator('.tn-global-errors').evaluate(element => ({ height: element.clientHeight, scrollHeight: element.scrollHeight, mainHeight: element.nextElementSibling.clientHeight, viewport: innerHeight }));
        assert.ok(dimensions.height <= dimensions.viewport * 0.32 + 1);
        assert.ok(dimensions.scrollHeight > dimensions.height);
        assert.ok(dimensions.mainHeight > 100);
        const shots = [await snapshot(page, '800x500-restore-error')];
        await page.getByRole('button', { name: '关闭退出错误提示' }).click();
        await expect(page.getByText('自动调度：fixture：自动调度还原失败', { exact: true })).toBeVisible();
        await control(page, () => window.__TN_TEST__.emit('auto-enforcement-status', { enabled: false, ok: true, error: null }));
        await expect(page.locator('.tn-global-errors')).toHaveCount(0);
        return shots;
    }, { viewport: { width: 800, height: 500 } });
} catch (error) {
    results.push({ name: '测试环境启动或调度', passed: false, error: String(error.stack || error) });
    console.error(error.message);
} finally {
    await browser?.close();
    await server.close();
    const summary = { scope: 'Real React DOM interaction in isolated headless Edge + mockIPC. Not native-window, real IPC, ETW, game-file, performance or release acceptance.', generated_at: new Date().toISOString(), output, passed: results.filter(item => item.passed).length, failed: results.filter(item => !item.passed).length, results };
    await fs.writeFile(path.join(output, 'report.json'), JSON.stringify(summary, null, 2));
    await fs.writeFile(path.join(output, 'report.md'), `# 前端独立交互回归\n\n${summary.scope}\n\n通过 ${summary.passed}，失败 ${summary.failed}。\n\n| 用例 | 结果 |\n| --- | --- |\n${results.map(item => `| ${item.name} | ${item.passed ? '通过' : '失败'} |`).join('\n')}\n\n截图中的硬件、进程、文件与指标全部来自明确的 UI 测试夹具。\n`);
    console.log(JSON.stringify({ passed: summary.passed, failed: summary.failed, output }));
    if (!results.length || summary.failed) process.exitCode = 1;
}
