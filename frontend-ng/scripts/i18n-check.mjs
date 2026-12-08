// Проверка переводов: каждая русская строка из шаблонов и кода должна быть в en.ts и kk.ts.
// Запуск: npm run i18n:check   (из папки frontend-ng)
// Ключ перевода — сам русский текст: {{ 'Переводы' | t }} или t('Минимум {sum}', { sum }).
import fs from 'node:fs';
import path from 'node:path';

const CYR = /[А-Яа-яЁё]/;
const SKIP = /(\.spec\.ts|schema\.d\.ts|core\/i18n\/(i18n|en|kk)\.ts)$/;
// Строки с кириллицей, которые не показываются пользователю и не переводятся.
const IGNORE = new Set(['Қазақша', 'Русский']);

const used = new Map();
(function walk(dir) {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) { walk(p); continue; }
    if (!(p.endsWith('.html') || p.endsWith('.ts')) || SKIP.test(p)) continue;
    let s = fs.readFileSync(p, 'utf8');
    if (p.endsWith('.ts')) s = s.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:'"`])\/\/.*$/gm, '$1');
    for (const m of s.matchAll(/'((?:[^'\\\n]|\\.)*)'/g)) {
      const k = m[1].replace(/\\'/g, "'");
      if (CYR.test(k) && !IGNORE.has(k) && !used.has(k)) used.set(k, p);
    }
  }
})('src/app');

function dictKeys(file) {
  const s = fs.readFileSync(file, 'utf8');
  return new Set([...s.matchAll(/^\s*'((?:[^'\\]|\\.)*)':/gm)].map(m => m[1].replace(/\\'/g, "'").replace(/\\\\/g, '\\')));
}

let bad = 0;
for (const [name, file] of [['en', 'src/app/core/i18n/en.ts'], ['kk', 'src/app/core/i18n/kk.ts']]) {
  const keys = dictKeys(file);
  const missing = [...used].filter(([k]) => !keys.has(k));
  if (missing.length) {
    bad += missing.length;
    console.log(`\n${name}: нет перевода для ${missing.length} строк`);
    for (const [k, f] of missing) console.log(`  '${k}'  (${f})`);
  }
}
if (bad) process.exit(1);
console.log(`OK: все ${used.size} строк переведены на en и kk`);
