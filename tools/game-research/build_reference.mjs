// Build a self-contained offline reference. Entry content is data, never executable HTML.
import fs from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const directory = path.join(root, 'docs/performance/reference');
const names = (await fs.readdir(directory)).filter(name => /^entries-.+\.json$/i.test(name)).sort();
if (!names.length) throw new Error('No entries-*.json files found; no reference was generated.');
const entries = [];
const manifest = [];
const ids = new Set();
const optionalText = ['kind', 'module', 'status', 'summary', 'signature'];
const objectLists = { code: ['language', 'label', 'sourceKind', 'content'], relations: ['label', 'target', 'note'], evidence: ['path', 'sha256', 'rva', 'offset', 'detail'], sources: ['title', 'url'] };
function fail(where, message) { throw new Error(`${where}: ${message}`); }
for (const name of names) {
    const bytes = await fs.readFile(path.join(directory, name));
    let source;
    try { source = JSON.parse(bytes.toString('utf8').replace(/^\uFEFF/, '')); }
    catch (error) { fail(name, `invalid JSON: ${error.message}`); }
    if (!Array.isArray(source)) fail(name, 'root must be an entry array');
    for (const [index, entry] of source.entries()) {
        const where = `${name}[${index}]`;
        if (!entry || typeof entry !== 'object' || Array.isArray(entry)) fail(where, 'entry must be an object');
        for (const key of ['id', 'title']) if (typeof entry[key] !== 'string' || !entry[key].trim()) fail(where, `${key} must be a nonempty string`);
        if (entry.id !== entry.id.trim() || entry.id.length > 160) fail(where, 'id must be trimmed and at most 160 characters');
        if (ids.has(entry.id)) fail(where, `duplicate id ${entry.id}`);
        ids.add(entry.id);
        for (const key of optionalText) if (entry[key] != null && typeof entry[key] !== 'string') fail(where, `${key} must be a string`);
        if (entry.status != null && !['observed', 'inferred', 'hypothesis', 'unknown'].includes(entry.status)) fail(where, 'status must be observed, inferred, hypothesis, or unknown');
        for (const key of ['unknowns', 'researchNotes']) {
            if (entry[key] != null && (!Array.isArray(entry[key]) || entry[key].some(value => typeof value !== 'string'))) fail(where, `${key} must be a string array`);
        }
        for (const [key, properties] of Object.entries(objectLists)) {
            if (entry[key] == null) continue;
            if (!Array.isArray(entry[key])) fail(where, `${key} must be an array`);
            for (const [itemIndex, item] of entry[key].entries()) {
                const itemWhere = `${where}.${key}[${itemIndex}]`;
                if (!item || typeof item !== 'object' || Array.isArray(item)) fail(itemWhere, 'must be an object');
                for (const field of properties) if (item[field] != null && typeof item[field] !== 'string') fail(itemWhere, `${field} must be a string`);
                const required = { code: 'content', relations: 'target', sources: 'url' }[key];
                if (required && (typeof item[required] !== 'string' || !item[required].trim())) fail(itemWhere, `${required} must be nonempty`);
                if (key === 'code' && item.content.length > 200000) fail(itemWhere, 'code block exceeds 200,000 characters; retain a necessary excerpt');
                if (key === 'sources' && (/^[a-z][a-z0-9+.-]*:/i.test(item.url) && !/^https?:/i.test(item.url))) fail(itemWhere, 'only http(s) or relative reference URLs are supported');
                if (key === 'sources' && (item.url.startsWith('//') || item.url.includes('\\'))) fail(itemWhere, 'use an explicit http(s) URL or forward-slash relative path');
            }
        }
        entries.push({ ...entry, sourceFile: name });
    }
    manifest.push({ file: name, entries: source.length, sha256: crypto.createHash('sha256').update(bytes).digest('hex') });
}
const unresolvedRelations = entries.flatMap(entry => (entry.relations || []).filter(relation => !ids.has(relation.target)).map(relation => ({ entry: entry.id, target: relation.target })));
const payload = { schema: 1, generatedAt: new Date().toISOString(), entries, manifest, unresolvedRelations };
// Prevent embedded strings from terminating the inert JSON script block.
const encoded = JSON.stringify(payload).replace(/[<>&\u2028\u2029]/g, value => `\\u${value.charCodeAt(0).toString(16).padStart(4, '0')}`);
const template = await fs.readFile(path.join(root, 'tools/game-research/reference.template.html'), 'utf8');
if (template.split('%%REFERENCE_DATA%%').length !== 2) throw new Error('Template must contain exactly one data placeholder');
const output = path.join(directory, 'index.html');
await fs.writeFile(output, template.replace('%%REFERENCE_DATA%%', () => encoded), 'utf8');
console.log(JSON.stringify({ output: path.relative(root, output), files: manifest.length, entries: entries.length, unresolvedRelations }, null, 2));
