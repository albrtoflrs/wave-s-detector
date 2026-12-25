// Comprueba la sintaxis de los módulos web y que cada importación exista y esté exportada.
import { execFileSync } from 'node:child_process';
import { copyFileSync, existsSync, mkdtempSync, readFileSync, readdirSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const web = resolve(dirname(fileURLToPath(import.meta.url)), '../wavevision/web');
const walk = (dir) => readdirSync(dir, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? walk(join(dir, e.name)) : join(dir, e.name)));
const files = walk(join(web, 'js')).filter((f) => f.endsWith('.js'));
const work = mkdtempSync(join(tmpdir(), 'wv-'));
const problems = [];

const exportsOf = (file) => {
  const text = readFileSync(file, 'utf8');
  const names = new Set([...text.matchAll(/export (?:async )?(?:function|class|const|let) (\w+)/g)].map((m) => m[1]));
  for (const [, list] of text.matchAll(/export\s*\{([^}]*)\}/g)) for (const part of list.split(',')) names.add(part.trim().split(/\s+as\s+/).pop());
  if (/export default/.test(text)) names.add('default');
  return names;
};

for (const file of files) {
  const copy = join(work, 'm.mjs');
  copyFileSync(file, copy);
  try { execFileSync(process.execPath, ['--check', copy], { stdio: 'pipe' }); } catch (e) { problems.push(`${file}: ${e.stderr}`); }
  const text = readFileSync(file, 'utf8');
  for (const [, what, from] of text.matchAll(/import\s+([^;]*?)\s+from\s+'([^']+)'/g)) {
    const target = resolve(dirname(file), from);
    if (!existsSync(target)) { problems.push(`${file}: no existe ${from}`); continue; }
    const available = exportsOf(target), braces = what.match(/\{([^}]*)\}/);
    for (const name of (braces?.[1] || '').split(',').map((n) => n.trim().split(/\s+as\s+/)[0]).filter(Boolean)) if (!available.has(name)) problems.push(`${file}: ${from} no exporta ${name}`);
    const alias = what.match(/\*\s+as\s+(\w+)/)?.[1];
    if (alias) for (const [, member] of text.matchAll(new RegExp(`\\b${alias}\\.(\\w+)`, 'g'))) if (!available.has(member)) problems.push(`${file}: ${from} no exporta ${member}`);
  }
  if (/innerHTML|insertAdjacentHTML|document\.write|\beval\(/.test(text)) problems.push(`${file}: usa HTML sin escapar`);
  if (/https?:\/\/(?!www\.w3\.org)/.test(text)) problems.push(`${file}: depende de Internet`);
}
rmSync(work, { recursive: true, force: true });
if (problems.length) { console.error([...new Set(problems)].join('\n')); process.exit(1); }
console.log(`${files.length} módulos web correctos`);
