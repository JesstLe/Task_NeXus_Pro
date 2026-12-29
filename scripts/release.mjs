import fs from 'node:fs/promises';
import { createReadStream } from 'node:fs';
import { createHash } from 'node:crypto';
import path from 'node:path';

const mode = process.argv[2];
if (!mode || !['installer', 'portable'].includes(mode)) {
  console.error('Usage: node scripts/release.mjs <installer|portable>');
  process.exit(1);
}

const rootDir = path.resolve(process.cwd());
const tauriTargetDir = path.join(rootDir, 'src-tauri', 'target');
const outDir = path.join(rootDir, 'release', mode);
const packageJsonPath = path.join(rootDir, 'package.json');
const presentMonSha256 = 'b2a706bc6ad475749e3b7e3409263aa1e6906d45bdcf993f6dbc0f660188f1af';

async function ensureDir(p) {
  await fs.mkdir(p, { recursive: true });
}

async function fileExists(p) {
  try {
    await fs.access(p);
    return true;
  } catch {
    return false;
  }
}

async function walk(dir) {
  const entries = await fs.readdir(dir, { withFileTypes: true });
  const results = [];
  for (const e of entries) {
    const full = path.join(dir, e.name);
    if (e.isDirectory()) {
      results.push(...(await walk(full)));
    } else if (e.isFile()) {
      results.push(full);
    }
  }
  return results;
}

async function copyFile(src, destDir) {
  const base = path.basename(src);
  const dest = path.join(destDir, base);
  await fs.copyFile(src, dest);
  return dest;
}

async function readPackageVersion() {
  const text = await fs.readFile(packageJsonPath, 'utf-8');
  const pkg = JSON.parse(text);
  const v = String(pkg?.version || '').trim();
  return v || null;
}

async function sha256(file) {
  const hash = createHash('sha256');
  for await (const chunk of createReadStream(file)) hash.update(chunk);
  return hash.digest('hex');
}

async function requireFile(file) {
  const stat = await fs.stat(file).catch(() => null);
  if (!stat?.isFile() || stat.size === 0) {
    throw new Error(`required release file missing or empty: ${file}`);
  }
}

async function packagePortable() {
  const version = await readPackageVersion();
  if (!version || !/^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$/.test(version)) {
    throw new Error('package.json must contain a valid release version');
  }
  const versionDir = path.join(outDir, version);
  const exe = path.join(tauriTargetDir, 'release', 'task-nexus.exe');
  const toolDir = path.join(rootDir, 'tools', 'presentmon');
  const docsDir = path.join(rootDir, 'docs', 'performance');
  const payload = [{ source: exe, relative: 'TaskNexus.exe' },
    { source: path.join(tauriTargetDir, 'release', 'tn-cli.exe'), relative: 'tn-cli.exe' }];
  for (const name of ['PresentMon.exe', 'LICENSE.txt', 'README.md']) {
    payload.push({ source: path.join(toolDir, name), relative: `tools/presentmon/${name}` });
  }
  const docs = await walk(docsDir);
  if (docs.length === 0) throw new Error(`performance documentation is empty: ${docsDir}`);
  for (const source of docs) {
    payload.push({ source, relative: `docs/performance/${path.relative(docsDir, source).split(path.sep).join('/')}` });
  }
  payload.sort((a, b) => a.relative.localeCompare(b.relative, 'en'));

  // Validate every input before changing a previous build of this version.
  for (const item of payload) {
    await requireFile(item.source);
    item.hash = await sha256(item.source);
    if (item.relative === 'tools/presentmon/PresentMon.exe' && item.hash !== presentMonSha256) {
      throw new Error(`PresentMon SHA256 mismatch: expected ${presentMonSha256}, got ${item.hash}`);
    }
  }

  const manifestName = 'SHA256SUMS.txt';
  const manifestTempName = `${manifestName}.tmp`;
  const expectedFiles = new Set([...payload.map(item => item.relative), manifestName, manifestTempName]);
  if (await fileExists(versionDir)) {
    const existing = await walk(versionDir);
    const unexpected = existing.map(file => path.relative(versionDir, file).split(path.sep).join('/'))
      .filter(relative => !expectedFiles.has(relative));
    if (unexpected.length) {
      throw new Error(`portable output contains files outside this build; no files changed: ${unexpected.join(', ')}`);
    }
  }

  await ensureDir(versionDir);
  const manifestPath = path.join(versionDir, manifestName);
  // A failed copy must not leave an older manifest looking like a completed package.
  await fs.rm(manifestPath, { force: true });
  const lines = [];
  for (const item of payload) {
    const dest = path.join(versionDir, item.relative);
    await ensureDir(path.dirname(dest));
    await fs.copyFile(item.source, dest);
    const copiedHash = await sha256(dest);
    if (copiedHash !== item.hash) {
      throw new Error(`copied release file failed SHA256 verification: ${item.relative}`);
    }
    lines.push(`${copiedHash}  ${item.relative}`);
  }
  const manifestTempPath = path.join(versionDir, manifestTempName);
  await fs.writeFile(manifestTempPath, `${lines.join('\n')}\n`, 'utf-8');
  await fs.rename(manifestTempPath, manifestPath);
  console.log(`portable: ${path.join(versionDir, 'TaskNexus.exe')}`);
  console.log(`portable: ${manifestPath} (${payload.length} verified files)`);
}

async function main() {
  await ensureDir(outDir);
  const targetExists = await fileExists(tauriTargetDir);
  if (!targetExists) {
    throw new Error(`target directory not found: ${tauriTargetDir}`);
  }

  if (mode === 'portable') {
    await packagePortable();
    return;
  }

  const bundleDir = path.join(tauriTargetDir, 'release', 'bundle');
  if (!(await fileExists(bundleDir))) {
    throw new Error(`bundle directory not found: ${bundleDir}`);
  }
  const files = await walk(bundleDir);
  const installers = files.filter((p) => {
    const lower = p.toLowerCase();
    return lower.endsWith('.msi') || (lower.endsWith('.exe') && lower.includes('setup'));
  });
  if (installers.length === 0) {
    throw new Error(`no installer found under: ${bundleDir}`);
  }
  const copied = [];
  for (const f of installers) {
    copied.push(await copyFile(f, outDir));
  }
  for (const p of copied) console.log(`installer: ${p}`);
}

main().catch((e) => {
  console.error(e?.stack || String(e));
  process.exit(1);
});
