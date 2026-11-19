/**
 * Разбирает введённую сумму в минимальные единицы (тиыны) БЕЗ float.
 *   parseMoney('1 500,50') -> 150050
 *   parseMoney('10')       -> 1000
 *   parseMoney('0,5')      -> 50
 * Возвращает null, если ввод некорректен (буквы, минус, 3 знака после запятой, пусто).
 */
export function parseMoney(input: string): number | null {
  const s = input.replace(/[\s ]/g, '').replace('.', ',');
  const m = /^(\d{1,12})(?:,(\d{1,2}))?$/.exec(s);
  if (!m) return null;
  const minor = Number(m[1]) * 100 + Number((m[2] ?? '').padEnd(2, '0') || '0');
  return Number.isSafeInteger(minor) ? minor : null;
}
