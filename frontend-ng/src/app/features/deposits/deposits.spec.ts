import { interestMinor, rateForTerm } from './deposits';

describe('вклады: расчёт как в бэкенде', () => {
  it('100 000 ₸ под 12% на 30 дней -> 986,30 ₸', () => {
    expect(interestMinor(10_000_000, 1200, 30)).toBe(98_630);
  });

  it('0 дней -> 0', () => {
    expect(interestMinor(10_000_000, 1200, 0)).toBe(0);
  });

  it('ставка по сроку: 30-89 -> 8%, 90-179 -> 10%, 180-365 -> 12%', () => {
    expect(rateForTerm(30)).toBe(800);
    expect(rateForTerm(89)).toBe(800);
    expect(rateForTerm(90)).toBe(1000);
    expect(rateForTerm(179)).toBe(1000);
    expect(rateForTerm(180)).toBe(1200);
    expect(rateForTerm(365)).toBe(1200);
  });
});
