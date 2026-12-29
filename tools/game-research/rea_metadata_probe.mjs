/** Pinned, static REA parser cross-check. Does not register MCP or run the game. */
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFile, writeFile, mkdir } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { dirname, resolve, relative, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { spawnSync } from 'node:child_process';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const out = join(root, 'artifacts/game-research/rea');
const lockPath = join(root, 'tools/game-research/rea-source-lock.json');
const sourceBase = join(out, 'upstream-source');
const runtime = join(out, 'runtime');
const build = join(runtime, 'upstream-dist');
const game = 'D:/Games/yjwj/Naraka/program';
const lock = JSON.parse(await readFile(lockPath, 'utf8'));
const args = process.argv.slice(2);
assert(args.every(a => a === '--fetch-sources'), 'Only --fetch-sources is supported');
const digest = (b, algorithm = 'sha256') => createHash(algorithm).update(b).digest('hex');
const rel = p => relative(root, p).replaceAll('\\', '/');
const save = async (name, data) => writeFile(join(out, name), JSON.stringify(data, null, 2) + '\n');
await mkdir(out, { recursive: true });

// Download only named, immutable sources; authenticate before saving or using them.
for (const item of lock.files) {
  assert(!item.path.includes('..') && !item.path.startsWith('/'));
  const dest = join(sourceBase, item.path);
  let bytes;
  try { bytes = await readFile(dest); }
  catch (e) {
    if (e.code !== 'ENOENT' || !args.includes('--fetch-sources')) throw e;
    const response = await fetch(`https://raw.githubusercontent.com/morluto/rea/${lock.commit}/${item.path}`, { signal: AbortSignal.timeout(30000) });
    assert(response.ok, `Source HTTP ${response.status}: ${item.path}`);
    bytes = Buffer.from(await response.arrayBuffer());
    assert.equal(digest(bytes), item.sha256);
    await mkdir(dirname(dest), { recursive: true });
    await writeFile(dest, bytes, { flag: 'wx' });
  }
  assert.equal(digest(bytes), item.sha256, `Source SHA256: ${item.path}`);
  assert.equal(digest(Buffer.concat([Buffer.from(`blob ${bytes.length}\0`), bytes]), 'sha1'), item.github_blob_sha1, `Git blob: ${item.path}`);
}

const requireProject = createRequire(join(root, 'package.json'));
const tsPath = requireProject.resolve('typescript');
const ts = requireProject('typescript');
const compileOptions = { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022, verbatimModuleSyntax: false };
const compiled = [];
await mkdir(build, { recursive: true });
await writeFile(join(build, 'package.json'), '{"private":true,"type":"module"}\n');
for (const item of lock.files.filter(f => f.path.endsWith('.ts'))) {
  const text = await readFile(join(sourceBase, item.path), 'utf8');
  const result = ts.transpileModule(text, { compilerOptions: compileOptions, fileName: item.path, reportDiagnostics: true });
  const errors = result.diagnostics?.filter(d => d.category === ts.DiagnosticCategory.Error) ?? [];
  assert.equal(errors.length, 0, JSON.stringify(errors));
  const dest = join(build, item.path.replace(/\.ts$/, '.js'));
  // Admit the complete static import graph; reject added runtime or dynamic loading.
  const ast = ts.createSourceFile(dest, result.outputText, ts.ScriptTarget.ES2022, true, ts.ScriptKind.JS);
  const imports = [];
  const walk = node => {
    if (ts.isImportDeclaration(node) || (ts.isExportDeclaration(node) && node.moduleSpecifier)) {
      const specifier = node.moduleSpecifier.text;
      imports.push(specifier);
      if (specifier.startsWith('.')) {
        const source = relative(build, resolve(dirname(dest), specifier)).replaceAll('\\', '/').replace(/\.js$/, '.ts');
        assert(lock.files.some(f => f.path === source), `Unpinned import: ${source}`);
      } else assert(['zod', 'node:path'].includes(specifier), `Unexpected import: ${specifier}`);
    }
    if (ts.isCallExpression(node)) assert(node.expression.kind !== ts.SyntaxKind.ImportKeyword && node.expression.getText(ast) !== 'require', 'Dynamic loading is not admitted');
    ts.forEachChild(node, walk);
  };
  walk(ast);
  await mkdir(dirname(dest), { recursive: true });
  await writeFile(dest, result.outputText);
  compiled.push({ source: item.path, output: rel(dest), sha256: digest(result.outputText), imports });
}
const requireRuntime = createRequire(join(runtime, 'package.json'));
const zod = JSON.parse(await readFile(requireRuntime.resolve('zod/package.json'), 'utf8'));
assert.equal(zod.version, '4.4.3');
const decoder = await import(pathToFileURL(join(build, 'src/il2cpp/Il2cppMetadataFile.js')).href);
const fixtures = await import(pathToFileURL(join(build, 'tests/fixtures/il2cpp/metadata.js')).href);
const controls = [];
const fixtureFiles = [];
const collections = ['images', 'types', 'methods', 'fields', 'properties', 'events', 'parameters', 'string_literals'];
const reject = (label, bytes, expected) => {
  let failure;
  try { decoder.readIl2cppMetadata(bytes); } catch (e) { failure = e; }
  assert.equal(failure?.name, 'Il2cppMetadataFormatFailure', label);
  assert.equal(failure.reason, expected, label);
  controls.push({ label, result: 'expected-rejection', reason: failure.reason, kind: failure.kind, sha256: digest(bytes), bytes: bytes.length });
};
await mkdir(join(out, 'controls'), { recursive: true });
for (const version of [24, 27, 29, 31, 39]) {
  const fixture = fixtures.createIl2cppMetadataFixture({ version });
  const parsed = decoder.readIl2cppMetadata(fixture.bytes);
  assert.deepEqual(parsed.images, fixtures.FIXTURE_IMAGES);
  assert.deepEqual(parsed.types, fixtures.FIXTURE_TYPES);
  assert.deepEqual(parsed.methods, fixtures.FIXTURE_METHODS);
  assert.deepEqual(parsed.fields, fixtures.FIXTURE_FIELDS);
  assert.deepEqual(parsed.parameters, fixtures.FIXTURE_PARAMETERS);
  assert.deepEqual(parsed.string_literals, fixtures.FIXTURE_STRING_LITERALS);
  const counts = Object.fromEntries(collections.map(c => [c, parsed[c].length]));
  const path = join(out, `controls/version-${version}.dat`);
  await writeFile(path, fixture.bytes);
  fixtureFiles.push({ path: rel(path), sha256: digest(fixture.bytes), bytes: fixture.bytes.length });
  controls.push({ label: `synthetic-version-${version}`, result: 'decoded-expected-rows', version, counts, sha256: digest(fixture.bytes), bytes: fixture.bytes.length, limitations: 'Upstream synthetic fixture; not game data or a real Unity acceptance run.' });
}
const fixture = fixtures.createIl2cppMetadataFixture({ version: 29 });
const badMagic = Buffer.from(fixture.bytes); badMagic.writeUInt32LE(0, 0); reject('wrong-magic', badMagic, 'unrecognized-magic');
const badVersion = Buffer.from(fixture.bytes); badVersion.writeInt32LE(28, 4); reject('unsupported-version', badVersion, 'unsupported-version');
reject('truncated-prefix', fixture.bytes.subarray(0, 4), 'truncated-header');
const badSize = Buffer.from(fixture.bytes); badSize.writeInt32LE(fixture.bytes.length + 1, fixture.header('methods', 'size')); reject('section-out-of-bounds', badSize, 'section-out-of-bounds');
const badOwner = Buffer.from(fixture.bytes); badOwner.writeInt32LE(3, fixture.record('methods', 0) + 4); reject('declaring-type-mismatch', badOwner, 'declaring-type-mismatch');
await save('controls.json', controls);

const prior = JSON.parse(await readFile(join(root, 'artifacts/game-research/core-static/summary.json'), 'utf8'));
const observations = [];
for (const original of prior.metadata_files) {
  const path = join(game, original.file);
  const bytes = await readFile(path);
  assert.equal(bytes.length, original.bytes);
  assert.equal(digest(bytes), original.sha256, 'Frozen original metadata changed');
  let result;
  try {
    const parsed = decoder.readIl2cppMetadata(bytes);
    result = { status: 'decoded', version: parsed.metadata_version, counts: Object.fromEntries(collections.map(c => [c, parsed[c].length])) };
  } catch (e) {
    assert.equal(e.name, 'Il2cppMetadataFormatFailure');
    result = { status: 'rejected-before-section-decoding', error_name: e.name, reason: e.reason, kind: e.kind, message: e.message };
  }
  const after = digest(await readFile(path));
  assert.equal(after, original.sha256, 'Original metadata changed after inspection');
  const observation = { path, bytes: bytes.length, sha256_before: original.sha256, sha256_after: after, prefix32_hex: bytes.subarray(0, 32).toString('hex'), magic_le_hex: '0x' + bytes.readUInt32LE(0).toString(16), result, limitations: 'A header rejection establishes unsupported input, not proof of a particular cipher, absent methods, or server source.' };
  await save(`metadata-${observations.length}.json`, observation);
  observations.push(observation);
}

const packageRoot = join(runtime, 'node_modules/rea-agents');
const pkg = JSON.parse(await readFile(join(packageRoot, 'package.json'), 'utf8'));
assert.equal(pkg.version, '6.7.0');
const tar = await readFile(join(out, 'downloads/rea-agents-6.7.0.tgz'));
assert.equal(createHash('sha512').update(tar).digest('base64'), 'yhIx2ioJYYT1C/tONfYeitC6LhnKmCh+ZwRUOgYuhSc733lGhkkt73zhug9WmLgxoMdKuqIYGCoBfD4fXkOhFw==');
const entry = join(packageRoot, 'scripts/rea.mjs');
const commands = [];
for (const [name, command] of [['release-command', ['inspect-il2cpp-metadata', observations[0].path, '--json']], ['doctor-ghidra', ['doctor', '--provider', 'ghidra', '--json']]]) {
  const p = spawnSync(process.execPath, [entry, ...command], { cwd: root, encoding: 'utf8', timeout: 30000, maxBuffer: 8 * 1024 * 1024, windowsHide: true });
  assert.equal(p.error, undefined, `${name}: ${p.error}`);
  const response = JSON.parse(p.stdout);
  await save(`${name}.json`, { arguments: command, exit_code: p.status, response, stderr: p.stderr });
  if (name === 'release-command') assert.equal(response.code, 'COMMAND_NOT_FOUND');
  else {
    assert.equal(response.scope.mode, 'explicit');
    assert.deepEqual(response.scope.providers, ['ghidra']);
  }
  commands.push({ name, exit_code: p.status, ...(name === 'release-command' ? { code: response.code } : { healthy: response.healthy, scope_checks: response.scope_checks }) });
}
const sourceManifest = { ...lock, lock_sha256: digest(await readFile(lockPath)), typescript: { version: ts.version, compiler_sha256: digest(await readFile(tsPath)), options: compileOptions }, zod_version: zod.version, compiled };
await save('source-manifest.json', sourceManifest);
const evidenceFiles = ['controls.json', 'metadata-0.json', 'metadata-1.json', 'release-command.json', 'doctor-ghidra.json', 'source-manifest.json'];
const summary = { schema: 1, verified_at_utc: new Date().toISOString(), acceptance_passed: true, scope: 'Pinned REA source-parser component cross-check and released CLI readiness; not full main build, MCP setup or native game decompilation.', upstream: { repository: lock.repository, commit: lock.commit, parser_source_files: compiled.length }, released_package: { version: pkg.version, tar_sha256: digest(tar), sha512_integrity_verified: true, installation: 'Isolated local prefix; scripts and optional dependencies disabled; no global install or agent registration.' }, controls: { passed: controls.length, synthetic_versions: [24, 27, 29, 31, 39], positive: controls.filter(c => c.result === 'decoded-expected-rows').length, expected_rejections: controls.filter(c => c.result === 'expected-rejection').length }, game_inputs: observations.map(o => ({ path: o.path, bytes: o.bytes, sha256: o.sha256_after, magic_le_hex: o.magic_le_hex, result: o.result })), decoded_game_metadata: observations.filter(o => o.result.status === 'decoded').length, commands, probe: { path: rel(fileURLToPath(import.meta.url)), sha256: digest(await readFile(fileURLToPath(import.meta.url))) }, evidence: [...fixtureFiles, ...await Promise.all(evidenceFiles.map(async n => ({ path: rel(join(out, n)), sha256: digest(await readFile(join(out, n))) })))], limits: ['No original game bytes modified, no game/DLL execution, no process attachment or target emulation.', 'The selected pure decoder sources are unchanged and Git-blob/SHA256 checked; transpilation is not a full REA main CLI build.', 'No Ghidra-backed function decompilation was performed; provider readiness is recorded separately.', 'Neither metadata headers nor synthetic controls establish gameplay methods, server implementation or timing windows.'] };
await save('summary.json', summary);
console.log(JSON.stringify({ acceptance_passed: true, controls: summary.controls, decoded_game_metadata: summary.decoded_game_metadata, original_results: observations.map(o => ({ magic: o.magic_le_hex, status: o.result.status, reason: o.result.reason })), commands, summary: rel(join(out, 'summary.json')) }, null, 2));
