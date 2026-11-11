export type CurrencyCode = 'KZT' | 'USD' | 'EUR';

const SYMBOLS: Record<CurrencyCode, string> = {
  KZT: '₸',
  USD: '$',
  EUR: '€',
};

/**
 * Форматирует сумму в минимальных единицах (тиыны, центы).
 *   formatMoney(150, 'KZT')           -> '1,50 ₸'
 *   formatMoney(150_000_000, 'KZT')   -> '1 500 000,00 ₸'
 */
export function formatMoney(amountMinor: number, currency: CurrencyCode): string {
  const negative = amountMinor < 0;
  const abs = Math.abs(Math.trunc(amountMinor));
  const major = Math.floor(abs / 100);
  const minor = String(abs % 100).padStart(2, '0');
  const grouped = String(major).replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
  return `${negative ? '-' : ''}${grouped},${minor} ${SYMBOLS[currency]}`;
}