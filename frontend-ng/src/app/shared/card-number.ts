/** Только цифры. */
export const digitsOnly = (s: string) => s.replace(/\D/g, '');

/** 4048003098066814 -> '4048 0030 9806 6814' */
export function formatCardNumber(s: string): string {
  return digitsOnly(s).slice(0, 16).replace(/(\d{4})(?=\d)/g, '$1 ');
}

/** Проверка Luhn: ловит опечатки до отправки на сервер. */
export function luhnValid(pan: string): boolean {
  const d = digitsOnly(pan);
  if (d.length !== 16) return false;
  let sum = 0;
  for (let i = 0; i < d.length; i++) {
    let n = Number(d[d.length - 1 - i]);
    if (i % 2 === 1) { n *= 2; if (n > 9) n -= 9; }
    sum += n;
  }
  return sum % 10 === 0;
}
