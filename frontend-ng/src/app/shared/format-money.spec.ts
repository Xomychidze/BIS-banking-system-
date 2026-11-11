import { formatMoney } from './format-money';

describe('formatMoney', () => {
  it('150 тиын -> 1,50 ₸', () => {
    expect(formatMoney(150, 'KZT')).toBe('1,50 ₸');
  });

  it('группирует разряды пробелами', () => {
    expect(formatMoney(150_000_000, 'KZT')).toBe('1 500 000,00 ₸');
  });

  it('ноль -> 0,00', () => {
    expect(formatMoney(0, 'KZT')).toBe('0,00 ₸');
  });

  it('меньше единицы дополняет нулём', () => {
    expect(formatMoney(5, 'KZT')).toBe('0,05 ₸');
  });

  it('USD и EUR используют свои символы', () => {
    expect(formatMoney(250_000, 'USD')).toBe('2 500,00 $');
    expect(formatMoney(99, 'EUR')).toBe('0,99 €');
  });

  it('отрицательные суммы', () => {
    expect(formatMoney(-150, 'KZT')).toBe('-1,50 ₸');
  });
});