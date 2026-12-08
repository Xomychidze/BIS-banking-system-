import { Pipe, PipeTransform, signal } from '@angular/core';

/**
 * Перевод интерфейса на три языка без сторонних библиотек.
 * Ключ перевода — сам русский текст: если перевода нет, показываем русский.
 *   {{ 'Переводы' | t }}
 *   t('Минимальная ставка {sum}', { sum: '100 ₸' })
 */
export type Lang = 'ru' | 'kk' | 'en';

export const LANGS: readonly { id: Lang; label: string; short: string }[] = [
  { id: 'kk', label: 'Қазақша', short: 'ҚАЗ' },
  { id: 'ru', label: 'Русский', short: 'РУС' },
  { id: 'en', label: 'English', short: 'ENG' },
];

const STORAGE_KEY = 'nurbank.lang';
type Dict = Record<string, string>;
/** Словари грузятся отдельным чанком только когда язык выбран: русскому они не нужны. */
const LOADERS: Record<Exclude<Lang, 'ru'>, () => Promise<Dict>> = {
  kk: () => import('./kk').then(m => m.KK),
  en: () => import('./en').then(m => m.EN),
};
const dicts = signal<Partial<Record<Lang, Dict>>>({});
const LOCALES: Record<Lang, string> = { ru: 'ru-RU', kk: 'kk-KZ', en: 'en-GB' };

function initial(): Lang {
  try {
    const v = localStorage.getItem(STORAGE_KEY);
    if (v === 'ru' || v === 'kk' || v === 'en') return v;
  } catch { /* приватный режим */ }
  return 'ru';
}

const current = signal<Lang>(initial());
/** Текущий язык (только чтение). Сменить: setLang(). */
export const lang = current.asReadonly();

function ensureDict(l: Lang) {
  if (l === 'ru' || dicts()[l]) return;
  LOADERS[l]().then(d => dicts.update(x => ({ ...x, [l]: d })), e => console.error('i18n: словарь не загрузился', e));
}

export function setLang(l: Lang) {
  ensureDict(l);
  current.set(l);
  try { localStorage.setItem(STORAGE_KEY, l); } catch { /* приватный режим */ }
  applyDocumentLang();
}

function applyDocumentLang() {
  if (typeof document !== 'undefined') document.documentElement.lang = current();
}
applyDocumentLang();
ensureDict(current());

/** Локаль для Intl (даты, числа) под текущий язык. */
export function locale(): string {
  return LOCALES[current()];
}

export type TParams = Record<string, string | number | null | undefined>;

export function t(text: string, params?: TParams): string {
  const l = current();
  let s = l === 'ru' ? text : dicts()[l]?.[text] ?? text;
  if (params) s = s.replace(/\{(\w+)\}/g, (m, k: string) => (k in params ? String(params[k] ?? '') : m));
  return s;
}

/** Склонение по числу: plural(n, ['день', 'дня', 'дней']) для ru/kk, en берёт [one, many]. */
export function plural(n: number, ru: [string, string, string]): string {
  const m10 = n % 10, m100 = n % 100;
  const form = m10 === 1 && m100 !== 11 ? 0 : m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14) ? 1 : 2;
  if (current() === 'ru') return ru[form];
  if (current() === 'en') return t(ru[n === 1 ? 0 : 2]);
  return t(ru[0]); // в казахском существительное после числа не меняется
}

@Pipe({ name: 't', pure: false })
export class TPipe implements PipeTransform {
  transform(value: string | null | undefined, params?: TParams): string {
    return value == null ? '' : t(value, params);
  }
}
