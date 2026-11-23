import { signal } from '@angular/core';
import type { CurrencyCode } from './format-money';

/** Знак валюты для полей ввода. */
export const CURRENCY_SYMBOL: Record<CurrencyCode, string> = { KZT: '₸', USD: '$', EUR: '€' };

/** Быстрые суммы (в целых единицах валюты) для кнопок «+5 000 ₸». */
export const QUICK_AMOUNTS: Record<CurrencyCode, number[]> = {
  KZT: [5_000, 10_000, 50_000, 100_000],
  USD: [10, 50, 100, 500],
  EUR: [10, 50, 100, 500],
};

/** 1500000 -> «1 500 000» */
export const groupDigits = (n: number | string) => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ' ');

/** Целое число тенге без копеек: 1500000 -> «1 500 000 ₸». Для калькуляторов, не для балансов. */
export const tenge = (n: number) => `${groupDigits(Math.round(n))} ₸`;

/** Короткое всплывающее сообщение внизу экрана. */
export function createToast(ms = 3200) {
  const text = signal<string | null>(null);
  let timer: ReturnType<typeof setTimeout> | undefined;
  return {
    text,
    show(msg: string) {
      text.set(msg);
      clearTimeout(timer);
      timer = setTimeout(() => text.set(null), ms);
    },
  };
}
